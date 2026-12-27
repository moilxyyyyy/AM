# B13_FRESH_ONLY / SHARED_GPU_AUTO_V1（EXPLORATORY_ONLY · T2_H · S_ASSUMED · OUTPUT_REVIEW_ONLY · INNER_DEV · SINGLE_SEED · NOT_FOR_FORMAL_CLAIMS）

- 生成时间 2026-12-27T08:01:46.375+00:00；stage=review；execution=WAIT_CHANNEL；next_allowed=REPORT_ONLY
- 代码 HEAD 533cd03e6d8d6e277229bb9bd338ccdfa86ad717；基线 2c95bb01a20c1577d9741aa9e0b492ce25a37bfe
- 仅说明训练漏洞与本次验证范围；不使用任何历史预测、历史分数或历史评审票。

## 1. 版本与父锁

- 父锁校验: 通过（A0_PASS / A1_PASS / PARITY_OK）。A1 证据上限 RUN_CONSISTENT。
- A0/A1 测试例外：全仓 354 通过、3 跳过、5 项被历史审核读取守卫阻止（业务断言未完成），本轮未解除守卫。
- source_lock_sha256=40f462c8b3f851371fdfd39b891efcf13baf75eb62c2228154b78e1002e26d80

## 2. 数据、公平性与训练

- H = O + H₀ + N₀ 完整保留；S_ASSUMED（S_cert=NOT_REVIEWED）。训练 926 行/309 组（FULL 309、PLAN 309、FILL 308），评估 57 组/119 项。
- 盲输入 SHA256 7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0；前缀同一性检查 {'fill_rows_checked': 308, 'rows_checked': 926}
- 首 64 曝光输入变化 42（预期 42）；双评名单 16 组（14 双槽 + 2 三槽）
- B0: TRAINABLE；变化曝光 42/64；检查 14/14
  - 逐曝光真实前向: `OUT/b0_forward_check.jsonl`（BUG4 对 old_ids，FIX4 对 fixed_ids）；logits 抽查 allclose=True max_abs=0.0312 ce_abs_diff=0.0000
- BUG4: 已完成 4 步；首步 loss 7.8854，末步 7.6687；末步 lr 2.222e-05；设备 GPU-6a3685b4-f894-6fbd-6d09-b0c4280749bb；峰值 allocated 20498 MiB
- FIX4: 已完成 4 步；首步 loss 4.2295，末步 4.5710；末步 lr 2.222e-05；设备 GPU-6a3685b4-f894-6fbd-6d09-b0c4280749bb；峰值 allocated 20498 MiB
- FIX: 已完成 174 步；首步 loss 4.2295，末步 1.4396；末步 lr 0.000e+00；设备 GPU-6a3685b4-f894-6fbd-6d09-b0c4280749bb；峰值 allocated 21404 MiB
  - 状态 ADAPTER_OK；每 epoch 监督数 [179941, 181148, 182286]；epoch 平均 loss [1.9842, 1.4373, 1.3606]
  - 复载: LoRA 张量一致=True argmax 一致=True allclose=True max_abs=0.000e+00
  - adapter_model.safetensors SHA256 ca9ba3692a67067714b1fa6f4bb00196ebc8a1e05b7ead865ea923093732aa5b
- AR: 已完成 174 步；首步 loss 1.4433，末步 0.4740；末步 lr 0.000e+00；设备 GPU-e7a5fb8e-8d9f-11c1-c3f6-f02150fd152a；峰值 allocated 20673 MiB
  - 状态 ADAPTER_OK；每 epoch 监督数 [58469, 58469, 58469]；epoch 平均 loss [0.9134, 0.5822, 0.4842]
  - 复载: LoRA 张量一致=True argmax 一致=True allclose=True max_abs=0.000e+00
  - adapter_model.safetensors SHA256 005c395fdb29553d0a8d33cc5c8044dc2608faf5543fca9adfd41fbfd98dd5e4
- AR pos−1 实机核验: allclose=True CE(pos−1)=0.7221，负对照 CE(pos)=17.1753

探针（3 个 fit 来源，进 eval，只作工程诊断，不代表泛化）:

| 权重 | 画布 | 正文+首EOS CE | top1 | 尾部 CE |
|---|---|---|---|---|
| init | full | 7.7653 | 0.0481 | 6.6956 |
| init | partial | 0.5181 | 0.8262 | 6.5409 |
| BUG4 | full | 7.8018 | 0.0478 | 6.6703 |
| BUG4 | partial | 0.5189 | 0.8262 | 6.4497 |
| FIX4 | full | 7.7369 | 0.0528 | 6.7221 |
| FIX4 | partial | 0.5230 | 0.8262 | 6.3812 |
| FIX终点 | full | 5.6711 | 0.0936 | 0.6659 |
| FIX终点 | partial | 0.3202 | 0.9032 | 0.0008 |

