"""Train only the 54 authorized internal models; outputs must stay protected."""
import argparse
import csv
import json
from math import isclose, isfinite
import os
from pathlib import Path
from time import perf_counter
import traceback
from types import SimpleNamespace

import numpy as np
import psutil
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from src.evaluation import phase_5d2_design as d
from src.evaluation.private_output import validate_empty_private_output
from src.federated.experiment_data import load_development_data
from src.federated.local_training import seeded_local_randomness
from src.federated.run_experiment import evaluate
from src.models.factory import initialize_model, model_arguments, state_hash

HISTORY = d.ROOT / "results/security"
MATRIX = HISTORY / "baseline-matrix-v1"
SOURCE_FILES = (
    "configs/phase_5d2_definitive.json","src/evaluation/phase_5d2_design.py",
    "src/evaluation/phase_5d2_learning.py","src/federated/experiment_data.py",
    "src/federated/local_training.py","src/federated/run_experiment.py",
    "src/models/factory.py","src/models/gru.py","src/models/lstm.py","src/models/transformer.py",
)

def indices_for(data,case):
    if case["arm"]=="local":
        return data.partitions[case["client"]]
    if case["arm"]!="central":
        raise ValueError("Only authorized training arms")
    indices = np.sort(np.concatenate(data.partitions))
    if not np.array_equal(indices,np.arange(len(data.train.y))):
        raise ValueError("Partitions do not form the centralized union")
    return indices

def reconcile_data(data,manifest,c):
    info = manifest["data"]
    if (data.hashes!=info["hashes"] or data.source!=info["source"] or
            [len(data.train.y),len(set(data.train.ips)),len(data.validation.y),len(set(data.validation.ips))]
            != [c[k] for k in ("train_windows","train_ips","validation_windows","validation_ips")] or
            [len(p) for p in data.partitions]!=info["client_windows"]):
        raise ValueError("Development data does not match the baseline manifest")

def normalize(row):
    fields = {k:int(row[k]) for k in ("tn","fp","fn","tp")}
    return dict(round=int(row["round"]),**d.metrics(**fields,loss=float(row["loss"])))

def references(data,c,environment):
    source = d.read(MATRIX/"baseline_manifest.json")
    reconcile_data(data,source,c)
    checks = [(MATRIX,source["output_sha256"]),(d.ROOT,source["source"]["python_sha256"])]
    protocol_file = source["source"]["protocol_config"]
    checks.append((d.ROOT,{protocol_file["path"]:protocol_file["sha256"]}))
    checks += [(HISTORY/name,hashes) for name,hashes in source["run_artifacts_sha256"].items()]
    if any(d.digest(base/name)!=checksum for base,items in checks for name,checksum in items.items()):
        raise ValueError("Historical reference hashes differ")
    comparison = {}
    for run_id in source["run_ids"]:
        path = HISTORY/run_id
        run = d.read(path/"manifest.json")
        config = run["config"]
        model, seed = config["model"],config["seed"]
        args = {
            "dataset":c["dataset"],"num_clients":c["clients"],"rounds":c["epochs"],
            "local_epochs":1,"batch_size":c["batch_size"],"learning_rate":c["learning_rate"],
            "threshold":c["threshold"],"aggregation":"fedavg","backend":"flower_in_process",
            "device":"cpu","model_arguments":model_arguments(model),"train_optimizer":"Adam",
            "train_loss":"BCEWithLogitsLoss","gradient_max_norm":1,"torch_threads":1,
            "deterministic_algorithms":True,
        }
        if any(config[key]!=value for key,value in args.items()) or run["status"]!="completed":
            raise ValueError("Historical protocol differs")
        reconcile_data(data,run,c)
        if any(run["runtime"]["packages"][name]!=ver for name,ver in environment["packages"].items()):
            raise ValueError("Historical library version differs")
        if run["runtime"]["python"]!=environment["python"] or run["runtime"]["platform"]!=environment["system"]:
            raise ValueError("Historical interpreter or operating system differs")
        initial = state_hash(initialize_model(model,seed).state_dict())
        if initial!=run["initial_state_sha256"]:
            raise ValueError("Historical CPU initialization differs")
        with (path/"validation_history.csv").open(newline="",encoding="utf-8-sig") as file:
            recorded = list(csv.DictReader(file))
        rows = [normalize(row) for row in recorded]
        if [r["round"] for r in rows]!=list(range(21)):
            raise ValueError("Historical horizon differs")
        for raw,row in zip(recorded,rows,strict=True):
            if (row["denominators"]["loss"]!=c["validation_windows"] or
                    row["tp"]+row["fn"]!=int(np.count_nonzero(data.validation.y)) or
                    not isfinite(row["loss"]) or
                    any(not isclose(float(raw[k]),row[k] if row[k] is not None else 0,
                                    rel_tol=1e-10,abs_tol=1e-12) for k in d.METRICS)):
                raise ValueError("Historical metrics differ")
        report = d.read(path/"report.json")
        if (d.selected(rows)["round"]!=int(report["best"]["round"]) or
                rows[-1]["round"]!=int(report["last"]["round"])):
            raise ValueError("Historical selection differs")
        key = (model,seed)
        if key in comparison:
            raise ValueError("Repeated historical reference")
        comparison[key] = dict(run_id=run_id,history=rows,initial_sha256=initial,
                               runner_seconds=report["elapsed_seconds"])
    if set(comparison)!={(m,s) for m in c["models"] for s in c["seeds"]}:
        raise ValueError("Historical reference coverage differs")
    return comparison

def clone(model):
    return {name:t.detach().clone() for name,t in model.state_dict().items()}

