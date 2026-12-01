"""Aggregate-only membership exposure study on generated artificial data."""

from dataclasses import dataclass
import math
from time import perf_counter

import numpy as np
from opacus.accountants import RDPAccountant
import torch
from torch.nn import functional as F

from src.federated.privacy_pilot_client import PilotClient
from src.federated.run_privacy_pilot import PilotPlan
from src.models.factory import initialize_model
from src.models.privacy_variants import prepare_privacy_model


@dataclass(frozen=True)
class SyntheticSplit:
    train: tuple
    holdout: tuple
    train_positions: tuple
    holdout_positions: tuple


def generate(config, seed, regime):
    if regime not in config["regimes"]:
        raise ValueError("Unregistered synthetic regime")
    generator = torch.Generator().manual_seed(seed)
    n_train, n_hold = config["slots"], config["holdout"]
    features, labels, positions = [], [], []
    start = 0
    for size in (n_train,n_hold):
        data = torch.randn((size,5,6),generator=generator)
        y = torch.arange(size).remainder(2)[torch.randperm(size,generator=generator)].float()
        if regime == "signal":
            data[:,:,0] += (2*y-1)[:,None] * config["signal_shift"]
        features.append(data)
        labels.append(y)
        positions.append(tuple(range(start,start+size)))
        start+=size
    return SyntheticSplit((features[0],labels[0]),(features[1],labels[1]),*positions)


def metrics(logits, labels):
    losses=F.binary_cross_entropy_with_logits(logits,labels,reduction="none")
    if not torch.isfinite(losses).all():
        raise ValueError("Synthetic loss must be finite")
    return losses.detach().cpu().numpy(), float((logits.ge(0)==labels.bool()).float().mean())


def separation(left, right, edges, repetitions, private_null_seed):
    """Describe two anonymous groups. There is deliberately no per-example predictor."""
    hist_a=np.histogram(left,bins=[*edges,np.inf])[0]
    hist_b=np.histogram(right,bins=[*edges,np.inf])[0]
    n_a,n_b=len(left),len(right)
    if n_a!=n_b or n_a==0 or hist_a.sum()!=n_a or hist_b.sum()!=n_b:
        raise ValueError("Both nonempty groups must be covered by the fixed bins")
    tv=lambda a,b: np.abs(a/n_a-b/n_b).sum(axis=-1)/2
    pooled=hist_a+hist_b
    rng=np.random.default_rng(private_null_seed)
    splits=rng.multivariate_hypergeometric(pooled,n_a,size=repetitions)
    random_distances=tv(splits,pooled-splits)
    return {"loss_tv":float(tv(hist_a,hist_b)),
            "random_tv_mean":float(random_distances.mean()),
            "random_tv_q95":float(np.quantile(random_distances,.95)),
            "random_balanced_accuracy":.5}


def theoretical_budget(plan):
    accountant=RDPAccountant()
    for _ in range(plan.steps_per_round*plan.rounds):
        accountant.step(noise_multiplier=plan.noise_multiplier,sample_rate=plan.public_sample_rate)
    return float(accountant.get_epsilon(plan.delta))


def experiment(config, seed, regime, sigma, *, benchmark=False):
    if seed not in config["seeds"] or sigma not in config["sigma"]:
        raise ValueError("Unregistered synthetic factors")
    start=perf_counter()
    data=generate(config,seed,regime)
    n=config["slots"]
    rounds=1 if benchmark else config["rounds"]
    batch=config["expected_batch"]
    plan=PilotPlan(config["model"],seed,n,batch,rounds,n//batch,sigma or 1.2,
                  config["delta"],config["clipping"],config["learning_rate"],(1,)*5)
    old=initialize_model(config["model"],seed)
    model=prepare_privacy_model(config["model"],old)
    initial={k:v.detach().clone() for k,v in model.state_dict().items()}
    slots=(*data.train,torch.ones(n,dtype=torch.bool))
    session=PilotClient(plan,0,slots,old,sigma>0)
    state=initial
    for round_id in range(1,rounds+1):
        state,_=session.train(round_id,state)
    budget=session.budget()
    expected=plan.steps_per_round*rounds
    if budget["optimization_steps"]!=expected or not all(torch.isfinite(t).all() for t in state.values()):
        raise RuntimeError("Synthetic session failed the optimization or finitude check")
    epsilon=budget["epsilon"]
    if sigma:
        if budget["accounted_steps"]!=expected or not math.isclose(epsilon,theoretical_budget(plan),rel_tol=1e-12):
            raise RuntimeError("The synthetic accountant did not match the fixed schedule")
    elif budget["accounted_steps"] is not None or epsilon is not None:
        raise RuntimeError("The non-private control cannot claim an epsilon")
    model.load_state_dict(state,strict=True)
    model.eval()
    with torch.inference_mode():
        train_loss,train_accuracy=metrics(model(data.train[0]),data.train[1])
        valid_loss,valid_accuracy=metrics(model(data.holdout[0]),data.holdout[1])
    summary=separation(train_loss,valid_loss,config["loss_bins"],config["null_replicates"],seed+1709)
    return {"public_seed":seed,"regime":regime,"sigma":sigma,"steps":expected,
            "accounted_steps":budget["accounted_steps"],"epsilon":epsilon,
            "delta":plan.delta if sigma else None,"secure_sampling":True,"secure_noise":bool(sigma),
            "train_accuracy":train_accuracy,"validation_accuracy":valid_accuracy,
            "accuracy_gap":train_accuracy-valid_accuracy,
            "train_bce":float(train_loss.mean()),"validation_bce":float(valid_loss.mean()),
            "bce_gap":float(valid_loss.mean()-train_loss.mean()),**summary,
            "elapsed_seconds":perf_counter()-start}
