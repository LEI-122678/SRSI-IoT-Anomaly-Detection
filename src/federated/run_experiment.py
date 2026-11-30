"""Run the Phase 1A benign reference on the V2-C internal partitions."""

import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
import math
from pathlib import Path
import platform
import re
import subprocess
from time import perf_counter
from uuid import uuid4

from flwr.app import ArrayRecord
from flwr.serverapp.strategy.strategy_utils import aggregate_arrayrecords
import torch
from torch.nn import functional as F

from src.federated.experiment_data import load_development_data, validate_data
from src.federated.local_training import EXAMPLES_KEY, train_client
from src.federated.telemetry import TELEMETRY_FIELDS, array_payload_bytes, process_rss, record
from src.models.factory import MODEL_NAMES, initialize_model, model_arguments, state_hash


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs/security_experiments.json"
PROTOCOL_DOCUMENT = "docs/experiments/security-protocol.md"
RUN_SOURCES = (
    "src/__init__.py",
    "src/federated/__init__.py",
    "src/federated/experiment_data.py",
    "src/federated/local_training.py",
    "src/federated/run_experiment.py",
    "src/federated/telemetry.py",
    "src/models/__init__.py",
    "src/models/factory.py",
    "src/models/gru.py",
    "src/models/lstm.py",
    "src/models/transformer.py",
    "src/preprocessing/__init__.py",
    "src/preprocessing/prepare_v2_ip_generalization.py",
)
VALIDATION_FIELDS = ("round", "loss", "f1", "accuracy", "precision", "recall", "fpr",
                     "tn", "fp", "fn", "tp")
AGGREGATORS = {"fedavg": aggregate_arrayrecords}


@dataclass(frozen=True)
class RunConfig:
    schema_version: int
    dataset: str
    model: str
    seed: int
    num_clients: int
    rounds: int
    local_epochs: int
    batch_size: int
    learning_rate: float
    threshold: float
    aggregation: str
    backend: str
    device: str

    def effective(self):
        return {
            **asdict(self),
            "model_arguments": model_arguments(self.model),
            "train_optimizer": "Adam",
            "train_loss": "BCEWithLogitsLoss",
            "gradient_max_norm": 1.0,
            "torch_threads": 1,
            "deterministic_algorithms": True,
        }


def load_config(path, model, seed):
    contents = path.read_bytes()
    options = json.loads(contents)
    models, seeds = options.pop("models"), options.pop("seeds")
    if (not isinstance(models, list) or not models
            or any(name not in MODEL_NAMES for name in models)
            or not isinstance(seeds, list) or not seeds
            or any(type(value) is not int or not 0 <= value < 2**32 for value in seeds)):
        raise ValueError("Invalid protocol architectures or seeds")
    if model not in models or seed not in seeds:
        raise ValueError("Architecture or seed is not allowed by the protocol")
    config = RunConfig(model=model, seed=seed, **options)
    if (type(config.schema_version) is not int or config.schema_version != 1
            or config.dataset != "v2c_internal" or config.backend != "flower_in_process"
            or config.device != "cpu" or config.aggregation not in AGGREGATORS
            or type(config.num_clients) is not int or config.num_clients != 5):
        raise ValueError("Unsupported Phase 1A protocol settings")
    for value in (config.rounds, config.local_epochs, config.batch_size):
        if type(value) is not int or value < 1:
            raise ValueError("Rounds, local epochs and batch size must be positive integers")
    for value in (config.learning_rate, config.threshold):
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError("Learning rate and threshold must be positive finite numbers")
    if config.threshold >= 1:
        raise ValueError("Threshold must be between zero and one")
    return config, sha256(contents).hexdigest()


def allocate_run(root, run_id):
    root = root.resolve(strict=True)
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,80}", run_id):
        raise ValueError("Invalid run identifier")
    destination = root / "results" / "security"
    if destination.resolve() != destination:
        raise ValueError("Unexpected results/security destination")
    destination.mkdir(parents=True, exist_ok=True)
    run_dir = destination / run_id
    run_dir.mkdir(exist_ok=False)
    return run_dir


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def git_snapshot(root):
    def read(*args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", "-c", "core.quotepath=false", *args],
            cwd=root, encoding="utf-8", stderr=subprocess.PIPE,
        )

    status = read("status", "--porcelain=v1", "--untracked-files=all").splitlines()
    return {"commit": read("rev-parse", "HEAD").strip(), "dirty": bool(status), "status": status}


