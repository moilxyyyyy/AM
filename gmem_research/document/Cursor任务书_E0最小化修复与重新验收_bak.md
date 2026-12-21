# Cursor 任务书：E0 最小化修复与重新验收

**项目：DLM as Generative Memory v2.0**  
**任务类型：E0 收尾、缺陷修复、重新验收**  
**执行范围：仅 E0，不启动后续实验。**

## 一、任务目标

请基于当前仓库的实际代码、数据和实验工件，完成 E0 尚未通过的部分。

本次不是重做 E0，也不是重构整个项目，而是针对已经确认的问题进行最小化修复，使 E0 真正符合：

1. `DLM_Generative_Memory_Research_Plan_v2.0.md`
2. 配套 Cursor 实验任务书 v2.0

中的 E0 和 G0 验收要求。

本次审核所使用的仓库基准是：

- Repository：`moilxyyyyy/AM`
- Branch：`main`
- 审核基准 HEAD：`03cc13842cb0eb6bf60d555b8b9a2fbc51547894`

开始前必须重新检查当前 HEAD 和工作区状态。如果仓库已经有更新提交，以当前实际状态为准，不得为了匹配上述 SHA 而回滚或覆盖新提交。

## 二、严格限定修改范围

### 2.1 本次只做 E0

允许：

- 修复 E0 容量计算。
- 修复真实输入裁剪和证据可见性统计。
- 修复 G0 判定逻辑。
- 接通 E0 CLI。
- 补齐 E0 必需的审计工件。
- 增加必要的回归测试。
- 重新执行 E0 并生成新的验收结论。

禁止：

- 实现或执行 E1。
- 下载、处理或测试 MultiWOZ。
- 启动 E2F 训练、LoRA 训练或任何正式 GPU 训练。
- 扩展 E2V、E3、E4 等实验。
- 修改研究假设、主指标和 G0 阈值。
- 为了让 G0 通过而调整验收标准。

### 2.2 以下已验证正确的内容必须冻结

**A. 数据来源分组与划分**

重点保护：

- `src/gmem/datasets/groups.py`
- `runs/pilot42/E0/placement.json`
- 当前 `DATA_SEED=20261216`
- `build_groups()` 和 `assign_splits()` 的既有实现。

本次已通过实际数据核对的划分结果：

| 项目 | 数量 |
|---|---:|
| Fit | 770 |
| Inner-dev | 138 |
| Isolated | 0 |
| Validation | 908 |
| Examples | 4 |

其中 Fit 对应 385 个来源组，Inner-dev 对应 69 个来源组，每组包含 T1、T2 两条记录。

要求：

- 不修改分组算法。
- 不修改划分算法。
- 不修改随机种子。
- 不调整 Fit/Inner-dev 比例。
- 新一轮审计必须重新计算 group_id 和 placement，并与原有 placement.json 逐条比较。
- 如果结果不一致，先停止并报告差异，不能直接覆盖旧划分。

**B. 已验证正确的状态与数据处理逻辑**

原则上不修改：

- `src/gmem/state/canonical.py`
- `src/gmem/state/multiset.py`
- `src/gmem/datasets/alps.py`

已有的六字段规范化、多重集 Delta 和真值重建逻辑继续使用。

如果发现新的、能够由实际数据证明的问题，先单独报告，不允许顺手重构。

**C. 数据与参数**

保持 AlpsBench v4 公开数据及原始固定 SHA。

不允许：

- 更换数据版本。
- 引入隐藏测试标签。
- 删除现有样本。
- 修改已提交的原始数据。
- 通过减少困难样本提高覆盖率。

现有容量搜索空间和 90% 覆盖率门槛也必须保持不变。

## 三、修复真实上下文容量计算

这是本次最重要的工作。

### 3.1 当前问题

检查：

`src/gmem/experiment/e0.py`

当前实现存在以下不足：

- 使用简化的两句话模板，而不是规划文档中的完整模型输入。
- 目前记录的 `template_tokens=25` 不能代表真实提示长度。
- 容量计算没有完整计入旧记忆页。
- 没有使用正式 packer 计算实际可见对话。
- 没有完整验证输入、提示、旧记忆和输出画布共同占用的上下文。

因此，现有 92.73% 和 95.58% 的覆盖率只能作为历史初步统计，不能直接作为最终 G0 证据。

