import csv
import json
from collections import Counter
from decimal import Decimal
from math import isclose

import pytest

from src.evaluation.consolidate_phase_5a import METRICS, OUT, ROOT, build, digest, rounded, verify_frozen
from src.evaluation.historical_integrity import (
    PHASE_5A_POLICY, PHASE_5A_SANITIZATION, phase_5a_artifact, sanitized_bytes,
    source_status, verify_sanitization,
)

DIRECTORY = ROOT / OUT


def policy():
    return json.loads((ROOT / PHASE_5A_POLICY).read_bytes())

def read_csv(name):
    with (DIRECTORY / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))

def read_json(name):
    return json.loads(phase_5a_artifact(ROOT, name, policy()["canonical_artifacts"]))

def test_manifest_and_sources():
    manifest = read_json("manifest.json")
    rules = policy()
    aliases = rules["canonical_artifacts"]
    present = {p.name for p in DIRECTORY.iterdir()} - {"manifest.json"}
    assert set(manifest["artifacts_sha256"]) == present | set(aliases)
    for name, value in manifest["artifacts_sha256"].items():
        assert digest(phase_5a_artifact(ROOT, name, aliases)) == value
        if name in aliases:
            assert digest((ROOT / aliases[name]).read_bytes()) == value
    assert rules["manifest"] == OUT + "manifest.json"
    assert set(rules["text"]) <= set(manifest["source_sha256"])
    statuses = verify_frozen()
    catalog = json.loads((ROOT / PHASE_5A_SANITIZATION).read_bytes())
    assert {name for name, status in statuses.items() if status == "sanitized"} == catalog["entries"].keys()

    outputs, sources = build()
    assert sources.keys() == manifest["source_sha256"].keys()
    assert all(phase_5a_artifact(ROOT, name, aliases) == value for name, value in outputs.items())


@pytest.mark.parametrize(("field", "value"), [
    ("f1", 0.9), ("count", 11), ("seed", 7), ("seconds", 3.0),
    ("checkpoint", "<CHECKPOINT_DIR>/other.pt"), ("extra", []),
])
def test_sanitization_rejects_changes_outside_authorized_value(field, value):
    report = dict(checkpoint="/example/old/weights.pt", f1=0.8, count=10, seed=42, seconds=2.0)
    original = json.dumps(report).encode()
    public = sanitized_bytes(original, "checkpoint")
    expected = digest(original)
    entry = dict(sha256=digest(public), historical_blob_sha256=expected,
                 historical_manifest_sha256=expected, field="checkpoint")
    assert verify_sanitization(original, public, entry)
    assert source_status(public, expected, sanitized=entry) == "sanitized"
    edited = json.loads(public)
    edited[field] = value
    modified = json.dumps(edited).encode()
    assert source_status(modified, expected, sanitized=entry) == "different"
    assert not verify_sanitization(original, modified, dict(entry, sha256=digest(modified)))
    assert source_status(public, "0" * 64, sanitized=entry) == "different"
    assert source_status(None, expected, sanitized=entry) == "missing"


def test_inventory_units_and_no_double_counting():
    rows = read_csv("experimental-inventory.csv")
    assert len({(r["phase"], r["identifier"]) for r in rows}) == len(rows)
    counts = Counter(r["phase"] for r in rows if r["category"] == "principal")
    assert (counts["1A"], counts["2B"], counts["3A.2b"], counts["4B.2"]) == (9, 18, 36, 54)
    reused = [r for r in rows if "piloto reutilizado" in r["status"]]
    assert len(reused) == 2 and {r["phase"] for r in reused} == {"3A.2b"}
    dp = [r for r in rows if r["phase"] == "3A.2b"]
    assert {r["nature"] for r in dp} == {"real"}
    assert {r["release"] for r in dp} == {"só administrativo; métricas restritas"}
    assert not set(METRICS).intersection(dp[0])
    assert sum(r["phase"] == "2C" for r in rows) == 60

