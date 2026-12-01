from dataclasses import replace
from hashlib import sha256
import json
from shutil import copyfile

import pytest
import torch

from src.evaluation import evaluate_robust_aggregation as evaluation
from src.federated.contribution_validation import Contribution, RoundContract, TensorSpec, aggregate_round
from src.federated import robust_aggregation as aggregation


def fixture(values, dtype=torch.float32):
    previous = {"weight": torch.zeros((2, 2), dtype=dtype), "bias": torch.zeros((), dtype=dtype)}
    specs = tuple(TensorSpec(name, tuple(tensor.shape), tensor.dtype) for name, tensor in previous.items())
    clients = tuple((f"c{index}", 10 * (index + 1)) for index in range(5))
    contract = RoundContract(1, "synthetic-federated", clients, specs)
    entries = [
        Contribution(client, 1, contract.architecture,
                     {"weight": torch.tensor([[value, -value], [0, value]], dtype=dtype),
                      "bias": torch.tensor(value, dtype=dtype)}, weight)
        for (client, weight), value in zip(clients, values)
    ]
    return contract, previous, entries


@pytest.mark.parametrize(("spec", "values", "expected"), [
    (aggregation.AggregationSpec("coordinate_median"), [9, -2, 0, 4, 5], 4),
    (aggregation.AggregationSpec("coordinate_median"), [9, 0, 3, 5], 4),
    (aggregation.AggregationSpec("coordinate_median"), [-4, 0, 1], 0),
    (aggregation.AggregationSpec("trimmed_mean", 1), [90, 1, 0, 2, 9], 4),
    (aggregation.AggregationSpec("trimmed_mean", 1), [9, 0, 3, 5], 4),
    (aggregation.AggregationSpec("trimmed_mean", 2), [5, 6, 9, 1, -3], 5),
    (aggregation.AggregationSpec("trimmed_mean", 0), [3, 0, 6], 3),
])
def test_coordinate_math_shapes_types_permutation_and_input_preservation(spec, values, expected):
    contract, previous, entries = fixture(values)
    snapshots = [{name: value.clone() for name, value in entry.tensors.items()} for entry in entries]
    result = aggregation.aggregate_validated_round(contract, previous, entries, spec)
    reversed_result = aggregation.aggregate_validated_round(contract, previous, reversed(entries), spec)
    again = aggregation.aggregate_validated_round(contract, previous, entries, spec)
    assert result.status == reversed_result.status == again.status == "completed"
    assert result.accepted_count == len(entries)
    assert tuple(result.state) == ("weight", "bias")
    assert result.state["weight"].shape == (2, 2) and result.state["bias"].shape == ()
    assert all(value.dtype == torch.float32 for value in result.state.values())
    torch.testing.assert_close(result.state["weight"],
                               torch.tensor([[expected, -expected], [0, expected]], dtype=torch.float32))
    assert result.state["bias"].item() == expected
    for name in result.state:
        torch.testing.assert_close(result.state[name], reversed_result.state[name], rtol=1e-5, atol=1e-7)
        assert torch.equal(result.state[name], again.state[name])
    for entry, snapshot in zip(entries, snapshots, strict=True):
        assert all(torch.equal(value, snapshot[name]) for name, value in entry.tensors.items())


def test_fedavg_matches_phase_1b_and_uses_validated_weights():
    contract, previous, entries = fixture([1, 3, 5, 9, 100])
    entries[-1] = replace(entries[-1], num_examples=7)
    spec = aggregation.AggregationSpec("fedavg")
    result = aggregation.aggregate_validated_round(contract, previous, entries, spec)
    historical = aggregate_round(contract, previous, entries)
    reverse = aggregation.aggregate_validated_round(contract, previous, reversed(entries), spec)
    assert result.status == historical.status == "completed"
    assert result.decisions == historical.decisions
    assert result.accepted_count == 4
    expected = (1*10+3*20+5*30+9*40)/100
    assert result.state["bias"].item() == pytest.approx(expected)
    for name in result.state:
        assert torch.equal(result.state[name], historical.state[name])
        torch.testing.assert_close(result.state[name], reverse.state[name], rtol=1e-5, atol=1e-7)


@pytest.mark.parametrize("name,trim", [
    ("unavailable", None), ("coordinate_median", 1), ("fedavg", 0),
    ("trimmed_mean", None), ("trimmed_mean", -1), ("trimmed_mean", 1.0), ("trimmed_mean", True),
])
def test_incompatible_strategy_parameters(name, trim):
    with pytest.raises(ValueError):
        aggregation.AggregationSpec(name, trim)


