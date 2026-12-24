# DLM as Generative Memory｜H-only 快速探索轨道 v1.0

> **文档类型：** 独立探索轨道补充任务书  
> **版本：** v1.0  
> **日期：** 2026-12-23  
> **配套正式文件：** `DLM_Generative_Memory_Research_Plan_v3.2.md`、`CURSOR_TASK_DLM_Generative_Memory_v3.2.md`  
> **轨道标识：** `gmem-3.0-h-explore-s-assumed-v1`

---

## 0. 一句话决策

在不等待 G0 evidence S 全量审核完成的情况下，允许先从 **fit split 的 T2-H 视图**中筛选 `I=1` 且 `F=1` 的样本开展一次独立、有限规模的探索性训练；这些样本的证据充分性只标记为 **`S_assumed=YES_EXPLORATORY_ONLY`**，不视为已审核的 `S=YES`。

**本文件只新增一条探索轨道，不修改、不放宽、不替代 v3.2 正式主实验。**

## 1. 与正式 v3.2 的关系

### 1.1 两条轨道并行、工件隔离

| 项目 | 快速探索轨道（本文） | 正式主实验（v3.2） |
|---|---|---|
| 目的 | 提前验证 H-only 数据能否驱动训练、损失是否正常下降、训练与保存/重载链路是否可用 | 检验预注册研究假设并形成正式研究结论 |
| 训练 split | 仅 `fit` | 按 v3.2 规定使用 fit |
| 任务与视图 | 仅 T2-H | 按 v3.2 使用合格的 D/N/H |
| 样本条件 | `I=1`、`F=1`；S 未审核，记录 `S_assumed` | `I=1`、`S_cert=YES`、`F=1` |
| 训练身份 | `EXPLORATORY_ONLY` | `FORMAL` |
| G0/G1 | 不据此判 PASS；正式状态保持原样 | G0、G1 均 PASS 后才允许正式 E2F |
| 结果用途 | 工程与训练可行性诊断 | 正式模型比较、研究假设检验 |
| 权重与 checkpoint | 独立保存，不得进入正式主实验 | 从正式基座和正式合格样本独立训练 |

### 1.2 不得发生的状态替代

1. 本轨道的 `S_assumed` 不是审核结果，不是 `S=YES`，也不是 `S_cert=YES`。
2. 本轨道完成不代表 G0 或 G1 通过，不得修改 `decisions/G0.json`、`decisions/G1.json` 或其状态。
3. 本轨道不得解锁正式 E2F、E2V、E3、E4、E5，也不得用于正式验证集选型。
4. 本轨道生成的 adapter、checkpoint、optimizer state、训练缓存和模型选择结果不得复用为正式主实验初始化。正式训练必须从锁定的原始基座重新开始。
5. 不得把本轨道的结果写成“在证据充分样本上取得的效果”或“DLM 正式优于/劣于 AR”。

截至本文件编写时，配套 v3.2 文件记录 G0、G1 仍为 HOLD；执行前仍须读取当前 run 的机器工件，不得沿用本文件日期推断当前状态。

## 2. 探索目标与结论边界

### 2.1 本轨道可以回答

- 在完整 H 输入、`I=1`、`F=1` 的 fit 子集上，训练数据构造是否正确。
- FULL、PLAN、FILL 的目标编码、loss、梯度、LoRA 保存/重载是否能正常工作。
- 在固定 seed 和固定训练预算下，训练 loss 是否出现合理变化。
- H-only 训练规模是否足以完成一次可复现的工程探索。
- 训练速度、显存、有效 token 数、失败原因和样本覆盖情况。

### 2.2 本轨道不能回答

- H 视图是否真的满足证据充分性 S。
- AlpsBench v4 的每条参考标注是否正确。
- H 相对 N 是否有收益，历史证据是否必要，或 H 是否会引入干扰。
- DLM 相对 AR 的正式能力差异、H1/H2 假设是否成立、系统是否优于基线。
- 模型在未见样本、inner_dev 或 validation 上的泛化性能。

**原因：** 未经 S 审核的样本可能含有证据不足、歧义或参考冲突。即使训练 loss 下降，也可能只是模型拟合了未经验证的目标。

## 3. 数据范围与 H 视图定义

