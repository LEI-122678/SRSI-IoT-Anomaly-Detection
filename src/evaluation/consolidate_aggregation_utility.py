"""Consolidate explicitly identified benign Phase 2B runs and comparisons."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
from statistics import mean, stdev

from src.evaluation.audit_aggregation_experiment import audit_candidate
from src.evaluation.compare_security_robustness import compare_values
from src.evaluation.consolidate_security_baselines import (
    METRICS, ROOT, require, sha256_file, write_csv, write_json,
)
from src.federated.run_aggregation_experiment import TIMING_FIELDS, load_plan, reference_set
from src.models.factory import initialize_model


LABEL_METRICS = {metric: "BCE" if metric == "loss" else "pp" for metric in METRICS}
TIMES = tuple(field for field in TIMING_FIELDS if field.endswith("_seconds"))
COST_FIELDS = (
    "elapsed_seconds", "logical_bytes_per_direction", "flower_equivalent_sent_bytes",
    "flower_equivalent_received_bytes", "encoded_tensor_bytes_observed", "rss_max_observed_bytes",
    *TIMES,
)


def make_costs(run, identity, timings=None):
    state = initialize_model(identity["model"], identity["seed"]).state_dict()
    logical = sum(value.numel() * value.element_size() for value in state.values()) * 20 * 5
    telemetry = run.telemetry
    details = {}
    if timings is not None:
        require(sum(int(row["logical_bytes_per_direction"]) for row in timings) == logical,
                "Logical contribution volume disagrees with the model state")
        details = {name: sum(float(row[name]) for row in timings) for name in TIMES}
    return {
        **identity,
        "elapsed_seconds": telemetry["elapsed_seconds"],
        "logical_bytes_per_direction": logical,
        "flower_equivalent_sent_bytes": telemetry["server_sent_payload_bytes"],
        "flower_equivalent_received_bytes": telemetry["server_received_payload_bytes"],
        "encoded_tensor_bytes_observed": (
            sum(int(row["encoded_tensor_bytes_observed"]) for row in timings) if timings is not None else None
        ),
        "rss_max_observed_bytes": telemetry["rss_max_observed_bytes"],
        **{name: details.get(name) for name in TIMES},
    }


def statistics(values):
    return {"n": len(values), "mean": mean(values) if values else None,
            "sample_std": stdev(values) if len(values) > 1 else None,
            "minimum": min(values, default=None), "maximum": max(values, default=None)}


def summarize(rows, group_fields, value):
    groups = {}
    for row in rows:
        key = tuple(row[field] for field in group_fields)
        group = groups.setdefault(key, [])
        if row[value] is not None:
            group.append(row[value])
    return [{**dict(zip(group_fields, key, strict=True)), **statistics(values)}
            for key, values in groups.items()]


def matrix_rows(references, candidates, plan):
    simple, histories, pairs, costs = [], [], [], []
    for strategy in ("fedavg", *plan["candidate_order"]):
        for model in plan["models"]:
            for seed in plan["seeds"]:
                reference = next(run for run in references.values()
                                 if (run.summary["model"], run.summary["seed"]) == (model, seed))
                if strategy == "fedavg":
                    run, timings = reference, None
                else:
                    run, timings = candidates[(strategy, model, seed)]
                identity = {"strategy": strategy, "model": model, "seed": seed,
                            "run_id": run.summary["run_id"], "baseline_run_id": reference.summary["run_id"]}
                simple.append({**run.summary, **identity})
                histories.extend({**row, **identity} for row in run.history)
                costs.append(make_costs(run, identity, timings))
                if strategy != "fedavg":
                    candidates_by_round = list(zip(reference.history, run.history, strict=True))
                    comparisons = [
                        ("same_round", ref, observed) for ref, observed in candidates_by_round
                    ] + [
                        ("final", *candidates_by_round[-1]),
                        ("selected", reference.history[reference.summary["selected_round"]],
                         run.history[run.summary["selected_round"]]),
                    ]
                    for scope, ref, observed in comparisons:
                        pairs.extend({**identity, "scope": scope, "reference_round": ref["round"],
                                      "candidate_round": observed["round"], **metric}
                                     for metric in compare_values(ref, observed, LABEL_METRICS))
    return simple, histories, pairs, costs


def consolidate(root, candidate_paths, control_path, output_name):
    from src.evaluation.plot_aggregation_utility import plot_utility

    require(re.fullmatch(r"utility-[a-z0-9][a-z0-9_-]{0,60}", output_name), "Invalid output directory")
    root = Path(root).resolve(strict=True)
    security = root/"results/security"
    require(security.resolve() == security, "Unexpected security result directory")
    destination = security/output_name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    require(len(candidate_paths) == 18, "Provide exactly 18 explicit candidate directories")
    plan, plan_hash = load_plan()
    references = reference_set(root, plan)
    control, control_ref, control_config, control_extra, control_times = audit_candidate(
        control_path, references, plan, plan_hash
    )
    require(control_config["strategy"] == "fedavg", "Control is not the independent FedAvg run")
    ids = {control.summary["run_id"]}
    candidates, archived_pairs = {}, []
    for path in candidate_paths:
        run, reference, config, extra, timings = audit_candidate(path, references, plan, plan_hash)
        strategy = config["strategy"]
        model, seed = run.summary["model"], run.summary["seed"]
        key = strategy, model, seed
        run_id = run.summary["run_id"]
        require(strategy in plan["candidate_order"] and key not in candidates and run_id not in ids,
                "Duplicate candidate or unexpected strategy")
        candidates[key] = (run, timings)
        ids.add(run_id)
        archived_pairs.append({"strategy": strategy, "model": model, "seed": seed, "candidate_run_id": run_id,
                               "baseline_run_id": reference.summary["run_id"],
                               "candidate_artifacts_sha256": {**run.artifact_hashes, **extra}})
    require(set(candidates) == {(strategy, model, seed) for strategy in plan["candidate_order"]
                                for model in plan["models"] for seed in plan["seeds"]},
            "Incomplete candidate matrix")
    runs, history, pairs, costs = matrix_rows(references, candidates, plan)
    require((len(runs), len(history), len(pairs), len(costs)) == (27, 567, 2484, 27),
            "Wrong reconstructed matrix counts")
    summary = summarize([
        {"strategy": row["strategy"], "model": row["model"], "scope": scope,
         "metric": metric, "value": row[f"{prefix}_{metric}"]}
        for row in runs for scope, prefix in (("selected", "best"), ("final", "last")) for metric in METRICS
    ], ("strategy", "model", "scope", "metric"), "value")
    delta_summary = summarize([
        {**row, "round": row["reference_round"] if row["scope"] == "same_round" else None} for row in pairs
    ], ("strategy", "model", "scope", "round", "metric", "unit"), "delta")
    cost_summary = summarize([
        {"strategy": item["strategy"], "model": item["model"], "metric": cost, "value": item[cost]}
        for item in costs for cost in COST_FIELDS
    ], ("strategy", "model", "metric"), "value")

    destination.mkdir(exist_ok=False)
    for name, rows in (
        ("utility_runs.csv", runs), ("utility_summary.csv", summary),
        ("utility_round_history.csv", history), ("paired_metrics.csv", pairs),
        ("paired_summary.csv", delta_summary), ("utility_costs.csv", costs),
        ("utility_cost_summary.csv", cost_summary),
    ):
        write_csv(destination/name, rows)
    control_identity = {"run_id": control.summary["run_id"], "strategy": "fedavg",
                        "model": "gru", "seed": 42}
    write_json(destination/"control.json", {
        "run_id": control.summary["run_id"], "baseline_run_id": control_ref.summary["run_id"],
        "identical_validation_history": True, "costs": make_costs(control, control_identity, control_times),
        "artifacts_sha256": {**control.artifact_hashes, **control_extra},
    })
    plot_utility(destination, runs, history, pairs, costs)
    with (destination/"README.md").open("x", encoding="utf-8") as file:
        file.write("""# Utilidade benigna das estratégias de agregação · Fase 2B

