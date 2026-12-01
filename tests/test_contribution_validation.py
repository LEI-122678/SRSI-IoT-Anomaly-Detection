from dataclasses import replace
from hashlib import sha256
import json
from shutil import copyfile

from flwr.app import ArrayRecord
import pytest
import torch

from src.evaluation import evaluate_contribution_integrity as experiment
from src.federated import contribution_validation as validation


@pytest.fixture
def contract():
    return validation.RoundContract(
        1, "synthetic-federated", tuple((f"c{i}", (i+1)*10) for i in range(5)),
        (validation.TensorSpec("weight", (2,), torch.float32),
         validation.TensorSpec("bias", (1,), torch.float32)),
    )


def state(value=0.0):
    return {"weight": torch.tensor([value, -value], dtype=torch.float32),
            "bias": torch.tensor([value], dtype=torch.float32)}


def contribution(client=0, value=1.0):
    return validation.Contribution(f"c{client}", 1, "synthetic-federated", state(value), (client+1)*10)


@pytest.mark.parametrize(("changes", "code"), [
    ({"client_id": "unregistered"}, "unknown_client"),
    ({"round_id": True}, "wrong_round"),
    ({"architecture": "other"}, "wrong_architecture"),
    ({"num_examples": True}, "invalid_examples"),
    ({"num_examples": 0}, "invalid_examples"),
    ({"num_examples": 11}, "unexpected_examples"),
    ({"tensors": []}, "invalid_tensor_mapping"),
    ({"tensors": {"weight": torch.zeros(2), "extra": torch.zeros(1)}}, "tensor_names"),
    ({"tensors": {"bias": torch.zeros(1), "weight": torch.zeros(2)}}, "tensor_order"),
    ({"tensors": {"weight": torch.zeros(3), "bias": torch.zeros(1)}}, "tensor_shape"),
    ({"tensors": {"weight": torch.zeros(2, dtype=torch.int64), "bias": torch.zeros(1)}}, "tensor_dtype"),
    ({"tensors": {"weight": [0.0, 0.0], "bias": torch.zeros(1)}}, "not_tensor"),
    ({"tensors": {"weight": torch.tensor([float("nan"), 1.0]), "bias": torch.zeros(1)}}, "nonfinite_tensor"),
    ({"tensors": {"weight": torch.tensor([float("-inf"), 1.0]), "bias": torch.zeros(1)}}, "nonfinite_tensor"),
])
def test_rejects_contract_violations_with_specific_reason(contract, changes, code):
    decision = validation.validate_contribution(replace(contribution(), **changes), contract)
    assert not decision.accepted
    assert [issue.code for issue in decision.issues] == [code]


def test_rejects_an_invalid_envelope(contract):
    decision = validation.validate_contribution({"client_id": "c0"}, contract)
    assert not decision.accepted
    assert decision.issues == (validation.Issue("invalid_contribution"),)


def test_accepts_and_preserves_a_finite_outlier(contract):
    entry = contribution(value=100_000.0)
    original = {key: value.clone() for key, value in entry.tensors.items()}
    assert validation.validate_contribution(entry, contract).accepted
    result = validation.aggregate_round(contract, state(), [entry, contribution(1), contribution(2)])
    assert result.status == "completed"
    for key in original:
        torch.testing.assert_close(original[key], entry.tensors[key], rtol=0, atol=0)


def test_weighted_aggregation_uses_first_conforming_and_preserves_every_input(contract):
    configured = [
        replace(contribution(0), num_examples=0),
        contribution(0, 1),
        contribution(0, 999),
        contribution(1, 2),
        contribution(2, 4),
    ]
    snapshots = [{name: value.clone() for name, value in entry.tensors.items()} for entry in configured]
    previous = state(123)
    outcome = validation.aggregate_round(contract, previous, configured)
    assert outcome.status == "completed"
    assert [entry.accepted for entry in outcome.decisions] == [False, True, False, True, True]
    assert outcome.decisions[2].issues == (validation.Issue("duplicate_contribution"),)
    expected = (10 * 1 + 20 * 2 + 30 * 4) / 60
    torch.testing.assert_close(outcome.state["weight"], torch.tensor([expected, -expected]),
                               rtol=1e-5, atol=1e-7)
    assert outcome.serialized_tensor_bytes > 0
    assert previous["bias"].item() == 123.0
    for entry, snapshot in zip(configured, snapshots, strict=True):
        for name in snapshot:
            torch.testing.assert_close(entry.tensors[name], snapshot[name], rtol=0, atol=0)


