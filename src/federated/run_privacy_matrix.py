"""Execute the fixed matrix once, with a durable composition inventory."""

import argparse
from dataclasses import replace
import fcntl
import gc
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import sys

import torch
import torchcsprng
from opacus.accountants import RDPAccountant

from src.evaluation.audit_privacy_pilot import audit
from src.federated.run_privacy_pilot import (
    ROOT, RUNTIME, digest, evaluate, project_budget, protected_root, read_development, read_plan, run, write_json,
)
from src.federated.record_privacy import privacy_engine
from src.models.privacy_variants import prepare_privacy_model

MATRIX_CONFIG = Path("configs/phase_3a2b_matrix.json")
STATUS = "composition-inventory.json"


def key(model, seed, sigma):
    regime = "control" if sigma == 0 else "dp-" + f"{sigma:.1f}".replace(".", "p")
    return f"{model}-s{seed}-{regime}"


def planned_entries(config):
    if (config["protocol"] != "phase-3a2b-privacy-utility-v1"
            or config["architectures"] != ["gru","lstm","transformer"]
            or config["public_seeds"] != [42,123,2026]
            or config["noise_multipliers"] != [0,0.8,1.2,2.0]
            or config["pilots"] != {"gru-s42-control":"control","gru-s42-dp-1p2":"dp"}
            or config["composition"] != {"epsilon_limit":19,"delta":1e-6,
                                         "expected_epsilon":18.671043936034874}
            or config["expected_per_execution"] != {"0.8":5.251063029821443,
                "1.2":2.183104126496019,"2.0":1.0625792410028385}):
        raise ValueError("The fixed matrix differs from the authorized protocol")
    rows = []
    for model in config["architectures"]:
        for seed in config["public_seeds"]:
            for sigma in config["noise_multipliers"]:
                name = key(model,seed,sigma)
                rows.append({"id":name,"model":model,"public_seed":seed,"sigma":sigma,
                             "pilot":config["pilots"].get(name)})
    return rows


def composition(rows, steps, q, delta, limit):
    dp = sorted(row["sigma"] for row in rows if row["sigma"] > 0)
    out = project_budget(dp,steps,q,delta) if dp else {"epsilon":0.0,"optimal_alpha":None}
    if not math.isfinite(out["epsilon"]) or out["epsilon"] > limit:
        raise ValueError("Composition exceeds the experimental ceiling")
    return {**out,"mechanisms":len(dp),"delta":delta}


def runtime_guard():
    engine=privacy_engine("privacy")
    expected={"torch":"2.15.0+cpu","opacus":"1.6.0","flwr":"1.44.0","torchcsprng":"0.3.0a0+78c1bd0"}
    if (torchcsprng.git_version!=RUNTIME or not engine.secure_mode or engine.secure_rng is None
            or any(version(name)!=pinned for name,pinned in expected.items())):
        raise RuntimeError("The audited secure runtime did not initialize")


def for_entry(cfg, plan, entry):
    if entry["pilot"]:
        return cfg,plan
    sigma=entry["sigma"] or cfg["noise_multiplier"]
    return {**cfg,"model":entry["model"],"public_seed":entry["public_seed"],"noise_multiplier":sigma,
            "matrix_protocol":"phase-3a2b-privacy-utility-v1","matrix_sigma":entry["sigma"]}, replace(
                plan,model=entry["model"],public_seed=entry["public_seed"],noise_multiplier=sigma)


def verify_checkpoint_predictions(target, plan, validation, history, selected):
    model=prepare_privacy_model(plan.model)
    for name,row in (("selected.pt",selected),("final.pt",history[-1])):
        archive=torch.load(target/name,map_location="cpu",weights_only=True)
        model.load_state_dict(archive["state"],strict=True)
        inferred=evaluate(model,validation,row["round"])
        if any(not math.isclose(value,row[field],abs_tol=1e-10,rel_tol=1e-9)
               for field,value in inferred.items()):
            raise ValueError("Checkpoint inference differs from its recorded evaluation")


