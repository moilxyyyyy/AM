# H-FILL DINGO 约束解码对照实验方案 v1.0

**Protocol ID:** `gmem-3.0-h-explore-dingo-fill-v1`  
**性质：** 独立探索性推理实验  
**适用轨道：** H-only 快速探索轨道  
**实验对象：** iLLaDA DLM-V1 / DLM-V3  
**实验阶段：** DINGO-HFILL-01  
**状态标识：**

`EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — INNER_DEV_H — NOT_FOR_FORMAL_CLAIMS`

---

## 1. 实验目的

当前 H 探索轨道 EXP2 已经发现，iLLaDA 在 FILL 阶段存在严重的结构化输出问题。

例如：
- V3 AD：Schema Valid 约 16.7%。
- V3 DD：Schema Valid 约 16.7%。
- V3 ODS：Schema Valid 为 0%。

本实验旨在回答：

1. DINGO 能否显著提高 iLLaDA FILL 的 JSON Parse Rate 和 Schema Valid Rate？
2. DINGO 能否在不重新训练、不修改 Adapter 的情况下解决格式有效率低的问题？
3. 格式合法率提高后，记忆写入的严格内容正确率是否也得到改善？
4. DINGO 带来的额外推理成本是否可以接受？

本实验只改变推理阶段的解码方式，不改变模型训练。

## 2. 与现有研究轨道的关系

本实验严格继承：

- `DLM_Generative_Memory_H_Exploratory_Track_v1.1.md`
- `DLM_Generative_Memory_Research_Plan_v3.2.md`
- `CURSOR_TASK_DLM_Generative_Memory_v3.2.md`

原 EXP2 已经完成并封存，不得覆盖或重新解释其结果。

本实验属于独立的推理方法消融：

| 项目 | 规定 |
|---|---|
| SFT | 不重新训练 |
| Adapter | 直接复用现有 DLM-V1/V3 |
| 数据 | 原 EXP2 的 inner_dev T2-H |
| Prompt | 完全不变 |
| 计划 | 复用原 EXP2 已封存的计划 |
| DLM 步数 | 固定 S=64 |
| FILL 槽宽 | 96 tokens |
| 最大槽数 | 6 |
| 训练权重 | 不修改 |
| 正式 G0/G1 | 不修改 |
| Validation | 不读取 |

所有结果仍属于探索性结果，不得升级为正式 v3.2 结果。

## 3. DINGO 代码同步

### 3.1 必须同步的来源

GitHub 仓库：

`moilxyyyyy/AM`

分支：

`llada-structured-output-verification-v1`

锁定提交：

`d885ae7961fb2eea2260a01c4d97044fb8fba965`

当前 H 探索分支没有 DINGO 源码，因此需要从上述提交同步。

### 3.2 同步范围

必须完整同步：

`gmem_research/runs/llada_structured_output_verification_v1/vendor/DINGO/`

包括：

- DFA 构建与正则表达式处理
- `constrained_decode.py`
- `viterbi.py`
- `cuda_viterbi.py`
- `llada.py`
- `tokenization.py`
- `dataset.py`
- `base_model.py`
- Rust DFA 扩展源码
- 官方测试代码
- requirements 和 LICENSE

另外同步以下文件作为实现参考：

- `scripts/run_dingo_json.sh`
- `scripts/sbatch_dingo_adapter.sh`
- `protocol/execution_protocol.md`
- `protocol/model_sha256.txt`

### 3.3 同步约束

1. 不切换当前 H 探索分支。
2. 不合并整个验证分支。
3. 不修改现有 H 探索代码。
4. 不覆盖现有 DINGO 源码或历史验证结果。
5. 不同步 CFG 的 `vendor/constrained-diffusion/`，本实验只使用 DINGO。
6. 不需要同步 JSON-Mode-Eval 数据、原始测试结果、模型权重或运行缓存。

建议将代码单独保存到：

`gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/vendor/DINGO/`

