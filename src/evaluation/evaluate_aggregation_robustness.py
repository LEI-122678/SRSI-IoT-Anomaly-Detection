"""Evaluate aggregation over fixed synthetic CPU tensors without training or data access."""

import argparse
from collections import Counter
import csv
from fractions import Fraction
from hashlib import sha256
from importlib.metadata import version
from itertools import permutations
import json
import math
from pathlib import Path
import platform
from statistics import median
from time import perf_counter_ns

import psutil
import torch

from src.federated.contribution_validation import (
    Contribution, EXPECTED_CLIENTS, MINIMUM_QUORUM, RoundContract, TensorSpec,
    tensor_issues, validate_contribution,
)
from src.federated.robust_aggregation import AggregationSpec, aggregate_validated_round

ROOT = Path(__file__).resolve().parents[2]
PLAN_PATH = Path("configs/phase_2c_aggregation_robustness.json")
PLOT_PATH = Path("src/evaluation/plot_aggregation_robustness.py")
PROTOCOL = "phase-2c-aggregation-robustness-v1"
STRATEGIES = {"fedavg": None, "coordinate_median": None, "trimmed_mean": 1}
DTYPES = {"float32": torch.float32, "float64": torch.float64}


def validate_plan(plan):
    if (plan["protocol"] != PROTOCOL or plan["quorum"] != MINIMUM_QUORUM
            or plan["strategies"] != STRATEGIES or plan["order_policy"] != "all_permutations"
            or plan["seed"] is not None or plan["torch_threads"] != 1
            or plan["warmups_per_cell"] != 1 or plan["numerical_tolerance_in_epsilon"] != 8):
        raise ValueError("Phase 2C requires the registered strategies and execution policy")
    ids = set()
    for case in plan["cases"]:
        count, wrong_client = case["supplied"], case["wrong_round_client"]
        if (case["id"] in ids or case["family"] not in plan["reference_policy"]
                or case["dtype"] not in DTYPES or type(count) is not int
                or not 0 <= count <= EXPECTED_CLIENTS
                or len(case["values"]) != EXPECTED_CLIENTS
                or len(case["weights"]) != EXPECTED_CLIENTS
                or any(type(w) is not int or w <= 0 for w in case["weights"])
                or not all(math.isfinite(v) for v in case["values"])
                or (wrong_client is not None and (type(wrong_client) is not int
                                                  or not 1 <= wrong_client <= count))
                or ((case["reference"] is None) != (count - (wrong_client is not None) < MINIMUM_QUORUM))):
            raise ValueError(f"Invalid synthetic case: {case['id']}")
        ids.add(case["id"])
    if not ids:
        raise ValueError("The synthetic battery is empty")


def build_case(plan, case):
    dtype = DTYPES[case["dtype"]]
    basis = {name: torch.tensor(values, dtype=dtype) for name, values in plan["layout"].items()}
    specs = tuple(TensorSpec(name, tuple(tensor.shape), dtype) for name, tensor in basis.items())
    clients = tuple((f"client-{i}", w) for i, w in enumerate(case["weights"], 1))
    contract = RoundContract(1, "synthetic-tensors", clients, specs)

    def state(scalar):
        return {name: tensor * scalar for name, tensor in basis.items()}

    prior = state(plan["prior_scalar"])
    entries = tuple(
        Contribution(client, 2 if i == case["wrong_round_client"] else 1, contract.architecture,
                     state(scalar), weight)
        for i, ((client, weight), scalar) in enumerate(zip(clients, case["values"]), 1)
        if i <= case["supplied"]
    )
    return contract, prior, basis, entries


def flat(state):
    return [value for tensor in state.values() for value in tensor.flatten().tolist()]


def signature(state):
    return tuple((name, tensor.dtype, tuple(tensor.shape), tensor.detach().numpy().tobytes())
                 for name, tensor in state.items())


