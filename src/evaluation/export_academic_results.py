"""Prepare minimized academic tables from already-produced experiment summaries."""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, stdev

METRICS = {"loss", "f1", "precision", "recall", "fpr", "accuracy"}
MODELS = {"gru", "lstm", "transformer"}
SEEDS = {42, 123, 2026}


def read(root, name):
    with (root / f"{name}.csv").open(newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def write(root, name, rows):
    if not rows:
        raise ValueError(f"No output rows for {name}")
    with (root / f"{name}.csv").open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def metric_name(metric):
    return "bce" if metric == "loss" else metric


def number(value, digits):
    return format(float(value), f".{digits}f") if value not in ("", None) else ""


def archived_stats(row, digits=3, with_dispersion=True):
    n = int(row["n"])
    stats = {"n": n, "mean": number(row["mean"], digits) if n == 3 else ""}
    if with_dispersion:
        stats["sample_std"] = number(row["sample_std"], digits) if n == 3 else ""
    return stats


def stats(values, digits=3):
    observed = [float(value) for value in values if value not in ("", None)]
    return archived_stats(
        dict(n=len(observed), mean=mean(observed) if observed else None,
             sample_std=stdev(observed) if len(observed) > 1 else None), digits,
    )


def round_summary(rows, group_keys, nested=False):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[key] for key in group_keys)].append(row)
    result = []
    for key, group in sorted(groups.items()):
        member_rounds = defaultdict(list)
        for row in group:
            member_rounds[int(row["seed"] if nested else row["public_seed"])].append(int(row["round"]))
        if set(member_rounds) != SEEDS or any(not 1 <= r <= 20 for v in member_rounds.values() for r in v):
            raise ValueError("Selected rounds outside the approved design")
        result.append(dict(zip(group_keys, key), **stats([mean(v) for v in member_rounds.values()], 1)))
    return result


def group_a(source, output, projection):
    ledger = json.loads((source / "composition-inventory.json").read_bytes())
    projection = json.loads(projection.read_bytes())
    counts = Counter(float(row["sigma"]) for row in ledger["records"])
    if counts != {0: 9, 0.8: 9, 1.2: 9, 2: 9}:
        raise ValueError("Unexpected composition inventory")
    for row in ledger["records"]:
        private = float(row["sigma"]) > 0
        if (row["state"] != "complete" or row["server_updates"] != 100
                or row["fixed_dp_reservation_per_client"] != (2200 if private else 0)
                or row["accounted_steps_per_client"] != ([2200] * 5 if private else None)):
            raise ValueError("Candidate ledger does not match protocol")
    executed = ledger["executed"]["epsilon"]
    if (ledger["executed"] != ledger["executed_and_unresolved_reservations"]
            or not math.isclose(executed, projection["all_planned_dp"]["epsilon"])
            or projection["all_planned_dp"]["mechanisms"] != 27):
        raise ValueError("Unreconciled DP budget")
    consolidated = source / "consolidated"
    output.mkdir()
    write(output, "A01-orcamento", [
        dict(sigma=sigma, candidates=9, steps_per_client=projection["steps_per_client"],
             poisson_sample_rate="1/110", rounds=projection["rounds"],
             delta=projection["delta_global"], epsilon_candidate=number(value["epsilon"], 6))
        for sigma, value in projection["individual"].items()
    ])
    with (output / "A01-composicao.json").open("x", encoding="utf-8") as file:
        json.dump({"candidates": 27, "epsilon_composed": round(executed, 6), "delta": 1e-6,
                   "accountant": "RDP", "privacy_unit": "processed_training_window"}, file, indent=2)
        file.write("\n")
    endpoints = read(consolidated, "endpoint-summary")
    for scope, name in (("final", "A02-final"), ("selected", "A03-selecionado")):
        rows = [dict(model=r["model"], condition="control" if float(r["sigma"]) == 0 else "dp",
                     sigma=r["sigma"] if float(r["sigma"]) > 0 else "", metric=metric_name(r["metric"]),
                     **archived_stats(r)) for r in endpoints if r["scope"] == scope and r["metric"] in METRICS]
        if len(rows) != 72:
            raise ValueError("Unexpected DP endpoint matrix")
        write(output, name, rows)
    rounds = round_summary([r for r in read(consolidated, "endpoints") if r["scope"] == "selected"],
                           ("model", "sigma"))
    for row in rounds:
        row["condition"] = "control" if float(row["sigma"]) == 0 else "dp"
        if row["condition"] == "control":
            row["sigma"] = ""
    write(output, "A03-rondas-selecionadas", rounds)
    rows = [dict(model=r["model"], sigma=r["sigma"], endpoint=r["scope"],
                 metric=metric_name(r["metric"]), **archived_stats(r))
            for r in read(consolidated, "paired-summary")
            if r["comparison"] == "dp_vs_control" and r["scope"] in {"final", "selected"}
            and r["metric"] in METRICS]
    if len(rows) != 108:
        raise ValueError("Unexpected DP contrasts")
    write(output, "A04-diferencas", rows)
    costs = {"local", "validation_seconds", "wall_seconds", "rss_peak_observed",
             "accounting", "clipping", "noise", "per_example_gradients"}
    write(output, "A07-custos", [
        dict(model=r["model"], sigma=r["sigma"] if float(r["sigma"]) > 0 else "",
             condition="control" if float(r["sigma"]) == 0 else "dp", metric=r["metric"],
             unit="bytes" if r["metric"] == "rss_peak_observed" else "s", **archived_stats(r, 0))
        for r in read(consolidated, "cost-summary") if r["metric"] in costs
    ])


