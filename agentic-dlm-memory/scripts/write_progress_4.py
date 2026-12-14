#!/usr/bin/env python3
"""Write PROGRESS_4.md from the Qwen Base supplement. Does not touch earlier progress files."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
PROGRESS = REPO / "PROGRESS_4.md"


def read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def metric_line(path: Path) -> str:
    report = read_json(path)
    if not report:
        return f"- `{path}`：尚未完成。"
    lines = []
    for task, block in report.get("by_task", {}).items():
        lines.append(
            f"- {task}: n={block.get('n')} json={block.get('json_ok_rate')} schema={block.get('schema_ok_rate')} "
            f"fact_f1={block.get('fact_f1')} evidence_f1={block.get('evidence_f1')} "
            f"strict_patch={block.get('strict_patch_exact_match')} final_state={block.get('final_state_exact_match')}"
        )
    return "\n".join(lines)


def main() -> None:
    preflight = read_json(ROOT / "outputs/v2_experiments/qwen_base_preflight.json")
    audit = read_json(ROOT / "outputs/v2_experiments/token_audit_qwen_base.json")
    lock = read_json(ROOT / "outputs/v2_experiments/locked_config_supplement_qwen_base.json")
    smoke = read_json(ROOT / "outputs/v2_experiments/qwen_base_smoke_gate.json")
    lines = [
        "# PROGRESS_4：Qwen Base 补充实验",
        "",
        "本轮新增 Qwen2.5-7B → MemOps V2 SFT，训练预算和贪心解码与原先 Qwen2.5-7B-Instruct SFT 相同。",
        "Dream Base、Dream Instruct、Qwen Instruct 以及 PROGRESS_2.md、PROGRESS_3.md 不重跑、不覆盖。",
        "",
        "## 预检",
        "",
    ]
    if preflight:
        lines.append(f"- 样本 SHA256：`{preflight['samples_sha256']}`。兼容：{preflight.get('compatible')}。")
        lines.append(f"- 模型：`{preflight['model']['path']}`。config SHA256：`{preflight['model']['config_sha256']}`。")
        lines.append(f"- 原始 locked_config SHA256：`{preflight['locked_config_sha256']}`。")
    else:
        lines.append("- 预检文件尚未写出。")
    lines.extend(["", "## Token 审计", ""])
    if audit:
        qwen = audit["models"]["qwen"]
        lines.append(
            f"- 计数 {audit['counts']}。过滤 {audit['filtered']}，截断 {audit['truncated']}。"
            f"共同 max_new_tokens={audit['max_new_tokens']}。最长 target {audit['max_target_tokens']}。"
        )
        for split, block in qwen.items():
            lines.append(f"- Qwen Base {split}: full max={block['full']['max']}，target max={block['target']['max']}")
    else:
        lines.append("- Qwen Base token 审计尚未完成。")
    lines.extend(["", "## Smoke", ""])
    lines.append(f"- 门禁：`{json.dumps(smoke, ensure_ascii=False) if smoke else '尚未完成'}`")
    lines.append(metric_line(ROOT / "outputs/generative_v2/supplement_qwen_base/smoke/zero_shot/metrics.json"))
    lines.append(metric_line(ROOT / "outputs/generative_v2/supplement_qwen_base/smoke/sft/metrics.json"))
    lines.extend(["", "## 训练与锁定", ""])
    train_root = ROOT / "outputs/v2_training/supplement_qwen_base"
    if train_root.exists():
        for manifest_path in sorted(train_root.rglob("run_manifest.json")):
            manifest = read_json(manifest_path)
            lines.append(
                f"- `{manifest_path.parent.relative_to(ROOT)}`：status={manifest.get('status')} "
                f"lr={manifest.get('learning_rate')} loss={manifest.get('train_loss')} "
                f"steps={manifest.get('global_step')} runtime_s={manifest.get('train_runtime_seconds')} "
                f"peak_mib={manifest.get('peak_gpu_memory_mib')}"
            )
    if lock:
        lines.extend(["", "```json", json.dumps({
            "learning_rate": lock.get("learning_rate"),
            "learning_rate_grid": lock.get("learning_rate_grid"),
            "decode": lock.get("decode"),
            "max_new_tokens": lock.get("max_new_tokens"),
        }, indent=2, ensure_ascii=False), "```"])
    else:
        lines.append("- supplement locked config 尚未写出。")
    summary_md = ROOT / "outputs/generative_v2/aggregate_supplement_qwen_base/test_summary.md"
    lines.extend(["", "## Held-out test", ""])
    if summary_md.exists():
        lines.append(summary_md.read_text(encoding="utf-8"))
    else:
        lines.append("- 补充汇总尚未生成。")
    lines.extend([
        "",
        "## 结论边界",
        "",
        "- 2×2 对照的训练数据、Epoch、有效 Batch、LoRA 和 max_new_tokens 相同。Dream 用 masked diffusion，Qwen 用 causal next-token loss，Qwen 解码是贪心。",
        "- Qwen Base 与 Qwen Instruct 的预训练和后训练不同。这组差分离的是初始化，不是同一个权重的两种解码。",
        "- 数据仍是程序模拟的 MemOps V2。",
        "",
    ])
    PROGRESS.write_text("\n".join(lines), encoding="utf-8")
    print(PROGRESS)


if __name__ == "__main__":
    main()
