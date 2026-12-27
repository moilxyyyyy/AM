# FIXV3_DINGO_JOINT_01

EXPLORATORY_ONLY · T2_H · S_ASSUMED · INNER_DEV · ORACLE_PLAN · SINGLE_SEED · NO_AI_REVIEW · NOT_FOR_FORMAL_CLAIMS

- 生成时间 2026-12-27T12:23:04.210+00:00；工程验收 SEALED（57 请求、119 槽、3648 轮回放通过）；唯一研究判断 **INCONCLUSIVE_REPORT_ONLY**
- B13 状态未变：status WAIT_CHANNEL、decision WAIT_REVIEW、B_J=7/57、STOP_DELIVERY。未启动 AI Review、评审注册或制包、FIX-S、训练。
- semantic=NOT_ASSESSED，coordination=NOT_ESTIMABLE，next_allowed=REPORT_ONLY。

## 1. 主表（分子；S/F 分母 57，槽与 V/U 分母 119）

| 方法 | item_ok 槽 | legacy 组 | S | 严格组内槽 | V | U | F | U_clean | F_clean | 参考逐值相交 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FIX-J | 30 | 7 | 7 | 14 | 13 | 13 | 6 | 13 | 6 | 1 |
| CLOSE | 98 | 44 | 44 | 92 | 89 | 85 | 37 | 85 | 37 | 1 |
| CLOSE_REGEX | 98 | 39 | 39 | 81 | 78 | 75 | 33 | 75 | 33 | 1 |
| FIX-J+DINGO | 119 | 57 | 48 | 102 | 98 | 96 | 42 | 96 | 42 | 0 |
| AR | 119 | 57 | 57 | 119 | 117 | 115 | 53 | 115 | 53 | 1 |

- DGO 的 B 描述值 17/19（不套用 B13 的 0.30 触发器）。

配对差值与 95% 区间（57 来源，PCG64(2701)，10000 次）：

- FIX-J+DINGO-AR: F -0.1930 [-0.3333, -0.0526]；F_clean -0.1930 [-0.3333, -0.0526]；U -0.1597 [-0.2672, -0.0598]；U_clean -0.1597 [-0.2672, -0.0598]；strict -0.1579 [-0.2632, -0.0702]
- FIX-J+DINGO-CLOSE: F +0.0877 [-0.0175, +0.1930]；F_clean +0.0877 [-0.0175, +0.1930]；U +0.0924 [+0.0165, +0.1803]；U_clean +0.0924 [+0.0165, +0.1803]；strict +0.0702 [+0.0175, +0.1404]
- FIX-J+DINGO-FIX-J: F +0.6316 [+0.4912, +0.7544]；F_clean +0.6316 [+0.4912, +0.7544]；U +0.6975 [+0.5798, +0.8067]；U_clean +0.6975 [+0.5798, +0.8067]；strict +0.7193 [+0.5965, +0.8246]

- 判定输入 {'F_clean': 42, 'S': 48, 'U_clean': 96, 'ci_F_clean_low': -0.01754385964912286, 'ci_U_clean_low': 0.016528925619834767}

## 2. 分层与文本诊断

- 原 J 槽分层 {'A': 30, 'B': 50, 'C': 18, 'D': 3, 'E': 18, 'E17': 17}
- 空白、重复、旧值、短残片：FIX-J dup=1 keep=0 drop_copy=0 short=0；CLOSE dup=3 keep=4 drop_copy=2 short=0；FIX-J+DINGO dup=4 keep=2 drop_copy=0 short=13；AR dup=2 keep=2 drop_copy=1 short=0
- 图接受槽 119/119；图与文本正则不一致 0

## 3. 轨迹、首轮与成本