### 3.1 唯一允许的数据

- Split：`fit`。
- Task：`T2`。
- View：`H`。
- H 输入：完整旧记忆 `O` + 完整旧对话 `H₀` + 完整新对话 `N₀`，按 v3.2 的 H prompt 构造。
- 参考目标：对应 T2 的 `gold.answer`，仅由受控训练构造进程读取。
- 来源组、uid、placement 和 split：沿用 v3.2 冻结的 `split_manifest.json`，不得重新划分或重新抽样。

不得将 D、N、R、C、B2、T1 或其他数据集混入本轨道。不得用 inner_dev、dev 或 validation 补足训练样本。

### 3.2 I=1 的判定

`I=1` 必须按实际模型请求逐例计算，不得用旧统计比例代替：

1. 使用 v3.2 锁定的真实 prompt、chat template、tokenizer 和特殊 token。
2. 分别计算 AR 与 iLLaDA 对完整 H 输入的实际 token 长度。
3. 采用 v3.2 的共同上下文上限 `context_cap=8192`，并遵守真实请求长度保护。
4. 两个模型均能完整读取、不裁剪、不截断、不删除历史轮次，才记为共同 `I=1`。
5. 任一模型超限，则该来源组不进入 AR/iLLaDA 配对训练；保留在排除统计中，记录具体模型和溢出原因。
6. 不得用摘要、检索片段、滑窗、分块或删减 H 内容把 `I=0` 改成 `I=1`。

若某模型无法完成真实 H 长度检查，不得假定该模型 `I=1`。

### 3.3 F=1 的判定

`F=1` 必须使用 v3.2 的目标编码和输出协议逐例计算，不能仅凭“AlpsBench 原始样本正常”推断：

- 真值 `drop` 索引合法，`n` 在协议允许范围内，且不超过 `insert_cap=6`。
- 每条新增目标均能在对应 Schema 的槽宽 `slot_width=96` 内完整表示。
- PLAN、FULL 和 FILL 的目标编码均通过严格 round-trip。
- 不得裁剪目标、缩短 value、改写 label、推断 time_scope 或静默丢弃新增项。
- V1 与 V3 分别计算可表示性；AR 与 iLLaDA 的实际目标/画布约束也分别记录。
- `time_scope` 缺失或空值按 v3.2 规则规范为 JSON `null`，不得补造。

**配对比较的默认样本集：** 为保证 AR/iLLaDA 与 V1/V3 的探索结果可比较，默认使用四个臂共同满足条件的来源组：

`H_common = I_AR ∧ I_iLLaDA ∧ F_AR_V1 ∧ F_iLLaDA_V1 ∧ F_AR_V3 ∧ F_iLLaDA_V3`

四个训练臂均使用同一 `H_common` 来源组和同源权重。若某一 Schema 或模型的 F 规则导致可用集合不同，可以额外生成该臂的覆盖诊断，但不得把不同样本集合上的结果直接作配对优劣比较，也不得由 Cursor 自行扩大或缩小主配对集合。

### 3.4 旧统计只作参考

配套 v3.2 文档记录的历史 fit 统计为：T2-H 在 8,192 上限下 `I=1` 为 309/385；T2 目标不可表示为 1/385。它们是既有审计快照，不是本轮探索的最终样本数。

必须在本轨道的新 run 中重新计算 I、F 及其交集。**不得直接把 309−1=308 当作最终训练样本数**，因为 I、F 可能在具体 Schema、模型和目标编码层面存在交互。

## 4. S_assumed 的记录规范

### 4.1 必须使用独立状态字段

每个进入本轨道的来源组/训练行必须记录：

```json
{
  "protocol": "gmem-3.0-h-explore-s-assumed-v1",
  "track_status": "EXPLORATORY_ONLY",
  "split": "fit",
  "task": "T2",
  "view": "H",
  "I_common": 1,
  "F_by_arm": {
    "ar_v1": 1,
    "illada_v1": 1,
    "ar_v3": 1,
    "illada_v3": 1
  },
  "S_cert": "NOT_REVIEWED",
  "S_assumed": "YES_EXPLORATORY_ONLY",
  "review_status": "NOT_RUN",
  "review_receipt": null
}
```

