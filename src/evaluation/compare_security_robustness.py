"""Audit and compare completed local validation runs against the Phase 1A archive."""

import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path, PurePosixPath
import re
from statistics import mean, stdev

from src.evaluation.consolidate_security_baselines import (
    ROOT, SEEDS, load_matrix, load_run, read_json, require, sha256_file, write_csv, write_json,
)

from src.federated.startup_conditions import (
    EVENT_FIELDS, STARTUP_PROFILE_IDS, STARTUP_RUNNER, parse_condition_source, parse_effective_condition,
)


REFERENCE_MANIFEST = "baseline-matrix-v1/baseline_manifest.json"
METRICS = {"f1": "pp", "recall": "pp", "fpr": "pp", "accuracy": "pp", "loss": "BCE"}
COSTS = {"elapsed_seconds": "s", "server_sent_payload_bytes": "bytes",
         "server_received_payload_bytes": "bytes"}


def load_references(security_dir, protocol):
    archive = read_json(security_dir / REFERENCE_MANIFEST)
    require(archive["status"] == "completed", "Phase 1A reference matrix is incomplete")
    runs = load_matrix(security_dir, archive["run_ids"], protocol)
    expected = archive["run_artifacts_sha256"]
    references = {run.summary["run_id"]: run for run in runs}
    require(expected == {run_id: run.artifact_hashes for run_id, run in references.items()},
            "Phase 1A reference artifacts do not match the archive")
    return references


def validate_pair(candidate, references):
    declaration = candidate.manifest.get("comparison")
    require(isinstance(declaration, dict), "Candidate is missing its comparison declaration")
    require(type(declaration.get("schema_version")) is int and declaration["schema_version"] == 1,
            "Unsupported comparison protocol version")

    require(set(declaration) == {"schema_version", "baseline_run_id", "baseline_manifest_sha256",
                                 "condition_id", "condition_protocol_sha256"},
            "Unexpected comparison declaration fields")
    reference_id = declaration.get("baseline_run_id")
    require(isinstance(reference_id, str) and reference_id in references,
            "Candidate must identify an archived Phase 1A reference")
    reference = references[reference_id]
    require(candidate.summary["run_id"] != reference_id, "A run cannot be compared against itself")
    require(declaration.get("baseline_manifest_sha256") == reference.artifact_hashes["manifest.json"],
            "Archived reference manifest hash differs")

    condition = declaration.get("condition_id")
    require(isinstance(condition, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,49}", condition),
            "Invalid condition identifier")
    condition_hash = declaration.get("condition_protocol_sha256")
    require(isinstance(condition_hash, str) and re.fullmatch(r"[0-9a-f]{64}", condition_hash),
            "Invalid condition protocol hash")

    for key in ("model", "seed"):
        require(candidate.summary[key] == reference.summary[key], f"Pair {key} mismatch")
    for key, label in (
        ("initial_state_sha256", "initial state hash"),
        ("data", "data or partition provenance"),
        ("protocol_config_sha256", "training protocol hash"),
        ("config", "effective training configuration"),
        ("runtime", "runtime provenance"),
    ):
        require(candidate.manifest[key] == reference.manifest[key], f"Pair {label} mismatch")

    baseline_source, candidate_source = reference.manifest["source"], candidate.manifest["source"]
    for key in ("protocol_document_sha256", "requirements_sha256"):
        require(candidate_source[key] == baseline_source[key], f"Pair source {key} mismatch")
    require(all(candidate_source["python_sha256"].get(name) == digest
                for name, digest in baseline_source["python_sha256"].items()),
            "Pair common code provenance mismatch")
    reference_rounds = [row["round"] for row in reference.history]
    candidate_rounds = [row["round"] for row in candidate.history]
    require(reference_rounds == candidate_rounds == list(range(21)), "Pair round sequence mismatch")
    require(all(candidate.history[0][metric] == reference.history[0][metric] for metric in METRICS),
            "Pair round-zero metrics mismatch")
    return reference, declaration


def read_hashed_condition_file(directory, name, expected):
    path = directory / name
    require(path.is_file() and path.resolve() == path, f"Missing or linked condition artifact: {name}")
    contents = path.read_bytes()
    require(sha256(contents).hexdigest() == expected, f"Condition artifact hash mismatch: {name}")
    return contents