@pytest.mark.parametrize(("values", "spec", "status"), [
    ([1, 4], aggregation.AggregationSpec("fedavg"), "insufficient_quorum"),
    ([], aggregation.AggregationSpec("coordinate_median"), "insufficient_quorum"),
    ([1, 2, 3, 4], aggregation.AggregationSpec("trimmed_mean", 2), "insufficient_contributions"),
])
def test_refusals_preserve_state_and_have_no_fallback(values, spec, status, monkeypatch):
    def unexpected(*args):
        pytest.fail("No aggregation should run")

    monkeypatch.setattr(aggregation, "serialize_fedavg", unexpected)
    monkeypatch.setattr(aggregation, "aggregate_coordinates", unexpected)
    contract, previous, entries = fixture(values)
    result = aggregation.aggregate_validated_round(contract, previous, entries, spec)
    assert result.status == status
    assert result.state is previous and result.aggregation_seconds is None


@pytest.mark.parametrize(("spec", "function", "status"), [
    (aggregation.AggregationSpec("fedavg"), "serialize_fedavg", "serialization_error"),
    (aggregation.AggregationSpec("fedavg"), "aggregate_arrayrecords", "aggregation_error"),
    (aggregation.AggregationSpec("coordinate_median"), "aggregate_coordinates", "aggregation_error"),
])
def test_strategy_exceptions_are_explicit(spec, function, status, monkeypatch):
    def failure(*args):
        raise RuntimeError("controlled synthetic failure")

    monkeypatch.setattr(aggregation, function, failure)
    contract, previous, entries = fixture([1, 2, 3])
    outcome = aggregation.aggregate_validated_round(contract, previous, entries, spec)
    assert outcome.status == status and outcome.error_type == "RuntimeError"
    assert outcome.state is previous
    assert outcome.strategy == spec


@pytest.mark.parametrize("invalid", [float("nan"), float("inf")])
def test_rejects_nonfinite_outputs(invalid, monkeypatch):
    contract, previous, entries = fixture([1, 2, 3])
    monkeypatch.setattr(aggregation, "aggregate_coordinates",
                        lambda *args: {**previous, "bias": torch.tensor(invalid)})
    outcome = aggregation.aggregate_validated_round(
        contract, previous, entries, aggregation.AggregationSpec("coordinate_median"))
    assert outcome.status == "invalid_aggregate" and outcome.state is previous
    assert [issue.code for issue in outcome.issues] == ["nonfinite_tensor"]


def test_rejects_invalid_previous_state():
    contract, previous, entries = fixture([1, 2, 3])
    previous["bias"] = torch.tensor([0.0])
    outcome = aggregation.aggregate_validated_round(
        contract, previous, entries, aggregation.AggregationSpec("coordinate_median"))
    assert outcome.status == "invalid_previous_state"
    assert outcome.state is previous and not outcome.decisions


@pytest.mark.parametrize("strategy,trim", [("coordinate_median", None), ("trimmed_mean", 1)])
def test_coordinate_methods_handle_large_finite_float64(strategy, trim):
    value = torch.finfo(torch.float64).max
    contract, previous, entries = fixture([value] * 4, dtype=torch.float64)
    outcome = aggregation.aggregate_validated_round(
        contract, previous, entries, aggregation.AggregationSpec(strategy, trim))
    assert outcome.status == "completed"
    assert outcome.state["bias"].dtype == torch.float64 and outcome.state["bias"].item() == value


def test_frozen_battery_matches_independent_math():
    config = json.loads(evaluation.CONFIG.read_bytes())
    cases, math_records, _, summary = evaluation.evaluate(config)
    assert len({row["case"] for row in cases}) == 8
    assert len(cases) == len(math_records) == 22 and all(row["passed"] for row in cases)
    assert sum(row["valid_aggregations"] for row in summary.values()) == 18
    assert sum(row["refused"] for row in summary.values()) == 4
    assert sum(row["deterministic_repeats"] for row in summary.values()) == 22
    assert sum(row["permutation_matches"] for row in summary.values()) == 22


def test_evaluator_hashes_outputs_without_replacing_prior_results(tmp_path, monkeypatch):
    for name in (*evaluation.SOURCE_FILES, "configs/phase_2_aggregation.json"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(evaluation.ROOT / name, target)
    archived = tmp_path / "results/security/baseline-matrix-v1/manifest.json"
    archived.parent.mkdir(parents=True)
    archived.write_bytes(b"archived baseline")
    monkeypatch.setattr(evaluation.subprocess, "check_output", lambda *args, **kwargs: "a" * 40)
    path, passed = evaluation.run(tmp_path, tmp_path / "configs/phase_2_aggregation.json",
                                 output_name="aggregation-test")
    assert passed and archived.read_bytes() == b"archived baseline"
    files = {item.name: item.read_bytes() for item in path.iterdir()}
    manifest = json.loads(files["manifest.json"])
    assert manifest["status"] == "completed" and len(manifest["output_sha256"]) == 6
    assert all(sha256(files[name]).hexdigest() == value
               for name, value in manifest["output_sha256"].items())
    with pytest.raises(FileExistsError):
        evaluation.run(tmp_path, tmp_path / "configs/phase_2_aggregation.json",
                       output_name="aggregation-test")
    assert {item.name: item.read_bytes() for item in path.iterdir()} == files
