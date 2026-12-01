"""Verify the official secure RNG path using a public synthetic fixture only."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform

from opacus.accountants import RDPAccountant
from opacus.optimizers import DPOptimizer
import torch
import torchcsprng

from src.federated.record_privacy import ClientPrivacySession, PrivacyPlan, optimization_step, privacy_engine
from src.models.factory import MODEL_NAMES, initialize_model

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = "78c1bd0576ce4666be5f611cc1c6733b6c022ccd"
PLAN = PrivacyPlan(12, 2, 2, 1.0, 1.2, 0.001, 0.05, "privacy")


def assert_secure_sources(session):
    rng = session._engine.secure_rng
    if (rng is None or not session._engine.secure_mode or not session._optimizer.secure_mode
            or session._optimizer.generator is not rng or session._loader.batch_sampler.generator is not rng
            or session._loader.batch_sampler.sample_rate != 1 / PLAN.steps_per_round):
        raise RuntimeError("The secure engine must supply the RNG for both sampling and noise")


def different(left, right):
    if left.keys() != right.keys():
        raise RuntimeError("Unexpected model schema mismatch between synthetic sessions")
    return any(not torch.equal(left[k], right[k]) for k in left)


def optimizer_probe():
    engine = privacy_engine("privacy")
    param = torch.nn.Parameter(torch.zeros(2, dtype=torch.float64))
    optimizer = DPOptimizer(
        torch.optim.SGD([param], lr=1), noise_multiplier=1.2, max_grad_norm=1.5,
        expected_batch_size=1, loss_reduction="sum", generator=engine.secure_rng, secure_mode=True,
    )
    param.grad_sample = torch.tensor([[3., 0.], [0., 4.]], dtype=torch.float64)
    optimizer.clip_and_accumulate()
    torch.testing.assert_close(param.summed_grad, torch.full_like(param, 1.5), atol=1e-6, rtol=0)
    # A separate noise-only check avoids inspecting the stream used by any client.
    count = 8192
    param = torch.nn.Parameter(torch.zeros(count, dtype=torch.float64))
    optimizer = DPOptimizer(
        torch.optim.SGD([param], lr=1), noise_multiplier=1.2, max_grad_norm=1.5,
        expected_batch_size=1, loss_reduction="sum", generator=engine.secure_rng, secure_mode=True,
    )
    param.grad_sample = torch.empty((0, count), dtype=torch.float64)
    optimizer.step()
    sigma = 1.2 * 1.5
    noise = param.detach()
    if (abs(float(noise.mean())) > 6 * sigma / count ** .5
            or abs(float(noise.std()) - sigma) > 6 * sigma / (2 * (count - 1)) ** .5):
        raise RuntimeError("Secure noise moments fell outside the synthetic tolerances")
    return {"per_example_clipping_passed": True, "secure_noise_moments_passed": True,
            "noise_coordinates_checked": count, "probe_clipping_norm": 1.5, "expected_noise_std": sigma}


def validate_architecture(architecture):
    x = torch.linspace(-1, 1, PLAN.capacity * 5 * 6).reshape(PLAN.capacity, 5, 6)
    y = torch.arange(PLAN.capacity).remainder(2).float()
    occupied = torch.arange(PLAN.capacity) < 9
    baseline = initialize_model(architecture, 42)
    a, b, empty = (ClientPrivacySession(architecture, PLAN, x, y, occupied, initial_model=baseline)
                   for _ in range(3))
    for client in (a, b, empty):
        assert_secure_sources(client)
    if len({id(client._engine.secure_rng) for client in (a, b, empty)}) != 3:
        raise RuntimeError("Expected distinct generators for independent secure sessions")
    # Keep this probe outside the rounds transcript. A zero-length batch is a counted draw.
    old = {k: t.detach().clone() for k,t in empty._base.state_dict().items()}
    optimization_step(empty._model, empty._optimizer, (x[:0], y[:0], occupied[:0]))
    if (empty.budget()["steps"] != 1 or not different(old, empty._base.state_dict())
            or not all(torch.isfinite(t).all() for t in empty._base.state_dict().values())):
        raise RuntimeError("A secure empty step must add noise and account for the draw")
    # Reset only the public dropout stream before each matched pair of local calls.
    # Neither secure generator receives a seed or has its state inspected.
    left = right = None
    budgets = []
    accountant = RDPAccountant()
    for round_id in range(1, PLAN.rounds + 1):
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(42 + round_id)
            left = a.train_round(left)
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(42 + round_id)
            right = b.train_round(right)
        for _ in range(PLAN.steps_per_round):
            accountant.step(noise_multiplier=PLAN.noise_multiplier, sample_rate=1 / PLAN.steps_per_round)
        if (a.budget() != b.budget() or a.budget()["steps"] != round_id * PLAN.steps_per_round
                or a.budget()["epsilon"] != accountant.get_epsilon(PLAN.delta) or not different(left, right)
                or not all(torch.isfinite(t).all() for state in (left,right) for t in state.values())):
            raise RuntimeError("Secure synthetic sessions did not satisfy the budget or state checks")
        budgets.append(a.budget())
    return {"architecture": architecture, "official_secure_sampling_and_noise": True,
            "distinct_sessions": True, "empty_noise_only_step_accounted": True, "finite_parameters": True,
            "different_states_with_independent_rng": True, "budget_per_session": budgets}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_proposed_schedule():
    config = json.loads((ROOT / "configs/phase_3a_privacy.json").read_bytes())
    proposed = config["proposed"]
    plan = PrivacyPlan(proposed["fixed_client_capacity"], proposed["expected_batch"], proposed["rounds"],
                       config["max_grad_norm"], config["noise_multipliers"][1],
                       config["proposed_private_delta"], PLAN.learning_rate, "privacy")
    client = ClientPrivacySession("gru", plan, torch.zeros((plan.capacity, 5, 6)),
                                  torch.zeros(plan.capacity), torch.zeros(plan.capacity, dtype=torch.bool))
    budget = client.budget()
    if plan.steps_per_round != proposed["steps_per_round"] or budget["steps"] != 0:
        raise RuntimeError("The proposed schedule must initialize without spending a privacy step")
    return {"capacity": plan.capacity, "expected_batch": plan.expected_batch, "rounds": plan.rounds,
            "steps_per_round": plan.steps_per_round, "sample_rate": budget["sample_rate"], "steps_executed": 0}


def write_json(path, content):
    path.write_text(json.dumps(content, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def run(destination, wheel):
    if torchcsprng.git_version != UPSTREAM:
        raise RuntimeError("Run against the registered official source revision")
    destination.mkdir(exist_ok=False)
    threads = torch.get_num_threads()
    try:
        torch.set_num_threads(1)
        mechanisms = optimizer_probe()
        models = [validate_architecture(model) for model in MODEL_NAMES]
        proposed = check_proposed_schedule()
    finally:
        torch.set_num_threads(threads)
    write_json(destination / "secure_mechanism.json", mechanisms)
    write_json(destination / "secure_sessions.json", models)
    write_json(destination / "proposed_schedule.json", proposed)
    files = ("src/evaluation/validate_secure_privacy.py", "src/federated/record_privacy.py",
             "src/models/privacy_variants.py", "src/models/factory.py", "src/models/gru.py",
             "src/models/lstm.py", "src/models/transformer.py", "configs/phase_3a_privacy.json")
    result = {
        "run_id": destination.name, "source_scope": "public_synthetic_only", "status": "completed",
        "secure_mode_initialized": True, "device": "cpu", "torch_threads": 1,
        "torchcsprng_revision": UPSTREAM, "wheel": {"name": wheel.name, "sha256": digest(wheel)},
        "environment": {"system": platform.system(), "kernel": platform.release(), "machine": platform.machine(),
                        "python": platform.python_version(),
                        "packages": {n: version(n) for n in ("torch", "opacus", "torchcsprng", "numpy",
                                                             "scipy", "opt-einsum", "psutil", "pytest",
                                                             "setuptools", "ninja", "wheel")}},
        "sources_sha256": {name: digest(ROOT / name) for name in files},
        "artifacts_sha256": {p.name: digest(p) for p in sorted(destination.iterdir())},
    }
    write_json(destination / "manifest.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output, args.wheel)
    print(json.dumps({key: result[key] for key in ("run_id", "secure_mode_initialized", "environment")}))


if __name__ == "__main__":
    main()
