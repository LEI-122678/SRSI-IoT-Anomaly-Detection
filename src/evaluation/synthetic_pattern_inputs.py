"""Artificial inputs and public, preregistered probe bank used only in Phase 3C."""

from itertools import product
import math

import torch

SIGNS = tuple(product((-1,1), repeat=3))


def basis():
    patterns = torch.zeros((3,5,6), dtype=torch.float64)
    patterns[0,:,0] = torch.tensor([1,1,-1,1,-1],dtype=torch.float64)
    patterns[1,:,1] = torch.tensor([1,-1,1,-1,1],dtype=torch.float64)
    patterns[2,:,2] = torch.tensor([1,-1,-1,1,1],dtype=torch.float64)
    return patterns / math.sqrt(5)


def stream(seed, role):
    return torch.Generator().manual_seed(4*seed+role)


def split(config, seed, *, training):
    size = config["slots"] if training else config["holdout"]
    g = stream(seed, 0 if training else 1)
    if training:
        agree = int(size * config["training_agreement"] / 4)
        counts = [agree if f==s else size//4-agree for f,s,_ in SIGNS]
    else:
        counts = [size//8]*8
    signs = torch.tensor(SIGNS, dtype=torch.float32).repeat_interleave(torch.tensor(counts),dim=0)
    signs = signs[torch.randperm(size,generator=g)]
    # Only the first two artificial axes are present in train and validation.
    signal = torch.einsum("ni,ijk->njk",signs[:,:2],basis()[:2].float())
    x = config["signal_amplitude"] * signal + config["noise_std"] * torch.randn(
        (size,5,6),generator=g)
    return x, (signs[:,0]+1)/2, signs


def public_probes(config, seed):
    """The third axis is a negative control absent from the supervised signal."""
    contexts = config["noise_std"] * torch.randn(
        (config["probe_contexts"],5,6),generator=stream(seed,2))
    directions = torch.einsum("ni,ijk->njk",torch.tensor(SIGNS,dtype=torch.float32),basis().float())
    return contexts.unsqueeze(0) + config["signal_amplitude"] * directions.unsqueeze(1)