def checked_run(target, entry, cfg, plan, validation):
    local_cfg,local_plan=for_entry(cfg,plan,entry)
    manifest,history,selected,budgets,costs=audit(target,entry["sigma"]>0,local_cfg,local_plan)
    verify_checkpoint_predictions(target,local_plan,validation,history,selected)
    if entry["sigma"] > 0:
        if manifest["secure_noise"] is not True:
            raise ValueError("Missing secure noise")
        for record in budgets:
            # One equal public schedule per client. Verify every cumulative step count.
            if any(state["accounted_steps"] != record["round"]*plan.steps_per_round
                   for state in record["clients"]):
                raise ValueError("Local ledger diverged from the fixed calendar")
    return manifest,history,selected,budgets,costs


def mark(row, state, *, steps=None, outputs=0):
    return {"id":row["id"],"sigma":row["sigma"],"state":state,
            "fixed_dp_reservation_per_client":2200 if row["sigma"] else 0,
            "accounted_steps_per_client":steps,"server_updates":outputs,
            "externally_disclosed_outputs":0}


def administrative_review(status, records):
    complete=[r for r in records if r["state"]=="complete"]
    private=sum(r["sigma"]>0 for r in complete)
    return {"scope":"administrative_only","matrix_status":status,"completed_runs":len(complete),
            "completed_dp_runs":private,"completed_non_private_controls":len(complete)-private,
            "verified_rounds":20*len(complete),"verified_local_sessions":100*len(complete),
            "verified_optimizer_steps":11000*len(complete),"verified_dp_steps":11000*private,
            "verified_assessments":21*len(complete),"verified_local_checkpoints":2*len(complete),
            "unresolved_reservations":sum(r["state"] in {"interrupted","reserved"} for r in records),
            "externally_disclosed_outputs":sum(r["externally_disclosed_outputs"] for r in records)}


def pilot_directory(pilots, entry):
    return pilots/entry["pilot"]


def exclusive_directory(destination):
    protected_root(destination)
    destination.mkdir(mode=0o700,exist_ok=False)


def inventory(destination, config, rows, records):
    delta=config["composition"]["delta"]
    limit=config["composition"]["epsilon_limit"]
    completed=[x for x in records if x["state"]=="complete"]
    reserved=[x for x in records if x["state"] in {"complete","reserved","interrupted"}]
    kwargs={"steps":2200,"q":1/110,"delta":delta,"limit":limit}
    known=RDPAccountant()
    for row in sorted(reserved,key=lambda item:item["sigma"]):
        counts=row["accounted_steps_per_client"]
        if row["sigma"]>0 and counts:
            for _ in range(max(counts)):
                known.step(noise_multiplier=row["sigma"],sample_rate=1/110)
    result={"scope":"owner_only","global_limit":limit,"delta":delta,
            "planned":composition(rows,**kwargs),"executed":composition(completed,**kwargs),
            "known_including_interrupted":float(known.get_epsilon(delta)) if known.history else 0.0,
            "executed_and_unresolved_reservations":composition(reserved,**kwargs),
            "records":records,"historical_non_private_exposure_excluded":True}
    write_json(destination/STATUS,result)
    return result


def compare_init(manifest, state_by_pair, entry):
    pair=(entry["model"],entry["public_seed"])
    archived=manifest["initial_state_sha256"]
    if state_by_pair.setdefault(pair,archived)!=archived:
        raise ValueError("A pair started with different model states")


def inherited_projections(matrix, plan):
    prior=json.loads((ROOT/"configs/phase_3a_privacy.json").read_bytes())["proposed"]
    if (prior["architectures"]!=matrix["architectures"] or prior["non_private_seeds"]!=matrix["public_seeds"]
            or plan.rounds*plan.steps_per_round!=2200 or plan.learning_rate!=0.05
            or plan.client_weights!=(3413,3311,3076,3076,3075)):
        raise ValueError("Matrix configuration moved away from the pilot")
    for sigma,expected in matrix["expected_per_execution"].items():
        result=project_budget([float(sigma)],2200,plan.public_sample_rate,plan.delta)
        if not math.isclose(result["epsilon"],expected,rel_tol=1e-12):
            raise ValueError("Individual projection differs from the authorized plan")


