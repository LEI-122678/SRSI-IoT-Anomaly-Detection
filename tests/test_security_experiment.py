import csv
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from uuid import UUID

from flwr.app import ArrayRecord, MetricRecord, RecordDict
import numpy as np
import pytest
import torch

from src.federated import run_experiment as runner
from src.federated.experiment_data import (
    ExperimentData, WindowSplit, load_development_data, parse_split,
    validate_data, validate_scaler,
)
from src.federated.local_training import EXAMPLES_KEY
from src.federated.telemetry import array_payload_bytes
from src.models.factory import initialize_model, model_arguments, state_hash
from src.preprocessing.prepare_v2_ip_generalization import EVALUATION_IPS, FEATURES


CONFIG_PATH = Path(__file__).resolve().parents[1] / "configs" / "security_experiments.json"
COUNTS = {"gru": 3873, "lstm": 5153, "transformer": 9025}


@pytest.fixture
def synthetic_data():
    rng = np.random.default_rng(42)

    def split(ips):
        y = np.tile([0, 1], len(ips)).astype(np.int64)
        x = rng.normal(size=(len(y), 5, 6)).astype(np.float32)
        return WindowSplit(x, y, tuple(ip for ip in ips for _ in range(2)))

    train = split([f"192.0.2.{i}" for i in range(1, 6)])
    validation = split(["198.51.100.1"])
    partitions = tuple(np.array([2 * i, 2 * i + 1]) for i in range(5))
    return ExperimentData(train, validation, partitions, {})


@pytest.fixture
def git_metadata(monkeypatch):
    metadata = {"commit": "7" * 40, "dirty": True, "status": [" M README.md"]}
    monkeypatch.setattr(runner, "git_snapshot", lambda root: metadata)
    return metadata


@pytest.mark.parametrize("name", COUNTS)
def test_factory_and_initialization(name):
    model = initialize_model(name, 42)
    model.eval()
    out = model(torch.zeros((3, 5, 6)))
    assert out.shape == (3,)
    assert torch.isfinite(out).all()
    assert sum(parameter.numel() for parameter in model.parameters()) == COUNTS[name]
    assert state_hash(model.state_dict()) == state_hash(initialize_model(name, 42).state_dict())
    assert state_hash(model.state_dict()) != state_hash(initialize_model(name, 123).state_dict())


def test_protocol_config_and_dataset_guard(tmp_path):
    protocol, digest = runner.load_config(CONFIG_PATH, "transformer", 2026)
    assert protocol.rounds == 20
    assert protocol.effective()["model_arguments"] == model_arguments("transformer")
    assert digest == sha256(CONFIG_PATH.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="not allowed"):
        runner.load_config(CONFIG_PATH, "gru", 7)
    invalid = json.loads(CONFIG_PATH.read_text())
    invalid["dataset"] = "v2c_final"
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported"):
        runner.load_config(path, "gru", 42)


@pytest.mark.parametrize("case", ["shared", "reserved", "bad_shape", "duplicate",
                                 "out_of_bounds", "invalid_type", "shared_client_ip"])
def test_partition_and_split_validation(synthetic_data, case):
    data = synthetic_data
    validate_data(data, input_size=6, num_clients=5)
    validation = data.validation
    partitions = data.partitions
    if case == "shared":
        data = replace(data, validation=replace(validation, ips=data.train.ips[:2]))
    elif case == "reserved":
        data = replace(data, validation=replace(validation, ips=(next(iter(EVALUATION_IPS)),) * 2))
    elif case == "bad_shape":
        data = replace(data, validation=replace(validation, x=validation.x[:, :4]))
    else:
        invalid = {
            "duplicate": (np.array([0, 1]), *partitions[1:4], np.array([8, 8])),
            "out_of_bounds": (*partitions[:-1], np.array([8, 10])),
            "invalid_type": (partitions[0].astype(float), *partitions[1:]),
            "shared_client_ip": (np.array([0, 2]), np.array([1, 3]), *partitions[2:]),
        }
        data = replace(data, partitions=invalid[case])
    with pytest.raises(ValueError):
        validate_data(data, input_size=6, num_clients=5)


def test_loader_has_no_fallback_to_final_files(tmp_path):
    base = tmp_path / "data/processed/ton_iot_v2/ip_generalization"
    base.mkdir(parents=True)
    (base / "evaluation.npz").write_bytes(b"reserved")
    (base / "train.npz").write_bytes(b"final")
    with pytest.raises(FileNotFoundError, match="internal_validation"):
        load_development_data(tmp_path)


