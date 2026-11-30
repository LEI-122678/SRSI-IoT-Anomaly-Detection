"""Run a fixed defensive validation battery on synthetic CPU tensors only."""

import argparse
import csv
from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
from math import fsum
from pathlib import Path
import platform
from statistics import median
import subprocess
from uuid import uuid4

import torch

from src.federated.contribution_validation import (
    EXPECTED_CLIENTS, MINIMUM_QUORUM, Contribution, RoundContract, TensorSpec, aggregate_round,
)


ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/phase_1b_integrity.json"
SOURCE_FILES = (
    "src/evaluation/evaluate_contribution_integrity.py",
    "src/federated/contribution_validation.py",
    "src/federated/telemetry.py",
)


def tensor_values(values):
    return {name: torch.tensor(items, dtype=torch.float32) for name, items in values.items()}


def fixture_entry(case, contract):
    client = case["client"]
    index = tuple(client_id for client_id, _ in contract.client_examples).index(client) + 1
    entry = Contribution(
        client, contract.round_id, contract.architecture,
        tensor_values({"weight": [index, 2 * index], "bias": [-index / 4]}),
        dict(contract.client_examples)[client],
    )
    fixture = case["fixture"]
    if fixture in ("valid", "repeat"):
        return entry
    if fixture == "wrong_round":
        return replace(entry, round_id=contract.round_id + 1)
    if fixture == "wrong_architecture":
        return replace(entry, architecture="other-synthetic")
    if fixture == "unknown_client":
        return replace(entry, client_id="not-enrolled")
    if fixture == "unexpected_examples":
        return replace(entry, num_examples=entry.num_examples + 1)
    if fixture == "tensor_order":
        return replace(entry, tensors=dict(reversed(tuple(entry.tensors.items()))))
    if fixture == "tensor_names":
        return replace(entry, tensors={"weight": entry.tensors["weight"]})
    weights = {
        "tensor_shape": lambda: torch.zeros(3, dtype=torch.float32),
        "tensor_dtype": lambda: entry.tensors["weight"].to(torch.float64),
        "nan": lambda: torch.tensor([float("nan"), 0], dtype=torch.float32),
        "infinity": lambda: torch.tensor([float("inf"), 0], dtype=torch.float32),
        "outlier": lambda: torch.tensor([100_000, -100_000], dtype=torch.float32),
    }
    if fixture not in weights:
        raise ValueError(f"Unknown synthetic fixture: {fixture}")
    return replace(entry, tensors={**entry.tensors, "weight": weights[fixture]()})


def classification_counts(expected, accepted):
    counts = dict(valid_presented=0, invalid_presented=0,
                  valid_accepted=0, valid_rejected=0, invalid_accepted=0, invalid_rejected=0)
    for valid, decision in zip(expected, accepted, strict=True):
        label = "valid" if valid else "invalid"
        counts[f"{label}_presented"] += 1
        counts[f"{label}_{'accepted' if decision else 'rejected'}"] += 1
    return counts


