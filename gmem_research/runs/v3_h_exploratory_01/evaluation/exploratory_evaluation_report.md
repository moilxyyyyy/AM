# EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — INNER_DEV_H — TRAINING_DISJOINT — DEVELOPMENT_SET_NOT_FINAL_TEST — SINGLE_SEED — NOT_FOR_FORMAL_CLAIMS

本报告是 inner_dev T2-H 上的探索性开发集诊断，不是 validation，不是正式 E2V，也不是 G2/G3 结论。

- 评估协议：`gmem-3.0-h-explore-eval-v1`
- 锁定 DLM 步数：`64`
- 语义审核：`PENDING`
- APPEND：`BLOCKED`（无注册的忠实 H 对话抽取器，不从 gold 编造）
- ALL-H 来源组：69
- INTACT-H 来源组：57
- PRIMARY-EXP-H 来源组：18
- REVIEWED-YES-FIT-H 来源组：18
- PRIMARY-EXP-H 独立来源组少于 30，只报告描述性结果，不作推断性显著结论。
- 历史 inner-dev-H v2 ledger 只保留原 provenance，不升级为 v3 `S_cert`。

## 预注册对比（描述性）

- H1-H: ODJ−ODS / new_f1; n_groups=17, n_rows=17, mean_diff=0.0000, inference=descriptive_only
- H1-AR-H: ODJ−OA / new_f1; n_groups=17, n_rows=17, mean_diff=0.0000, inference=descriptive_only
- H2-H: AD−AA / delta_f1; n_groups=18, n_rows=18, mean_diff=-0.2418, inference=descriptive_only
- FULL-H: DF−AF / delta_f1; n_groups=18, n_rows=18, mean_diff=-0.1025, inference=descriptive_only

## PRIMARY-EXP-H 写更新（V3 主分析，V1 消融）

### value_label_time_scope

- AF: n=18, valid=1.0000, delta_f1=0.1025, new_f1=0.0000, changed_em=0.0000
- DF: n=18, valid=0.2222, delta_f1=0.0000, new_f1=0.0000, changed_em=0.0000
- AA: n=18, valid=1.0000, delta_f1=0.2881, new_f1=0.0000, changed_em=0.0000
- AD: n=18, valid=0.1667, delta_f1=0.0463, new_f1=0.0000, changed_em=0.0000
- DA: n=18, valid=1.0000, delta_f1=0.1487, new_f1=0.0000, changed_em=0.0000
- DD: n=18, valid=0.1667, delta_f1=0.0000, new_f1=0.0000, changed_em=0.0000
- OA: n=18, valid=1.0000, delta_f1=0.3148, new_f1=0.0000, changed_em=0.0000
- ODJ: n=18, valid=0.1667, delta_f1=0.0463, new_f1=0.0000, changed_em=0.0000
- ODS: n=18, valid=0.0000, delta_f1=0.0000, new_f1=0.0000, changed_em=0.0000
- EMPTY: n=18, valid=1.0000, delta_f1=0.3937, new_f1=0.0000, changed_em=0.0000
- COPY: n=18, valid=1.0000, delta_f1=0.0000, new_f1=0.0000, changed_em=0.0000
- DROP: n=18, valid=1.0000, delta_f1=0.4296, new_f1=0.0000, changed_em=0.0000

### value_only

- AF: n=18, valid=1.0000, delta_f1=0.1241, new_f1=0.0000, changed_em=0.0000
- DF: n=18, valid=0.1667, delta_f1=0.0000, new_f1=0.0000, changed_em=0.0000
- AA: n=18, valid=1.0000, delta_f1=0.2418, new_f1=0.0000, changed_em=0.0000
- AD: n=18, valid=0.1111, delta_f1=0.0000, new_f1=0.0000, changed_em=0.0000
- DA: n=18, valid=0.7778, delta_f1=0.0667, new_f1=0.0000, changed_em=0.0000
- DD: n=18, valid=0.3333, delta_f1=0.0000, new_f1=0.0000, changed_em=0.0000
- OA: n=18, valid=1.0000, delta_f1=0.3148, new_f1=0.0000, changed_em=0.0000
- ODJ: n=18, valid=0.0556, delta_f1=0.0185, new_f1=0.0000, changed_em=0.0000
- ODS: n=18, valid=0.0556, delta_f1=0.0185, new_f1=0.0000, changed_em=0.0000
- EMPTY: n=18, valid=1.0000, delta_f1=0.3937, new_f1=0.0000, changed_em=0.0000
- COPY: n=18, valid=1.0000, delta_f1=0.0000, new_f1=0.0000, changed_em=0.0000
- DROP: n=18, valid=1.0000, delta_f1=0.3648, new_f1=0.0000, changed_em=0.0000

## PLAN 指标（PRIMARY-EXP-H）

### value_label_time_scope

