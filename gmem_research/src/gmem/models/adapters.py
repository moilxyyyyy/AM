"""Local AR, iLLaDA, and Dream backends. Logits are returned unshifted."""

from __future__ import annotations

from pathlib import Path

import torch
from transformers import AutoModel, AutoModelForCausalLM, AutoTokenizer

from gmem.models.common import resolve_local_model


class Backend:
    def __init__(self, role: str, path: str, device: str):
        self.role = role
        self.path = str(resolve_local_model(path))
        self.device = torch.device(device)
        self.tokenizer = None
        self.model = None
        self.mask_id = None
        self.eos_id = None
        self.shift = role in {"ar", "dream"}

    def load(self):
        trust = self.role in {"illada", "dream"}
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.path, local_files_only=True, trust_remote_code=trust
        )
        if getattr(self.tokenizer, "truncation", None):
            self.tokenizer.truncation = False
        dtype = torch.bfloat16
        if self.role in {"illada", "dream"}:
            self.model = AutoModel.from_pretrained(
                self.path,
                local_files_only=True,
                trust_remote_code=True,
                torch_dtype=dtype,
            )
        else:
            self.model = AutoModelForCausalLM.from_pretrained(
                self.path,
                local_files_only=True,
                trust_remote_code=trust,
                torch_dtype=dtype,
            )
        self.model.to(self.device)
        self.model.eval()
        eos = self.tokenizer.eos_token_id
        if not isinstance(eos, int):
            raise RuntimeError(f"{self.role} eos_token_id is not a single integer")
        self.eos_id = eos
        if self.role == "illada":
            mask = self.tokenizer.convert_tokens_to_ids("<[MASK]>")
            decoded = self.tokenizer.decode([5])
            if mask != 5 or "<[MASK]>" not in decoded:
                raise RuntimeError(f"iLLaDA mask id conflict: convert={mask} decode5={decoded!r}")
            self.mask_id = 5
        elif self.role == "dream":
            mask = getattr(self.tokenizer, "mask_token_id", None)
            if not isinstance(mask, int):
                raise RuntimeError("Dream mask token is missing")
            self.mask_id = mask
        if self.mask_id is not None and self.mask_id == self.eos_id:
            raise RuntimeError("mask id coincides with eos id")
        return self

    def raw_logits(self, input_ids: torch.Tensor) -> torch.Tensor:
        if input_ids.dim() == 1:
            input_ids = input_ids.unsqueeze(0)
        if input_ids.size(0) != 1:
            raise RuntimeError("padded batches are not allowed")
        input_ids = input_ids.to(self.device)
        with torch.no_grad():
            if self.role == "dream":
                output = self.model(input_ids=input_ids, attention_mask=None)
            else:
                output = self.model(input_ids=input_ids, use_cache=False)
        logits = output.logits if hasattr(output, "logits") else output[0]
        if logits.dim() != 3 or logits.size(0) != 1:
            raise RuntimeError(f"unexpected logits shape {tuple(logits.shape)}")
        return logits[0]

    def aligned_logits(self, input_ids) -> torch.Tensor:
        if not torch.is_tensor(input_ids):
            input_ids = torch.tensor(input_ids, dtype=torch.long)
        raw = self.raw_logits(input_ids)
        if not self.shift:
            return raw
        aligned = torch.empty_like(raw)
        aligned[0] = raw[0]
        aligned[1:] = raw[:-1]
        return aligned

    def manual_aligned(self, input_ids) -> torch.Tensor:
        """Upstream-style alignment used only as an independent check."""
        if not torch.is_tensor(input_ids):
            input_ids = torch.tensor(input_ids, dtype=torch.long)
        raw = self.raw_logits(input_ids)
        if self.role == "illada":
            return raw
        aligned = raw.clone()
        aligned[1:] = raw[:-1]
        return aligned
