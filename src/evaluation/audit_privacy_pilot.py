"""Verify the two pilots locally and produce an owner-only comparative report."""

import argparse
import json
import math
import os
from pathlib import Path

import torch

from src.federated.run_privacy_pilot import (
    ROOT, digest, project_budget, protected_root, read_plan, write_json,
)
from src.models.factory import state_hash
from src.models.privacy_variants import prepare_privacy_model

METRICS = ("loss","f1","accuracy","precision","recall","fpr")
COUNTS = ("tn","fp","fn","tp")


def contents(path):
    if path.stat().st_mode & 0o777 != 0o600 or path.stat().st_uid != os.getuid() or path.is_symlink():
        raise ValueError("Invalid owner-only result file")
    return json.loads(path.read_bytes())


def metrics_valid(row):
    tn,fp,fn,tp=(row[k] for k in COUNTS)
    expected=(2*tp/(2*tp+fp+fn),(tp+tn)/5060,tp/(tp+fp) if tp+fp else 0.,tp/(tp+fn),fp/(tn+fp))
    return (tn+fp+fn+tp==5060 and min(tn,fp,fn,tp)>=0 and math.isfinite(row["loss"]) and row["loss"]>=0
            and all(math.isclose(row[k],v,abs_tol=1e-12) for k,v in zip(METRICS[1:],expected,strict=True)))


def audit(target, private, cfg, plan):
    protected_root(target)
    if target.stat().st_mode & 0o777 != 0o700 or target.is_symlink() or target.stat().st_uid != os.getuid():
        raise ValueError("Invalid owner-only pilot directory")
    manifest=contents(target/"manifest.json")
    mode="dp" if private else "non_private_control"
    if (manifest["status"]!="completed" or manifest["mode"]!=mode or manifest["config"]!=cfg
            or manifest["local_sessions"]!=100 or manifest["rounds"]!=20
            or manifest["external_disclosures"]!=0 or not manifest["secure_sampling"]
            or manifest["secure_noise"] is not private):
        raise ValueError("Manifest contradicts the registered pilot")
    if set(manifest["artifact_sha256"])|{"manifest.json"}!={p.name for p in target.iterdir()}:
        raise ValueError("Unregistered local artefact")
    for n,h in manifest["artifact_sha256"].items():
        file=target/n
        if file.stat().st_mode&0o777!=0o600 or file.is_symlink() or digest(file)!=h:
            raise ValueError("Invalid local artefact")
    if any(digest(ROOT/n)!=h for n,h in manifest["source_sha256"].items()):
        raise ValueError("Source provenance mismatch")
    history=contents(target/"history.json")
    budgets=contents(target/"budgets.json")
    telemetry=contents(target/"telemetry.json")
    if [r["round"] for r in history]!=list(range(21)) or not all(metrics_valid(r) for r in history):
        raise ValueError("Validation history is inconsistent")
    for name, rows in (("budgets",budgets),("telemetry",telemetry)):
        if [r["round"] for r in rows]!=list(range(1,21)):
            raise ValueError(f"{name} schedule is inconsistent")
    expected=project_budget([plan.noise_multiplier],2200,plan.public_sample_rate,plan.delta)
    previous=[0.]*5
    for row in budgets:
        if len(row["clients"])!=5:
            raise ValueError("Incorrect number of clients")
        for index,c in enumerate(row["clients"]):
            if c["optimization_steps"]!=row["round"]*110 or c["attempted_steps"]!=c["optimization_steps"]:
                raise ValueError("Incorrect number of optimized steps")
            if private:
                if c["accounted_steps"]!=c["optimization_steps"] or c["epsilon"]<=previous[index]:
                    raise ValueError("RDP ledger did not advance")
                previous[index]=c["epsilon"]
            elif c["accounted_steps"] is not None or c["epsilon"] is not None:
                raise ValueError("Control makes a privacy claim")
    if private and any(not math.isclose(x,expected["epsilon"],rel_tol=1e-12) for x in previous):
        raise ValueError("Final RDP budget differs from projection")
    selected=min(history[1:],key=lambda row:row["loss"])
    if manifest["selected_round"]!=selected["round"]:
        raise ValueError("Checkpoint selection differs from minimum post-initial BCE")
    for file,row,role in (("selected.pt",selected,"min_bce"),("final.pt",history[-1],"final")):
        checkpoint=torch.load(target/file,weights_only=True,map_location="cpu")
        if (set(checkpoint)!={"state","sha256","round","role"} or checkpoint["round"]!=row["round"]
                or checkpoint["role"]!=role or state_hash(checkpoint["state"])!=checkpoint["sha256"]
                or not all(torch.isfinite(v).all() for v in checkpoint["state"].values())):
            raise ValueError("Invalid checkpoint")
        prepare_privacy_model(plan.model).load_state_dict(checkpoint["state"],strict=True)
    costs={"wall_seconds":manifest["elapsed_seconds"],"validation_seconds":manifest["initial_evaluation_seconds"],
           "rss_peak_observed":0,"logical_bytes_per_direction":0,"encoded_tensor_bytes":0}
    for row in telemetry:
        if len(row["local_clients"])!=5:
            raise ValueError("Telemetry count diverged")
        costs["validation_seconds"]+=row["evaluation"]
        costs["rss_peak_observed"]=max(costs["rss_peak_observed"],row["rss_before"],row["rss_after"])
        costs["logical_bytes_per_direction"]+=row["logical_bytes_per_direction"]
        costs["encoded_tensor_bytes"]+=sum(row[k] for k in
            ("flower_encoded_broadcast_bytes","flower_encoded_return_bytes","flower_encoded_aggregate_bytes"))
        for k in ("aggregation","flower_aggregation","encoded_broadcast_seconds"):
            costs[k]=costs.get(k,0)+row[k]
        for client in row["local_clients"]:
            for name in ("local","per_example_gradients","clipping","noise","accounting"):
                costs[name]=costs.get(name,0)+client.get(name,0.)
    return manifest,history,selected,budgets,costs


