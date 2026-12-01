"""Run one predeclared benign Phase 2B aggregation experiment."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from flwr.app import ArrayRecord
from flwr.serverapp.strategy.strategy_utils import aggregate_arrayrecords
import torch

from src.evaluation.compare_security_robustness import REFERENCE_MANIFEST, load_references
from src.federated import run_experiment as base
from src.federated.contribution_validation import (
    MINIMUM_QUORUM, WEIGHT_KEY, Contribution, RoundContract, TensorSpec, tensor_issues, validate_contribution,
)
from src.federated.local_training import train_client
from src.federated.robust_aggregation import AggregationSpec, aggregate_coordinates
from src.federated.telemetry import TELEMETRY_FIELDS, array_payload_bytes, process_rss, record
from src.models.factory import initialize_model, state_hash


PLAN = base.ROOT / "configs/phase_2b_aggregation_utility.json"
SOURCE_FILES = (
    "src/federated/run_aggregation_experiment.py",
    "src/federated/robust_aggregation.py",
    "src/federated/contribution_validation.py",
    "src/evaluation/audit_aggregation_experiment.py",
)
TIMING_FIELDS = (
    "round", "local_wall_seconds", "local_training_seconds", "server_broadcast_encode_seconds",
    "input_decode_seconds", "validation_seconds", "aggregation_seconds",
    "output_decode_seconds", "output_validation_seconds", "evaluation_seconds", "round_seconds",
    "rss_before_bytes", "rss_after_bytes", "logical_bytes_per_direction",
    "encoded_tensor_bytes_observed",
)


class RoundRefused(RuntimeError):
    pass


def load_plan(path=PLAN):
    raw = path.read_bytes()
    plan = json.loads(raw)
    if (plan["schema_version"] != 1 or plan["models"] != ["gru", "lstm", "transformer"]
            or plan["seeds"] != [42, 123, 2026] or plan["required_accepted_clients"] != 5
            or len(set(plan["references"])) != 9
            or plan["candidate_order"] != ["coordinate_median", "trimmed_mean"]
            or plan["strategies"] != {
                "fedavg": {"trim_count": None, "weighting": "num_examples"},
                "coordinate_median": {"trim_count": None, "weighting": "uniform"},
                "trimmed_mean": {"trim_count": 1, "weighting": "uniform"},
            }):
        raise ValueError("Phase 2B plan differs from the frozen design")
    return plan, sha256(raw).hexdigest()


def strategy_config(plan, name):
    return {"schema_version": 1, "strategy": name, **plan["strategies"][name]}


def reference_set(root, plan):
    security = root / "results/security"
    if sha256((security / REFERENCE_MANIFEST).read_bytes()).hexdigest() != plan["reference_archive_sha256"]:
        raise ValueError("Phase 1A archive differs from the frozen plan")
    references = load_references(security, base.DEFAULT_CONFIG)
    if set(references) != set(plan["references"]):
        raise ValueError("Unexpected baseline reference IDs")
    return references


def data_manifest(data):
    return {
        "source": data.source, "hashes": data.hashes, "train_windows": len(data.train.y),
        "validation_windows": len(data.validation.y), "train_ips": len(set(data.train.ips)),
        "validation_ips": len(set(data.validation.ips)),
        "client_windows": [len(indices) for indices in data.partitions],
    }


def tensor_specs(model):
    state = model.state_dict()
    specs = tuple(TensorSpec(name, tuple(tensor.shape), tensor.dtype) for name, tensor in state.items())
    if tensor_issues(state, specs):
        raise ValueError("Complete model state is incompatible with the tensor contract")
    return specs


def train_round(model, config, data, round_id, strategy, specs, telemetry, audit_log):
    start, rss = perf_counter(), process_rss()
    n = config.num_clients
    contract = RoundContract(round_id, config.model,
                             tuple((str(i), len(partition)) for i, partition in enumerate(data.partitions)), specs)
    audit = {"round": round_id, "strategy": strategy.strategy, "expected": list(range(n)),
             "received": [], "accepted": [], "rejected": [], "status": "error", "stage": "broadcast"}
    model_updated = False
    try:
        if tensor_issues(model.state_dict(), contract.tensors):
            raise RoundRefused("invalid_previous_state")
        tick = perf_counter()
        global_arrays = ArrayRecord(model.state_dict())
        broadcast = perf_counter() - tick
        payload = array_payload_bytes(global_arrays)
        logical_bytes = sum(x.numel() * x.element_size() for x in model.state_dict().values())
        encoded_bytes = payload
        local_wall = local_training = decode = validation = 0.0
        records, accepted, seen = [], [], set()
        for i, indices in enumerate(data.partitions):
            audit["stage"] = "local_training"
            tick = perf_counter()
            reply = train_client(config, global_arrays, data.train.x[indices], data.train.y[indices], round_id, i)
            local_wall += perf_counter() - tick
            audit["received"].append(i)
            stats = reply["metrics"]
            local_training += stats["training_seconds"]
            send_bytes = array_payload_bytes(reply["arrays"])
            encoded_bytes += send_bytes
            audit["stage"] = "contribution_validation"
            tick = perf_counter()
            state = reply["arrays"].to_torch_state_dict()
            decode += perf_counter() - tick
            tick = perf_counter()
            item = Contribution(str(i), round_id, config.model, state, stats[WEIGHT_KEY])
            decision = validate_contribution(item, contract, seen)
            validation += perf_counter() - tick
            if decision.accepted:
                seen.add(str(i))
                audit["accepted"].append(i)
                records.append(reply)
                accepted.append(item)
            else:
                audit["rejected"].append({"client": i, "reasons": [issue.code for issue in decision.issues]})
            telemetry.writerow(record("client", stats["training_seconds"], stats["rss_before"],
                                      stats["rss_after"], round_id=round_id, client_id=i,
                                      sent=send_bytes, received=payload))
        audit["stage"] = "round_policy"
        if len(accepted) < MINIMUM_QUORUM:
            raise RoundRefused("insufficient_quorum")
        if len(accepted) != n:
            raise RoundRefused("unexpected_rejection")
        if len(accepted) < strategy.mathematical_minimum:
            raise RoundRefused("insufficient_contributions")

        audit["stage"] = "aggregation"
        tick = perf_counter()
        if strategy.strategy == "fedavg":
            output = aggregate_arrayrecords(records, WEIGHT_KEY)
            aggregation = perf_counter() - tick
            encoded_bytes += array_payload_bytes(output)
            tick = perf_counter()
            state = output.to_torch_state_dict()
            output_decode = perf_counter() - tick
        else:
            state = aggregate_coordinates(contract, accepted, strategy)
            aggregation = perf_counter() - tick
            output_decode = 0.0
        audit["stage"] = "output_validation"
        tick = perf_counter()
        issues = tensor_issues(state, contract.tensors)
        output_validation = perf_counter() - tick
        if issues:
            audit["output_issues"] = [issue.code for issue in issues]
            raise RoundRefused("invalid_aggregate")
        audit["stage"] = "evaluation"
        model_updated = True
        model.load_state_dict(state, strict=True)
        tick = perf_counter()
        metrics = base.evaluate(model, data.validation, config, round_id)
        evaluation = perf_counter() - tick
        elapsed, final_rss = perf_counter() - start, process_rss()
        telemetry.writerow(record("round", elapsed, rss, final_rss, round_id=round_id,
                                  sent=payload * n, received=sum(array_payload_bytes(r["arrays"]) for r in records)))
        audit.update(status="completed", stage="completed")
        return metrics, dict(zip(TIMING_FIELDS, (
            round_id, local_wall, local_training, broadcast, decode, validation, aggregation,
            output_decode, output_validation, evaluation, elapsed, rss, final_rss, logical_bytes*n, encoded_bytes,
        ), strict=True))
    except BaseException as error:
        if model_updated:
            model.load_state_dict(global_arrays.to_torch_state_dict(), strict=True)
        audit["status"] = str(error) if isinstance(error, RoundRefused) else "error"
        audit["error_type"] = type(error).__name__
        raise
    finally:
        audit_log.write(json.dumps(audit, allow_nan=False) + "\n")
        audit_log.flush()


def collect(directory, config, data, model, initial_hash, strategy, specs, started, started_rss):
    with (
        (directory / "validation_history.csv").open("x", encoding="utf-8", newline="") as history_file,
        (directory / "telemetry.csv").open("x", encoding="utf-8", newline="") as telemetry_file,
        (directory / "round_audit.jsonl").open("x", encoding="utf-8") as audit_file,
        (directory / "round_telemetry.csv").open("x", encoding="utf-8", newline="") as timing_file,
    ):
        history = csv.DictWriter(history_file, fieldnames=base.VALIDATION_FIELDS)
        telemetry = csv.DictWriter(telemetry_file, fieldnames=TELEMETRY_FIELDS)
        timing = csv.DictWriter(timing_file, fieldnames=TIMING_FIELDS)
        for writer in (history, telemetry, timing):
            writer.writeheader()
        last = base.evaluate(model, data.validation, config, 0)
        history.writerow(last)
        best = None
        for round_id in range(1, config.rounds + 1):
            try:
                current, timings = train_round(model, config, data, round_id, strategy, specs, telemetry, audit_file)
            except BaseException:
                base.save_checkpoint(directory / "model_previous.pt", model, config, last,
                                     "previous_valid_round", initial_hash)
                raise
            last = current
            history.writerow(last)
            timing.writerow(timings)
            if best is None or last["loss"] < best["loss"]:
                best = last
                best_hash = base.save_checkpoint(directory / "model_best.pt", model, config, best,
                                                 "minimum_validation_loss", initial_hash)
            for stream in (history_file, telemetry_file, timing_file):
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
        "aggregation_strategy": strategy.strategy, "network_traffic_measured": False,
    }


def execute(root, config, protocol_hash, reference, strategy_record, plan_hash,
            *, data_loader=base.load_development_data):
    started, started_rss = perf_counter(), process_rss()
    expected = reference.manifest
    runtime = base.runtime_snapshot()
    if (config.effective() != expected["config"] or protocol_hash != expected["protocol_config_sha256"]
            or runtime != expected["runtime"]):
        raise ValueError("Incompatible reference protocol or runtime")
    sources = base.source_snapshot(base.ROOT, base.DEFAULT_CONFIG, protocol_hash)
    if sources != expected["source"]:
        raise ValueError("Common code differs from the archived reference")
    for name in SOURCE_FILES:
        sources["python_sha256"][name] = sha256((base.ROOT / name).read_bytes()).hexdigest()
    data = data_loader(root)
    base.validate_data(data, base.model_arguments(config.model)["input_size"], config.num_clients)
    provenance = data_manifest(data)
    if provenance != expected["data"]:
        raise ValueError("Data or partition hashes differ from the archived reference")

    run_id = f"{config.model}-s{config.seed}-{uuid4().hex}"
    directory = base.allocate_run(root, run_id)
    path = directory / "manifest.json"
    manifest = base.make_manifest(run_id, config, protocol_hash)
    base.write_json(path, manifest)
    try:
        manifest.update(git=base.git_snapshot(root), source=sources, runtime=runtime, data=provenance)
        manifest["effective_config_sha256"] = base.write_json(directory / "config.json", manifest["config"])
        strategy_hash = base.write_json(directory / "strategy.json", strategy_record)
        manifest["aggregation_experiment"] = {
            "schema_version": 1, "plan_sha256": plan_hash,
            "configuration": strategy_record, "configuration_sha256": strategy_hash,
        }
        manifest["comparison"] = {
            "schema_version": 1, "baseline_run_id": reference.summary["run_id"],
            "baseline_manifest_sha256": reference.artifact_hashes["manifest.json"],
            "condition_id": strategy_record["strategy"], "condition_protocol_sha256": strategy_hash,
        }
        spec = AggregationSpec(strategy_record["strategy"], strategy_record["trim_count"])
        threads = torch.get_num_threads()
        deterministic = torch.are_deterministic_algorithms_enabled()
        warn_only = torch.is_deterministic_algorithms_warn_only_enabled()
        try:
            torch.set_num_threads(1)
            torch.use_deterministic_algorithms(True)
            with torch.random.fork_rng(devices=[]):
                model = initialize_model(config.model, config.seed)
                specs = tensor_specs(model)
                initial_hash = state_hash(model.state_dict())
                if initial_hash != expected["initial_state_sha256"]:
                    raise ValueError("Initial state differs from the archived reference")
                manifest["initial_state_sha256"] = initial_hash
                base.write_json(path, manifest)
                report = collect(directory, config, data, model, initial_hash, spec, specs, started, started_rss)
        finally:
            torch.use_deterministic_algorithms(deterministic, warn_only=warn_only)
            torch.set_num_threads(threads)
        base.write_json(directory / "report.json", {"run_id": run_id, **report})
        manifest["best_state_sha256"] = report["best_state_sha256"]
        manifest["last_state_sha256"] = report["last_state_sha256"]
        manifest["aggregation_experiment"]["artifact_sha256"] = {
            name: sha256((directory / name).read_bytes()).hexdigest()
            for name in ("strategy.json", "round_audit.jsonl", "round_telemetry.csv")
        }
        manifest["status"] = "completed"
    except BaseException as error:
        manifest["status"] = "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "error"
        manifest["error"] = {"type": type(error).__name__}
        raise
    finally:
        manifest["finished_at"] = base.utc_now()
        base.write_json(path, manifest)
    return directory


def main():
    from src.evaluation.audit_aggregation_experiment import audit_candidate

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("gru", "lstm", "transformer"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--strategy", choices=("fedavg", "coordinate_median", "trimmed_mean"), required=True)
    parser.add_argument("--baseline-run-id", required=True)
    args = parser.parse_args()
    plan, plan_hash = load_plan()
    references = reference_set(base.ROOT, plan)
    reference = references.get(args.baseline_run_id)
    if reference is None or (reference.summary["model"], reference.summary["seed"]) != (args.model, args.seed):
        parser.error("Choose the explicit ID of the matching archived baseline")
    if args.strategy == "fedavg" and (args.model, args.seed) != ("gru", 42):
        parser.error("FedAvg is reserved for the GRU seed 42 control")
    config, protocol_hash = base.load_config(base.DEFAULT_CONFIG, args.model, args.seed)
    directory = execute(base.ROOT, config, protocol_hash, reference,
                        strategy_config(plan, args.strategy), plan_hash)
    audit_candidate(directory, references, plan, plan_hash, recheck_inference=True)
    print(directory.relative_to(base.ROOT).as_posix())


if __name__ == "__main__":
    main()