def test_run_directory_cannot_overwrite(tmp_path):
    run_dir = runner.allocate_run(tmp_path, "same-id")
    marker = run_dir / "manifest.json"
    marker.write_text("original", encoding="utf-8")
    with pytest.raises(FileExistsError):
        runner.allocate_run(tmp_path, "same-id")
    assert marker.read_text() == "original"
    with pytest.raises(ValueError, match="identifier"):
        runner.allocate_run(tmp_path, "../unsafe")


def test_weighted_fedavg_and_serialized_bytes():
    args = [
        RecordDict({
            "arrays": ArrayRecord({"weight": torch.tensor([value])}),
            "metrics": MetricRecord({EXAMPLES_KEY: examples}),
        })
        for value, examples in [(2.0, 1), (6.0, 3)]
    ]
    state = runner.AGGREGATORS["fedavg"](args, EXAMPLES_KEY)
    torch.testing.assert_close(state.to_torch_state_dict()["weight"], torch.tensor([5.0]))
    assert array_payload_bytes(state) == len(state["weight"].data) > 4


@pytest.mark.parametrize("name", COUNTS)
def test_synthetic_one_round_end_to_end(tmp_path, monkeypatch, synthetic_data, git_metadata, name):
    config, source_hash = runner.load_config(CONFIG_PATH, name, 42)
    config = replace(config, rounds=1, batch_size=2)
    observed = []
    train_client = runner.train_client

    def track_client(client_config, *args):
        observed.append(client_config)
        return train_client(client_config, *args)

    monkeypatch.setattr(runner, "train_client", track_client)
    run_dir = runner.execute_run(tmp_path, config, source_hash, data_loader=lambda root: synthetic_data)
    assert len(observed) == 5 and all(client_config is config for client_config in observed)
    assert {path.name for path in run_dir.iterdir()} == {
        "config.json", "manifest.json", "report.json", "validation_history.csv",
        "telemetry.csv", "model_best.pt", "model_last.pt",
    }

    def read_json(name):
        return json.loads((run_dir / name).read_bytes())

    manifest = read_json("manifest.json")
    report = read_json("report.json")
    assert manifest["run_id"] == report["run_id"] == run_dir.name
    assert manifest["status"] == report["status"] == "completed"
    assert manifest["started_at"] <= manifest["finished_at"]
    assert manifest["config"] == read_json("config.json") == config.effective()
    assert manifest["effective_config_sha256"] == sha256((run_dir / "config.json").read_bytes()).hexdigest()
    assert manifest["git"] == git_metadata
    assert manifest["data"]["source"] == "synthetic"
    assert manifest["data"]["client_windows"] == [2] * 5
    assert manifest["initial_state_sha256"] == state_hash(initialize_model(name, 42).state_dict())
    assert report["num_parameters"] == COUNTS[name] and report["elapsed_seconds"] > 0
    assert report["rounds_completed"] == 1 and not report["network_traffic_measured"]

    def read_csv(name):
        with (run_dir / name).open(newline="", encoding="utf-8") as file:
            return list(csv.DictReader(file))

    history = read_csv("validation_history.csv")
    assert [int(row["round"]) for row in history] == [0, 1]
    assert sum(int(history[1][label]) for label in ("tn", "fp", "fn", "tp")) == 2

    telemetry = read_csv("telemetry.csv")
    assert [row["scope"] for row in telemetry] == ["client"] * 5 + ["round", "run"]
    assert len({row["pid"] for row in telemetry}) == 1
    assert all(int(row["rss_after_bytes"]) > 0 for row in telemetry)
    assert all(row["network_traffic_bytes"] == "" for row in telemetry)
    for direction, reverse in (("sent", "received"), ("received", "sent")):
        total = sum(int(row[f"parameters_{direction}_payload_bytes"]) for row in telemetry[:5])
        assert total == int(telemetry[5][f"parameters_{reverse}_payload_bytes"]) > 0

    for filename, selection in (("model_best.pt", "minimum_validation_loss"),
                                ("model_last.pt", "last_round")):
        checkpoint = torch.load(run_dir / filename, weights_only=True)
        assert checkpoint["round"] == 1 and checkpoint["selection"] == selection
        assert checkpoint["config"] == config.effective()


