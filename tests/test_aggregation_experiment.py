from dataclasses import replace
import csv
from io import StringIO
import json
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from src.evaluation.audit_aggregation_experiment import EXTRA, check_rounds, verify_metadata
from src.evaluation.consolidate_security_baselines import sha256_file
from src.federated import run_aggregation_experiment as runner
from src.federated.contribution_validation import Issue
from src.federated.experiment_data import ExperimentData, WindowSplit
from src.federated.robust_aggregation import AggregationSpec
from src.models.factory import initialize_model, state_hash


@pytest.fixture
def local_runtime():
    threads = torch.get_num_threads()
    try:
        torch.set_num_threads(1)
        yield
    finally:
        torch.set_num_threads(threads)


@pytest.fixture
def synthetic_data():
    rng = np.random.default_rng(42)

    def split(ips):
        y = np.tile([0, 1], len(ips)).astype(np.int64)
        x = rng.normal(size=(len(y), 5, 6)).astype(np.float32)
        return WindowSplit(x, y, tuple(ip for ip in ips for _ in range(2)))

    train = split([f"192.0.2.{i}" for i in range(1, 6)])
    validation = split(["198.51.100.1"])
    return ExperimentData(train, validation, tuple(np.array([2*i, 2*i+1]) for i in range(5)), {})


def telemetry():
    return csv.DictWriter(StringIO(), fieldnames=runner.TELEMETRY_FIELDS)


@pytest.mark.parametrize(("name", "count"), [("gru", 6), ("lstm", 6), ("transformer", 19)])
def test_complete_architecture_state_is_contract_compatible(name, count):
    state = initialize_model(name, 42)
    specs = runner.tensor_specs(state)
    assert len(specs) == count
    assert tuple(spec.name for spec in specs) == tuple(state.state_dict())
    assert all(spec.dtype == torch.float32 and spec.shape == state.state_dict()[spec.name].shape
               for spec in specs)


@pytest.mark.parametrize(("name", "trim"), [("fedavg", None), ("coordinate_median", None), ("trimmed_mean", 1)])
def test_local_round_paths(name, trim, synthetic_data, local_runtime):
    config, _ = runner.base.load_config(runner.base.DEFAULT_CONFIG, "gru", 42)
    config = replace(config, batch_size=2)
    model = initialize_model("gru", 42)
    initial = state_hash(model.state_dict())
    audit_log = StringIO()
    values, timing = runner.train_round(model, config, synthetic_data, 1, AggregationSpec(name, trim),
                                        runner.tensor_specs(model), telemetry(), audit_log)
    assert state_hash(model.state_dict()) != initial
    row = json.loads(audit_log.getvalue())
    assert row["strategy"] == name and row["status"] == "completed"
    assert row["accepted"] == list(range(5)) and not row["rejected"]
    assert values["round"] == 1
    assert timing["logical_bytes_per_direction"] == 3873 * 4 * 5
    assert timing["encoded_tensor_bytes_observed"] > timing["logical_bytes_per_direction"]
    if name == "fedavg":
        reference = initialize_model("gru", 42)
        legacy_values = runner.base.train_round(reference, config, synthetic_data, 1, telemetry())
        assert values == legacy_values
        assert state_hash(model.state_dict()) == state_hash(reference.state_dict())


def test_unexpected_rejection_retains_state_and_never_aggregates(monkeypatch, synthetic_data, local_runtime):
    config, _ = runner.base.load_config(runner.base.DEFAULT_CONFIG, "gru", 42)
    config = replace(config, batch_size=2)
    model = initialize_model("gru", 42)
    initial = state_hash(model.state_dict())
    validate = runner.validate_contribution

    def reject(item, *args):
        decision = validate(item, *args)
        return replace(decision, issues=(Issue("synthetic"),)) if item.client_id == "0" else decision

    def no_aggregation(*args):
        pytest.fail("A benign round with a rejected client must not aggregate")

    monkeypatch.setattr(runner, "validate_contribution", reject)
    monkeypatch.setattr(runner, "aggregate_coordinates", no_aggregation)
    audit_log = StringIO()
    with pytest.raises(runner.RoundRefused, match="unexpected_rejection"):
        runner.train_round(model, config, synthetic_data, 1, AggregationSpec("coordinate_median"),
                           runner.tensor_specs(model), telemetry(), audit_log)
    assert state_hash(model.state_dict()) == initial
    row = json.loads(audit_log.getvalue())
    assert row["status"] == "unexpected_rejection"
    assert row["received"] == list(range(5)) and row["accepted"] == [1, 2, 3, 4]
    assert row["rejected"] == [{"client": 0, "reasons": ["synthetic"]}]


