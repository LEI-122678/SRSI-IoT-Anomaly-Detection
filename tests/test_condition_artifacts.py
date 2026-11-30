from hashlib import sha256
import json
from types import SimpleNamespace

import pytest

from src.evaluation import compare_security_robustness as comparison
from src.federated.startup_conditions import EVENT_FIELDS, STARTUP_RUNNER, parse_effective_condition


def write_json(path, value):
    path.write_bytes(json.dumps(value).encode("utf-8"))
    return sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def condition_run(tmp_path):
    directory = tmp_path / "candidate"
    directory.mkdir()
    effective = {"schema_version": 1, "name": "transient-startup-failure", "event_count": 2,
                 "event": "temporary_unavailability", "schedule_seed": 1030, "wait_ms": 25}
    schedule = sorted(parse_effective_condition(effective).schedule(20, 5))
    configuration_hash = write_json(directory / "condition.json", effective)
    events = directory / "condition_events.csv"
    events.write_bytes((",".join(EVENT_FIELDS) + "\n" + "".join(
        f"{r},{c},temporary_unavailability,2,0.025,0.026\n" for r, c in schedule
    )).encode())
    metadata = {
        "configuration": effective, "configuration_sha256": configuration_hash,
        "schedule": [{"round": r, "client_id": c} for r, c in schedule],
        "event_log_sha256": sha256(events.read_bytes()).hexdigest(),
    }
    write_json(directory / "report.json", {"condition_events": 2})
    declaration = {"condition_id": effective["name"], "condition_protocol_sha256": configuration_hash}
    run = SimpleNamespace(manifest={"condition": metadata, "source": {"python_sha256": {STARTUP_RUNNER: "a"*64}},
                                    "config": {"num_clients": 5, "rounds": 20}})
    return directory, run, declaration


def add_source(directory, run, *, wait_ms=25, path="configs/phase_1b_conditions.json"):
    metadata = run.manifest["condition"]
    effective = metadata["configuration"]
    settings = {key: value for key, value in effective.items() if key not in {"name", "schema_version"}}
    digest = write_json(directory / "condition_source.json", {
        "schema_version": 1, "conditions": {effective["name"]: {**settings, "wait_ms": wait_ms}},
    })
    metadata["artifact_schema_version"] = 2
    metadata["definition_source"] = {"path": path, "sha256": digest}
    return digest


@pytest.mark.parametrize("version", [1, 2])
def test_valid_condition_schemas(condition_run, version):
    directory, run, declaration = condition_run
    before = {path.name: path.read_bytes() for path in directory.iterdir()}
    expected = {"condition.json": declaration["condition_protocol_sha256"],
                "condition_events.csv": run.manifest["condition"]["event_log_sha256"]}
    if version == 2:
        expected["condition_source.json"] = add_source(directory, run)
    assert comparison.validate_condition_artifacts(directory, run, declaration) == expected
    assert all((directory / name).read_bytes() == contents for name, contents in before.items())


@pytest.mark.parametrize("name", ["condition.json", "condition_events.csv"])
def test_missing_or_corrupted_sidecars(condition_run, name):
    directory, run, declaration = condition_run
    path = directory / name
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(ValueError, match="hash mismatch"):
        comparison.validate_condition_artifacts(directory, run, declaration)
    path.unlink()
    with pytest.raises(ValueError, match="Missing or linked"):
        comparison.validate_condition_artifacts(directory, run, declaration)


@pytest.mark.parametrize("problem,reason", [
    ("duplicate", "Duplicate condition event"),
    ("event_type", "wrong type"),
    ("attempts", "Inconsistent condition event values"),
    ("nan", "Inconsistent condition event values"),
    ("extra_column", "Malformed condition event row"),
    ("unlogged_slot", "does not cover"),
])
def test_rejects_bad_event_content_even_with_matching_hash(condition_run, problem, reason):
    directory, run, declaration = condition_run
    path = directory / "condition_events.csv"
    rows = path.read_text().splitlines()
    if problem == "duplicate":
        rows.append(rows[1])
    elif problem == "event_type":
        rows[1] = rows[1].replace("temporary_unavailability", "startup_latency")
    elif problem == "attempts":
        rows[1] = rows[1].replace(",2,0.025", ",1,0.025")
    elif problem == "nan":
        rows[1] = rows[1].replace("0.026", "NaN")
    elif problem == "extra_column":
        rows[1] += ",extra"
    else:
        rows.pop()
    path.write_bytes(("\n".join(rows) + "\n").encode())
    run.manifest["condition"]["event_log_sha256"] = sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match=reason):
        comparison.validate_condition_artifacts(directory, run, declaration)


@pytest.mark.parametrize("problem,reason", [
    ("identity", "identity mismatch"),
    ("effective", "does not match the manifest"),
    ("schedule", "schedule does not match"),
    ("report", "count differs from the report"),
    ("removed_manifest", "Missing or invalid condition manifest"),
])
def test_rejects_mismatched_metadata(condition_run, problem, reason):
    directory, run, declaration = condition_run
    metadata = run.manifest["condition"]
    if problem == "identity":
        declaration["condition_id"] = "renamed"
    elif problem == "effective":
        metadata["configuration"]["wait_ms"] = 40
    elif problem == "schedule":
        metadata["schedule"].reverse()
    elif problem == "report":
        write_json(directory / "report.json", {"condition_events": True})
    else:
        run.manifest.pop("condition")
    with pytest.raises(ValueError, match=reason):
        comparison.validate_condition_artifacts(directory, run, declaration)


@pytest.mark.parametrize("problem,reason", [
    ("missing", "Missing or linked"),
    ("corrupt", "hash mismatch"),
    ("different_profile", "source does not match"),
    ("path_traversal", "Invalid condition definition source path"),
    ("downgrade", "requires artifact schema 2"),
])
def test_rejects_invalid_v2_sources(condition_run, problem, reason):
    directory, run, declaration = condition_run
    add_source(directory, run, wait_ms=40 if problem == "different_profile" else 25,
               path="configs/../other.json" if problem == "path_traversal" else "configs/phase_1b_conditions.json")
    path = directory / "condition_source.json"
    if problem == "missing":
        path.unlink()
    elif problem == "corrupt":
        path.write_bytes(path.read_bytes() + b"x")
    elif problem == "downgrade":
        run.manifest["condition"].pop("artifact_schema_version")
    with pytest.raises(ValueError, match=reason):
        comparison.validate_condition_artifacts(directory, run, declaration)


def test_comparison_rejects_before_writing_output(condition_run, tmp_path, monkeypatch):
    directory, run, declaration = condition_run
    (directory / "condition_events.csv").unlink()
    monkeypatch.setattr(comparison, "load_references", lambda *args: {})
    monkeypatch.setattr(comparison, "load_run", lambda *args: run)
    monkeypatch.setattr(comparison, "validate_pair", lambda *args: (run, declaration))
    with pytest.raises(ValueError, match="Missing or linked"):
        comparison.create_comparison(tmp_path, tmp_path / "protocol.json", [directory], "paired-review")
    assert not (tmp_path / "paired-review").exists()
