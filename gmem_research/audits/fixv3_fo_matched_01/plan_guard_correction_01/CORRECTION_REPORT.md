# 计划文件守卫修正

冻结后的训练 pilot 因 worker 不能读取本臂 `panel/MIX.jsonl` 或 `panel/FO.jsonl` 而停在 `HOLD_TRAIN`。原冻结 worker、首错和失败现场均保留。

修正 worker 只额外允许读取本臂自己的计划文件。训练与推理算法、样本、分母和门槛不变。

训练 pilot 与 rest 均完成。MIX 2,778 次曝光、FO 924 次曝光、共享 FILL 924 对全部对齐。两端点 PEFT 摘要不同。

推理 pilot 曾被重复派发一次。第二次输出与已发布文件逐字节相同，没有覆盖已发布请求。其余 53+53 例只派发一次。两臂各 57 例、119 槽、3,648 次前向。

机械评分后，dS=−6，路由为 `STOP_FO_GUARD_REGRESSION`。`next_allowed=REPORT_ONLY`。
