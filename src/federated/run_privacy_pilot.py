"""Independent single-process Phase 3A.2a federated pilot."""

import argparse
from dataclasses import dataclass
import csv
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO, StringIO
import json
import math
import os
from pathlib import Path
import platform
from time import perf_counter

from flwr.app import ArrayRecord
from flwr.serverapp.strategy.strategy_utils import aggregate_arrayrecords
import numpy as np
from opacus.accountants import RDPAccountant
import psutil
import torch
import torchcsprng
from torch.nn import functional as F

from src.evaluation.private_output import validate_private_directory
from src.federated.contribution_validation import (
    WEIGHT_KEY, Contribution, RoundContract, TensorSpec, tensor_issues, validate_contribution,
)
from src.federated.privacy_pilot_client import PilotClient
from src.federated.robust_aggregation import serialize_fedavg
from src.federated.telemetry import array_payload_bytes
from src.models.factory import MODEL_NAMES, initialize_model, state_hash
from src.models.privacy_variants import prepare_privacy_model

ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path("configs/phase_3a2a_pilot.json")
BASE = Path("data/processed/ton_iot_v2/ip_generalization")
REFERENCE = Path("results/security/baseline-matrix-v1/baseline_manifest.json")
INTERNAL = BASE / "internal_validation"
PARTITIONS = BASE / "federated_internal"
RESERVED = {"192.168.1.30", "192.168.1.193", "192.168.1.195"}
RUNS_ROOT = Path("/var/tmp")
RUNTIME = "78c1bd0576ce4666be5f611cc1c6733b6c022ccd"


@dataclass(frozen=True)
class PilotPlan:
    model: str
    public_seed: int
    capacity: int
    expected_batch: int
    rounds: int
    steps_per_round: int
    noise_multiplier: float
    delta: float
    clipping_norm: float
    learning_rate: float
    client_weights: tuple[int, ...]

    def __post_init__(self):
        if (self.model not in MODEL_NAMES or type(self.public_seed) is not int
                or any(type(n) is not int or n <= 0 for n in
                       (self.capacity,self.expected_batch,self.rounds,self.steps_per_round,*self.client_weights))
                or self.capacity != self.steps_per_round * self.expected_batch
                or len(self.client_weights) != 5
                or not 0 < self.delta < 1 / self.capacity
                or any(not math.isfinite(n) or n <= 0
                       for n in (self.noise_multiplier,self.clipping_norm,self.learning_rate))):
            raise ValueError("Invalid fixed pilot plan")

    @property
    def public_sample_rate(self):
        return 1 / self.steps_per_round


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_plan():
    config = json.loads((ROOT / CONFIG).read_bytes())
    original = json.loads((ROOT / "configs/phase_3a_privacy.json").read_bytes())
    prior = original["proposed"]
    expected = (prior["fixed_client_capacity"],prior["expected_batch"],prior["rounds"],
                prior["steps_per_round"],original["noise_multipliers"][1],
                original["proposed_private_delta"],original["max_grad_norm"])
    actual = tuple(config[k] for k in ("capacity","expected_batch","rounds","steps_per_round",
                                      "noise_multiplier","delta","clipping_norm"))
    if (expected != actual or config["model"] != "gru" or config["public_seed"] != 42
            or config["torchcsprng_revision"] != RUNTIME
            or config["protocol"] != "phase-3a2a-federated-pilot-v1"):
        raise ValueError("Pilot differs from the predeclared protocol")
    kwargs = {key: config[key] for key in PilotPlan.__dataclass_fields__}
    kwargs["client_weights"] = tuple(kwargs["client_weights"])
    return config, PilotPlan(**kwargs)


def checked_bytes(root, name, checksum):
    file = root / name
    if file.resolve(strict=True) != file:
        raise ValueError("Input must be an allowlisted regular file")
    data = file.read_bytes()
    if sha256(data).hexdigest() != checksum:
        raise ValueError("Audited input did not match its checksum")
    return data


def prepare_slots(features, labels, indices, capacity):
    if len(indices) > capacity:
        raise ValueError("A client exceeds the declared universe")
    x = torch.zeros((capacity,5,6))
    y = torch.zeros(capacity)
    occupied = torch.zeros(capacity,dtype=torch.bool)
    x[:len(indices)] = torch.from_numpy(features[indices])
    y[:len(indices)] = torch.from_numpy(labels[indices]).float()
    occupied[:len(indices)] = True
    return x,y,occupied


