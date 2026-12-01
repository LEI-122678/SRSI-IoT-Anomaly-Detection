"""Independent, fail-closed aggregation of validated federated contributions."""

from collections.abc import Mapping
from dataclasses import dataclass
from time import perf_counter

from flwr.app import ArrayRecord, MetricRecord, RecordDict
from flwr.serverapp.strategy.strategy_utils import aggregate_arrayrecords
import torch

from src.federated.contribution_validation import (
    MINIMUM_QUORUM, WEIGHT_KEY, Decision, Issue, tensor_issues, validate_contribution,
)


STRATEGIES = ("fedavg", "coordinate_median", "trimmed_mean")


@dataclass(frozen=True)
class AggregationSpec:
    strategy: str
    trim_count: int | None = None

    def __post_init__(self):
        if self.strategy not in STRATEGIES:
            raise ValueError(f"Unknown aggregation strategy: {self.strategy}")
        if self.strategy == "trimmed_mean":
            if type(self.trim_count) is not int or self.trim_count < 0:
                raise ValueError("Trimmed Mean requires a nonnegative integer trim_count")
        elif self.trim_count is not None:
            raise ValueError("Only Trimmed Mean accepts trim_count")

    @property
    def mathematical_minimum(self):
        return 2 * self.trim_count + 1 if self.strategy == "trimmed_mean" else 1


@dataclass(frozen=True)
class AggregationOutcome:
    status: str
    strategy: AggregationSpec
    state: Mapping[str, torch.Tensor]
    decisions: tuple[Decision, ...] = ()
    accepted_count: int = 0
    aggregation_seconds: float | None = None
    issues: tuple[Issue, ...] = ()
    error_type: str | None = None


def serialize_fedavg(accepted):
    return [
        RecordDict({
            "arrays": ArrayRecord(dict(item.tensors)),
            "metrics": MetricRecord({WEIGHT_KEY: item.num_examples}),
        })
        for item in accepted
    ]


def coordinate_median(ordered):
    middle = len(ordered) // 2
    high = ordered[middle]
    if len(ordered) % 2:
        return high
    low = ordered[middle - 1]
    # The same-sign difference and the opposite-sign sum each avoid overflow.
    return torch.where(torch.signbit(low) == torch.signbit(high),
                       low + (high - low) / 2, (low + high) / 2)


def trimmed_mean(ordered, trim_count):
    central = ordered[trim_count:len(ordered) - trim_count]
    # Scale the float64 reduction to avoid summing large finite operands directly.
    scale = central.abs().amax(dim=0)
    divisor = torch.where(scale == 0, 1, scale)
    return (central / divisor).mean(dim=0) * divisor


def aggregate_coordinates(contract, accepted, spec):
    state = {}
    for tensor in contract.tensors:
        values = torch.stack([item.tensors[tensor.name].detach() for item in accepted])
        ordered = values.to(torch.float64).sort(dim=0).values
        if spec.strategy == "coordinate_median":
            result = coordinate_median(ordered)
        else:
            result = trimmed_mean(ordered, spec.trim_count)
        state[tensor.name] = result.to(tensor.dtype)
    return state


def aggregate_validated_round(contract, previous_state, contributions, spec):
    """Validate inputs, enforce quorum, aggregate, then verify the proposed state."""
    prior_issues = tensor_issues(previous_state, contract.tensors)
    if prior_issues:
        return AggregationOutcome("invalid_previous_state", spec, previous_state, issues=prior_issues)

    accepted, decisions, seen = [], [], set()
    for entry in contributions:
        decision = validate_contribution(entry, contract, seen)
        decisions.append(decision)
        if decision.accepted:
            seen.add(decision.client_id)
            accepted.append(entry)
    audit = {"decisions": tuple(decisions), "accepted_count": len(accepted)}
    if len(accepted) < MINIMUM_QUORUM:
        return AggregationOutcome("insufficient_quorum", spec, previous_state, **audit)
    if len(accepted) < spec.mathematical_minimum:
        return AggregationOutcome("insufficient_contributions", spec, previous_state, **audit)

    started = perf_counter()
    if spec.strategy == "fedavg":
        try:
            records = serialize_fedavg(accepted)
        except Exception as error:
            return AggregationOutcome("serialization_error", spec, previous_state, **audit,
                                      aggregation_seconds=perf_counter() - started,
                                      error_type=type(error).__name__)
    try:
        if spec.strategy == "fedavg":
            state = aggregate_arrayrecords(records, WEIGHT_KEY).to_torch_state_dict()
        else:
            state = aggregate_coordinates(contract, accepted, spec)
    except Exception as error:
        return AggregationOutcome("aggregation_error", spec, previous_state, **audit,
                                  aggregation_seconds=perf_counter() - started,
                                  error_type=type(error).__name__)
    elapsed = perf_counter() - started
    issues = tensor_issues(state, contract.tensors)
    if issues:
        return AggregationOutcome("invalid_aggregate", spec, previous_state, **audit,
                                  aggregation_seconds=elapsed, issues=issues)
    return AggregationOutcome("completed", spec, state, **audit, aggregation_seconds=elapsed)
