"""Audit of the historical AR/DLM training chain against the rebuilt shared table."""

from __future__ import annotations

import json
import math
import re

from gmem.ab import isolation
from gmem.ab.panel import epoch_orders, parity_problems, row_projection
from gmem.ab.provenance import git, git_blob_id, read_json, read_jsonl, sha256_bytes, sha256_file
from gmem.ab.source import load_tokenizers, special_ids
from gmem.experiment.h_explore import group_hash
from gmem.experiment.h_explore_canvas import build_example
from gmem.experiment.h_explore_loss import apply_dlm_noise, row_rng
from gmem.models.prompt_v3 import prompt_hashes

HISTORIC_ROWS_BLOB = "b592b808c74edf8bfd02ca4033ded581810ddd93"
HISTORIC_ROWS_REPO_PATH = "private_reviews/v3_h_exploratory_01/freeze/rows_value_label_time_scope.jsonl"
TRAIN_CODE_COMMIT = "d272942"
ADAPTER_SHA = {
    "ar_v3": "1f764119e12aa8b812e854d8874fba22b579a63581122e104cc9b63701fceb17",
    "illada_v3": "ebb1d86dce061ff357c168d08f8e7a487831b8fd84415e3d770683c3c267607a",
}
TRAIN_CODE = (
    "gmem_research/src/gmem/experiment/h_explore_train.py",
    "gmem_research/src/gmem/experiment/h_explore_canvas.py",
    "gmem_research/src/gmem/experiment/h_explore_loss.py",
    "gmem_research/src/gmem/experiment/h_explore.py",
    "gmem_research/src/gmem/experiment/train_load_v3.py",
)


def registered_lr(step: int, total: int = 174, base: float = 5e-5, warmup: int = 9) -> float:
    if step <= warmup:
        return base * step / warmup
    return base * 0.5 * (1.0 + math.cos(math.pi * (step - warmup) / (total - warmup)))


def replay_supervision(rows: list[dict], sources: dict, tokenizer, role: str, cfg: dict) -> list[dict]:
    """Per step cumulative supervised-token counts, following the original code path."""
    eos, mask = special_ids(tokenizer, role)
    canvases = {}
    out = []
    step = 0
    for epoch, order in enumerate(epoch_orders(len(rows))):
        total = 0
        for cursor in range(0, len(order), 16):
            batch = order[cursor : cursor + 16]
            for index in batch:
                row = rows[index]
                if index not in canvases:
                    canvases[index] = build_example(tokenizer, sources[row["uid"]], row, role, eos, mask)
                example = canvases[index]
                if role == "ar":
                    total += sum(1 for p, flag in enumerate(example["writable"]) if flag and example["weights"][p] > 0)
                else:
                    noisy = apply_dlm_noise(example, mask, row_rng(42, epoch, row["uid"], "H", row["mode"], 0), cfg)
                    total += sum(1 for p, flag in enumerate(noisy["active"]) if flag and example["weights"][p] > 0)
            step += 1
            out.append({"global_step": step, "epoch": epoch, "cursor": cursor, "real_n": len(batch), "effective_tokens": total})
    return out


def compare_metrics(replay: list[dict], metrics: list[dict]) -> dict:
    mismatches = []
    by_step = {}
    for record in metrics:
        by_step.setdefault(record["global_step"], []).append(record)
    duplicates = sorted(step for step, items in by_step.items() if len(items) > 1)
    for expected in replay:
        items = by_step.get(expected["global_step"])
        if not items:
            mismatches.append({"global_step": expected["global_step"], "problem": "missing"})
            continue
        record = items[-1]
        for key in ("epoch", "cursor", "real_n", "effective_tokens"):
            if record[key] != expected[key]:
                mismatches.append({"global_step": expected["global_step"], "field": key, "log": record[key], "replay": expected[key]})
        if abs(record["lr"] - registered_lr(expected["global_step"])) > 1e-12:
            mismatches.append({"global_step": expected["global_step"], "field": "lr"})
    return {
        "steps_replayed": len(replay),
        "steps_logged": len(by_step),
        "duplicate_steps": duplicates,
        "n_mismatch": len(mismatches),
        "first_mismatches": mismatches[:20],
        "cursor_semantics": "logged cursor is the batch start (before the step); effective_tokens includes that batch",
    }


