"""Run local client-start availability experiments with the Phase 1A training protocol."""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
from time import perf_counter, sleep
from uuid import uuid4

from flwr.app import ArrayRecord
import torch

from src.evaluation.compare_security_robustness import load_references
from src.federated import run_experiment as base
from src.federated.local_training import EXAMPLES_KEY, train_client
from src.federated.startup_conditions import (
    EVENT_FIELDS, STARTUP_DEFINITIONS, STARTUP_PROFILE_IDS, STARTUP_RUNNER,
    load_condition, parse_condition_source,
)
from src.federated.telemetry import TELEMETRY_FIELDS, array_payload_bytes, process_rss, record
from src.models.factory import initialize_model, state_hash


CONDITION_CONFIG = base.ROOT / "configs/phase_1b_conditions.json"
CONDITION_SOURCE = STARTUP_RUNNER


def wait_for_start(condition, schedule, round_id, client_id, events):
    if (round_id, client_id) in schedule:
        delay = condition.wait_ms / 1000
        start = perf_counter()
        sleep(delay)
        events.writerow({
            "round": round_id, "client_id": client_id, "event": condition.event,
            "attempts": 2 if condition.event == "temporary_unavailability" else 1,
            "scheduled_wait_seconds": delay, "observed_wait_seconds": perf_counter() - start,
        })


def train_round(model, config, data, round_id, condition, schedule, telemetry, events):
    start, rss = perf_counter(), process_rss()
    global_arrays = ArrayRecord(model.state_dict())
    download_bytes = array_payload_bytes(global_arrays)
    updates = []
    upload_bytes = 0
    for client_id, indices in enumerate(data.partitions):
        wait_for_start(condition, schedule, round_id, client_id, events)
        update = train_client(config, global_arrays, data.train.x[indices],
                              data.train.y[indices], round_id, client_id)
        updates.append(update)
        size = array_payload_bytes(update["arrays"])
        upload_bytes += size
        metrics = update["metrics"]
        telemetry.writerow(record(
            "client", metrics["training_seconds"], metrics["rss_before"],
            metrics["rss_after"], round_id=round_id, client_id=client_id,
            sent=size, received=download_bytes,
        ))

    arrays = base.AGGREGATORS[config.aggregation](updates, EXAMPLES_KEY)
    model.load_state_dict(arrays.to_torch_state_dict(), strict=True)
    validation = base.evaluate(model, data.validation, config, round_id)
    telemetry.writerow(record(
        "round", perf_counter() - start, rss, process_rss(),
        round_id=round_id, sent=download_bytes * len(updates), received=upload_bytes,
    ))
    return validation


def collect(directory, config, data, model, initial_hash, condition, schedule, started, started_rss):
    with (
        (directory / "validation_history.csv").open("x", encoding="utf-8", newline="") as history_file,
        (directory / "telemetry.csv").open("x", encoding="utf-8", newline="") as telemetry_file,
        (directory / "condition_events.csv").open("x", encoding="utf-8", newline="") as event_file,
    ):
        history = csv.DictWriter(history_file, fieldnames=base.VALIDATION_FIELDS)
        telemetry = csv.DictWriter(telemetry_file, fieldnames=TELEMETRY_FIELDS)
        events = csv.DictWriter(event_file, fieldnames=EVENT_FIELDS)
        for writer in (history, telemetry, events):
            writer.writeheader()
        history.writerow(base.evaluate(model, data.validation, config, 0))
        best = None
        for round_id in range(1, config.rounds + 1):
            last = train_round(model, config, data, round_id, condition, schedule, telemetry, events)
            history.writerow(last)
            if best is None or last["loss"] < best["loss"]:
                best = last
                best_hash = base.save_checkpoint(directory / "model_best.pt", model, config, best,
                                                 "minimum_validation_loss", initial_hash)
            for stream in (history_file, telemetry_file, event_file):
                stream.flush()
        last_hash = base.save_checkpoint(directory / "model_last.pt", model, config, last,
                                         "last_round", initial_hash)
        elapsed = perf_counter() - started
        telemetry.writerow(record("run", elapsed, started_rss, process_rss()))
    return {
        "status": "completed", "rounds_completed": config.rounds,
        "train_windows": len(data.train.y), "validation_windows": len(data.validation.y),
        "num_parameters": sum(parameter.numel() for parameter in model.parameters()),
        "elapsed_seconds": elapsed, "best": best, "last": last,
        "best_state_sha256": best_hash, "last_state_sha256": last_hash,
        "network_traffic_measured": False, "condition_events": len(schedule),
    }


