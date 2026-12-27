# 适配器挂载修正

原冻结 CLI 的 pilot 停在 `HOLD_IMPL`。冻结 worker 把相对适配器路径交给 PEFT，且读取了锁文件中不存在的 `adapter_tensors_digest`。原 `HOLD_IMPL`、冻结 worker 和首错均保留。

修正 worker 只做两件事：按仓库根解析已锁定的 FIX 适配器，并按 `tensors_digest` 核挂载摘要。探针算法、盲面板、位置表和样本不变。

首批 #42、#19 的修正 worker 退出码为 0，挂载摘要为 `b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57`。发布前独立验收通过。#42 的 top1 为 `[2, 90979, 90979, 2]`。首次发布检查因守卫拒绝读取 `gmem.egg-info/entry_points.txt` 而未发布；该拒绝未改写已完成输出，来源没有重跑。随后把该元数据目录加入修正 worker 的只读名单，其余 12 例守卫拒绝为空。

全量 14 例、1,410 次前向、72 行词表分数已独立复核。研究路由为 `MIXED_OR_UNRESOLVED`，`next_allowed=REPORT_ONLY`。