def _swanlab_snapshot(ctx, arm: str) -> dict | None:
    info = read_json(ctx.old / "train" / arm / "swanlab.json")
    run_id = info["url"].rsplit("/", 1)[-1]
    matches = sorted((ctx.old / "swanlab").glob(f"run-*-{run_id}"))
    if not matches:
        return None
    import yaml

    config = yaml.safe_load((matches[0] / "files" / "config.yaml").read_text(encoding="utf-8"))
    meta = read_json(matches[0] / "files" / "swanlab-metadata.json")
    return {
        "run_dir": matches[0].relative_to(ctx.root).as_posix(),
        "config": {k: v.get("value") for k, v in config.items()},
        "git_at_launch": meta.get("git"),
    }


def audit_parity(ctx, rows: list[dict], sources: dict, gold: dict, table: list[dict]) -> tuple[dict, list[dict]]:
    """Return (report, per-step reconciliation rows)."""
    problems: list[str] = []
    limits: list[str] = []

    history_path = ctx.raw / "freeze" / "rows_value_label_time_scope.jsonl"
    isolation.allow(history_path)
    data = history_path.read_bytes()
    base_blob = git(ctx.root, "rev-parse", f"{ctx.cfg['base_commit']}:{HISTORIC_ROWS_REPO_PATH}")
    identity = {
        "blob_worktree": git_blob_id(data),
        "blob_base_commit": base_blob,
        "blob_expected": HISTORIC_ROWS_BLOB,
        "sha256": sha256_bytes(data),
        "bytes": len(data),
    }
    if not identity["blob_worktree"] == base_blob == HISTORIC_ROWS_BLOB:
        problems.append("historical training-row file differs from the baseline blob")
    # Only the whitelisted training fields are projected out of the historical file.
    history = [row_projection(json.loads(line)) for line in data.decode("utf-8").split("\n") if line.strip()]
    row_problems = parity_problems(history, [row_projection(r) for r in rows])
    problems.extend(row_problems[:10])

    lock = read_json(ctx.old / "locks" / "H_common.json")
    kept_fit = sorted(group_hash(r["group_key"]) for r in table if r["placement"] == "fit" and r["keep"])
    checks = {
        "h_common_group_hashes_equal": kept_fit == sorted(lock["H_common_group_hashes"]),
        "prompt_hashes_equal": prompt_hashes() == lock["prompt_hashes"],
        "input_hashes_equal": all(lock["input_sha256"][k] == ctx.cfg["source_hashes"][k] for k in ("dev_t2_input", "dev_t2_reference", "split_lock")),
        "row_count_equal": lock["row_counts"]["value_label_time_scope"]["n_rows"] == len(rows),
    }
    original_bytes = git(ctx.root, "show", f"{TRAIN_CODE_COMMIT}:gmem_research/configs/v3/h_exploratory.yaml", binary=True)
    checks["config_sha_matches_training_commit"] = sha256_bytes(original_bytes) == lock["config_sha256"]
    changed = [p for p in TRAIN_CODE if git(ctx.root, "diff", "--name-only", TRAIN_CODE_COMMIT, ctx.cfg["base_commit"], "--", p)]
    checks["training_code_unchanged_between_first_commit_and_baseline"] = not changed
    changed_now = [p for p in TRAIN_CODE if git(ctx.root, "diff", "--name-only", ctx.cfg["base_commit"], "--", p)]
    checks["training_code_unchanged_in_worktree_vs_baseline"] = not changed_now
    for name, ok in checks.items():
        if not ok:
            problems.append(f"check failed: {name}")

    tokenizers = load_tokenizers(ctx)
    by_uid = sources
    driver = (ctx.old / "train" / "driver.log").read_text(encoding="utf-8")
    arms = {}
    reconciliation = []
    for arm, role in (("ar_v3", "ar"), ("illada_v3", "illada")):
        arm_dir = ctx.old / "train" / arm
        status = read_json(arm_dir / "status.json")
        metrics = read_jsonl(arm_dir / "metrics.jsonl")
        replay = replay_supervision(rows, by_uid, tokenizers[role], role, ctx.original["training"])
        comparison = compare_metrics(replay, metrics)
        epochs = [read_json(arm_dir / f"epoch_{e}.json") for e in range(3)]
        epoch_ok = [epochs[e]["effective_tokens"] == replay[58 * (e + 1) - 1]["effective_tokens"] for e in range(3)]
        adapter_file = arm_dir / "adapter" / "adapter_model.safetensors"
        adapter_sha = sha256_file(adapter_file) if adapter_file.is_file() else None
        provenance = read_json(arm_dir / "adapter" / "provenance.json")
        adapter_config = read_json(arm_dir / "adapter" / "adapter_config.json")
        snapshot = _swanlab_snapshot(ctx, arm)
        arm_checks = {
            "status_pass_926_rows_174_updates": status["status"] == "PASS" and status["n_rows"] == 926 and status["updates"] == 174,
            "metrics_replay_exact": comparison["n_mismatch"] == 0 and comparison["steps_logged"] == 174,
            "epoch_token_totals": all(epoch_ok),
            "adapter_sha256": adapter_sha == ADAPTER_SHA[arm],
            "provenance_adapter_sha256": provenance["original_adapter_sha256"] == ADAPTER_SHA[arm],
            "adapter_config_lora": adapter_config["r"] == 16 and adapter_config["lora_alpha"] == 32 and abs(adapter_config["lora_dropout"] - 0.05) < 1e-12 and sorted(adapter_config["target_modules"]) == sorted(ctx.cfg["training"]["target_modules"]),
            "launch_snapshot_matches": bool(snapshot) and all(snapshot["config"].get(k) == v for k, v in (("seed", 42), ("epochs", 3), ("n_rows", 926), ("updates", 174), ("lr", 5e-5), ("grad_accum", 16), ("arm", arm), ("resume", False))),
            "driver_exit_zero": bool(re.search(rf"ARM {arm} exit 0", driver)),
        }
        for name, ok in arm_checks.items():
            if not ok:
                problems.append(f"{arm}: {name}")
        arms[arm] = {
            "checks": arm_checks,
            "comparison": comparison,
            "effective_tokens_by_epoch_replay": [replay[58 * (e + 1) - 1]["effective_tokens"] for e in range(3)],
            "adapter_sha256_observed": adapter_sha,
            "base_model_path": adapter_config.get("base_model_name_or_path"),
            "launch_snapshot": snapshot,
        }
        for record in replay:
            logged = [m for m in metrics if m["global_step"] == record["global_step"]]
            reconciliation.append(
                {"arm": arm, **record, "log_effective_tokens": logged[-1]["effective_tokens"] if logged else None, "log_cursor": logged[-1]["cursor"] if logged else None}
            )

    limits += [
        "历史训练代码在运行时尚未提交（SwanLab 记录的 HEAD 为 cde6f6c，探索代码首次提交于 d272942），运行期源码只能由唯一提交版本、状态文件与逐步计数链间接佐证。",
        "没有保存逐曝光的真实输入张量，历史输入内容不可直接验证。",
        "历史训练入口未在模型/PEFT 初始化前设置 torch 种子，旧 AR 与旧 iLLaDA 的 LoRA 初始化 RNG 未知。",
        "原命令行日志未单独保存；启动记录以 driver.log、SwanLab 同期配置快照和仓库调度脚本联合佐证。",
    ]
    report = {
        "status": "HOLD_PARITY" if problems else "PARITY_OK",
        "evidence_level": "RUN_CONSISTENT" if not problems else "UNVERIFIED",
        "problems": problems,
        "limits": limits,
        "historic_rows": identity,
        "n_rows": len(rows),
        "row_field_differences": len(row_problems),
        "checks": checks,
        "arms": arms,
    }
    return report, reconciliation
