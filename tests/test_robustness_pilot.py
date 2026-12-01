from dataclasses import replace
from hashlib import sha256
import json
from uuid import UUID

import numpy as np
import pytest
import torch

from src.evaluation.compare_security_robustness import (
    compare_pair, validate_condition_artifacts, validate_pair,
)
from src.evaluation.consolidate_security_baselines import BaselineRun, read_csv, read_json
from src.federated import run_robustness_pilot as pilot
from src.federated.experiment_data import ExperimentData, WindowSplit


def archived_run(directory, model="gru", seed=42):
    manifest = read_json(directory / "manifest.json")
    report = read_json(directory / "report.json")
    history = [
        {key: int(value) if key in {"round", "tn", "fp", "fn", "tp"} else float(value)
         for key, value in row.items()}
        for row in read_csv(directory / "validation_history.csv")
    ]
    return BaselineRun(
        {"run_id": directory.name, "model": model, "seed": seed,
         "selected_round": report["best"]["round"]},
        history, {"elapsed_seconds": report["elapsed_seconds"],
                  "server_sent_payload_bytes": 1000, "server_received_payload_bytes": 1000},
        manifest, {"manifest.json": sha256((directory / "manifest.json").read_bytes()).hexdigest()},
    )


@pytest.mark.parametrize("event_count,wait,event", [
    (True, 0, "none"),
    (1, 0, "none"),
    (1, 25, "update_transform"),
    (0, 25, "temporary_unavailability"),
    (5, 201, "temporary_unavailability"),
])
def test_rejects_bad_condition(tmp_path, event_count, wait, event):
    path = tmp_path / "conditions.json"
    path.write_text(json.dumps({
        "schema_version": 1,
        "conditions": {"example": {"event": event, "event_count": event_count,
                                   "schedule_seed": 1030, "wait_ms": wait}},
    }), encoding="utf-8")
    with pytest.raises(ValueError):
        pilot.load_condition(path, "example")


def test_default_and_reproducibility():
    benign = pilot.load_condition(pilot.CONDITION_CONFIG)
    latency = pilot.load_condition(pilot.CONDITION_CONFIG, "startup-latency")
    failure = pilot.load_condition(pilot.CONDITION_CONFIG, "transient-startup-failure")
    assert benign.name == "benign" and benign.schedule(20, 5) == frozenset()
    assert latency.schedule(20, 5) == latency.schedule(20, 5)
    assert len(latency.schedule(20, 5)) == 20
    assert failure.schedule(20, 5) == failure.schedule(20, 5)
    assert len(failure.schedule(20, 5)) == 5
    with pytest.raises(ValueError, match="Too many"):
        latency.schedule(1, 5)


@pytest.fixture
def synthetic_data():
    rng = np.random.default_rng(42)

    def split(ips):
        y = np.tile([0, 1], len(ips)).astype(np.int64)
        x = rng.normal(size=(len(y), 5, 6)).astype(np.float32)
        return WindowSplit(x, y, tuple(ip for ip in ips for _ in range(2)))

    train = split([f"192.0.2.{i}" for i in range(1, 6)])
    validation = split(["198.51.100.1"])
    return ExperimentData(train, validation, tuple(np.array([2*i, 2*i+1]) for i in range(5)),
                          {"synthetic": "e" * 64})


def test_equivalence_isolation_and_comparator(tmp_path, monkeypatch, synthetic_data):
    config, protocol_hash = pilot.base.load_config(pilot.base.DEFAULT_CONFIG, "gru", 42)
    config = replace(config, batch_size=2)
    monkeypatch.setattr(pilot.base, "git_snapshot", lambda root: {
        "commit": "7" * 40, "dirty": False, "status": [],
    })
    observed_waits = []
    monkeypatch.setattr(pilot, "sleep", observed_waits.append)
    data_before = [array.copy() for array in (synthetic_data.train.x, synthetic_data.train.y,
                   synthetic_data.validation.x, synthetic_data.validation.y, *synthetic_data.partitions)]
    reference_dir = pilot.base.execute_run(tmp_path, config, protocol_hash,
                                          data_loader=lambda root: synthetic_data)
    reference = archived_run(reference_dir)
    before = {file.name: file.read_bytes() for file in reference_dir.iterdir()}
    benign = pilot.load_condition(pilot.CONDITION_CONFIG)
    failure = pilot.load_condition(pilot.CONDITION_CONFIG, "transient-startup-failure")
    names = []
    for condition, uid in ((benign, 1), (failure, 2), (failure, 3)):
        monkeypatch.setattr(pilot, "uuid4", lambda: UUID(int=uid))
        path = pilot.execute_experiment(tmp_path, config, protocol_hash, reference,
                                        condition, data_loader=lambda root: synthetic_data)
        names.append(path.name)
        candidate = archived_run(path)
        _, declaration = validate_pair(candidate, {reference_dir.name: reference})
        metrics, _ = compare_pair(reference, candidate, declaration)
        assert all(row["delta"] == 0 for row in metrics)
        assert (path / "validation_history.csv").read_bytes() == before["validation_history.csv"]
        manifest = candidate.manifest
        assert manifest["condition"]["configuration"] == condition.effective()
        assert manifest["condition"]["artifact_schema_version"] == 2
        hashes = validate_condition_artifacts(path, candidate, declaration)
        assert hashes["condition_source.json"] == sha256(pilot.CONDITION_CONFIG.read_bytes()).hexdigest()
        assert manifest["condition"]["configuration_sha256"] == declaration["condition_protocol_sha256"]
        assert (sha256((path / "condition.json").read_bytes()).hexdigest()
                == manifest["condition"]["configuration_sha256"])
        events = read_csv(path / "condition_events.csv")
        assert {(int(row["round"]), int(row["client_id"])) for row in events} == condition.schedule(20, 5)
        for key in ("initial_state_sha256", "best_state_sha256", "last_state_sha256"):
            assert manifest[key] == reference.manifest[key]
        for kind in ("best", "last"):
            checkpoint = torch.load(path / f"model_{kind}.pt", weights_only=True)
            assert checkpoint["state_sha256"] == manifest[f"{kind}_state_sha256"]
    assert len(set(names)) == 3
    assert observed_waits == [0.025] * 10
    last = tmp_path / "results/security" / names[-1]
    last_before = {file.name: file.read_bytes() for file in last.iterdir()}
    with pytest.raises(FileExistsError):
        pilot.execute_experiment(tmp_path, config, protocol_hash, reference,
                                 failure, data_loader=lambda root: synthetic_data)
    assert {file.name: file.read_bytes() for file in last.iterdir()} == last_before
    assert {file.name: file.read_bytes() for file in reference_dir.iterdir()} == before
    for old, new in zip(data_before, (synthetic_data.train.x, synthetic_data.train.y,
                        synthetic_data.validation.x, synthetic_data.validation.y,
                        *synthetic_data.partitions), strict=True):
        np.testing.assert_array_equal(old, new)

    incompatible = replace(config, threshold=0.7)
    with pytest.raises(ValueError, match="Incompatible reference protocol"):
        pilot.execute_experiment(tmp_path, incompatible, protocol_hash, reference,
                                 failure, data_loader=lambda root: synthetic_data)