- P-A: n=18, valid=1.0000, n_acc=0.9444, drop_em=0.8333, plan_em=0.7778
- P-D: n=18, valid=1.0000, n_acc=0.4444, drop_em=0.3333, plan_em=0.0556
- COUNT2: n=18, valid=1.0000, n_acc=0.9444, drop_em=0.1111, plan_em=0.1111
- FIXED_DROP0_N2: n=18, valid=1.0000, n_acc=0.9444, drop_em=0.1111, plan_em=0.1111

### value_only

- P-A: n=18, valid=1.0000, n_acc=0.9444, drop_em=0.7222, plan_em=0.6667
- P-D: n=18, valid=0.7778, n_acc=0.0556, drop_em=0.2222, plan_em=0.0000
- COUNT2: n=18, valid=1.0000, n_acc=0.9444, drop_em=0.1111, plan_em=0.1111
- FIXED_DROP0_N2: n=18, valid=1.0000, n_acc=0.9444, drop_em=0.1111, plan_em=0.1111

## 成本（按方法分别报告，不跨输入数直接比较吞吐）

- value_only AA: runnable=57, valid=56, gpu_seconds_sum=1288.3588, p50=18.6760, p95=41.9925, peak_mem=未记录
- value_only AD: runnable=57, valid=7, gpu_seconds_sum=1987.8492, p50=34.4675, p95=50.3141, peak_mem=未记录
- value_only AF: runnable=57, valid=56, gpu_seconds_sum=2525.0284, p50=37.5538, p95=104.3678, peak_mem=未记录
- value_only DA: runnable=57, valid=40, gpu_seconds_sum=476.1775, p50=9.8228, p95=34.1573, peak_mem=未记录
- value_only DD: runnable=57, valid=13, gpu_seconds_sum=1085.8642, p50=31.4376, p95=49.3104, peak_mem=未记录
- value_only DF: runnable=57, valid=8, gpu_seconds_sum=2464.2566, p50=43.4128, p95=59.4449, peak_mem=未记录
- value_only OA: runnable=57, valid=56, gpu_seconds_sum=1312.2018, p50=18.3873, p95=46.4910, peak_mem=未记录
- value_only ODJ: runnable=57, valid=6, gpu_seconds_sum=1990.7707, p50=34.4550, p95=50.3004, peak_mem=未记录
- value_only ODS: runnable=57, valid=9, gpu_seconds_sum=1969.9755, p50=33.4769, p95=55.0871, peak_mem=未记录
- value_only P-A: runnable=57, valid=57, gpu_seconds_sum=280.7303, p50=5.0078, p95=7.6261, peak_mem=未记录
- value_only P-D: runnable=57, valid=40, gpu_seconds_sum=1884.7535, p50=32.9926, p95=48.7696, peak_mem=未记录
- value_label_time_scope AA: runnable=57, valid=57, gpu_seconds_sum=1833.5807, p50=26.8059, p95=60.5594, peak_mem=未记录
- value_label_time_scope AD: runnable=57, valid=9, gpu_seconds_sum=1982.6900, p50=34.4914, p95=50.3862, peak_mem=未记录
- value_label_time_scope AF: runnable=57, valid=57, gpu_seconds_sum=3652.5676, p50=45.7169, p95=142.0093, peak_mem=未记录
- value_label_time_scope DA: runnable=57, valid=57, gpu_seconds_sum=1295.1927, p50=20.0690, p95=57.1107, peak_mem=未记录
- value_label_time_scope DD: runnable=57, valid=5, gpu_seconds_sum=1868.7539, p50=33.8648, p95=50.3215, peak_mem=未记录
- value_label_time_scope DF: runnable=57, valid=9, gpu_seconds_sum=3074.2552, p50=44.7372, p95=120.8128, peak_mem=未记录
- value_label_time_scope OA: runnable=57, valid=57, gpu_seconds_sum=1943.6290, p50=29.1549, p95=64.2781, peak_mem=未记录
- value_label_time_scope ODJ: runnable=57, valid=7, gpu_seconds_sum=2821.1570, p50=39.0864, p95=132.6490, peak_mem=未记录
- value_label_time_scope ODS: runnable=57, valid=0, gpu_seconds_sum=2535.4876, p50=38.0624, p95=120.5361, peak_mem=未记录
- value_label_time_scope P-A: runnable=57, valid=57, gpu_seconds_sum=286.3343, p50=5.0691, p95=7.8028, peak_mem=未记录
- value_label_time_scope P-D: runnable=57, valid=57, gpu_seconds_sum=2351.1757, p50=35.4269, p95=96.2226, peak_mem=未记录

## 限制

- 单 seed，开发集，探索性训练使用 `S_assumed`，不是正式 `S_cert`。
- 语义 New-F1 / Unsupported / Contradiction 未完成。
- 双 GPU 评估只改变墙钟调度；峰值显存未逐调用记录。
- 不得据此声称 DLM 优于 AR，或 H 视图已经通过正式证据审核。