def read_development(root, cfg, plan):
    # Only the ten audited internal files and a historical validation history can be read.
    root = root.resolve(strict=True)
    reference = json.loads(checked_bytes(root, REFERENCE, cfg["baseline_manifest_sha256"]))
    hashes = reference["data"]["hashes"]
    names = {INTERNAL/f"{kind}{ext}" for kind in ("internal_train","internal_validation")
             for ext in (".npz","_metadata.csv")}
    names |= {INTERNAL/"scaler.json"} | {PARTITIONS/f"client_{i}_indices.npy" for i in range(5)}
    if set(hashes) != {p.as_posix() for p in names}:
        raise ValueError("Unexpected audited development paths")
    data = {n:checked_bytes(root,n,hashes[n.as_posix()]) for n in names}
    def split(name,count,ip_count):
        with np.load(BytesIO(data[INTERNAL/f"{name}.npz"]),allow_pickle=False) as arrays:
            x,y = arrays["X"],arrays["y"]
        records = list(csv.DictReader(StringIO(data[INTERNAL/f"{name}_metadata.csv"].decode("utf-8-sig"))))
        ips = np.asarray([row["src_ip"] for row in records])
        if (x.shape!=(count,5,6) or x.dtype!=np.float32 or not np.isfinite(x).all()
                or y.shape!=(count,) or set(np.unique(y))!={0,1}
                or not np.array_equal(y,[int(row["label"]) for row in records])
                or len(set(ips))!=ip_count or set(ips)&RESERVED):
            raise ValueError("Development split violates the fixed protocol")
        return x,y,ips
    train,y,ips=split("internal_train",15951,30)
    validation,v_labels,v_ips=split("internal_validation",5060,7)
    if set(ips)&set(v_ips):
        raise ValueError("The internal splits are not disjoint")
    indices=tuple(np.load(BytesIO(data[PARTITIONS/f"client_{i}_indices.npy"]),allow_pickle=False) for i in range(5))
    if (any(i.ndim!=1 or i.dtype.kind not in "iu" for i in indices)
            or not np.array_equal(np.sort(np.concatenate(indices)),np.arange(len(y)))):
        raise ValueError("Indices do not cover the train split exactly once")
    groups=[set(ips[i]) for i in indices]
    if sum(map(len,groups))!=len(set(ips)):
        raise ValueError("Training IPs are not disjoint between clients")
    slots=tuple(prepare_slots(train,y,i,plan.capacity) for i in indices)
    run=cfg["baseline_run"]
    history=Path("results/security")/run/"validation_history.csv"
    baseline=list(csv.DictReader(StringIO(checked_bytes(
        root,history,reference["run_artifacts_sha256"][run]["validation_history.csv"]
    ).decode("utf-8-sig"))))
    return slots,(torch.from_numpy(validation),torch.from_numpy(v_labels).float()),baseline


def project_budget(sigmas, steps, q, delta):
    accountant=RDPAccountant()
    for sigma in sigmas:
        for _ in range(steps):
            accountant.step(noise_multiplier=sigma,sample_rate=q)
    epsilon,alpha=accountant.get_privacy_spent(delta=delta)
    return {"epsilon":float(epsilon),"optimal_alpha":float(alpha)}


@torch.inference_mode()
def evaluate(model, validation, round_id):
    x,y=validation
    model.eval()
    logits=torch.cat([model(b) for b in x.split(32)])
    loss=F.binary_cross_entropy_with_logits(logits,y).item()
    if not math.isfinite(loss) or not torch.isfinite(logits).all():
        raise ValueError("Invalid validation logits")
    predicted=logits.sigmoid()>=.5
    positive=y.bool()
    tp=int((predicted&positive).sum())
    tn=int((~predicted&~positive).sum())
    fp=int((predicted&~positive).sum())
    fn=int((~predicted&positive).sum())
    def ratio(a,b):
        return a/b if b else 0.
    return {"round":round_id,"loss":loss,"f1":ratio(2*tp,2*tp+fp+fn),"accuracy":(tp+tn)/len(y),
            "precision":ratio(tp,tp+fp),"recall":ratio(tp,tp+fn),"fpr":ratio(fp,tn+fp),
            "tp":tp,"tn":tn,"fp":fp,"fn":fn}


