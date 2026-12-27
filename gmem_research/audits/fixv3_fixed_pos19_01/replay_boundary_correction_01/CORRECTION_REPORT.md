# FIXV3_FIXED_POS19_01 回放边界补正

- original_verify_pilot = HOLD_REPLAY
- supplemental_verify_pilot = PASS
- replay_boundary_correction = PASS
- engineering = SEALED_WITH_DOCUMENTED_CORRECTION
- semantic = NOT_ASSESSED
- coordination = NOT_ESTIMABLE
- next_allowed = REPORT_ONLY

## 原错误

`verify pilot` 调用冻结的 `replay.py` 第 92–93 行。`for t in range(t_star)` 包含干预轮，并要求两臂 `z_sha256` 相同。seq 2 的 `t_star` 为 5，因此报 `HOLD_REPLAY: prefix seq 2 t 5`。

干预轮两臂的 `x`、`rank`、`commits`、`y` 相同。Fixed-T1 按协议把位置 `p` 从 220 改为 2，所以 `z` 必须不同。原状态、`first_error`、命令日志和两个 pilot 请求均保持原字节。

## 补正

冻结的 `replay.py`、`engine.py`、`worker.py` 未修改。本目录的 `replay_fixed.py` 复用原单臂回放，只把共同前缀改成：

- `t < t_star`：两臂 `x`、`rank`、`commits`、`y`、`z` 相同，edits 为空。
- `t == t_star`：从画布重建，两臂 `z` 只在 `p` 相差一个 ID，220 变为 2。
- `t > t_star`：位置表和 MASK 集合相同，不再要求两臂 token 相同。

## 结果

两个 pilot 请求补正前后 SHA256 不变。19 对全量回放通过。研究分流为 `PERSISTENT_UNDER_FIXED_POSITIONS`，K 上 S/C/L = 2/12/0。