同时生成 `sync_manifest.json`，记录来源分支、commit SHA 和每个同步文件的 SHA256。

### 3.4 环境兼容性

特别注意：

此前独立验证发现：

- 官方 DINGO 原始 LLaDA 环境使用的 `transformers==4.38.2` 无法正常加载 iLLaDA tokenizer。
- 独立验证改用了 `transformers==4.52.2`，没有修改 DINGO 约束算法。
- iLLaDA 的 mask token ID 为 5，不能直接使用原始 LLaDA 的 mask ID。

因此：

- 不得直接安装官方 `requirements-llada.txt` 并覆盖现有环境。
- 优先建立独立运行环境。
- 复核 tokenizer、mask ID、EOS ID、PEFT Adapter 加载。
- 使用真实 iLLaDA 模型和现有 H Adapter 完成重载测试。

---

## 4. 实验设计

### 4.1 模型与解码方法

只测试现有两个 DLM Adapter：

| 模型 | Vanilla | DINGO |
|---|---|---|
| DLM-V1 | 必须 | 必须 |
| DLM-V3 | 必须 | 必须 |

Vanilla 直接复用原 EXP2 已封存结果。

AR-V1/V3 的原始 Vanilla 结果保留为参考对照，不需要增加 AR-DINGO 实验。

### 4.2 FILL 方法

重点测试以下方法：

| 方法 | Planner | Writer | 优先级 |
|---|---|---|---|
| AD | AR P-A | DLM Joint FILL | 主实验 |
| DD | DLM P-D | DLM Joint FILL | 主实验 |
| ODJ | Oracle P★ | DLM Joint FILL | 特权诊断 |
| ODS | Oracle P★ | DLM Serial FILL | 特权诊断 |

每种方法分别测试 V1、V3。

P-A、P-D、P★ 必须复用原 EXP2 已封存的对应计划，不得重新生成或修改。

P★ 仍严格遵守原 EXP2 的特权隔离规定，只向 Writer 提供 `{drop,n}`，不提供 gold 内容。

### 4.3 DINGO 的约束 Schema

DINGO 必须针对 H-FILL 的实际输出结构建立约束。

V1 单个槽位：

```json
["value"]
```

V3 单个槽位：

```json
["value", "label", "time_scope"]
```

其中：

- `value`：非空字符串。
- `label`：非空字符串。
- `time_scope`：字符串或 JSON null。

约束必须符合原有 `parse_item()` 的实际要求。

特别注意：

1. 必须支持 Unicode、中文、JSON 转义字符。
2. 不允许额外字段。
3. 不允许 Markdown 代码块。
4. 不允许额外解释文本。
5. 不允许输出外层多余数组。
6. 不允许生成空字符串。
7. 不得利用 gold 动态构造约束。
8. 不得擅自把 label 限制为未经协议定义的枚举集合。

DINGO 只负责约束结构，不负责决定记忆内容。

### 4.4 多槽位约束

这是本实验最重要的工程适配。

原始 DINGO 的 LLaDA 实现主要针对连续生成 block。

但 H-FILL 使用多个独立 MASK 槽位：

- 每个 SLOT 都有独立的 96-token 画布。
- Joint 模式同时处理多个槽位。
- Serial 模式按顺序处理槽位。
- 不同槽位之间不存在跨槽位的 JSON 语法依赖。

因此，采用：

**每个 SLOT 建立独立 DFA，分别使用 DINGO 进行约束解码。**

具体要求：

1. 每个槽位独立建立 V1 或 V3 对应的 DFA。
2. 使用 H-FILL 原有的 `aligned_logits()`。
3. 每次约束解码只处理对应槽位的 96-token 区域。
4. Joint 模式保留原来的联合调度。
5. Serial 模式保留原来的串行调度。
6. 不允许修改计划、槽位顺序、槽宽或 MASK 调度规则。
7. 槽位之外的 prompt、计划和固定上下文不得被修改。
8. 每个槽位必须在自己的 96-token 预算内完成合法输出。

