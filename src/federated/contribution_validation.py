"""Validate declared contributions before applying ordinary Flower FedAvg."""

from collections.abc import Mapping, Set
from dataclasses import dataclass
from time import perf_counter

from flwr.app import ArrayRecord, MetricRecord, RecordDict
from flwr.serverapp.strategy.strategy_utils import aggregate_arrayrecords
import torch

from src.federated.telemetry import array_payload_bytes


WEIGHT_KEY = "num-examples"
EXPECTED_CLIENTS = 5
MINIMUM_QUORUM = 3
SUPPORTED_DTYPES = (torch.float32, torch.float64)


@dataclass(frozen=True)
class TensorSpec:
    name: str
    shape: tuple[int, ...]
    dtype: torch.dtype


@dataclass(frozen=True)
class RoundContract:
    round_id: int
    architecture: str
    client_examples: tuple[tuple[str, int], ...]
    tensors: tuple[TensorSpec, ...]

    def __post_init__(self):
        if type(self.round_id) is not int or self.round_id < 1:
            raise ValueError("The server round must be a positive integer")
        if not isinstance(self.architecture, str) or not self.architecture:
            raise ValueError("The server must identify the expected architecture")
        ids = [client for client, _ in self.client_examples]
        if (len(ids) != EXPECTED_CLIENTS or any(not isinstance(client, str) or not client for client in ids)
                or len(set(ids)) != EXPECTED_CLIENTS):
            raise ValueError("The server must define five unique clients")
        if any(type(examples) is not int or examples <= 0 for _, examples in self.client_examples):
            raise ValueError("The server must define positive integer example counts")
        names = [spec.name for spec in self.tensors]
        if not names or len(set(names)) != len(names):
            raise ValueError("The server must define unique tensor names")
        if any(not isinstance(spec.name, str) or not spec.name
               or not isinstance(spec.shape, tuple)
               or any(type(size) is not int or size < 1 for size in spec.shape)
               or spec.dtype not in SUPPORTED_DTYPES for spec in self.tensors):
            raise ValueError("Invalid trusted tensor specification")


@dataclass(frozen=True)
class Contribution:
    client_id: str
    round_id: int
    architecture: str
    tensors: Mapping[str, torch.Tensor]
    num_examples: int


@dataclass(frozen=True)
class Issue:
    code: str
    tensor: str | None = None


@dataclass(frozen=True)
class Decision:
    client_id: str | None
    declared_round: int | None
    declared_architecture: str | None
    declared_examples: int | None
    issues: tuple[Issue, ...]

    @property
    def accepted(self):
        return not self.issues


@dataclass(frozen=True)
class RoundOutcome:
    status: str
    state: Mapping[str, torch.Tensor]
    decisions: tuple[Decision, ...]
    validation_seconds: float
    serialized_tensor_bytes: int
    output_issues: tuple[Issue, ...] = ()


def tensor_issues(tensors, specs):
    if not isinstance(tensors, Mapping):
        return (Issue("invalid_tensor_mapping"),)
    issues = []
    actual = tuple(tensors)
    expected = tuple(spec.name for spec in specs)
    if set(actual) != set(expected):
        issues.append(Issue("tensor_names"))
    elif actual != expected:
        issues.append(Issue("tensor_order"))

    for spec in specs:
        if spec.name not in tensors:
            continue
        value = tensors[spec.name]
        if not isinstance(value, torch.Tensor):
            issues.append(Issue("not_tensor", spec.name))
            continue
        if value.device.type != "cpu" or value.layout != torch.strided:
            issues.append(Issue("tensor_representation", spec.name))
            continue
        if tuple(value.shape) != spec.shape:
            issues.append(Issue("tensor_shape", spec.name))
        if value.dtype != spec.dtype:
            issues.append(Issue("tensor_dtype", spec.name))
        if tuple(value.shape) == spec.shape and value.dtype == spec.dtype and not bool(torch.isfinite(value).all()):
            issues.append(Issue("nonfinite_tensor", spec.name))
    return tuple(issues)


def validate_contribution(contribution, contract, accepted_clients: Set[str] = frozenset()):
    """Check one local envelope against trusted server declarations."""
    if not isinstance(contribution, Contribution):
        return Decision(None, None, None, None, (Issue("invalid_contribution"),))
    issues = []
    expected_examples = dict(contract.client_examples)
    client = contribution.client_id if isinstance(contribution.client_id, str) else None
    round_id = contribution.round_id if type(contribution.round_id) is int else None
    architecture = contribution.architecture if isinstance(contribution.architecture, str) else None
    examples = contribution.num_examples if type(contribution.num_examples) is int else None
    if client not in expected_examples:
        issues.append(Issue("unknown_client"))
    if round_id != contract.round_id:
        issues.append(Issue("wrong_round"))
    if architecture != contract.architecture:
        issues.append(Issue("wrong_architecture"))
    if examples is None or examples <= 0:
        issues.append(Issue("invalid_examples"))
    elif client in expected_examples and examples != expected_examples[client]:
        issues.append(Issue("unexpected_examples"))
    if round_id == contract.round_id and client in accepted_clients:
        issues.append(Issue("duplicate_contribution"))
    issues.extend(tensor_issues(contribution.tensors, contract.tensors))
    return Decision(client, round_id, architecture, examples, tuple(issues))


def aggregate_round(contract, previous_state, contributions):
    """Apply FedAvg to the first conforming contributions if the round meets quorum."""
    if tensor_issues(previous_state, contract.tensors):
        raise ValueError("Previous global state does not match the round contract")
    accepted, decisions, seen = [], [], set()
    started = perf_counter()
    for entry in contributions:
        decision = validate_contribution(entry, contract, seen)
        decisions.append(decision)
        if decision.accepted:
            seen.add(decision.client_id)
            accepted.append(entry)
    duration = perf_counter() - started
    if len(accepted) < MINIMUM_QUORUM:
        return RoundOutcome("insufficient_quorum", previous_state, tuple(decisions), duration, 0)

    records = [
        RecordDict({
            "arrays": ArrayRecord(dict(entry.tensors)),
            "metrics": MetricRecord({WEIGHT_KEY: entry.num_examples}),
        })
        for entry in accepted
    ]
    payload = sum(array_payload_bytes(record["arrays"]) for record in records)
    state = aggregate_arrayrecords(records, WEIGHT_KEY).to_torch_state_dict()
    issues = tensor_issues(state, contract.tensors)
    if issues:
        return RoundOutcome("invalid_aggregate", previous_state, tuple(decisions), duration, payload, issues)
    return RoundOutcome("completed", state, tuple(decisions), duration, payload)
