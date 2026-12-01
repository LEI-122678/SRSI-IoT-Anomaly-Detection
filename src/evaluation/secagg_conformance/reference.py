"""Public synthetic contracts and an independent weighted numerical oracle."""

from hashlib import sha256
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT/"configs/phase_4b1_secagg.json"
CONTRACTS = ROOT/"results/security/communication-phase-4a2r2-wsl-v1/contracts.json"
NODES = tuple(range(1,6))
NUMERICAL_FIELDS = {
    "shares":5,"threshold":3,"max_weight":32,"clipping_range":1,
    "quantization_range":65536,"modulus_range":4294967296,"timeout_seconds":12,
}
PARAMETERS = {"gru":3873,"lstm":5153,"transformer":9025}


def plan():
    plan_ = json.loads(CONFIG.read_bytes())
    if (plan_["flower"],plan_["weights"],plan_["seed"]) != ("1.44.0",[8,12,16,20,24],4813):
        raise ValueError("The fixed synthetic design changed")
    if any(plan_[key]!=value for key,value in NUMERICAL_FIELDS.items()):
        raise ValueError("The fixed numerical parameters changed")
    distinct = {c["id"] for c in plan_["cases"]}
    if len(distinct)!=11 or len(plan_["cases"])!=11:
        raise ValueError("Invalid case schedule")
    return plan_


def contracts():
    stored = json.loads(CONTRACTS.read_bytes())
    from src.evaluation.communication_lab.contracts import definitions
    definitions_ = definitions()
    for name in PARAMETERS:
        actual = definitions_[name]
        if (actual["parameters"]!=PARAMETERS[name] or actual["buffers"] or
                actual["tensors"]!=stored[name]["tensors"] or actual["logical_bytes"]!=stored[name]["logical_bytes"]):
            raise ValueError("The architecture contract changed")
    return {"small":{"parameters":6,"tensors":[{"name":"coordinates","shape":[6],"dtype":"f32","kind":"parameter"}]},
            **definitions_}


def synthetic(tensors,seed,node,profile,ratio):
    if profile in {"limits","clipping"}:
        edge = 1-2**-18 if profile=="limits" else 1.125
        base = np.array([edge,-edge,1.,-1.,.25,-.125],dtype=np.float64)
        return [np.asarray(np.roll(base,node)/ratio,dtype=np.float32)]
    if profile!="ordinary":
        raise ValueError("Unknown synthetic profile")
    rng = np.random.default_rng(np.random.SeedSequence([seed,node]))
    return [rng.uniform(-1,1,size=tuple(t["shape"])).astype(np.float32) for t in tensors]


def oracle(tensors,p,case):
    uploaded = [i for i in NODES if case["stage"]!="collect_masked_vectors" or i not in case["drop"]]
    survivor = [i for i in uploaded if case["stage"]!="unmask" or i not in case["drop"]]
    weights = [p["weights"][i-1] for i in uploaded]
    limit, q, max_weight = [p[k] for k in ("clipping_range","quantization_range","max_weight")]
    ratios = [w/max_weight for w in weights]
    if any(round(r*q)/q!=r for r in ratios):
        raise ValueError("Oracular weights are not exact on the quantization grid")
    samples = [synthetic(tensors,p["seed"],i,case["profile"],ratio)
               for i,ratio in zip(uploaded,ratios,strict=True)]
    raw, weighted, clipped = [],[],[]
    clipped_coordinates = 0
    for vectors in zip(*samples,strict=True):
        raw.append(sum(x.astype(np.float64) for x in vectors))
        weighted.append(sum(x.astype(np.float64)*w for x,w in zip(vectors,weights,strict=True)))
        pre = [x.astype(np.float64)*r for x,r in zip(vectors,ratios,strict=True)]
        clipped_coordinates += sum(int(np.count_nonzero(np.abs(a)>limit+1e-7)) for a in pre)
        clipped.append(sum(np.clip(a,-limit,limit) for a in pre)/sum(ratios))
    ideal = [x/sum(weights) for x in weighted]
    uniform = [x/len(uploaded) for x in raw]
    # At most one quantum per uploaded weighted coordinate. Allow bounded
    # float32 rounding in scaling and shifting in the official client.
    tolerance = float(len(uploaded)*(2*limit/q + 4*np.finfo(np.float32).eps*limit)/sum(ratios)+1e-12)
    projection = {
        "uploaded_ids":uploaded,"unmask_survivor_ids":survivor,"weight_sum":sum(weights),
        "raw_sum_l2":norm(raw),"weighted_sum_l2":norm(weighted),"weighted_mean_l2":norm(ideal),
        "weighted_vs_uniform_max_abs":max_error(ideal,uniform),
        "clipping_max_abs_bias":max_error(ideal,clipped),"clipped_coordinates":clipped_coordinates,
        "rounding_tolerance":tolerance,
        "ideal_reference_sha256":sha256(b"".join(a.astype("<f8").tobytes() for a in ideal)).hexdigest(),
    }
    if case["model"]=="small":
        projection["small_public_reference"] = {"unweighted_sum":raw[0].tolist(),
            "weighted_sum":weighted[0].tolist(),"weighted_mean":ideal[0].tolist(),"after_clipping":clipped[0].tolist()}
    return projection, ideal, clipped


def norm(arrays):
    return float(np.sqrt(sum(np.square(a).sum() for a in arrays)))


def max_error(first,second):
    return max(float(np.max(np.abs(a-b))) for a,b in zip(first,second,strict=True))


def error_metrics(actual,reference):
    diff = np.concatenate([(a-b).ravel() for a,b in zip(actual,reference,strict=True)])
    return {"max_abs":float(np.abs(diff).max()),"mae":float(np.abs(diff).mean()),
            "rmse":float(np.sqrt(np.square(diff).mean()))}
