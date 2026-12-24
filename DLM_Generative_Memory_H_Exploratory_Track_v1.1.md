# DLM as Generative Memory｜H-only 快速探索轨道 v1.1

> **文档类型：** 独立探索轨道补充任务书（训练与评估协议）  
> **版本：** v1.1（基于 v1.0，仅修订训练资源调度）  
> **原始日期：** 2026-12-23  
> **本次修订：** 2026-12-24  
> **历史基线：** `DLM_Generative_Memory_H_Exploratory_Track_v1.0.md` 保持不变  
> **配套正式文件：** `DLM_Generative_Memory_Research_Plan_v3.2.md`、`CURSOR_TASK_DLM_Generative_Memory_v3.2.md`  
> **轨道标识：** `gmem-3.0-h-explore-s-assumed-v1`  
> **评估协议标识：** `gmem-3.0-h-explore-eval-v1`  
> **适用范围：** 仅适用于 v1.1 发布后的后续探索性训练；不追溯认定历史运行符合 v1.1

---

## 0. 一句话决策

在不等待 G0 evidence S 全量审核完成的情况下，允许先从 **fit split 的 T2-H 视图**中筛选 `I=1` 且 `F=1` 的样本开展一次独立、有限规模的探索性训练；这些样本的证据充分性只标记为 **`S_assumed=YES_EXPLORATORY_ONLY`**，不视为已审核的 `S=YES`。训练完成后，增加第三阶段：仅使用与 fit 来源组隔离的 `inner_dev` T2-H 数据，按独立的 `H Exploratory Evaluation Protocol v1.0` 开展探索性评估。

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
| 结果用途 | 工程诊断 + inner_dev-H 上的独立于训练数据的探索性开发集评估 | 正式模型比较、研究假设检验 |
| 评估 split | 仅 `inner_dev` 的 T2-H；不使用 validation，不称为确认性测试 | 按 v3.2 锁定 E2F/E2V 人群与次序 |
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
- 在与训练来源组隔离的 `inner_dev` T2-H 上，四个适配器及 FULL/PLAN/FILL 方法的探索性表现、错误类型与成本。
- 训练速度、显存、有效 token 数、失败原因和样本覆盖情况。

### 2.2 本轨道不能回答

- H 视图是否真的满足证据充分性 S。
- AlpsBench v4 的每条参考标注是否正确。
- H 相对 N 是否有收益，历史证据是否必要，或 H 是否会引入干扰。
- DLM 相对 AR 的正式能力差异、H1/H2 假设是否成立、系统是否优于基线。
- 在 validation 上的确认性泛化性能、正式 E2V 结果或任何正式 G2/G3 结论。
- H 相对 N 的收益、历史证据的因果作用，或正式 H1/H2 假设是否成立。

**原因：** 未经 S 审核的训练样本可能含有证据不足、歧义或参考冲突。即使训练 loss 下降，也可能只是模型拟合了未经验证的目标。第三阶段允许在 `inner_dev` T2-H 上做与训练集来源组隔离的探索性评估，但 `inner_dev` 是项目开发集而非最终独立测试集；结果可用于探索诊断，不得冒充 validation 或确认性泛化结论。`inner-dev-H` 现有审核批次为历史 v2，必须保留其原始协议与 receipt，不得重审、改写或升级为 v3 `S_cert`。

## 3. 数据范围与 H 视图定义

### 3.1 唯一允许的数据

- Split：`fit`。
- Task：`T2`。
- View：`H`。
- H 输入：完整旧记忆 `O` + 完整旧对话 `H₀` + 完整新对话 `N₀`，按 v3.2 的 H prompt 构造。
- 参考目标：对应 T2 的 `gold.answer`，仅由受控训练构造进程读取。
- 来源组、uid、placement 和 split：沿用 v3.2 冻结的 `split_manifest.json`，不得重新划分或重新抽样。

不得将 D、N、R、C、B2、T1 或其他数据集混入本轨道训练。不得用 inner_dev、dev 或 validation 补足训练样本。`inner_dev` T2-H 仅可在第三阶段作为训练来源组完全隔离的评估数据，绝不生成训练行、训练缓存或训练权重。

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
6. 训练四个 adapter，seed=42、epoch=3。允许双 GPU 并行训练，调度规则见第 8.1.1 节。每个训练进程必须独立，并遵循 tmux 约束。
7. 保存 checkpoint、optimizer/RNG 状态、训练日志、adapter 重载验证和成本指标。每个训练臂还必须按第 8.1.1 节记录资源与时间。
8. 运行第三阶段 `EXP2` 探索性评估（仅 `inner_dev` T2-H；按第 9 节执行），生成独立评估报告。不得启动正式 E2F/E2V，不得读取 validation gold。

