#!/usr/bin/env python3
"""Summarize Dream Instruct SFT against the original Dream Base and Qwen runs."""

from __future__ import annotations

import hashlib
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from aggregate_memops_v2_runs import (  # noqa: E402
    PRIMARY,
    bootstrap_mean,
    choose_learning_rate,
    choose_steps,
    ci,
    discover_dev_runs,
    guardrails,
    load_json,
    load_predictions,
    make_draws,
    seed_means,
    step_candidates,
    task_ids,
)

SEEDS = (42, 123, 3407)
ORIGINAL_LOCK = ROOT / "outputs/v2_experiments/locked_config.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def summarize_loaded(loaded: dict[int, dict[str, dict]], n_boot: int, boot_seed: int) -> dict:
    reference = next(iter(loaded.values()))
    summary = {"seeds": {}, "mean_std": {}, "bootstrap_ci": {}}
    draws_by_task = {}
    for task, keys in PRIMARY.items():
        ids = task_ids(reference, task)
        noop_ids = [sample_id for sample_id in ids if reference[sample_id].get("gold_noop")] if task == "EDIT" else []
        draws_by_task[task] = make_draws(len(ids), n_boot, boot_seed)
        if noop_ids:
            draws_by_task["NOOP"] = make_draws(len(noop_ids), n_boot, boot_seed + 1)
        for key in keys:
            population = noop_ids if key == "no_op_accuracy" else ids
            draw_key = "NOOP" if key == "no_op_accuracy" else task
            scores = seed_means(loaded, population, key)
            summary["seeds"].setdefault(task, {})[key] = {str(seed): value for seed, value in scores.items()}
            summary["mean_std"].setdefault(task, {})[key] = {
                "mean": statistics.fmean(scores.values()),
                "std": statistics.stdev(scores.values()) if len(scores) > 1 else 0.0,
            }
            replicates = bootstrap_mean(loaded, population, key, draws_by_task[draw_key])
            summary["bootstrap_ci"].setdefault(task, {})[key] = ci(replicates)
    populations = {}
    for task, keys in PRIMARY.items():
        ids = task_ids(reference, task)
        noop_ids = [sample_id for sample_id in ids if reference[sample_id].get("gold_noop")] if task == "EDIT" else []
        for key in keys:
            populations[key] = noop_ids if key == "no_op_accuracy" else ids
    summary["_population"] = populations
    summary["_draws"] = draws_by_task
    return summary


def paired_difference(left: dict, right: dict, left_loaded, right_loaded) -> dict:
    result = {}
    keys = {
        "CONSOLIDATE": ("fact_f1", "evidence_f1"),
        "EDIT": ("strict_patch_exact_match", "final_state_exact_match"),
    }
    left_reference = next(iter(left_loaded.values()))
    right_reference = next(iter(right_loaded.values()))
    for task, metric_names in keys.items():
        if task_ids(left_reference, task) != task_ids(right_reference, task):
            raise RuntimeError(f"{task} sample ids are not aligned")
        result[task] = {}
        for key in metric_names:
            population = left["_population"][key]
            draw_key = "NOOP" if key == "no_op_accuracy" else task
            draws = left["_draws"][draw_key]
            left_rep = bootstrap_mean(left_loaded, population, key, draws)
            right_rep = bootstrap_mean(right_loaded, population, key, draws)
            delta = [item_left - item_right for item_left, item_right in zip(left_rep, right_rep)]
            result[task][key] = {
                "mean_difference": left["mean_std"][task][key]["mean"] - right["mean_std"][task][key]["mean"],
                "ci": ci(delta),
            }
    return result


def load_seed_dir(root: Path) -> dict[int, dict[str, dict]]:
    loaded = {}
    expected = None
    for seed in SEEDS:
        rows = load_predictions(root / f"seed_{seed}" / "predictions.jsonl")
        ids = set(rows)
        if expected is None:
            expected = ids
        elif ids != expected:
            raise RuntimeError(f"sample ids differ under {root} seed {seed}")
        loaded[seed] = rows
    return loaded


def public(summary: dict) -> dict:
    return {key: value for key, value in summary.items() if not key.startswith("_")}


