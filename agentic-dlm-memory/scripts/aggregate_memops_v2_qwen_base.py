#!/usr/bin/env python3
"""Summarize the 2x2 initialization comparison after Qwen2.5-7B base SFT."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from aggregate_memops_v2_runs import choose_learning_rate, discover_dev_runs, guardrails, load_json  # noqa: E402
from aggregate_memops_v2_supplement import (  # noqa: E402
    SEEDS,
    load_predictions,
    load_seed_dir,
    paired_difference,
    public,
    sha256,
    summarize_loaded,
)

ORIGINAL_LOCK = ROOT / "outputs/v2_experiments/locked_config.json"
TRACKS = {
    "dream_base_sft": ROOT / "outputs/generative_v2/test/dream",
    "dream_instruct_sft": ROOT / "outputs/generative_v2/supplement_dream_instruct/test",
    "qwen_base_sft": ROOT / "outputs/generative_v2/supplement_qwen_base/test",
    "qwen_instruct_sft": ROOT / "outputs/generative_v2/test/qwen",
}


def write_lock(dev_dir: Path, audit_path: Path, preflight_path: Path, out_path: Path, git_commit: str) -> dict:
    if out_path.resolve() == ORIGINAL_LOCK.resolve():
        raise SystemExit("refusing to overwrite the original locked_config.json")
    if out_path.exists():
        raise SystemExit(f"{out_path} already exists")
    _dream, qwen, _steps = discover_dev_runs(dev_dir)
    if len(qwen) != 3:
        raise SystemExit(f"expected 3 Qwen Base dev runs, found {len(qwen)}")
    choice = choose_learning_rate(qwen)
    audit = load_json(audit_path)
    qwen_audit = audit["models"]["qwen"]
    if audit.get("max_new_tokens") != 512:
        raise SystemExit("Qwen Base token audit does not keep the shared 512-token budget")
    if max(block["full"]["max"] for block in qwen_audit.values()) > 2048:
        raise SystemExit("Qwen Base sequences exceed 2048")
    preflight = load_json(preflight_path)
    selected = load_json(Path(choice["path"]) / "metrics.json")
    payload = {
        "original_locked_config": str(ORIGINAL_LOCK),
        "original_locked_config_sha256": sha256(ORIGINAL_LOCK),
        "dataset_version": "memops-v2.0",
        "samples_sha256": preflight["samples_sha256"],
        "git_commit": git_commit,
        "dllm_commit": Path("/data/lxy/agent_memory/third_party/dllm/COMMIT").read_text(encoding="utf-8").strip(),
        "model_path": "/data/lxy/agent_memory/models/Qwen2.5-7B",
        "model": preflight["model"],
        "learning_rate": choice["learning_rate"],
        "learning_rate_grid": [
            {"learning_rate": item["learning_rate"], "macro_score": item["macro_score"], "path": item["path"]}
            for item in sorted(qwen, key=lambda item: item["learning_rate"])
        ],
        "selection_rule": "highest dev macro score; tie keeps the lower learning rate",
        "decode": "greedy",
        "lora": {"r": 16, "alpha": 32, "dropout": 0.05, "target_modules": "all-linear"},
        "epochs": 3,
        "per_device_train_batch_size": 2,
        "gradient_accumulation_steps": 8,
        "num_gpus": 2,
        "effective_batch_size": 32,
        "max_length": 2048,
        "max_new_tokens": 512,
        "temperature": 0.0,
        "alg": "greedy",
        "seeds": list(SEEDS),
        "selection_seed": 42,
        "guardrails": guardrails(selected),
        "macro_score": choice["macro_score"],
        "token_audit": {"filtered": audit.get("filtered"), "truncated": audit.get("truncated"), "qwen_base": qwen_audit},
        "locked_at": datetime.now(timezone.utc).isoformat(),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def render(payload: dict) -> str:
    lines = ["# Qwen Base supplement and 2x2 initialization comparison", ""]
    for name, block in payload["models"].items():
        lines.append(f"## {name}")
        if block.get("single_run"):
            lines.append("- single deterministic run; no seed mean or seed standard deviation")
        for task, metrics in block["mean_std"].items():
            lines.append(f"### {task}")
            for key, stats in metrics.items():
                interval = block["bootstrap_ci"][task][key]
                lines.append(
                    f"- {key}: {stats['mean']:.4f} ± {stats['std']:.4f} "
                    f"(sample bootstrap 95% CI {interval['low']:.4f}, {interval['high']:.4f})"
                )
        lines.append("")
    for name, block in payload["differences"].items():
        lines.append(f"## {name}")
        for task, metrics in block.items():
            for key, stats in metrics.items():
                lines.append(
                    f"- {task} {key}: {stats['mean_difference']:.4f} "
                    f"(95% CI {stats['ci']['low']:.4f}, {stats['ci']['high']:.4f})"
                )
        lines.append("")
    lines.append(
        "The 2x2 compares Dream Base, Dream Instruct, Qwen Base, and Qwen Instruct after the same MemOps V2 SFT. "
        "Seed standard deviation is variation across training seeds. "
        "Each bootstrap draw resamples the same test ids for every model, averages that track's seeds, then takes the difference. "
        "Zero-shot rows are one deterministic decode."
    )
    return "\n".join(lines) + "\n"


def aggregate(n_boot: int, boot_seed: int, zero_shot_dir: Path) -> dict:
    loaded = {name: load_seed_dir(path) for name, path in TRACKS.items()}
    summaries = {name: summarize_loaded(rows, n_boot, boot_seed) for name, rows in loaded.items()}
    zero_rows = load_predictions(zero_shot_dir / "predictions.jsonl")
    zero_summary = summarize_loaded({0: zero_rows}, n_boot, boot_seed)
    zero_summary["single_run"] = True
    pairs = {
        "qwen_base_sft_minus_qwen_instruct_sft": ("qwen_base_sft", "qwen_instruct_sft"),
        "dream_base_sft_minus_dream_instruct_sft": ("dream_base_sft", "dream_instruct_sft"),
        "qwen_base_sft_minus_dream_base_sft": ("qwen_base_sft", "dream_base_sft"),
        "qwen_instruct_sft_minus_dream_instruct_sft": ("qwen_instruct_sft", "dream_instruct_sft"),
        "qwen_base_sft_minus_qwen_base_zero_shot": ("qwen_base_sft", None),
    }
    differences = {}
    for name, (left_name, right_name) in pairs.items():
        if right_name is None:
            differences[name] = paired_difference(summaries[left_name], zero_summary, loaded[left_name], {0: zero_rows})
        else:
            differences[name] = paired_difference(
                summaries[left_name], summaries[right_name], loaded[left_name], loaded[right_name]
            )
    return {
        "seeds": list(SEEDS),
        "n_boot": n_boot,
        "bootstrap_seed": boot_seed,
        "models": {name: public(summary) for name, summary in summaries.items()}
        | {"qwen_base_zero_shot": public(zero_summary)},
        "differences": differences,
        "zero_shot_predictions": str(zero_shot_dir / "predictions.jsonl"),
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--lock-dev-dir", type=Path, default=None)
    parser.add_argument("--audit", type=Path, default=None)
    parser.add_argument("--preflight", type=Path, default=None)
    parser.add_argument("--lock-out", type=Path, default=None)
    parser.add_argument("--git-commit", default="")
    parser.add_argument("--zero-shot-dir", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "outputs/generative_v2/aggregate_supplement_qwen_base")
    parser.add_argument("--n-boot", type=int, default=10000)
    parser.add_argument("--bootstrap-seed", type=int, default=0)
    args = parser.parse_args()
    if args.lock_dev_dir:
        payload = write_lock(args.lock_dev_dir, args.audit, args.preflight, args.lock_out, args.git_commit)
        print(json.dumps({"learning_rate": payload["learning_rate"], "out": str(args.lock_out)}))
        return
    if args.zero_shot_dir is None:
        raise SystemExit("aggregate mode requires --zero-shot-dir")
    payload = aggregate(args.n_boot, args.bootstrap_seed, args.zero_shot_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "test_summary.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (args.out_dir / "test_summary.md").write_text(render(payload), encoding="utf-8")
    print(args.out_dir / "test_summary.md")


if __name__ == "__main__":
    main()