A matriz científica contém 9 referências FedAvg arquivadas, 9 candidatos mediana
e 9 candidatos média aparada com b = 1. O controlo FedAvg consta separadamente
de control.json. Todos os resultados são da validação interna V2-C.

A ronda 20 é primária. As diferenças são calculadas primeiro por par e depois
resumidas por arquitetura e estratégia. As métricas percentuais têm diferenças
em pontos percentuais, e a BCE permanece na escala original. O desvio-padrão
é amostral. Valores de seleção usam a primeira ronda de menor BCE de cada run.

O volume lógico é calculado a partir da forma e do tipo dos tensores. A
contabilidade Flower equivalente descreve payload por cliente, enquanto a
codificação observada conta as operações do runner 2B, incluindo os arrays
reutilizados apenas uma vez na difusão. A codificação histórica não foi medida
com esta instrumentação. O tráfego de rede fica por medir.
""")
    write_json(destination/"utility_manifest.json", {
        "schema_version": 1, "status": "completed", "scope": "v2c_internal_validation",
        "created_at": datetime.now(timezone.utc).isoformat(), "plan_sha256": plan_hash,
        "reference_archive_sha256": plan["reference_archive_sha256"],
        "control_run_id": control.summary["run_id"], "pairs": archived_pairs,
        "reference_artifacts_sha256": {run_id: run.artifact_hashes for run_id, run in references.items()},
        "source_sha256": {name: sha256_file(Path(__file__).with_name(name))
                           for name in ("consolidate_aggregation_utility.py", "plot_aggregation_utility.py")},
        "counts": {"references": 9, "candidates": 18, "pairs": 18, "candidate_rounds": 360,
                   "candidate_local_training": 1800, "candidate_evaluations": 378,
                   "candidate_checkpoints": 36},
        "outputs_sha256": {p.relative_to(destination).as_posix(): sha256_file(p)
                           for p in sorted(destination.rglob("*")) if p.is_file()},
    })
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", action="append", type=Path, required=True)
    parser.add_argument("--control", type=Path, required=True)
    parser.add_argument("--output-name", default="utility-phase-2b-v1")
    args = parser.parse_args()
    destination = consolidate(ROOT, args.candidate, args.control, args.output_name)
    print(destination.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
