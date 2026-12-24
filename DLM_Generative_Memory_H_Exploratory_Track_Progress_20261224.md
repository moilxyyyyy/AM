# EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS

# H-only 探索轨道进度快照

- 快照时间：2026-12-24 21:30（UTC+8）
- 分支：`h-explore-s-assumed-v1`
- Run：`gmem_research/runs/v3_h_exploratory_01`
- 训练协议：`gmem-3.0-h-explore-s-assumed-v1`
- 评估协议：`gmem-3.0-h-explore-eval-v1`
- 当前执行依据：`DLM_Generative_Memory_H_Exploratory_Track_v1.1.md`
- 历史基线：`DLM_Generative_Memory_H_Exploratory_Track_v1.0.md`
- 正式配套：`DLM_Generative_Memory_Research_Plan_v3.2.md`

本文件只记录当前进度，不替代协议，也不构成正式实验结果。正式 G0/G1 保持原状态。`S_cert=NOT_REVIEWED`，训练样本只标记 `S_assumed=YES_EXPLORATORY_ONLY`。inner_dev 评估使用历史 v2 ledger，不升级为 v3 `S_cert`。

## 1. 总览

| 阶段 | 状态 | 说明 |
|---|---|---|
| EXP0 数据与隔离检查 | PASS | fit T2-H，`H_common=309/385` |
| EXP1 技术检查 | PASS | AR 与 iLLaDA 均通过；不是正式 G1 |
| 四臂探索性 SFT | PASS | seed=42，epoch=3，每臂 174 次更新 |
| SFT metadata 修订 | 完成 | 只补 banner，权重 tensor 未改 |
| 并行训练偏差归档 | 完成 | 保留权重，不重训 |
| 协议 v1.1 | 已建立 | 只修订后续训练的双 GPU 调度 |
| EXP2 inner_dev T2-H 评估 | COMPLETE | 方法已跑完并完成严格字符串评分；不是质量门禁 PASS |
| S=128 AD FILL 旁路诊断 | 完成 | 不改 EXP2 锁定 S |
| 语义审核 | PENDING | 专用 schema/importer 未实现 |

`EXP2=COMPLETE` 只表示评估锁、隔离、方法执行、封存和评分核对完成。它不是 G2/G3，也不代表研究假设成立。

## 2. 数据与冻结

- 训练 split：fit / T2 / H
- 训练条件：`I=1 ∧ F=1`，S 未审核
- fit T2 来源组：385
- `I_common=309`
- `H_common=309/385`，比例 0.803
- 每臂派生训练行：926（FULL 309、PLAN 309、FILL 308）
- validation gold 未打开

评估 split：inner_dev / T2 / H，与 fit 来源组隔离。

| 人口 | 行数 / 来源组 |
|---|---|
| ALL-H | 69 |
| INTACT-H（`I_common=1`） | 57 |
| `I_common=0` skip | 12 |
| REVIEWED-YES-v2 | 18 |
| PRIMARY-EXP-H | 18 |
| REVIEWED-YES-FIT-H | 18 |

PRIMARY-EXP-H 独立来源组少于 30，只做描述性比较，不作推断性显著结论。

## 3. 四臂训练

四个 adapter 均已完成，保存/重载 `max_abs=0.0`，token mismatch 为 0。

| 臂 | 模型 | Schema | epoch 0/1/2 mean loss | 更新次数 |
|---|---|---|---|---|
| AR-V1 | Qwen2.5-7B-Instruct | V1 value | 1.074 / 0.646 / 0.527 | 174 |
| DLM-V1 | iLLaDA-8B-Instruct | V1 value | 4.127 / 2.982 / 2.851 | 174 |
| AR-V3 | Qwen2.5-7B-Instruct | V3 value/label/time_scope | 0.913 / 0.582 / 0.484 | 174 |
| DLM-V3 | iLLaDA-8B-Instruct | V3 value/label/time_scope | 4.119 / 3.079 / 2.968 | 174 |

## 4. EXP2 结果位置

- 报告：`gmem_research/runs/v3_h_exploratory_01/evaluation/exploratory_evaluation_report.md`
- 锁定 S：64
- 非特权封存 SHA256：`b940907db93225decda314923e21ff4e162ca3708702acc46f5f4ed0fa8afa0d`
- 语义审核：PENDING
- APPEND：BLOCKED

PRIMARY-EXP-H 上 V3 描述性结果见评估报告。不得据此声称 DLM 优于 AR。

## 5. 当前不能声称的事项

- 不能把本轨道写成正式 G0/G1 PASS
- 不能把 `S_assumed` 写成已审核的 `S=YES`
- 不能把 inner_dev 探索评估写成 validation 或正式 E2V
- 不能把单 seed、开发集、探索性结果写成稳定优势或正式假设成立
- 不能把 S=128 旁路结果写回 EXP2 锁定步数

## 6. 下一步

1. 语义审核继续保持 PENDING，直到专用 schema/importer 实现
2. 正式轨道若要重跑 G0 decide，必须等用户明确授权
3. 探索权重不得进入正式主实验