上例为字段示意，实际记录须使用真实计算值和稳定 ID。

### 4.2 禁止伪造审核状态

- 不得将 `S_cert` 写成 `YES`。
- 不得将 `S` 字段直接覆盖为 `YES`。
- 不得生成虚构的 reviewer、reviewer ID、model_version、prompt hash、review receipt 或审核时间。
- 不得把自动定位 L、字符串命中、原始数据来源或人工直觉转换成 S=YES。
- 不得把 `S_assumed` 写入模型 prompt、target、索引或内部记忆对象。它只存在于数据清单、训练 provenance 和报告中。
- 训练筛选器必须按当前 protocol 显式识别 `S_assumed`；正式 protocol 不得接受该状态。

若现有代码只接受 `S=YES`，应新增探索协议专用 eligibility 字段或 handler，不得通过篡改正式审核字段绕过门禁。

## 5. 训练样本构造

### 5.1 训练行

只从 `H_common` 构造 T2-H 训练行：

- 每个来源组只有一个训练视图：`view_id=H`。
- 每个合格视图生成一条 FULL 和一条 PLAN。
- 仅当 `n>0` 时生成 FILL。
- FILL 使用真值计划作为训练条件；推理诊断不得把真值计划伪装成自主预测。
- V1 只使用 `value`；V3 使用 `value`、`label`、`time_scope`。
- 不实现六字段臂。
- 目标排序、canonicalization、序列化和 loss 严格复用 v3.2。
- 不把 evidence、reasoning、置信度、原始标签词表答案、source ID、group ID 或参考长度放入模型输入。
- 不为了平衡类别手造 KEEP-only、NO_CHANGE 或其他监督样本。
- 不过采样、不复制真实样本凑 batch；尾批按 v3.2 的真实样本数规则处理。

### 5.2 同源权重

由于每个来源组在本轨道只有一个任务、一个视图，沿用 v3.2 的同源权重原则：

- 对一个 H 视图，按实际派生模式数 `M` 分配权重，每个模式 raw weight 为 `1/M`。
- 对同一来源组，FULL、PLAN、FILL 的 raw weight 总和为 1。
- 再按 v3.2 规则缩放为均值 1 的训练权重。
- 四个模型/Schema 臂使用相同来源组、相同模式权重和相同随机行序。
- 不因某一模型 loss 较高而调整样本权重。

### 5.3 训练臂与默认预算

默认沿用 v3.2 的配对设置：

| 维度 | 探索设置 |
|---|---|
| Writer | AR（Qwen2.5-7B-Instruct）与 iLLaDA-8B-Instruct |
| Schema | V1（value-only）与 V3（value、label、time_scope） |
| Adapter | 四个独立 adapter，不混训 |
| Seed | 42 |
| Epoch | 3 |
| 上下文上限 | 8,192 |
| LoRA | `r=16`、`alpha=32`、`dropout=0.05` |
| Optimizer | AdamW，继承 v3.2 的完整参数 |
| Batch | 继承 v3.2 的 micro-batch、gradient accumulation 和有效 batch 设置 |
| DLM 目标 | 继承 v3.2 的联合/串行掩码、EOS、尾区权重和 loss 实现 |

除数据筛选、protocol、run 路径和 `S_assumed` provenance 外，不得临时调节学习率、epoch、mask 概率、loss 权重、解码步数或模型版本。若资源不足，记录 BLOCKED 和原因，不得静默缩减模型臂或更改训练预算。

若 iLLaDA 未通过本轨道必要的技术前置检查，不得擅自用 Dream 替代主配对臂。可单独记录 AR 或 Dream 的工程诊断，但必须标为非配对探索结果。

## 6. 开始训练前的最小工程前置检查

本轨道不要求正式 G0/G1 已 PASS，但不能跳过会使训练结果失去技术意义的基本正确性检查。建立独立状态 `EXP0` 和 `EXP1`；它们不得写入或映射为 G0/G1。

### 6.1 EXP0：数据与隔离检查

全部通过后才可构造训练行：

