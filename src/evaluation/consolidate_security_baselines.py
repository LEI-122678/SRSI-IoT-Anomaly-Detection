"""Consolidate an explicitly identified Phase 1A benign baseline matrix."""

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import file_digest
import json
import math
from pathlib import Path
import re
import statistics

from flwr.app import ArrayRecord
import torch

from src.federated.run_experiment import ROOT, VALIDATION_FIELDS, load_config
from src.federated.telemetry import array_payload_bytes
from src.models.factory import MODEL_NAMES, initialize_model, state_hash


MODELS = MODEL_NAMES
SEEDS = (42, 123, 2026)
PAIRS = {(model, seed) for model in MODELS for seed in SEEDS}
METRICS = ("loss", "f1", "accuracy", "precision", "recall", "fpr")
COUNTS = ("tn", "fp", "fn", "tp")
ROUNDS = 20
CLIENTS = 5
ARTIFACTS = ("manifest.json", "config.json", "report.json", "validation_history.csv",
             "telemetry.csv", "model_best.pt", "model_last.pt")
SENT = "parameters_sent_payload_bytes"
RECEIVED = "parameters_received_payload_bytes"


@dataclass(frozen=True)
class BaselineRun:
    summary: dict
    history: list
    telemetry: dict
    manifest: dict
    artifact_hashes: dict


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_file(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def read_json(path):
    return json.loads(path.read_bytes())


def check_history(rows):
    require([int(row["round"]) for row in rows] == list(range(ROUNDS + 1)),
            "Expected validation rounds 0 through 20")
    history = []
    for row in rows:
        metric = {key: int(row[key]) if key in (*COUNTS, "round") else float(row[key])
                  for key in VALIDATION_FIELDS}
        require(all(math.isfinite(value) for value in metric.values()), "Nonfinite metric")
        tn, fp, fn, tp = (metric[key] for key in COUNTS)
        require(min(tn, fp, fn, tp) >= 0 and tn + fp == 3149 and fn + tp == 1911,
                "Invalid validation confusion matrix")
        expected = {
            "accuracy": (tn + tp) / 5060, "precision": tp / (tp + fp) if tp + fp else 0.0,
            "recall": tp / (tp + fn), "f1": 2 * tp / (2 * tp + fp + fn),
            "fpr": fp / (fp + tn),
        }
        require(metric["loss"] >= 0 and all(
            math.isclose(metric[key], value, rel_tol=1e-12, abs_tol=1e-14)
            for key, value in expected.items()
        ), "Classification metrics disagree with the confusion matrix")
        history.append(metric)
    return history


def check_checkpoints(directory, manifest, config, best, last):
    model = initialize_model(config.model, config.seed)
    initial = state_hash(model.state_dict())
    require(manifest["initial_state_sha256"] == initial, "Initial model hash mismatch")

    for label, metrics, rule in (
        ("best", best, "minimum_validation_loss"), ("last", last, "last_round"),
    ):
        checkpoint = torch.load(directory / f"model_{label}.pt", map_location="cpu", weights_only=True)
        state = checkpoint["model_state_dict"]
        digest = state_hash(state)
        require(checkpoint["round"] == metrics["round"] and checkpoint["metrics"] == metrics
                and checkpoint["selection"] == rule and checkpoint["config"] == config.effective(),
                f"{label} checkpoint disagrees with the history or configuration")
        require(checkpoint["initial_state_sha256"] == initial
                and checkpoint["state_sha256"] == manifest[f"{label}_state_sha256"] == digest,
                f"{label} checkpoint state hash mismatch")
        require(all(tensor.isfinite().all() for tensor in state.values()),
                f"Nonfinite {label} checkpoint state")
        model.load_state_dict(state, strict=True)
    return sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad), \
        array_payload_bytes(ArrayRecord(model.state_dict()))