### 8.1.1 训练资源调度

本节只修订训练资源调度，不改变实验设计、数据范围、训练样本、模型配置、seed、epoch、更新次数及评估标准。

1. GPU 0 运行 AR 系列 adapter：`AR-V1`、`AR-V3`。
2. GPU 1 运行 iLLaDA 系列 adapter：`DLM-V1`、`DLM-V3`。
3. 每张 GPU 同一时间最多运行一个训练进程。
4. 两张 GPU 可以独立调度各自的训练任务，不要求四臂全局串行。同一 GPU 上的两个 Schema 臂仍须先后执行，不得在同一张卡上同时训练两个 adapter。
5. 每个训练进程使用独立的 adapter、optimizer、RNG 和 checkpoint。不得混训、共享 optimizer 或复用其他臂的 checkpoint 作为初始化。
6. 四臂必须继续使用相同的 `H_common` 来源组、相同训练行、相同同源权重、相同 seed、相同 epoch 和相同超参数。并行调度不得改变这些配对条件。
7. 每个训练臂必须记录：启动时间、结束时间、GPU 型号、GPU 利用率、显存占用、CPU 使用率、数据加载情况、GPU 秒和墙钟时间。
8. 无法获得的监控数据必须标记为 `未记录`，不得推测、回填或补造。历史运行若缺少上述监控，只能如实标记缺失，不得据此宣称已经满足 v1.1 的记录要求。

### 8.2 必须报告的数字

- fit T2 来源组总数。
- H 视图 `I_AR=1`、`I_iLLaDA=1`、`I_common=1` 数量。
- 各模型/Schema 的 F=1 数量。
- `H_common` 最终来源组数及占 fit T2 的比例。
- 按超长、目标超宽、计划非法、Schema 错误、缺失输入等原因分类的排除数。
- 派生 FULL、PLAN、FILL 行数；每个来源组权重总和检查。
- 每个训练臂的逐 epoch loss、梯度范数、学习率、有效 token、训练 GPU 秒、峰值显存、吞吐和失败记录。
- 每个训练臂的启动/结束时间、GPU 型号及利用率、显存、CPU 使用率、数据加载情况、GPU 秒和墙钟时间；缺失项标记为 `未记录`。
- adapter 保存/重载一致性结果。
- `S_cert=NOT_REVIEWED`、`S_assumed=YES_EXPLORATORY_ONLY` 的训练样本数和占比。
- 第三阶段 `ALL-H`、`INTACT-H`、历史 `REVIEWED-YES-v2`、`PRIMARY-EXP-H`、`REVIEWED-YES-FIT-H`、`FAILED/UNKNOWN` 的来源组数及逐层流失。
- V1/V3 各自 FULL、PLAN、FILL、端到端方法矩阵的严格指标、错误分布、配对差值与成本；语义审核未完成时明确 `PENDING`。

### 8.3 报告必须显著注明

报告标题、表格、图和 checkpoint metadata 均须包含：

`EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS`

第三阶段评估报告还须标记：`INNER_DEV_H — TRAINING_DISJOINT — DEVELOPMENT_SET_NOT_FINAL_TEST — SINGLE_SEED`。训练集 `S_assumed` 与评估集历史 v2 审核状态必须分字段保存，禁止将其混写为同一种审核状态。

允许的结论措辞示例：

> 在 fit split 的完整 T2-H、I=1、F=1 子集上，完成了一次 S 未经审核的探索性训练；训练损失与工程指标仅用于判断训练链路和初步可训练性。

禁止的结论措辞：

- “S=YES 样本训练结果”
- “证据充分的 H 样本”
- “正式 E2F 结果”
- “DLM 已证明优于 AR”
- “H 比 N 更好”或“历史证据带来提升”

训练集上的生成样例只用于检查格式、解码和明显的实现错误，不作为泛化能力证据。

## 9. 第三阶段：独立探索性评估（H Exploratory Evaluation Protocol v1.0）

> **Protocol ID：** `gmem-3.0-h-explore-eval-v1`  
> **Stage ID：** `EXP2`  
> **身份：** `EXPLORATORY_ONLY`  
> **评估对象：** 本轨道在 fit/T2/H 上训练并通过保存/重载检查的四个 adapter。  
> **唯一评估视图：** `inner_dev` / T2-H。