def test_classification_pairs_rounds_and_units():
    rows = read_csv("classification-endpoints.csv")
    assert len(rows) == 81 and {r["round"] for r in rows if r["endpoint"] == "final"} == {"20"}
    endpoints = {(r["run_id"], r["endpoint"]): r for r in rows}
    pairs = read_csv("aggregation-pairs.csv")
    assert len({r["run_id"] for r in pairs}) == 18
    assert len({r["baseline_run_id"] for r in pairs}) == 9
    for pair in pairs:
        assert pair["unit"] == ("BCE" if pair["metric"] == "loss" else "pp")
        factor = 100 if pair["unit"] == "pp" else 1
        ref = float(pair["reference_value"])
        candidate = float(pair["candidate_value"])
        assert isclose(float(pair["delta"]), factor * (candidate - ref), abs_tol=1e-12)
        if pair["scope"] == "same_round":
            assert pair["reference_round"] == pair["candidate_round"]
        else:
            assert float(endpoints[(pair["run_id"], pair["scope"])][pair["metric"]]) == candidate
            assert float(endpoints[(pair["baseline_run_id"], pair["scope"])][pair["metric"]]) == ref

def test_communication_cohorts_and_denominator():
    wsl = read_json("tcp-wsl2-sessions.json")
    windows = read_json("tcp-windows-sessions.json")
    assert len(windows) == 15
    assert len(wsl) == 27 and sum(x["rounds"] for x in wsl) == 540
    assert sum(x["warmup_rounds"] for x in wsl) == 54
    assert sum(x["contributions"] for x in wsl) == 2700
    assert set(Counter((s["architecture"], s["mode"]) for s in wsl).values()) == {3}
    for session in [*wsl, *windows]:
        assert isclose(session["rates"]["measured_rounds"]["contributions"],
                       session["contributions"] / session["duration_seconds"]["measured_rounds"])

def test_ipc_pairs_participation_and_rounding():
    source = read_json("secagg-groups-and-pairs.json")
    rows = read_json("secagg-participation.json")
    assert len(rows) == 54 and sum(r["uploaded"] for r in rows) == 234
    assert len(source["matched_sessions"]) == 27
    assert source["execution"]["clipped_coordinates"] == 0
    assert read_json("secagg-pilot-and-conformance.json")["conformance"]["expected_refusals"] == 2
    for row in rows:
        case = row["case"]
        assert row["uploaded"] == (3 if case["scenario"] == "D1" else 5)
        if case["scenario"] == "D2" and case["method"] == "secaggplus":
            assert len(row["unmask_survivors"]) == 3 if isinstance(row["unmask_survivors"], list) else row["unmask_survivors"] == 3
    assert rounded(374.74609375, 1) == Decimal("374.7")
    assert rounded(2.675, 2) == Decimal("2.68")

def test_cost_layers_and_comparability():
    rows = read_csv("cost-inventory.csv")
    for row in rows:
        assert row["unit"] and row["denominator"] and row["boundary"]
        assert int(row["independent_repetitions"]) > 0
        if row["layer"] == "TCP":
            assert row["platform"] in {"Windows", "WSL2"}
            assert "sem cabeçalhos" in row["boundary"]
        if row["layer"] == "IPC":
            assert row["platform"] == "WSL2"
            assert "secagg" in row["source"]
    comparisons = {r["comparison"]: r["classification"] for r in read_csv("comparability.csv")}
    assert comparisons["1A Adam / 3A SGD sem ruído"] == "Apenas contextual"
    assert comparisons["4A fluxo TCP / 4B protobuf IPC"] == "Não comparável"
    assert comparisons["3A DP / controlo próprio SGD na ronda 20"] == "Diretamente comparável"

@pytest.mark.parametrize("filename", ["v2c-final.csv", "v2c-internal.csv"])
def test_historical_confusion_matrices(filename):
    rows = read_csv(filename)
    assert len(rows) == 18
    for row in rows:
        tn, fp, fn, tp = [float(row[k]) for k in ("tn", "fp", "fn", "tp")]
        assert isclose(float(row["accuracy"]), (tn + tp) / (tn + tp + fp + fn))
        assert isclose(float(row["fpr"]), fp / (fp + tn))
        assert isclose(float(row["f1"]), 2 * tp / (2 * tp + fp + fn))