def check_telemetry(rows, payload, elapsed):
    clients = [row for row in rows if row["scope"] == "client"]
    rounds = [row for row in rows if row["scope"] == "round"]
    runs = [row for row in rows if row["scope"] == "run"]
    require((len(clients), len(rounds), len(runs), len(rows)) == (100, 20, 1, 121),
            "Unexpected telemetry counts")
    require(all(row["rss_process"] == "shared_runner" and not row["network_traffic_bytes"]
                and math.isfinite(float(row["seconds"])) and float(row["seconds"]) > 0
                and int(row["rss_before_bytes"]) > 0 and int(row["rss_after_bytes"]) > 0
                for row in rows) and len({row["pid"] for row in rows}) == 1,
            "Invalid in-process telemetry")
    run = runs[0]
    require(float(run["seconds"]) == elapsed and not run[SENT] and not run[RECEIVED],
            "Global telemetry disagrees with the report")
    require([int(row["round"]) for row in rounds] == list(range(1, ROUNDS + 1)),
            "Round telemetry is incomplete")
    for row in rounds:
        partition_rows = [client for client in clients if client["round"] == row["round"]]
        require(sorted(int(client["client_id"]) for client in partition_rows) == list(range(CLIENTS)),
                "Missing or duplicate client telemetry")
        for direction, reverse in ((SENT, RECEIVED), (RECEIVED, SENT)):
            require(all(int(client[reverse]) == payload for client in partition_rows)
                    and int(row[direction]) == sum(int(client[reverse]) for client in partition_rows),
                    "Serialized bytes disagree between client and server")

    result = {
        "elapsed_seconds": elapsed,
        "round_records": len(rounds),
        "client_records": len(clients),
        "run_records": len(runs),
        "rss_start_bytes": int(run["rss_before_bytes"]),
        "rss_end_bytes": int(run["rss_after_bytes"]),
        "rss_max_observed_bytes": max(int(row[key]) for row in rows
                                      for key in ("rss_before_bytes", "rss_after_bytes")),
        "server_sent_payload_bytes": sum(int(row[SENT]) for row in rounds),
        "server_received_payload_bytes": sum(int(row[RECEIVED]) for row in rounds),
        "network_traffic_measured": False,
    }
    for scope, scope_rows in (("round", rounds), ("client_training", clients)):
        seconds = [float(row["seconds"]) for row in scope_rows]
        for name, function in (("mean", statistics.mean), ("median", statistics.median),
                               ("min", min), ("max", max)):
            result[f"{scope}_seconds_{name}"] = function(seconds)
    return result, [float(row["seconds"]) for row in rounds]