@pytest.mark.parametrize("entries", [[], [contribution(0), contribution(1)],
                                     [contribution(0), contribution(0), contribution(1)]])
def test_quorum_failure_reuses_previous_without_calling_fedavg(contract, entries, monkeypatch):
    def fail(*args):
        pytest.fail("FedAvg must not run below quorum")

    monkeypatch.setattr(validation, "aggregate_arrayrecords", fail)
    previous = state(3)
    outcome = validation.aggregate_round(contract, previous, entries)
    assert outcome.status == "insufficient_quorum"
    assert outcome.state is previous
    assert outcome.serialized_tensor_bytes == 0


def test_invalid_aggregate_is_not_promoted(contract, monkeypatch):
    monkeypatch.setattr(validation, "aggregate_arrayrecords", lambda *args: ArrayRecord(state(float("nan"))))
    previous = state(3)
    outcome = validation.aggregate_round(contract, previous, [contribution(i) for i in range(3)])
    assert outcome.status == "invalid_aggregate" and outcome.state is previous
    assert {issue.code for issue in outcome.output_issues} == {"nonfinite_tensor"}


def test_metrics_and_empty_denominator():
    values = experiment.classification_counts([True, True, False, False], [True, False, True, False])
    assert values == {"valid_presented": 2, "invalid_presented": 2, "valid_accepted": 1,
                      "valid_rejected": 1, "invalid_accepted": 1, "invalid_rejected": 1}
    assert experiment.rate(1, 2) == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert experiment.rate(0, 0) == {"numerator": 0, "denominator": 0, "value": None}
    with pytest.raises(ValueError):
        experiment.classification_counts([True], [False, True])


def test_frozen_cases_are_reproducible():
    config = json.loads(experiment.CONFIG.read_bytes())
    first, a, decisions, checks, _ = experiment.evaluate_battery(config)
    second, b, repeated_decisions, repeated_checks, _ = experiment.evaluate_battery(config)
    assert first == second and decisions == repeated_decisions and checks == repeated_checks
    for key in a:
        if not key.startswith("validation_seconds"):
            assert a[key] == b[key]
    assert a["cases"] == 8 and a["expectations_satisfied"]
    assert a["valid_presented"] == a["valid_accepted"] == 21
    assert a["invalid_presented"] == a["invalid_rejected"] == 12
    assert a["rounds_completed"] == a["rounds_without_quorum"] == 4
    assert a["numeric_checks_passed"] == 8
    nonfinite_case = next(row for row in checks if row["case"] == "nonfinite")
    assert nonfinite_case["expected"]["weight"] == pytest.approx([4.2, 8.4])


def test_archive_is_hashed_and_does_not_replace_outputs(tmp_path, monkeypatch):
    for name in (*experiment.SOURCE_FILES, "configs/phase_1b_integrity.json"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(experiment.ROOT / name, target)
    monkeypatch.setattr(experiment.subprocess, "check_output", lambda *args, **kwargs: "a" * 40)
    path, summary = experiment.run_battery(tmp_path, tmp_path / "configs/phase_1b_integrity.json",
                                          output_name="integrity-test")
    assert summary["expectations_satisfied"]
    before = {item.name: item.read_bytes() for item in path.iterdir()}
    manifest = json.loads(before["manifest.json"])
    assert manifest["status"] == "completed" and len(manifest["output_sha256"]) == 7
    assert all(sha256(before[name]).hexdigest() == value
               for name, value in manifest["output_sha256"].items())
    with pytest.raises(FileExistsError):
        experiment.run_battery(tmp_path, tmp_path / "configs/phase_1b_integrity.json",
                               output_name="integrity-test")
    assert {item.name: item.read_bytes() for item in path.iterdir()} == before