def comparison(directory):
    cfg,plan=read_plan()
    control=audit(directory/"control",False,cfg,plan)
    private=audit(directory/"dp",True,cfg,plan)
    if control[0]["initial_state_sha256"]!=private[0]["initial_state_sha256"]:
        raise ValueError("Pilots did not start at the same state")
    historical=[{k:(int(v) if k in COUNTS or k=="round" else float(v)) for k,v in r.items()}
                for r in contents(directory/"control"/"historical_reference.json")]
    if [r["round"] for r in historical]!=list(range(21)) or not all(metrics_valid(r) for r in historical):
        raise ValueError("Historical reference is inconsistent")
    hist_selected=min(historical[1:],key=lambda r:r["loss"])
    def delta(a,b):
        return {k:a[k]-b[k] for k in METRICS+COUNTS}
    diffs=[{"round":a["round"],**delta(a,b)} for a,b in zip(private[1],control[1],strict=True)]
    estimates=8*control[4]["wall_seconds"]+26*private[4]["wall_seconds"]
    result={"scope":"owner_only","control":control[1],"dp":private[1],"historical":historical,
            "paired_trajectory_dp_minus_control":diffs,
            "paired_selected_dp_minus_control":delta(private[2],control[2]),
            "historical_context":{str(round_id):{"control_minus_historical":delta(control[1][round_id],historical[round_id]),
                "dp_minus_historical":delta(private[1][round_id],historical[round_id])} for round_id in (0,20)},
            "selected":{"control":control[2],"dp":private[2],"historical":hist_selected},
            "dp_ledger":private[3],
            "costs":{"control":control[4],"dp":private[4],"projected_remaining_34_seconds":estimates}}
    if any((directory/name).exists() for name in ("comparison.json","report.md")):
        raise FileExistsError("Local comparative report already exists")
    write_json(directory/"comparison.json",result)
    report=["# Fase 3A.2a · Relatório interno de investigação","",
            "Acesso restrito ao operador. Os resultados da validação e os custos são internos.",
            "", "## Comparação principal · ronda 20","",
            "| Execução | Ronda | BCE | F1 | Accuracy | Precision | Recall | FPR | TN | FP | FN | TP |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    def line(label,row):
        return "| "+" | ".join([label,str(row["round"]),*(f"{row[k]:.6f}" for k in METRICS),
                                   *(str(row[k]) for k in COUNTS)])+" |"
    for label,metric in (("FedAvg histórico",historical[-1]),("Controlo",control[1][-1]),("DP",private[1][-1])):
        report.append(line(label,metric))
    report.extend([line("Δ DP − controlo",diffs[-1]),"", "## Checkpoints selecionados por menor BCE","",
                   "| Execução | Ronda | BCE | F1 | Accuracy | Precision | Recall | FPR | TN | FP | FN | TP |",
                   "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])
    report.extend(line(a,b) for a,b in (("Referência",hist_selected),("Controlo",control[2]),("DP",private[2])))
    report.extend(["", "## Orçamento RDP", "",
                   "| Ronda | Passos por cliente | ε em cada cliente |","|---:|---:|---:|"])
    for row in private[3]:
        eps=[c["epsilon"] for c in row["clients"]]
        report.append(f"| {row['round']} | {row['clients'][0]['accounted_steps']} | "+
                      " / ".join(f"{e:.9f}" for e in eps)+" |")
    report.extend(["","## Custos locais WSL2","",
                   "| Medida | Controlo | DP |","|---|---:|---:|"])
    report.extend(f"| {k} | {control[4][k]:.6f} | {private[4][k]:.6f} |" for k in control[4])
    report.extend(["",f"Projeção simples para oito controlos e 26 candidatos adicionais: {estimates/3600:.3f} h.",
                   "A projeção usa GRU como referência e não mede as outras arquiteturas.",
                   "O volume medido refere-se aos tensores e à serialização em memória.",
                   "O relatório não contém estimativa de tráfego da rede.",
                   "A referência histórica difere principalmente no otimizador, na amostragem, na variante e no runtime.",
                   "As diferenças do piloto referem-se a uma seed experimental. Nenhuma superioridade é inferida.",
                   "O ficheiro comparison.json contém as trajetórias completas e as diferenças por ronda.",""])
    with (directory/"report.md").open("x",encoding="utf-8") as file:
        file.write("\n".join(report))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    try:
        comparison(args.directory)
    except Exception:
        parser.exit(1,"Restricted audit failed. No figures or model data reported.\n")
    print("Both pilot archives passed local checks. The comparative report remains under owner-only access.")


if __name__=="__main__":
    main()
