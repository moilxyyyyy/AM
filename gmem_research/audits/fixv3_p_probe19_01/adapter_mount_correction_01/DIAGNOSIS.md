# HOLD_IMPL 诊断

原冻结入口 `dispatch --phase pilot` 启动两名 worker。模型加载完成后，冻结 `worker.py` 第 86 行执行：

```python
model = PeftModel.from_pretrained(backend.model, endpoint["adapter_dir"], is_trainable=False)
```

`L/locks/endpoints.json` 中 `endpoints.FIX.adapter_dir` 是相对路径 `experiment_artifacts/ab_maskfix_b13/train/FIX/adapter`。worker 的 cwd 是 `gmem_research`，该相对路径不存在。PEFT 把它当成仓库 ID，两名 worker 都以退出码 20 结束。原错误保存在 `U/runtime/w-5c10200c/error.txt` 与 `U/runtime/w-e20e93de/error.txt`。没有发布任何 `D/requests`。

同一冻结 worker 第 90 行读取 `endpoint["adapter_tensors_digest"]`。该锁文件的实际键是 `tensors_digest`，值为 `b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57`。历史 Fixed19 worker 使用 `root / endpoint["adapter_dir"]` 和 `endpoint["tensors_digest"]`。

原冻结 `worker.py`、`dispatch.py`、`live.py`、protocol 与 `HOLD_IMPL` 状态保持不改。修正只放在本目录的 `worker_fixed.py` 与 `dispatch_fixed.py`。修正范围仅限按仓库根解析已锁定的 FIX 适配器路径，并按锁文件实键核挂载摘要。探针算法、盲票据、位置表、样本和门槛不变。