### 9.1 目的、边界与“独立”的定义

第三阶段回答：在训练数据严格限定为 fit/T2/H、训练样本使用 `S_assumed` 的条件下，四个 adapter 是否能在**与训练来源组隔离**的 H 视图样本上，按 v3.2 相同的任务接口、推理约束、评分器、统计口径和成本测量流程完成 FULL、PLAN、FILL 与端到端记忆更新。

这里的“独立”只表示评估来源组与训练来源组不重叠、评估数据不参与 SFT；**不表示这是最终独立测试集**。`inner_dev` 是项目开发集，且可能用于正式主实验的开发集选型。故本阶段结果只作探索性开发集诊断，不是 validation，不是 E2V，不是正式确认性证据。禁止把本阶段结果写成模型泛化结论或正式 H1/H2/G2/G3 结论。

本阶段遵循 v3.2 的共同标准：模型和 tokenizer、V1/V3 Schema、Prompt、FULL/PLAN/FILL 定义、真实长度保护、输出解析、EOS、计划执行、评分、配对统计、成本测量和错误分类均复用 v3.2。仅作以下必要适配：

1. 评估范围收敛为 `inner_dev` 的 T2-H，不跑 D/N/C/R/B2/T1 或下游 E3–E5。
2. 四个 adapter 均来自 H-only 探索训练，且只能在本协议的独立评估目录中调用。
3. `inner-dev-H` 已有历史 v2 审核记录；只读取并保留既有 receipt/ledger，不重审、不改写，不冒称 v3 `S_cert`。
4. 本阶段只有 seed=42 的一次探索运行，不满足正式多 seed 稳健性条件。
5. 不运行 validation/E2V，不改变 G0/G1/G2/G3，不将任何探索结果写回正式 gate。

### 9.2 评估数据、来源隔离与证据状态

**唯一评估数据。** 从锁定的 `split_manifest.json` 读取 `inner_dev` 中的 T2-H 来源组。每例使用完整 H 视图：`O + H₀ + N₀`，严格按 v3.2 的 H 输入构造。不得改用 N、检索片段、摘要、裁剪历史或模型专属输入。评估集只用于本阶段推理、开发集选型和评分，不进入训练行、训练缓存、optimizer、权重更新或数据重采样。

运行前必须验证：

- `fit` 与 `inner_dev` 的 `group_key`、uid、原始来源映射无交集；以 `group_key` 为最高层隔离单位，不只比较单条 uid。
- 评估输入、旧库 O、H₀、N₀、gold 与历史审核 ledger 的版本、映射和哈希一致；不以本文件中的历史数字代替实时 manifest。
- `inner_dev-H` 的历史 v2 receipt/ledger 存在且校验通过。历史交接记录中的 `inner-dev-H` receipt SHA256 为 `33b96d66f6fe8ad74b71fcb8a323f11aa4e34e68174931b6a9d0a9ceedf7cfc7`，仅可作为核验线索；执行时必须从真实工件重新读取并记录实际值，不得仅凭该历史值或交接文档声称已验证。
- 不读取 validation gold，不运行 validation scorer，不生成 validation 的 P★、预测或语义审核队列。

**历史审核状态的严格处理。** `inner-dev-H` 的既有审核按 v2 导入，保持 v2。评估 manifest 使用独立字段 `review_protocol_v2`、`review_status_v2`、`review_receipt_sha256` 和 `review_row_key` 保存原值。禁止将 v2 标签改名或复制成 `S_cert`、`S=YES` 或 v3 审核结果；禁止重新审核或以自动定位 L 替代审核。若当前 ledger 无法通过 receipt、row_key、group_key 与 uid 的一致性核验，则 `review_status_v2=UNVERIFIED`，不得猜测标签。

**固定评估人群。** 所有人群均按来源组去重统计，并同时报告行数与来源组数：