def independent_estimators(weighted_vectors):
    """Use exact ratios of represented scalars and independent scalar formulas."""
    weights, vectors = zip(*weighted_vectors)
    results = {name: [] for name in STRATEGIES}
    for group in zip(*vectors):
        values = [Fraction(value) for value in group]
        ordered = sorted(values)
        middle = len(ordered) // 2
        results["fedavg"].append(sum(x * w for x, w in zip(values, weights)) / sum(weights))
        results["coordinate_median"].append((ordered[(len(ordered) - 1) // 2] + ordered[middle]) / 2)
        results["trimmed_mean"].append(sum(ordered[1:-1]) / (len(ordered) - 2))
    return results


def distance(observed, reference):
    """Compute component metrics with an explicit undefined relative L1 at zero."""
    if len(observed) != len(reference) or not reference:
        raise ValueError("Distances require equal, nonempty coordinate sets")
    deltas = [abs(Fraction(value) - target) for value, target in zip(observed, reference)]
    absolute_sum = sum(deltas)
    denominator = sum(abs(value) for value in reference)
    return {
        "coordinates": len(deltas),
        "mean_absolute": float(absolute_sum / len(deltas)),
        "reference_l1": float(denominator),
        "relative_l1": float(absolute_sum / denominator) if denominator else None,
        "mean_squared": float(sum(value * value for value in deltas) / len(deltas)),
        "max_absolute": float(max(deltas)),
    }


def state_contents(state):
    return {name: {"dtype": str(value.dtype), "shape": list(value.shape), "values": value.tolist()}
            for name, value in state.items()}


def validation_probe(contract, prior, entries):
    started = perf_counter_ns()
    if tensor_issues(prior, contract.tensors):
        raise ValueError("The fixed synthetic prior must match the contract")
    seen, decisions = set(), []
    for entry in entries:
        decision = validate_contribution(entry, contract, seen)
        decisions.append(decision)
        if decision.accepted:
            seen.add(decision.client_id)
    return tuple(decisions), perf_counter_ns() - started


def evaluate_cell(plan, case, spec, contract, prior, entries, estimators, reference, bounds, process):
    before = signature(prior), tuple(signature(e.tensors) for e in entries)
    status = "completed" if estimators else "insufficient_quorum"
    expected_count = len(entries) - (case["wrong_round_client"] is not None)
    canonical = None
    comparisons = []
    measurements = []
    for index, order in enumerate(permutations(entries)):
        rss_before = process.memory_info().rss
        decisions, validation_ns = validation_probe(contract, prior, order)
        outcome = aggregate_validated_round(contract, prior, order, spec)
        rss_after = process.memory_info().rss
        expected_issues = [() if entry.round_id == contract.round_id else ("wrong_round",) for entry in order]
        actual_issues = [tuple(issue.code for issue in decision.issues) for decision in decisions]
        if (outcome.status != status or outcome.accepted_count != expected_count
                or decisions != outcome.decisions or actual_issues != expected_issues):
            raise RuntimeError(f"Unexpected outcome for {case['id']}/{spec.strategy}: {outcome.status}")
        issues = tensor_issues(outcome.state, contract.tensors)
        if issues:
            raise RuntimeError(f"Output violated the synthetic tensor contract: {issues}")
        values = flat(outcome.state)
        encoded = signature(outcome.state)
        if canonical is None:
            canonical = encoded, values, state_contents(outcome.state)
        preserved = outcome.state is prior and encoded == before[0] if not estimators else None
        if preserved is False:
            raise RuntimeError("A quorum refusal failed to preserve the prior")
        numerical = distance(values, estimators[spec.strategy]) if estimators else None
        within = (all(abs(Fraction(v) - target) <= bound for v, target, bound
                      in zip(values, estimators[spec.strategy], bounds)) if estimators else None)
        if within is False:
            raise RuntimeError(f"Numerical bound exceeded for {case['id']}/{spec.strategy}")
        comparisons.append({
            "case_id": case["id"], "family": case["family"], "strategy": spec.strategy,
            "permutation": index, "order": [e.client_id for e in order], "status": outcome.status,
            "accepted": outcome.accepted_count, "rejected": len(order) - outcome.accepted_count,
            "decisions": [{"client": d.client_id, "issues": [i.code for i in d.issues]} for d in decisions],
            "tensor_contract_preserved": not issues, "all_finite": all(map(math.isfinite, values)),
            "prior_preserved": preserved, "observed": state_contents(outcome.state),
            "synthetic_distance": distance(values, reference) if estimators else None,
            "numerical_error": numerical, "within_numerical_bound": within,
            "bitwise_equal_to_canonical": encoded == canonical[0],
            "max_order_difference": max(abs(a - b) for a, b in zip(values, canonical[1])),
        })
        measurements.append({
            "case_id": case["id"], "family": case["family"], "strategy": spec.strategy,
            "permutation": index, "status": outcome.status, "validation_ns": validation_ns,
            "aggregation_ns": (round(outcome.aggregation_seconds * 1e9)
                               if outcome.aggregation_seconds is not None else None),
            "rss_before_bytes": rss_before, "rss_after_bytes": rss_after,
            "rss_delta_bytes": rss_after - rss_before,
        })
    if before != (signature(prior), tuple(signature(e.tensors) for e in entries)):
        raise RuntimeError("Aggregation modified the prior or a supplied contribution")
    return comparisons, measurements


def evaluate(plan):
    validate_plan(plan)
    process = psutil.Process()
    fixtures, observations, telemetry = [], [], []
    for case in plan["cases"]:
        contract, prior, basis, entries = build_case(plan, case)
        conforming = [e for e in entries if e.round_id == contract.round_id]
        vectors = [(e.num_examples, flat(e.tensors)) for e in conforming]
        estimators = independent_estimators(vectors) if len(vectors) >= MINIMUM_QUORUM else {}
        if case["family"] == "numerical":
            reference = estimators["fedavg"]
        elif estimators:
            reference = [Fraction(str(case["reference"])) * Fraction(v) for v in flat(basis)]
            if case["family"] != "atypical" and reference != estimators["fedavg"]:
                raise ValueError(f"The declared target does not match the fixed population in {case['id']}")
        else:
            reference = list(map(Fraction, flat(prior)))
        epsilon = Fraction(torch.finfo(DTYPES[case["dtype"]]).eps)
        bounds = [plan["numerical_tolerance_in_epsilon"] * epsilon
                  * max(abs(Fraction(value)) for value in coord)
                  for coord in zip(*(values for _, values in vectors))] if estimators else []
        fixtures.append({
            "case_id": case["id"], "family": case["family"], "description": case["description"],
            "supplied": len(entries), "expected_accepted": len(conforming), "prior": state_contents(prior),
            "contributions": [{"client": e.client_id, "weight": e.num_examples, "round": e.round_id,
                               "tensors": state_contents(e.tensors)} for e in entries],
            "scientific_reference_exact": [str(v) for v in reference],
            "expected_estimators_exact": {key: [str(x) for x in values] for key, values in estimators.items()},
            "numerical_bounds_exact": [str(v) for v in bounds],
        })
        specs = [AggregationSpec(name, trim) for name, trim in STRATEGIES.items()]
        for spec in specs:  # Prepare each implementation before its timed calls.
            aggregate_validated_round(contract, prior, entries, spec)
        results = {}
        # Rotate strategy blocks across cases to reduce fixed-order timing effects.
        start = (len(fixtures) - 1) % len(specs)
        for spec in specs[start:] + specs[:start]:
            results[spec.strategy] = evaluate_cell(
                plan, case, spec, contract, prior, entries, estimators, reference, bounds, process)
        for rows, timings in (results[name] for name in STRATEGIES):
            observations.extend(rows)
            telemetry.extend(timings)
    return fixtures, observations, telemetry


def summarize(observations, telemetry):
    costs = {(r["case_id"], r["strategy"], r["permutation"]): r for r in telemetry}
    cells = {}
    for row in observations:
        cells.setdefault((row["case_id"], row["strategy"]), []).append(row)
    case_rows = []
    for (case_id, strategy), rows in cells.items():
        first = rows[0]
        samples = [costs[case_id, strategy, r["permutation"]] for r in rows]
        aggregates = [r["aggregation_ns"] for r in samples if r["aggregation_ns"] is not None]
        dist = first["synthetic_distance"]
        case_rows.append({
            "case_id": case_id, "family": first["family"], "strategy": strategy,
            "supplied": first["accepted"] + first["rejected"], "accepted": first["accepted"],
            "status": first["status"], "orders": len(rows),
            "completed": sum(r["status"] == "completed" for r in rows),
            "refused": sum(r["status"] != "completed" for r in rows),
            "prior_preserved": first["prior_preserved"], "mean_absolute": dist["mean_absolute"] if dist else None,
            "relative_l1": dist["relative_l1"] if dist else None,
            "mean_squared": dist["mean_squared"] if dist else None,
            "max_numerical_error": max(r["numerical_error"]["max_absolute"] for r in rows) if dist else None,
            "bitwise_order_changes": sum(not r["bitwise_equal_to_canonical"] for r in rows),
            "max_order_difference": max(r["max_order_difference"] for r in rows),
            "validation_samples": len(samples), "validation_median_ns": median(r["validation_ns"] for r in samples),
            "aggregation_samples": len(aggregates), "aggregation_median_ns": median(aggregates) if aggregates else None,
            "max_sampled_rss_bytes": max(max(r["rss_before_bytes"], r["rss_after_bytes"]) for r in samples),
        })
    group_rows = []
    groups = {(family, r["strategy"]) for r in case_rows for family in (r["family"], "all")}
    for family, strategy in sorted(groups):
        rows = [r for r in case_rows if r["strategy"] == strategy and (family in (r["family"], "all"))]
        complete = [r for r in rows if r["status"] == "completed"]
        relative = [r["relative_l1"] for r in complete if r["relative_l1"] is not None]
        group_rows.append({
            "family": family, "strategy": strategy, "cases": len(rows), "completed_cases": len(complete),
            "relative_cases": len(relative), "refused_cases": len(rows) - len(complete),
            "orders": sum(r["orders"] for r in rows), "completed": sum(r["completed"] for r in rows),
            "refused": sum(r["refused"] for r in rows),
            "bitwise_order_changes": sum(r["bitwise_order_changes"] for r in rows),
            "max_order_difference": max(r["max_order_difference"] for r in rows),
            "median_case_mean_absolute": median(r["mean_absolute"] for r in complete) if complete else None,
            "median_case_relative_l1": median(relative) if relative else None,
            "median_case_mean_squared": median(r["mean_squared"] for r in complete) if complete else None,
            "median_case_validation_ns": median(r["validation_median_ns"] for r in rows),
            "median_case_aggregation_ns": median(r["aggregation_median_ns"] for r in complete) if complete else None,
            "aggregation_cases_timed": len(complete),
            "max_sampled_rss_bytes": max(r["max_sampled_rss_bytes"] for r in rows),
        })
    return case_rows, group_rows


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(plan_path, destination, *, figures=True):
    from src.evaluation.plot_aggregation_robustness import plot_results

    original = plan_path.read_bytes()
    plan = json.loads(original)
    validate_plan(plan)
    destination.mkdir(parents=False, exist_ok=False)
    prior_threads = torch.get_num_threads()
    try:
        torch.set_num_threads(plan["torch_threads"])
        fixtures, observations, telemetry = evaluate(plan)
    finally:
        torch.set_num_threads(prior_threads)
    cases, groups = summarize(observations, telemetry)
    (destination / "configuration-original.json").write_bytes(original)
    write_json(destination / "configuration-effective.json", plan)
    write_json(destination / "fixtures.json", fixtures)
    with (destination / "observations.jsonl").open("w", encoding="utf-8", newline="\n") as file:
        for row in observations:
            file.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    write_csv(destination / "cases.csv", cases)
    write_csv(destination / "summary.csv", groups)
    write_csv(destination / "telemetry.csv", telemetry)
    if figures:
        plot_results(cases, groups, destination / "figures")
    (destination / "README.md").write_text(
        "# Avaliação sintética da agregação federada\n\n"
        "A configuração contém os cenários fixados antes da execução. O ficheiro "
        "fixtures.json arquiva os tensores e referências exatas na ordem plana matriz–vetor. "
        "observations.jsonl contém um registo por ordem, caso e estratégia. "
        "cases.csv resume os casos e summary.csv resume as famílias. "
        "telemetry.csv contém os tempos em nanossegundos e o RSS amostrado em bytes. "
        "Os custos apresentam validação medida numa passagem separada e agregação medida "
        "pela implementação existente. O FedAvg inclui a serialização. O RSS é do processo. "
        "Nas recusas, o estado anterior constitui a referência de preservação. "
        "As células vazias indicam métricas sem denominador ou sem agregação.\n",
        encoding="utf-8",
    )
    sources = (
        Path("src/evaluation/evaluate_aggregation_robustness.py"), PLOT_PATH,
        Path("src/federated/robust_aggregation.py"), Path("src/federated/contribution_validation.py"),
        Path("src/federated/telemetry.py"), Path("requirements.txt"),
    )
    manifest = {
        "protocol": plan["protocol"], "status": "completed", "run_id": destination.name,
        "base_commit": "65ff66e9b1a356e5e0aaa74262878e210110a4a3",
        "original_config_sha256": sha256(original).hexdigest(),
        "cases": [case["id"] for case in plan["cases"]], "canonical_strategy_cases": len(cases),
        "counts": dict(sorted(Counter(r["status"] for r in observations).items())),
        "environment": {"python": platform.python_version(), "system": platform.system(),
                        "system_release": platform.release(), "machine": platform.machine(),
                        "libraries": {p: version(p) for p in ("torch", "flwr", "numpy", "psutil", "matplotlib", "pillow")}},
        "source_sha256": {p.as_posix(): digest(ROOT / p) for p in sources},
        "artifacts_sha256": {p.relative_to(destination).as_posix(): digest(p)
                             for p in sorted(destination.rglob("*")) if p.is_file()},
    }
    write_json(destination / "manifest.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / PLAN_PATH)
    parser.add_argument("--output", type=Path, required=True, help="New results directory")
    args = parser.parse_args()
    manifest = run(args.config, args.output)
    print(json.dumps({"run_id": manifest["run_id"], "counts": manifest["counts"]}))


if __name__ == "__main__":
    main()
