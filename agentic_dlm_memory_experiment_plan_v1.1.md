## Changelog

- **v1.1｜2026-12-12**
  - 将 `Dream-v0-Instruct-7B → Memory SFT` 从零样本参考扩展为正式补充训练轨道。
  - 保留已完成的 `Dream-v0-Base-7B → Memory SFT` 与 `Qwen2.5-7B-Instruct → Memory SFT` 作为历史基线。
  - 明确采用 Dream Base SFT、Dream Instruct SFT、Qwen Instruct SFT 三轨比较；不增加 Qwen2.5-7B Base SFT，以控制训练成本。
  - 补充初始化差异、Instruct-to-Instruct 比较及研究结论的解释边界；不改变 V2 Schema、数据或评测任务定义。
- **v1.0｜2026-12-09**：初始实验规划。

# DLM as Generative Memory：实验落地规划

> 版本：1.1｜日期：2026-12-12  
> 目标：验证 Diffusion Language Model（DLM）能否作为 Agent 长期记忆引擎，改善记忆整合、编辑、联想检索，并最终提升 Agent 的跨任务表现。

## 1. 研究目标与假设

**研究问题：** 在相同记忆预算、检索器和下游 Reader 条件下，DLM 是否比同规模自回归模型（AR-LLM）更适合维护可更新、可追溯、可迁移的 Agent Memory？

- **H1 — Global Refinement：** DLM 能否从多条碎片经历中生成事实准确、低冗余的整合记忆？
- **H2 — Memory Editing：** DLM 能否更准确地插入、修正、废弃和合并记忆，同时保留未受影响的信息？
- **H3 — Associative Recall：** DLM 能否根据不完整线索恢复相关记忆，并返回可验证的证据？
- **H4 — Latent Memory：** 在文本 DLM 验证有效后，隐空间记忆是否能在相同存储预算下改善压缩、重构或检索？
- **H5 — Agent Utility：** DLM 维护的记忆能否提升后续 Agent 任务成功率，而不只是改善记忆文本指标？

**研究边界：** DLM 负责记忆维护与重构，不替代原始事件存储、基础检索器或最终任务执行模型。所有生成记忆必须保留原始证据引用。

## 2. 系统架构与固定配置

### 2.1 Hybrid Memory Architecture

``` text
Agent / User Events
        │
        ▼
Immutable Event Log ──► Chunking + Metadata
        │
        ▼
Hybrid Retriever (BM25 + Embedding)
        │
        ▼
DLM Memory Engine
  ├─ Consolidation
  ├─ Editing
  ├─ Associative Recall
  └─ (Optional) Latent Memory
        │
        ▼
Memory Validator
        │
        ▼
Versioned Memory Store + Link Graph
        │
        ▼
Fixed Reader LLM / Agent
```

### 2.2 首轮模型与组件