### 3.2 使用真实提示模板

按照配套任务书第 4.1 节，使用正式 COMMON、FULL、PLAN、FILL 提示。

必须包括：

- 完整系统指令。
- 任务说明。
- 六字段协议。
- T2 的旧记忆页。
- 实际可见的新旧对话。
- 所有分隔符和特殊 Token。
- 对应模式的输出画布。

禁止继续使用简化模板代替正式模板。

使用本地实际模型：

- Dream-v0-Instruct-7B
- Qwen2.5-7B-Instruct

读取真实 tokenizer 和 chat_template，分别执行实际序列化和 Token 计算。

每次容量判断均取两个 tokenizer 中较大的 Token 数。

必须记录模型 revision、tokenizer 文件哈希和实际使用的聊天模板哈希。

如果本地 tokenizer 缺少有效 chat_template，不允许自行猜测，必须明确报告并阻止该项审计通过。

### 3.3 正确执行容量搜索

严格保留规划文档中的搜索空间：

| 参数 | 搜索范围 |
|---|---|
| old_cap | 8、12、16 |
| insert_cap | 4、6、8 |
| slot_width | 64、96、128 |
| full_width | 384、512、768、1024 |
| plan_width | 48、80 |

搜索只能使用 Fit，不能使用 Inner-dev 或 Validation 金标选择容量。

每个候选必须检查：

1. 完整提示和实际模型聊天模板。
2. 实际旧记忆页的 Token 长度。
3. 原始证据输入可分配的 Token 预算。
4. FULL 输出长度。
5. PLAN 输出长度。
6. FILL 的全部预留槽位。
7. 每条新增记录及结束符是否能容纳。

共同上下文上限保持 2048 tokens。

必须为原始证据预留至少 384 tokens 的可用空间。如果样本原始证据本身不足 384 tokens，则保留全部可用证据，并单独报告。

不能只检查单条记忆是否小于 slot_width，而忽略完整输入与输出的总预算。

候选排序严格按照规划：

1. 首先满足 T1、T2 各自 Fit 可表示率至少 90%。
2. 选择最大预留画布最小的组合。
3. 再优先选择较高的最低任务覆盖率。
4. 最后按参数字典序确定结果。

如果没有满足条件的候选：

- 只允许按照规划在 Fit 内进行一次表示压缩。
- 重新搜索。
- 仍不达标则 G0 HOLD。
- 不允许降低 90% 门槛。

最终选出的参数才可以更新 `configs/base.yaml`，并写入新的 `locks/capacity.json`。

### 3.4 修复 packing.py

检查：

`src/gmem/models/packing.py`

目前 `pack_turns()` 默认使用字符长度，`truncate_head_tail()` 也按字符裁剪。

必须改成真实 Token 预算控制：

- 完整轮次优先。
- 保留最新完整轮次。
- 保留开头轮次。
- 再按时间逆序补齐。
- 最终按原始时间顺序恢复。
- 超长单轮保留首尾。
- 记录省略标记、字符偏移和 Token 偏移。
- 不能超过实际 Token 预算。

T1 使用全部可用对话。

T2 默认新对话占 75%，旧对话占 25%；某一侧不足时，将剩余预算分配给另一侧。

所有方法必须共享相同的可见原文，不能因为 FULL、PLAN、FILL 不同而让某一方法看到更多证据。

推理时使用固定预留画布，不允许根据样本真实目标长度决定画布大小。

旧记忆页外的条目继续冻结，不能因为没有进入当前输入页而从最终状态评分中删除。

## 四、修复证据可见性统计

检查：

`src/gmem/experiment/e0.py` 中的 `_evidence_visibility()`。

### 当前问题

现有实现检查的是完整原始对话：

```python
_evidence_strings(item) in _dialogue_text(row)
```

但模型实际看到的是经过裁剪的对话。

原始对话中存在某条证据，并不代表该证据进入了模型输入。

### 必须修改

证据可见性必须基于第三节生成的最终 packed input。

对于每条证据：

1. 尽可能找到原始证据对应的 turn_id 或文本片段。
2. 记录原始证据位置。
3. 检查该 turn 或片段是否实际保留在最终输入中。
4. 检查是否被裁剪或省略。
5. 无法建立可靠来源对应关系时标记为无法判定，不得直接算作可见。