def write_json(path, data):
    temporary=path.with_suffix(".pending")
    with temporary.open("x",encoding="utf-8") as file:
        json.dump(data,file,indent=2,allow_nan=False)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    temporary.replace(path)
    descriptor=os.open(path.parent,os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def protected_root(path):
    if os.name != "posix" or not path.is_absolute():
        raise ValueError("Use an owner-only native Linux directory under /var/tmp")
    try:
        root = validate_private_directory(path.parent, ROOT)
    except ValueError as error:
        raise ValueError("Use an owner-only native Linux directory under /var/tmp") from error
    if not root.is_relative_to(RUNS_ROOT):
        raise ValueError("Use an owner-only native Linux directory under /var/tmp")


def archive_checkpoint(path, state, metrics, role):
    with path.open("xb") as file:
        torch.save({"state":state,"round":metrics["round"],"role":role,"sha256":state_hash(state)},file)
    return digest(path)


def run(plan, slots, validation, destination, *, private, scope, config=None, baseline=None):
    if scope not in {"synthetic","v2c_internal"} or len(slots)!=5:
        raise ValueError("Unexpected run scope or number of clients")
    if torchcsprng.git_version!=RUNTIME:
        raise RuntimeError("The audited secure extension must be loaded")
    if scope=="v2c_internal":
        protected_root(destination)
    destination.mkdir(mode=0o700,exist_ok=False)
    initial=initialize_model(plan.model,plan.public_seed)
    global_model=prepare_privacy_model(plan.model,initial)
    state={k:v.detach().clone() for k,v in global_model.state_dict().items()}
    initial_hash=state_hash(state)
    clients=[]
    history,budgets,telemetry=[],[],[]
    last_completed=server_updates=reserved=0
    started=perf_counter()
    process=psutil.Process()
    previous_threads=torch.get_num_threads()
    torch.set_num_threads(1)
    privacy="dp" if private else "non_private_control"
    write_json(destination/"status.json",{"status":"started","scope":scope,"mode":privacy,
               "server_updates_received":0,"external_disclosures":0,"reserved_steps_per_client":0})
    try:
        for index,data in enumerate(slots):
            clients.append(PilotClient(plan,index,data,initial,private))
        if len({id(client.engine.secure_rng) for client in clients})!=5:
            raise RuntimeError("Reused secure generators")
        declared=tuple((f"client-{i+1}",w) for i,w in enumerate(plan.client_weights))
        specs=tuple(TensorSpec(k,tuple(v.shape),v.dtype) for k,v in state.items())
        logical=sum(v.numel()*v.element_size() for v in state.values())
        start=perf_counter()
        history.append(evaluate(global_model,validation,0))
        initial_eval=perf_counter()-start
        best=None
        for current in range(1,plan.rounds+1):
            reserved=current*plan.steps_per_round if private else 0
            write_json(destination/"status.json",{"status":"running","scope":scope,"mode":privacy,
                       "completed_rounds":last_completed,"server_updates_received":server_updates,
                       "external_disclosures":0,"reserved_steps_per_client":reserved})
            contract=RoundContract(current,plan.model,declared,specs)
            contributions,rows=[],[]
            rss_start=process.memory_info().rss
            start=perf_counter()
            broadcast=ArrayRecord(state)
            broadcast_seconds=perf_counter()-start
            for client,(client_id,weight) in zip(clients,declared,strict=True):
                local,timing=client.train(current,broadcast.to_torch_state_dict())
                contributions.append(Contribution(client_id,current,plan.model,local,weight))
                rows.append(timing)
                server_updates+=1
                write_json(destination/"status.json",{"status":"running","scope":scope,"mode":privacy,
                           "completed_rounds":last_completed,"server_updates_received":server_updates,
                           "external_disclosures":0,"reserved_steps_per_client":reserved})
            start=perf_counter()
            seen=set()
            for entry in contributions:
                decision=validate_contribution(entry,contract,seen)
                if not decision.accepted:
                    raise RuntimeError("The fixed all-five aggregation cannot proceed")
                seen.add(decision.client_id)
            if len(seen)!=5:
                raise RuntimeError("Five conforming contributions are required")
            records=serialize_fedavg(contributions)
            up=sum(array_payload_bytes(record["arrays"]) for record in records)
            start_flower=perf_counter()
            combined=aggregate_arrayrecords(records,WEIGHT_KEY)
            flower_seconds=perf_counter()-start_flower
            state=combined.to_torch_state_dict()
            if tensor_issues(state,specs):
                raise RuntimeError("Invalid global aggregate")
            aggregation=perf_counter()-start
            global_model.load_state_dict(state,strict=True)
            start=perf_counter()
            history.append(evaluate(global_model,validation,current))
            assessment=perf_counter()-start
            if best is None or history[-1]["loss"]<best["loss"]:
                best=history[-1]
                best_state={k:v.detach().clone() for k,v in state.items()}
            budgets.append({"round":current,"clients":[c.budget() for c in clients]})
            telemetry.append({"round":current,"local_clients":rows,"aggregation":aggregation,
                              "flower_aggregation":flower_seconds,"evaluation":assessment,
                              "rss_before":rss_start,"rss_after":process.memory_info().rss,
                              "logical_bytes_per_direction":logical*5,
                              "encoded_broadcast_seconds":broadcast_seconds,
                              "flower_encoded_broadcast_bytes":array_payload_bytes(broadcast),
                              "flower_encoded_return_bytes":up,
                              "flower_encoded_aggregate_bytes":array_payload_bytes(combined)})
            write_json(destination/"history.json",history)
            write_json(destination/"budgets.json",budgets)
            write_json(destination/"telemetry.json",telemetry)
            last_completed=current
        if private:
            expected=project_budget([plan.noise_multiplier],reserved,plan.public_sample_rate,plan.delta)
            if any(not math.isclose(r["epsilon"],expected["epsilon"],rel_tol=1e-12)
                   for r in budgets[-1]["clients"]):
                raise RuntimeError("The realized budget differs from its fixed projection")
        selected_sha=archive_checkpoint(destination/"selected.pt",best_state,best,"min_bce")
        final_sha=archive_checkpoint(destination/"final.pt",state,history[-1],"final")
        if baseline is not None:
            write_json(destination/"historical_reference.json",baseline)
        manifest={"status":"completed","scope":scope,"mode":privacy,"model":plan.model,
                  "config":config,"rounds":last_completed,"local_sessions":server_updates,
                  "initial_state_sha256":initial_hash,"selected_round":best["round"],
                  "secure_sampling":True,"secure_noise":private,"external_disclosures":0,
                  "initial_evaluation_seconds":initial_eval,"elapsed_seconds":perf_counter()-started,
                  "environment":{"python":platform.python_version(),"kernel":platform.release(),
                                 "packages":{n:version(n) for n in ("torch","opacus","torchcsprng","flwr","numpy")}},
                  "source_sha256":{n:digest(ROOT/n) for n in (CONFIG.as_posix(),
                        "src/federated/run_privacy_pilot.py","src/federated/privacy_pilot_client.py",
                        "src/federated/record_privacy.py","src/models/privacy_variants.py")}}
        write_json(destination/"status.json",{"status":"completed","scope":scope,"mode":privacy,
                   "completed_rounds":last_completed,"server_updates_received":server_updates,
                   "external_disclosures":0,"reserved_steps_per_client":reserved})
        manifest["artifact_sha256"]={p.name:digest(p) for p in destination.iterdir()}
        if (manifest["artifact_sha256"]["selected.pt"]!=selected_sha
                or manifest["artifact_sha256"]["final.pt"]!=final_sha):
            raise RuntimeError("Checkpoint changed after writing")
        write_json(destination/"manifest.json",manifest)
        return manifest
    except Exception:
        write_json(destination/"status.json",{"status":"interrupted","scope":scope,"mode":privacy,
                   "completed_rounds":last_completed,"server_updates_received":server_updates,
                   "external_disclosures":0,"reserved_steps_per_client":reserved,
                   "internal_client_accounting":[c.budget() for c in clients]})
        raise RuntimeError("Pilot stopped. Internal status preserved where available.") from None
    finally:
        torch.set_num_threads(previous_threads)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--mode",choices=("control","dp"),required=True)
    args=parser.parse_args()
    os.umask(0o077)
    try:
        cfg,plan=read_plan()
        protected_root(args.output)
        slots,val,baseline=read_development(args.source_root,cfg,plan)
        run(plan,slots,val,args.output,private=args.mode=="dp",scope="v2c_internal",config=cfg,baseline=baseline)
    except Exception:
        parser.exit(1,"Pilot stopped. Inspect the restricted local status if available.\n")
    print("Pilot completed. Results retained in the restricted local directory.")


if __name__=="__main__":
    main()