不得简单地把多个槽位拼成一个普通 JSON 数组，再调用原始 DINGO 主程序。

也不得把 H-FILL 改成普通连续后缀生成。

如果无法在保留原 Joint/Serial 机制的情况下正确实现多槽位 DINGO，应标记 BLOCKED，不得用简化实现冒充完整 H-FILL 约束解码。

---

## 5. 数据与对照要求

完全复用原 EXP2 的数据清单和评估锁。

预期数据规模：

| Population | 来源组数 |
|---|---:|
| ALL-H | 69 |
| INTACT-H | 57 |
| PRIMARY-EXP-H | 18 |

执行前重新核对实际 manifest；若数量或映射发生变化，停止并报告。

要求：

- 不按 F=1 重新筛选主评估样本。
- 不按模型预测成功与否删样本。
- I=0 的 12 组保留 skip 记录。
- 所有方法使用相同输入和对应计划。
- Vanilla 与 DINGO 必须逐样本配对。

对每个 DLM Adapter：

`Vanilla input = DINGO input`

`Vanilla plan = DINGO plan`

`Vanilla adapter = DINGO adapter`

唯一改变的变量是解码方法。

---

## 6. 推理参数

严格固定：

| 参数 | 设置 |
|---|---|
| DLM | iLLaDA-8B-Instruct |
| Adapter | 原 DLM-V1/V3 |
| Steps | 64 |
| Slot width | 96 |
| Max slots | 6 |
| Constrain start | 第一个去噪步骤 |
| Decode mode | DINGO diffusion-constrained |
| Completion | require_complete=True |
| Sampling | 确定性配置 |
| Batch | 1 |

`n=0` 时继续使用原来的 NOOP 处理，不调用模型。

不得通过增加 steps、扩大槽宽、修改 prompt 或重新训练来提高结果。

---

## 7. 实验执行阶段

### Stage 0：代码同步与兼容性审计

- 同步指定 commit 的 DINGO 源码。
- 建立独立环境。
- 验证 iLLaDA tokenizer、mask ID、EOS 和 Adapter。
- 验证 Rust DFA 构建。
- 运行 DINGO 原有测试。

生成：

`integration_audit.md`

### Stage 1：单槽位与多槽位 Smoke Test

必须测试：

1. V1 单槽位。
2. V3 单槽位。
3. V3 的 null time_scope。
4. Unicode 和转义字符。
5. 多槽位 Joint。
6. 多槽位 Serial。
7. `n=0` NOOP。
8. 不可完成约束的错误处理。

检查：

- 输出符合对应 Schema。
- 所有槽位均完成。
- 无残留 MASK。
- EOS 正确。
- 没有修改槽位以外的 token。
- 不发生跨槽位状态污染。

Smoke Test 全部通过后，才进入完整评估。

### Stage 2：完整 DINGO 推理

对 DLM-V1/V3 执行第 4.2 节规定的方法矩阵。

原始 Vanilla 结果只读复用，不覆盖。

所有 DINGO 预测保存原始 token IDs、解码文本、EOS、DFA 状态、错误码和成本。

### Stage 3：严格评分

复用原 EXP2 的官方评分实现：

- JSON Parse Rate
- Schema Valid Rate
- Completion Rate
- End-to-end Valid Rate
- New-F1
- ΔF1
- Changed EM
- Duplicate Rate
- Stale / Retained 指标

不允许事后 JSON 修复、自动补字段或人工修改预测。

所有非法输出严格计零。

---

## 8. 核心评价指标

### 8.1 格式有效性

重点比较：

| 指标 | 目的 |
|---|---|
| JSON Parse Rate | JSON 是否可以解析 |
| Schema Valid Rate | 是否符合 V1/V3 结构 |
| Slot Completion Rate | 单槽位是否完整完成 |
| Request-level Valid Rate | 一次 FILL 的所有槽位是否全部合法 |
| EOS Rate | 是否正确结束 |
| Residual MASK Rate | 是否存在未完成位置 |