def group_b(source, output):
    academic = source / "academic"
    output.mkdir()
    for scope, name in (("final", "B01-final"), ("selected", "B02-selecionado")):
        groups = defaultdict(list)
        for row in read(academic, "local-and-arm-summary"):
            if row["endpoint"] == scope and row["metric"] in METRICS:
                groups[(row["model"], row["arm"], row["metric"])].append(row)
        if len(groups) != 54:
            raise ValueError("Unexpected learning endpoint matrix")
        rows = []
        for (model, arm, metric), group in sorted(groups.items()):
            if {int(r["seed"]) for r in group} != SEEDS or len(group) != 3:
                raise ValueError("Expected three independent seeds per cell")
            rows.append(dict(model=model, arm=arm, metric=metric_name(metric),
                             **stats([r["mean"] for r in group]),
                             defined_models=sum(int(r["n"]) for r in group),
                             total_models=sum(int(r["total"]) for r in group)))
        write(output, name, rows)
    write(output, "B02-epocas-rondas-selecionadas", round_summary(
        [r for r in read(academic, "classification-endpoints") if r["endpoint"] == "selected"],
        ("model", "arm"), nested=True,
    ))
    contrasts = [dict(model=r["model"], endpoint=r["endpoint"], contrast=r["contrast"],
                      metric=metric_name(r["metric"]), **archived_stats(r, with_dispersion=False))
                 for r in read(academic, "paired-summary")
                 if r["endpoint"] in {"final", "selected"} and r["metric"] in METRICS]
    if len(contrasts) != 108:
        raise ValueError("Unexpected learning contrasts")
    write(output, "B03-diferencas", contrasts)
    costs = read(academic, "training-costs")
    if Counter(r["arm"] for r in costs) != {"local": 45, "central": 9, "fedavg": 9}:
        raise ValueError("Unexpected training inventory")
    times = defaultdict(lambda: defaultdict(list))
    for row in costs:
        for metric in ("train_seconds", "eval_seconds", "runner_seconds"):
            times[(row["model"], row["arm"], metric)][int(row["seed"])].append(row[metric])
    rows = []
    for (model, arm, metric), groups in sorted(times.items()):
        if set(groups) != SEEDS:
            raise ValueError("Expected three cost seeds")
        values = [mean(map(float, block)) if all(block) else None for block in groups.values()]
        rows.append(dict(model=model, arm=arm, metric=metric, unit="s", **stats(values, 0)))
    write(output, "B04-custos", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("a", "b"))
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--projection", type=Path)
    args = parser.parse_args()
    if args.group == "a":
        if args.projection is None:
            parser.error("--projection is required for group A")
        group_a(args.source, args.output, args.projection)
    else:
        group_b(args.source, args.output)


if __name__ == "__main__":
    main()
