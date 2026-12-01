"""Descriptive analysis of independent Phase 5B sessions and paired blocks."""
import argparse
from collections import defaultdict
import csv
from itertools import product
import json
from pathlib import Path
from statistics import mean, stdev

from src.evaluation.phase_5b_latency import (
    ROOT, associations, digest, gap_rows, make_plan, reproduction, summarize, validate_exchange, write_json,
)

DIMENSIONS = ("payload_bytes", "transport", "clients", "writes", "nodelay")

def read(path):
    return json.loads(path.read_bytes())

def verify_pre_run(directory):
    manifest = read(directory / "pre-run-manifest.json")
    for name, value in manifest["configuration"].items():
        if digest(directory / name) != value:
            raise ValueError(f"Frozen input differs: {name}")
    for name, value in manifest["sources"].items():
        if digest(ROOT / name) != value:
            raise ValueError(f"Frozen source differs: {name}")

def measure(stage_dir, cases, c):
    files = sorted(stage_dir.glob("*.json"))
    if len(files) != len(cases) or any(p.name.endswith(".failure.json") for p in files):
        raise ValueError("A complete matrix without failed attempts is required")
    sessions = []
    for path, case in zip(files, cases, strict=True):
        sample = read(path)
        if (sample["case"] != case or sample["warmup"] != c["warmup_rounds"]
                or not sample["oracle_verified"] or any(sample["processes"].values())
                or len(sample["processes"]) != case["clients"] + 1):
            raise ValueError("Session differs from frozen plan or did not close cleanly")
        expected_rounds = list(range(3, 23))
        if [r["round"] for r in sample["rounds"]] != expected_rounds:
            raise ValueError("Unexpected measured rounds")
        contributions = sample["contributions"]
        if [(r["round"], r["client"]["client"]) for r in contributions] != list(
                product(expected_rounds, range(case["clients"]))):
            raise ValueError("Unexpected contribution coverage")
        validate_exchange(c, case, contributions)
        sessions.append(summarize(sample))
    return sessions

def stats(values):
    return dict(n=len(values), mean=mean(values), sd=stdev(values) if len(values) > 1 else None)

def aggregates(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in DIMENSIONS)].append(row)
    for labels, members in sorted(groups.items()):
        members.sort(key=lambda row: row["block"])
        result = dict(zip(DIMENSIONS, labels, strict=True))
        for key in members[0]:
            if key in {*DIMENSIONS, "stage", "block", "order"}:
                continue
            values = [m[key] for m in members if m[key] is not None]
            if values:
                for kind, value in stats(values).items():
                    result[f"{key}_{kind}"] = value
        yield result

def factor_pairs(rows):
    cell = {(r["block"], *(r[k] for k in DIMENSIONS)): r for r in rows}
    pairs = []
    for (block, size, transport, clients, writes, nodelay), row in sorted(cell.items()):
        targets = []
        if transport == "tcp":
            targets.append(("mtls_minus_tcp", (block,size,"mtls",clients,writes,nodelay)))
        if clients == 1:
            targets.append(("five_minus_one", (block,size,transport,5,writes,nodelay)))
        if writes == 1:
            targets.append(("two_minus_one_write", (block,size,transport,clients,2,nodelay)))
        if nodelay is False:
            targets.append(("nodelay_on_minus_off", (block,size,transport,clients,writes,True)))
        for contrast, key in targets:
            if key in cell:
                comparison = cell[key]
                pairs.append(dict(block=block, payload_bytes=size, transport=transport,
                                  clients=clients, writes=writes, nodelay=nodelay, contrast=contrast,
                                  latency_difference_ms=comparison["latency_ms"]-row["latency_ms"],
                                  receive_difference_ms=comparison["server_receive_ms"]-row["server_receive_ms"],
                                  throughput_difference_contrib_s=comparison["throughput_contrib_s"]-row["throughput_contrib_s"]))
    return pairs

def pair_aggregates(rows, labels):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in labels)].append(row)
    for name, members in sorted(groups.items()):
        output = dict(zip(labels,name,strict=True))
        for metric in (k for k in members[0] if "_difference_" in k):
            for key, value in stats([m[metric] for m in members]).items():
                output[f"{metric}_{key}"] = value
        yield output