输出至少包括：

- evidence_total
- visible
- invisible
- undetermined
- missing_evidence_text
- visible_rate
- visibility_method
- packed_input_hash

分别报告证据片段覆盖率和记忆项目层面的覆盖情况，不要混为一个数字。

### 人工抽检

按照规划，从 Fit 中固定随机抽取最多 60 个独立来源组，生成审计清单。

提供：

- group_id
- benchmark_id
- 原始证据
- 原始 turn_id
- 最终可见 turn_id
- 裁剪和遗漏信息
- 审计标签

标签为：

- 可见
- 不可见
- 无法判定

没有真正完成的人工审核必须保持 PENDING，不能由自动字符串匹配冒充人工确认。

如果人工审核尚未完成，报告可以保留自动代理统计，但结论必须标记 PROVISIONAL，阶段状态使用 HOLD，而不是伪造完整通过或直接判定技术失败。

## 五、修复 G0 门禁

重点检查：

- `src/gmem/report/decision.py`
- `configs/gates.yaml`
- `src/gmem/cli.py`

### 当前确定的缺陷

`configs/gates.yaml` 中定义了六项 G0 要求：

```yaml
require:
  - sources_pinned
  - no_lfs_pointers
  - no_hidden_or_private_gold
  - schemas_valid
  - splits_isolated
  - capacity_frozen
```

但当前 `decision.py` 并没有完整检查这六项。

另外，当前 `_evidence_visibility()` 无条件设置：

```python
"counted": True
```

导致缺少有效证据可见性统计也可能通过 G0。

必须修复。

### G0 必须实际验证

| 要求 | 验收内容 |
|---|---|
| sources_pinned | 数据源固定版本、文件哈希和模型版本可追溯 |
| no_lfs_pointers | 所有必要公开数据文件均已实际下载，不是 LFS 指针 |
| no_hidden_or_private_gold | 不使用隐藏或私有金标 |
| schemas_valid | 真实数据字段、类型、行数、ID 对齐均有效 |
| splits_isolated | 来源组划分无已知跨集合冲突 |
| capacity_frozen | 真实 Token 审计完成，最终容量配置已冻结 |

另外必须检查：

- 908/908 条 dev 真值 Delta 重建成功。
- T1 Fit 可表示率 ≥90%。
- T2 Fit 可表示率 ≥90%。
- 最终模型输入的证据可见性统计真实存在。
- 所有统计有原始数据和工件哈希作为依据。

G0 的判定必须从实际审计工件自动生成，不能手动修改 JSON 让它 PASS。

缺少任何必要证据时必须 HOLD 或 BLOCKED。

不能因为某个字段存在或设置为 true，就认定该项已经通过。

**不得修改 gates.yaml 中原有阈值来迁就结果。**

旧的 `runs/pilot42/locks/G0.json` 保留为历史记录，不得直接覆盖。

## 六、补齐 E0 基线与正式审计工件

### 6.1 基线验证

使用公开 dev 数据和官方 AlpsBench 评分器，重新计算：

- T1 Empty。
- T2 Empty。
- T2 Copy-old。
- 程序真值 Delta 重建。

真值往返要求：

```text
908 / 908 成功
```

另外，使用官方 `metrics.py` 对本地评分实现进行逐样本一致性验证。

之前独立复算得到的 T2 Copy-old 平均 F1 约为 0.5042，仅作为复核参考；必须重新通过官方评分器计算，不能硬编码该数字。

将原始逐样本结果、汇总统计和评分器版本保存下来。

### 6.2 补齐正式工件

使用新的运行目录：

```text
runs/pilot42_e0fix/
```

不得覆盖旧的 `runs/pilot42/`。

必须生成：

```text
runs/pilot42_e0fix/
  manifest.json
  env/
    doctor.json

  source/
    source_manifest.json
    split_manifest.json
    duplicates.jsonl
    lengths.parquet

  locks/
    capacity.json
    G0.evidence.json
    G0.json

  E0/
    stage.json
    decision.json
    audit.json
    audit.md
    placement.json
    baselines/
      empty.jsonl
      copy_old.jsonl
      truth_roundtrip.json
      summary.json
```

其中：

