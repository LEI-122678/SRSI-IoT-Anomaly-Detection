"""Opacus-compatible experimental copies of the historical classifiers."""

from opacus.validators import ModuleValidator
import torch
from torch import nn
from torch.nn import functional as F

from src.models.factory import build_model


class PrivacyEncoderLayer(nn.Module):
    """Keep distinct batch and head axes through hook-visible attention."""

    def __init__(self, layer):
        super().__init__()
        attention = layer.self_attn
        self.q_proj = attention.qlinear
        self.k_proj = attention.klinear
        self.v_proj = attention.vlinear
        self.out_proj = attention.out_proj
        self.num_heads = attention.num_heads
        self.attention_dropout = attention.dropout.p
        self.linear1 = layer.linear1
        self.linear2 = layer.linear2
        self.dropout = layer.dropout
        self.dropout1 = layer.dropout1
        self.dropout2 = layer.dropout2
        self.norm1 = layer.norm1
        self.norm2 = layer.norm2
        self.activation = layer.activation

    def forward(self, x):
        batch, steps, width = x.shape
        heads = self.num_heads
        q, k, v = (project(x).reshape(batch, steps, heads, width // heads).transpose(1, 2)
                   for project in (self.q_proj, self.k_proj, self.v_proj))
        attended = F.scaled_dot_product_attention(
            q, k, v, dropout_p=self.attention_dropout if self.training else 0.0
        )
        attended = self.out_proj(attended.transpose(1, 2).reshape(batch, steps, width))
        x = self.norm1(x + self.dropout1(attended))
        hidden = self.linear2(self.dropout(self.activation(self.linear1(x))))
        return self.norm2(x + self.dropout2(hidden))


class PrivacyTransformer(nn.Module):
    """Keep the original computation with hook-visible positional embeddings."""

    def __init__(self, model):
        super().__init__()
        self.input_projection = model.input_projection
        self.position_embedding = nn.Embedding.from_pretrained(
            model.position_embedding.detach().squeeze(0).clone(), freeze=False
        )
        self.transformer = nn.Sequential(*(PrivacyEncoderLayer(layer) for layer in model.transformer.layers))
        self.classifier = model.classifier

    def forward(self, x):
        if x.size(1) > self.position_embedding.num_embeddings:
            raise ValueError("Sequence exceeds the position embedding")
        positions = torch.arange(x.size(1), device=x.device).expand(x.size(0), -1)
        x = self.input_projection(x) + self.position_embedding(positions)
        return self.classifier(self.transformer(x)[:, -1, :]).squeeze(-1)


def prepare_privacy_model(architecture, historical=None):
    """Validate a new experimental copy, keeping the input module untouched."""
    original = historical if historical is not None else build_model(architecture)
    model = ModuleValidator.fix(original).train()
    if architecture == "transformer":
        model = PrivacyTransformer(model)
    ModuleValidator.validate(model, strict=True)
    return model
