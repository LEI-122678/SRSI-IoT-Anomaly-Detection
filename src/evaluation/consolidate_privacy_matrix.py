"""Consolidate the audited privacy matrix exclusively in its restricted Linux archive."""

import argparse
from collections import defaultdict
import csv
from io import StringIO
from itertools import combinations
import json
import math
import os
from pathlib import Path
from statistics import mean, stdev
import sys

import torch

from src.evaluation.audit_privacy_pilot import COUNTS, METRICS, contents, metrics_valid
from src.federated.run_privacy_matrix import (
    MATRIX_CONFIG, STATUS, checked_run, compare_init, key, planned_entries,
)
from src.federated.run_privacy_pilot import (
    REFERENCE, ROOT, checked_bytes, digest, protected_root, read_development, read_plan, write_json,
)

PERCENTAGES=set(METRICS)-{"loss"}


def export_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_references(source, config, rows):
    manifest=json.loads(checked_bytes(source,REFERENCE,config["baseline_manifest_sha256"]))
    histories={}
    indexed=manifest["run_artifacts_sha256"]
    for entry in rows:
        if entry["sigma"]:
            continue
        model,seed=entry["model"],entry["public_seed"]
        name,=[n for n in indexed if n.startswith(f"{model}-s{seed}-")]
        file=Path("results/security")/name/"validation_history.csv"
        stream=StringIO(checked_bytes(source,file,indexed[name][file.name]).decode("utf-8-sig"))
        history=[{k:(int(v) if k in COUNTS or k=="round" else float(v)) for k,v in line.items()}
                 for line in csv.DictReader(stream)]
        if [r["round"] for r in history]!=list(range(21)) or not all(metrics_valid(r) for r in history):
            raise ValueError("Reference metrics are invalid")
        histories[(model,seed)]=(name,history,min(history[1:],key=lambda r:r["loss"]))
    return histories


def statistics_rows(rows, dimensions, metrics):
    data=defaultdict(list)
    for row in rows:
        group=tuple(row[k] for k in dimensions)
        for metric in metrics:
            if row[metric] is not None:
                data[(*group,metric)].append(row[metric])
    return [{**dict(zip(dimensions,key[:-1],strict=True)),"metric":key[-1],"n":len(values),
             "mean":mean(values),"sample_std":stdev(values) if len(values)>1 else None,
             "minimum":min(values),"maximum":max(values)}
            for key,values in data.items()]


def pairing(rows, histories, selected, historical):
    comparisons=[]
    for row in rows:
        if not row["sigma"]:
            continue
        model,seed,sigma=(row[k] for k in ("model","public_seed","sigma"))
        control=key(model,seed,0)
        comparisons.append(("dp_vs_control",model,seed,sigma,0,row["id"],control,
                            histories[row["id"]],histories[control],selected[row["id"]],selected[control]))
    for (model,seed),(name,history,best) in historical.items():
        control=key(model,seed,0)
        comparisons.append(("control_vs_historical",model,seed,0,"historical",control,name,
                            histories[control],history,selected[control],best))
        for low,high in combinations((0.8,1.2,2.0),2):
            above,below=key(model,seed,high),key(model,seed,low)
            comparisons.append(("dp_level_vs_level",model,seed,high,low,above,below,
                                histories[above],histories[below],selected[above],selected[below]))
    results=[]
    for kind,model,seed,sigma,reference,run,ref,left,right,best_l,best_r in comparisons:
        paired=[("final" if a["round"]==20 else "same_round",a,b) for a,b in zip(left,right,strict=True)]
        paired.append(("selected",best_l,best_r))
        for scope,a,b in paired:
            row={"comparison":kind,"model":model,"public_seed":seed,"sigma":sigma,"reference_sigma":reference,
                 "scope":scope,"round":a["round"] if scope!="selected" else None,
                 "candidate_id":run,"reference_id":ref,"candidate_round":a["round"],"reference_round":b["round"]}
            for field in METRICS+COUNTS:
                row[field]=(100 if field in PERCENTAGES else 1)*(a[field]-b[field])
            results.append(row)
    if len(comparisons)!=63 or len(results)!=63*22:
        raise ValueError("Incorrect number of paired histories")
    return results


