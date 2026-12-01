"""Protocol and arithmetic for the approved Phase 5D.2 cohorts."""
import hashlib
import json
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/phase_5d2_definitive.json"
COUNTS = {"gru": 3873, "lstm": 5153, "transformer": 9025}
METRICS = ("f1","precision","recall","fpr","accuracy","loss")
PAIRS = (("central","local"),("fedavg","local"),("fedavg","central"))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_bytes())

def write(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(data,out,indent=2,allow_nan=False)
        out.write("\n")

def protocol():
    c = read(CONFIG)
    fixed = {
        "status":"authorized-five-d-two","dataset":"v2c_internal","models":list(COUNTS),
        "seeds":[42,123,2026],"clients":5,"train_windows":15951,"train_ips":30,
        "validation_windows":5060,"validation_ips":7,"epochs":20,"batch_size":32,
        "optimizer":"Adam","learning_rate":.001,"loss":"BCEWithLogitsLoss",
        "gradient_max_norm":1,"threshold":.5,"threads":1,"device":"cpu",
        "pilot":[["gru",42,"local",0],["gru",42,"central",None]],
        "selection":"first_minimum_validation_bce_epochs_1_to_20",
    }
    if any(c[k] != v for k,v in fixed.items()) or c["inference"]!={
        "batches":[1,32],"repetitions":3,"warmup":10,"measured":100,"window":[5,6],
        "order_seed":52026,"input_seed":5026,
    }:
        raise ValueError("Definitive protocol differs from the authorized design")
    return c

def learning_plan(c):
    pilot = [tuple(row) for row in c["pilot"]]
    all_cases = [(m,s,"local",i) for m,s,i in product(c["models"],c["seeds"],range(c["clients"]))]
    all_cases += [(m,s,"central",None) for m,s in product(c["models"],c["seeds"])]
    return [dict(model=m,seed=s,arm=a,client=i) for m,s,a,i in pilot + [r for r in all_cases if r not in pilot]]

def inference_plan(c):
    p = c["inference"]
    cases = list(product(c["models"],p["batches"],range(1,p["repetitions"]+1)))
    Random(p["order_seed"]).shuffle(cases)
    return [dict(model=m,batch=b,repetition=i) for m,b,i in cases]

def identifier(case):
    client = "" if case["client"] is None else f"-client{case['client']}"
    return f"{case['model']}-s{case['seed']}-{case['arm']}{client}"

def metrics(tn,fp,fn,tp,loss):
    parts = {
        "f1":(2*tp,2*tp+fp+fn),"precision":(tp,tp+fp),"recall":(tp,tp+fn),
        "fpr":(fp,fp+tn),"accuracy":(tp+tn,tn+fp+fn+tp),
    }
    return dict(loss=loss,tn=tn,fp=fp,fn=fn,tp=tp,denominators={
        **{n:d for n,(_,d) in parts.items()},"loss":tn+fp+fn+tp},
        **{n:v/d if d else None for n,(v,d) in parts.items()})

def selected(rows):
    return min((r for r in rows if r["round"]>0),key=lambda r:(r["loss"],r["round"]))

def describe(values):
    defined = [x for x in values if x is not None]
    return dict(n=len(defined),total=len(values),mean=mean(defined) if defined else None,
                sample_std=stdev(defined) if len(defined)>1 else None)

def difference(a,b):
    return a-b if a is not None and b is not None else None

def budget(n,batch,epochs):
    return dict(steps=((n+batch-1)//batch)*epochs, examples=n*epochs,
                residual=n%batch, exposures_per_window=epochs)

def runtime_metadata():
    import os
    import platform
    from importlib.metadata import version
    import psutil
    processor = platform.processor()
    if os.name=="nt":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            processor = winreg.QueryValueEx(key,"ProcessorNameString")[0].strip()
    return dict(python=platform.python_version(),system=platform.system(),release=platform.release(),
                os_version=platform.version(),architecture=platform.machine(),cpu=processor,
                logical_cores=psutil.cpu_count(),physical_cores=psutil.cpu_count(logical=False),
                physical_ram_bytes=psutil.virtual_memory().total,
                packages={s:version(s) for s in ("torch","flwr","numpy","psutil")})

