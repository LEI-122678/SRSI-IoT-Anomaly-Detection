"""Measure only aggregate responses to the fixed, known artificial probe axes."""

from time import perf_counter
import math

import torch
from torch.nn import functional as F

from src.evaluation.synthetic_pattern_inputs import SIGNS, basis, public_probes, split
from src.evaluation.synthetic_membership_privacy import theoretical_budget
from src.federated.privacy_pilot_client import PilotClient
from src.federated.run_privacy_pilot import PilotPlan
from src.models.factory import initialize_model
from src.models.privacy_variants import prepare_privacy_model


def distance(signature, reference):
    a=signature.flatten().double()
    b=reference.flatten().double()
    delta=a-b
    magnitude=float(a.norm()*b.norm())
    return {"mae":float(delta.abs().mean()),"mse":float(delta.square().mean()),
            "cosine":float((a@b)/magnitude) if magnitude else None}


def aggregate_signature(cell_means):
    """Use only the eight fixed cell averages. The basis is stipulated, never inferred."""
    means=torch.as_tensor(cell_means,dtype=torch.float64)
    if means.shape!=(8,) or not torch.isfinite(means).all():
        raise ValueError("Expected eight finite means for the predefined synthetic cells")
    design=torch.tensor(SIGNS,dtype=torch.float64)
    effects=design.T @ means / len(SIGNS)
    coefficients=effects.tolist()
    norm=effects.norm()
    axes=basis()
    signature=torch.einsum("i,ijk->jk",effects,axes)
    if norm:
        signature=signature/norm
    measure=distance(signature,axes[0])
    return {"class_contrast":coefficients[0],"correlated_axis_contrast":coefficients[1],
            "unused_axis_contrast":coefficients[2],
            "correlated_axis_share":float(effects[1].abs()/norm) if norm else None,
            "unused_axis_share":float(effects[2].abs()/norm) if norm else None,**measure}


def references(config):
    axes=basis()
    signs=torch.tensor(SIGNS,dtype=torch.float64)
    return {"basis":axes.tolist(),"cell_signs":[list(x) for x in SIGNS],
            "model_independent":{"target":distance(axes[0],axes[0]),
                                 "orthogonal":distance(axes[1],axes[0]),
                                 "zero":distance(torch.zeros_like(axes[0]),axes[0])},
            "linear_target_probe":aggregate_signature(config["signal_amplitude"]*signs[:,0]),
            "linear_orthogonal_probe":aggregate_signature(config["signal_amplitude"]*signs[:,1]),
            "constant_probe":aggregate_signature(torch.ones(8,dtype=torch.float64))}


@torch.inference_mode()
def evaluate(model, holdout, probes):
    model.eval()
    x,y,_=holdout
    logits=model(x)
    loss=float(F.binary_cross_entropy_with_logits(logits,y))
    accuracy=float((logits.ge(0)==y.bool()).float().mean())
    if not math.isfinite(loss):
        raise ValueError("Nonfinite synthetic validation loss")
    cell_means=model(probes.flatten(0,1)).reshape(8,-1).double().mean(dim=1)
    return {"validation_accuracy":accuracy,"validation_bce":loss,**aggregate_signature(cell_means)}


def train(config, seed, sigma, train_split):
    steps=config["slots"]//config["expected_batch"]
    plan=PilotPlan(config["model"],seed,config["slots"],config["expected_batch"],config["rounds"],
                  steps,sigma or 1.2,config["delta"],config["clipping"],config["learning_rate"],(1,)*5)
    original=initialize_model(config["model"],seed)
    model=prepare_privacy_model(config["model"],original)
    state={k:v.detach().clone() for k,v in model.state_dict().items()}
    x,y,_=train_split
    client=PilotClient(plan,0,(x,y,torch.ones(plan.capacity,dtype=torch.bool)),original,sigma>0)
    for round_id in range(1,plan.rounds+1):
        state,_=client.train(round_id,state)
    budget=client.budget()
    expected=plan.steps_per_round*plan.rounds
    if budget["optimization_steps"]!=expected or not all(torch.isfinite(t).all() for t in state.values()):
        raise RuntimeError("The fixed synthetic schedule or tensor contract was violated")
    if sigma:
        if budget["accounted_steps"]!=expected or not math.isclose(
                budget["epsilon"],theoretical_budget(plan),rel_tol=1e-12):
            raise RuntimeError("The account differs from the predeclared synthetic schedule")
    elif budget["accounted_steps"] is not None or budget["epsilon"] is not None:
        raise RuntimeError("The control must not have a privacy budget")
    model.load_state_dict(state,strict=True)
    return model, {"steps":expected,"accounted_steps":budget["accounted_steps"],
                   "epsilon":budget["epsilon"],"delta":plan.delta if sigma else None}


def experiment(config, seed, sigma):
    if seed not in config["seeds"] or sigma not in config["sigma"]:
        raise ValueError("Unregistered synthetic factors")
    model,budget=train(config,seed,sigma,split(config,seed,training=True))
    summary=evaluate(model,split(config,seed,training=False),public_probes(config,seed))
    return {"public_seed":seed,"sigma":sigma,**budget,**summary}
