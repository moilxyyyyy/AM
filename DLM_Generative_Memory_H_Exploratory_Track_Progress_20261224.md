# EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS

# H-only 探索轨道进度快照

- 快照时间：2026-12-24 16:26（UTC+8）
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
| EXP2 inner_dev T2-H 评估 | 进行中 | 非特权生成尚未全部完成，尚未评分 |
| S=128 AD FILL 旁路诊断 | 完成 | 不改 EXP2 锁定 S |
| 语义审核 | PENDING | 专用 schema/importer 未实现 |

EXP2 仍在 `tmux` 会话 `h_explore_exp2` 中运行。本快照写入时，评估还没有 `summary.json`，也还没有最终评分报告。

## 2. 数据与冻结

- 训练 split：fit / T2 / H
- 训练条件：`I=1 ∧ F=1`，S 未审核
- fit T2 来源组：385
- `I_common=309`
- `H_common=309/385`，比例 0.803
- 每臂派生训练行：926（FULL 309、PLAN 309、FILL 308）
- 排除：AR/iLLaDA overflow 各 76，非法计划 1
- `S_YES_forged=0`
- validation gold 未打开

评估 split：inner_dev / T2 / H，与 fit 来源组隔离。

| 人口 | 行数 / 来源组 |
|---|---|
| ALL-H | 69 |
| INTACT-H（`I_common=1`） | 57 |
| `I_common=0` skip | 12 |
| REVIEWED-YES-v2 | 18 |
| PRIMARY-EXP-H | 18 |

PRIMARY-EXP-H 独立来源组少于 30，即使评估完成也只做描述性比较，不作推断性显著结论。

历史 v2 审核状态计数：YES 18、NO 11、UNCLEAR 6、CONFLICT 22、UNREVIEWED 12。

## 3. 四臂训练

四个 adapter 均已完成，保存/重载 `max_abs=0.0`，token mismatch 为 0。