## 3. B2 推理与结构门

- AR: COMPLETE 57/57
- FIX-J: COMPLETE 57/57
- FIX-S: SKIP_UPPER_BOUND 0/57
- B_J = 7/57 = 0.1228（门槛 3/10）→ SKIP_UPPER_BOUND
- seal: 请求 114，槽 238；逐臂明细在评审结束前按盲评规则暂缓公开（本地 DATA/pred）。

## 4. AI Review

- workload: PLANNED；可审来源 57；去重候选 64；首发包 R1=15 R2=4；B 最多 64 次转交，CAL 最多 6 次
- 转交实耗: {'B': 0, 'CAL': 0}；review_quality=NOT_ASSESSED

## 5. 指标与决定

- 语义指标 NOT_ASSESSED：评审未完成。
- delivery=STOP_DELIVERY capability=NOT_ASSESSED coordination=NOT_ESTIMABLE robustness=NOT_APPLICABLE
- reason_codes=['STOP_DELIVERY', 'NOT_ASSESSED:review or scoring incomplete']

## 6. 实际 GPU 分配、计量与恢复

- 累计卡秒 gpu_wall_seconds=15070.815；跨卡去重 gpu_elapsed_seconds=7848.115；meter_incomplete=False（仅统计，不参与门禁）
- by_stage: B0 wall=462.717 elapsed=462.717; B1 wall=10627.537 elapsed=5380.234; B2 wall=3972.148 elapsed=1996.751; PROBE wall=8.413 elapsed=8.413
- by_arm: AR wall=7355.479 elapsed=7355.479; B0 wall=462.717 elapsed=462.717; FIX wall=5247.456 elapsed=5247.456; FIX-J wall=1996.751 elapsed=1996.751; PROBE wall=8.413 elapsed=8.413
- by_device: ALL_VISIBLE wall=8.413 elapsed=8.413; GPU-6a3685b4-f894-6fbd-6d09-b0c4280749bb wall=7706.923 elapsed=7706.923; GPU-e7a5fb8e-8d9f-11c1-c3f6-f02150fd152a wall=7355.479 elapsed=7355.479

| 批次 | 臂 | 尝试 | 物理卡 | UUID | 启动时外部占用 | 启动时空闲 MiB | 退出码 |
|---|---|---|---|---|---|---|---|
| b0 | B0 | b0-B0-a01 | 0 (00000000:C7:00.0) | GPU-6a3685b4-f894-6fbd-6d09-b0c4280749bb | OBSERVED | 76122 | 0 |
| train | FIX | train-FIX-a01 | 0 (00000000:C7:00.0) | GPU-6a3685b4-f894-6fbd-6d09-b0c4280749bb | NOT_OBSERVED | 81142 | 0 |
| train | AR | train-AR-a01 | 1 (00000000:CA:00.0) | GPU-e7a5fb8e-8d9f-11c1-c3f6-f02150fd152a | NOT_OBSERVED | 81142 | 0 |
| infer-pair | FIX-J | infer-pair-FIX-J-a01 | 0 (00000000:C7:00.0) | GPU-6a3685b4-f894-6fbd-6d09-b0c4280749bb | NOT_OBSERVED | 81142 | 0 |
| infer-pair | AR | infer-pair-AR-a01 | 1 (00000000:CA:00.0) | GPU-e7a5fb8e-8d9f-11c1-c3f6-f02150fd152a | NOT_OBSERVED | 81142 | 0 |

运行允许共享 GPU，耗时仅描述本次环境。

资源异常与恢复:

- 无资源异常或恢复记录。

## 7. 复核表

| 结论 | 工件 | 实际值 | 门槛 | 状态 |
|---|---|---|---|---|
| B0 真实前向 | b0.json, b0_forward_check.jsonl | changed=42 | 42 | TRAINABLE |
| B1 终点 | locks/endpoints.json | 两个终点 | 174 步、复载通过、逐行配对 | PASS |
| 结构门 | structural.json | 0.12280701754385964 | 0.30 | STOP_DELIVERY |
| 语义能力 | eval/metrics.json | - | §10.2 | NOT_ASSESSED |

未授权且未执行：E2V、E2F、E3–E5、A_REL、validation/test、历史预测评审、正式门禁。
