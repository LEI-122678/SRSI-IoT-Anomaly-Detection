"""Evaluate the fixed Phase 2A aggregation cases with small hand-specified tensors."""

import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
from fractions import Fraction
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
from uuid import uuid4

import torch

from src.evaluation.evaluate_contribution_integrity import digest, write_csv, write_json
from src.federated.contribution_validation import MINIMUM_QUORUM, Contribution, RoundContract, TensorSpec
from src.federated.robust_aggregation import STRATEGIES, AggregationSpec, aggregate_validated_round
from src.federated.telemetry import process_rss


ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/phase_2_aggregation.json"
SOURCE_FILES = (
    "src/evaluation/evaluate_robust_aggregation.py",
    "src/evaluation/evaluate_contribution_integrity.py",
    "src/federated/robust_aggregation.py",
    "src/federated/contribution_validation.py",
    "src/federated/telemetry.py",
)


def make_state(values):
    return {key: torch.tensor(value, dtype=torch.float32) for key, value in values.items()}


def build_cases(config):
    if (config["schema_version"] != 1 or config["minimum_quorum"] != MINIMUM_QUORUM
            or set(config["strategies"]) != set(STRATEGIES)):
        raise ValueError("Invalid synthetic aggregation protocol")
    tolerance = config["tolerance"]
    if tolerance != {"rtol": 1e-5, "atol": 1e-7}:
        raise ValueError("Unexpected synthetic comparison tolerance")
    definitions = config["strategies"]
    specs = {name: AggregationSpec(name, definitions[name].get("trim_count")) for name in STRATEGIES}
    if any(definitions[name]["mathematical_minimum"] != spec.mathematical_minimum
           for name, spec in specs.items()):
        raise ValueError("Declared strategy minimum is inconsistent")
    prior = make_state(config["previous_state"])
    tensor_specs = tuple(TensorSpec(key, tuple(value.shape), value.dtype) for key, value in prior.items())
    clients = tuple(config["clients"].items())
    if not config["cases"] or len({case["id"] for case in config["cases"]}) != len(config["cases"]):
        raise ValueError("Synthetic case IDs must be unique")
    for round_id, case in enumerate(config["cases"], start=1):
        contract = RoundContract(round_id, config["architecture"], clients, tensor_specs)
        fixture = config["fixtures"][case["fixture"]]
        rejected = case["expected_rejections"]
        if not set(rejected) <= set(case["clients"]) or any(code != "wrong_round" for code in rejected.values()):
            raise ValueError("Unsupported synthetic rejection")
        if len(set(case["clients"])) != len(case["clients"]):
            raise ValueError("Unexpected repeated fixture client")
        entries = [
            Contribution(client, round_id + int(client in rejected), contract.architecture,
                         make_state(fixture[client]), config["clients"][client])
            for client in case["clients"]
        ]
        for name, expected_status in case["expected_status"].items():
            spec = specs[name]
            if name == "trimmed_mean" and "trim_count_override" in case:
                spec = replace(spec, trim_count=case["trim_count_override"])
            yield case["id"], contract, prior, entries, rejected, spec, expected_status


def expected_values(contract, prior, accepted, spec, expected_status):
    """Use scalar rational arithmetic and independent predeclared acceptance labels."""
    if expected_status != "completed":
        return {key: tensor.to(torch.float64) for key, tensor in prior.items()}
    weights = [entry.num_examples for entry in accepted]
    values = {}
    for tensor in contract.tensors:
        rows = [entry.tensors[tensor.name].flatten().tolist() for entry in accepted]
        result = []
        for coordinate in zip(*rows, strict=True):
            numbers = [Fraction(value) for value in coordinate]
            if spec.strategy == "fedavg":
                answer = sum(value * count for value, count in zip(numbers, weights, strict=True)) / sum(weights)
            elif spec.strategy == "coordinate_median":
                answer = median(numbers)
            else:
                central = sorted(numbers)[spec.trim_count:len(numbers) - spec.trim_count]
                answer = sum(central) / len(central)
            result.append(float(answer))
        values[tensor.name] = torch.tensor(result, dtype=torch.float64).reshape(tensor.shape)
    return values


