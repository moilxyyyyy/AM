# B13 预测工件提前公开（prediction_release_01）

**性质**：研究者于 2026-12-27 针对本次研究诊断作出的单独授权，解除所列文件在 v1.3 中 `DEFER_UNTIL_SEALED` 的 GitHub 上传限制，供独立研究顾问检查。
不改变原实验、v1.3 任务书、评分、决定或历史交付包；`progress_01` 及其 inventory、manifest 保持原样（其中仍标为延迟）。
实验状态仍为 `WAIT_CHANNEL`。

**盲评注意**：本仓库可匿名访问。本目录及所列文件含预测、参考和身份映射，不得将仓库地址或这些材料提供给随后承担正式盲评的 AI Reviewer；能否保证盲评隔离须在启动评审前另行判断。

## 从哪里取什么（`D/` = `experiment_artifacts/ab_maskfix_b13/`）

| 需要的内容 | 文件与字段 |
|---|---|
| request_id ↔ uid、group_key | `D/maps/infer.json` |
| 每个来源的 O、H、N、P★（plan） | `D/infer/inputs.jsonl`（此前已入库） |
| 参考新增 G、完整 gold_items | `D/score/gold.jsonl` 的 `G`、`gold_items` |
| 原始生成结果（各 57 请求） | `D/pred/raw/AR.jsonl`、`D/pred/raw/FIX-J.jsonl` |
| 119 槽原始 Token IDs | raw 的 `slots[].token_ids` |
| 首 EOS 前的原始解码文本 | `D/pred/<arm>.jsonl` 的 `slots[].text` |
| EOS 位置与状态 | 派生文件 `slots[].eos`、`eos_index`；`slot_status` |
| 解析结果与有效性 | 派生文件 `parsed_items`、`error_code`、`legacy_valid`、`strict_valid`、`all_nonblank` |
| FIX-J 64 轮提交轨迹 | `D/pred/raw/FIX-J.jsonl` 的 `trace`（`active`、`commits` 为 [位置, token]） |
| 终点与运行来源 | raw 的 `checkpoint_sha256`、`adapter_tensors_digest`、`endpoints_lock_sha256`、`run_id`、`attempt` |
| 封存与去重 | `D/pred/seal.json`、`D/maps/dedup.json` |

两臂各 119 个槽的 `text` 与 `token_ids` 首 EOS 之前部分按 `skip_special_tokens=False, clean_up_tokenization_spaces=False` 解码逐字相同，未做任何修复或清洗。非法与退化输出全部保留。没有重新生成任何预测。

**未单独持久化的字段**：派生文件只存请求级首个 `error_code`，没有逐槽错误码；非法请求的 `parsed_items` 为 null，其中解析成功的槽未单列。二者可由 `slots[].text` 按 `../01_independent_replay/audit.py` 的解析规则复算。

## 结构诊断与运行记录（`O/` = `gmem_research/runs/ab_maskfix_b13/`）

`O/structural.json`、`O/eval/structural_supplement.json`、`O/runtime/B2/{AR,FIX-J}/<attempt>/{ticket.json,result.json,stdout.log,stderr.log}`。
`structural_supplement.json` 由冻结代码之外的一次性脚本从封存预测汇总。

## 已知资源记录偏差（只记录，原日志未改）

1. **AR 的 `wall_before` 继承了训练时间**：B2 AR 的 ticket 中为 5380.082 秒（调度器按臂名取累计，B1 与 B2 同名 AR）。因此 AR raw 行的 `gpu_wall_seconds`（约 5431→7341）整体偏大；FIX-J 为 0 起算（约 54→1982）。全局 GPU 账本按 session 单独计量，不受影响。
2. **`peak_allocated_mb_process` 实为最后一次请求的峰值**：推理时每个请求重置峰值统计，result.json 中 AR 16233 MiB、FIX-J 16893 MiB 只反映末个请求；逐请求 `peak_mb` 最大值分别约 19061、19435 MiB。

## 仍未上传

| 文件 | 原因 |
|---|---|
| `D/maps/double_review.json` | 评审映射，按原规则管理 |
| `D/maps/key_id.json` | 匿名化密钥标识，本次授权不含密钥相关材料 |
| `D/reviewer_registry.template.json`、`D/review/B/workload.json` | 评审者与评审安排材料，与原始预测诊断无关 |
| 匿名化主密钥（仓库外） | 禁止上传 |
| adapter 权重、基座模型、`*.pt` 断点、缓存与环境目录 | 禁止上传；摘要已在 provenance 与终点锁中 |

影响：顾问无法直接核验权重或复跑 logits，也看不到双评抽样名单文件（抽样规则在冻结代码中公开，可由 group_key 推算）。原始预测、参考和解析诊断不受影响。

清单见 `artifact_inventory.tsv`（不含其自身与 manifest），摘要见 `manifest.sha256`（不列自身，路径相对仓库根）。