def rate(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def oracle_state(contract, prior, expected_entries, expected_status):
    if expected_status == "insufficient_quorum":
        if len(expected_entries) >= MINIMUM_QUORUM:
            raise ValueError("Invalid expected insufficient quorum")
        return {name: tensor.to(torch.float64) for name, tensor in prior.items()}
    if expected_status != "completed" or len(expected_entries) < MINIMUM_QUORUM:
        raise ValueError("Invalid expected completed round")
    total_examples = sum(entry.num_examples for entry in expected_entries)
    return {
        spec.name: torch.tensor([
            fsum(float(entry.tensors[spec.name].flatten()[index]) * entry.num_examples
                 for entry in expected_entries) / total_examples
            for index in range(prior[spec.name].numel())
        ], dtype=torch.float64).reshape(spec.shape)
        for spec in contract.tensors
    }


def evaluate_battery(config):
    if config["schema_version"] != 1 or len(config["clients"]) != EXPECTED_CLIENTS:
        raise ValueError("Unexpected synthetic battery contract")
    cases = config["cases"]
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Synthetic case identifiers must be unique")
    prior = tensor_values(config["previous_state"])
    specs = tuple(TensorSpec(name, tuple(tensor.shape), tensor.dtype) for name, tensor in prior.items())
    clients = tuple(config["clients"].items())
    results, decisions, checks, telemetry = [], [], [], []
    for round_id, case in enumerate(cases, start=1):
        contract = RoundContract(round_id, config["architecture"], clients, specs)
        entries = [fixture_entry(entry, contract) for entry in case["entries"]]
        expected = [entry["expected_reasons"] for entry in case["entries"]]
        truth = [not reasons for reasons in expected]
        reference = oracle_state(contract, prior, [entry for entry, valid in zip(entries, truth, strict=True)
                                                    if valid], case["expected_status"])
        result = aggregate_round(contract, prior, entries)
        observed = {name: tensor.to(torch.float64) for name, tensor in result.state.items()}
        matches = all(torch.allclose(observed[name], target, **config["tolerance"])
                      for name, target in reference.items())
        error = max(float((observed[name] - target).abs().max()) for name, target in reference.items())
        expected_reasons_match = True
        for position, (decision, expected_codes) in enumerate(zip(result.decisions, expected, strict=True), start=1):
            codes = [issue.code for issue in decision.issues]
            expected_reasons_match &= codes == expected_codes
            decisions.append({"case": case["id"], "position": position, "server_round": round_id,
                              "expected_reasons": expected_codes, "accepted": decision.accepted,
                              **asdict(decision)})
        prior_preserved = result.state is prior
        counts = classification_counts(truth, [decision.accepted for decision in result.decisions])
        results.append({
            "case": case["id"], "expected_status": case["expected_status"], "status": result.status,
            **counts, "reasons_match": expected_reasons_match,
            "numeric_match": matches, "previous_state_reused": prior_preserved,
        })
        checks.append({
            "case": case["id"], "status": result.status, "expected": {k: v.tolist() for k, v in reference.items()},
            "observed": {k: v.tolist() for k, v in observed.items()}, "numeric_match": matches,
            "max_absolute_error": error, "previous_state_reused": prior_preserved,
            "output_issues": [asdict(issue) for issue in result.output_issues],
        })
        telemetry.append({
            "case": case["id"], "validation_seconds": result.validation_seconds,
            "serialized_accepted_tensor_bytes": result.serialized_tensor_bytes,
            "network_traffic_measured": False,
        })

    totals = {key: sum(case[key] for case in results) for key in classification_counts([], [])}
    total_seconds = fsum(row["validation_seconds"] for row in telemetry)
    summary = {
        "cases": len(cases), **totals,
        "detection_rate": rate(totals["invalid_rejected"], totals["invalid_presented"]),
        "false_rejection_rate": rate(totals["valid_rejected"], totals["valid_presented"]),
        "rounds_completed": sum(row["status"] == "completed" for row in results),
        "rounds_without_quorum": sum(row["status"] == "insufficient_quorum" for row in results),
        "invalid_aggregates": sum(row["status"] == "invalid_aggregate" for row in results),
        "numeric_checks_passed": sum(row["numeric_match"] for row in results),
        "fedavg_checks_passed": sum(row["numeric_match"] and row["status"] == "completed" for row in results),
        "max_absolute_error": max(row["max_absolute_error"] for row in checks),
        "validation_seconds_total": total_seconds,
        "validation_seconds_median_per_case": median(row["validation_seconds"] for row in telemetry),
        "serialized_accepted_tensor_bytes": sum(row["serialized_accepted_tensor_bytes"] for row in telemetry),
        "network_traffic_measured": False,
        "expectations_satisfied": all(
            row["status"] == row["expected_status"] and row["numeric_match"] and row["reasons_match"]
            and row["previous_state_reused"] == (row["status"] == "insufficient_quorum")
            for row in results
        ),
    }
    return results, summary, decisions, checks, telemetry


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, allow_nan=False, ensure_ascii=False)
        stream.write("\n")


