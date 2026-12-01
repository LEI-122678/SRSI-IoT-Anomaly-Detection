from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json

import pytest

pytest.importorskip("opacus", reason="Phase 3A.1 uses the separate Opacus environment")

from opacus.accountants import RDPAccountant
from opacus.grad_sample import GradSampleModule
from opacus.utils.uniform_sampler import UniformWithReplacementSampler
from opacus.validators import ModuleValidator
import torch
from torch.nn import functional as F

from src.evaluation import evaluate_record_privacy as evaluation
from src.federated import record_privacy as privacy
from src.models.factory import MODEL_NAMES, initialize_model, state_hash
from src.models.privacy_variants import prepare_privacy_model


@pytest.fixture(autouse=True)
def single_thread():
    before = torch.get_num_threads()
    torch.set_num_threads(1)
    try:
        yield
    finally:
        torch.set_num_threads(before)


def load_config():
    return json.loads((evaluation.ROOT / evaluation.CONFIG).read_bytes())


@pytest.mark.parametrize("architecture", MODEL_NAMES)
def test_architectures_have_independent_example_gradients(architecture):
    historical = initialize_model(architecture, 42)
    original_hash = state_hash(historical.state_dict())
    plan = evaluation.parse_plan(load_config())[0]
    x, y, _ = evaluation.synthetic_slots(plan)
    report = evaluation.architecture_report(architecture, historical, x[:4])
    assert report["official_historical_validation_issues"]
    assert report["official_variant_validation_passed"]
    assert report["historical_parameters"] == report["variant_parameters"]
    reference = prepare_privacy_model(architecture, historical)
    model = prepare_privacy_model(architecture, historical)
    ModuleValidator.validate(model, strict=True)
    for module in (*model.modules(), *reference.modules()):
        if isinstance(module, torch.nn.Dropout):
            module.p = 0
        if hasattr(module, "attention_dropout"):
            module.attention_dropout = 0
    wrapped = GradSampleModule(model, loss_reduction="sum")
    weights = torch.tensor([1., 0., 1.])
    (F.binary_cross_entropy_with_logits(wrapped(x[:3]), y[:3], reduction="none") * weights).sum().backward()
    for i, weight in enumerate(weights):
        loss = F.binary_cross_entropy_with_logits(reference(x[i:i+1]), y[i:i+1]) * weight
        exact = torch.autograd.grad(loss, tuple(reference.parameters()))
        for observed, expected in zip(model.parameters(), exact):
            assert observed.grad_sample.shape[0] == 3
            torch.testing.assert_close(observed.grad_sample[i], expected, atol=1e-6, rtol=2e-5)
    assert state_hash(historical.state_dict()) == original_hash


@pytest.mark.parametrize("change", [
    {"capacity": 11}, {"rounds": 0}, {"expected_batch": True}, {"mode": "bad"},
    {"noise_multiplier": 0}, {"noise_multiplier": float("inf")}, {"max_grad_norm": float("nan")},
    {"delta": .5}, {"synthetic_seed": None}, {"mode": "privacy"},
])
def test_invalid_privacy_plan(change):
    with pytest.raises(ValueError):
        replace(evaluation.parse_plan(load_config())[0], **change)


@pytest.mark.parametrize("field,value", [("sampling", "shuffle"), ("accountant", "none"),
                                          ("adjacency", "replace_one")])
def test_configuration_rejects_mismatched_guarantee(field, value):
    config = load_config()
    config[field] = value
    with pytest.raises(ValueError, match="validated protocol"):
        evaluation.parse_plan(config)


def test_fixed_slots_treat_removed_record_as_zero_and_preserve_inputs():
    plan = evaluation.parse_plan(load_config())[0]
    x, y, occupied = evaluation.synthetic_slots(plan)
    x[-1] = torch.nan
    y[-1] = 77
    before = x.clone()
    slots = privacy.fixed_slots(x, y, occupied, plan.capacity)
    assert not slots[-1][2]
    assert slots[-1][0].count_nonzero() == 0 and slots[-1][1] == 0
    torch.testing.assert_close(x, before, equal_nan=True)
    assert y[-1] == 77


def test_secure_policy_fails_before_reading_input(monkeypatch):
    def unavailable(**kwargs):
        assert kwargs == {"accountant": "rdp", "secure_mode": True}
        raise ImportError("No compatible CSPRNG")
    monkeypatch.setattr(privacy, "PrivacyEngine", unavailable)
    plan = replace(evaluation.parse_plan(load_config())[0], mode="privacy", synthetic_seed=None)
    with pytest.raises(RuntimeError, match="secure RNG"):
        privacy.ClientPrivacySession("gru", plan, None, None, None)


