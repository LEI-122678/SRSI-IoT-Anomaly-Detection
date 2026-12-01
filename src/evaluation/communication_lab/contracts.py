"""Public architecture contracts and reproducible artificial contributions."""

from math import prod

import numpy as np

ARCHITECTURES = ("gru", "lstm", "transformer")
CLIENTS = tuple(f"client-{i}" for i in range(5))
WEIGHTS = (8, 12, 16, 20, 24)
PARAMETERS = dict(zip(ARCHITECTURES, (3873, 5153, 9025), strict=True))
DTYPE = np.dtype("<f4")


def definitions():
    """Only meta tensors are instantiated when inspecting model definitions."""
    import torch

    from src.models.factory import build_model

    contracts = {}
    with torch.device("meta"):
        for architecture in ARCHITECTURES:
            model = build_model(architecture)
            state = model.state_dict()
            params = sum(p.numel() for p in model.parameters())
            buffers = {name for name, _ in model.named_buffers()}
            entries = []
            for name, t in state.items():
                if t.dtype != torch.float32 or not t.is_meta:
                    raise ValueError("Unexpected representation in model definition")
                entries.append({"name": name, "shape": list(t.shape), "dtype": "f32",
                                "kind": "buffer" if name in buffers else "parameter"})
            if params != PARAMETERS[architecture]:
                raise ValueError("Historical parameter count differs from the declared contract")
            contracts[architecture] = {"parameters": params, "buffers": sorted(buffers),
                                       "tensors": entries, "logical_bytes": 4 * sum(prod(t["shape"]) for t in entries)}
    return contracts


def values(contract, seed, round_id, client):
    rng = np.random.default_rng(np.random.SeedSequence([seed, round_id, CLIENTS.index(client)]))
    return {entry["name"]: np.asarray(rng.integers(-16, 17, size=entry["shape"]), dtype=DTYPE) / np.float32(16)
            for entry in contract["tensors"]}


def reference(vectors):
    """Integer lattice oracle, independently of Flower and float summation order."""
    return {
        name: (sum((vector[name].astype(np.float64) * 16).astype(np.int64) * weight
                   for vector, weight in zip(vectors, WEIGHTS, strict=True))
               / (16 * sum(WEIGHTS))).astype(DTYPE)
        for name in vectors[0]
    }