必须同时报告槽位级和请求级指标。

### 8.2 内容正确性

严格沿用原 EXP2 scorer：

- New-F1
- ΔF1
- Changed EM
- 新增、删除、保留的准确性
- 重复记忆和错误更新

格式有效率不能替代内容正确率。

### 8.3 推理成本

记录：

- GPU seconds
- CPU wall time
- Forward calls
- DFA 构建时间
- DFA 缓存命中
- 峰值显存
- p50 / p95 延迟

重点计算 DINGO 相对 Vanilla 的额外推理成本。

### 8.4 统计

以来源组为配对单位，不将同一来源组的多个槽位视为独立样本。

- INTACT-H：按原协议进行配对分析；样本数达到 30 时可报告组级 bootstrap 区间。
- PRIMARY-EXP-H：18 组，只作描述性分析。
- 不作正式主实验显著性结论。

---

## 9. 探索性成功判据

以下仅是本次工程探索的操作性判断标准，不构成正式研究门禁。

**格式方面：**

- DINGO 请求级 Schema Valid Rate 达到 95% 以上。
- 相比 Vanilla 至少提高 20 个百分点。

**内容方面：**

- 同时比较严格 New-F1 和 ΔF1。
- 如果格式明显改善但内容质量下降，必须如实报告。
- 不得因为格式达到 100% 就认定 FILL 成功。

**成本方面：**

- 报告额外 GPU 时间及延迟。
- 判断是否值得在后续 H-FILL 中保留 DINGO。

如果 DINGO 显著改善格式，但没有改善内容正确率，结论应是：

> DINGO 成功解决了部分结构化输出问题，但记忆内容生成能力仍然存在不足。

---

## 10. 交付物

统一保存到：

`gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/`

至少包含：

| 文件 | 内容 |
|---|---|
| `sync_manifest.json` | DINGO 源码来源及 SHA |
| `integration_audit.md` | 兼容性审计 |
| `schema_regex.json` | V1/V3 DFA 约束定义 |
| `smoke_tests.json` | Smoke Test |
| `evaluation_lock.json` | 数据、Adapter、Prompt 和参数锁 |
| `predictions_dingo.jsonl` | 原始 DINGO 预测 |
| `paired_metrics.csv` | Vanilla/DINGO 逐样本对照 |
| `summary.json` | 汇总统计 |
| `cost_metrics.csv` | 成本指标 |
| `report.md` | 最终探索性报告 |

报告必须包含：

`EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — INNER_DEV_H — NOT_FOR_FORMAL_CLAIMS`

---

## 11. 严格禁止事项

1. 不重新训练任何 SFT Adapter。
2. 不修改任何现有 Adapter 或 checkpoint。
3. 不覆盖原 EXP2 预测、评分、报告和锁。
4. 不改变 S=64、slot_width=96 或原始 H-FILL Prompt。
5. 不读取 validation gold。
6. 不修改正式 v3.2、G0、G1。
7. 不将 DINGO 结果登记为正式主实验结果。
8. 不通过后处理修复输出。
9. 不将 DINGO 格式约束成功解释为语义正确。
10. 不允许 Cursor 自行修改正式研究协议或扩大实验范围。

## 12. 最终执行顺序

1. 从指定 GitHub commit 同步 DINGO 源码。
2. 完成代码兼容性审计。
3. 完成单槽位和多槽位 Smoke Test。
4. 锁定 DINGO 实验配置。
5. 运行完整 Vanilla/DINGO 配对评估。
6. 使用原 EXP2 scorer 评分。
7. 生成报告并单独固化实验工件。

如多槽位约束实现无法通过 Smoke Test，立即停止完整评估，保留失败工件并报告，不得擅自改变 H-FILL 的核心机制。

**最终研究问题：**

DINGO 能否让经过 H-only SFT 的 iLLaDA 在保持原有 H-FILL 机制的前提下，达到可靠的结构化输出水平？如果可以，格式改善能否进一步转化为真实记忆写入质量的改善？