def test_cumulative_client_ledgers_and_budget_cap():
    low, *_, high = evaluation.parse_plan(load_config())
    historical = initialize_model("gru", 42)
    slots = evaluation.synthetic_slots(low)
    client = privacy.ClientPrivacySession("gru", low, *slots, initial_model=historical)
    other = privacy.ClientPrivacySession("gru", high, *slots, initial_model=historical)
    states, epsilon = [], []
    for round_id in range(1, low.rounds + 1):
        states.append(client.train_round(states[-1] if states else None))
        result = client.budget()
        epsilon.append(result["epsilon"])
        assert result["steps"] == round_id * low.steps_per_round
        assert result["sample_rate"] == client._loader.batch_sampler.sample_rate
        assert result["rounds"] == round_id
        clone = RDPAccountant()
        clone.load_state_dict(deepcopy(client._engine.accountant.state_dict()))
        assert clone.get_epsilon(low.delta) == result["epsilon"]
        assert all(p.grad is None and p.grad_sample is None for p in client._optimizer.params)
    assert epsilon == sorted(set(epsilon))
    assert other.budget()["steps"] == 0
    for _ in range(high.rounds):
        other.train_round()
    assert other.budget()["epsilon"] < epsilon[-1]
    assert len({state_hash(state) for state in states}) == low.rounds
    with pytest.raises(RuntimeError, match="budget exhausted"):
        client.train_round()


def test_empty_batches_still_add_noise_and_increase_budget():
    plan = evaluation.parse_plan(load_config())[1]
    slots = evaluation.synthetic_slots(plan)
    client = privacy.ClientPrivacySession("gru", plan, *slots)
    empty = tuple(t[:0] for t in slots)
    baseline = state_hash(client._base.state_dict())
    privacy.optimization_step(client._model, client._optimizer, empty)
    assert state_hash(client._base.state_dict()) != baseline
    assert client.budget()["steps"] == 1
    assert all(p.grad is None and p.grad_sample is None for p in client._optimizer.params)


def test_poisson_inclusion_and_empty_draw_rates():
    capacity, rate, draws = 12, 1 / 6, 4096
    sampler = UniformWithReplacementSampler(num_samples=capacity, sample_rate=rate, steps=draws,
                                           generator=torch.Generator().manual_seed(42))
    counts = torch.zeros(capacity)
    empty = 0
    for batch in sampler:
        counts[batch] += 1
        assert len(batch) == len(set(batch))
        empty += not batch
    for observed, probability in ((counts, rate), (torch.tensor(empty), (1 - rate)**capacity)):
        tolerance = 6 * (draws * probability * (1 - probability))**0.5
        assert (observed - draws * probability).abs().max() < tolerance


def test_public_synthetic_seed_reproduces_the_same_training_path():
    plan = evaluation.parse_plan(load_config())[0]
    original = initialize_model("transformer", 42)
    slots = evaluation.synthetic_slots(plan)
    states = []
    for _ in range(2):
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(42)
            session = privacy.ClientPrivacySession("transformer", plan, *slots, initial_model=original)
            states.append(state_hash(session.train_round()))
    assert states[0] == states[1]


def test_failure_disables_release_and_budget(monkeypatch):
    plan = evaluation.parse_plan(load_config())[0]
    client = privacy.ClientPrivacySession("lstm", plan, *evaluation.synthetic_slots(plan))
    def fail(*args):
        raise ValueError("Internal demonstration")
    monkeypatch.setattr(privacy, "optimization_step", fail)
    with pytest.raises(RuntimeError, match="release disabled") as error:
        client.train_round()
    assert "Internal demonstration" not in str(error.value)
    with pytest.raises(RuntimeError, match="cannot be released"):
        client.budget()


def test_clipping_and_noise_checks():
    result = evaluation.optimizer_probe(42)
    assert result["clipped_norms_within_bound"] and result["empty_noise_only"]
    assert result["noise_expected_std"] == pytest.approx(1.8)


def test_manifest_hashes_and_safe_archive(tmp_path):
    config = load_config()
    config["synthetic"]["rounds"] = 1
    plan = tmp_path / "synthetic.json"
    plan.write_text(json.dumps(config), encoding="utf-8")
    target = tmp_path / "run"
    manifest = evaluation.run(plan, target)
    def digest(path):
        return sha256(path.read_bytes()).hexdigest()
    assert manifest["configuration_sha256"] == digest(plan)
    assert manifest["scope"] == "public_synthetic_only"
    paths = {p.name for p in target.iterdir()}
    assert paths == set(manifest["artifacts_sha256"]) | {"manifest.json"}
    for names, source in ((manifest["artifacts_sha256"], target), (manifest["sources_sha256"], evaluation.ROOT)):
        assert all(digest(source / name) == expected for name, expected in names.items())
    records = json.loads((target / "rounds.json").read_bytes())
    assert len(records) == 9
    assert all(set(r) == {"architecture", "accountant", "rounds", "steps", "sample_rate", "delta",
                          "max_grad_norm", "noise_multiplier", "epsilon", "elapsed_seconds",
                          "rss_before_bytes", "rss_after_bytes", "state_finite"} for r in records)
    assert all(p.suffix in {".json", ".md"} for p in target.iterdir())
    before = digest(target / "manifest.json")
    with pytest.raises(FileExistsError):
        evaluation.run(plan, target)
    assert digest(target / "manifest.json") == before