def load_run(security_dir, run_id, protocol):
    require(re.fullmatch(r"(gru|lstm|transformer)-s(42|123|2026)-[0-9a-f]{32}", run_id),
            f"Invalid run ID: {run_id}")
    directory = security_dir / run_id
    require(directory.resolve() == directory and directory.is_dir(), f"Missing run: {run_id}")
    try:
        require(all((directory / name).is_file() and (directory / name).resolve() == directory / name
                    for name in ARTIFACTS), "Missing or linked run artifacts")
        manifest = read_json(directory / "manifest.json")
        report = read_json(directory / "report.json")
        require(manifest["status"] == report["status"] == "completed" and manifest["error"] is None,
                "Run is incomplete")
        require(manifest["run_id"] == report["run_id"] == run_id, "Run ID mismatch")
        config_file = directory / "config.json"
        effective = read_json(config_file)
        model, seed = effective["model"], effective["seed"]
        require((model, seed) in PAIRS and run_id.startswith(f"{model}-s{seed}-"),
                "Unexpected architecture/seed combination")
        config, protocol_hash = load_config(protocol, model, seed)
        require(effective == manifest["config"] == config.effective()
                and manifest["effective_config_sha256"] == sha256_file(config_file),
                "Incompatible effective configuration")
        require(manifest["protocol_config_sha256"] == protocol_hash
                and manifest["source"]["protocol_config"]["sha256"] == protocol_hash,
                "Incompatible protocol hash")
        require(report["rounds_completed"] == ROUNDS
                and effective["rounds"] == ROUNDS and effective["num_clients"] == CLIENTS
                and report["network_traffic_measured"] is False, "Unexpected run protocol")
        data = manifest["data"]
        require(data["source"] == "v2c_internal" and len(data["hashes"]) == 10
                and (data["train_windows"], data["validation_windows"], data["train_ips"],
                     data["validation_ips"], data["client_windows"])
                == (15951, 5060, 30, 7, [3413, 3311, 3076, 3076, 3075])
                and (report["train_windows"], report["validation_windows"]) == (15951, 5060),
                "Unexpected development data")
        for hashes in (data["hashes"], manifest["source"]["python_sha256"]):
            require(bool(hashes) and all(re.fullmatch("[0-9a-f]{64}", digest)
                                        for digest in hashes.values()), "Invalid provenance hash")

        history = check_history(read_csv(directory / "validation_history.csv"))
        best, last = min(history[1:], key=lambda row: row["loss"]), history[-1]
        require(report["best"] == best and report["last"] == last, "Incorrect checkpoint selection")
        require(all(report[f"{kind}_state_sha256"] == manifest[f"{kind}_state_sha256"]
                    for kind in ("best", "last")), "Report state hash mismatch")
        parameters, payload = check_checkpoints(directory, manifest, config, best, last)
        require(report["num_parameters"] == parameters, "Trainable parameter count mismatch")
        telemetry, round_seconds = check_telemetry(
            read_csv(directory / "telemetry.csv"), payload, report["elapsed_seconds"]
        )
    except (ValueError, KeyError, TypeError, RuntimeError) as error:
        raise ValueError(f"{run_id}: {error}") from error

    identity = {"run_id": run_id, "model": model, "seed": seed}
    hashes = {name: sha256_file(directory / name) for name in ARTIFACTS}
    summary = {
        **identity, "trainable_parameters": parameters, "selected_round": best["round"],
        **{f"{prefix}_{name}": metrics[name]
           for prefix, metrics in (("round0", history[0]), ("best", best), ("last", last))
           for name in (*METRICS, *COUNTS)},
        **telemetry,
        **{field: manifest[field] for field in ("protocol_config_sha256", "effective_config_sha256",
                                               "initial_state_sha256", "best_state_sha256",
                                               "last_state_sha256")},
        "best_checkpoint": f"{run_id}/model_best.pt", "last_checkpoint": f"{run_id}/model_last.pt",
        "best_checkpoint_file_sha256": hashes["model_best.pt"],
        "last_checkpoint_file_sha256": hashes["model_last.pt"],
    }
    history = [{**identity, **row, "round_seconds": seconds}
               for row, seconds in zip(history, [None, *round_seconds], strict=True)]
    return BaselineRun(summary, history, {**identity, **telemetry}, manifest, hashes)


def load_matrix(security_dir, run_ids, protocol):
    require(len(run_ids) == 9, "Provide exactly nine explicit run IDs")
    require(len(set(run_ids)) == 9, "Duplicate run ID")
    runs = [load_run(security_dir, run_id, protocol) for run_id in run_ids]
    observed = {(run.summary["model"], run.summary["seed"]) for run in runs}
    require(observed == PAIRS, "Missing or duplicate architecture/seed combinations")
    reference = runs[0].manifest
    common = {key: val for key, val in reference["config"].items()
              if key not in {"model", "seed", "model_arguments"}}
    for run in runs:
        current = run.manifest
        comparable = {key: val for key, val in current["config"].items()
                      if key not in {"model", "seed", "model_arguments"}}
        require(comparable == common, "Common configuration differs")
        require(current["data"] == reference["data"], "Incompatible data or partition hashes")
        require(current["source"] == reference["source"]
                and current["git"]["commit"] == reference["git"]["commit"], "Incompatible code provenance")
        require(current["runtime"] == reference["runtime"], "Incompatible runtime provenance")
    return sorted(runs, key=lambda run: (MODELS.index(run.summary["model"]), run.summary["seed"]))


