"""Local-only secure sampling and per-client DP accounting for the pilot."""

from collections import defaultdict
from time import perf_counter

from opacus.accountants import RDPAccountant
import torch
from torch.nn import functional as F
from torch.utils.data import DataLoader

from src.federated.record_privacy import fixed_slots, privacy_engine
from src.models.privacy_variants import prepare_privacy_model


class PilotClient:
    def __init__(self, plan, index, slots, initial_model, private):
        self.plan = plan
        self.index = index
        self.private = private
        self.completed = 0
        self.attempted = 0
        self.timings = defaultdict(float)
        self.engine = privacy_engine("privacy")
        self.base = prepare_privacy_model(plan.model, initial_model)
        self.model, self.optimizer, self.loader = self.engine.make_private(
            module=self.base, optimizer=torch.optim.SGD(self.base.parameters(), lr=plan.learning_rate),
            data_loader=DataLoader(fixed_slots(*slots, plan.capacity), batch_size=plan.expected_batch),
            noise_multiplier=plan.noise_multiplier if private else 0.0, max_grad_norm=plan.clipping_norm,
            poisson_sampling=True, clipping="flat", loss_reduction="mean", grad_sample_mode="hooks",
        )
        self.assert_runtime()
        # Instrument the actual Opacus operations. The non-private control uses identical
        # clipping and secure sampling but never charges an accountant for sigma=0.
        original_hook = self.optimizer.step_hook
        if original_hook is None:
            raise RuntimeError("The official accountant hook is missing")
        self.optimizer.step_hook = self.profile("accounting", original_hook) if private else None
        self.optimizer.clip_and_accumulate = self.profile("clipping", self.optimizer.clip_and_accumulate)
        self.optimizer.add_noise = self.profile("noise", self.optimizer.add_noise)

    def profile(self, name, operation):
        def measured(*args):
            start = perf_counter()
            try:
                return operation(*args)
            finally:
                self.timings[name] += perf_counter() - start
        return measured

    def assert_runtime(self):
        rng = self.engine.secure_rng
        if (rng is None or not self.engine.secure_mode or not self.optimizer.secure_mode
                or self.optimizer.generator is not rng or self.loader.batch_sampler.generator is not rng
                or self.loader.sample_rate != 1 / self.plan.steps_per_round
                or len(self.loader) != self.plan.steps_per_round
                or self.optimizer.expected_batch_size != self.plan.expected_batch
                or not isinstance(self.engine.accountant, RDPAccountant)):
            raise RuntimeError("Unexpected RNG, sampling, normalization or accountant")

    def account_steps(self):
        history = self.engine.accountant.history
        if not self.private:
            if history:
                raise RuntimeError("The non-private control must leave its accountant empty")
            return None
        for sigma, q, _ in history:
            if sigma != self.plan.noise_multiplier or q != self.loader.sample_rate:
                raise RuntimeError("Unexpected accountant event")
        return sum(count for _, _, count in history)

    def budget(self):
        steps = self.account_steps()
        return {"optimization_steps": self.completed, "attempted_steps": self.attempted,
                "accounted_steps": steps,
                "epsilon": (float(self.engine.get_epsilon(self.plan.delta)) if steps else 0.0)
                if self.private else None}

    def step(self, batch):
        x, y, occupied = batch
        self.optimizer.zero_grad(set_to_none=True)
        started = perf_counter()
        if x.shape[0]:
            loss = F.binary_cross_entropy_with_logits(self.model(x), y, reduction="none")
            (loss * occupied).mean().backward()
        else:
            for parameter in self.optimizer.params:
                parameter.grad_sample = parameter.new_empty((0, *parameter.shape))
        self.timings["per_example_gradients"] += perf_counter() - started
        self.attempted += 1
        self.optimizer.step()
        self.completed += 1
        self.optimizer.zero_grad(set_to_none=True)

    def train(self, round_id, global_state):
        if (not 1 <= round_id <= self.plan.rounds
                or self.completed != (round_id - 1) * self.plan.steps_per_round):
            raise RuntimeError("Out-of-order local round")
        previous = self.account_steps()
        self.base.load_state_dict(global_state, strict=True)
        if self.account_steps() != previous:
            raise RuntimeError("Loading global weights changed the accountant")
        self.model.train()
        self.timings.clear()
        started = perf_counter()
        with torch.random.fork_rng(devices=[]):
            # Reproducible ordinary dropout only. Opacus owns its separate RNG.
            torch.random.default_generator.manual_seed(self.plan.public_seed + 1000 * round_id + self.index)
            for batch in self.loader:
                self.step(batch)
        steps = round_id * self.plan.steps_per_round
        if self.completed != steps or (self.private and self.account_steps() != steps):
            raise RuntimeError("Local step count or accountant diverged")
        state = {k: v.detach().clone() for k, v in self.base.state_dict().items()}
        return state, {**self.timings, "local": perf_counter() - started}