| 模块 | 首选配置 | 用途 |
|:---|:---|:---|
| DLM 主实验轨道 A | `Dream-org/Dream-v0-Base-7B`，在记忆任务上 SFT | 已完成的 Dream Base SFT 历史基线 |
| DLM 主实验轨道 B | `Dream-org/Dream-v0-Instruct-7B`，在记忆任务上 SFT | 新增补充实验；检验 Instruct 初始化对记忆任务的影响 |
| DLM 零样本参考 | `Dream-org/Dream-v0-Instruct-7B` | 与同一模型的 SFT 结果比较，衡量记忆任务微调收益 |
| AR 对照写入模型 | `Qwen2.5-7B-Instruct`，在同一记忆任务数据上 SFT | 已完成的 AR Instruct 历史基线；与 Dream Instruct SFT 进行更接近的 Instruct-to-Instruct 比较 |
| 固定 Reader | `Qwen3.5-9B` 或 LongMemEval-V2 官方配置 | 所有记忆方法共用，避免 Reader 混淆结果 |
| Embedding | `BAAI/bge-m3` | 语义召回 |
| Sparse Retrieval | BM25 | 关键词、实体和精确字段召回 |
| Reranker | `BAAI/bge-reranker-v2-m3`（可选） | 对候选记忆重排 |
| 向量索引 | FAISS | 本地可复现实验 |
| 结构化存储 | SQLite + JSONL | 原始事件、记忆版本、元数据 |
| DLM 训练框架 | [dLLM](https://github.com/ZHZisZZ/dllm) | Dream/LLaDA 训练、推理和评估 |

**模型选择依据：** Dream 7B 有公开权重、推理代码和 SFT 训练脚本；官方仓库给出的当前上下文长度为 2,048 tokens，推理建议至少 20GB GPU 显存。因此首轮采用”先检索、再生成”的短上下文设计，不把整段长历史直接输入 DLM。dLLM 提供 Dream/LLaDA 训练流程，并支持 LoRA、DeepSpeed 和 FSDP。正式实验前固定仓库 commit、模型 revision 和依赖版本。

**本轮模型比较修订：** 原始 Dream Base SFT 与 Qwen Instruct SFT 已作为第一轮结果保留。由于两者起始指令对齐状态不对称，新增 Dream Instruct SFT，形成 Dream Base SFT / Dream Instruct SFT / Qwen Instruct SFT 三条比较轨道。受计算预算约束，不训练 Qwen2.5-7B Base；因此 Instruct-to-Instruct 结果更有解释力，但仍不能视为完全隔离架构变量的因果实验。

## 3. 数据集与数据处理

### 3.1 评测数据集

| 数据集                                                         | 定位                                                                                          | 使用方式                                                   |
|:---------------------------------------------------------------|:----------------------------------------------------------------------------------------------|:-----------------------------------------------------------|
| [LoCoMo](https://github.com/snap-research/LoCoMo)              | 长期多 session 对话；含事件摘要和 QA 标注                                                     | 对话记忆 sanity check；不用于训练                          |
| [LongMemEval](https://github.com/xiaowu0162/LongMemEval)       | 500 个问题，覆盖信息提取、多 session 推理、知识更新、时间推理和拒答                           | 主要对话记忆评测；使用清理后的官方版本                     |
| [LongMemEval-V2](https://github.com/xiaowu0162/LongMemEval-V2) | 451 个问题、1,870 条 Agent 轨迹，覆盖静态状态、动态状态、工作流、环境陷阱和前提识别           | **主要 Agentic Memory 评测**；先跑 Small，再跑 Medium      |
| [AMA-Bench](https://github.com/AMA-Bench/AMA-Bench)            | 201 个轨迹样本、2,418 个 QA，覆盖 Recall、Causal Inference、State Updating、State Abstraction | 评估长程 Agent 轨迹记忆；官方发布为 test split，不作训练集 |
| [MemoryArena](https://memoryarena.github.io/)                  | 多 session、子任务相互依赖的 Agent 任务                                                       | 最终验证记忆是否改善后续行动与任务完成                     |

**数据使用原则：**

1. 上述 Benchmark 仅用于验证；不将其测试问题、答案或标注作为训练目标。
2. LoCoMo 只有 10 段对话，单独结果不具统计代表性，需与 LongMemEval 及 Agentic Benchmark 联合报告。
3. LongMemEval-V2 和 AMA-Bench 的超长轨迹采用流式写入与增量记忆，不尝试一次性塞入 DLM 上下文。
4. 按官方评测协议保留测试划分；所有方法使用相同 Reader、检索预算和记忆 Token Budget。

### 3.2 训练数据：构建 MemOps-Train

目前没有一个公认的现成数据集，能直接提供完整的”记忆整合—编辑—联想召回—证据追溯”监督标签。建议构建可复现的 `MemOps-Train`，由真实公开数据、可控合成数据和教师模型标注组成。

| 数据来源                                                  | 具体用途                                       | 处理方式                                                          |
|:----------------------------------------------------------|:-----------------------------------------------|:------------------------------------------------------------------|
| [Multi-Session Chat (MSC)](https://parl.ai/projects/msc/) | 多 session 对话与用户偏好变化                  | 使用官方 train split；按完整对话链切分，教师模型生成记忆目标      |
| [ALFWorld](https://github.com/alfworld/alfworld)          | Agent 的 action、observation、reward、任务状态 | 从 train 环境采集轨迹；保存每一步动作与环境反馈                   |
| 自建状态/事件模拟器                                       | 可控的事实更新、冲突、因果链和部分线索         | 程序化生成事件序列、状态真值、证据 ID 和 QA                       |
| 可选 WebArena 采集轨迹                                    | 浏览器 Agent 的工作流、环境状态和失败经验      | 在自托管环境中运行训练 Agent 并记录轨迹；不使用官方测试任务作训练 |

**首轮数据规模目标：** 20k–30k 个监督样本，按任务大致均衡： - Consolidation：25% - Editing：30% - Associative Recall：25% - State/Causal Abstraction：20%

数据生成步骤：

1. **规范化事件：** 统一为 `event_id, timestamp, actor, action, observation, result, task_id`；保留原始文本。
2. **构造监督目标：** 使用较强 AR 教师模型（例如可部署的 Qwen 大模型）生成目标记忆、编辑操作和召回证据；教师不得访问评测集。
3. **程序校验：** 检查时间顺序、实体 ID、状态变更、source ID 是否存在；合成数据的事实与因果标签以程序真值为准。
4. **人工抽检：** 至少抽检 1,000 条，重点检查错误归纳、错误覆盖、过时信息和无证据推断。
5. **数据切分：** 按用户/对话/任务模板/轨迹来源分组后切分 80/10/10；不能把同一条轨迹的不同片段随机分到 train 和 test。

### 3.3 统一记忆格式

原始事件不可覆盖；生成记忆采用版本化 JSON：

``` json
{
  "memory_id": "mem_001",
  "type": "fact|preference|event|procedure|state|causal_rule",
  "subject": "agent_or_entity",
  "relation": "uses|prefers|causes|supersedes",
  "object": "memory content",
  "valid_from": "timestamp",
  "valid_to": null,
  "confidence": 0.92,
  "source_event_ids": ["evt_014", "evt_027"],
  "links": [{"type": "supports|contradicts|causes", "target_id": "mem_002"}],
  "version": 1,
  "status": "active|superseded|uncertain"
}
```

Editing 输出 patch，不直接重写整库：

``` json
{
  "operations": [
    {
      "op": "add|update|supersede|deprecate|link",
      "target_memory_id": "mem_001",
      "source_event_ids": ["evt_031"],
      "payload": {}
    }
  ]
}
```

每条派生记忆必须带 `source_event_ids`；无法找到证据时标记 `uncertain` 或 abstain，不得把模型推断写成用户事实。

## 4. 模型训练

### 4.1 训练方式

- **Dream Base 轨道：** `Dream-org/Dream-v0-Base-7B`，原始 Memory SFT 已完成，作为 Base 初始化基线保留。
- **Dream Instruct 补充轨道：** `Dream-org/Dream-v0-Instruct-7B`，在同一 MemOps V2 训练数据上进行 Memory SFT；这是本轮新增训练。
- **AR 对照轨道：** `Qwen2.5-7B-Instruct`，原始同数据 SFT 已完成，作为 AR Instruct 基线保留。
- **不开展：** `Qwen2.5-7B` Base SFT；这是为控制训练时间和计算成本作出的明确取舍。
- **训练框架：** 优先使用 dLLM 的 Dream SFT pipeline；固定代码 commit。Dream Base 和 Dream Instruct 使用同一 Dream 训练目标及兼容的训练实现。
- **目标格式：** `prompt → structured memory JSON / patch JSON / evidence IDs`。
- **Dream 目标函数：** 使用 masked discrete diffusion 的 SFT 目标；Prompt 保持可见，对 Target 按随机 mask ratio 加噪，只在被 Mask 的 Assistant Target Token 上计算预测损失。
- **AR 目标函数：** Qwen 使用其原生 causal next-token SFT objective，只对 Assistant Target Token 计算损失。
- **任务标识：** 在 Prompt 中明确指定 `[CONSOLIDATE]`、`[EDIT]`、`[RECALL]`、`[ABSTRACT]`，避免不同任务输出混淆。

### 4.2 首轮超参数

| 参数                 | 建议初值                             |
|:---------------------|:-------------------------------------|
| Fine-tuning          | LoRA；显存充足时再做 full SFT        |
| LoRA rank / alpha    | 16 / 32                              |
| LoRA dropout         | 0.05                                 |
| Precision            | BF16                                 |
| Optimizer            | AdamW                                |
| Learning rate        | LoRA 从 5e-5 起；full SFT 从 1e-5 起 |
| Epoch                | 2–3，按验证集早停                    |
| Warmup               | 3% steps                             |
| Max sequence length  | 2,048                                |
| Effective batch size | 32–64，按显存调整                    |
| Seed                 | 至少 3 个随机种子用于最终比较        |

上述为实验起始值，不是已验证的最优超参数。先用 1k–2k 样本做训练冒烟测试，再跑完整数据；学习率至少比较 1e-5、2e-5、5e-5。若 LoRA 与当前 DLM 实现不兼容，则使用官方 full-SFT 配方，不自行假定训练接口兼容。

**Dream Instruct 补充实验的具体执行约束：**

1. 复用与 Dream Base / Qwen Instruct 完全相同的 MemOps V2 Train、Dev、Held-out Test、Prompt 语义和 Scorer。
2. 先在原 192 条 Smoke 子集上运行 Dream Instruct Zero-shot 与 5-epoch SFT Smoke；通过后再进行完整训练。
3. 完整训练先以 seed 42 扫描 `1e-5 / 2e-5 / 5e-5`，在 Dev 上按预先固定的 Macro Score 选 LR。
4. Dream Instruct 独立扫描 diffusion steps `64 / 128 / 256`；不能直接假定 Dream Base 的最佳 Steps 适用。
5. 选型后补齐 seed 123、3407，最终使用三个种子在 Held-out Test 上评测。
6. Dream Instruct 使用自己的 Tokenizer 审计长度；生成预算沿用原实验共同预算。若不能满足，不得单方面改变预算或截断目标。
7. 所有补充产物写入独立目录，不覆盖原始 Dream Base / Qwen Instruct 结果和原锁定配置。

### 4.3 训练产物

分别保存： - `dream-memory-consolidation` - `dream-memory-editing` - `dream-memory-recall` - `dream-memory-multitask`

首轮优先训练一个多任务模型；只有任务间出现明显负迁移，再拆成独立模型。保留每个 checkpoint 的训练数据版本、配置、随机种子和验证结果。

## 5. 推理与记忆维护流程

### 5.1 Ingestion

1.  将新对话或 Agent 轨迹转成事件记录。
2.  按 session / task / 状态变化切分；每个 chunk 建议 256–512 tokens。
3.  原始事件写入只追加的 JSONL；生成记忆写入 SQLite，并记录版本。
4.  对事件和记忆计算 BGE-M3 embedding，写入 FAISS；BM25 建立关键词索引。

### 5.2 Retrieval

- BM25 与 BGE-M3 各召回 Top-20。
- 合并去重后，可用 reranker 取 Top-6 至 Top-8。
- 将候选记忆、时间戳、来源 ID 和当前任务一起送入 DLM。
- 输入总长度不得超过 Dream 的 2,048-token 上下文；超长历史必须先检索和压缩。

### 5.3 DLM 操作

| 操作        | 触发时机                              | 输入                 | 输出                                |
|:------------|:--------------------------------------|:---------------------|:------------------------------------|
| Consolidate | 每个 session 结束或累计新事件达到阈值 | 新事件 + 相关旧记忆  | 去重、归纳后的记忆记录              |
| Edit        | 新信息与旧记忆相冲突或状态变化        | 旧记录 + 新证据      | add/update/supersede 等 patch       |
| Recall      | 用户提出需要历史经验的问题            | Query + 检索候选     | 相关 memory ID、source ID、简短证据 |
| Abstract    | 任务完成或连续出现相似经历            | 多条事件/记忆 + 结果 | 可迁移的程序、因果规则或失败经验    |

**推理参数扫描：** `max_new_tokens=256/512`；`steps=64/128/256`；比较 entropy 与 confidence-based remasking；temperature 从 0.0–0.2 扫描。记录质量、延迟和显存，不预设 Diffusion 一定更快。

### 5.4 验证与写入

DLM 输出后必须经过：

1. JSON Schema 校验；
2. `source_event_ids` 存在性校验；
3. 对照源事件检查事实支持与时间有效性；
4. 冲突检查：旧记录设为 superseded，不物理删除；
5. 通过后写入新版本；失败则保留原记忆并回退到原始证据检索。

Recall 阶段让 DLM 返回证据 ID，而不是自由编造历史事实；固定 Reader 只根据证据作答，证据不足时允许 abstain。

## 6. 五阶段实验设计

### Stage 1 — Global Refinement

- **输入：** 8–16 条相关事件/旧记忆。
- **输出：** 结构化高层记忆及其证据 ID。
- **对照：** Raw RAG、AR Summary、AR Reflection、DLM Refinement。
- **数据：** MemOps-Train dev；LoCoMo、LongMemEval 做外部评测。
- **指标：** Fact Precision/Recall/F1、Event Coverage、Redundancy、Compression Ratio、Evidence Attribution Accuracy。
- **通过条件：** 在相同 Token Budget 下，事实 F1 或覆盖率有稳定提升，且证据归因不下降。

### Stage 2 — Memory Editing

- **输入：** 旧记忆版本 + 新事件 + 相关证据。
- **输出：** 最小化 patch；支持新增、修正、废弃、合并和建立关系。
- **数据：** MemOps-Train 的时间变化/冲突样本；LongMemEval 的 Knowledge Update、Temporal Reasoning 子集。
- **指标：** Update Exact Match、Conflict Resolution Accuracy、Stale Fact Rate、Unchanged Fact Retention、Unsupported Edit Rate。
- **通过条件：** 新状态更新正确，同时不破坏未被新证据影响的旧事实。

### Stage 3 — Associative Recall

- **输入：** 不完整 Query + Retriever 候选记忆。
- **输出：** 相关 memory ID、证据 ID、必要时的因果/时间链。
- **对照：** BM25、Vector Search、Hybrid Retrieval、Hybrid + AR Reranker、Hybrid + DLM Recall。
- **数据：** LoCoMo 多跳/时间问题、LongMemEval、AMA-Bench。
- **指标：** Recall@K、MRR、nDCG、Evidence Precision/Recall、Reader QA Accuracy、Abstention Accuracy。
- **通过条件：** 在相同候选数与上下文预算下，证据召回或最终 QA 有显著提升。

### Stage 4 — Latent Memory Modeling（探索性）

仅在 Stage 1–3 已显示 DLM 有收益后启动。此阶段不是直接把文本 DLM 称为 Latent Diffusion：需要额外的记忆 Encoder、Latent Denoiser 和 Decoder。

- Encoder：将结构化记忆编码为固定数量 latent slots。
- Denoiser：对 latent slots 加噪并学习条件去噪，条件包括 Query、实体和时间信息。
- Decoder：将去噪后的 latent slots 解码为结构化记忆，并输出证据引用。
- 损失：latent denoising loss + reconstruction loss + contrastive retrieval loss。
- 对照：Text Memory、Embedding-only Memory、Latent Memory。
- 指标：重构 Fact F1、检索 Recall@K、压缩率、下游 QA/任务成功率。
- 约束：相同存储字节数和相同 Reader Token Budget；latent 不得丢失证据链。

### Stage 5 — End-to-End Agent Evaluation

- **主评测：** MemoryArena，验证早期 session 的经验能否指导后续相关任务。
- **轨迹评测：** LongMemEval-V2、AMA-Bench，验证长轨迹记忆构建与检索。
- **流程：** 按时间顺序插入轨迹 → DLM 更新记忆 → 收到后续任务 → 检索记忆 → 固定 Agent/Reader 执行。
- **对照：** No Memory、Raw RAG、AR Summary/Reflection、A-MEM、DLM Memory。
- **指标：** Task Success Rate、Answer Accuracy、Causal/State QA Accuracy、经验迁移成功率、Latency、GPU/Token Cost。
- **通过条件：** DLM Memory 在至少一个真实 Agentic Benchmark 上提升任务表现，而不是只提高摘要相似度或记忆检索分数。

## 7. Baseline、控制变量与消融

### 7.1 必须比较的 Baseline

1.  **No Memory：** 不提供历史记忆。
2.  **Raw RAG：** 只检索原始事件。
3.  **AR Summary：** Qwen2.5-7B-Instruct 总结和更新记忆；同数据 SFT 版本作为主要 AR 写入基线。
4.  **AR Reflection：** 同规模 AR 模型生成高层经验。
5.  **A-MEM：** 使用其公开实现作为 Agentic Memory 组织基线。
6.  **DLM Memory — Base：** Dream-v0-Base-7B 负责整合、编辑和召回；保留原 SFT 结果。
7.  **DLM Memory — Instruct：** Dream-v0-Instruct-7B 经同一记忆任务 SFT 后负责整合、编辑和召回；本轮新增。
8.  **Oracle Evidence（上界）：** 直接提供标注证据，估计 Reader 上限。

### 7.2 控制变量

固定 Reader、Embedding、Retriever、候选数、记忆 Token Budget、数据顺序、提示模板和解码预算。Dream Base、Dream Instruct 与 Qwen Instruct 使用相同的 MemOps V2 Train / Dev / Test、相同任务目标和相同评分规则；各模型按预先固定的 Dev 规则独立选择适合自身的 LR 和 Dream diffusion steps。DLM 与 AR 写入模型尽量采用近似参数规模、相同训练样本和相同评测流程。

解释结果时区分两类比较：Dream Base SFT vs Dream Instruct SFT 用于观察 Dream 初始化方案差异；Dream Instruct SFT vs Qwen Instruct SFT 是更接近 Instruct-to-Instruct 的主比较。由于没有训练 Qwen Base，且不同模型的预训练、指令后训练、Tokenizer 和生成目标不同，仍不得将结果表述为严格隔离架构因素的因果实验。

### 7.3 关键消融

- 去掉 Global Refinement；
- 去掉 Editing；
- 去掉证据 ID 约束；
- 仅 Vector / 仅 BM25 / Hybrid Retrieval；
- 不同 DLM diffusion steps；
- Text Memory vs Latent Memory；
- 固定存储预算下比较不同方法；
- 比较零样本 DLM 与 SFT DLM。
- 比较 Dream-v0-Base-7B SFT 与 Dream-v0-Instruct-7B SFT，分析 Dream 指令对齐初始化的影响。
- 比较 Dream-v0-Instruct-7B SFT 与 Qwen2.5-7B-Instruct SFT；不为追求矩阵完整性额外训练 Qwen2.5-7B Base。

最终结果至少运行 3 个随机种子；报告均值、标准差或 bootstrap 置信区间。LLM-as-a-Judge 只能作为补充，优先采用可程序验证的事实、状态和任务指标。

## 8. 工程目录建议

``` text
agentic-dlm-memory/
├── configs/
│   ├── dream_sft.yaml
│   ├── retrieval.yaml
│   └── evaluation.yaml
├── data/
│   ├── raw/
│   ├── processed/
│   ├── memops_train/
│   └── benchmark_adapters/
├── src/
│   ├── ingestion/
│   ├── retrieval/
│   ├── memory/
│   │   ├── consolidate.py
│   │   ├── edit.py
│   │   ├── recall.py
│   │   ├── latent.py
│   │   └── validator.py
│   ├── models/
│   └── evaluation/
├── scripts/
│   ├── build_memops_data.py
│   ├── train_dlm.sh
│   ├── run_stage1_5.sh
│   └── analyze_results.py
├── outputs/
└── reports/
```

## 9. 执行顺序与里程碑

| 周次 | 工作                                                      | 交付物                       |
|:-----|:----------------------------------------------------------|:-----------------------------|
| 1    | 环境固定、数据 Adapter、SQLite/FAISS、Raw RAG/AR Baseline | 可复现的评测 Pipeline        |
| 2    | MSC/ALFWorld 数据处理、合成器、教师标注和人工抽检         | MemOps-Train v1              |
| 3    | Dream SFT 与 Stage 1                                      | Refinement checkpoint + 指标 |
| 4    | Stage 2 Editing                                           | Patch 模型 + 更新评测        |
| 5    | Stage 3 Recall                                            | Recall 模型 + 检索评测       |
| 6    | LongMemEval、LoCoMo、AMA-Bench、LongMemEval-V2            | 外部记忆评测报告             |
| 7    | MemoryArena 端到端；达到前置条件后开展 Stage 4            | Agent 任务结果 / Latent 原型 |
| 8    | 消融、统计检验、效率分析和复现实验                        | 最终实验报告                 |

## 10. 最小可行实验（先跑通）

最小可行实验不必同时训练所有候选模型。按以下顺序快速验证：

1.  用 2k–5k 条 MemOps 样本，先训练一个 Dream 7B 多任务 LoRA checkpoint。
2.  先完成 Global Refinement 与 Editing；验证 JSON 合法率、事实 F1 和更新准确率。
3.  加入 Hybrid Retrieval，完成 Associative Recall。
4.  在 LongMemEval-S、LoCoMo 上做第一轮对比；通过后再跑 LongMemEval-V2 和 AMA-Bench。
5.  最后接入 MemoryArena；只有端到端指标有收益，才投入 Latent Memory。

**当前 V2 比较阶段的补充说明：** 原始 Dream Base SFT 与 Qwen Instruct SFT 已完成；在继续 Stage 3 前，优先补充 Dream Instruct SFT。该补充实验只增加 Dream Instruct 一条训练轨道，不增加 Qwen Base SFT；沿用同一 MemOps V2 数据、Dev 选型规则和 Held-out Test 协议。完成后再根据 Dream Instruct SFT 相对 Dream Base SFT、Qwen Instruct SFT 的结果决定是否推进 Recall。

**首轮论文主线建议：** 先把贡献集中在 `DLM-based Memory Consolidation + Editing`，把 Associative Recall 作为扩展，把 Latent Memory 作为后续探索。这样最容易形成可复现、可证伪的研究闭环。

## 11. 参考资料

- Dream 7B 论文与代码：[Paper](https://arxiv.org/abs/2508.15487) · [Official Repo](https://github.com/DreamLM/Dream)
- dLLM 训练/推理框架：[Paper](https://aclanthology.org/2026.acl-demo.8/) · [Official Repo](https://github.com/ZHZisZZ/dllm)
- LoCoMo：[Official Dataset and Code](https://github.com/snap-research/LoCoMo)
- LongMemEval：[Official Dataset and Code](https://github.com/xiaowu0162/LongMemEval)
- LongMemEval-V2：[Official Dataset and Code](https://github.com/xiaowu0162/LongMemEval-V2)
- AMA-Bench：[Paper](https://arxiv.org/abs/2602.22769) · [Official Repo](https://github.com/AMA-Bench/AMA-Bench)
- MemoryArena：[Project Page and Dataset](https://memoryarena.github.io/)
- Multi-Session Chat：[ParlAI Dataset](https://parl.ai/projects/msc/)
- ALFWorld：[Official Repo](https://github.com/alfworld/alfworld)
- WebArena：[Official Repo](https://github.com/web-arena-x/webarena)
- A-MEM：[Paper](https://arxiv.org/abs/2502.12110) · [Code](https://github.com/agiresearch/A-mem)