def same_state(left, right, tolerance=None):
    if tuple(left) != tuple(right):
        return False
    if tolerance is None:
        return all(torch.equal(value, right[key]) for key, value in left.items())
    return all(torch.allclose(value, right[key], **tolerance) for key, value in left.items())


def maximum_errors(observed, expected):
    differences, relative = [], []
    for key in expected:
        for got, target in zip(observed[key].flatten().tolist(), expected[key].flatten().tolist(), strict=True):
            difference = abs(got - target)
            differences.append(difference)
            if target:
                relative.append(difference / abs(target))
    return max(differences), max(relative, default=None)


def evaluate(config):
    results, mathematics, telemetry = [], [], []
    for case, contract, prior, entries, rejected, spec, expected_status in build_cases(config):
        tolerance = config["tolerance"]
        expected_inputs = [entry for entry in entries if entry.client_id not in rejected]
        expected = expected_values(contract, prior, expected_inputs, spec, expected_status)
        originals = [{key: value.clone() for key, value in item.tensors.items()} for item in entries]
        original_prior = {key: value.clone() for key, value in prior.items()}
        before = process_rss()
        outcome = aggregate_validated_round(contract, prior, entries, spec)
        after = process_rss()
        repeat = aggregate_validated_round(contract, prior, entries, spec)
        reverse = aggregate_validated_round(contract, prior, reversed(entries), spec)
        observed = {key: value.to(torch.float64) for key, value in outcome.state.items()}
        numeric_match = same_state(observed, expected, tolerance)
        absolute, relative = maximum_errors(observed, expected)
        decisions_match = outcome.accepted_count == len(expected_inputs) and all(
            [issue.code for issue in decision.issues]
            == ([rejected[entry.client_id]] if entry.client_id in rejected else [])
            for decision, entry in zip(outcome.decisions, entries, strict=True)
        )
        expected_preservation = expected_status != "completed"
        repeat_match = (outcome.status == repeat.status and outcome.decisions == repeat.decisions
                        and same_state(outcome.state, repeat.state))
        reverse_match = outcome.status == reverse.status and same_state(outcome.state, reverse.state, tolerance)
        reverse_error, _ = maximum_errors(outcome.state, reverse.state)
        inputs_unchanged = same_state(prior, original_prior) and all(
            same_state(item.tensors, snapshot) for item, snapshot in zip(entries, originals, strict=True)
        )
        key = {"case": case, "strategy": spec.strategy, "trim_count": spec.trim_count}
        results.append({
            **key, "accepted_count": outcome.accepted_count, "expected_status": expected_status,
            "status": outcome.status, "decisions_match": decisions_match, "numeric_match": numeric_match,
            "max_absolute_error": absolute, "max_relative_error": relative,
            "previous_state_reused": outcome.state is prior, "inputs_unchanged": inputs_unchanged,
            "repeat_identical": repeat_match, "reversed_order_within_tolerance": reverse_match,
            "reversed_order_max_absolute_error": reverse_error,
            "passed": (outcome.status == expected_status and numeric_match and decisions_match
                       and (outcome.state is prior) == expected_preservation
                       and repeat_match and reverse_match and inputs_unchanged),
        })
        mathematics.append({
            **key, "expected": {key: value.tolist() for key, value in expected.items()},
            "observed": {key: value.tolist() for key, value in observed.items()},
            "tensor_specs": [{"name": t.name, "shape": t.shape, "dtype": str(t.dtype)} for t in contract.tensors],
            "decisions": [{**asdict(decision), "accepted": decision.accepted} for decision in outcome.decisions],
            "issues": [asdict(issue) for issue in outcome.issues], "error_type": outcome.error_type,
            "max_absolute_error": absolute, "max_relative_error": relative,
        })
        telemetry.append({
            **key, "aggregation_seconds": outcome.aggregation_seconds,
            "process_rss_before_bytes": before, "process_rss_after_bytes": after,
        })
    summary = {}
    for name in STRATEGIES:
        observations = [row for row in results if row["strategy"] == name]
        timings = [row["aggregation_seconds"] for row in telemetry
                   if row["strategy"] == name and row["aggregation_seconds"] is not None]
        if not observations:
            raise ValueError(f"No cases for strategy {name}")
        summary[name] = {
            "evaluated": len(observations),
            "cases_passed": sum(row["passed"] for row in observations),
            "valid_aggregations": sum(row["status"] == "completed" for row in observations),
            "refused": sum(row["status"] != "completed" for row in observations),
            "previous_states_preserved": sum(row["previous_state_reused"] for row in observations),
            "numeric_matches": sum(row["numeric_match"] for row in observations),
            "deterministic_repeats": sum(row["repeat_identical"] for row in observations),
            "permutation_matches": sum(row["reversed_order_within_tolerance"] for row in observations),
            "max_permutation_absolute_error": max(row["reversed_order_max_absolute_error"] for row in observations),
            "max_absolute_error": max(row["max_absolute_error"] for row in observations),
            "max_relative_error": max((row["max_relative_error"] for row in observations
                                       if row["max_relative_error"] is not None), default=None),
            "aggregation_timed": len(timings),
            "aggregation_seconds_median": median(timings) if timings else None,
        }
    return results, mathematics, telemetry, summary