def source_snapshot(code_root, protocol_path, source_hash):
    path = protocol_path.resolve()
    relative = path.relative_to(code_root).as_posix() if path.is_relative_to(code_root) else None
    return {
        "python_sha256": {
            name: sha256((code_root / name).read_bytes()).hexdigest() for name in RUN_SOURCES
        },
        "requirements_sha256": sha256((code_root / "requirements.txt").read_bytes()).hexdigest(),
        "protocol_document_sha256": sha256((code_root / PROTOCOL_DOCUMENT).read_bytes()).hexdigest(),
        "protocol_config": {"path": relative, "sha256": source_hash},
    }


def write_json(path, value):
    contents = (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(contents)
    temporary.replace(path)
    return sha256(contents).hexdigest()


def make_manifest(run_id, config, source_hash):
    return {
        "schema_version": 1,
        "run_id": run_id,
        "status": "running",
        "started_at": utc_now(),
        "finished_at": None,
        "config": config.effective(),
        "protocol_config_sha256": source_hash,
        "effective_config_sha256": None,
        "data": None,
        "initial_state_sha256": None,
        "best_state_sha256": None,
        "last_state_sha256": None,
        "source": None,
        "git": None,
        "runtime": None,
        "error": None,
    }


def runtime_snapshot():
    dependencies = ("torch", "flwr", "ray", "numpy", "pandas", "scikit-learn", "psutil")
    return {
        "python": platform.python_version(),
        "platform": platform.system(),
        "architecture": platform.machine(),
        "packages": {name: version(name) for name in dependencies},
        "randomness": {
            "initialization": "PyTorch CPU generator seeded with the run seed",
            "local_training": "Python, NumPy, PyTorch CPU and batch RNG use seed + 100 * round + client_id",
            "client_order": "ascending partition ID; all five clients",
            "flower": "ordered in-process ArrayRecord aggregation; no asynchronous Grid",
            "ray": "inactive; scheduling, worker placement and reply arrival order not exercised",
        },
    }


@torch.inference_mode()
def evaluate(model, split, config, round_id):
    model.eval()
    x = torch.from_numpy(split.x)
    y = torch.as_tensor(split.y, dtype=torch.float32)
    logits = torch.cat([model(batch) for batch in x.split(config.batch_size)])
    loss = F.binary_cross_entropy_with_logits(logits, y).item()
    if not math.isfinite(loss) or not torch.isfinite(logits).all():
        raise ValueError("Nonfinite validation metrics")
    predicted = logits.sigmoid() >= config.threshold
    actual = y.bool()
    tn = int((~predicted & ~actual).sum())
    fp = int((predicted & ~actual).sum())
    fn = int((~predicted & actual).sum())
    tp = int((predicted & actual).sum())
    return {
        "round": round_id,
        "loss": loss,
        "f1": 2 * tp / (2 * tp + fp + fn),
        "accuracy": (tp + tn) / len(y),
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn),
        "fpr": fp / (fp + tn),
        "tn": tn, "fp": fp, "fn": fn, "tp": tp,
    }


def save_checkpoint(path, model, config, metrics, selection, initial_hash):
    state = model.state_dict()
    digest = state_hash(state)
    torch.save({
        "model_state_dict": state,
        "state_sha256": digest,
        "config": config.effective(),
        "round": metrics["round"],
        "metrics": metrics,
        "selection": selection,
        "initial_state_sha256": initial_hash,
    }, path)
    return digest


def train_round(model, config, data, round_id, telemetry):
    round_start, round_rss = perf_counter(), process_rss()
    global_arrays = ArrayRecord(model.state_dict())
    download_bytes = array_payload_bytes(global_arrays)
    updates = []
    upload_bytes = 0
    for client_id, indices in enumerate(data.partitions):
        update = train_client(config, global_arrays, data.train.x[indices],
                              data.train.y[indices], round_id, client_id)
        updates.append(update)
        size = array_payload_bytes(update["arrays"])
        upload_bytes += size
        metrics = update["metrics"]
        telemetry.writerow(record(
            "client", metrics["training_seconds"], metrics["rss_before"],
            metrics["rss_after"], round_id=round_id, client_id=client_id,
            sent=size, received=download_bytes,
        ))

    arrays = AGGREGATORS[config.aggregation](updates, EXAMPLES_KEY)
    model.load_state_dict(arrays.to_torch_state_dict(), strict=True)
    validation = evaluate(model, data.validation, config, round_id)
    telemetry.writerow(record(
        "round", perf_counter() - round_start, round_rss, process_rss(),
        round_id=round_id, sent=download_bytes * len(updates), received=upload_bytes,
    ))
    return validation