| Population | 纳入条件 | 用途与约束 |
|---|---|---|
| `ALL-H` | inner_dev 中全部 T2-H | 完整流失分母；必须报告 |
| `INTACT-H` | `I_AR=1 ∧ I_iLLaDA=1` | 两后端均能完整读取的共同输入人群；不按 F 或模型预测成功筛选 |
| `REVIEWED-YES-v2` | 已核验的历史 v2 ledger 最终标签为 YES | 历史证据审核分层；明确标注 v2 |
| `PRIMARY-EXP-H` | `INTACT-H ∩ REVIEWED-YES-v2` | 探索性证据充分子集；不得称为正式 v3 CERT |
| `REVIEWED-YES-FIT-H` | `PRIMARY-EXP-H ∩ F_common=1` | 仅作可表示性诊断，不能替代主分母 |
| `REVIEWED-NO/UNCLEAR/CONFLICT-v2` | 按历史 ledger 原标签分层 | 分层诊断，不混入 `PRIMARY-EXP-H` |
| `UNREVIEWED/UNVERIFIED` | 无可验证的历史审核结果 | 单独报告；不得升级为 YES |
| `FAILED/UNKNOWN` | 输入超限、参考冲突、映射缺失、执行未完成等 | 单独列原因；不得把未执行记为模型答错或通过 |

若 `inner-dev-H` v2 receipt/ledger 不可用或映射不完整，`PRIMARY-EXP-H` 记为 `BLOCKED`，不得以 `S_assumed`、自动定位或其他视图的审核结果补齐；仍可在 `ALL-H` 与 `INTACT-H` 上运行并导出工程/严格字符串诊断，但必须将证据分层结论标为 `BLOCKED`，且不能称为证据充分子集结果。此时若仍需进行开发集步数选择，只能在 `INTACT-H` 上做并显式标记 `UNREVIEWED-INTACT-TUNING`；不得把该选择结果升级为证据充分结论。**主评估不以 F=1 筛行**；`F` 只用于 `REVIEWED-YES-FIT-H` 补充分析。不得以 `pred_valid`、模型成功、目标长度或某个方法的可用率删减分母。

### 9.3 四个 adapter 与方法矩阵

**Adapter 对应关系：**

| Adapter | 模型 | Schema | 训练来源 |
|---|---|---|---|
| `AR-V1` | Qwen2.5-7B-Instruct + H exploratory LoRA | V1：仅 value | fit / T2 / H / `H_common` |
| `DLM-V1` | iLLaDA-8B-Instruct + H exploratory LoRA | V1：仅 value | fit / T2 / H / `H_common` |
| `AR-V3` | Qwen2.5-7B-Instruct + H exploratory LoRA | V3：value、label、time_scope | fit / T2 / H / `H_common` |
| `DLM-V3` | iLLaDA-8B-Instruct + H exploratory LoRA | V3：value、label、time_scope | fit / T2 / H / `H_common` |

四个 adapter 必须通过各自的保存/销毁/重载一致性检查。评估时不得继续训练、合并 adapter、改 prompt、改权重或临时选择 checkpoint。V3 为主分析，V1 为预注册消融；**只在同一 Schema 内比较 AR 与 DLM**，不得直接比较 V1 与 V3 的原始 F1 数值并宣称一方优劣。

**必须运行的主方法。** 对 V1、V3 分别执行下列适用方法，模型输出与计划均按 v3.2 原样留存：

| 方法 | 规划 | Writer | 作用 |
|---|---|---|---|
| `AF` / `DF` | 无独立计划 | AR / DLM FULL | 完整状态直接生成 |
| `AA` | AR 预测计划 P-A | AR FILL | AR 端到端基线 |
| `AD` | AR 预测计划 P-A | DLM Joint FILL | 共享计划下的 DLM 联合 Writer |
| `DA` | DLM 预测计划 P-D | AR FILL | DLM Planner + AR Writer |
| `DD` | DLM 预测计划 P-D | DLM Joint FILL | DLM 端到端 |
| `OA` | Oracle P★ | AR FILL | 特权计划下的 AR Writer |
| `ODJ` | Oracle P★ | DLM Joint FILL | 特权计划下的 DLM Joint Writer |
| `ODS` | Oracle P★ | DLM Serial FILL | 特权计划下的 DLM Serial Writer |

`P-A`、`P-D` 对每个 `uid × Schema` 只生成一次并缓存；同一个计划必须原样分发给对应 Writer，不得为某个 Writer 重新规划或改写。共享计划需分别在两个 tokenizer 下通过 v3.2 的计划长度约束，任一侧不合格则两侧共享失败，记录原因，不为单个模型缩短计划。`P★` 只能由独立 scorer 在非特权预测封存后从 gold−O 计算，只包含 `{drop,n}`；不得把目标文本、标签、槽真实长度或 evidence 交给 Writer。`OA/ODJ/ODS` 是特权诊断，不纳入自主端到端主结论。