| 臂 | 模型 | Schema | epoch 0/1/2 mean loss | 更新次数 | GPU 秒 | SwanLab |
|---|---|---|---|---|---|---|
| AR-V1 | Qwen2.5-7B-Instruct | V1 value | 1.074 / 0.646 / 0.527 | 174 | 5674 | [h4d0qner](https://swanlab.cn/@moilxyyyyy/AM/runs/h4d0qner) |
| DLM-V1 | iLLaDA-8B-Instruct | V1 value | 4.127 / 2.982 / 2.851 | 174 | 5866 | [kqfgr23k](https://swanlab.cn/@moilxyyyyy/AM/runs/kqfgr23k) |
| AR-V3 | Qwen2.5-7B-Instruct | V3 value/label/time_scope | 0.913 / 0.582 / 0.484 | 174 | 5043 | [yafv3ug0](https://swanlab.cn/@moilxyyyyy/AM/runs/yafv3ug0) |
| DLM-V3 | iLLaDA-8B-Instruct | V3 value/label/time_scope | 4.119 / 3.079 / 2.968 | 174 | 5063 | [asvmi5ds](https://swanlab.cn/@moilxyyyyy/AM/runs/asvmi5ds) |

训练监控项目：[https://swanlab.cn/@moilxyyyyy/AM](https://swanlab.cn/@moilxyyyyy/AM)

历史训练按用户授权做了双 GPU 并行：GPU 0 跑 AR，GPU 1 跑 iLLaDA。这与当时 v1.0 第 8.1 节“依次训练”有偏差，已单独归档。v1.1 允许后续训练按同样方式分卡，但不追溯认定这次历史运行已经符合 v1.1。

权重文件保留在本机 run 目录，不进入本次 Git 提交。

## 4. 训练后审计

### 4.1 Metadata 修订

原始 checkpoint 与 adapter 权重未覆盖。修订件只补 `metadata.banner`。四臂 tensor 比对完全一致。详见：

`gmem_research/runs/v3_h_exploratory_01/audit/sft_metadata_revision_20261224/`

### 4.2 并行训练偏差

详见：

`gmem_research/runs/v3_h_exploratory_01/audit/parallel_training_protocol_deviation.md`

处理方案：保留现有权重，不以此偏差为由重训。

## 5. EXP2 评估进度

评估锁已建立：

- `evaluation/locks/h_exploratory_eval_v1.json`
- `evaluation/locks/dual_gpu_eval_schedule.json`
- `evaluation/locks/decode_steps.json`

双 GPU 评估调度：GPU 0 跑 AR，GPU 1 跑 iLLaDA。这是用户授权的墙钟加速，不改变样本、adapter、seed 或评分规则。

### 5.1 已完成

1. 评估预检与 manifest 冻结
2. AR FULL/PLAN：`ar_v1` 与 `ar_v3` 的 `AF`、`P-A` 各 69 条，共 276 条
3. DLM 步数候选：V3 `AD_S16`、`AD_S32`、`AD_S64` 各 69 条
4. 开发集步数锁定：`S=64`

`PRIMARY-EXP-H` 上 V3 `AD` 的平均 ΔF1：

| 候选 S | 平均 ΔF1 | GPU 秒 |
|---|---|---|
| 16 | 0.0 | 138.55 |
| 32 | 0.0 | 276.26 |
| 64 | 0.0463 | 553.01 |

锁定规则：最高 ΔF1；差距 ≤0.01 时取更低 GPU 秒，再取更低 S。因此锁定 `S=64`。

因为最初 DLM FULL/PLAN 暂用 `S=32`，锁定后正在按 `S=64` 重跑 `DF` / `P-D`。

### 5.2 快照时正在做

- `illada_v1` 的 S=64 `DF`/`P-D`：69/69 已完成
- `illada_v3` 的 S=64 `DF`/`P-D`：34/69
- GPU 0 在等待 DLM 重跑结束，随后才会开始 AR FILL
- 非特权结果尚未封存
- 特权方法 `OA/ODJ/ODS` 尚未开始
- 统一评分尚未开始

### 5.3 尚未完成

- 锁定 S 后的 `AA/AD/DA/DD`
- 非特权封存
- 特权 `OA/ODJ/ODS`
- `write_metrics.csv`、`pairwise.csv`、`exploratory_evaluation_report.md`
- 规则基线 `EMPTY/COPY/DROP/COUNT2` 的最终汇总
- `APPEND`：无注册的忠实 H 对话抽取器，状态为 BLOCKED，不从 gold 编造

V3 `AD_S64` 在 57 条可跑样本上合法 9 条。这只是格式合法计数，不是最终 ΔF1 结论。

## 6. 旁路诊断

### 6.1 S=128 AD FILL

用户授权的旁路对照，不是 EXP2 正式步骤。锁定 S 仍为 64。

| 方法 | 可跑样本 | 合法 | 合法率 |
|---|---|---|---|
| V3 `AD_S64` | 57 | 9 | 15.8% |
| V3 `AD_S128` | 57 | 4 | 7.0% |

详见：

`gmem_research/runs/v3_h_exploratory_01/audit/s128_ad_fill_side_diagnostic_20261224/`

### 6.2 n=1 Joint/Serial 探针

在固定计划 `{drop:[], n:1}` 上，对少量样本比较 Joint 与 Serial。该探针不中断 EXP2，也不使用 gold。结果见：

`gmem_research/runs/v3_h_exploratory_01/audit/n1_joint_serial_probe_20261224/probe.json`

## 7. 仓库内主要位置

公开、脱敏或协议工件：

- 协议：`DLM_Generative_Memory_H_Exploratory_Track_v1.0.md`、`DLM_Generative_Memory_H_Exploratory_Track_v1.1.md`
- 配置：`gmem_research/configs/v3/h_exploratory.yaml`
- 代码：`gmem_research/src/gmem/experiment/h_explore*.py`、`gmem_research/src/gmem/cli_h_explore.py`
- Run：`gmem_research/runs/v3_h_exploratory_01/`

含原文或逐条输出的仓库内私有目录：

- `private_reviews/v3_h_exploratory_01/`

本机保留、不提交的权重：

- `train/<arm>/adapter/adapter_model.safetensors`
- `train/<arm>/checkpoint.pt`
- `audit/sft_metadata_revision_20261224/**/checkpoint.pt`
- `EXP1/tmp_adapter_*`
- `train/_pre_swanlab_20261223_070538/`

## 8. 当前不能声称的事项

- 不能把本轨道写成正式 G0/G1 PASS
- 不能把 `S_assumed` 写成已审核的 `S=YES`
- 不能把 inner_dev 探索评估写成 validation 或正式 E2V
- 不能在 EXP2 评分完成前比较 DLM 与 AR
- 不能把单 seed、开发集、探索性结果写成稳定优势或正式假设成立
- 不能把 S=128 旁路结果写回 EXP2 锁定步数

## 9. 下一步

1. 等 EXP2 完成 S=64 的 DLM FULL/PLAN 重跑
2. 并行跑锁定 S 后的 FILL
3. 封存非特权输出后跑特权方法
4. 统一评分并写 `evaluation/exploratory_evaluation_report.md`
5. 语义审核继续保持 PENDING，直到专用 schema/importer 实现