@pytest.mark.parametrize(
    ("exception", "status"), [(ValueError, "error"), (KeyboardInterrupt, "interrupted")],
)
def test_manifest_records_failed_or_interrupted_run(tmp_path, git_metadata, exception, status):
    config, source_hash = runner.load_config(CONFIG_PATH, "gru", 42)

    def failing_loader(root):
        raise exception("details not written to the manifest")

    with pytest.raises(exception):
        runner.execute_run(tmp_path, config, source_hash, data_loader=failing_loader)
    manifest_path, = (tmp_path / "results/security").glob("*/manifest.json")
    manifest = json.loads(manifest_path.read_bytes())
    assert manifest["status"] == status
    assert manifest["error"] == {"type": exception.__name__}
    assert manifest["finished_at"]
    assert not (manifest_path.parent / "report.json").exists()


@pytest.mark.parametrize(("field", "value", "message"), [
    ("mean", [0.0] * 5, "one numeric value"),
    ("mean", [float("nan")] * 6, "finite"),
    ("scale", [1.0] * 5, "one numeric value"),
    ("scale", [float("inf")] * 6, "finite"),
    ("scale", [0.0] * 6, "strictly positive"),
    ("scale", [-1.0] * 6, "strictly positive"),
    ("scale", [True] * 6, "one numeric value"),
    ("features", list(reversed(FEATURES)), "scaler protocol"),
])
def test_scaler_validation(field, value, message):
    scaler = {
        "features": FEATURES, "mean": [0.0] * 6, "scale": [1.0] * 6,
        "window_size": 5, "transform": "log1p_then_standard_scaler",
        "fitted_on": "internal_train_ips_only",
    }
    validate_scaler(scaler)
    with pytest.raises(ValueError, match=message):
        validate_scaler({**scaler, field: value})


@pytest.mark.parametrize(("case", "message"), [
    ("valid_overlap", None),
    ("duplicate", "Duplicate window metadata key"),
    ("wrong_label_order", "label order"),
    ("same_label_permutation", "Overlapping window features"),
])
def test_metadata_alignment(case, message):
    features = np.arange(7 * 6, dtype=np.float32).reshape(7, 6)
    x = np.stack([features[i:i + 5] for i in range(3)])
    minutes = [1200, 1260, 1320]
    labels = [0, 0, 1]
    if case == "duplicate":
        minutes[1] = minutes[0]
    if case == "same_label_permutation":
        x[[0, 1]] = x[[1, 0]]
    if case == "wrong_label_order":
        labels.reverse()
    arrays = BytesIO()
    np.savez(arrays, X=x, y=np.array([0, 0, 1]))
    rows = "".join(f"192.0.2.1,1970-01-01,{minute},{label}\n"
                   for minute, label in zip(minutes, labels, strict=True))
    metadata = ("src_ip,date,end_minute,label\n" + rows).encode()
    if message:
        with pytest.raises(ValueError, match=message):
            parse_split(arrays.getvalue(), metadata)
    else:
        split = parse_split(arrays.getvalue(), metadata)
        assert np.array_equal(split.x[0, 1:], split.x[1, :-1])


def test_classification_metrics():
    class FixedLogits(torch.nn.Module):
        def forward(self, x):
            return x[:, 0, 0]

    config, _ = runner.load_config(CONFIG_PATH, "gru", 42)
    logits = [-2.0, -0.5, -1.0, 1.5, -0.6, -0.1, 0.0]
    x = np.zeros((len(logits), 5, 6), dtype=np.float32)
    x[:, 0, 0] = logits
    labels = np.array([0, 0, 0, 0, 1, 1, 1])
    split = WindowSplit(x, labels, ("192.0.2.1",) * len(labels))
    metrics = runner.evaluate(FixedLogits(), split, config, round_id=3)
    expected_loss = np.mean(np.logaddexp(0.0, logits) - labels * logits)
    assert metrics == pytest.approx({
        "round": 3, "tn": 3, "fp": 1, "fn": 2, "tp": 1,
        "accuracy": 4 / 7, "f1": 0.4, "precision": 0.5, "recall": 1 / 3,
        "fpr": 0.25, "loss": expected_loss,
    })