同时报告 v3.2 适用的 `EMPTY`、`COPY`、`APPEND`、`DROP`、`COUNT2` 规则基线；`AF0/DF0` 未适配基座可作补充基线。`ODS-N` 与 `A-Batch` 仅作成本诊断，不进入主要质量对比。不得加入检索、R/C、历史摘要或 H/N 交叉对比；本轨道只回答 H 输入上的探索性 Writer/Planner 表现。

### 9.4 推理次序、步数选择与封存

**EXP2 前置条件：** EXP0、EXP1 均 PASS；四个 adapter 均完成训练且保存/重载通过；fit 训练行清单、`H_common`、训练权重、模型/adapter/tokenizer、Prompt、代码和数据哈希已冻结。任一条件不满足，EXP2 为 `BLOCKED`，不得先跑模型再补锁。

1. **建立评估锁。** 在 `evaluation/locks/h_exploratory_eval_v1.json` 固定 split/uid/group_key 清单哈希、H 输入哈希、历史 v2 receipt 与 ledger 哈希、四个 adapter SHA、模型和 tokenizer 版本、Prompt 与 chat template 哈希、推理参数、方法矩阵、S 候选、评分器版本、统计 seed 和输出目录。锁定后若修复错误，创建新 eval run 与新锁，不覆写旧结果。
2. **重新计算 I。** 使用每个模型的真实 tokenizer、完整 chat template、特殊 token、O/H/N、计划、标题和画布预留，逐例重算实际请求长度。两侧均可完整装入 8,192 且无裁剪才记 `I_common=1`。不得以 fit 的 I 统计推断 inner_dev；不得静默截断。I=0 的样本仍保留 skip 行和原因。
3. **非特权预测先行。** 先运行并封存 `AF/DF`、`P-A/P-D`，以及 `AD` 在 DLM 步数 `S∈{16,32,64}` 下的候选预测。模型输入不得包含 gold、review_status、S_assumed、evidence、reasoning、uid、group_key 或任何评估人群标签。保存 raw token IDs、原始解码、EOS、JSON parse、计划、画布、forward trace、失败码和成本。
4. **开发集步数选择。** 优先在 `PRIMARY-EXP-H` 的 V3、变化样本（`G≠O`）上，复用同一 P-A，按 v3.2 规则比较 `AD` 的 `S=16/32/64` 平均 `ΔF1`。若该人口因历史 v2 ledger 无法核验而不可用，则仅可在 `INTACT-H` 上做同样的工程性开发集选择，并将结果标记 `UNREVIEWED-INTACT-TUNING`。距离最高值 `≤0.01` 时，依次选择包含规划器后的实际 GPU 秒较低者、总步数较低者。选出的 S 锁定后，V1 与 V3 的全部 DLM FULL/PLAN/FILL 及 Joint/Serial 方法共用该 S；不得为某个 Schema 或 Writer 单独调步数。若 `INTACT-H` 也不可用或候选全部失败，`S=NOT_SELECTED`，不自行回退到“看起来最好”的配置；只报告已完成的非特权工程诊断。
5. **其余非特权方法。** 使用锁定 S 运行 `AA/AD/DA/DD` 其余必要组合；预测计划只来自对应 Planner。方法执行不得读取参考或审核标签。所有非特权输出全部写入只追加文件、完成 ID/哈希/行数核对并封存。
6. **特权计划。** 所有非特权预测（包括锁定 S 后的剩余方法）封存后，独立 scorer 才可在特权命名空间读取 inner_dev-H 参考，计算 P★ 并运行 `OA/ODJ/ODS`。前述开发集步数选择只能由隔离 scorer 返回选定的 S 和必要汇总统计，不得向模型推理进程暴露 gold、逐行标签或参考文本。P★ 只提供计划结构，不提供新增内容、长度或证据。特权运行单独命名空间和目录，不能被非特权方法、训练 handler 或正式主实验读取。
7. **统一评分。** 所有非特权和特权预测均封存后，使用 v3.2 同版本 `state.multiset.write_scores`、canonicalization、AlpsBench 兼容 scorer 和本协议统计器评分。评分输入按 uid 与 manifest 一一核对；不得因方法失败而删行。评分结果不得反馈训练、重打包、换 checkpoint、改变 Prompt 或新增样本。

### 9.5 指标与失败归因

严格复用 v3.2 第 8 节的算法与分母，不另造主评分器。按 Schema 分别输出：