1. 读取并验证 v3.2 锁定的来源快照、split manifest、数据版本和 SHA256。
2. 只读取 fit 的 T2 输入和受控训练目标；确认没有读取 validation gold。
3. 确认 T1、T2 和来源组映射无重复、无缺失、无跨 split 泄漏。
4. 对每条 H 输入重新计算两个模型的真实长度，确认无静默截断。
5. 对 V1/V3 分别完成 F 检查和目标 round-trip。
6. 对 `S_assumed` 与 `S_cert=NOT_REVIEWED` 做 schema 断言；正式审核字段保持未审核。
7. 生成排除清单和脱敏 manifest，保留每种排除原因的计数。

### 6.2 EXP1：模型训练链路检查

每个待训练 backend 必须分别通过：

1. AR 的 causal shift 或 DLM 的 same-position logits 对齐测试正确；不得复用未验证的本地函数互相充当 oracle。
2. 真实 H 样本的 prompt、槽标题、画布和特殊 token 长度可复现；禁止用 EOS/PAD 填充冒充真实长度。
3. DLM 至少通过非连续多孔、普通可见右上下文和未来孔屏蔽检查；不得只用连续后缀或合成三孔替代。
4. 使用真实 H 训练目标运行一次前向、反向和 optimizer step；loss 与梯度均有限，目标位置确实参与 loss，LoRA 梯度非零。
5. adapter 保存后销毁模型对象，从锁定基座重新加载；固定输入上的 logits 和 greedy token 满足预设数值容差。
6. 不允许用 `mean(logits²)` 等合成损失结果代替真实任务损失检查。

EXP1 通过只说明该 backend 可用于本轨道的探索性训练，**不等于正式 G1 PASS**。如果某 backend 的关键对齐、画布或保存/重载检查失败，则该 backend 标记 BLOCKED，不得带着已知实现错误开跑。

## 7. 运行隔离、文件与数据治理

### 7.1 独立配置与 run

新增探索专用配置，例如：

- `configs/v3/h_exploratory.yaml`
- protocol：`gmem-3.0-h-explore-s-assumed-v1`
- run 目录：`runs/v3_h_exploratory_<run_id>/`

配置从 v3.2 base 深拷贝，除本文件允许的字段外保持一致。不得修改 `configs/v3/base.yaml`，不得复用或覆盖：

- `runs/v3_pilot42/`
- `runs/v3_pilot42_reaudit/`
- 任何正式 G0/G1/E2F run、历史 pilot 或已封存工件。

每次运行使用独立锁、独立缓存键、独立 adapter 目录和独立报告。配置、模型、数据、代码或 prompt 哈希变化时必须创建新 run。

### 7.2 私有数据

- 原始对话、gold、训练 prompt、逐行 target、来源映射、模型输出和训练样本检查文件均放在仓库外受控目录。
- Git、W&B、普通日志和公开报告只允许保存脱敏计数、哈希、配置摘要、训练指标和错误代码。
- WandB 继续使用 offline；不得上传原始 H 文本、参考目标或逐行 S_assumed 映射。
- 不自动 git add、commit、push，不执行历史改写或仓库可见性变更。

## 8. 训练执行与报告

### 8.1 执行顺序

1. 检查当前分支、HEAD、工作树状态和运行环境；不回退、不覆盖既有工作。
2. 建立探索专用配置和 run。
3. 运行 EXP0，输出 H 的 I/F 交集及排除统计。
4. 运行 EXP1，对每个 backend 分别验收。
5. 冻结 `H_common`、训练行清单、权重、prompt/config/model/data 哈希。
6. 依次训练四个 adapter，seed=42、epoch=3；每个模型单独进程，遵循 v3.2 的 GPU 与 tmux 约束。
7. 保存 checkpoint、optimizer/RNG 状态、训练日志、adapter 重载验证和成本指标。
8. 生成探索报告；不得启动正式 E2F 或 validation 评测。

### 8.2 必须报告的数字

- fit T2 来源组总数。
- H 视图 `I_AR=1`、`I_iLLaDA=1`、`I_common=1` 数量。
- 各模型/Schema 的 F=1 数量。
- `H_common` 最终来源组数及占 fit T2 的比例。
- 按超长、目标超宽、计划非法、Schema 错误、缺失输入等原因分类的排除数。
- 派生 FULL、PLAN、FILL 行数；每个来源组权重总和检查。
- 每个训练臂的逐 epoch loss、梯度范数、学习率、有效 token、训练 GPU 秒、峰值显存、吞吐和失败记录。
- adapter 保存/重载一致性结果。
- `S_cert=NOT_REVIEWED`、`S_assumed=YES_EXPLORATORY_ONLY` 的样本数和占比。