def csv_out(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("x", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

def render_figures(target, groups, pairs, stage2):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figdir = target / "figures"
    figdir.mkdir()
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42, "axes.axisbelow": True})
    colors = {"tcp": "#24707A", "mtls": "#9D462C"}
    sizes_kb = [15.492, 20.612, 36.1]
    ticks = [f"{n:.3f}".replace(".", ",") for n in sizes_kb]

    def save(fig, stem):
        fig.tight_layout()
        fig.savefig(figdir / (stem + ".pdf"), metadata={"Creator": "SRSI Phase 5B"})
        fig.savefig(figdir / (stem + ".png"), dpi=300)
        plt.close(fig)

    fig, axes = plt.subplots(1,2,figsize=(8,3.8),sharey=True)
    for ax, clients in zip(axes, (1,5), strict=True):
        for transport, name in (("tcp","TCP"),("mtls","mTLS 1.3")):
            g = [r for r in groups if r["clients"] == clients and r["transport"] == transport]
            ax.errorbar(sizes_kb, [r["latency_ms_mean"] for r in g], yerr=[r["latency_ms_sd"] for r in g],
                        marker="o", capsize=3, color=colors[transport], label=name)
        ax.set_xticks(sizes_kb, ticks)
        ax.set_title(f"{clients} cliente" + ("s" if clients > 1 else ""))
        ax.set_xlabel("Payload lógico (kB)")
        ax.grid(axis="y", alpha=.22)
    axes[0].set_ylabel("Latência mediana por sessão (ms)\nMédia ± DP amostral dos 5 blocos")
    axes[-1].legend(frameon=False)
    save(fig, "latencia-dimensao-transporte-concorrencia")

    fig, axes = plt.subplots(1,2,figsize=(9,3.8),sharey=True)
    stages = ("client_connect_ms_mean", "client_handshake_ms_mean", "client_send_ms_mean",
              "server_receive_ms_mean", "server_response_ms_mean")
    names = ("Ligação", "Handshake", "Envio", "Receção", "Resposta")
    for ax, transport in zip(axes, ("tcp","mtls"), strict=True):
        for entry,color in zip(
            (r for r in groups if r["clients"]==5 and r["transport"]==transport),
            ("#296C73","#83424F","#5B649C"), strict=True):
            ax.plot(names,[float(entry[k]) if k in entry else float("nan") for k in stages],
                    marker="o",color=color,label=f'{entry["payload_bytes"]:,} B'.replace(","," "))
        ax.set_title("TCP" if transport == "tcp" else "mTLS 1.3")
        ax.tick_params(axis="x", rotation=26)
        ax.grid(axis="y", alpha=.22)
    axes[0].set_ylabel("Média das medianas por sessão (ms)")
    axes[-1].legend(frameon=False)
    fig.suptitle("Durações locais por etapa com cinco clientes")
    save(fig, "composicao-temporal")

    fig, ax = plt.subplots(figsize=(7,3.9))
    for transport, clients in product(("tcp","mtls"), (1,5)):
        primary = [r for r in pairs if r["larger"]==36100 and r["transport"]==transport and r["clients"]==clients]
        transport_label = "TCP" if transport == "tcp" else "mTLS"
        count_label = "1 cliente" if clients == 1 else "5 clientes"
        ax.plot([r["block"] for r in primary],[r["latency_difference_ms"] for r in primary],
                color=colors[transport], linestyle="-" if clients==5 else "--", marker="o",
                label=f"{transport_label}, {count_label}")
    ax.axhline(0,color="#555555",alpha=.7)
    ax.axhline(10,color="#666666",linestyle=":",label="Limiar de reprodução")
    ax.set_xticks(range(1,6))
    ax.set_xlabel("Bloco")
    ax.set_ylabel("Mediana 15 492 B − 36 100 B (ms)")
    ax.legend(frameon=False, loc="best")
    save(fig, "contrastes-emparelhados")

    if stage2:
        fig, ax = plt.subplots(figsize=(7,3.9))
        x = tuple(range(1,6))
        for split, option in product((1,2),(False,True)):
            rows = [r for r in stage2 if r["writes"] == split and r["nodelay"] == option]
            writes_label = "1 escrita" if split == 1 else "2 escritas"
            ax.plot(x,[r["latency_difference_ms"] for r in rows],marker="o",
                    label=f"{writes_label}, NODELAY {'ativo' if option else 'inativo'}")
        ax.set_xticks(x)
        ax.axhline(0,color="#555555",alpha=.7)
        ax.set_xlabel("Bloco")
        ax.set_ylabel("Mediana 15 492 B − 36 100 B (ms)")
        ax.legend(frameon=False)
        save(fig, "etapa2-escrita-nodelay")

def consolidate(target, with_figures=True):
    verify_pre_run(target)
    c = read(target / "protocol.json")
    plan = read(target / "plan.json")
    if plan != make_plan(c):
        raise ValueError("The archived order differs from the frozen design")
    stage1 = measure(target / "stage-1", plan["1"], c)
    pairs = gap_rows(stage1)
    decision = reproduction(pairs,c)
    if decision != read(target / "decision.json"):
        raise ValueError("The scientific gate differs from the recorded decision")
    stage2 = measure(target / "stage-2",plan["2"],c) if decision["reproduced"] else []
    if decision["reproduced"] != (target / "stage-2").exists():
        raise ValueError("Conditional stage differed from the gate")
    stage2_pairs = gap_rows(stage2)
    if stage2 and associations(stage2_pairs,c) != read(target / "stage-2-associations.json"):
        raise ValueError("Stage 2 decisions differ from recorded associations")
    group_rows = list(aggregates(stage1))
    for stage_rows, stage_pairs in ((stage1,pairs),(stage2,stage2_pairs)):
        if not stage_rows:
            continue
        stage = stage_rows[0]["stage"]
        factors = factor_pairs(stage_rows)
        csv_out(target / f"sessions-{stage}.csv", stage_rows)
        csv_out(target / f"groups-{stage}.csv", list(aggregates(stage_rows)))
        csv_out(target / f"size-pairs-{stage}.csv", stage_pairs)
        csv_out(target / f"size-pair-summary-{stage}.csv", list(pair_aggregates(stage_pairs,
            ("smaller","larger","transport","clients","writes","nodelay"))))
        csv_out(target / f"factor-pairs-{stage}.csv", factors)
        csv_out(target / f"factor-pair-summary-{stage}.csv", list(pair_aggregates(factors,
            ("contrast",*DIMENSIONS))))
    if with_figures:
        render_figures(target,group_rows,pairs,stage2_pairs)
    write_json(target / "manifest.json", {
        "scope": "synthetic loopback timing; prior phases excluded",
        "source_sha256": {**read(target / "pre-run-manifest.json")["sources"],
                          Path(__file__).relative_to(ROOT).as_posix():digest(Path(__file__))},
        "artifacts_sha256": {p.relative_to(target).as_posix():digest(p)
                             for p in sorted(target.rglob("*")) if p.is_file()},
    })

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target",type=Path)
    consolidate(parser.parse_args().target)

