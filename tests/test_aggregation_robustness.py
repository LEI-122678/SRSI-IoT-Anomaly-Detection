from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

import pytest
import torch

from src.evaluation import evaluate_aggregation_robustness as evaluation


def plan_for(*ids):
    plan = json.loads((evaluation.ROOT / evaluation.PLAN_PATH).read_bytes())
    plan["cases"] = [c for c in plan["cases"] if c["id"] in ids]
    return plan


def test_distances_use_coordinate_and_reference_denominators():
    assert evaluation.distance([3, -1], [Fraction(1), Fraction(-2)]) == {
        "coordinates": 2, "mean_absolute": 1.5, "reference_l1": 3.0,
        "relative_l1": 1.0, "mean_squared": 2.5, "max_absolute": 2.0,
    }
    assert evaluation.distance([0], [Fraction(0)])["relative_l1"] is None
    assert evaluation.distance([2], [Fraction(0)])["mean_squared"] == 4
    with pytest.raises(ValueError):
        evaluation.distance([0], [])


def test_weighted_even_median_and_trimmed_math():
    estimators = evaluation.independent_estimators(
        [(1, [1, -8]), (2, [2, -4]), (1, [8, 0]), (4, [20, 2])]
    )
    assert estimators == {
        "fedavg": [Fraction(93, 8), Fraction(-1)],
        "coordinate_median": [Fraction(5), Fraction(-2)],
        "trimmed_mean": [Fraction(5), Fraction(-2)],
    }
    exact = evaluation.independent_estimators([(1, [float(2**54)]), (1, [1.0]), (1, [-float(2**54)])])
    assert exact["fedavg"] == [Fraction(1, 3)]


def test_reproducibility_and_comparable_orders():
    plan = plan_for("W02", "N01")
    fixtures, observations, _ = evaluation.evaluate(plan)
    repeated, again, _ = evaluation.evaluate(deepcopy(plan))
    assert fixtures == repeated
    assert observations == again
    assert len(observations) == 2 * 3 * 120
    for case in ("W02", "N01"):
        orders = [[tuple(r["order"]) for r in observations if r["case_id"] == case and r["strategy"] == key]
                  for key in evaluation.STRATEGIES]
        assert orders[0] == orders[1] == orders[2]
        assert len(set(orders[0])) == 120
    assert all(r["tensor_contract_preserved"] and r["all_finite"] and r["within_numerical_bound"]
               for r in observations)


def test_quorum_and_preservation():
    fixtures, observations, telemetry = evaluation.evaluate(plan_for("Q00", "Q01", "Q02", "Q03", "Q06"))
    refused = [r for r in observations if r["status"] == "insufficient_quorum"]
    assert len(refused) == 30
    assert all(r["prior_preserved"] and r["synthetic_distance"] is None for r in refused)
    assert all(r["aggregation_ns"] is None for r in telemetry if r["status"] == "insufficient_quorum")
    assert all(r["accepted"] == 2 and r["rejected"] == 1 for r in refused if r["case_id"] == "Q06")
    assert all(r["observed"] == next(f["prior"] for f in fixtures if f["case_id"] == r["case_id"])
               for r in refused)
    canonical = {r["strategy"]: r for r in observations
                 if r["case_id"] == "Q03" and r["permutation"] == 0}
    assert canonical["coordinate_median"]["observed"] == canonical["trimmed_mean"]["observed"]


def test_detects_mutation_of_contributions(monkeypatch):
    original = evaluation.aggregate_validated_round
    calls = 0

    def mutate(contract, prior, entries, spec):
        nonlocal calls
        calls += 1
        result = original(contract, prior, entries, spec)
        if calls == 9:
            entries[0].tensors["matrix"].neg_()
        return result

    monkeypatch.setattr(evaluation, "aggregate_validated_round", mutate)
    with pytest.raises(RuntimeError, match="modified"):
        evaluation.evaluate(plan_for("Q03"))


def test_run_archives_hashes_without_checkpoints_and_protects_existing_output(tmp_path, monkeypatch):
    # The fixture directory contains only code metadata and the tiny input.
    for name in ("src/evaluation", "src/federated"):
        (tmp_path / name).mkdir(parents=True)
    for name in ("src/evaluation/evaluate_aggregation_robustness.py",
                 "src/evaluation/plot_aggregation_robustness.py",
                 "src/federated/robust_aggregation.py", "src/federated/contribution_validation.py",
                 "src/federated/telemetry.py", "requirements.txt"):
        (tmp_path / name).write_bytes((evaluation.ROOT / name).read_bytes())
    config = tmp_path / "input.json"
    config.write_text(json.dumps(plan_for("Q03", "Q06")), encoding="utf-8")
    monkeypatch.setattr(evaluation, "ROOT", tmp_path)
    output = tmp_path / "new-run"
    threads = torch.get_num_threads()
    manifest = evaluation.run(config, output, figures=False)
    assert torch.get_num_threads() == threads
    assert manifest["counts"] == {"completed": 18, "insufficient_quorum": 18}
    assert {p.name for p in output.iterdir()} == set(manifest["artifacts_sha256"]) | {"manifest.json"}
    for field, root in (("artifacts_sha256", output), ("source_sha256", tmp_path)):
        assert all(sha256((root / name).read_bytes()).hexdigest() == value
                   for name, value in manifest[field].items())
    original = (output / "manifest.json").read_bytes()
    with pytest.raises(FileExistsError):
        evaluation.run(config, output, figures=False)
    assert (output / "manifest.json").read_bytes() == original
    assert not list(Path(tmp_path).rglob("*.pt"))


def test_protocol_rejects_strategy_change():
    plan = plan_for("Q03")
    plan["strategies"]["trimmed_mean"] = 0
    with pytest.raises(ValueError, match="registered"):
        evaluation.evaluate(plan)
