"""Relational GNN encoder and pointer decoder. Dimensions are the training defaults."""

from __future__ import annotations

import math

import torch
from torch import nn

from app.techniques.scheduling.graph import EDGE_TYPES


class ModelSpec:
    """Default architecture. The API reports the spec actually used for a run."""

    numeric_dim = 12
    categorical_embed = 8
    hidden_dim = 64
    embed_dim = 32
    relations = len(EDGE_TYPES)
    context_scalars = 4
    # Critic-only. Zero keeps the original 68-input critic used by V1 and saved V2 checkpoints.
    critic_extra_features = 0
    critic_state_version = "original_68_input"


class MemoryGNN(nn.Module):
    """One relational message-passing layer over the four documented edge types."""

    def __init__(self, category_cardinalities: list[int], spec: ModelSpec | None = None) -> None:
        super().__init__()
        self.spec = spec or ModelSpec()
        self.category_cardinalities = list(category_cardinalities)
        self.numeric_proj = nn.Linear(self.spec.numeric_dim, self.spec.hidden_dim)
        self.embeddings = nn.ModuleList(
            [nn.Embedding(max(card, 1), self.spec.categorical_embed) for card in self.category_cardinalities]
        )
        fused = self.spec.hidden_dim + self.spec.categorical_embed * len(self.category_cardinalities)
        self.fuse = nn.Linear(fused, self.spec.hidden_dim)
        self.relations = nn.ModuleList(
            [nn.Linear(self.spec.hidden_dim, self.spec.hidden_dim, bias=False) for _ in range(self.spec.relations)]
        )
        self.output = nn.Linear(self.spec.hidden_dim, self.spec.embed_dim)

    def forward(
        self,
        numeric: torch.Tensor,
        categories: torch.Tensor,
        edge_index: torch.Tensor,
        edge_type: torch.Tensor,
    ) -> torch.Tensor:
        parts = [torch.relu(self.numeric_proj(numeric))]
        for column, embedding in enumerate(self.embeddings):
            parts.append(embedding(categories[:, column]))
        hidden = torch.relu(self.fuse(torch.cat(parts, dim=-1)))
        messages = torch.zeros_like(hidden)
        if edge_index.numel():
            source, target = edge_index[0], edge_index[1]
            for relation, layer in enumerate(self.relations):
                selected = edge_type == relation
                if not bool(selected.any()):
                    continue
                messages = messages.index_add(0, target[selected], layer(hidden[source[selected]]))
            degree = torch.zeros(hidden.size(0), device=hidden.device, dtype=hidden.dtype)
            degree = degree.index_add(0, target, torch.ones(target.size(0), device=hidden.device, dtype=hidden.dtype))
            hidden = torch.relu(hidden + messages / degree.clamp(min=1.0).unsqueeze(1))
        return self.output(hidden)


class PointerDecoder(nn.Module):
    """Scores every unscheduled memory and one close-session action."""

    def __init__(self, spec: ModelSpec | None = None) -> None:
        super().__init__()
        self.spec = spec or ModelSpec()
        self.context = nn.Linear(self.spec.embed_dim + self.spec.context_scalars, self.spec.embed_dim)
        self.close = nn.Parameter(torch.zeros(self.spec.embed_dim))
        nn.init.normal_(self.close, std=0.02)

    def logits(self, embeddings: torch.Tensor, context: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        query = torch.tanh(self.context(context))
        keys = torch.cat([embeddings, self.close.unsqueeze(0)], dim=0)
        scale = math.sqrt(self.spec.embed_dim)
        scores = keys @ query / scale
        return scores.masked_fill(~mask, -1e9)


def critic_base_width(spec: ModelSpec) -> int:
    return spec.embed_dim * 2 + spec.context_scalars


def critic_input_width(spec: ModelSpec) -> int:
    return critic_base_width(spec) + int(getattr(spec, "critic_extra_features", 0))


class Critic(nn.Module):
    def __init__(self, spec: ModelSpec | None = None) -> None:
        super().__init__()
        self.spec = spec or ModelSpec()
        width = critic_input_width(self.spec)
        self.net = nn.Sequential(nn.Linear(width, self.spec.hidden_dim), nn.Tanh(), nn.Linear(self.spec.hidden_dim, 1))

    def forward(
        self,
        remaining_mean: torch.Tensor,
        session_mean: torch.Tensor,
        scalars: torch.Tensor,
        schedule_features: torch.Tensor | None = None,
    ) -> torch.Tensor:
        extra = int(getattr(self.spec, "critic_extra_features", 0))
        parts = [remaining_mean, session_mean, scalars]
        if extra:
            if schedule_features is None:
                raise ValueError("The augmented critic requires the three schedule features.")
            parts.append(schedule_features)
        elif schedule_features is not None:
            raise ValueError("The original 68-input critic does not accept schedule features.")
        return self.net(torch.cat(parts, dim=-1)).squeeze(-1)


class SchedulingPolicy(nn.Module):
    def __init__(self, category_cardinalities: list[int], spec: ModelSpec | None = None) -> None:
        super().__init__()
        self.spec = spec or ModelSpec()
        self.encoder = MemoryGNN(category_cardinalities, self.spec)
        self.pointer = PointerDecoder(self.spec)
        self.critic = Critic(self.spec)

    def encode(self, numeric, categories, edge_index, edge_type) -> torch.Tensor:
        return self.encoder(numeric, categories, edge_index, edge_type)