def execute(source, pilots, destination):
    cfg,plan=read_plan()
    matrix=json.loads((ROOT/MATRIX_CONFIG).read_bytes())
    rows=planned_entries(matrix)
    inherited_projections(matrix,plan)
    projection=composition(rows,2200,1/110,plan.delta,matrix["composition"]["epsilon_limit"])
    if not math.isclose(projection["epsilon"],matrix["composition"]["expected_epsilon"],rel_tol=1e-12):
        raise ValueError("The official projection differs from the fixed plan")
    runtime_guard()
    _,validation,_=read_development(source,cfg,plan)
    states={}
    records=[]
    for entry in rows:
        if entry["pilot"]:
            result=checked_run(pilot_directory(pilots,entry),entry,cfg,plan,validation)
            compare_init(result[0],states,entry)
            records.append(mark(entry,"complete",steps=[2200]*5 if entry["sigma"] else None,outputs=100))
    exclusive_directory(destination)
    with (destination/"run.lock").open("x") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        manifest={"protocol":matrix["protocol"],"rows":rows,"expected_new":34,
                  "matrix_config_sha256":digest(ROOT/MATRIX_CONFIG),
                  "source_sha256":{n:digest(ROOT/n) for n in (
                      "src/federated/run_privacy_matrix.py","src/federated/run_privacy_pilot.py",
                      "src/federated/privacy_pilot_client.py","src/evaluation/audit_privacy_pilot.py",
                      "src/models/privacy_variants.py","src/federated/record_privacy.py")}}
        write_json(destination/"matrix-manifest.json",manifest)
        inventory(destination,matrix,rows,records)
        for entry in rows:
            if entry["pilot"]:
                continue
            target=destination/entry["id"]
            active=False
            try:
                if target.exists() or any(r["id"]==entry["id"] for r in records):
                    raise FileExistsError("Combination already exists")
                runtime_guard()
                if digest(ROOT/MATRIX_CONFIG)!=manifest["matrix_config_sha256"] or any(
                        digest(ROOT/n)!=h for n,h in manifest["source_sha256"].items()):
                    raise ValueError("Source changed during the matrix")
                slots,validation,baseline=read_development(source,cfg,plan)
                local_cfg,local_plan=for_entry(cfg,plan,entry)
                records.append(mark(entry,"reserved"))
                active=True
                inventory(destination,matrix,rows,records)
                gc.collect()
                run(local_plan,slots,validation,target,private=entry["sigma"]>0,
                    scope="v2c_internal",config=local_cfg,baseline=baseline if entry["model"]=="gru"
                    and entry["public_seed"]==42 else None)
                result=checked_run(target,entry,cfg,plan,validation)
                compare_init(result[0],states,entry)
                records[-1]=mark(entry,"complete",steps=[2200]*5 if entry["sigma"] else None,outputs=100)
                inventory(destination,matrix,rows,records)
                print(f"Audited {len(records)}/36.",flush=True)
            except (Exception,KeyboardInterrupt):
                if active:
                    status=json.loads((target/"status.json").read_bytes()) if (target/"status.json").is_file() else {}
                    clients=status.get("internal_client_accounting")
                    counts=[x["accounted_steps"] for x in clients] if clients else (
                        [status["reserved_steps_per_client"]]*5
                        if status.get("status")=="completed" and entry["sigma"] else None)
                    records[-1]=mark(entry,"interrupted",steps=counts,outputs=status.get("server_updates_received",0))
                    records[-1]["last_round_upper_bound_per_client"]=status.get("reserved_steps_per_client")
                    inventory(destination,matrix,rows,records)
                write_json(destination/"matrix-status.json",{"status":"blocked",
                           "completed":sum(x["state"]=="complete" for x in records)})
                raise RuntimeError("Matrix stopped. Restricted archive retained; automatic retry disabled.") from None
        write_json(destination/"matrix-status.json",{"status":"completed","completed":len(records)})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root",type=Path,required=True)
    parser.add_argument("--pilots",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    os.umask(0o077)
    torch.set_num_threads(1)
    try:
        execute(args.source_root,args.pilots,args.output)
    except (Exception,KeyboardInterrupt):
        sys.exit("Matrix stopped. Consult the private local inventory.")
    print("All 36 combinations passed local validation.")


if __name__=="__main__":
    main()