- source_manifest：记录固定来源、SHA256、文件大小、LFS OID、许可和行数。
- split_manifest：每条记录的原始 ID、group_id 和最终划分。
- duplicates：记录重复和近重复检查结果。
- lengths：记录真实 Token 长度、各部分预算、可表示性和原因。
- manifest：记录 Git HEAD、工作区状态、代码哈希、提示与配置哈希、模型 revision、依赖、环境和运行参数。

Validation 只能用于文件完整性、ID 和输入侧污染检查。不得使用 Validation 金标选择容量或调整输入裁剪。

另外，修正 `configs/sources.yaml` 中 AlpsBench 的仓库地址，使其与规划文档固定来源一致：

```text
https://github.com/ThisIsCosine/AlpsBench.git
```

保留现有固定 SHA，不更换数据版本。

如需生成 Parquet 工件，补充必要的 pandas/pyarrow 依赖。

## 七、接通 E0 CLI

当前 `cli.py` 中，`audit`、`pipeline` 等入口仍存在直接 BLOCKED 的情况。

必须让以下 E0 流程真正可执行：

```bash
cd gmem_research

python -m pytest -q -m 'not gpu and not external'

python -m gmem doctor \
  --config configs/base.yaml \
  --run pilot42_e0fix

python -m gmem audit \
  --stage E0 \
  --config configs/base.yaml \
  --run pilot42_e0fix

python -m gmem decide \
  --gate G0 \
  --config configs/base.yaml \
  --run pilot42_e0fix

python -m gmem pipeline \
  --through E0 \
  --config configs/base.yaml \
  --run pilot42_e0fix \
  --resume
```

要求：

- audit 真正调用 E0 审计实现。
- decide 从本次审计生成的真实 evidence 计算结果。
- pipeline 只执行到 E0。
- 缺少模型或数据时明确 BLOCKED，不自动下载。
- E0 不应因为与本阶段无关的 Embedder 依赖而被阻塞。
- dry-run 不能产生正式实验结果。
- 中断后能够恢复，不重复统计样本。
- 输出路径不得硬编码到个人机器目录。

## 八、测试与验收

保留现有测试，增加 E0 专项测试。

至少覆盖：

1. 两个 tokenizer 的真实 Token 长度取最大值。
2. 实际 chat_template 参与预算计算。
3. 2048 上限与 384 证据预留。
4. FULL、PLAN、FILL 输出画布。
5. Token 级裁剪及首尾保留。
6. 不同目标长度不能改变固定推理画布。
7. 原始证据存在但被裁掉时不能算可见。
8. 六项 G0 检查任意缺失都不能通过。
9. `visibility_counted=true` 不能单独使 G0 通过。
10. 真值 Delta 100% 往返。
11. 官方评分器与本地评分器一致。
12. 新计算的 placement 与旧 placement 完全一致。
13. Validation 金标不进入容量选择和模型输入。
14. LFS 指针和隐藏数据路径检查。
15. CLI 的 audit、decide、pipeline E0 真实执行。

最终执行：

```bash
python -m pytest -q -m 'not gpu and not external'
```

再使用真实 AlpsBench v4 数据和本地 tokenizer 完成一次 E0 审计。

所有测试必须报告真实通过、失败和跳过数量。

## 九、最终交付与汇报

完成后不要只告诉我修改了哪些文件。

请提供：

1. 实际修改文件清单。
2. 每项修改对应解决的问题。
3. 新旧容量计算结果对比。
4. T1、T2 实际可表示率。
5. 最终输入证据可见性统计。
6. 人工抽检状态。
7. Empty、Copy-old、真值往返及官方评分结果。
8. 新的 G0.evidence.json 和 G0.json。
9. 全部测试执行结果。
10. 实际运行命令及 Git 工作区状态。
11. 尚未解决的问题及其对 E0 结论的影响。

最终结论只能使用：

- PASS：所有正式验收要求都有真实证据支持。
- HOLD：实现或数据已有结果，但仍有必要证据未完成。
- BLOCKED：外部依赖或必要条件缺失，无法完成验证。

如果没有达到标准，保留真实失败结果，明确说明原因。

**禁止为了得到 PASS 而修改数据划分、降低阈值、跳过失败样本或伪造审计字段。**

本次任务结束条件：E0 完成真实重新审计，G0 得到有证据支撑的正式结论，所有结果可以独立复现。

不要在本次任务中开始任何下一阶段实验。