### 8.3 报告必须显著注明

报告标题、表格、图和 checkpoint metadata 均须包含：

`EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS`

允许的结论措辞示例：

> 在 fit split 的完整 T2-H、I=1、F=1 子集上，完成了一次 S 未经审核的探索性训练；训练损失与工程指标仅用于判断训练链路和初步可训练性。

禁止的结论措辞：

- “S=YES 样本训练结果”
- “证据充分的 H 样本”
- “正式 E2F 结果”
- “DLM 已证明优于 AR”
- “H 比 N 更好”或“历史证据带来提升”

训练集上的生成样例只用于检查格式、解码和明显的实现错误，不作为泛化能力证据。

## 9. 停止条件

出现以下任一情况，立即停止对应阶段并保留工件：

- split、数据版本、哈希或来源组映射不一致。
- 发现 validation gold 或非授权字段进入训练构造。
- H 输入被静默截断，或 I/F 的计算无法复现。
- `S_assumed` 被写成正式 S 结果，或出现伪造审核 receipt。
- target 编码、loss 对齐、掩码、梯度或 adapter 重载存在错误。
- 训练出现非有限 loss/gradient、持续 OOM、数据污染或无法恢复的 checkpoint。
- 某个模型臂失败时，不得删除失败臂后仍宣称完成配对实验。

样本数量少本身不自动触发补样或改筛选条件；如数量不足以支持有意义的工程观察，报告实际数量并停止，不得从其他 split 补样。

## 10. 转入正式主实验的规则

正式审核完成后，必须从原始 fit 数据重新执行正式筛选：

`I=1 ∧ S_cert=YES ∧ F=1`

随后按 v3.2 正式门禁检查 G0、G1。只有 G0 与 G1 均 PASS，才可按正式任务书启动 E2F。

- 不得把 `S_assumed` 批量改写成 `S_cert=YES`。
- 不得因某条样本后来审核通过，就将探索 adapter 视为正式 adapter。
- 正式训练必须重新构造样本、重新计算权重，并从锁定基座重新训练。
- 探索轨道的样本数、loss 和生成结果可以作为工程背景单独报告，但不得并入正式训练分母或正式性能结果。

---

## 11. Cursor 执行要求

Cursor 应把本文作为独立 protocol 实现，不得把它解释成对 v3.2 正式门禁的修改。

1. 先检查 `git status --short`、当前分支、HEAD、配置和现有 run；记录基线，不回退、不覆盖。
2. 只在 `gmem_research/` 内新增探索配置、协议 handler、测试和脱敏报告逻辑；不修改正式 v3.2 文档、正式 base config、旧 run 或正式 gate 判定。
3. 新增测试至少覆盖：
   - 只接受 fit/T2/H；
   - I 必须按两个模型的真实 tokenizer 共同判定；
   - F 按 V1/V3 与 backend 分别判定；
   - H_common 四臂交集固定且可复现；
   - `S_assumed` 与 `S_cert` 严格分离；
   - 正式训练筛选器拒绝 `S_assumed`；
   - 训练 prompt 不包含 S 状态、evidence、reasoning 或身份字段；
   - run、缓存、adapter 与正式轨道隔离；
   - 失败臂不能被静默删除；
   - 报告始终带有 `EXPLORATORY_ONLY` 标识。
4. 运行 CPU 测试、EXP0 和 EXP1；未通过时停止在对应状态，不得伪造 PASS。
5. 完成后交付：新配置、实现文件清单、测试结果、EXP0/EXP1 状态、H_common 计数、训练命令、训练工件路径和探索报告。
6. 不自动提交或推送。若发现公开仓库中的原始审核数据治理问题，按正式 v3.2 任务书的边界处理，不自行改写 Git 历史。

**最终原则：快速探索可以暂时跳过 S 审核，但不能伪造 S；可以提前训练，但不能把探索结果冒充正式研究结果。**