def train_case(data,c,case,target,expected_initial):
    setup = perf_counter()
    model = initialize_model(case["model"],case["seed"])
    parameters = sum(p.numel() for p in model.parameters() if p.requires_grad)
    initial = state_hash(model.state_dict())
    if initial!=expected_initial or parameters!=d.COUNTS[case["model"]]:
        raise ValueError("Unexpected model initialization")
    indices = indices_for(data,case)
    dataset = TensorDataset(torch.from_numpy(data.train.x[indices]),
                           torch.as_tensor(data.train.y[indices],dtype=torch.float32))
    opt = torch.optim.Adam(model.parameters(),lr=c["learning_rate"])
    criterion = nn.BCEWithLogitsLoss()
    arguments = SimpleNamespace(batch_size=c["batch_size"],threshold=c["threshold"])
    load_seconds = perf_counter()-setup
    steps = exposures = 0
    history, best_state = [],None
    best_loss = float("inf")
    with (target/"epochs.jsonl").open("x",encoding="utf-8") as log:
        for epoch in range(c["epochs"]+1):
            trained = actual = epoch_steps = 0
            if epoch:
                client = c["clients"] if case["client"] is None else case["client"]
                seed = case["seed"]+100*epoch+client
                loader = DataLoader(dataset,batch_size=c["batch_size"],shuffle=True,
                                    generator=torch.Generator().manual_seed(seed))
                model.train()
                started = perf_counter()
                with seeded_local_randomness(seed):
                    for x,y in loader:
                        opt.zero_grad(set_to_none=True)
                        loss = criterion(model(x),y)
                        loss.backward()
                        nn.utils.clip_grad_norm_(model.parameters(),max_norm=c["gradient_max_norm"],
                                                 error_if_nonfinite=True)
                        opt.step()
                        epoch_steps += 1
                        actual += len(y)
                trained = perf_counter()-started
                if epoch_steps!=len(loader) or actual!=len(dataset):
                    raise ValueError("Epoch exposure count differs")
            steps += epoch_steps
            exposures += actual
            start_eval = perf_counter()
            values = normalize(evaluate(model,data.validation,arguments,epoch))
            values.update(train_seconds=trained,eval_seconds=perf_counter()-start_eval,
                          examples=actual,steps=epoch_steps)
            if values["denominators"]["loss"]!=c["validation_windows"]:
                raise ValueError("Validation denominator differs")
            history.append(values)
            if epoch and values["loss"] < best_loss:
                best_loss = values["loss"]
                best_state = clone(model)
            json.dump(values,log,allow_nan=False)
            log.write("\n")
            log.flush()
    budget = d.budget(len(dataset),c["batch_size"],c["epochs"])
    if (steps,exposures)!=(budget["steps"],budget["examples"]) or best_state is None:
        raise ValueError("Training budget differs")
    persistence = perf_counter()
    best = d.selected(history)
    for name,state,row in (("selected",best_state,best),("final",clone(model),history[-1])):
        file = target/(name+".pt")
        torch.save({"model_state_dict":state,"epoch":row["round"],"case":case},file)
        loaded = torch.load(file,map_location="cpu",weights_only=True)
        model.load_state_dict(loaded["model_state_dict"],strict=True)
        if state_hash(loaded["model_state_dict"])!=state_hash(state):
            raise ValueError("Persisted checkpoint differs")
    report = dict(case=case,history=history,selected=best["round"],initial_sha256=initial,
                  budget=budget,windows=len(dataset),positives=int(np.count_nonzero(data.train.y[indices])),
                  setup_seconds=load_seconds,persistence_seconds=perf_counter()-persistence)
    return report

def run(root):
    if os.name != "nt":
        raise ValueError("O protocolo histórico requer Windows")
    root = validate_empty_private_output(root, d.ROOT)
    reservation = root / ".phase-5d2-in-progress"
    # Exclusive creation prevents two valid callers from reusing the same directory.
    reservation.touch(exist_ok=False)
    c = d.protocol()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    environment = d.runtime_metadata()
    data = load_development_data(d.ROOT)
    fed = references(data,c,environment)
    cases = d.learning_plan(c)
    d.write(root/"pre-run.json",dict(environment=environment,cases=cases,
        sources={name:d.digest(d.ROOT/name) for name in SOURCE_FILES},data_hashes=data.hashes,
        reserved_ip_count_used=0))
    d.write(root/"references.json",[dict(model=m,seed=s,**row) for (m,s),row in fed.items()])
    for index,case in enumerate(cases,1):
        output = root/d.identifier(case)
        output.mkdir()
        load_before = psutil.cpu_percent(interval=.15)
        started = perf_counter()
        try:
            row = train_case(data,c,case,output,fed[(case["model"],case["seed"])]["initial_sha256"])
            row.update(elapsed_seconds=perf_counter()-started,background_cpu_before_percent=load_before,
                       background_cpu_after_percent=psutil.cpu_percent(interval=.15))
            d.write(output/"report.json",row)
        except Exception as error:
            (output/"failure.txt").write_text(traceback.format_exc(),encoding="utf-8")
            print(f"Suspensa execução {index}: {type(error).__name__}",flush=True)
            raise SystemExit(1) from None
        print(f"Aprendizagem autorizada: {index}/54" + (" (piloto válido)" if index<=2 else ""),flush=True)
    reconcile_data(load_development_data(d.ROOT),d.read(MATRIX/"baseline_manifest.json"),c)
    d.write(root/"complete.json",dict(local=45,central=9,reused_fedavg=9,pilots_included=2,reserved_ip_count_used=0))
    reservation.unlink()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-output",type=Path,required=True)
    run(parser.parse_args().private_output)

if __name__=="__main__":
    main()