- 首轮对照：57 组、181 个首次揭示，不一致 0 组
- 回放 PASS；投影改写合计 434 次
- DGO {'forwards': 7296, 'input_positions': 29490944, 'decode_calls': 7616, 'seconds_sum': 8013.925, 'seconds_p50': 144.37, 'seconds_p95': 198.116, 'request_peak_allocated_mib': 17317.8359375, 'request_peak_reserved_mib': 25762.0}；J 参照 {'forwards': 3648, 'input_positions': 14745472, 'seconds_sum': 1980.514}
- GPU 计量 {'gpu_wall_seconds': 15889.638, 'gpu_elapsed_seconds': 7945.749, 'by_device': {'GPU-6a3685b4-f894-6fbd-6d09-b0c4280749bb': 7944.795, 'GPU-e7a5fb8e-8d9f-11c1-c3f6-f02150fd152a': 7944.843}, 'meter_incomplete': True, 'sessions': 18}；启动 18 次；失败尝试 12；启动时外部占用 ['NOT_OBSERVED', 'OBSERVED']
- worker [{'attempt': 'w-22088d08-0', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 2}, {'attempt': 'w-22088d08-1', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 2}, {'attempt': 'w-32f7d74d-0', 'status': 'OK', 'generated': 28, 'process_peak_allocated_mib': 17317.8359375, 'smoke_backend': ['triton'], 'denied': 0}, {'attempt': 'w-32f7d74d-1', 'status': 'OK', 'generated': 29, 'process_peak_allocated_mib': 16987.1845703125, 'smoke_backend': ['triton'], 'denied': 0}, {'attempt': 'w-9fe5e50a-0', 'status': 'OK', 'generated': 29, 'process_peak_allocated_mib': 16987.1845703125, 'smoke_backend': ['triton'], 'denied': 0}, {'attempt': 'w-9fe5e50a-1', 'status': 'OK', 'generated': 28, 'process_peak_allocated_mib': 17317.8359375, 'smoke_backend': ['triton'], 'denied': 0}, {'attempt': 'w-a4d37256-0', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 4}, {'attempt': 'w-a4d37256-1', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 4}, {'attempt': 'w-b7168c7b-0', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 1}, {'attempt': 'w-b7168c7b-1', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 1}, {'attempt': 'w-dbde8c90-0', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': ['triton'], 'denied': 1}, {'attempt': 'w-dbde8c90-1', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': ['triton'], 'denied': 1}, {'attempt': 'w-e384c17c-0', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 1}, {'attempt': 'w-e384c17c-1', 'status': 'VIOLATION', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 1}, {'attempt': 'w-ee973586-0', 'status': 'HOLD_IMPL', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 0}, {'attempt': 'w-ee973586-1', 'status': 'HOLD_IMPL', 'generated': None, 'process_peak_allocated_mib': None, 'smoke_backend': None, 'denied': 0}]

| 轮 | 累计揭示 | 累计改写 | 累计被改写位置 |
|---:|---:|---:|---:|
| 1 | 181 | 0 | 0 |
| 8 | 1448 | 19 | 19 |
| 16 | 2896 | 19 | 19 |
| 32 | 5792 | 19 | 19 |
| 48 | 8608 | 60 | 59 |
| 56 | 10016 | 146 | 138 |
| 60 | 10720 | 234 | 210 |
| 64 | 11424 | 434 | 375 |

## 4. 相对 CLOSE 的翻转与变化来源

- 严格合法性翻转 4 组：seq 2 0->1, seq 8 0->1, seq 11 0->1, seq 29 0->1
- U_clean 或 F_clean 改变 12 组：seq 2 ΔU +2 ΔF +1, seq 4 ΔU -1 ΔF -1, seq 8 ΔU +2 ΔF +0, seq 10 ΔU -1 ΔF -1, seq 11 ΔU +3 ΔF +1, seq 13 ΔU +1 ΔF +1, seq 21 ΔU +1 ΔF +1, seq 23 ΔU -1 ΔF -1, seq 25 ΔU +1 ΔF +1, seq 29 ΔU +2 ΔF +1, seq 38 ΔU +1 ΔF +1, seq 45 ΔU +1 ΔF +1

## 5. 局限

- 旧数据已用于方案选择；无等算力对照；无语义判定；无独立测试集；未保存完整 logits，回放只验证记录与路径可行性；父文件完整性见 parent_before/after；结论只针对“多一次前向并逐槽投影”的整体方案。
- 封存摘要 derived_sha256=3df886451bf90418a3871045197e4c038382300164dcb9f05fe90b7f61d0a5fe