def test_checkpoint_selection_remains_separate(tmp_path, monkeypatch, synthetic_data, local_runtime):
    config, _ = runner.base.load_config(runner.base.DEFAULT_CONFIG, "gru", 42)
    config = replace(config, rounds=2, batch_size=2)
    model = initialize_model("gru", 42)
    evaluate = runner.base.evaluate

    def controlled(model, validation, config, round_id):
        return {**evaluate(model, validation, config, round_id), "loss": [0.01, 0.1, 0.3][round_id]}

    monkeypatch.setattr(runner.base, "evaluate", controlled)
    report = runner.collect(tmp_path, config, synthetic_data, model, state_hash(model.state_dict()),
                            AggregationSpec("coordinate_median"), runner.tensor_specs(model),
                            runner.perf_counter(), runner.process_rss())
    assert report["best"]["round"] == 1 and report["last"]["round"] == 2
    assert torch.load(tmp_path/"model_best.pt", weights_only=True)["round"] == 1
    assert torch.load(tmp_path/"model_last.pt", weights_only=True)["round"] == 2


def test_frozen_plan_rejects_trim_change(tmp_path):
    plan, _ = runner.load_plan()
    plan["strategies"]["trimmed_mean"]["trim_count"] = 2
    file = tmp_path/"plan.json"
    file.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="frozen design"):
        runner.load_plan(file)


def test_strategy_and_artifact_verification(tmp_path):
    plan, digest = runner.load_plan()
    config = runner.strategy_config(plan, "trimmed_mean")
    path = tmp_path/"strategy.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    for artifact in EXTRA[1:]:
        (tmp_path/artifact).write_bytes(b"fixture")
    hashes = {name: sha256_file(tmp_path/name) for name in EXTRA}
    run = SimpleNamespace(manifest={
        "aggregation_experiment": {"schema_version": 1, "plan_sha256": digest,
                                   "configuration": config, "configuration_sha256": hashes[path.name],
                                   "artifact_sha256": hashes},
        "source": {"python_sha256": {name: sha256_file(runner.base.ROOT/name) for name in runner.SOURCE_FILES}},
    })
    decl = {"condition_id": "trimmed_mean", "condition_protocol_sha256": hashes[path.name]}
    assert verify_metadata(tmp_path, run, decl, plan, digest)[0] == config
    (tmp_path/"round_audit.jsonl").write_bytes(b"changed")
    with pytest.raises(ValueError, match="missing or different"):
        verify_metadata(tmp_path, run, decl, plan, digest)
    with pytest.raises(ValueError, match="effective aggregation strategy"):
        verify_metadata(tmp_path, run, {**decl, "condition_id": "coordinate_median"}, plan, digest)


def test_partial_round_is_rejected_by_audit(tmp_path):
    plan, _ = runner.load_plan()
    (tmp_path/"round_audit.jsonl").write_text('{"round":1}\n')
    with pytest.raises(ValueError, match="Incomplete round audit"):
        check_rounds(tmp_path, runner.strategy_config(plan, "fedavg"), plan)


def test_reserved_result_directory_cannot_be_replaced(tmp_path):
    path = runner.base.allocate_run(tmp_path, "same")
    marker = path/"manifest.json"
    marker.write_bytes(b"immutable")
    with pytest.raises(FileExistsError):
        runner.base.allocate_run(tmp_path, "same")
    assert marker.read_bytes() == b"immutable"
