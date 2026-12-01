from dataclasses import replace

import pytest

from src.evaluation.compare_security_robustness import validate_pair
from src.evaluation.consolidate_aggregation_utility import LABEL_METRICS, matrix_rows, summarize, consolidate
from src.evaluation.consolidate_security_baselines import BaselineRun
from src.federated.run_aggregation_experiment import TIMING_FIELDS, load_plan
from src.models.factory import initialize_model


def synthetic_run(model, seed, run_id, *, selected=4, f1=0.5):
    rows = [{"round": r, "f1": f1 if r else 0.1, "loss": 0.5, "accuracy": 0.5,
             "precision": 0.5, "recall": 0.5, "fpr": 0.1} for r in range(21)]
    return BaselineRun(
        {"run_id": run_id, "model": model, "seed": seed, "selected_round": selected},
        rows, {"elapsed_seconds": 19, "server_sent_payload_bytes": 100, "server_received_payload_bytes": 100,
               "rss_max_observed_bytes": 200}, {}, {},
    )


def test_reconstruct_matrix_with_round_and_selection_scopes():
    plan, _ = load_plan()
    references, candidates = {}, {}
    for model in plan["models"]:
        logical = sum(value.numel()*value.element_size()
                      for value in initialize_model(model,42).state_dict().values())*5
        timings = [
            {**dict.fromkeys(TIMING_FIELDS, 0), "round": round_id, "logical_bytes_per_direction": logical,
             "encoded_tensor_bytes_observed": 42}
            for round_id in range(1,21)
        ]
        for seed in plan["seeds"]:
            reference = synthetic_run(model, seed, f"reference-{model}-{seed}")
            references[reference.summary["run_id"]] = reference
            for strategy in plan["candidate_order"]:
                run = synthetic_run(model, seed, f"{strategy}-{model}-{seed}", selected=7, f1=0.625)
                candidates[strategy, model, seed] = (run, timings)
    rows, history, pairs, costs = matrix_rows(references, candidates, plan)
    assert (len(rows), len(history), len(pairs), len(costs)) == (27,567,2484,27)
    assert set(LABEL_METRICS) == {"loss", "f1", "accuracy", "precision", "recall", "fpr"}
    grouped = {row["scope"]: (row["reference_round"], row["candidate_round"]) for row in pairs}
    assert grouped["selected"] == (4,7) and grouped["final"] == (20,20)
    assert all(row["delta"] == 12.5 for row in pairs if row["metric"] == "f1" and row["scope"] == "final")
    assert all(row["encoded_tensor_bytes_observed"] is None for row in costs if row["strategy"] == "fedavg")
    assert all(row["encoded_tensor_bytes_observed"] == 840 for row in costs if row["strategy"] != "fedavg")


def test_sample_statistics_use_paired_differences():
    result = summarize([{"g":"a","delta":0},{"g":"a","delta":1},{"g":"a","delta":2},
                        {"g":"empty","delta":None}], ("g",), "delta")
    assert result[0] == {"g":"a","n":3,"mean":1,"sample_std":1,"minimum":0,"maximum":2}
    assert result[1]["n"] == 0 and result[1]["mean"] is None


def test_common_comparator_keeps_strict_training_config():
    baseline = synthetic_run("gru",42,"reference")
    digest = "a"*64
    meta = {"initial_state_sha256":digest,"data":{},"protocol_config_sha256":digest,
            "config":{"aggregation":"fedavg","rounds":20,"threshold":0.5},
            "runtime":{},"source":{"python_sha256":{"common.py":digest},
                                  "protocol_document_sha256":digest,"requirements_sha256":digest}}
    baseline = replace(baseline, manifest=meta, artifact_hashes={"manifest.json":digest})
    candidate = synthetic_run("gru",42,"candidate")
    declaration = {"schema_version":1,"baseline_run_id":"reference","baseline_manifest_sha256":digest,
                   "condition_id":"coordinate_median","condition_protocol_sha256":digest}
    candidate = replace(candidate, manifest={**meta,"comparison":declaration})
    assert validate_pair(candidate,{"reference":baseline})[0] is baseline
    candidate.manifest["config"] = {**meta["config"],"aggregation":"coordinate_median"}
    with pytest.raises(ValueError,match="effective training configuration mismatch"):
        validate_pair(candidate,{"reference":baseline})


def test_consolidation_does_not_replace_outputs_or_touch_archive(tmp_path):
    security = tmp_path/"results/security"
    existing = security/"utility-review"
    existing.mkdir(parents=True)
    marker = existing/"README.md"
    marker.write_bytes(b"immutable")
    reference = security/"baseline-matrix-v1"
    reference.mkdir()
    archived = reference/"baseline_manifest.json"
    archived.write_bytes(b"archive")
    with pytest.raises(FileExistsError):
        consolidate(tmp_path, [], tmp_path/"control","utility-review")
    assert marker.read_bytes() == b"immutable" and archived.read_bytes() == b"archive"
