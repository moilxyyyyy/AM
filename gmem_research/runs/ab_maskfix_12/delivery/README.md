# ab_maskfix_12 · A0/A1 复审材料

EXPLORATORY_ONLY · T2_H · S_ASSUMED · OUTPUT_REVIEW_ONLY · INNER_DEV · SINGLE_SEED · NOT_FOR_FORMAL_CLAIMS

任务书：`CURSOR_TASK_DLM_Memory_AB_MaskFix_AIReview_v1.3.md`（仓库根）。本轮只做目录迁移、A0、A1 和交付。

## 路径（相对仓库根）

| 路径 | 用途 |
|---|---|
| gmem_research/runs/ab_maskfix_12/delivery/AB_A0_A1_REVIEW_REPORT.md | 复审报告 |
| .../delivery/OPEN_ISSUES.md | 限制、解释、待决定事项 |
| .../delivery/path_migration.json | 857 个文件的旧新路径、模式、blob、SHA256 |
| .../delivery/artifact_inventory.tsv | 应交与排除清单 |
| .../delivery/work_manifest.sha256、manifest.sha256 | 工作载荷清单与总校验 |
| .../locks/ | source、panel、parity、budget 锁 |
| .../audit/ | 资格汇总、parity、归档对账、MASK 报告与分组 CSV、修复 diff |
| .../tests/、logs/ | 红测日志、junit、命令与退出码 |
| experiment_artifacts/ab_maskfix_12/source/qualification.jsonl | 逐来源 I/F、keep、原因、摘要 |
| .../freeze/train.jsonl、eval_panel.json | 共享训练行与评估集合 |
| .../audit/masks.jsonl | 2778 次曝光逐条记录 |
| .../audit/witnesses.json | 每类见证逐位置表 |
| .../audit/step_reconciliation.jsonl | 两臂各 174 步对账 |
| .../archive/requests.jsonl | 历史 285 条请求对账 |
| gmem_research/src/gmem/ab/、tests/ab/ | 实现与测试 |

## 重放（仅 CPU）

需要本地 Qwen2.5-7B-Instruct 与 iLLaDA-8B-Instruct 快照（只用 tokenizer 与文件哈希），以及未入库的两个历史 adapter 权重（只做 SHA256）。模型指纹见 `env/model_fingerprints.json`。

```bash
cd gmem_research
scripts/ab_run_a0a1.sh tests preflight sources parity mask archive report verify status
python scripts/ab_guarded_pytest.py -q tests
```

缺少 adapter 权重时 parity 会报 HOLD_PARITY，这是预期行为。

## 限制

- 不是 A2 评审，不含任何真实审核包、训练、推理或 GPU 使用。
- S 是研究假设（`S_assumed`），不是审核结论。
- inner_dev 是开发集。
- 源码回放与计数链一致，不等于历史输入已被直接观察到。