def validate_condition_events(contents, condition, schedule):
    reader = csv.DictReader(StringIO(contents.decode("utf-8"), newline=""), strict=True)
    require(tuple(reader.fieldnames or ()) == EVENT_FIELDS, "Invalid condition event columns")
    seen = set()
    for row in reader:
        require(set(row) == set(EVENT_FIELDS) and all(value is not None for value in row.values()),
                "Malformed condition event row")
        try:
            slot = int(row["round"]), int(row["client_id"])
            attempts = int(row["attempts"])
            scheduled = float(row["scheduled_wait_seconds"])
            observed = float(row["observed_wait_seconds"])
        except (ValueError, OverflowError) as error:
            raise ValueError("Invalid numeric condition event field") from error
        require(slot not in seen, "Duplicate condition event")
        require(slot in schedule and row["event"] == condition.event,
                "Condition event is outside the declared schedule or has the wrong type")
        expected_attempts = 2 if condition.event == "temporary_unavailability" else 1
        require(attempts == expected_attempts and scheduled == condition.wait_ms / 1000
                and math.isfinite(observed) and observed >= 0, "Inconsistent condition event values")
        seen.add(slot)
    require(seen == schedule, "Condition event log does not cover the declared schedule")
    return len(seen)


def validate_condition_artifacts(directory, candidate, declaration):
    directory = Path(directory).resolve(strict=True)
    manifest = candidate.manifest
    names = ("condition.json", "condition_events.csv", "condition_source.json")
    required = (
        "condition" in manifest or declaration["condition_id"] in STARTUP_PROFILE_IDS
        or STARTUP_RUNNER in manifest["source"]["python_sha256"]
        or any((directory / name).exists() or (directory / name).is_symlink() for name in names)
    )
    if not required:
        return {}

    metadata = manifest.get("condition")
    require(isinstance(metadata, dict), "Missing or invalid condition manifest")
    version = metadata.get("artifact_schema_version", 1)
    require(type(version) is int and version in (1, 2), "Unsupported condition artifact schema")
    configuration_hash = metadata.get("configuration_sha256")
    require(configuration_hash == declaration["condition_protocol_sha256"],
            "Condition protocol hash differs from the configuration hash")
    log_hash = metadata.get("event_log_sha256")
    raw_configuration = read_hashed_condition_file(directory, "condition.json", configuration_hash)
    raw_events = read_hashed_condition_file(directory, "condition_events.csv", log_hash)
    effective = parse_effective_condition(json.loads(raw_configuration))
    require(effective.name == declaration["condition_id"], "Condition identity mismatch")
    require(parse_effective_condition(metadata.get("configuration")) == effective,
            "Effective condition does not match the manifest")
    schedule = effective.schedule(manifest["config"]["rounds"], manifest["config"]["num_clients"])
    declared_schedule = metadata.get("schedule")
    require(isinstance(declared_schedule, list)
            and all(isinstance(row, dict) and set(row) == {"round", "client_id"}
                    and all(type(value) is int for value in row.values()) for row in declared_schedule)
            and declared_schedule == [{"round": r, "client_id": c} for r, c in sorted(schedule)],
            "Condition schedule does not match the declared configuration")
    count = validate_condition_events(raw_events, effective, schedule)
    report = read_json(directory / "report.json")
    require(type(report.get("condition_events")) is int and report["condition_events"] == count,
            "Condition event count differs from the report")

    hashes = {"condition.json": configuration_hash, "condition_events.csv": log_hash}
    if version == 2:
        source = metadata.get("definition_source")
        require(isinstance(source, dict) and set(source) == {"path", "sha256"},
                "Missing condition definition source")
        path = source["path"]
        require(isinstance(path, str) and re.fullmatch(r"configs(?:/[A-Za-z0-9._-]+)+\.json", path)
                and ".." not in PurePosixPath(path).parts and PurePosixPath(path).as_posix() == path,
                "Invalid condition definition source path")
        raw_source = read_hashed_condition_file(directory, "condition_source.json", source["sha256"])
        require(parse_condition_source(raw_source, effective.name) == effective,
                "Condition definition source does not match the effective configuration")
        hashes["condition_source.json"] = source["sha256"]
    else:
        source_file = directory / "condition_source.json"
        require("definition_source" not in metadata and not source_file.exists() and not source_file.is_symlink(),
                "Condition definition source requires artifact schema 2")
    return hashes


def compare_values(reference, candidate, fields):
    for name, unit in fields.items():
        before, after = reference[name], candidate[name]
        delta = (after - before) * (100 if unit == "pp" else 1)
        yield {
            "metric": name, "unit": unit, "reference_value": before,
            "candidate_value": after, "delta": delta, "absolute_delta": abs(delta),
        }


def compare_pair(reference, candidate, declaration):
    identity = {
        "condition_id": declaration["condition_id"],
        "condition_protocol_sha256": declaration["condition_protocol_sha256"],
        "model": candidate.summary["model"],
        "seed": candidate.summary["seed"],
        "reference_run_id": reference.summary["run_id"],
        "candidate_run_id": candidate.summary["run_id"],
    }
    by_round = list(zip(reference.history, candidate.history, strict=True))
    selected = (reference.history[reference.summary["selected_round"]],
                candidate.history[candidate.summary["selected_round"]])

    def rows(scope, baseline_row, candidate_row):
        return [
            {**identity, "scope": scope, "reference_round": baseline_row["round"],
             "candidate_round": candidate_row["round"], **result}
            for result in compare_values(baseline_row, candidate_row, METRICS)
        ]

    metrics = [row for baseline, observed in by_round for row in rows("same_round", baseline, observed)]
    metrics.extend(rows("selected_independently", *selected))
    metrics.extend(rows("final_round", *by_round[-1]))
    costs = [{**identity, "scope": "run_cost", "reference_round": None, "candidate_round": None,
              **result} for result in compare_values(reference.telemetry, candidate.telemetry, COSTS)]
    return metrics, costs


