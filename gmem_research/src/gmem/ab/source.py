"""Local-only loading of dev T2 sources and tokenizers. No model weights are loaded."""

from __future__ import annotations

from pathlib import Path

from gmem.ab.panel import require
from gmem.ab.provenance import sha256_file
from gmem.datasets.alps_v3 import load_gold, load_inputs, load_split_lock, track_dir

MASK_TOKEN = "<[MASK]>"


def source_paths(ctx) -> dict[str, Path]:
    return {
        "dev_t2_input": track_dir(ctx.vendor, "dev", "T2") / "model_input.jsonl",
        "dev_t2_reference": track_dir(ctx.vendor, "dev", "T2") / "reference_output.jsonl",
        "split_lock": ctx.package / ctx.original["paths"]["split_lock"],
        "privileged_predictions": ctx.raw / "evaluation" / "privileged_predictions.jsonl",
    }


def load_tokenizers(ctx) -> dict:
    from transformers import AutoTokenizer

    out = {}
    for key in ("ar", "illada"):
        tokenizer = AutoTokenizer.from_pretrained(str(ctx.model_dir(key)), local_files_only=True, trust_remote_code=key == "illada")
        if getattr(tokenizer, "truncation", False):
            tokenizer.truncation = False
        out[key] = tokenizer
    return out


def special_ids(tokenizer, role: str) -> tuple[int, int | None]:
    """EOS/MASK resolution of ``gmem.models.adapters.Backend.load`` without loading weights."""
    eos = tokenizer.eos_token_id
    require(isinstance(eos, int), f"{role} eos_token_id is not a single integer")
    if role != "illada":
        return eos, None
    mask = tokenizer.convert_tokens_to_ids(MASK_TOKEN)
    require(mask == 5 and MASK_TOKEN in tokenizer.decode([5]), "iLLaDA mask id conflict")
    require(mask != eos, "mask id coincides with eos id")
    return eos, 5


def load_sources(ctx) -> dict:
    """fit and inner_dev T2 sources plus their reference answers."""
    lock_rows = load_split_lock(source_paths(ctx)["split_lock"])
    rows = load_inputs(ctx.vendor, "dev", "T2", lock_rows)
    fit = [r for r in rows if r["placement"] == "fit"]
    inner = [r for r in rows if r["placement"] == "inner_dev"]
    require(len(fit) == 385 and len(inner) == 69, f"placement counts drifted: fit={len(fit)} inner_dev={len(inner)}")
    for key in ("uid", "group_key"):
        require(len({r[key] for r in fit}) == len(fit) and len({r[key] for r in inner}) == len(inner), f"duplicate {key}")
        require(not ({r[key] for r in fit} & {r[key] for r in inner}), f"{key} leaks between fit and inner_dev")
    gold = load_gold(ctx.vendor, "dev", "T2", fit + inner)
    return {"fit": fit, "inner_dev": inner, "gold": gold}


def model_file_fingerprints(model_dir: Path) -> dict:
    """Streaming SHA256 of the local snapshot files. Nothing is deserialised."""
    out = {}
    for path in sorted(Path(model_dir).iterdir()):
        if path.is_file():
            out[path.name] = {"size": path.stat().st_size, "sha256": sha256_file(path)}
    return out
