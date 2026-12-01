"""Read and validate the allowlisted V2-C development artifacts."""

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO, StringIO
from ipaddress import ip_address
import json
from pathlib import Path

import numpy as np

from src.models.factory import WINDOW_STEPS, model_arguments
from src.preprocessing.prepare_v2_ip_generalization import EVALUATION_IPS, FEATURES


_BASE = Path("data/processed/ton_iot_v2/ip_generalization")
_INTERNAL = _BASE / "internal_validation"
_PARTITIONS = _BASE / "federated_internal"


@dataclass(frozen=True)
class WindowSplit:
    x: np.ndarray
    y: np.ndarray
    ips: tuple[str, ...]


@dataclass(frozen=True)
class ExperimentData:
    train: WindowSplit
    validation: WindowSplit
    partitions: tuple[np.ndarray, ...]
    hashes: dict[str, str]
    source: str = "synthetic"


def parse_split(arrays, metadata):
    with np.load(BytesIO(arrays), allow_pickle=False) as archive:
        x, y = archive["X"], archive["y"]
    reader = csv.DictReader(StringIO(metadata.decode("utf-8-sig"), newline=""))
    required = {"src_ip", "date", "end_minute", "label"}
    if not required <= set(reader.fieldnames or ()):
        raise ValueError("Missing window metadata columns")
    rows = list(reader)
    ips = tuple(str(ip_address(row["src_ip"])) for row in rows)
    labels = [int(row["label"]) for row in rows]
    if not np.array_equal(y, labels) or x.ndim != 3 or len(x) != len(rows):
        raise ValueError("Window arrays differ from metadata length or label order")

    positions = {}
    for position, (ip, row) in enumerate(zip(ips, rows, strict=True)):
        minute = int(row["end_minute"])
        if minute % 60 or datetime.fromtimestamp(minute, timezone.utc).date().isoformat() != row["date"]:
            raise ValueError("Invalid end_minute or UTC date in window metadata")
        key = (ip, minute)
        if key in positions:
            raise ValueError("Duplicate window metadata key (src_ip, end_minute)")
        positions[key] = position

    for (ip, minute), position in positions.items():
        previous = positions.get((ip, minute - 60))
        if previous is not None and not np.array_equal(x[previous, 1:], x[position, :-1]):
            raise ValueError("Overlapping window features disagree with metadata order")
    return WindowSplit(x, y, ips)


def validate_scaler(scaler):
    if (not isinstance(scaler, dict)
            or scaler.get("fitted_on") != "internal_train_ips_only"
            or scaler.get("features") != FEATURES
            or scaler.get("window_size") != WINDOW_STEPS
            or scaler.get("transform") != "log1p_then_standard_scaler"):
        raise ValueError("Unexpected V2-C internal scaler protocol")
    for field in ("mean", "scale"):
        values = scaler.get(field)
        if (not isinstance(values, list) or len(values) != len(FEATURES)
                or any(type(value) not in (int, float) for value in values)):
            raise ValueError(f"Scaler {field} must have one numeric value per feature")
        try:
            numeric = np.asarray(values, dtype=np.float64)
        except OverflowError as error:
            raise ValueError(f"Scaler {field} values must be finite") from error
        if not np.isfinite(numeric).all():
            raise ValueError(f"Scaler {field} values must be finite")
        if field == "scale" and (numeric <= 0).any():
            raise ValueError("Scaler scale values must be strictly positive")


def validate_data(data, input_size, num_clients):
    reserved = {str(ip_address(ip)) for ip in EVALUATION_IPS}
    for split in (data.train, data.validation):
        if (split.x.shape != (len(split.ips), WINDOW_STEPS, input_size)
                or split.x.dtype != np.float32
                or not np.isfinite(split.x).all()):
            raise ValueError("Invalid feature windows")
        if (split.y.shape != (len(split.ips),)
                or split.y.dtype.kind not in "biuf"
                or set(np.unique(split.y)) != {0, 1}):
            raise ValueError("Invalid binary labels")
    train_ips = {str(ip_address(ip)) for ip in data.train.ips}
    validation_ips = {str(ip_address(ip)) for ip in data.validation.ips}
    if (train_ips | validation_ips) & reserved or train_ips & validation_ips:
        raise ValueError("Development splits contain shared or reserved IPs")

    if len(data.partitions) != num_clients:
        raise ValueError("Unexpected number of client partitions")
    for indices in data.partitions:
        if indices.ndim != 1 or indices.size == 0 or indices.dtype.kind not in "iu":
            raise ValueError("Each partition must contain nonempty integer indices")
    if not np.array_equal(np.sort(np.concatenate(data.partitions)), np.arange(len(data.train.y))):
        raise ValueError("Client partitions must cover all training windows exactly once")

    seen_ips = set()
    for indices in data.partitions:
        ips = {str(ip_address(data.train.ips[i])) for i in indices}
        if seen_ips & ips:
            raise ValueError("A source IP appears in multiple client partitions")
        seen_ips.update(ips)


def load_development_data(root):
    root = root.resolve(strict=True)
    hashes = {}

    def read(relative_path):
        expected = root / relative_path
        if expected.resolve(strict=True) != expected:
            raise ValueError(f"Unexpected target for {relative_path.as_posix()}")
        contents = expected.read_bytes()
        hashes[relative_path.as_posix()] = sha256(contents).hexdigest()
        return contents

    splits = []
    for name in ("internal_train", "internal_validation"):
        try:
            splits.append(parse_split(
                read(_INTERNAL / f"{name}.npz"), read(_INTERNAL / f"{name}_metadata.csv")
            ))
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error
    train, validation = splits
    partitions = tuple(
        np.load(BytesIO(read(_PARTITIONS / f"client_{client}_indices.npy")), allow_pickle=False)
        for client in range(5)
    )
    validate_scaler(json.loads(read(_INTERNAL / "scaler.json")))
    data = ExperimentData(train, validation, partitions, hashes, source="v2c_internal")
    validate_data(data, model_arguments("gru")["input_size"], 5)
    if (len(train.y), len(set(train.ips)), len(validation.y), len(set(validation.ips))) != (
        15951, 30, 5060, 7
    ):
        raise ValueError("Dataset sizes differ from the V2-C development protocol")
    return data
