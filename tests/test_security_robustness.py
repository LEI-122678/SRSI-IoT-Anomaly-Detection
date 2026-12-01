from copy import deepcopy
from dataclasses import replace
import hashlib
import json

import pytest

from src.evaluation import compare_security_robustness as robustness
from src.evaluation.consolidate_security_baselines import BaselineRun, read_csv


REFERENCE_ID = "gru-s42-" + "0" * 32
CANDIDATE_ID = "gru-s42-" + "1" * 32
DIGEST = "a" * 64


def example_run(run_id, *, candidate=False):
    selected_round = 7 if candidate else 4
    history = []
    for round_id in range(21):
        history.append({
            "round": round_id,
            "loss": 0.1 if round_id == selected_round else 0.5,
            "f1": (0.25 if candidate and round_id else 0.0),
            "recall": (0.0 if candidate and round_id else 0.5),
            "fpr": (0.0 if candidate and round_id else 0.125),
            "accuracy": (0.5 if candidate and round_id else 0.75),
        })
    manifest = {
        "config": {"rounds": 20, "threshold": 0.5},
        "data": {"hashes": {"train.npz": DIGEST, "client_0.npy": DIGEST}},
        "initial_state_sha256": DIGEST, "protocol_config_sha256": DIGEST,
        "runtime": {"python": "fixture"},
        "source": {"protocol_document_sha256": DIGEST, "requirements_sha256": DIGEST,
                   "python_sha256": {"runner.py": DIGEST}},
    }
    if candidate:
        manifest["comparison"] = {
            "schema_version": 1, "baseline_run_id": REFERENCE_ID,
            "baseline_manifest_sha256": DIGEST, "condition_id": "synthetic-fixture",
            "condition_protocol_sha256": "b" * 64,
        }
    return BaselineRun(
        {"run_id": run_id, "model": "gru", "seed": 42, "selected_round": selected_round},
        history,
        {"elapsed_seconds": 18.0 if candidate else 20.0,
         "server_sent_payload_bytes": 4 if candidate else 0,
         "server_received_payload_bytes": 0},
        manifest,
        {"manifest.json": DIGEST},
    )


@pytest.fixture
def pair():
    return example_run(REFERENCE_ID), example_run(CANDIDATE_ID, candidate=True)


def test_matching_pair_and_delta_units(pair):
    baseline, candidate = pair
    reference, declaration = robustness.validate_pair(candidate, {REFERENCE_ID: baseline})
    assert reference is baseline
    metrics, costs = robustness.compare_pair(reference, candidate, declaration)
    assert len(metrics) == 23 * 5 and len(costs) == 3
    assert {row["reference_round"] for row in metrics if row["scope"] == "same_round"} == set(range(21))
    scopes = {row["scope"]: (row["reference_round"], row["candidate_round"])
              for row in metrics if row["scope"] != "same_round"}
    assert scopes == {"selected_independently": (4, 7), "final_round": (20, 20)}
    final = {row["metric"]: (row["unit"], row["delta"], row["absolute_delta"])
             for row in metrics if row["scope"] == "final_round"}
    assert final == {
        "f1": ("pp", 25, 25), "recall": ("pp", -50, 50), "fpr": ("pp", -12.5, 12.5),
        "accuracy": ("pp", -25, 25), "loss": ("BCE", 0, 0),
    }
    for row in metrics:
        if row["reference_round"] == row["candidate_round"] == 0:
            assert row["delta"] == 0
    assert [(row["unit"], row["delta"]) for row in costs] == [("s", -2), ("bytes", 4), ("bytes", 0)]


@pytest.mark.parametrize(("section", "key", "value", "expected"), [
    ("summary", "seed", 2026, "seed mismatch"),
    ("summary", "model", "lstm", "model mismatch"),
    ("manifest", "initial_state_sha256", "9" * 64, "initial state hash mismatch"),
    ("data_hashes", "train.npz", "c" * 64, "data or partition provenance mismatch"),
    ("data_hashes", "client_0.npy", "d" * 64, "data or partition provenance mismatch"),
    ("config", "rounds", 19, "training configuration mismatch"),
    ("config", "threshold", 0.7, "training configuration mismatch"),
    ("manifest", "protocol_config_sha256", "4" * 64, "training protocol hash mismatch"),
    ("source", "protocol_document_sha256", "9" * 64, "source protocol_document_sha256 mismatch"),
    ("comparison", "baseline_run_id", "missing", "must identify"),
    ("comparison", "baseline_manifest_sha256", "9" * 64, "reference manifest hash differs"),
    ("comparison", "schema_version", 2, "Unsupported comparison protocol"),
])
def test_rejects_incompatible_pair(pair, section, key, value, expected):
    baseline, candidate = pair
    candidate = deepcopy(candidate)
    field = {
        "summary": candidate.summary, "manifest": candidate.manifest,
        "config": candidate.manifest["config"], "source": candidate.manifest["source"],
        "comparison": candidate.manifest["comparison"],
        "data_hashes": candidate.manifest["data"]["hashes"],
    }[section]
    field[key] = value
    with pytest.raises(ValueError, match=expected):
        robustness.validate_pair(candidate, {REFERENCE_ID: baseline})


