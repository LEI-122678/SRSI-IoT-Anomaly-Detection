"""Independent Opacus DP-SGD client sessions with cumulative RDP accounting."""

from dataclasses import dataclass
import math

from opacus import PrivacyEngine
import torch
from torch.nn import functional as F
from torch.utils.data import DataLoader, TensorDataset

from src.models.privacy_variants import prepare_privacy_model


@dataclass(frozen=True)
class PrivacyPlan:
    capacity: int
    expected_batch: int
    rounds: int
    max_grad_norm: float
    noise_multiplier: float
    delta: float
    learning_rate: float
    mode: str
    synthetic_seed: int | None = None

    def __post_init__(self):
        if any(type(x) is not int or x <= 0 for x in (self.capacity, self.expected_batch, self.rounds)):
            raise ValueError("Capacity, batch and rounds must be positive integers")
        if self.capacity % self.expected_batch:
            raise ValueError("Expected batch must divide the fixed capacity")
        values = (self.max_grad_norm, self.noise_multiplier, self.delta, self.learning_rate)
        if any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0 for x in values):
            raise ValueError("Clipping, noise, delta and learning rate must be finite and positive")
        if self.delta >= 1 / self.capacity:
            raise ValueError("Delta must be below the inverse capacity")
        if self.mode == "synthetic" and type(self.synthetic_seed) is int and 0 <= self.synthetic_seed < 2**63 - 1:
            return
        if self.mode != "privacy" or self.synthetic_seed is not None:
            raise ValueError("An explicit seed is exclusive to the synthetic mode")

    @property
    def steps_per_round(self):
        return self.capacity // self.expected_batch


def privacy_engine(mode):
    if mode not in ("synthetic", "privacy"):
        raise ValueError("Unknown randomness policy")
    try:
        return PrivacyEngine(accountant="rdp", secure_mode=(mode == "privacy"))
    except ImportError as error:
        if mode == "privacy":
            raise RuntimeError("The supported Opacus secure RNG is unavailable") from error
        raise


def fixed_slots(features, labels, occupied, capacity):
    """An absent slot is always represented by public zero inputs and a zero loss weight."""
    if (features.shape != (capacity, 5, 6) or labels.shape != (capacity,)
            or occupied.shape != (capacity,) or occupied.dtype != torch.bool
            or any(t.device.type != "cpu" for t in (features, labels, occupied))
            or features.dtype != torch.float32 or labels.dtype != torch.float32):
        raise ValueError("Invalid fixed-size CPU slot representation")
    mask = occupied.detach().clone()
    x = torch.where(mask[:, None, None], features.detach(), 0)
    y = torch.where(mask, labels.detach(), 0)
    if not torch.isfinite(x).all() or not ((y == 0) | (y == 1)).all():
        raise ValueError("Invalid occupied slot")
    return TensorDataset(x, y, mask)


def optimization_step(model, optimizer, batch):
    x, y, occupied = batch
    optimizer.zero_grad(set_to_none=True)
    if x.shape[0]:
        loss = F.binary_cross_entropy_with_logits(model(x), y, reduction="none")
        (loss * occupied).mean().backward()
    else:
        # Opacus DPOptimizer interprets this as a zero sum, adds noise and accounts for the draw.
        for parameter in optimizer.params:
            parameter.grad_sample = parameter.new_empty((0, *parameter.shape))
    optimizer.step()
    optimizer.zero_grad(set_to_none=True)


class ClientPrivacySession:
    """One trusted client and one fixed schedule. Outputs are sanitized model copies."""

    def __init__(self, architecture, plan, features, labels, occupied, *, initial_model=None):
        self.plan = plan
        self._engine = privacy_engine(plan.mode)
        dataset = fixed_slots(features, labels, occupied, plan.capacity)
        self._base = prepare_privacy_model(architecture, initial_model)
        optimizer = torch.optim.SGD(self._base.parameters(), lr=plan.learning_rate)
        sampling_rng = noise_rng = None
        if plan.mode == "synthetic":
            sampling_rng = torch.Generator().manual_seed(plan.synthetic_seed)
            noise_rng = torch.Generator().manual_seed(plan.synthetic_seed + 1)
        loader = DataLoader(dataset, batch_size=plan.expected_batch, generator=sampling_rng)
        self._model, self._optimizer, self._loader = self._engine.make_private(
            module=self._base, optimizer=optimizer, data_loader=loader,
            noise_multiplier=plan.noise_multiplier, max_grad_norm=plan.max_grad_norm,
            poisson_sampling=True, noise_generator=noise_rng, clipping="flat",
            loss_reduction="mean", grad_sample_mode="hooks",
        )
        self._sample_rate = self._loader.sample_rate
        if (self._sample_rate != 1 / plan.steps_per_round
                or len(self._loader) != plan.steps_per_round
                or self._optimizer.expected_batch_size != plan.expected_batch):
            raise RuntimeError("Opacus sampling or normalization differs from the fixed schedule")
        self._rounds = 0
        self._failed = False

    def budget(self):
        if self._failed:
            raise RuntimeError("A failed privacy session cannot be released")
        steps = sum(count for _, _, count in self._engine.accountant.history)
        return {"accountant": "rdp", "rounds": self._rounds, "steps": steps,
                "sample_rate": self._sample_rate, "delta": self.plan.delta,
                "max_grad_norm": self.plan.max_grad_norm, "noise_multiplier": self.plan.noise_multiplier,
                "epsilon": float(self._engine.get_epsilon(self.plan.delta)) if steps else 0.0}

    def train_round(self, incoming=None):
        if self._failed or self._rounds >= self.plan.rounds:
            raise RuntimeError("Privacy session stopped or planned budget exhausted")
        before = self.budget()["steps"]
        try:
            if incoming is not None:
                self._base.load_state_dict(incoming, strict=True)
            self._model.train()
            for batch in self._loader:
                optimization_step(self._model, self._optimizer, batch)
            history = self._engine.accountant.history
            if (sum(steps for _, _, steps in history) != before + self.plan.steps_per_round
                    or any(sigma != self.plan.noise_multiplier or q != self._sample_rate
                           for sigma, q, _ in history)):
                raise RuntimeError("Unexpected privacy-accounting history")
            if not all(torch.isfinite(value).all() for value in self._base.state_dict().values()):
                raise RuntimeError("Cannot release a nonfinite state")
            self._rounds += 1
        except Exception:
            self._failed = True
            raise RuntimeError("Privacy session failed; release disabled") from None
        return {key: value.detach().clone() for key, value in self._base.state_dict().items()}
