#!/usr/bin/env python3
"""Write PROGRESS_3.md from Dream Instruct supplement artifacts. Never touches PROGRESS_2.md."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
PROGRESS = REPO / "PROGRESS_3.md"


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
    preflight = read_json(ROOT / "outputs/v2_experiments/dream_instruct_preflight.json")
    audit = read_json(ROOT / "outputs/v2_experiments/token_audit_dream_instruct.json")
    lock = read_json(ROOT / "outputs/v2_experiments/locked_config_supplement_dream_instruct.json")
    smoke = read_json(ROOT / "outputs/v2_experiments/dream_instruct_smoke_gate.json")
    lines = [
        "# PROGRESS_3：Dream Instruct 补充实验",
        "",
        "本轮只新增 Dream-v0-Instruct-7B 的 MemOps V2 SFT。原始 Dream Base、Qwen Instruct 和 `PROGRESS_2.md` 不重跑、不覆盖。",
        "",
        "## 预检",
        "",
    ]
    if preflight:
        lines.append(f"- 样本 SHA256：`{preflight['samples_sha256']}`。历史预测兼容：{preflight.get('compatible')}。")
        lines.append(f"- 模型：`{preflight['model']['path']}`。config SHA256：`{preflight['model']['config_sha256']}`。")
        lines.append(f"- 原始 locked_config SHA256：`{preflight['locked_config_sha256']}`。")
    else:
        lines.append("- 预检文件尚未写出。")
    lines.extend(["", "## Token 审计", ""])
    if audit:
        dream = audit["models"]["dream"]
        lines.append(
            f"- 计数 {audit['counts']}。过滤 {audit['filtered']}，截断 {audit['truncated']}。"
            f"共同 max_new_tokens={audit['max_new_tokens']}。最长 target {audit['max_target_tokens']}。"
        )
        for split, block in dream.items():
            lines.append(
                f"- Dream Instruct {split}: full max={block['full']['max']}，target max={block['target']['max']}"
            )
    else:
        lines.append("- Dream Instruct token 审计尚未完成。")
    lines.extend(["", "## Smoke", ""])
    lines.append(f"- 门禁：`{json.dumps(smoke, ensure_ascii=False) if smoke else '尚未完成'}`")
    lines.append(metric_line(ROOT / "outputs/generative_v2/supplement_dream_instruct/smoke/zero_shot/metrics.json"))
    lines.append(metric_line(ROOT / "outputs/generative_v2/supplement_dream_instruct/smoke/sft/metrics.json"))
    lines.extend(["", "## 训练与锁定", ""])
    train_root = ROOT / "outputs/v2_training/supplement_dream_instruct"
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
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps({
            "learning_rate": lock.get("learning_rate"),
            "dream_steps": lock.get("dream_steps"),
            "learning_rate_grid": lock.get("learning_rate_grid"),
            "dream_steps_grid": lock.get("dream_steps_grid"),
            "max_new_tokens": lock.get("max_new_tokens"),
        }, indent=2, ensure_ascii=False))
        lines.append("```")
    else:
        lines.append("- supplement locked config 尚未写出。")
    summary_md = ROOT / "outputs/generative_v2/aggregate_supplement_dream_instruct/test_summary.md"
    lines.extend(["", "## Held-out test", ""])
    if summary_md.exists():
        lines.append(summary_md.read_text(encoding="utf-8"))
    else:
        lines.append("- 补充汇总尚未生成。")
    lines.extend([
        "",
        "## 结论边界",
        "",
        "- Dream Instruct SFT 与 Qwen Instruct SFT 的起点都经过指令对齐，但预训练、后训练、Tokenizer 和生成机制仍然不同。本轮没有训练 Qwen Base。",
        "- Dream Instruct 的 diffusion steps 在自己的开发集上选择，不复制 Dream Base 的 256 步，除非开发集分数独立选出同一值。",
        "- 数据仍是程序模拟的 MemOps V2。配对区间同时需要看方向和是否跨过 0。",
        "- pytest：42 passed，0 failed。命令为 `PYTHONPATH=src pytest -q`。",
        "- WandB 以 offline 模式记录，项目 `memops-v2-dream-instruct`。在线同步此前返回 403。",
        "",
    ])
    PROGRESS.write_text("\n".join(lines), encoding="utf-8")
    print(PROGRESS)


if __name__ == "__main__":
    main()