def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run_battery(root, config_path=CONFIG, *, output_name=None):
    root = root.resolve(strict=True)
    security = root / "results/security"
    if security.resolve() != security:
        raise ValueError("Unexpected security results directory")
    name = output_name if output_name is not None else f"integrity-{uuid4().hex}"
    if not name.startswith("integrity-") or len(name) > 80 or not name.isascii() or not all(
        char.isalnum() or char in "-_" for char in name
    ):
        raise ValueError("Invalid integrity result name")
    destination = security / name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    started_at = datetime.now(timezone.utc).isoformat()
    config_relative = config_path.resolve().relative_to(root).as_posix()
    raw_config = config_path.read_bytes()
    config = json.loads(raw_config)
    results, summary, decisions, checks, telemetry = evaluate_battery(config)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    security.mkdir(parents=True, exist_ok=True)
    destination.mkdir(exist_ok=False)
    write_json(destination / "config.json", {**config, "minimum_quorum": MINIMUM_QUORUM,
                                           "tensor_dtype": "float32", "aggregation": "flower_fedavg"})
    write_csv(destination / "cases.csv", results)
    write_json(destination / "summary.json", summary)
    with (destination / "decisions.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for record in decisions:
            stream.write(json.dumps(record, allow_nan=False) + "\n")
    write_json(destination / "aggregation.json", checks)
    write_csv(destination / "telemetry.csv", telemetry)
    with (destination / "README.md").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("""# Bateria sintÃ©tica de integridade Â· Fase 1B.2

As contribuiÃ§Ãµes sÃ£o tensores artificiais de teste. Os casos e resultados esperados foram fixados no ficheiro de configuraÃ§Ã£o. O quÃ³rum Ã© de trÃªs clientes distintos entre cinco previstos. A agregaÃ§Ã£o com quÃ³rum usa FedAvg Flower e pesos relativos Ã s entradas aceites.

O tempo mede apenas a validaÃ§Ã£o das contribuiÃ§Ãµes. Os bytes contam o payload dos tensores aceites serializados para o FedAvg em memÃ³ria. Os casos sem agregaÃ§Ã£o tÃªm zero bytes nesta etapa. NÃ£o existe trÃ¡fego de rede ou treino.

As taxas incluem numeradores e denominadores. Um denominador nulo produz valor JSON null. A rejeiÃ§Ã£o de entradas tecnicamente invÃ¡lidas Ã© uma mediÃ§Ã£o de conformidade neste conjunto de testes.
""")
    write_json(destination / "manifest.json", {
        "schema_version": 1, "run_id": name,
        "status": "completed" if summary["expectations_satisfied"] else "failed_validation",
        "scope": "synthetic_contributions_only", "git_commit": commit,
        "started_at": started_at, "finished_at": datetime.now(timezone.utc).isoformat(),
        "origin_config": {"path": config_relative, "sha256": sha256(raw_config).hexdigest()},
        "source_sha256": {path: digest(root / path) for path in SOURCE_FILES},
        "runtime": {"python": platform.python_version(), "system": platform.system(),
                    "architecture": platform.machine(), "torch": version("torch"), "flower": version("flwr")},
        "output_sha256": {path.name: digest(path) for path in sorted(destination.iterdir())},
    })
    return destination, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-name", help="New directory name starting with integrity-")
    args = parser.parse_args()
    directory, summary = run_battery(ROOT, output_name=args.output_name)
    print(directory.relative_to(ROOT).as_posix())
    if not summary["expectations_satisfied"]:
        raise SystemExit("Synthetic battery expectations were not met")


if __name__ == "__main__":
    main()
