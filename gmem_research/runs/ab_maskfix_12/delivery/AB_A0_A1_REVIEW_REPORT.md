# A0/A1 复审报告（EXPLORATORY_ONLY · T2_H · S_ASSUMED · OUTPUT_REVIEW_ONLY · INNER_DEV · SINGLE_SEED · NOT_FOR_FORMAL_CLAIMS）

- A0：`A0_PASS`　A1：`A1_PASS`　next_allowed：`DELIVER_AND_WAIT_FOR_INDEPENDENT_REVIEW`　formal=false　e2v_allowed=false
- 交付状态不写在本报告内：提交号与远端核验结果在最终回复中给出（§15.3）。

| 检查项 | 状态 | 实际数值 | 证据路径 | 限制 |
|---|---|---|---|---|
| 目录迁移 | PASS | 857/857 字节与模式一致；已跟踪 669，未跟踪 188 | delivery/path_migration.json | 5 个读取历史审核原件的旧测试未运行 |
| A0 面板 | PANEL_LOCKED | fit 309/385；inner_dev 57/69；仅因往返排除 0+0 | audit/eligibility.json, DATA/source/qualification.jsonl | S 仅为假设 |
| 共享训练行 | PASS | 926 行 / 309 组；{'FILL': 308, 'FULL': 309, 'PLAN': 309}；FILL 槽数 {'1': 12, '2': 280, '3': 16}；曝光 2778 | DATA/freeze/train.jsonl, locks/panel.json |  |
| 评估集合 | LOCKED | E=57 E+=57 E2=56 项数=119 n分布={'1': 1, '2': 51, '3': 4, '4': 1} | DATA/freeze/eval_panel.json | 开发集，非最终测试 |
| 历史训练链 parity | PARITY_OK | 行字段差异 0；AR/iLLaDA 逐步回放不一致 0/0 | audit/parity.json, audit/train_reconciliation.csv | RUN_CONSISTENT；输入张量与初始化 RNG 未知 |
| 历史归档对账 | ARCHIVE_OK | ARCH-AR 57/57/57; DFA-J 57/57/33; DFA-S 57/57/39; OLD-J 57/7/7; OLD-S 57/0/0；合计 285 可解析 178 | audit/archive.json, DATA/archive/requests.jsonl | 只做计数对账，不是 A2 评审 |
| A1 MASK 回放 | A1_PASS | 受影响 1855/2778；fixed=判定器 2778/2778；未来泄漏 0；active 差异 0 | audit/mask_report.md, DATA/audit/masks.jsonl | RUN_CONSISTENT；不说明修复后模型质量 |
| CPU 测试 | PASS | tests/ab 70 通过/0 失败；全仓 354 通过/5 守卫拦截/3 跳过 | tests/ | 守卫拦截项见 OPEN_ISSUES |
| verify (a0-a1) | PASS | 18/18 | verify.json | 不代签 A 决策 |
| GPU | 未使用 | gpu_wall_seconds=0，ledger_seq=0，账本为空 | budget/, env/environment.json | torch_cuda_available=False |

## 数据与公平性

I×F 流量（过滤前全部来源）：

| placement | 来源 | I_AR | I_iLLaDA | F_ar | F_illada | I1F1 | I1F0 | I0F1 | I0F0 |
|---|---|---|---|---|---|---|---|---|---|
| fit | 385 | 309 | 309 | 384 | 384 | 309 | 0 | 75 | 1 |
| inner_dev | 69 | 58 | 57 | 69 | 69 | 57 | 0 | 12 | 0 |

H 字段覆盖（保留来源；H = O + H₀ + N₀，原样保留，不截断）：

| placement | 保留 | O 非空 | H₀ 非空 | N₀ 非空 | O 项合计 | H₀ 轮合计 | N₀ 轮合计 |
|---|---|---|---|---|---|---|---|
| fit | 309 | 309 | 309 | 309 | 934 | 5901 | 3912 |
| inner_dev | 57 | 57 | 57 | 57 | 147 | 1230 | 746 |

- 排除原因逐来源见 `experiment_artifacts/ab_maskfix_12/source/qualification.jsonl` 的 `reasons`。
- 两臂读取同一份 `freeze/train.jsonl` 的行内 `weight`，两臂权重逐值误差为 0；与历史共享行表逐行逐字段（含浮点权重精确相等）无差异；每组权重和与 R/G 误差 ≤1e-9。
- 三轮行序与每步批次、权重向量哈希见 `locks/panel.json` 的 `schedule`；两端各自的有效监督数见 `audit/train_reconciliation.csv`（AR 按正文与首 EOS，DLM 按 active）。
- S 隔离：资格函数不接收审核字段；`S_assumed`、`S_cert` 在资格判定之后追加。`tests/ab/test_panel.py::test_injected_review_metadata_changes_nothing` 覆盖注入无效；运行时审计钩子拒绝读取 DATA 与白名单之外的 `experiment_artifacts/` 文件。

## 来源与环境

- 固定基线 `093778fa565b99d3c44a0d8d14fcee567af55a5e`；执行分支 `h-explore-s-assumed-v1`；开始时 HEAD 与远端 SHA 同为基线。
- 开始前工作区状态：见 `delivery/path_migration.json` 的 `pre_migration.status_porcelain`。
- 依赖版本与指纹：`env/environment.json`、`env/model_fingerprints.json`、`resolved.yaml`。
- 四个来源文件的预期与实测：`locks/source.json`。
- 命令、退出码与输出：`logs/`。

## MASK 源码定位

- 旧实现：`src/gmem/experiment/h_explore_loss.py::apply_dlm_noise`。最后一个分支为 `elif serial and ... pos in holes[current]`，非 serial 时未被抽中的参与位置保持 MASK。
- 修复：`src/gmem/ab/noise.py::apply_dlm_noise_fixed`，该分支改为 `else: ids[pos] = truth[pos]`，RNG 调用次数与顺序不变。
- 调用链：`h_explore_canvas.build_example`（洞全部初始化为 MASK）→ `apply_dlm_noise` → `h_explore_loss.example_loss` → `train_load_v3.forward_hidden(input_ids)`。
- 测试：固定旧例红测 `tests/red_old_mask.log`；绿测、1000 画布、反事实、CPU spy 在 `gmem_research/tests/ab/`。
- B 阶段的真实模型输入钩子：仅计划接入点，结果 `NOT_RUN`。

## 未执行项（NOT_RUN）

freeze、reviewer_registry 实填、审核提示词与 schema 锁、CAL、任何真实审核包、A2、decide A、A_REL、B0–B2、任何 GPU 或真实模型前向/训练、§9.1 盲推理输入、E2V、正式 v3.2。

## 结论边界

- 回放证明：固定源码下旧训练输入确有缺陷，修复后输入与判定器一致。
- 计数链相容只说明运行与该源码一致，不等于直接观察到当时的输入张量。
- 本阶段不推断该缺陷能解释历史失败，也不推断修复后模型质量。
- 阻塞与限制见 `OPEN_ISSUES.md`。
