# HOLD_REPLAY 诊断

调用链：

`python -m gmem.fixv3_fixed19 verify pilot`
→ `gmem_research/src/gmem/fixv3_fixed19/__main__.py` 第 168 行 `verify_scope`
→ `gmem_research/src/gmem/fixv3_fixed19/replay.py` `verify_pair`
→ 第 92–93 行

```python
for t in range(t_star):
    require(... and j0[t]["z_sha256"] == t1[t]["z_sha256"], "HOLD_REPLAY", f"prefix seq {seq} t {t+1}")
```

`range(t_star)` 包含下标 `t_star - 1`，也就是干预轮本身。seq 2 的 `t_star` 为 5，因此报错 `prefix seq 2 t 5`。该判断比较的是两臂第 5 轮的 `x_sha256`、`rank`、`commits`、`y_sha256` 和 `z_sha256`。

独立核对 seq 2、3：干预轮之前两臂 `z` 相同；第 5 轮 `x`、`rank`、`commits`、`y` 相同，`z` 不同。第 5 轮自然提交和顾问给出的第 5、6 轮记录一致。位置表摘要仍为 `7cdfbbe292ec659186213bde15c6f3febbab5dcfcb54e10dfd95576a724644b4`。冻结文件与代码提交 `f6a1dfe` 一致。未发现生成算法、位置表或历史 token 回灌错误。

原冻结 `replay.py` 保持不改。修正只放在本目录的 `replay_fixed.py`。
