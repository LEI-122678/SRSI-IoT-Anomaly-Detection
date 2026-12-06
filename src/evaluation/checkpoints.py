"""Load the tensor state expected by the legacy V2-B comparison scripts."""

from collections.abc import Mapping
from pathlib import Path
from pickle import UnpicklingError

import torch
from torch import nn


def load_model_checkpoint(path: Path, model: nn.Module) -> Mapping:
    """Load a tensor-only checkpoint on CPU and verify its state_dict matches ``model``."""
    if not path.is_file():
        raise FileNotFoundError(f"Checkpoint não encontrado: {path.name}")

    try:
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    except (OSError, RuntimeError, EOFError, ValueError, TypeError, UnpicklingError) as error:
        raise ValueError(f"Checkpoint inválido ou incompatível com carregamento seguro: {path.name}") from error
    if not isinstance(checkpoint, Mapping):
        raise ValueError("O checkpoint deve conter um mapeamento com model_state_dict")
    state = checkpoint.get("model_state_dict")
    if not isinstance(state, Mapping):
        raise ValueError("model_state_dict deve ser um mapeamento de parâmetros")

    expected = model.state_dict()
    if state.keys() != expected.keys():
        raise ValueError("Os nomes dos parâmetros do checkpoint não correspondem ao modelo")
    for name, reference in expected.items():
        value = state[name]
        if (type(value) not in {torch.Tensor, nn.Parameter}
                or value.shape != reference.shape or value.dtype != reference.dtype
                or value.layout != reference.layout or value.is_quantized != reference.is_quantized):
            raise ValueError(f"Tensor incompatível no parâmetro {name}")

    return checkpoint