def run(root, config_path=CONFIG, *, output_name=None):
    root = root.resolve(strict=True)
    name = output_name if output_name is not None else f"aggregation-{uuid4().hex}"
    if not re.fullmatch(r"aggregation-[a-z0-9][a-z0-9_-]{0,60}", name):
        raise ValueError("Invalid aggregation output name")
    security = root / "results/security"
    if security.resolve() != security:
        raise ValueError("Unexpected security results directory")
    destination = security / name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    started_at = datetime.now(timezone.utc).isoformat()
    source_path = config_path.resolve(strict=True).relative_to(root).as_posix()
    raw = config_path.read_bytes()
    config = json.loads(raw)
    previous_threads = torch.get_num_threads()
    try:
        torch.set_num_threads(1)
        cases, mathematics, telemetry, summary = evaluate(config)
    finally:
        torch.set_num_threads(previous_threads)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    sources = {path: digest(root / path) for path in SOURCE_FILES}
    passed = all(row["passed"] for row in cases)
    destination.mkdir(parents=True, exist_ok=False)
    write_json(destination / "config.json", {**config, "tensor_dtype": "float32"})
    write_csv(destination / "cases.csv", cases)
    write_json(destination / "mathematics.json", mathematics)
    write_json(destination / "summary.json", summary)
    write_csv(destination / "telemetry.csv", telemetry)
    with (destination / "README.md").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("""# Validação matemática da agregação · Fase 2A

Todos os tensores são sintéticos. Cada combinação de caso e estratégia é avaliada
com estado inicial independente. A referência usa aritmética escalar racional
e a aceitação pré-declarada. Os erros relativos excluem coordenadas de referência zero.
A memória é RSS do processo partilhado antes e depois da tentativa, sem medir pico.
O tempo do FedAvg inclui a serialização Flower. O tempo das operações por coordenada
mede o percurso direto em memória. Os casos recusados antes da estratégia não têm tempo
de agregação. Não há treino, avaliação de classificação ou tráfego de rede.
""")
    write_json(destination / "manifest.json", {
        "schema_version": 1, "run_id": name, "status": "completed" if passed else "failed_validation",
        "scope": "synthetic_aggregation_only", "git_commit": commit,
        "started_at": started_at, "finished_at": datetime.now(timezone.utc).isoformat(),
        "origin_config": {"path": source_path, "sha256": sha256(raw).hexdigest()},
        "source_sha256": sources,
        "runtime": {"python": platform.python_version(), "system": platform.system(),
                    "architecture": platform.machine(), "torch": version("torch"), "flower": version("flwr"),
                    "torch_threads": 1},
        "output_sha256": {path.name: digest(path) for path in sorted(destination.iterdir())},
    })
    return destination, passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-name", help="New directory name starting with aggregation-")
    args = parser.parse_args()
    directory, passed = run(ROOT, output_name=args.output_name)
    print(directory.relative_to(ROOT).as_posix())
    if not passed:
        raise SystemExit("Synthetic aggregation expectations were not met")


if __name__ == "__main__":
    main()