def train_and_record(run_dir, config, data, model, initial_hash, started, started_rss):
    with (
        (run_dir / "validation_history.csv").open("x", encoding="utf-8", newline="") as history_file,
        (run_dir / "telemetry.csv").open("x", encoding="utf-8", newline="") as telemetry_file,
    ):
        history = csv.DictWriter(history_file, fieldnames=VALIDATION_FIELDS)
        telemetry = csv.DictWriter(telemetry_file, fieldnames=TELEMETRY_FIELDS)
        history.writeheader()
        telemetry.writeheader()
        history.writerow(evaluate(model, data.validation, config, 0))

        best = None
        for round_id in range(1, config.rounds + 1):
            last = train_round(model, config, data, round_id, telemetry)
            history.writerow(last)
            if best is None or last["loss"] < best["loss"]:
                best = last
                best_hash = save_checkpoint(run_dir / "model_best.pt", model, config, best,
                                            "minimum_validation_loss", initial_hash)
            history_file.flush()
            telemetry_file.flush()

        last_hash = save_checkpoint(run_dir / "model_last.pt", model, config, last,
                                    "last_round", initial_hash)
        elapsed = perf_counter() - started
        telemetry.writerow(record("run", elapsed, started_rss, process_rss()))

    return {
        "status": "completed",
        "rounds_completed": config.rounds,
        "train_windows": len(data.train.y),
        "validation_windows": len(data.validation.y),
        "num_parameters": sum(parameter.numel() for parameter in model.parameters()),
        "elapsed_seconds": elapsed,
        "best": best,
        "last": last,
        "best_state_sha256": best_hash,
        "last_state_sha256": last_hash,
        "network_traffic_measured": False,
    }


def execute_run(root, config, source_hash, *, protocol_path=DEFAULT_CONFIG,
                data_loader=load_development_data):
    started, started_rss = perf_counter(), process_rss()
    run_id = f"{config.model}-s{config.seed}-{uuid4().hex}"
    run_dir = allocate_run(root, run_id)
    manifest_path = run_dir / "manifest.json"
    manifest = make_manifest(run_id, config, source_hash)
    write_json(manifest_path, manifest)
    try:
        manifest["git"] = git_snapshot(root)
        manifest["source"] = source_snapshot(ROOT, protocol_path, source_hash)
        manifest["runtime"] = runtime_snapshot()
        manifest["effective_config_sha256"] = write_json(run_dir / "config.json", manifest["config"])
        data = data_loader(root)
        validate_data(data, model_arguments(config.model)["input_size"], config.num_clients)
        manifest["data"] = {
            "source": data.source,
            "hashes": data.hashes,
            "train_windows": len(data.train.y),
            "validation_windows": len(data.validation.y),
            "train_ips": len(set(data.train.ips)),
            "validation_ips": len(set(data.validation.ips)),
            "client_windows": [len(indices) for indices in data.partitions],
        }
        threads = torch.get_num_threads()
        deterministic = torch.are_deterministic_algorithms_enabled()
        warn_only = torch.is_deterministic_algorithms_warn_only_enabled()
        try:
            torch.set_num_threads(1)
            torch.use_deterministic_algorithms(True)
            with torch.random.fork_rng(devices=[]):
                model = initialize_model(config.model, config.seed)
                initial_hash = state_hash(model.state_dict())
                manifest["initial_state_sha256"] = initial_hash
                write_json(manifest_path, manifest)
                report = train_and_record(run_dir, config, data, model, initial_hash,
                                          started, started_rss)
        finally:
            torch.use_deterministic_algorithms(deterministic, warn_only=warn_only)
            torch.set_num_threads(threads)
        write_json(run_dir / "report.json", {"run_id": run_id, **report})
        manifest["best_state_sha256"] = report["best_state_sha256"]
        manifest["last_state_sha256"] = report["last_state_sha256"]
        manifest["status"] = "completed"
    except BaseException as error:
        manifest["status"] = (
            "interrupted" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "error"
        )
        manifest["error"] = {"type": type(error).__name__}
        raise
    finally:
        manifest["finished_at"] = utc_now()
        write_json(manifest_path, manifest)
    return run_dir


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--model", choices=MODEL_NAMES, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--check-only", action="store_true", help="Validate inputs without training")
    args = parser.parse_args()
    config, source_hash = load_config(args.config, args.model, args.seed)
    if args.check_only:
        data = load_development_data(ROOT)
        print(f"V2-C internal: {len(data.train.y)} train windows / {len(set(data.train.ips))} IPs, "
              f"{len(data.validation.y)} validation windows / {len(set(data.validation.ips))} IPs.")
        print(f"{len(data.partitions)} disjoint client partitions; "
              "no reserved IPs. Inputs validated without training.")
    else:
        run_dir = execute_run(ROOT, config, source_hash, protocol_path=args.config)
        print(run_dir.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
