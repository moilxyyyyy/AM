#!/usr/bin/env python3
"""Check that the Dream Instruct supplement can reuse the original V2 baselines."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
MODEL = Path("/data/lxy/agent_memory/models/Dream-v0-Instruct-7B")
SAMPLES = ROOT / "data/memops_train_v2/samples.jsonl"
EXPECTED_SHA = "617e7267472d859c0bcc051b7e1c2286147cd2ef4ffe56758d232fbdd016afff"
BASELINES = {
    "dream_base_test": ROOT / "outputs/generative_v2/test/dream",
    "qwen_test": ROOT / "outputs/generative_v2/test/qwen",
    "dream_instruct_zero_shot_test": ROOT / "outputs/generative_v2/test/dream_instruct_zero_shot",
    "dream_instruct_zero_shot_dev": ROOT / "outputs/generative_v2/dev/dream_instruct_zero_shot",
    "qwen_zero_shot_test": ROOT / "outputs/generative_v2/test/qwen_zero_shot",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prediction_count(path: Path) -> int:
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def check_run(path: Path, expected_n: int, model_path: str | None, steps: int | None) -> dict:
    config_path = path / "run_config.json"
    predictions = path / "predictions.jsonl"
    metrics = path / "metrics.json"
    if not config_path.exists() or not predictions.exists() or not metrics.exists():
        raise SystemExit(f"baseline incomplete: {path}")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    count = prediction_count(predictions)
    if count != expected_n:
        raise SystemExit(f"{path} has {count} predictions, expected {expected_n}")
    if config.get("samples_sha256") != EXPECTED_SHA:
        raise SystemExit(f"{path} samples sha does not match the V2 dataset")
    if config.get("max_new_tokens") != 512:
        raise SystemExit(f"{path} max_new_tokens is {config.get('max_new_tokens')}, expected 512")
    if sorted(config.get("tasks") or []) != ["CONSOLIDATE", "EDIT"]:
        raise SystemExit(f"{path} tasks are not CONSOLIDATE and EDIT")
    if model_path and config.get("model_path") != model_path:
        raise SystemExit(f"{path} model_path is {config.get('model_path')}")
    if steps is not None and config.get("steps") != steps:
        raise SystemExit(f"{path} steps are {config.get('steps')}, expected {steps}")
    return {
        "path": str(path),
        "n": count,
        "samples_sha256": config["samples_sha256"],
        "max_new_tokens": config["max_new_tokens"],
        "steps": config.get("steps"),
        "model_path": config.get("model_path"),
        "temperature": config.get("temperature"),
        "alg": config.get("alg"),
    }


def main() -> None:
    if sha256(SAMPLES) != EXPECTED_SHA:
        raise SystemExit("samples.jsonl sha256 changed; refusing to mix it with the original runs")
    required = [
        MODEL / "config.json",
        MODEL / "tokenizer_config.json",
        ROOT / "outputs/v2_experiments/locked_config.json",
        ROOT / "outputs/generative_v2/aggregate/test_summary.json",
        REPO / "PROGRESS_2.md",
        ROOT / "data/memops_train_v2_smoke/manifest.json",
    ]
    for path in required:
        if not path.exists():
            raise SystemExit(f"missing required file: {path}")
    shards = sorted(MODEL.glob("*.safetensors"))
    if len(shards) < 4:
        raise SystemExit(f"Dream Instruct weights incomplete: {len(shards)} shards")
    tokenizer_files = [
        MODEL / name
        for name in (
            "tokenizer_config.json",
            "tokenizer.json",
            "vocab.json",
            "merges.txt",
            "special_tokens_map.json",
            "added_tokens.json",
        )
        if (MODEL / name).exists()
    ]
    smoke = json.loads((ROOT / "data/memops_train_v2_smoke/manifest.json").read_text(encoding="utf-8"))
    if smoke.get("n") != 192 or len(smoke.get("sample_ids") or []) != 192:
        raise SystemExit("smoke manifest is not the original 192-sample subset")
    for seed in (42, 123, 3407):
        for family, model in (
            ("dream", "/data/lxy/agent_memory/models/Dream-v0-Base-7B"),
            ("qwen", "/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct"),
        ):
            manifest_path = ROOT / "outputs/v2_training/final" / family / f"seed_{seed}" / "run_manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("status") != "complete":
                raise SystemExit(f"baseline training incomplete: {manifest_path}")
            if manifest.get("model_path") != model:
                raise SystemExit(f"baseline model_path mismatch: {manifest_path}")
            adapter = ROOT / "outputs/v2_training/final" / family / f"seed_{seed}" / "checkpoint-final"
            if not list(adapter.glob("adapter_model.safetensors")):
                raise SystemExit(f"baseline adapter missing: {adapter}")
            check_run(ROOT / "outputs/generative_v2/test" / family / f"seed_{seed}", 270, model, 256 if family == "dream" else None)
    report = {
        "samples_sha256": EXPECTED_SHA,
        "baselines": {
            "dream_instruct_zero_shot_test": check_run(
                BASELINES["dream_instruct_zero_shot_test"],
                270,
                str(MODEL),
                256,
            ),
            "dream_instruct_zero_shot_dev": check_run(
                BASELINES["dream_instruct_zero_shot_dev"],
                218,
                str(MODEL),
                128,
            ),
            "qwen_zero_shot_test": check_run(
                BASELINES["qwen_zero_shot_test"],
                270,
                "/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct",
                None,
            ),
        },
        "model": {
            "path": str(MODEL),
            "config_sha256": sha256(MODEL / "config.json"),
            "tokenizer_config_sha256": sha256(MODEL / "tokenizer_config.json"),
            "tokenizer_files": [{"name": path.name, "sha256": sha256(path)} for path in tokenizer_files],
            "shards": [{"name": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)} for path in shards],
        },
        "locked_config_sha256": sha256(ROOT / "outputs/v2_experiments/locked_config.json"),
        "compatible": True,
    }
    out = ROOT / "outputs/v2_experiments/dream_instruct_preflight.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"compatible": True, "out": str(out)}))


if __name__ == "__main__":
    main()
