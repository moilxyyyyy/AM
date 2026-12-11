#!/usr/bin/env python3
"""Select the MemOps V2 dev configuration and summarize paired test runs."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEEDS = (42, 123, 3407)
PRIMARY = {
    "CONSOLIDATE": ("fact_f1", "evidence_f1", "json_ok", "schema_ok", "unsupported_fact_rate"),
    "EDIT": (
        "strict_patch_exact_match",
        "final_state_exact_match",
        "json_ok",
        "schema_ok",
        "unsupported_edit_rate",
        "no_op_accuracy",
        "unchanged_fact_retention",
        "stale_fact_rate",
    ),
}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_predictions(path: Path) -> dict[str, dict]:
    if not path.exists():
        raise FileNotFoundError(f"missing predictions: {path}")
    rows: dict[str, dict] = {}
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            sample_id = row.get("sample_id")
            if not sample_id:
                raise RuntimeError(f"{path}:{line_number} has no sample_id")
            if sample_id in rows:
                raise RuntimeError(f"duplicate sample_id {sample_id} in {path}")
            rows[sample_id] = row
    if not rows:
        raise RuntimeError(f"no predictions in {path}")
    return rows


def metric_value(row: dict, key: str) -> float | None:
    if key == "json_ok":
        return float(bool(row.get("json_ok")))
    if key == "schema_ok":
        return float(bool(row.get("schema_ok")))
    if key == "no_op_accuracy":
        if not row.get("gold_noop"):
            return None
        return float(bool(row.get("noop_correct")))
    metrics = row.get("metrics") or {}
    if key not in metrics:
        raise RuntimeError(f"{row.get('sample_id')} is missing metric {key}")
    return float(metrics[key])


def mean(values: list[float]) -> float:
    if not values:
        raise RuntimeError("cannot average an empty metric")
    return sum(values) / len(values)


def macro_parts(report: dict) -> dict[str, float]:
    consolidate = report["by_task"]["CONSOLIDATE"]
    edit = report["by_task"]["EDIT"]
    consolidation_score = (consolidate["fact_f1"] + consolidate["evidence_f1"]) / 2
    editing_score = (edit["strict_patch_exact_match"] + edit["final_state_exact_match"]) / 2
    return {
        "consolidation_score": consolidation_score,
        "editing_score": editing_score,
        "macro_score": (consolidation_score + editing_score) / 2,
    }


def rate(report: dict, task: str, key: str) -> float:
    return float(report["by_task"][task][key])


def smoke_improved(baseline: dict, tuned: dict) -> bool:
    base = macro_parts(baseline)["macro_score"]
    new = macro_parts(tuned)["macro_score"]
    if new > base:
        return True
    for key in ("json_ok_rate", "schema_ok_rate"):
        base_rate = sum(rate(baseline, task, key) for task in baseline["by_task"]) / len(baseline["by_task"])
        new_rate = sum(rate(tuned, task, key) for task in tuned["by_task"]) / len(tuned["by_task"])
        if new_rate > base_rate:
            return True
    return False


def choose_learning_rate(candidates: list[dict]) -> dict:
    return max(candidates, key=lambda item: (item["macro_score"], -item["learning_rate"]))


def choose_steps(candidates: list[dict]) -> dict:
    return max(candidates, key=lambda item: (item["macro_score"], -item["steps"]))


def discover_dev_runs(dev_dir: Path) -> tuple[list[dict], list[dict], list[dict]]:
    dream = []
    qwen = []
    for family, bucket in (("dream", dream), ("qwen", qwen)):
        root = dev_dir / family
        if not root.exists():
            continue
        for metrics_path in root.glob("lr_*/seed_42/metrics.json"):
            report = load_json(metrics_path)
            learning_rate = float(metrics_path.parents[1].name.split("lr_", 1)[1])
            scores = macro_parts(report)
            bucket.append({"learning_rate": learning_rate, "path": str(metrics_path.parent), **scores, "report": report})
    steps = []
    return dream, qwen, steps


def step_candidates(dev_dir: Path, learning_rate: float) -> list[dict]:
    found = []
    root = dev_dir / "dream" / f"lr_{format_lr(learning_rate)}"
    for metrics_path in root.glob("*/metrics.json"):
        config_path = metrics_path.parent / "run_config.json"
        if not config_path.exists():
            continue
        config = load_json(config_path)
        if config.get("steps") is None:
            continue
        report = load_json(metrics_path)
        found.append(
            {
                "steps": int(config["steps"]),
                "path": str(metrics_path.parent),
                **macro_parts(report),
                "report": report,
            }
        )
    if not found:
        raise RuntimeError(f"no Dream step runs for lr {learning_rate}")
    return found


def format_lr(value: float) -> str:
    text = f"{value:.0e}".replace("e-0", "e-").replace("e+0", "e+")
    return text


def guardrails(report: dict) -> dict:
    consolidate = report["by_task"]["CONSOLIDATE"]
    edit = report["by_task"]["EDIT"]
    return {
        "consolidation_json_valid_rate": consolidate["json_ok_rate"],
        "consolidation_schema_pass_rate": consolidate["schema_ok_rate"],
        "unsupported_fact_rate": consolidate.get("unsupported_fact_rate"),
        "editing_json_valid_rate": edit["json_ok_rate"],
        "editing_schema_pass_rate": edit["schema_ok_rate"],
        "unsupported_edit_rate": edit.get("unsupported_edit_rate"),
        "no_op_accuracy": edit.get("no_op_accuracy"),
        "unchanged_fact_retention": edit.get("unchanged_fact_retention"),
        "stale_fact_rate": edit.get("stale_fact_rate"),
        "efficiency": report.get("efficiency"),
    }


def write_locked_config(dev_dir: Path, audit_path: Path, out_path: Path, git_commit: str | None) -> dict:
    if out_path.exists():
        raise SystemExit(f"{out_path} already exists; refusing to change the locked configuration")
    dream, qwen, _steps = discover_dev_runs(dev_dir)
    if len(dream) != 3 or len(qwen) != 3:
        raise SystemExit(f"expected 3 Dream and 3 Qwen dev runs, found {len(dream)} and {len(qwen)}")
    dream_choice = choose_learning_rate(dream)
    qwen_choice = choose_learning_rate(qwen)
    steps = step_candidates(dev_dir, dream_choice["learning_rate"])
    step_choice = choose_steps(steps)
    audit = load_json(audit_path)
    dream_report = load_json(Path(dream_choice["path"]) / "run_config.json")
    qwen_report = load_json(Path(qwen_choice["path"]) / "run_config.json")
    payload = {
        "dataset_version": dream_report.get("dataset_version"),
        "samples_sha256": dream_report.get("samples_sha256"),
        "git_commit": git_commit or dream_report.get("git_commit"),
        "dream_model_path": dream_report.get("model_path"),
        "qwen_model_path": qwen_report.get("model_path"),
        "dream_learning_rate": dream_choice["learning_rate"],
        "qwen_learning_rate": qwen_choice["learning_rate"],
        "lora": {"r": 16, "alpha": 32, "dropout": 0.05, "target_modules": "all-linear"},
        "epochs": 3,
        "per_device_train_batch_size": 2,
        "gradient_accumulation_steps": 8,
        "num_gpus": 2,
        "effective_batch_size": 32,
        "max_length": 2048,
        "dream_steps": step_choice["steps"],
        "max_new_tokens": audit["max_new_tokens"],
        "temperature": 0.0,
        "alg": "entropy",
        "qwen_decode": "greedy",
        "seeds": list(SEEDS),
        "selection_seed": 42,
        "dream_dev": {"path": dream_choice["path"], **{k: dream_choice[k] for k in ("macro_score", "consolidation_score", "editing_score")}, "guardrails": guardrails(dream_choice["report"])},
        "qwen_dev": {"path": qwen_choice["path"], **{k: qwen_choice[k] for k in ("macro_score", "consolidation_score", "editing_score")}, "guardrails": guardrails(qwen_choice["report"])},
        "dream_steps_grid": [
            {"steps": item["steps"], "macro_score": item["macro_score"], "path": item["path"]} for item in steps
        ],
        "learning_rate_grid": {
            "dream": [{"learning_rate": item["learning_rate"], "macro_score": item["macro_score"]} for item in dream],
            "qwen": [{"learning_rate": item["learning_rate"], "macro_score": item["macro_score"]} for item in qwen],
        },
        "locked_at": datetime.now(timezone.utc).isoformat(),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def rows_by_seed(run_dir: Path, family: str) -> dict[int, dict[str, dict]]:
    loaded = {}
    expected_ids = None
    for seed in SEEDS:
        path = run_dir / family / f"seed_{seed}" / "predictions.jsonl"
        rows = load_predictions(path)
        ids = set(rows)
        if expected_ids is None:
            expected_ids = ids
        elif ids != expected_ids:
            missing = sorted(expected_ids - ids)
            extra = sorted(ids - expected_ids)
            raise RuntimeError(f"{family} seed {seed} sample ids differ; missing={missing[:5]} extra={extra[:5]}")
        loaded[seed] = rows
    return loaded


def task_ids(rows: dict[str, dict], task: str) -> list[str]:
    return sorted(sample_id for sample_id, row in rows.items() if row.get("task") == task)


def seed_means(loaded: dict[int, dict[str, dict]], sample_ids: list[str], key: str) -> dict[int, float]:
    scores = {}
    for seed, rows in loaded.items():
        values = []
        for sample_id in sample_ids:
            value = metric_value(rows[sample_id], key)
            if value is not None:
                values.append(value)
        applicable = [
            sample_id
            for sample_id in sample_ids
            if metric_value(rows[sample_id], key) is not None
        ]
        if key == "no_op_accuracy":
            if not applicable:
                raise RuntimeError(f"no gold no-op rows for seed {seed}")
        scores[seed] = mean(values)
    return scores


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = int(round(fraction * (len(ordered) - 1)))
    return ordered[index]


def bootstrap_mean(loaded: dict[int, dict[str, dict]], sample_ids: list[str], key: str, draws: list[list[int]]) -> list[float]:
    per_seed = {}
    for seed, rows in loaded.items():
        per_seed[seed] = []
        for sample_id in sample_ids:
            value = metric_value(rows[sample_id], key)
            per_seed[seed].append(value)
    replicates = []
    for draw in draws:
        seed_scores = []
        for values in per_seed.values():
            chosen = [values[index] for index in draw if values[index] is not None]
            if not chosen:
                continue
            seed_scores.append(mean(chosen))
        if len(seed_scores) != len(per_seed):
            continue
        replicates.append(mean(seed_scores))
    if len(replicates) != len(draws):
        raise RuntimeError(f"bootstrap dropped replicates for {key}")
    return replicates


def make_draws(n_items: int, n_boot: int, seed: int) -> list[list[int]]:
    rng = random.Random(seed)
    return [[rng.randrange(n_items) for _ in range(n_items)] for _ in range(n_boot)]


def ci(values: list[float]) -> dict[str, float]:
    return {"low": percentile(values, 0.025), "high": percentile(values, 0.975), "n_boot": len(values)}


def summarize_family(loaded: dict[int, dict[str, dict]], n_boot: int, boot_seed: int) -> dict:
    reference = loaded[SEEDS[0]]
    summary = {"seeds": {}, "mean_std": {}, "bootstrap_ci": {}}
    draws_by_task = {}
    for task, keys in PRIMARY.items():
        ids = task_ids(reference, task)
        if task == "EDIT":
            noop_ids = [sample_id for sample_id in ids if reference[sample_id].get("gold_noop")]
        else:
            noop_ids = []
        draws_by_task[task] = make_draws(len(ids), n_boot, boot_seed)
        if noop_ids:
            draws_by_task["NOOP"] = make_draws(len(noop_ids), n_boot, boot_seed + 1)
        for key in keys:
            population = noop_ids if key == "no_op_accuracy" else ids
            draw_key = "NOOP" if key == "no_op_accuracy" else task
            scores = seed_means(loaded, population, key)
            summary["seeds"].setdefault(task, {})[key] = scores
            summary["mean_std"].setdefault(task, {})[key] = {
                "mean": statistics.fmean(scores.values()),
                "std": statistics.stdev(scores.values()) if len(scores) > 1 else 0.0,
            }
            replicates = bootstrap_mean(loaded, population, key, draws_by_task[draw_key])
            summary["bootstrap_ci"].setdefault(task, {})[key] = ci(replicates)
            summary.setdefault("_draws", {})[draw_key] = draws_by_task[draw_key]
            summary.setdefault("_population", {})[key] = population
    return summary


def difference_ci(dream: dict, qwen: dict, dream_loaded, qwen_loaded, n_boot: int) -> dict:
    result = {}
    keys = {
        "CONSOLIDATE": ("fact_f1", "evidence_f1"),
        "EDIT": ("strict_patch_exact_match", "final_state_exact_match"),
    }
    for task, metric_names in keys.items():
        result[task] = {}
        for key in metric_names:
            population = dream["_population"][key]
            if task_ids(qwen_loaded[SEEDS[0]], task) != task_ids(dream_loaded[SEEDS[0]], task):
                raise RuntimeError(f"Dream and Qwen {task} sample ids are not aligned")
            draws = dream["_draws"]["NOOP" if key == "no_op_accuracy" else task]
            dream_rep = bootstrap_mean(dream_loaded, population, key, draws)
            qwen_rep = bootstrap_mean(qwen_loaded, population, key, draws)
            delta = [left - right for left, right in zip(dream_rep, qwen_rep)]
            result[task][key] = {
                "mean_difference": dream["mean_std"][task][key]["mean"] - qwen["mean_std"][task][key]["mean"],
                "ci": ci(delta),
            }
    return result


def public_summary(summary: dict) -> dict:
    return {
        "seeds": summary["seeds"],
        "mean_std": summary["mean_std"],
        "bootstrap_ci": summary["bootstrap_ci"],
    }


def render_markdown(payload: dict) -> str:
    lines = ["# MemOps V2 held-out test summary", ""]
    for family in ("dream", "qwen"):
        lines.append(f"## {family}")
        block = payload["models"][family]["mean_std"]
        for task, metrics in block.items():
            lines.append(f"### {task}")
            for key, stats in metrics.items():
                ci_block = payload["models"][family]["bootstrap_ci"][task][key]
                lines.append(
                    f"- {key}: {stats['mean']:.4f} ± {stats['std']:.4f} "
                    f"(sample bootstrap 95% CI {ci_block['low']:.4f}, {ci_block['high']:.4f})"
                )
        lines.append("")
    lines.append("## Dream minus Qwen")
    for task, metrics in payload["difference"].items():
        for key, stats in metrics.items():
            lines.append(
                f"- {task} {key}: {stats['mean_difference']:.4f} "
                f"(95% CI {stats['ci']['low']:.4f}, {stats['ci']['high']:.4f})"
            )
    lines.append("")
    lines.append(
        "Seed mean and standard deviation describe variation across the three training seeds. "
        "The bootstrap interval resamples test examples with the same indices for both models, "
        "then averages the three seeds. It is not a confidence interval over a pooled 3x dataset."
    )
    return "\n".join(lines) + "\n"


def aggregate(input_dir: Path, n_boot: int, boot_seed: int) -> dict:
    dream_loaded = rows_by_seed(input_dir, "dream")
    qwen_loaded = rows_by_seed(input_dir, "qwen")
    dream = summarize_family(dream_loaded, n_boot, boot_seed)
    qwen = summarize_family(qwen_loaded, n_boot, boot_seed)
    difference = difference_ci(dream, qwen, dream_loaded, qwen_loaded, n_boot)
    return {
        "seeds": list(SEEDS),
        "n_boot": n_boot,
        "bootstrap_seed": boot_seed,
        "models": {"dream": public_summary(dream), "qwen": public_summary(qwen)},
        "difference": difference,
        "_dream": dream,
        "_qwen": qwen,
        "_dream_loaded": dream_loaded,
        "_qwen_loaded": qwen_loaded,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, default=None)
    parser.add_argument("--locked-config", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--n-boot", type=int, default=10000)
    parser.add_argument("--bootstrap-seed", type=int, default=0)
    parser.add_argument("--lock-dev-dir", type=Path, default=None)
    parser.add_argument("--audit", type=Path, default=None)
    parser.add_argument("--lock-out", type=Path, default=None)
    parser.add_argument("--git-commit", default=None)
    args = parser.parse_args()
    if args.lock_dev_dir:
        if args.audit is None or args.lock_out is None:
            raise SystemExit("--lock-dev-dir requires --audit and --lock-out")
        payload = write_locked_config(args.lock_dev_dir, args.audit, args.lock_out, args.git_commit)
        print(json.dumps({"dream_learning_rate": payload["dream_learning_rate"], "qwen_learning_rate": payload["qwen_learning_rate"], "dream_steps": payload["dream_steps"]}))
        return
    if args.input_dir is None or args.out_dir is None or args.locked_config is None:
        raise SystemExit("aggregate mode requires --input-dir, --locked-config, and --out-dir")
    payload = aggregate(args.input_dir, args.n_boot, args.bootstrap_seed)
    public = {key: value for key, value in payload.items() if not key.startswith("_")}
    public["locked_config"] = str(args.locked_config)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "test_summary.json").write_text(json.dumps(public, indent=2) + "\n", encoding="utf-8")
    (args.out_dir / "test_summary.md").write_text(render_markdown(public), encoding="utf-8")
    print(args.out_dir / "test_summary.md")


if __name__ == "__main__":
    main()