def test_source_snapshot_tracks_working_files(tmp_path):
    source = runner.ROOT / "src/federated/run_experiment.py"
    protocol = runner.ROOT / runner.PROTOCOL_DOCUMENT
    _, source_hash = runner.load_config(CONFIG_PATH, "gru", 42)
    snapshot = runner.source_snapshot(runner.ROOT, CONFIG_PATH, source_hash)
    assert snapshot["protocol_document_sha256"] == sha256(protocol.read_bytes()).hexdigest()
    assert snapshot["requirements_sha256"] == sha256((runner.ROOT / "requirements.txt").read_bytes()).hexdigest()
    assert snapshot["protocol_config"] == {"path": "configs/security_experiments.json", "sha256": source_hash}
    assert snapshot["python_sha256"][source.relative_to(runner.ROOT).as_posix()] == sha256(source.read_bytes()).hexdigest()
    assert set(snapshot["python_sha256"]) == set(runner.RUN_SOURCES)

    for name in (*runner.RUN_SOURCES, runner.PROTOCOL_DOCUMENT, "requirements.txt"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((runner.ROOT / name).read_bytes())
    changed = tmp_path / source.relative_to(runner.ROOT)
    changed.write_bytes(changed.read_bytes() + b"\n# working-tree edit\n")
    modified = runner.source_snapshot(tmp_path, CONFIG_PATH, source_hash)
    assert modified["python_sha256"][source.relative_to(runner.ROOT).as_posix()] == sha256(changed.read_bytes()).hexdigest()
    assert {
        name for name, digest in snapshot["python_sha256"].items()
        if modified["python_sha256"][name] != digest
    } == {source.relative_to(runner.ROOT).as_posix()}
    assert modified["protocol_config"] == {"path": None, "sha256": source_hash}


def test_two_synthetic_runs_are_reproducible(tmp_path, synthetic_data, git_metadata):
    config, source_hash = runner.load_config(CONFIG_PATH, "gru", 42)
    config = replace(config, rounds=2, batch_size=2)
    one, two = [
        runner.execute_run(tmp_path, config, source_hash, data_loader=lambda root: synthetic_data)
        for _ in range(2)
    ]
    assert one != two
    assert (one / "validation_history.csv").read_bytes() == (two / "validation_history.csv").read_bytes()
    reports = [json.loads((run / "report.json").read_bytes()) for run in (one, two)]
    for report in reports:
        report.pop("run_id")
        report.pop("elapsed_seconds")
    assert reports[0] == reports[1]
    manifests = [json.loads((run / "manifest.json").read_bytes()) for run in (one, two)]
    for field in ("initial_state_sha256", "best_state_sha256", "last_state_sha256"):
        assert manifests[0][field] == manifests[1][field]
        assert len(manifests[0][field]) == 64
    for run, manifest in zip((one, two), manifests, strict=True):
        assert manifest["initial_state_sha256"] == state_hash(initialize_model("gru", 42).state_dict())
        for selection in ("best", "last"):
            checkpoint = torch.load(run / f"model_{selection}.pt", weights_only=True)
            assert manifest[f"{selection}_state_sha256"] == checkpoint["state_sha256"]
            assert checkpoint["state_sha256"] == state_hash(checkpoint["model_state_dict"])
            assert checkpoint["initial_state_sha256"] == manifest["initial_state_sha256"]


def test_best_checkpoint_excludes_round_zero_and_keeps_first_tie(
    tmp_path, synthetic_data, git_metadata, monkeypatch,
):
    config, source_hash = runner.load_config(CONFIG_PATH, "gru", 42)
    config = replace(config, rounds=3, batch_size=2)
    evaluate = runner.evaluate

    def controlled_loss(model, split, config, round_id):
        return {**evaluate(model, split, config, round_id),
                "loss": [0.01, 0.4, 0.2, 0.2][round_id]}

    monkeypatch.setattr(runner, "evaluate", controlled_loss)
    run = runner.execute_run(tmp_path, config, source_hash, data_loader=lambda root: synthetic_data)
    best = torch.load(run / "model_best.pt", weights_only=True)
    last = torch.load(run / "model_last.pt", weights_only=True)
    report = json.loads((run / "report.json").read_bytes())
    assert best["round"] == report["best"]["round"] == 2
    assert last["round"] == report["last"]["round"] == 3
    assert best["state_sha256"] != last["state_sha256"]


def test_run_collision_leaves_all_artifacts_intact(tmp_path, synthetic_data, git_metadata, monkeypatch):
    config, source_hash = runner.load_config(CONFIG_PATH, "gru", 42)
    config = replace(config, rounds=1, batch_size=2)
    monkeypatch.setattr(runner, "uuid4", lambda: UUID(int=1))
    first = runner.execute_run(tmp_path, config, source_hash, data_loader=lambda root: synthetic_data)
    original = {file.name: file.read_bytes() for file in first.iterdir()}
    with pytest.raises(FileExistsError):
        runner.execute_run(tmp_path, config, source_hash, data_loader=lambda root: synthetic_data)
    assert {file.name: file.read_bytes() for file in first.iterdir()} == original