- **FULL：** V3 三字段严格状态 F1、value-only F1、全项命中、重复率、条目数误差；V1 按 value-only 口径评分。
- **PLAN：** `drop` 集合 F1/EM、`n` accuracy、n 宏召回、COUNT2、固定 `drop=[]、n=2` 基线；非法计划计错。
- **FILL/端到端：** T2 逐行 New-F1、方向标记 ΔF1、Changed EM、合法 NOOP、新增/移除 micro P/R/F1、两侧均命中、stale、retained、重复率；FULL 的 drop/n 从最终态差分反推，另与显式计划指标区分。
- **V3 字段诊断：** value、label、time_scope 混淆；事实相同但标签或时间范围变化单列。V1 只按其定义的 value-only 目标评分，不把 V1 缺少的字段记为模型错误。
- **执行与格式：** JSON validity、重复键/类型/额外字段、EOS/no_eos、槽宽超限、计划与执行不一致、事务回退、模型调用次数、系统保留状态和失败率。非法输出严格计零；失败、未执行、I=0、审核未知分开统计。
- **覆盖与表示：** `ALL-H → INTACT-H → PRIMARY-EXP-H → REVIEWED-YES-FIT-H` 的来源组流失、I/F 交叉表、token 长度分布和 overflow。不得以 F=1 或预测成功替代主要分母。

所有严格指标均保留全量 `ALL-H`、共同 `INTACT-H`、`PRIMARY-EXP-H` 和 `REVIEWED-YES-FIT-H` 四套结果；若 `PRIMARY-EXP-H` 无法成立，明确 `PENDING/BLOCKED`，不使用 `S_assumed` 填补。官方 scorer 只按 v3.2 固定版本和输入契约运行；不读取 `algo_score_100`。语义审核必须遵守 v3.2 第 8.2 节的独立 schema/prompt/盲法/仲裁要求；该专用 schema/importer 未实现前，`semantic_status=PENDING`，不得生成或声称语义 New-F1、Unsupported rate、Contradiction rate 已完成。历史 v2 evidence 审核不等于对模型输出的语义审核。

无效预测、规划失败、执行失败或事务回滚均保留在原分母并严格计零；I=0、审核未知、参考冲突和未执行必须使用不同 `error_code`。系统回退状态另算，不能因保留旧状态而报告模型更新正确。

### 9.6 预注册对比与统计

V3 为主分析，V1 为消融。只在相同 uid、相同 H 输入、相同 Schema、相同人口和相同计划条件下做配对差；不能拿不同 uid 的均值相减。预先登记以下 H-only 探索对比：

| ID | 对比（左减右） | 人群与指标 |
|---|---|---|
| `H1-H` | `ODJ − ODS` | `PRIMARY-EXP-H` 中 `n≥2`，New-F1；比较 DLM Joint 与 Serial Writer |
| `H1-AR-H` | `ODJ − OA` | 同一人群与指标；比较 DLM Joint 与 AR Writer |
| `H2-H` | `AD − AA` | `PRIMARY-EXP-H` 中 `G≠O`，ΔF1；计划失败两侧严格计零 |
| `FULL-H` | `DF − AF` | `PRIMARY-EXP-H` 中变化样本，ΔF1；FULL 机制诊断，不称为正式 H3 |

四项均登记；缺失方法按 v3.2 规则占位并注明缺失。按 `group_key` 聚类，保留同一来源的全部行和方法。独立来源组数达到 30 时，按 v3.2 执行 5,000 次来源组 bootstrap（PCG64，seed=2701）与 10,000 次配对置换（seed=2702；独立组≤13 时穷举），并对上述四项使用 Holm 校正。少于 30 个独立来源组时只给描述性结果，不作推断性显著结论。所有方法的样本量、分母、缺失、均值差、区间和实际成本必须同时报告。

本轨道只有 seed=42。即使探索性区间排零或某项未经校正 p 值较小，也不得宣称稳定优势、非劣性或正式假设成立。正式 v3.2 的稳定优势要求、三 seed 方向一致、独立语义审核及 E2V/G2/G3 门禁均不由本阶段替代。V1/V3 的分数只在各自 Schema 内解释；不得把单 seed 的 V3/V1 差异解释为训练证据标准的因果效应。

### 9.7 成本与性能测量

复用 v3.2 第 9 节性能测量：独占 GPU、batch=1、预热 5 个 batch，CUDA synchronize 前后使用 `monotonic_ns`。统一计入计划生成、共享计划、序列化、解析、重试、失败、零槽请求、FULL/FILL、DLM Joint/Serial 的全部模型调用。共享计划按冷估计记账，即使缓存命中也报告缓存与冷成本两种口径。记录 GPU 秒、CPU 墙钟、峰值 allocated/reserved 显存、有效内容 token、画布槽总量、forward calls、commit trace、p50/p95、每个变化输入及每次成功变化的成本。成功分母为 0 时成本写 NA，并保留总时间。V1/V3、FULL/PLAN/FILL 和各方法分别报告，不把不同输入数或不同计划数的吞吐直接比较。

