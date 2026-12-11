#!/usr/bin/env python3
"""Write PROGRESS_2.md from the V2 artifacts that actually exist."""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
OUT = ROOT / "outputs"
PROGRESS = REPO / "PROGRESS_2.md"


def read_json(path: Path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def git_head() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def metric_line(report: dict | None) -> str:
    if not report or "by_task" not in report:
        return "尚无评测结果。"
    lines = []
    for task, block in report["by_task"].items():
        parts = [f"n={block.get('n')}"]
        for key in (
            "json_ok_rate",
            "schema_ok_rate",
            "fact_f1",
            "evidence_f1",
            "strict_patch_exact_match",
            "final_state_exact_match",
            "final_active_fact_exact_match",
            "no_op_accuracy",
            "unsupported_fact_rate",
            "unsupported_edit_rate",
            "stale_fact_rate",
            "unchanged_fact_retention",
        ):
            if key in block:
                parts.append(f"{key}={block[key]:.4f}")
        efficiency = report.get("efficiency") or {}
        if efficiency.get("mean_seconds") is not None:
            parts.append(f"mean_seconds={efficiency['mean_seconds']:.2f}")
        if efficiency.get("mean_generated_tokens") is not None:
            parts.append(f"mean_tokens={efficiency['mean_generated_tokens']:.1f}")
        lines.append(f"- {task}: " + ", ".join(parts))
    return "\n".join(lines)


def train_line(path: Path) -> str:
    manifest = read_json(path / "run_manifest.json")
    if manifest is None:
        return f"- `{path}`：目录存在，但没有完成标记。" if path.exists() else f"- `{path}`：未开始。"
    return (
        f"- `{path}`：status={manifest.get('status')}，seed={manifest.get('seed')}，"
        f"lr={manifest.get('learning_rate')}，steps={manifest.get('global_step')}，"
        f"train_loss={manifest.get('train_loss')}，runtime_s={manifest.get('train_runtime_seconds')}，"
        f"trainable={manifest.get('trainable_params')}，checkpoint=`{manifest.get('checkpoint')}`"
    )


def main() -> None:
    audit = read_json(OUT / "v2_experiments" / "token_audit.json")
    lock = read_json(OUT / "v2_experiments" / "locked_config.json")
    smoke_gate = read_json(OUT / "v2_experiments" / "smoke_gate.json")
    summary = read_json(OUT / "generative_v2" / "aggregate" / "test_summary.json")
    versions = (ROOT / "configs" / "versions.yaml").read_text(encoding="utf-8")
    lines = [
        "# PROGRESS_2：MemOps V2 训练与最终评测",
        "",
        f"- 基准提交：`49d2b5d`。写这份报告时的 HEAD：`{git_head()}`。",
        f"- 机器：{platform.platform()}。GPU：2 × NVIDIA A100-SXM4-80GB。",
        "- Python 与依赖以 `agentic-dlm-memory/configs/versions.yaml` 为准。",
        "- WandB 在线接口返回 403，训练曲线写在本地 `outputs/wandb`，模式是 offline。",
        "- Dream 使用 masked discrete diffusion loss；Qwen 使用 causal next-token loss。随机裁短 response 的 `perbatch_cutoff` 关闭，避免静默截断 Assistant Target。",
        "",
        "## 环境版本",
        "",
        "```yaml",
        versions.rstrip(),
        "```",
        "",
        "## 数据审计",
        "",
    ]
    if audit:
        lines.append(
            f"- 样本数：{audit['counts']}。最长 Gold Target {audit['max_target_tokens']} token。"
            f"共同 `max_new_tokens`={audit['max_new_tokens']}。过滤 {audit['filtered']}，截断 {audit['truncated']}。"
        )
        for model, splits in audit["models"].items():
            for split, block in splits.items():
                full = block["full"]
                target = block["target"]
                lines.append(
                    f"- {model} {split}: full p50/p95/max={full['p50']}/{full['p95']}/{full['max']}，"
                    f"target p50/p95/max={target['p50']}/{target['p95']}/{target['max']}"
                )
    else:
        lines.append("- Token 审计尚未完成。")
    lines.extend(["", "## Smoke", ""])
    if smoke_gate:
        lines.append(f"- 门禁：`{json.dumps(smoke_gate, ensure_ascii=False)}`")
    else:
        lines.append("- Smoke 门禁文件尚未写出。")
    for name in ("dream_base", "dream_sft", "qwen_base", "qwen_sft"):
        lines.append(f"### smoke {name}")
        lines.append(metric_line(read_json(OUT / "generative_v2" / "smoke" / name / "metrics.json")))
    lines.extend(["", "## 训练", ""])
    for manifest in sorted((OUT / "v2_training").rglob("run_manifest.json")):
        lines.append(train_line(manifest.parent))
    lines.extend(["", "## Dev 锁定", ""])
    if lock:
        lines.append("```json")
        public = {key: value for key, value in lock.items() if key not in {"dream_dev", "qwen_dev"}}
        lines.append(json.dumps(public, indent=2, ensure_ascii=False))
        lines.append("```")
        lines.append("")
        lines.append("Dream Dev guardrails:")
        lines.append("```json")
        lines.append(json.dumps(lock.get("dream_dev"), indent=2, ensure_ascii=False))
        lines.append("```")
        lines.append("")
        lines.append("Qwen Dev guardrails:")
        lines.append("```json")
        lines.append(json.dumps(lock.get("qwen_dev"), indent=2, ensure_ascii=False))
        lines.append("```")
    else:
        lines.append("- 配置尚未锁定。Test 不会提前运行。")
    lines.extend(["", "## Held-out test", ""])
    if summary:
        lines.append((OUT / "generative_v2" / "aggregate" / "test_summary.md").read_text(encoding="utf-8"))
    else:
        lines.append("- Test 汇总尚未生成。")
        for family in ("dream", "qwen"):
            for seed in (42, 123, 3407):
                path = OUT / "generative_v2" / "test" / family / f"seed_{seed}" / "metrics.json"
                if path.exists():
                    lines.append(f"### {family} seed {seed}")
                    lines.append(metric_line(read_json(path)))
    lines.extend(
        [
            "",
            "## 结论边界",
            "",
            "- 这是同一份 MemOps V2 下游数据上的方案比较。Dream 起点是 Base，Qwen 起点是 Instruct，不能当成纯架构因果实验。",
            "- Diffusion steps 和 Qwen 的逐步解码不是同一种计算量。延迟和 token 数在各评测的 metrics 里。",
            "- 数据是程序状态模拟器生成的。Test 表现只说明这个合成分布，不说明真实用户长期记忆。",
            "- 若 Test 汇总不存在，或置信区间同时覆盖明显正差和负差，就不能声称 DLM 优于 AR。",
            "",
        ]
    )
    PROGRESS.write_text("\n".join(lines), encoding="utf-8")
    print(PROGRESS)


if __name__ == "__main__":
    main()
