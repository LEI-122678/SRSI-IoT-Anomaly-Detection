"""Shared construction of the historical model architectures."""

from hashlib import sha256
import json

import torch

from src.models.gru import GRUClassifier
from src.models.lstm import LSTMClassifier
from src.models.transformer import TransformerClassifier


_CLASSIFIERS = {
    "gru": GRUClassifier,
    "lstm": LSTMClassifier,
    "transformer": TransformerClassifier,
}
_COMMON_ARGUMENTS = {
    "input_size": 6,
    "hidden_size": 32,
    "num_layers": 1,
    "dropout": 0.2,
}
MODEL_NAMES = tuple(_CLASSIFIERS)
WINDOW_STEPS = 5


def model_arguments(name):
    if name not in _CLASSIFIERS:
        raise ValueError(f"Unknown architecture: {name}")
    arguments = dict(_COMMON_ARGUMENTS)
    if name == "transformer":
        arguments.update(nhead=4, max_seq_len=WINDOW_STEPS)
    return arguments


def build_model(name):
    arguments = model_arguments(name)
    return _CLASSIFIERS[name](**arguments)


def initialize_model(name, seed):
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(seed)
        return build_model(name)


def state_hash(state):
    digest = sha256()
    for name, tensor in sorted(state.items()):
        header = json.dumps([name, str(tensor.dtype), list(tensor.shape)])
        digest.update(header.encode("utf-8") + b"\0")
        digest.update(tensor.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()
