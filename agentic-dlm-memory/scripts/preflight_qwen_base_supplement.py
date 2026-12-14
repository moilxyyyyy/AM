#!/usr/bin/env python3
"""Check that Qwen2.5-7B base can be trained without mixing it with the Instruct runs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = Path("/data/lxy/agent_memory/models/Qwen2.5-7B")
INSTRUCT = Path("/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct")
SAMPLES = ROOT / "data/memops_train_v2/samples.jsonl"
EXPECTED_SHA = "617e7267472d859c0bcc051b7e1c2286147cd2ef4ffe56758d232fbdd016afff"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    if sha256(SAMPLES) != EXPECTED_SHA:
        raise SystemExit("samples.jsonl sha256 changed")
    if not (MODEL / "config.json").exists():
        raise SystemExit(f"Qwen base weights are missing: {MODEL}")
    config = json.loads((MODEL / "config.json").read_text(encoding="utf-8"))
    name = str(config.get("_name_or_path") or config.get("model_type") or "")
    if "Instruct" in name or MODEL.resolve() == INSTRUCT.resolve():
        raise SystemExit("refusing to train the Instruct checkpoint as Qwen base")
    shards = sorted(MODEL.glob("*.safetensors"))
    if len(shards) < 4:
        raise SystemExit(f"Qwen base weights incomplete: {len(shards)} shards")
    tokenizer_config = json.loads((MODEL / "tokenizer_config.json").read_text(encoding="utf-8"))
    if not tokenizer_config.get("chat_template"):
        raise SystemExit("Qwen base tokenizer has no chat template; refusing to invent one")
    for seed in (42, 123, 3407):
        manifest_path = ROOT / "outputs/v2_training/final/qwen" / f"seed_{seed}" / "run_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("status") != "complete":
            raise SystemExit(f"Qwen Instruct training incomplete: {manifest_path}")
        if manifest.get("model_path") != str(INSTRUCT):
            raise SystemExit(f"Qwen Instruct model_path mismatch: {manifest_path}")
    report = {
        "samples_sha256": EXPECTED_SHA,
        "compatible": True,
        "model": {
            "path": str(MODEL),
            "config_sha256": sha256(MODEL / "config.json"),
            "tokenizer_config_sha256": sha256(MODEL / "tokenizer_config.json"),
            "architectures": config.get("architectures"),
            "shards": [{"name": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)} for path in shards],
        },
        "locked_config_sha256": sha256(ROOT / "outputs/v2_experiments/locked_config.json"),
    }
    out = ROOT / "outputs/v2_experiments/qwen_base_preflight.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"compatible": True, "out": str(out)}))


if __name__ == "__main__":
    main()
