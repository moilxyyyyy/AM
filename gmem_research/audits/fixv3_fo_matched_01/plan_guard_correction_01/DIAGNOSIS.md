# HOLD_TRAIN 诊断

冻结后的 `dispatch --phase train-pilot` 启动两名 worker。守卫安装后，worker 读取票据中的计划路径：

- MIX：`experiment_artifacts/fixv3_fo_matched_01/panel/MIX.jsonl`
- FO：`experiment_artifacts/fixv3_fo_matched_01/panel/FO.jsonl`

冻结 `worker.py` 的只读名单包含投影、掩码和盲输入，但不包含本臂计划文件。两名 worker 都以 `PermissionError` 和退出码 20 结束。模型没有加载，也没有写出训练日志。

原冻结 `worker.py`、`dispatch.py`、protocol 和 `HOLD_TRAIN` 现场保持不改。修正只放在本目录。修正 worker 只额外允许读取本臂自己的计划文件，不允许读取对侧计划、gold 或历史预测。
