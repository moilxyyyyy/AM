# EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — SIDE_DIAGNOSTIC — S128_NOT_IN_EXP2_LOCK — NOT_FOR_FORMAL_CLAIMS

# S=128 AD FILL 旁路诊断说明

- 日期：2026-12-24
- Run：`gmem_research/runs/v3_h_exploratory_01`
- 评估协议：`DLM_Generative_Memory_H_Exploratory_Track_v1.1.md`
- 正式配套：`DLM_Generative_Memory_Research_Plan_v3.2.md`
- 性质：用户授权的旁路诊断，不是 EXP2 正式步骤

## 1. 为什么加跑

EXP2 已按协议把 DLM 步数锁定为 `S=64`。锁定依据是 `PRIMARY-EXP-H` 上 V3 `AD` 的平均 `ΔF1`：

| 候选 S | 平均 ΔF1 | GPU 秒 |
|---|---|---|
| 16 | 0.0 | 138.55 |
| 32 | 0.0 | 276.26 |
| 64 | 0.0463 | 553.01 |

用户随后询问：S=128 的 FILL 合法率是否会高于 S=64。当时 GPU 0 在等待 DLM 按锁定 S=64 重跑 FULL/PLAN，尚未开始 AR FILL。用户授权只加跑这一项对照。

## 2. 这次加跑做什么

只跑一项：

- 模型臂：`illada_v3`，即 DLM-V3
- 方法：`AD` FILL，joint
- 步数：`S=128`
- 计划：复用已经生成并缓存的同一批 V3 `P-A`
- 样本：inner_dev T2-H，69 条；`I_common=0` 记 skip
- 设备：GPU 0
- 解析与失败码：与 EXP2 的 `AD_S16/32/64` 相同

对照基线是已经完成的 V3 `AD_S64`：完整 69 条，其中可跑 57 条，合法 9 条。

## 3. 明确不做什么

- 不修改 `evaluation/locks/h_exploratory_eval_v1.json`
- 不修改已锁定的 `evaluation/locks/decode_steps.json`，锁定 S 仍为 64
- 不把 S=128 写入 EXP2 的 `predictions_raw.jsonl`
- 不重跑、不替换 S=64 的 FULL/PLAN/FILL
- 不把 S=128 纳入 EXP2 评分、pairwise 或正式报告主表
- 不打开 validation gold
- 不据此改训练权重、Prompt 或正式主实验

v1.1 第 9.4 节和 v3.2 都规定 DLM 总步数只从 `16、32、64` 中锁定。S=128 不在该候选集内。

## 4. 输出位置

公开、可追溯、不含原文：

- 本说明：`runs/v3_h_exploratory_01/audit/s128_ad_fill_side_diagnostic_20261224/README.md`
- 启动回执：`runs/v3_h_exploratory_01/audit/s128_ad_fill_side_diagnostic_20261224/launch.json`
- 结束后的脱敏汇总：`runs/v3_h_exploratory_01/audit/s128_ad_fill_side_diagnostic_20261224/summary.json`
- 运行日志：`runs/v3_h_exploratory_01/evaluation/logs/s128_ad_diag.log`

含逐条输出的原文只放仓库外：

- `private_reviews/v3_h_exploratory_01/evaluation/side_s128_ad_v3/predictions.jsonl`

脚本：`gmem_research/scripts/h_explore_s128_ad_diag.py`

## 5. 结果怎么读

结束后只比较同一批 V3 `P-A` 下的 FILL 合法率：

- `AD_S64`：已有结果
- `AD_S128`：本次旁路结果

合法率升高或降低，都只说明步数与格式成功率的关系。它不能改写 EXP2 的锁定 S，也不能作为 DLM 优于 AR 或正式假设成立的证据。

## 6. 完成后的结果

加跑已于 2026-12-24 完成。GPU 0 在 EXP2 占用该卡之前结束。锁定 S 仍为 64。

| 方法 | 可跑样本 | 合法 | 合法率 |
|---|---|---|---|
| V3 `AD_S64` | 57 | 9 | 15.8% |
| V3 `AD_S128` | 57 | 4 | 7.0% |

配对结果：两者都合法 2 条，仅 S=128 合法 2 条，仅 S=64 合法 7 条，两者都不合法 46 条。

S=128 的 FILL 合法率低于 S=64。失败码仍以 `item_schema` 为主。本结果只作为旁路诊断记录，不进入 EXP2 主评分。
脱敏汇总见同目录 `summary.json`。