def execute_experiment(root, config, protocol_hash, reference, condition,
                       *, data_loader=base.load_development_data, condition_source=CONDITION_CONFIG):
    started, started_rss = perf_counter(), process_rss()
    source_path = condition_source.resolve(strict=True).relative_to(base.ROOT).as_posix()
    definition_bytes = condition_source.read_bytes()
    if parse_condition_source(definition_bytes, condition.name) != condition:
        raise ValueError("Condition source does not match the requested profile")
    schedule = condition.schedule(config.rounds, config.num_clients)
    runtime = base.runtime_snapshot()
    expected = reference.manifest
    if (config.effective() != expected["config"] or protocol_hash != expected["protocol_config_sha256"]
            or runtime != expected["runtime"]):
        raise ValueError("Incompatible reference protocol or runtime")
    sources = base.source_snapshot(base.ROOT, base.DEFAULT_CONFIG, protocol_hash)
    if sources != expected["source"]:
        raise ValueError("Original protocol or code does not match the archived reference")
    for name in (CONDITION_SOURCE, STARTUP_DEFINITIONS):
        sources["python_sha256"][name] = sha256((base.ROOT / name).read_bytes()).hexdigest()

    data = data_loader(root)
    base.validate_data(data, base.model_arguments(config.model)["input_size"], config.num_clients)
    data_manifest = {
        "source": data.source, "hashes": data.hashes, "train_windows": len(data.train.y),
        "validation_windows": len(data.validation.y), "train_ips": len(set(data.train.ips)),
        "validation_ips": len(set(data.validation.ips)),
        "client_windows": [len(indices) for indices in data.partitions],
    }
    if data_manifest != expected["data"]:
        raise ValueError("Data or partition hashes differ from the archived reference")

    run_id = f"{config.model}-s{config.seed}-{uuid4().hex}"
    directory = base.allocate_run(root, run_id)
    manifest_path = directory / "manifest.json"
    manifest = base.make_manifest(run_id, config, protocol_hash)
    base.write_json(manifest_path, manifest)
    try:
        manifest.update(git=base.git_snapshot(root), source=sources, runtime=runtime, data=data_manifest)
        manifest["effective_config_sha256"] = base.write_json(directory / "config.json", manifest["config"])
        effective = condition.effective()
        condition_hash = base.write_json(directory / "condition.json", effective)
        with (directory / "condition_source.json").open("xb") as snapshot:
            snapshot.write(definition_bytes)
        manifest["condition"] = {
            "artifact_schema_version": 2,
            "definition_source": {"path": source_path, "sha256": sha256(definition_bytes).hexdigest()},
            "configuration": effective, "configuration_sha256": condition_hash,
            "schedule": [{"round": r, "client_id": c} for r, c in sorted(schedule)],
        }
        manifest["comparison"] = {
            "schema_version": 1, "baseline_run_id": reference.summary["run_id"],
            "baseline_manifest_sha256": reference.artifact_hashes["manifest.json"],
            "condition_id": condition.name, "condition_protocol_sha256": condition_hash,
        }

        threads = torch.get_num_threads()
        deterministic = torch.are_deterministic_algorithms_enabled()
        warn_only = torch.is_deterministic_algorithms_warn_only_enabled()
        try:
            torch.set_num_threads(1)
            torch.use_deterministic_algorithms(True)
            with torch.random.fork_rng(devices=[]):
                model = initialize_model(config.model, config.seed)
                initial_hash = state_hash(model.state_dict())
                if initial_hash != expected["initial_state_sha256"]:
                    raise ValueError("Initial state differs from the archived reference")
                manifest["initial_state_sha256"] = initial_hash
                base.write_json(manifest_path, manifest)
                report = collect(directory, config, data, model, initial_hash, condition, schedule,
                                 started, started_rss)
        finally:
            torch.use_deterministic_algorithms(deterministic, warn_only=warn_only)
            torch.set_num_threads(threads)
        base.write_json(directory / "report.json", {"run_id": run_id, **report})
        manifest["best_state_sha256"] = report["best_state_sha256"]
        manifest["last_state_sha256"] = report["last_state_sha256"]
        manifest["condition"]["event_log_sha256"] = sha256((directory / "condition_events.csv").read_bytes()).hexdigest()
        manifest["status"] = "completed"
    except BaseException as error:
        manifest["status"] = "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "error"
        manifest["error"] = {"type": type(error).__name__}
        raise
    finally:
        manifest["finished_at"] = base.utc_now()
        base.write_json(manifest_path, manifest)
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--condition", default="benign",
                        choices=STARTUP_PROFILE_IDS)
    parser.add_argument("--baseline-run-id", required=True, help="Archived GRU seed 42 ID")
    args = parser.parse_args()
    protocol = base.DEFAULT_CONFIG
    config, protocol_hash = base.load_config(protocol, "gru", 42)
    condition = load_condition(CONDITION_CONFIG, args.condition)
    references = load_references(base.ROOT / "results/security", protocol)
    if args.baseline_run_id not in references:
        parser.error("Choose the explicit ID of the archived GRU seed 42 baseline")
    reference = references[args.baseline_run_id]
    directory = execute_experiment(base.ROOT, config, protocol_hash, reference, condition)
    print(directory.relative_to(base.ROOT).as_posix())


if __name__ == "__main__":
    main()