def test_rejects_round_sequence_or_round_zero_mismatch(pair):
    baseline, candidate = pair
    with pytest.raises(ValueError, match="round sequence mismatch"):
        robustness.validate_pair(replace(candidate, history=candidate.history[:-1]),
                                 {REFERENCE_ID: baseline})
    candidate.history[0]["f1"] = 0.2
    with pytest.raises(ValueError, match="round-zero metrics mismatch"):
        robustness.validate_pair(candidate, {REFERENCE_ID: baseline})


def test_variability_does_not_mix_scopes_and_handles_one_seed(pair):
    baseline, candidate = pair
    declaration = candidate.manifest["comparison"]
    rows, _ = robustness.compare_pair(baseline, candidate, declaration)
    round_twenty = [r for r in rows if r["reference_round"] == 20 and r["metric"] == "f1"]
    variants = [*round_twenty, {**round_twenty[0], "seed": 123, "delta": 5, "absolute_delta": 5}]
    summary = {row["scope"]: row for row in robustness.summarize_seeds(variants)}
    assert summary["same_round"]["round"] == 20
    assert summary["same_round"]["n"] == 2 and not summary["same_round"]["all_three_seeds"]
    assert summary["same_round"]["mean_delta"] == 15
    assert summary["same_round"]["sample_std_delta"] == pytest.approx(200**0.5)
    assert summary["final_round"]["round"] is None
    assert summary["final_round"]["n"] == 1
    assert summary["final_round"]["sample_std_delta"] is None


def write_fixture(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")


def test_read_only_inputs_and_output_nonreplacement(tmp_path, pair, monkeypatch):
    baseline, candidate = pair
    historical = tmp_path / "baseline-matrix-v1/baseline_manifest.json"
    write_fixture(historical, {"status": "completed", "run_ids": [REFERENCE_ID],
                               "run_artifacts_sha256": {REFERENCE_ID: baseline.artifact_hashes}})
    run_directory = tmp_path / "candidates" / CANDIDATE_ID
    marker = run_directory / "manifest.json"
    write_fixture(marker, candidate.manifest)
    input_hashes = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in (historical, marker)}
    monkeypatch.setattr(robustness, "load_matrix", lambda *args: [baseline])
    monkeypatch.setattr(robustness, "load_run", lambda *args: candidate)
    output = robustness.create_comparison(tmp_path, historical, [run_directory], "paired-review")
    assert len(read_csv(output / "paired_metrics.csv")) == 115
    assert len(read_csv(output / "paired_costs.csv")) == 3
    manifest = json.loads((output / "comparison_manifest.json").read_bytes())
    assert manifest["pairs"][0]["baseline_run_id"] == REFERENCE_ID
    assert manifest["status"] == "completed"
    assert manifest["reference_archive_manifest_sha256"] == input_hashes[historical]
    assert set(manifest["outputs_sha256"]) == {
        "paired_metrics.csv", "paired_costs.csv", "paired_seed_summary.csv",
    }
    before = {path: path.read_bytes() for path in output.iterdir()}
    with pytest.raises(FileExistsError):
        robustness.create_comparison(tmp_path, historical, [run_directory], "paired-review")
    assert {path: path.read_bytes() for path in output.iterdir()} == before
    assert input_hashes == {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in input_hashes}


def test_rejects_archive_hash_mismatch(tmp_path, pair, monkeypatch):
    baseline, _ = pair
    historical = tmp_path / "baseline-matrix-v1/baseline_manifest.json"
    write_fixture(historical, {"status": "completed", "run_ids": [REFERENCE_ID],
                               "run_artifacts_sha256": {REFERENCE_ID: {"manifest.json": "c" * 64}}})
    monkeypatch.setattr(robustness, "load_matrix", lambda *args: [baseline])
    with pytest.raises(ValueError, match="reference artifacts do not match"):
        robustness.load_references(tmp_path, historical)
