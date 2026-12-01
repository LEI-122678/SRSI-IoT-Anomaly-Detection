"""Archive only measurements from the public synthetic Phase 3A.1 fixture."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
from time import perf_counter

from opacus.optimizers import DPOptimizer
from opacus.validators import ModuleValidator
import psutil
import torch

from src.federated.record_privacy import ClientPrivacySession, PrivacyPlan, privacy_engine
from src.models.factory import MODEL_NAMES, initialize_model, state_hash
from src.models.privacy_variants import prepare_privacy_model

ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path("configs/phase_3a_privacy.json")
PROTOCOL = "phase-3a1-record-dp-v1"


def parse_plan(config):
    fixed = {
        "protocol": PROTOCOL, "privacy_unit": "one_processed_training_window_and_label",
        "adjacency": "add_remove_in_public_fixed_capacity_slots", "mechanism": "opacus_dp_sgd",
        "accountant": "rdp", "sampling": "independent_poisson_slots", "clipping": "flat_per_example_l2",
    }
    if any(config.get(k) != v for k, v in fixed.items()):
        raise ValueError("The mechanism, sampling, accountant and adjacency must match the validated protocol")
    if config.get("randomness") != {"synthetic": "fixed_public_seed", "privacy": "opacus_secure_mode_required"}:
        raise ValueError("Unexpected randomness policy")
    levels = config["noise_multipliers"]
    if not isinstance(levels, list) or len(levels) < 2:
        raise ValueError("At least two fixed noise levels are required")
    fixture = config["synthetic"]
    plans = tuple(PrivacyPlan(
        fixture["capacity"], fixture["expected_batch"], fixture["rounds"], config["max_grad_norm"],
        sigma, config["synthetic_delta"], fixture["learning_rate"], "synthetic", fixture["seed"]
    ) for sigma in levels)
    if levels != sorted(set(levels)):
        raise ValueError("Noise multipliers must be unique and ascending")
    return plans


def synthetic_slots(plan):
    features = torch.rand((plan.capacity, 5, 6), generator=torch.Generator().manual_seed(plan.synthetic_seed))
    labels = torch.arange(plan.capacity).remainder(2).float()
    occupied = torch.arange(plan.capacity) < (3 * plan.capacity // 4)
    return features, labels, occupied


def architecture_report(architecture, historical, features):
    old_hash = state_hash(historical.state_dict())
    issues = [type(issue).__name__ for issue in ModuleValidator.validate(historical)]
    candidate = prepare_privacy_model(architecture, historical).eval()
    historical.eval()
    with torch.no_grad():
        target = historical(features)
        observed = candidate(features)
        separate = torch.cat([candidate(w.unsqueeze(0)) for w in features])
    if not torch.allclose(target, observed, atol=1e-6, rtol=1e-5):
        raise RuntimeError(f"Synthetic forward equivalence failed for {architecture}")
    if not torch.allclose(observed, separate, atol=1e-6, rtol=1e-5):
        raise RuntimeError(f"Synthetic sample independence failed for {architecture}")
    if old_hash != state_hash(historical.state_dict()):
        raise RuntimeError("The historical parameters changed")
    return {
        "architecture": architecture, "official_historical_validation_issues": issues,
        "official_variant_validation_passed": not ModuleValidator.validate(candidate.train()),
        "historical_parameters": sum(p.numel() for p in historical.parameters()),
        "variant_parameters": sum(p.numel() for p in candidate.parameters()),
        "historical_state_keys": len(historical.state_dict()), "variant_state_keys": len(candidate.state_dict()),
        "logit_max_absolute_difference": float((target - observed).abs().max()),
        "batch_independence_max_absolute_difference": float((observed - separate).abs().max()),
        "historical_state_unchanged": True,
    }


def optimizer_probe(seed):
    """Check Opacus against an orthogonal clipping fixture and aggregate normal moments."""
    clipped = torch.nn.Parameter(torch.zeros(2, dtype=torch.float64))
    optimizer = DPOptimizer(torch.optim.SGD([clipped], lr=1), noise_multiplier=1.2,
                            max_grad_norm=1.5, expected_batch_size=1, loss_reduction="sum",
                            generator=torch.Generator().manual_seed(seed))
    clipped.grad_sample = torch.tensor([[3., 0.], [0., 4.]], dtype=torch.float64)
    optimizer.clip_and_accumulate()
    expected = torch.full((2,), 1.5, dtype=torch.float64)
    squared = (clipped.summed_grad - expected).abs().max().item()
    if squared > 1e-6:
        raise RuntimeError("The two synthetic gradients did not clip independently")
    sample_count = 8192
    param = torch.nn.Parameter(torch.zeros(sample_count, dtype=torch.float64))
    optimizer = DPOptimizer(torch.optim.SGD([param], lr=1), noise_multiplier=1.2,
                            max_grad_norm=1.5, expected_batch_size=1, loss_reduction="sum",
                            generator=torch.Generator().manual_seed(seed))
    param.grad_sample = torch.empty((0, sample_count), dtype=torch.float64)
    optimizer.step()
    expected_std = 1.2 * 1.5
    mean = float(param.detach().mean())
    std = float(param.detach().std())
    mean_tolerance = 6 * expected_std / sample_count**0.5
    std_tolerance = 6 * expected_std / (2 * (sample_count - 1))**0.5
    if abs(mean) > mean_tolerance or abs(std - expected_std) > std_tolerance:
        raise RuntimeError("Unexpected synthetic noise moments")
    return {"clipping_bound": 1.5, "num_orthogonal_examples": 2, "clipped_norms_within_bound": True,
            "clipped_sum_max_abs_error": squared, "noise_coordinates": sample_count,
            "noise_expected_std": expected_std, "noise_sample_mean": mean, "noise_sample_std": std,
            "mean_tolerance": mean_tolerance, "std_tolerance": std_tolerance, "empty_noise_only": True}


def evaluate(config):
    plans = parse_plan(config)
    init_seed = plans[0].synthetic_seed
    architectures, rounds = [], []
    process = psutil.Process()
    for architecture in MODEL_NAMES:
        first_input = synthetic_slots(plans[0])
        historical = initialize_model(architecture, init_seed)
        architectures.append(architecture_report(architecture, historical, first_input[0]))
        for plan in plans:
            features, labels, occupied = synthetic_slots(plan)
            inputs = tuple(value.clone() for value in (features, labels, occupied))
            with torch.random.fork_rng(devices=[]):
                torch.random.default_generator.manual_seed(init_seed)
                client = ClientPrivacySession(
                    architecture, plan, features, labels, occupied, initial_model=historical
                )
                state = None
                for _ in range(plan.rounds):
                    rss_before = process.memory_info().rss
                    start = perf_counter()
                    state = client.train_round(state)
                    elapsed = perf_counter() - start
                    rounds.append({"architecture": architecture, **client.budget(),
                                   "elapsed_seconds": elapsed, "rss_before_bytes": rss_before,
                                   "rss_after_bytes": process.memory_info().rss,
                                   "state_finite": all(torch.isfinite(t).all().item() for t in state.values())})
            if not all(torch.equal(a, b) for a, b in zip(inputs, (features, labels, occupied))):
                raise RuntimeError("The synthetic inputs were modified")
    try:
        privacy_engine("privacy")
    except RuntimeError:
        secure_available = False
    else:
        secure_available = True
    return architectures, rounds, optimizer_probe(init_seed), secure_available


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write_json(path, content):
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def run(config_path, destination):
    raw = config_path.read_bytes()
    config = json.loads(raw)
    parse_plan(config)
    destination.mkdir(exist_ok=False)
    threads = torch.get_num_threads()
    try:
        torch.set_num_threads(1)
        architectures, rounds, probe, secure = evaluate(config)
    finally:
        torch.set_num_threads(threads)
    (destination / "configuration.json").write_bytes(raw)
    write_json(destination / "architectures.json", architectures)
    write_json(destination / "rounds.json", rounds)
    write_json(destination / "mechanism_checks.json", probe)
    (destination / "README.md").write_text(
        "# Fase 3A.1 · Validação sintética\n\n"
        "Arquiteturas e telemetria referem-se exclusivamente ao ensaio artificial. "
        "Os valores de epsilon são cálculos do accountant para o mecanismo idealizado. "
        "A seed da configuração identifica dados públicos sintéticos. "
        "O RSS amostra o processo e o tempo inclui treino dos lotes e verificação do estado.\n",
        encoding="utf-8", newline="\n",
    )
    sources = (CONFIG, "requirements-privacy.txt", "src/evaluation/evaluate_record_privacy.py",
               "src/federated/record_privacy.py", "src/models/privacy_variants.py",
               "src/models/factory.py", "src/models/gru.py", "src/models/lstm.py", "src/models/transformer.py")
    manifest = {
        "protocol": PROTOCOL, "run_id": destination.name, "status": "completed", "scope": "public_synthetic_only",
        "secure_rng_probe_available": secure, "torch_threads": 1,
        "architectures": len(architectures), "synthetic_rounds": len(rounds),
        "sources_sha256": {str(n).replace("\\", "/"): digest(ROOT / n) for n in sources},
        "configuration_sha256": sha256(raw).hexdigest(),
        "artifacts_sha256": {p.name: digest(p) for p in sorted(destination.iterdir())},
        "environment": {"python": platform.python_version(), "system": platform.system(),
                        "system_release": platform.release(), "system_build": platform.version(),
                        "machine": platform.machine(), "device": "cpu",
                        "packages": {name: version(name) for name in
                                     ("torch", "flwr", "numpy", "scipy", "opacus", "opt-einsum", "psutil")}},
    }
    write_json(destination / "manifest.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = run(ROOT / CONFIG, args.output)
    print(json.dumps({key: manifest[key] for key in ("run_id", "synthetic_rounds", "secure_rng_probe_available")}))


if __name__ == "__main__":
    main()
