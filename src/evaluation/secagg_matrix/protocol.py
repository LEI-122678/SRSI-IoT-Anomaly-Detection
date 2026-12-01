"""Frozen experimental design and matched contributor sets."""

from copy import deepcopy
from random import Random

from src.evaluation.secagg_conformance import reference
from src.evaluation.secagg_conformance.runner import digest

ROOT = reference.ROOT
CONFIG = ROOT/"configs/phase_4b2_secagg_matrix.json"
MODELS = ("gru","lstm","transformer")
METHODS = ("fedavg","secaggplus")
SCENARIOS = ("D0","D1","D2")
AVAILABILITY = {
    "D0":{"stage":"none","drop":[]},
    "D1":{"stage":"collect_masked_vectors","drop":[4,5]},
    "D2":{"stage":"unmask","drop":[4,5]},
}
RSS_INTERVAL = .01


def plan():
    import json
    p = json.loads(CONFIG.read_bytes())
    original = reference.plan()
    assert p["protocol"] == "phase-4b2-secagg-matrix-v1"
    assert (p["flower"],p["models"],p["methods"],p["seeds"],p["order_seed"]) == (
        "1.44.0",list(MODELS),list(METHODS),[42,123,2026],6029)
    assert p["availability"]==AVAILABILITY and p["threads"]==1 and p["rss_sample_seconds"]==RSS_INTERVAL
    assert p["numeric"]=={k:original[k] for k in (*reference.NUMERICAL_FIELDS,"weights")}
    assert p["pilot"]=={"architecture":"gru","seed":3079}
    assert p["complement"]=={"seed":3907,"refusal_unavailable":[3,4,5],"clipping_profile":"clipping"}
    return p


def cases(p, stage):
    def row(method, model, scenario, seed, rep):
        return {"method":method,"model":model,"scenario":scenario,"seed":seed,"repetition":rep,
                "profile":"ordinary","accepted":True,**deepcopy(p["availability"][scenario])}
    if stage=="pilot":
        return [row(m,p["pilot"]["architecture"],s,p["pilot"]["seed"],1) for s in SCENARIOS for m in METHODS]
    if stage=="matrix":
        rng = Random(p["order_seed"])
        result = []
        for rep,seed in enumerate(p["seeds"],1):
            block = [row(m,a,s,seed,rep) for a in MODELS for s in SCENARIOS for m in METHODS]
            rng.shuffle(block)
            result.extend(block)
        return result
    if stage=="complement":
        c = p["complement"]
        return [
            {**row("secaggplus","small","D1",c["seed"],1),"scenario":"refuse_upload","drop":c["refusal_unavailable"],"accepted":False},
            {**row("secaggplus","small","D2",c["seed"],1),"scenario":"refuse_final","drop":c["refusal_unavailable"],"accepted":False},
            {**row("fedavg","small","D0",c["seed"],1),"scenario":"clipping","profile":c["clipping_profile"]},
            {**row("secaggplus","small","D0",c["seed"],1),"scenario":"clipping","profile":c["clipping_profile"]},
        ]
    raise ValueError("Unknown stage")


def case_id(index, c):
    return f"{index:02d}-{c['model']}-{c['scenario']}-{c['method']}-r{c['repetition']}"


def version_record():
    from importlib.metadata import version
    from src.evaluation.secagg_conformance.runner import runtime
    return {**runtime(),"pycryptodome":version("pycryptodome"),"psutil":version("psutil"),
            "matplotlib":version("matplotlib"),"protocol_sha256":digest(CONFIG)}
