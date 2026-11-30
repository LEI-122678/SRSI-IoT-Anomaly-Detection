"""Consolidator tests use constructed artifacts and never train a model."""

import csv
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree

from flwr.app import ArrayRecord
import pytest
import torch

from src.evaluation import consolidate_security_baselines as baselines
from src.federated.run_experiment import VALIDATION_FIELDS, load_config
from src.federated.telemetry import TELEMETRY_FIELDS, array_payload_bytes
from src.models.factory import initialize_model, state_hash


def csv_rows(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def replace_json(path, **values):
    document = json.loads(path.read_bytes())
    path.write_text(json.dumps({**document, **values}), encoding="utf-8")


@pytest.fixture(scope="module")
def matrix(tmp_path_factory):
    directory = tmp_path_factory.mktemp("baseline-artifacts")
    protocol = baselines.ROOT / "configs/security_experiments.json"
    provenance = {
        "source": "v2c_internal", "train_windows": 15951, "validation_windows": 5060,
        "train_ips": 30, "validation_ips": 7, "client_windows": [3413, 3311, 3076, 3076, 3075],
        "hashes": {f"input-{i}": sha256(str(i).encode()).hexdigest() for i in range(10)},
    }
    run_ids = []
    for model in baselines.MODELS:
        for index, seed in enumerate(baselines.SEEDS, start=1):
            run_id = f"{model}-s{seed}-{len(run_ids):032x}"
            run_ids.append(run_id)
            output = directory / run_id
            output.mkdir()
            config, protocol_hash = load_config(protocol, model, seed)
            effective = config.effective()
            config_file = output / "config.json"
            config_file.write_text(json.dumps(effective), encoding="utf-8")
            model_object = initialize_model(model, seed)
            state = model_object.state_dict()
            state_digest = state_hash(state)
            parameter_count = sum(parameter.numel() for parameter in model_object.parameters())
            payload = array_payload_bytes(ArrayRecord(state))

            history = [
                dict(round=round_id, loss=index / 10 + (0 if round_id == 7 else 0.3),
                     f1=0.0, accuracy=3149 / 5060, precision=0.0, recall=0.0, fpr=0.0,
                     tn=3149, fp=0, fn=1911, tp=0)
                for round_id in range(21)
            ]
            csv_rows(output / "validation_history.csv", VALIDATION_FIELDS, history)
            best, last = history[7], history[-1]
            for label, metrics, rule in (
                ("best", best, "minimum_validation_loss"), ("last", last, "last_round"),
            ):
                torch.save({
                    "model_state_dict": state, "state_sha256": state_digest,
                    "initial_state_sha256": state_digest, "round": metrics["round"],
                    "selection": rule, "metrics": metrics, "config": effective,
                }, output / f"model_{label}.pt")

            status = {"run_id": run_id, "status": "completed", "best_state_sha256": state_digest,
                      "last_state_sha256": state_digest}
            baselines.write_json(output / "manifest.json", {
                **status, "error": None, "config": effective, "initial_state_sha256": state_digest,
                "effective_config_sha256": baselines.sha256_file(config_file),
                "protocol_config_sha256": protocol_hash, "data": provenance,
                "source": {"protocol_config": {"sha256": protocol_hash},
                           "python_sha256": {"runner.py": "a" * 64}},
                "git": {"commit": "b" * 40}, "runtime": {"python": "test"},
            })
            baselines.write_json(output / "report.json", {
                **status, "rounds_completed": 20, "network_traffic_measured": False, "elapsed_seconds": 25.0,
                "train_windows": 15951, "validation_windows": 5060,
                "num_parameters": parameter_count, "best": best, "last": last,
            })
            common = {"pid": 666, "rss_process": "shared_runner", "rss_before_bytes": 1000,
                      "rss_after_bytes": 1100, "network_traffic_bytes": None}
            telemetry = []
            for round_id in range(1, 21):
                telemetry.extend({
                    **common, "scope": "client", "round": round_id, "client_id": client, "seconds": 0.2,
                    baselines.SENT: payload, baselines.RECEIVED: payload,
                } for client in range(5))
                telemetry.append({
                    **common, "scope": "round", "round": round_id, "client_id": None, "seconds": 1.1,
                    baselines.SENT: payload * 5, baselines.RECEIVED: payload * 5,
                })
            telemetry.append({
                **common, "scope": "run", "round": None, "client_id": None, "seconds": 25.0,
                baselines.SENT: None, baselines.RECEIVED: None,
            })
            csv_rows(output / "telemetry.csv", TELEMETRY_FIELDS, telemetry)
    return directory.resolve(), run_ids, protocol


def test_consolidates_nine_runs(matrix):
    directory, run_ids, protocol = matrix
    destination = baselines.consolidate(directory, run_ids, protocol, "baseline-complete")
    assert len(baselines.read_csv(destination / "baseline_runs.csv")) == 9
    assert len(baselines.read_csv(destination / "baseline_round_history.csv")) == 189
    assert len(baselines.read_csv(destination / "baseline_telemetry_summary.csv")) == 9
    assert len(list((destination / "figures").glob("*.pdf"))) == 8
    assert len(list((destination / "figures").glob("*.png"))) == 8
    manifest = baselines.read_json(destination / "baseline_manifest.json")
    assert manifest["run_ids"] == run_ids
    assert manifest["counts"] == {"runs": 9, "rounds": 180, "local_training": 900,
                                  "validation": 189, "checkpoints": 18}
    assert all(baselines.sha256_file(destination / name) == digest
               for name, digest in manifest["output_sha256"].items())


def test_calculates_sample_statistics_separately(matrix):
    directory, run_ids, protocol = matrix
    runs = baselines.load_matrix(directory, run_ids, protocol)
    result = baselines.aggregate_runs(runs)
    values = {row["checkpoint"]: row for row in result
              if row["model"] == "gru" and row["metric"] == "loss"}
    assert values["selected"]["mean"] == pytest.approx(0.2)
    assert values["selected"]["sample_std"] == pytest.approx(0.1)
    assert values["last"]["mean"] == pytest.approx(0.5)
    assert values["last"]["sample_std"] == pytest.approx(0.1)
    assert values["last"]["n"] == 3 and values["last"]["minimum"] == pytest.approx(0.4)
    assert values["last"]["maximum"] == pytest.approx(0.6)


def test_refuses_missing_and_duplicate_ids(matrix):
    directory, run_ids, protocol = matrix
    with pytest.raises(ValueError, match="nine explicit"):
        baselines.load_matrix(directory, run_ids[:-1], protocol)
    with pytest.raises(ValueError, match="Duplicate run ID"):
        baselines.load_matrix(directory, [*run_ids[:-1], run_ids[0]], protocol)


def test_refuses_duplicate_architecture_seed(matrix, tmp_path):
    directory, run_ids, protocol = matrix
    private = copytree(directory, tmp_path / "matrix")
    duplicate = run_ids[0].rsplit("-", 1)[0] + "-" + "f" * 32
    copytree(private / run_ids[0], private / duplicate)
    for artifact in ("manifest.json", "report.json"):
        replace_json(private / duplicate / artifact, run_id=duplicate)
    with pytest.raises(ValueError, match="duplicate architecture/seed"):
        baselines.load_matrix(private, [*run_ids[:-1], duplicate], protocol)


@pytest.mark.parametrize(("problem", "message"), [
    ("incomplete", "Run is incomplete"),
    ("protocol", "Incompatible protocol hash"),
    ("data", "Incompatible data or partition hashes"),
    ("code", "Incompatible code provenance"),
])
def test_refuses_incompatible_runs(matrix, tmp_path, problem, message):
    directory, run_ids, protocol = matrix
    private = copytree(directory, tmp_path / "matrix")
    manifest = private / run_ids[1] / "manifest.json"
    document = baselines.read_json(manifest)
    if problem == "incomplete":
        replace_json(manifest, status="running")
    elif problem == "protocol":
        replace_json(manifest, protocol_config_sha256="b" * 64)
    elif problem == "data":
        document["data"]["hashes"]["input-0"] = "b" * 64
        replace_json(manifest, data=document["data"])
    else:
        document["source"]["python_sha256"]["runner.py"] = "b" * 64
        replace_json(manifest, source=document["source"])
    with pytest.raises(ValueError, match=message):
        baselines.load_matrix(private, run_ids, protocol)


def test_output_cannot_be_overwritten(matrix):
    directory, run_ids, protocol = matrix
    previous = directory / "baseline-existing"
    previous.mkdir()
    marker = previous / "README.md"
    marker.write_text("original", encoding="utf-8")
    with pytest.raises(FileExistsError):
        baselines.consolidate(directory, run_ids, protocol, previous.name)
    assert marker.read_text(encoding="utf-8") == "original"