def aggregate_runs(runs):
    rows = []
    for model in MODELS:
        members = [run.summary for run in runs if run.summary["model"] == model]
        for stage, prefix in (("selected", "best"), ("last", "last")):
            for metric in (*METRICS, "elapsed_seconds", "server_sent_payload_bytes",
                           "server_received_payload_bytes"):
                key = f"{prefix}_{metric}" if metric in METRICS else metric
                values = [run[key] for run in members]
                rows.append(dict(model=model, checkpoint=stage, metric=metric,
                                 mean=statistics.mean(values), sample_std=statistics.stdev(values),
                                 minimum=min(values), maximum=max(values), n=len(values)))
    return rows


def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def consolidate(security_dir, run_ids, protocol, output_name):
    from src.evaluation.plot_security_baselines import plot_baselines

    security_dir = security_dir.resolve(strict=True)
    require(re.fullmatch(r"baseline-[a-z0-9][a-z0-9_-]{0,70}", output_name),
            "Invalid baseline output name")
    destination = security_dir / output_name
    if destination.exists():
        raise FileExistsError(destination)
    runs = load_matrix(security_dir, run_ids, protocol)
    rows = [run.summary for run in runs]
    summary = aggregate_runs(runs)
    history = [row for run in runs for row in run.history]
    destination.mkdir(exist_ok=False)
    write_csv(destination / "baseline_runs.csv", rows)
    write_csv(destination / "baseline_summary.csv", summary)
    write_json(destination / "baseline_summary.json", {
        "scope": "internal_validation", "sample_std_ddof": 1, "summary": summary,
    })
    write_csv(destination / "baseline_round_history.csv", history)
    write_csv(destination / "baseline_telemetry_summary.csv", [run.telemetry for run in runs])
    plot_baselines(destination, rows, history)
    with (destination / "README.md").open("x", encoding="utf-8") as stream:
        stream.write("""# Referências benignas · Fase 1A.2

As nove execuções abrangem GRU, LSTM e Transformer nas seeds 42, 123 e 2026. A avaliação é exclusivamente a validação interna V2-C. A ronda selecionada minimiza a BCE de validação entre as rondas 1–20. A ronda final é sempre a 20.

Os CSV individuais mantêm a precisão dos valores originais. A tabela agregada tem média, desvio-padrão amostral, mínimo, máximo e número de seeds para cada arquitetura e tipo de checkpoint. Tempos e bytes são custos da execução completa e aparecem com os mesmos valores nas duas categorias. As bandas das curvas representam ±1 desvio-padrão amostral entre seeds.

RSS corresponde ao processo partilhado. Os bytes referem-se aos tensores serializados em cada direção e o tráfego de rede fica por medir. Os gráficos estão em PDF vetorial e PNG de 300 dpi. O manifesto liga os ficheiros consolidados aos sete artefactos de cada execução por SHA-256.

Interpretação e protocolo em [phase-1a-baselines.md](../../../docs/experiments/phase-1a-baselines.md).
""")
    reference = runs[0].manifest
    write_json(destination / "baseline_manifest.json", {
        "schema_version": 1,
        "status": "completed",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "consolidation": output_name,
        "run_ids": list(run_ids),
        "run_artifacts_sha256": {run.summary["run_id"]: run.artifact_hashes for run in runs},
        "source": reference["source"],
        "data": reference["data"],
        "runtime": reference["runtime"],
        "git_at_run": {run.summary["run_id"]: run.manifest["git"] for run in runs},
        "consolidator_sha256": {
            name: sha256_file(Path(__file__).with_name(name))
            for name in ("consolidate_security_baselines.py", "plot_security_baselines.py")
        },
        "counts": {"runs": 9, "rounds": 180, "local_training": 900, "validation": 189, "checkpoints": 18},
        "output_sha256": {p.relative_to(destination).as_posix(): sha256_file(p)
                          for p in sorted(destination.rglob("*")) if p.is_file()},
    })
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", action="append", required=True, help="Specify exactly nine times")
    parser.add_argument("--output-name", default="baseline-matrix-v1")
    args = parser.parse_args()
    destination = consolidate(ROOT / "results/security", args.run_id,
                              ROOT / "configs/security_experiments.json", args.output_name)
    print(destination.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()

