"""Independent alignment oracle. Does not call project aligned_logits helpers."""

from __future__ import annotations

import hashlib
from pathlib import Path

import torch


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def upstream_raw_logits(model, input_ids: torch.Tensor, role: str) -> torch.Tensor:
    if input_ids.dim() == 1:
        input_ids = input_ids.unsqueeze(0)
    with torch.no_grad():
        if role == "dream":
            output = model(input_ids=input_ids, attention_mask=None)
        else:
            output = model(input_ids=input_ids, use_cache=False)
    logits = output.logits if hasattr(output, "logits") else output[0]
    return logits[0]


def reference_aligned(raw: torch.Tensor, role: str) -> torch.Tensor:
    if role == "illada":
        return raw
    aligned = torch.empty_like(raw)
    aligned[0] = raw[0]
    aligned[1:] = raw[:-1]
    return aligned


def compare_positions(left: torch.Tensor, right: torch.Tensor, positions: list[int]) -> dict:
    max_abs = 0.0
    bad = []
    for pos in positions:
        delta = float((left[pos].float() - right[pos].float()).abs().max().item())
        max_abs = max(max_abs, delta)
        if not torch.allclose(left[pos].float(), right[pos].float(), atol=1e-5, rtol=1e-5):
            bad.append(pos)
    return {"ok": not bad, "max_abs": max_abs, "bad_positions": bad, "positions": positions}


def one_hot_sentinel(role: str, length: int = 10, vocab: int = 32) -> dict:
    raw = torch.zeros(length, vocab)
    for pos in range(length):
        raw[pos, pos] = 10.0
    aligned = reference_aligned(raw, role)
    failures = []
    for pos in range(1, length):
        source = pos if role == "illada" else pos - 1
        peak = int(torch.argmax(aligned[pos]).item())
        if peak != source:
            failures.append({"target": pos, "expected_source": source, "peak": peak})
        # The target must not also match the opposite convention.
        wrong = pos - 1 if role == "illada" else pos
        if 0 <= wrong < length and peak == wrong and wrong != source:
            failures.append({"target": pos, "wrong_source": wrong})
    return {"ok": not failures, "role": role, "failures": failures, "rule": "p" if role == "illada" else "p-1"}


def model_source_sha(model_dir: Path, role: str) -> dict:
    root = Path(model_dir)
    names = ["config.json", "tokenizer_config.json"]
    if role == "illada":
        names.append("modeling_illada.py")
    out = {}
    for name in names:
        path = root / name
        if path.is_file():
            out[name] = file_sha256(path)
    return out