### 9.8 必须生成的评估工件

全部放入本次探索 run 的独立目录，例如：`runs/v3_h_exploratory_<run_id>/evaluation/`。不得覆盖正式 E2F/E2V 或历史 run。

| 文件 | 内容 |
|---|---|
| `locks/h_exploratory_eval_v1.json` | 评估锁：split、来源组清单、模型/adapter、tokenizer、Prompt、方法、预算、评分与统计哈希 |
| `evaluation_manifest.json` | 评估行、视图、Schema、人口标记、I/F、历史 v2 审核 provenance 与哈希；不含原文 |
| `population_counts.csv` | ALL-H、INTACT-H、REVIEWED-YES-v2、PRIMARY-EXP-H、REVIEWED-YES-FIT-H、FAILED/UNKNOWN 逐层计数 |
| `predictions.jsonl` | 全部非特权预测与 skip 行，保留原始 token、输出、EOS、错误码和成本引用；原文仅在仓库外 |
| `privileged_predictions.jsonl` | P★、OA/ODJ/ODS 的隔离特权结果 |
| `full_metrics.csv` | FULL 逐行及汇总评分 |
| `plan_metrics.csv` | PLAN 的 drop/n 指标 |
| `write_metrics.csv` | FILL/端到端更新指标 |
| `pairwise.csv` | 预注册 H-only 配对差、来源组数、区间、p 与校正 p（适用时） |
| `cost_frontier.csv` | 各方法质量—成本及资源数据 |
| `errors.jsonl` | 解析、EOS、长度、规划、执行、回滚、参考和审核错误 |
| `semantic_review_status.json` | 语义审核 schema/importer 状态；未实现时明确 `PENDING` |
| `exploratory_evaluation_report.md` | 结果、分母、方法、限制、失败、成本和探索性结论 |

所有公开报告、图、表、checkpoint metadata 与评估文件均须显著标记：

`EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — INNER_DEV_H — TRAINING_DISJOINT — DEVELOPMENT_SET_NOT_FINAL_TEST — SINGLE_SEED — NOT_FOR_FORMAL_CLAIMS`

原始对话、gold、逐行预测、审核回传、source map 与私有 row key 仍按第 7 节放在仓库外。Git 中只保留脱敏计数、哈希、协议、汇总指标和错误代码。

### 9.9 EXP2 完成条件与结论边界

`EXP2=COMPLETE` 仅表示：评估锁有效、训练/评估来源组隔离通过、所有适用方法已运行或逐项记录真实失败、预测封存与评分核对完成、分母/指标/成本工件齐全、报告标识正确。它不是质量门禁 PASS，不等于 G2/G3，不代表研究假设成立。

若 `PRIMARY-EXP-H` 因历史 v2 ledger 无法核验而不可用，允许报告 `ALL-H` 与 `INTACT-H` 的探索性工程/严格字符串结果，但必须把证据充分子集结论标为 `BLOCKED`。若方法因资源或实现错误缺失，按 `BLOCKED/HOLD` 记录，不得删除失败臂后宣称配对实验完成。无论结果正负，均不得打开 validation gold 或据此调整正式主实验的 validation 结果。

---

## 10. 停止条件

出现以下任一情况，立即停止对应阶段并保留工件：

- split、数据版本、哈希或来源组映射不一致。
- 发现 validation gold 或非授权字段进入训练构造。
- H 输入被静默截断，或 I/F 的计算无法复现。
- `S_assumed` 被写成正式 S 结果，或出现伪造审核 receipt。
- target 编码、loss 对齐、掩码、梯度或 adapter 重载存在错误。
- 训练出现非有限 loss/gradient、持续 OOM、数据污染或无法恢复的 checkpoint。
- 某个模型臂失败时，不得删除失败臂后仍宣称完成配对实验。

样本数量少本身不自动触发补样或改筛选条件；如数量不足以支持有意义的工程观察，报告实际数量并停止，不得从其他 split 补样。第三阶段另有以下停止/阻断条件：发现 fit 与 inner_dev 来源组重叠、读取 validation gold、模型输入泄漏 gold/审核状态、P★ 在非特权预测封存前生成、历史 v2 receipt 与 ledger 不一致、评估 adapter/checkpoint 哈希不符，均立即停止 EXP2 并保留原始工件。历史 v2 ledger 单纯不可用时，不伪造审核标签；按第 9.2 节将 `PRIMARY-EXP-H` 标记 BLOCKED，是否继续 `INTACT-H` 诊断按第 9 节处理。