def summarize_seeds(rows):
    groups = {}
    for row in rows:
        round_id = row["reference_round"] if row["scope"] == "same_round" else None
        key = (row["condition_id"], row["condition_protocol_sha256"], row["model"],
               row["scope"], round_id, row["metric"], row["unit"])
        groups.setdefault(key, []).append(row)
    summary = []
    for key, records in groups.items():
        condition, protocol, model, scope, round_id, metric, unit = key
        seeds = sorted(record["seed"] for record in records)
        delta = [record["delta"] for record in records]
        magnitude = [record["absolute_delta"] for record in records]
        summary.append({
            "condition_id": condition, "condition_protocol_sha256": protocol,
            "model": model, "scope": scope, "round": round_id, "metric": metric, "unit": unit,
            "seeds": ",".join(map(str, seeds)), "n": len(seeds), "all_three_seeds": seeds == list(SEEDS),
            "mean_delta": mean(delta), "sample_std_delta": stdev(delta) if len(delta) > 1 else None,
            "min_delta": min(delta), "max_delta": max(delta),
            "mean_absolute_delta": mean(magnitude),
            "sample_std_absolute_delta": stdev(magnitude) if len(magnitude) > 1 else None,
        })
    return summary


def create_comparison(security_dir, protocol, candidate_paths, output_name):
    security_dir = Path(security_dir).resolve(strict=True)
    require(re.fullmatch(r"paired-[a-z0-9][a-z0-9_-]{0,70}", output_name),
            "Invalid comparison output name")
    destination = security_dir / output_name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    require(candidate_paths, "Supply at least one completed candidate")
    references = load_references(security_dir, protocol)
    seen_candidates, seen_pairs, conditions = set(), set(), {}
    pairs, metrics, costs = [], [], []
    for supplied in candidate_paths:
        supplied = Path(supplied)
        require(not supplied.is_symlink(), "Candidate directory must not be a symbolic link")
        directory = supplied.resolve(strict=True)
        require(directory.name not in references, "Candidate ID already belongs to the archive")
        candidate = load_run(directory.parent, directory.name, protocol)
        reference, declaration = validate_pair(candidate, references)
        condition_artifacts = validate_condition_artifacts(directory, candidate, declaration)
        condition, protocol_hash = declaration["condition_id"], declaration["condition_protocol_sha256"]
        require(conditions.setdefault(condition, protocol_hash) == protocol_hash,
                "Same condition ID points to different condition protocols")
        run_id = candidate.summary["run_id"]
        key = (condition, candidate.summary["model"], candidate.summary["seed"])
        require(run_id not in seen_candidates and key not in seen_pairs,
                "Duplicate candidate or condition/model/seed")
        seen_candidates.add(run_id)
        seen_pairs.add(key)
        pair_metrics, pair_costs = compare_pair(reference, candidate, declaration)
        metrics.extend(pair_metrics)
        costs.extend(pair_costs)
        pairs.append({
            **declaration,
            "candidate_run_id": run_id,
            "model": candidate.summary["model"],
            "seed": candidate.summary["seed"],
            "candidate_artifacts_sha256": {**candidate.artifact_hashes, **condition_artifacts},
            "baseline_artifacts_sha256": reference.artifact_hashes,
        })

    destination.mkdir(exist_ok=False)
    write_csv(destination / "paired_metrics.csv", metrics)
    write_csv(destination / "paired_costs.csv", costs)
    write_csv(destination / "paired_seed_summary.csv", summarize_seeds(metrics + costs))
    write_json(destination / "comparison_manifest.json", {
        "schema_version": 1,
        "status": "completed",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "scope": "v2c_internal_validation",
        "delta_direction": "candidate_minus_reference",
        "reference_archive_manifest_sha256": sha256_file(security_dir / REFERENCE_MANIFEST),
        "pairs": pairs,
        "outputs_sha256": {file.name: sha256_file(file) for file in sorted(destination.glob("*.csv"))},
    })
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", action="append", type=Path, required=True,
                        help="Directory of a completed local result; repeat for additional pairs")
    parser.add_argument("--output-name", required=True, help="New directory name starting with paired-")
    args = parser.parse_args()
    destination = create_comparison(ROOT / "results/security",
                                    ROOT / "configs/security_experiments.json",
                                    args.candidate, args.output_name)
    print(destination.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