def write_supplement_lock(dev_dir: Path, audit_path: Path, preflight_path: Path, out_path: Path, git_commit: str) -> dict:
    if out_path.resolve() == ORIGINAL_LOCK.resolve():
        raise SystemExit("refusing to overwrite the original locked_config.json")
    if out_path.exists():
        raise SystemExit(f"{out_path} already exists")
    dream, _qwen, _steps = discover_dev_runs(dev_dir)
    if len(dream) != 3:
        raise SystemExit(f"expected 3 Dream Instruct dev runs, found {len(dream)}")
    choice = choose_learning_rate(dream)
    steps = step_candidates(dev_dir, choice["learning_rate"])
    found_steps = sorted(item["steps"] for item in steps)
    if found_steps != [64, 128, 256]:
        raise SystemExit(f"step scan incomplete: {found_steps}")
    step_choice = choose_steps(steps)
    audit = load_json(audit_path)
    if audit.get("max_new_tokens") != 512:
        raise SystemExit("Dream Instruct token audit does not keep the shared 512-token budget")
    if audit["models"]["dream"]["train"]["full"]["max"] > 2048:
        raise SystemExit("Dream Instruct train sequences exceed 2048")
    preflight = load_json(preflight_path)
    selected = load_json(Path(choice["path"]) / "metrics.json")
    payload = {
        "original_locked_config": str(ORIGINAL_LOCK),
        "original_locked_config_sha256": sha256(ORIGINAL_LOCK),
        "dataset_version": "memops-v2.0",
        "samples_sha256": preflight["samples_sha256"],
        "git_commit": git_commit,
        "model_path": "/data/lxy/agent_memory/models/Dream-v0-Instruct-7B",
        "model": preflight["model"],
        "learning_rate": choice["learning_rate"],
        "learning_rate_grid": [
            {"learning_rate": item["learning_rate"], "macro_score": item["macro_score"], "path": item["path"]}
            for item in sorted(dream, key=lambda item: item["learning_rate"])
        ],
        "selection_rule": "highest dev macro score; tie keeps the lower learning rate",
        "dream_steps": step_choice["steps"],
        "dream_steps_grid": [
            {"steps": item["steps"], "macro_score": item["macro_score"], "path": item["path"]}
            for item in sorted(steps, key=lambda item: item["steps"])
        ],
        "step_selection_rule": "highest dev macro score; tie keeps fewer diffusion steps",
        "lora": {"r": 16, "alpha": 32, "dropout": 0.05, "target_modules": "all-linear"},
        "epochs": 3,
        "per_device_train_batch_size": 2,
        "gradient_accumulation_steps": 8,
        "num_gpus": 2,
        "effective_batch_size": 32,
        "max_length": 2048,
        "max_new_tokens": 512,
        "temperature": 0.0,
        "alg": "entropy",
        "seeds": list(SEEDS),
        "selection_seed": 42,
        "guardrails": guardrails(selected),
        "macro_score": choice["macro_score"],
        "token_audit": {
            "filtered": audit.get("filtered"),
            "truncated": audit.get("truncated"),
            "dream_instruct": audit["models"]["dream"],
        },
        "locked_at": datetime.now(timezone.utc).isoformat(),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def render(payload: dict) -> str:
    lines = ["# Dream Instruct supplement held-out test", ""]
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
        "Seed mean and standard deviation are variation across training seeds. "
        "Each bootstrap draw resamples the same test ids for every model, averages the three seeds, then takes the difference. "
        "Zero-shot rows are one deterministic decode, with a sample bootstrap only."
    )
    return "\n".join(lines) + "\n"


def aggregate(n_boot: int, boot_seed: int, zero_shot_dir: Path) -> dict:
    base = load_seed_dir(ROOT / "outputs/generative_v2/test/dream")
    qwen = load_seed_dir(ROOT / "outputs/generative_v2/test/qwen")
    instruct = load_seed_dir(ROOT / "outputs/generative_v2/supplement_dream_instruct/test")
    zero_rows = load_predictions(zero_shot_dir / "predictions.jsonl")
    base_summary = summarize_loaded(base, n_boot, boot_seed)
    qwen_summary = summarize_loaded(qwen, n_boot, boot_seed)
    instruct_summary = summarize_loaded(instruct, n_boot, boot_seed)
    zero_summary = summarize_loaded({0: zero_rows}, n_boot, boot_seed)
    zero_summary["single_run"] = True
    differences = {
        "dream_instruct_sft_minus_qwen_instruct_sft": paired_difference(instruct_summary, qwen_summary, instruct, qwen),
        "dream_instruct_sft_minus_dream_base_sft": paired_difference(instruct_summary, base_summary, instruct, base),
        "dream_instruct_sft_minus_dream_instruct_zero_shot": paired_difference(
            instruct_summary, zero_summary, instruct, {0: zero_rows}
        ),
        "dream_base_sft_minus_qwen_instruct_sft": paired_difference(base_summary, qwen_summary, base, qwen),
    }
    return {
        "seeds": list(SEEDS),
        "n_boot": n_boot,
        "bootstrap_seed": boot_seed,
        "models": {
            "dream_base_sft": public(base_summary),
            "dream_instruct_sft": public(instruct_summary),
            "qwen_instruct_sft": public(qwen_summary),
            "dream_instruct_zero_shot": public(zero_summary),
        },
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
    parser.add_argument("--out-dir", type=Path, default=ROOT / "outputs/generative_v2/aggregate_supplement_dream_instruct")
    parser.add_argument("--n-boot", type=int, default=10000)
    parser.add_argument("--bootstrap-seed", type=int, default=0)
    args = parser.parse_args()
    if args.lock_dev_dir:
        payload = write_supplement_lock(args.lock_dev_dir, args.audit, args.preflight, args.lock_out, args.git_commit)
        print(json.dumps({"learning_rate": payload["learning_rate"], "dream_steps": payload["dream_steps"], "out": str(args.lock_out)}))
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