## 11. 转入正式主实验的规则

正式审核完成后，必须从原始 fit 数据重新执行正式筛选：

`I=1 ∧ S_cert=YES ∧ F=1`

随后按 v3.2 正式门禁检查 G0、G1。只有 G0 与 G1 均 PASS，才可按正式任务书启动 E2F。

- 不得把 `S_assumed` 批量改写成 `S_cert=YES`。
- 不得因某条样本后来审核通过，就将探索 adapter 视为正式 adapter。
- 正式训练必须重新构造样本、重新计算权重，并从锁定基座重新训练。
- 探索轨道的样本数、loss 和生成结果可以作为工程背景单独报告，但不得并入正式训练分母或正式性能结果。

---

## 12. Cursor 执行要求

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
5. 四个 adapter 训练并通过重载后，按第 9 节执行 EXP2；必须先核验 inner-dev-H 历史 v2 receipt/ledger，且只读使用，不重审、不升级。
6. 新增测试至少覆盖：inner_dev-H 与 fit 的 group_key 零交集；只允许 inner_dev/T2/H 进入 EXP2；历史 v2 审核 provenance 不得写入 S_cert；主评估不按 F 或 pred_valid 筛行；validation gold 不可读；非特权预测先封存、P★ 后生成；V1/V3 同 Schema 配对；DLM 步数选择与锁定；失败臂保留在分母；EXP2 不修改 G0/G1/G2/G3；评估产物与正式 E2F/E2V 隔离。
7. 完成后交付：新配置、实现文件清单、测试结果、EXP0/EXP1/EXP2 状态、H_common 计数、训练命令、训练工件路径、评估人口计数、方法结果、成本工件和探索报告。
8. 不自动提交或推送。若发现公开仓库中的原始审核数据治理问题，按正式 v3.2 任务书的边界处理，不自行改写 Git 历史。

**最终原则：快速探索可以暂时跳过 S 审核，但不能伪造 S；可以提前训练，但不能把探索结果冒充正式研究结果。**


---

## 修订记录

- **2026-12-24 / v1.0：** 在原 H-only 快速探索训练协议中整合 `H Exploratory Evaluation Protocol v1.0`，新增第三阶段 EXP2。训练仍仅使用 fit/T2/H 与 `S_assumed`；评估改用来源组隔离的 inner_dev/T2/H。明确 inner_dev 是开发集而非最终独立测试集，历史 inner-dev-H v2 审核只保留原 provenance，不升级为 v3 `S_cert`；validation/E2V、正式 G0–G4 与正式主实验均保持隔离。v1.0 原文保留为历史协议基线。
- **2026-12-24 / v1.1：** 仅修订训练资源调度。允许 GPU 0 训练 AR 系列、GPU 1 训练 iLLaDA 系列；每张 GPU 同一时间最多一个训练进程；两张 GPU 可独立调度，不要求四臂全局串行。每个训练进程仍使用独立 adapter、optimizer、RNG 和 checkpoint。四臂的数据、训练预算和超参数配对要求不变。新增每个训练臂的资源与时间记录要求；无法获得的历史监控必须标记为未记录，不得补造。v1.1 适用于后续探索性训练，不追溯性地将历史运行认定为符合 v1.1。

---

## 附录：n=1 Joint/Serial 公平性小验证

> 标识：`EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS`  
> 日期：2026-12-24  
> 工件：`gmem_research/runs/v3_h_exploratory_01/audit/n1_joint_serial_probe_20261224/probe.json`

在 EXP2 运行期间，用空闲 GPU 0 做了一次不改锁、不打断主评估的旁路检查。对象是本轨道训练后的 `illada_v3` 与 `illada_v1`。取 4 条 `I_common=1` 的 inner_dev H 样本，固定计划 `{drop:[], n:1}`，不读 gold；对 `S=16/32/64` 分别跑 Joint 与 Serial，比较输出 token。

结果：`PASS`。两臂各 12 次检查，mismatch 均为 0。同一输入、同一计划、同一 S 下，Joint 与 Serial 的 token 序列和 forward 次数一致。

这只说明单槽时两种写法一致。它不是正式 G1，也不替代 EXP2 封存后对真值计划 `ODJ/ODS` 的全量对照。
