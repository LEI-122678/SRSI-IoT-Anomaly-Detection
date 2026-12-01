"""Audit one completed Phase 2B run against its immutable FedAvg reference."""

import json
import math
from pathlib import Path

import torch

from src.evaluation.compare_security_robustness import validate_pair
from src.evaluation.consolidate_security_baselines import load_run, read_csv, read_json, require, sha256_file
from src.federated import run_experiment as base
from src.federated.run_aggregation_experiment import SOURCE_FILES, TIMING_FIELDS, strategy_config, tensor_specs
from src.models.factory import initialize_model


EXTRA = ("strategy.json", "round_audit.jsonl", "round_telemetry.csv")


def verify_metadata(directory, run, declaration, plan, plan_hash):
    details = run.manifest.get("aggregation_experiment")
    require(isinstance(details, dict) and details.get("schema_version") == 1
            and details.get("plan_sha256") == plan_hash, "Missing or incompatible Phase 2B plan")
    kind = declaration["condition_id"]
    require(kind in plan["strategies"], "Unexpected aggregation strategy")
    expected = strategy_config(plan, kind)
    require(details["configuration"] == expected == read_json(directory/"strategy.json"),
            "Unexpected effective aggregation strategy")
    hashes = details["artifact_sha256"]
    require(set(hashes) == set(EXTRA), "Unexpected aggregation artifacts")
    for name in EXTRA:
        path = directory / name
        require(path.is_file() and path.resolve() == path and sha256_file(path) == hashes[name],
                f"Aggregation artifact missing or different: {name}")
    require(hashes["strategy.json"] == details["configuration_sha256"] == declaration["condition_protocol_sha256"],
            "Aggregation strategy hash differs")
    for name in SOURCE_FILES:
        require(run.manifest["source"]["python_sha256"][name] == sha256_file(base.ROOT/name),
                f"Unverified Phase 2B source: {name}")
    return expected, hashes


def check_rounds(directory, strategy, plan):
    rows = [json.loads(line) for line in (directory/"round_audit.jsonl").read_text(encoding="utf-8").splitlines()]
    require([row["round"] for row in rows] == list(range(1,21)), "Incomplete round audit")
    clients = list(range(plan["required_accepted_clients"]))
    require(all(row["strategy"] == strategy["strategy"] and row["status"] == row["stage"] == "completed"
                and row["expected"] == row["received"] == row["accepted"] == clients and not row["rejected"]
                for row in rows), "Unexpected benign client acceptance or round failure")

    legacy = {row["round"]: row for row in read_csv(directory/"telemetry.csv") if row["scope"] == "round"}
    timings = read_csv(directory/"round_telemetry.csv")
    require([int(row["round"]) for row in timings] == list(range(1,21)), "Incomplete round timings")
    for row in timings:
        require(tuple(row) == TIMING_FIELDS and all(
            math.isfinite(float(value)) and float(value) >= 0 for value in row.values()), "Invalid telemetry")
        original = legacy[row["round"]]
        count = len(clients)
        payload = int(original["parameters_sent_payload_bytes"]) // count
        more = int(strategy["strategy"] == "fedavg")
        require(float(row["round_seconds"]) == float(original["seconds"])
                and int(row["rss_before_bytes"]) == int(original["rss_before_bytes"])
                and int(row["rss_after_bytes"]) == int(original["rss_after_bytes"])
                and 0 < int(row["logical_bytes_per_direction"]) <= payload * count
                and int(row["encoded_tensor_bytes_observed"]) == payload*(1 + count + more),
                "Inconsistent round cost accounting")
    return timings


def check_inference(directory, run):
    config, _ = base.load_config(base.DEFAULT_CONFIG, run.summary["model"], run.summary["seed"])
    data = base.load_development_data(base.ROOT)
    require(data.hashes == run.manifest["data"]["hashes"], "Validation data has changed")
    threads = torch.get_num_threads()
    deterministic = torch.are_deterministic_algorithms_enabled()
    warn_only = torch.is_deterministic_algorithms_warn_only_enabled()
    try:
        torch.set_num_threads(1)
        torch.use_deterministic_algorithms(True)
        model = initialize_model(config.model, config.seed)
        tensor_specs(model)
        for label in ("best", "last"):
            checkpoint = torch.load(directory/f"model_{label}.pt", map_location="cpu", weights_only=True)
            model.load_state_dict(checkpoint["model_state_dict"], strict=True)
            observed = base.evaluate(model, data.validation, config, checkpoint["round"])
            require(observed == checkpoint["metrics"], f"Validation inference differs for {label} checkpoint")
    finally:
        torch.use_deterministic_algorithms(deterministic, warn_only=warn_only)
        torch.set_num_threads(threads)


def audit_candidate(directory, references, plan, plan_hash, *, recheck_inference=False):
    directory = Path(directory).resolve(strict=True)
    require(directory.name not in references, "Candidate ID belongs to an archived run")
    run = load_run(directory.parent, directory.name, base.DEFAULT_CONFIG)
    reference, declaration = validate_pair(run, references)
    strategy, hashes = verify_metadata(directory, run, declaration, plan, plan_hash)
    timings = check_rounds(directory, strategy, plan)
    if strategy["strategy"] == "fedavg":
        reference_path = base.ROOT/"results/security"/reference.summary["run_id"]
        require((run.summary["model"], run.summary["seed"]) == ("gru", 42),
                "Unexpected FedAvg control")
        require((directory/"validation_history.csv").read_bytes()
                == (reference_path/"validation_history.csv").read_bytes()
                and all(run.manifest[key] == reference.manifest[key]
                        for key in ("initial_state_sha256", "best_state_sha256", "last_state_sha256")),
                "FedAvg equivalence failed; stop before alternatives")
    if recheck_inference:
        check_inference(directory, run)
    return run, reference, strategy, hashes, timings