def validate_inventory(root, matrix):
    manifest=contents(root/"matrix-manifest.json")
    rows=planned_entries(matrix)
    if manifest["rows"]!=rows or manifest["matrix_config_sha256"]!=digest(ROOT/MATRIX_CONFIG):
        raise ValueError("Matrix manifest does not describe the fixed plan")
    if any(digest(ROOT/n)!=h for n,h in manifest["source_sha256"].items()):
        raise ValueError("Matrix execution source changed")
    result=contents(root/STATUS)
    records=result["records"]
    status=contents(root/"matrix-status.json")
    if (status!={"status":"completed","completed":36}
            or set(r["id"] for r in rows)!=set(r["id"] for r in records)
            or len(records)!=36 or any(r["state"]!="complete" or r["server_updates"]!=100
                     or r["externally_disclosed_outputs"]!=0 for r in records)):
        raise ValueError("Only a complete audited matrix is eligible for consolidation")
    for record in records:
        expected=[2200]*5 if record["sigma"] else None
        if record["accounted_steps_per_client"]!=expected:
            raise ValueError("Composition inventory has invalid charged steps")
    for field in ("planned","executed","executed_and_unresolved_reservations"):
        if (result[field]["mechanisms"]!=27 or not math.isclose(result[field]["epsilon"],
                matrix["composition"]["expected_epsilon"],rel_tol=1e-12)):
            raise ValueError("Composition did not reconcile with the full audited mechanism count")
    return rows,result


