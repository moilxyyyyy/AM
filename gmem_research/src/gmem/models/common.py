"""Local model resolution and a tiny writer used to test LoRA reload.

Training refuses a Hugging Face id. Weights must already be on disk.
"""

from __future__ import annotations

import math
from pathlib import Path

import torch
import torch.nn as nn

from gmem.types import TARGET_MODULES


class ModelPathError(FileNotFoundError):
    pass


def cuda_available() -> bool:
    return torch.cuda.is_available()


def resolve_device(require_gpu: bool = False) -> torch.device:
    if require_gpu and not cuda_available():
        raise ModelPathError("GPU requested but CUDA is not available")
    if cuda_available() and require_gpu:
        return torch.device("cuda")
    return torch.device("cpu")


def resolve_local_model(path: str | Path) -> Path:
    if not isinstance(path, (str, Path)) or not str(path):
        raise ModelPathError(f"refusing to download; missing local snapshot: {path}")
    local = Path(path)
    if not local.is_dir() or not (local / "config.json").is_file():
        raise ModelPathError(f"refusing to download; missing local snapshot: {path}")
    return local


class LoRALinear(nn.Module):
    def __init__(self, base: nn.Linear, rank: int, alpha: int, dropout: float):
        super().__init__()
        if rank < 1:
            raise ValueError("LoRA rank must be positive")
        self.base = base
        for parameter in self.base.parameters():
            parameter.requires_grad = False
        self.A = nn.Parameter(torch.zeros(rank, base.in_features))
        self.B = nn.Parameter(torch.zeros(base.out_features, rank))
        nn.init.kaiming_uniform_(self.A, a=math.sqrt(5))
        self.scale = alpha / rank
        self.dropout = nn.Dropout(dropout)

    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        update = self.dropout(inputs) @ self.A.transpose(0, 1) @ self.B.transpose(0, 1)
        return self.base(inputs) + update * self.scale


class TinyWriter(nn.Module):
    """Stand-in with the same projection names as the 7B writers."""

    def __init__(self, dim: int = 8):
        super().__init__()
        self.dim = dim
        for name in TARGET_MODULES:
            setattr(self, name, nn.Linear(dim, dim, bias=False))

    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        hidden = inputs
        for name in TARGET_MODULES:
            hidden = getattr(self, name)(hidden)
        return hidden


def apply_lora(model: TinyWriter, rank: int = 4, alpha: int = 8, dropout: float = 0.0) -> TinyWriter:
    for name in TARGET_MODULES:
        layer = getattr(model, name)
        setattr(model, name, LoRALinear(layer, rank, alpha, dropout))
    return model


def lora_state(model: TinyWriter) -> dict[str, torch.Tensor]:
    state = {}
    for name in TARGET_MODULES:
        layer = getattr(model, name)
        state[f"{name}.A"] = layer.A.detach().cpu().clone()
        state[f"{name}.B"] = layer.B.detach().cpu().clone()
        state[f"{name}.base"] = layer.base.weight.detach().cpu().clone()
    return state


def load_lora(model: TinyWriter, state: dict[str, torch.Tensor], rank: int, alpha: int, dropout: float) -> TinyWriter:
    apply_lora(model, rank=rank, alpha=alpha, dropout=dropout)
    for name in TARGET_MODULES:
        layer = getattr(model, name)
        with torch.no_grad():
            layer.base.weight.copy_(state[f"{name}.base"])
            layer.A.copy_(state[f"{name}.A"])
            layer.B.copy_(state[f"{name}.B"])
    return model


def base_forward(state: dict[str, torch.Tensor], inputs: torch.Tensor) -> torch.Tensor:
    hidden = inputs
    for name in TARGET_MODULES:
        weight = state[f"{name}.base"]
        hidden = torch.nn.functional.linear(hidden, weight)
    return hidden