def report_file(path, runs, stats, paired_stats, cost_stats, inventory):
    summary={(x["model"],x["sigma"],x["scope"],x["metric"]):x for x in stats}
    deltas={(x["model"],x["sigma"]):x for x in paired_stats
            if x["scope"]=="final" and x["comparison"]=="dp_vs_control" and x["metric"]=="f1"}
    costs={(x["model"],x["sigma"],x["metric"]):x for x in cost_stats}
    lines=["# Fase 3A.2b · Relatório científico interno","",
           "Acesso restrito ao operador. Os resultados incluem controlos sem qualquer garantia DP.","",
           "## F1 interno, orçamento e tempo","",
           "| Modelo | σ | F1 selecionado (%) | F1 ronda 20 (%) | Δ final vs. controlo (pp) | ε por execução | Tempo (s) |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    def fmt(row,factor):
        return f"{factor*row['mean']:.3f} ± {factor*row['sample_std']:.3f}"
    for model in ("gru","lstm","transformer"):
        for sigma in (0,0.8,1.2,2.0):
            group=report_group(runs,model,sigma)
            eps=group[0]["epsilon_max"]
            eps_text=f"{eps:.6f}" if eps is not None else "—"
            delta=fmt(deltas[model,sigma],1) if sigma else "—"
            score1=fmt(summary[model,sigma,"selected","f1"],100)
            score2=fmt(summary[model,sigma,"final","f1"],100)
            time=fmt(costs[model,sigma,"wall_seconds"],1)
            lines.append(f"| {model.upper()} | {sigma} | {score1} | {score2} | {delta} | {eps_text} | {time} |")
    lines+=["","Médias ± desvios-padrão amostrais de três seeds. A variação inclui sorteios e ruído independentes.",
            "A comparação principal emparelha arquitetura e seed na ronda 20. Os modelos selecionados podem ter rondas distintas.",
            "A comparação histórica é contextual devido a diferenças na variante, no otimizador, na amostragem e no runtime.",
            "", "## Contabilização","",
            f"Composição executada dos 27 mecanismos = ε {inventory['executed']['epsilon']:.9f} "
            f"para δ {inventory['delta']:.0e}. Teto aprovado = {inventory['global_limit']}.",
            "A garantia é condicional aos slots processados. Os controlos e os checkpoints históricos ficam fora da garantia.",
            "", "## Artefactos","",
            "- `runs.csv`, `endpoints.csv`, `curves.csv` e `rdp-by-client.csv` registam as execuções e métricas individuais.",
            "- `paired.csv` cobre DP vs. controlo, controlo vs. histórico e os pares de níveis de σ.",
            "- Os ficheiros `*-summary.csv` guardam médias, desvios-padrão amostrais, mínimos e máximos.",
            "- `costs.csv` traz custos WSL2. RSS é de processo. A serialização é em memória.",
            "- As figuras vetoriais e PNG estão em `figures/`. A política mantém todo este diretório sob acesso restrito.",
            "", "Nenhuma comparação dá inferência de superioridade estatística ou generalização para IPs reservados.", ""]
    with path.open("x",encoding="utf-8") as file:
        file.write("\n".join(lines))


def report_group(runs,model,sigma):
    group=[r for r in runs if r["model"]==model and r["sigma"]==sigma]
    if len(group)!=3 or len({r["epsilon_max"] for r in group})!=1:
        raise ValueError("Missing or unequal privacy and seed groups")
    return group


def consolidate(source,pilots,root):
    destination=root/"consolidated"
    protected_root(destination)
    matrix=json.loads((ROOT/MATRIX_CONFIG).read_bytes())
    rows,inventory=validate_inventory(root,matrix)
    cfg,plan=read_plan()
    _,validation,_=read_development(source,cfg,plan)
    historical=read_references(source,cfg,rows)
    runs,curves,endpoints,ledgers,costs=[],[],[],[],[]
    histories,selected,states,run_hashes={},{},{},{}
    for entry in rows:
        name,model,seed,sigma=(entry[k] for k in ("id","model","public_seed","sigma"))
        target=pilots/entry["pilot"] if entry["pilot"] else root/name
        m,history,best,budget,timing=checked_run(target,entry,cfg,plan,validation)
        compare_init(m,states,entry)
        run_hashes[name]=digest(target/"manifest.json")
        hist_record,selected[name]=history,best
        histories[name]=hist_record
        group={"id":name,"model":model,"public_seed":seed,"sigma":sigma}
        eps={f"epsilon_client_{i+1}":r["epsilon"] for i,r in enumerate(budget[-1]["clients"])}
        runs.append({**group,"reused_pilot":bool(entry["pilot"]),"selected_round":best["round"],
                     "delta":plan.delta if sigma else None,
                     "epsilon_max":max(eps.values()) if sigma else None,**eps})
        curves.extend({**group,**r} for r in history)
        endpoints.extend({**group,"scope":label,**r} for label,r in (("selected",best),("final",history[-1])))
        costs.append({**group,**timing})
        for row in budget:
            for index,c in enumerate(row["clients"],1):
                ledgers.append({**group,"round":row["round"],"client":index,"delta":plan.delta if sigma else None,**c})
    historical_rows=[{"id":name,"model":model,"public_seed":seed,**r}
                     for (model,seed),(name,history,_) in historical.items() for r in history]
    if (len(runs),len(curves),len(endpoints),len(ledgers),len(historical_rows))!=(36,756,72,3600,189):
        raise ValueError("Consolidated experiment cardinality mismatch")
    paired=pairing(rows,histories,selected,historical)
    endpoint_summary=statistics_rows(endpoints,("model","sigma","scope"),METRICS+COUNTS)
    trajectory_summary=statistics_rows(curves,("model","sigma","round"),METRICS+COUNTS)
    paired_summary=statistics_rows(paired,("comparison","model","sigma","reference_sigma","scope","round"),METRICS+COUNTS)
    cost_summary=statistics_rows(costs,("model","sigma"),tuple(sorted(
        set(costs[0])-{"id","model","public_seed","sigma"})))
    privacy_metrics=("epsilon_max",*(f"epsilon_client_{i}" for i in range(1,6)))
    privacy_summary=statistics_rows(runs,("model","sigma"),privacy_metrics)
    destination.mkdir(mode=0o700,exist_ok=False)
    for name,data in (("runs",runs),("curves",curves),("endpoints",endpoints),("rdp-by-client",ledgers),
                      ("historical-curves",historical_rows),("costs",costs),("paired",paired),
                      ("endpoint-summary",endpoint_summary),("trajectory-summary",trajectory_summary),
                      ("paired-summary",paired_summary),("cost-summary",cost_summary),
                      ("privacy-summary",privacy_summary)):
        export_csv(destination/f"{name}.csv",data)
    report_file(destination/"report.md",runs,endpoint_summary,paired_summary,cost_summary,inventory)
    from src.evaluation.plot_privacy_matrix import figures
    figures(destination,runs,endpoint_summary,trajectory_summary,paired_summary,cost_summary,ledgers)
    artifacts={p.relative_to(destination).as_posix():digest(p)
               for p in sorted(destination.rglob("*")) if p.is_file()}
    write_json(destination/"manifest.json",{"status":"completed","scope":"owner_only","audited_runs":36,
               "run_manifest_sha256":run_hashes,"artifacts_sha256":artifacts,
               "source_sha256":{n:digest(ROOT/n) for n in (
                   "src/evaluation/consolidate_privacy_matrix.py","src/evaluation/plot_privacy_matrix.py")}})
    if any(not p.is_file() or p.stat().st_mode&0o777!=0o600 or digest(p)!=h
           for n,h in artifacts.items() for p in (destination/n,)):
        raise ValueError("Consolidated artefact integrity or permissions failed")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root",type=Path,required=True)
    parser.add_argument("--pilots",type=Path,required=True)
    parser.add_argument("--matrix",type=Path,required=True)
    args=parser.parse_args()
    os.umask(0o077)
    torch.set_num_threads(1)
    try:
        consolidate(args.source_root.resolve(strict=True),args.pilots,args.matrix)
    except Exception:
        sys.exit("Restricted consolidation did not pass. Output remains local.")
    print("The 36-run matrix and the restricted consolidation passed verification.")


if __name__=="__main__":
    main()
