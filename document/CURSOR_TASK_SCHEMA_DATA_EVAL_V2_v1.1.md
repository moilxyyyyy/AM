## Changelog

- **v1.1｜2026-12-12**
  - 仅更新第 9 节“本轮完成后的下一步”，使后续训练路线与新增 Dream Instruct SFT 补充实验保持一致。
  - 明确后续训练比较包括 Dream Base SFT、Dream Instruct SFT、Qwen Instruct SFT；不增加 Qwen Base SFT。
  - 本文件所定义的 Schema、Patch、Validator、Simulator、Gold 数据和 Step 1--5 实施范围均不变。
- **v1.0｜2026-12-10**：原始 Memory Schema、Patch 与 MemOps V2 实施任务规格。

# Cursor 执行任务：Memory Schema、Patch 与 MemOps V2

> **任务规格版本：** 1.1\
> **创建日期：** 2026-12-12（仅更新后续路线说明）\
> **目标仓库：** `ur-lab/Agent-Memory`\
> **用户提供的原始基准提交：** `3b96cbe`（Gitee `main`）\
> **本任务范围：** 历史实施路线 Step 1--5；本次不重新执行 Step 1--5\
> **执行原则：** 保留 V1；新增 V2；不训练模型、不改 dLLM 底层。

------------------------------------------------------------------------

## 0. 给 Cursor 的执行指令

本文件是已经完成的 Step 1--5 历史任务规格归档。**本次不要重新执行第 0--8 节中的代码修改、数据生成或测试任务。** 第 9 节仅用于说明当前后续训练路线；本文件所定义的 V2 协议仍是后续训练任务必须遵守的既有规范。

开始前：

1.  执行
    `git status --short`，记录当前工作区状态。不得覆盖或丢弃用户已有改动。
2.  执行 `git branch --show-current` 和
    `git rev-parse --short HEAD`。用户提供的基准提交为 `3b96cbe`。若
    HEAD 不一致，不要 reset、rebase
    或切换分支；先在当前工作区继续只读核查，并在最终报告中说明差异。
3.  确认当前仓库包含
    `agentic-dlm-memory/src/models/writers.py`。该文件在用户提供的 ZIP
    中已存在。
4.  本任务以当前仓库实际代码为准。如果代码与本规格中的路径或接口略有差异，先查明调用关系，再做最小兼容修改；不要猜测函数签名。
5.  先运行现有测试，记录基线结果，再开始修改。

**重要：** 用户提供的 ZIP 不含 `.git` 历史，因此 ZIP
内容本身不能证明提交哈希。当前 Cursor 工作区才是核验 `3b96cbe` 的位置。

------------------------------------------------------------------------

## 1. 本轮目标与边界

### 1.1 目标

针对 V1 开发集暴露的失败，建立一个可训练、可验证的 V2 记忆生成协议：

-   **Consolidation：** 模型只生成语义记忆草稿（Memory
    Draft），不再生成数据库管理字段。
-   **Editing：** 模型只生成最小化、严格定义的
    Patch；新增事实、替换事实和 No-op 均有明确语义。
-   **Validator：** 校验
    JSON、Schema、事件引用、结构化证据支持、目标记忆及时间关系。
-   **Patch Applier：** 将模型 Patch 确定性地转换成完整的版本化 Memory
    Record。
-   **MemOps V2：** 生成包含新增、替换、重复、无关事件和 No-op
    的数据；Gold Target 与新 Schema 完全一致。
-   **Evaluation：** 严格评估 Draft、Patch 和 Patch 应用后的最终状态。

### 1.2 本轮只做 Step 1--5

本轮包含：

1.  Schema 重构（向后兼容地增加 V2 Schema）。
2.  Consolidation / Editing Prompt V2。
3.  V2 Validator 和确定性 Patch Applier。
4.  MemOps V2 Simulator、Gold Serializer 和数据生成脚本。
5.  V2 单元测试、数据完整性测试和评测器测试。

### 1.3 明确不做

本轮**不要**：

-   启动 Dream 或 Qwen 训练。
-   修改 LoRA rank、学习率、epoch、batch size 或 diffusion objective。
-   修改 `third_party/dllm/` 中任何文件。
-   修改 `models/`、`src/models/writers.py` 的模型实现或生成算法。
-   开展 Qwen 同数据 SFT、公平模型对照或多随机种子正式实验。
-   开展 Recall、Latent Memory、MemoryArena、LongMemEval 等新
    Benchmark。
-   重构 Hybrid Retriever 或 Stage 3 检索流程。
-   把本轮扩大成在线 Agent 系统或完整 Link Graph 工程。
-   覆盖 V1 数据、预测、指标、checkpoint 或 `PROGRESS_1.md`。
-   自动修复模型生成的事实、关系、证据或缺失字段。

------------------------------------------------------------------------

## 2. 已核实的 V1 基线与必须解决的问题

以下依据当前仓库源码和 `PROGRESS_1.md`：

1.  `src/memory/schema.py` 当前的 `MEMORY_SCHEMA` 是完整持久化记录
    Schema，包含
    `memory_id`、`valid_from`、`version`、`status`、`confidence`、`links`
    等字段。V1 直接要求模型生成这些字段。
2.  `src/memory/prompts.py` 的 Consolidation Prompt 只给出
    `{"memories": [...]}`，没有把完整字段 Schema 写入提示；Editing
    Prompt 仍列出 `update`、`deprecate`、`link` 等操作。
3.  `src/memory/validator.py` 主要检查完整记录 Schema、Event ID
    是否存在和部分目标 ID；没有严格检查完整输出封装、`supersede + add`
    配对及事实是否被所引事件支持。
4.  `src/memory/edit.py` 的 V1 `operations_between()` 把完整 Memory
    Record 放进 `add.payload`；`apply_operations()`
    对找不到的目标会静默跳过，且只做浅拷贝。
5.  V1 编辑训练样本的 Gold 操作序列全部是
    `supersede, add, supersede, add`：没有独立新增事实，也没有空
    Patch。V1 每个 Edit 样本都包含两次替换。
6.  V1 Consolidation / Editing 目标使用完整 Memory Record 或完整记录
    Payload，输出冗长，且容易出现模型与 Schema 不一致。
7.  `src/evaluation/metrics.py` 的 `update_exact_match`
    只比较简化后的操作语义，不是完整 Patch Exact
    Match；当前也没有严格的最终版本状态匹配指标。
8.  `src/ingestion/store.py` 已有 `(memory_id, version)` 主键和版本化
    SQLite 表。本轮不需要重做数据库架构。
9.  `src/models/writers.py` 已在当前 ZIP 中；本轮不需要改写模型加载或
    DreamSampler。
10. 在本次检查环境中，现有测试结果为 **10 passed、2
    failed**；两个失败均因环境缺少
    `rank_bm25`（`ModuleNotFoundError`），不是本轮代码引入的回归。Cursor
    应在项目完整依赖环境中复测；若仍缺包，应明确报告，不要为绕过依赖而修改
    Retriever。

V1 数据、Manifest、预测、指标、训练日志和 checkpoint
必须保留，作为可复现 Baseline。允许修改共享源码，但必须保持 V1 API
和既有行为兼容。

------------------------------------------------------------------------

## 3. V2 统一数据协议

### 3.1 核心分层

必须严格区分：

-   **Memory Draft：** DLM 生成的语义内容。
-   **Memory Record：** 应用层构造并持久化的完整记忆记录。

模型不再生成
`memory_id`、`version`、`valid_from`、`valid_to`、`status`、`confidence`
或 `links`。

### 3.2 Memory Draft Schema

Draft 的字段必须且只能是：

``` json
{
  "type": "state",
  "subject": "user_0999",
  "relation": "works_on",
  "object": "the quarterly report",
  "source_event_ids": ["evt_0999_005", "evt_0999_009"]
}
```

约束：

-   `type` 必须属于现有 `MEMORY_TYPES`。
-   `subject`、`relation`、`object` 必须是非空字符串。
-   `source_event_ids` 必须是非空、无重复的字符串数组。
-   不允许额外字段。
-   每个 Draft 表示一个原子事实。
-   同一事实的重复支持事件可以合并到同一
    Draft，但不能引用不支持该事实的事件。

### 3.3 Consolidation Output

顶层只能包含 `memories`：

``` json
{
  "memories": [
    {
      "type": "preference",
      "subject": "user_0999",
      "relation": "prefers_drink",
      "object": "barley tea",
      "source_event_ids": ["evt_0999_010"]
    }
  ]
}
```

没有可保存事实时必须返回：

``` json
{"memories": []}
```

### 3.4 Editing Patch Schema

V2 第一轮只允许两个操作：`add` 和 `supersede`。不要让模型输出没有 Gold
监督的 `update`、`deprecate`、`link`。

**新事实：** `target_memory_id` 为 `null`。

``` json
{
  "op": "add",
  "target_memory_id": null,
  "source_event_ids": ["evt_001"],
  "payload": {
    "type": "preference",
    "subject": "user_0001",
    "relation": "prefers_drink",
    "object": "coffee"
  }
}
```

**替换已有事实：** 必须先 `supersede`，紧接着 `add`；两条操作使用同一
`target_memory_id` 和相同 `source_event_ids`。

``` json
{
  "operations": [
    {
      "op": "supersede",
      "target_memory_id": "mem_user_0001_prefers_drink",
      "source_event_ids": ["evt_002"],
      "payload": {}
    },
    {
      "op": "add",
      "target_memory_id": "mem_user_0001_prefers_drink",
      "source_event_ids": ["evt_002"],
      "payload": {
        "type": "preference",
        "subject": "user_0001",
        "relation": "prefers_drink",
        "object": "tea"
      }
    }
  ]
}
```

**不需要更新：**

``` json
{"operations": []}
```

严格规则：

-   `supersede` 的目标必须是输入中的 Active Memory。
-   `supersede` 的 `payload` 必须是空对象。
-   `supersede` 必须紧邻一个后续 `add`，两者目标 ID 和证据 ID 完全一致。
-   替换时，`add.payload.subject` 和 `relation`
    必须与被替换记录一致，`object` 必须发生变化。
-   新事实 `add` 的 `target_memory_id` 必须为
    `null`，且输入旧记忆中不能已有相同 Active `(subject, relation)`。
-   替换型 `add` 的 `target_memory_id` 必须等于配对 `supersede` 的目标
    ID。
-   不允许孤立 `supersede`、孤立的非空目标
    `add`、重复修改同一逻辑事实或未知操作。
-   每条操作必须引用至少一个本批次 `new_events` 中的 Event ID。
-   同一条事实变更的 `supersede` 与 `add` 必须引用相同证据。
-   不得物理删除旧记录。

### 3.5 Memory Record 的程序化物化规则

完整记录继续使用现有存储字段：

``` text
memory_id
type
subject
relation
object
valid_from
valid_to
confidence
source_event_ids
links
version
status
```

应用层负责生成：

-   `memory_id`：使用稳定的 `(subject, relation)` 确定性 ID；沿用现有
    `mem_{subject}_{relation}`
    风格，并对非法字符做稳定规范化。发生规范化碰撞时必须报错，不能覆盖。
-   `valid_from`：取被引用支持事件中最早的有效时间。
-   `valid_to`：替换时取新值开始生效的 `valid_from`；其他情况下为
    `null`。
-   `version`：新逻辑记忆从 1 开始；替换时沿用同一逻辑
    ID，递增到旧版本最大值 + 1。
-   `status`：新记录为 `active`；旧记录替换后为 `superseded`。
-   `links`：本轮先生成空数组；不要生成自指向的 `contradicts` Link。
-   `confidence`：本轮不由模型编造。持久化字段允许
    `null`，表示尚未校准。保留 V1 Gold 中已有的数值置信度。

Consolidation
的完整快照版本号应由程序依据事件历史中的值变化次数推导，沿用现有
`latest_active_facts()` 的版本语义；不要让模型生成版本号。

证据时间必须从事件表中读取并解析。无法解析时间、引用不存在事件或引用事件不支持事实时，拒绝物化。

------------------------------------------------------------------------

## 4. 逐文件修改要求

尽量采用新增 V2 API 的方式，保留现有 V1 API 和测试，不要为了 V2 直接破坏
V1。

### 4.1 `src/memory/schema.py`

保留现有
`MEMORY_SCHEMA`、`OPERATION_SCHEMA`、`make_memory()`、`fact_key()`、`norm_text()`
等 V1 接口。

新增：

-   `MEMORY_CONTENT_SCHEMA`
-   `MEMORY_DRAFT_SCHEMA`
-   `CONSOLIDATION_OUTPUT_SCHEMA_V2`
-   `EDIT_OPERATION_SCHEMA_V2`
-   `EDIT_OUTPUT_SCHEMA_V2`
-   `memory_to_draft(memory)`
-   `memory_id_for(subject, relation)`

Schema 必须设置 `additionalProperties: false`。Draft 和 Patch
的数组字段应约束非空及唯一性。

`MEMORY_SCHEMA.confidence` 若需要支持 V2 的 `null`，应采用兼容方式允许
`number | null`；`make_memory()` 保持现有默认值和旧调用兼容。

### 4.2 `src/memory/prompts.py`

保留原有 V1 Prompt 函数，新增：

-   `consolidate_prompt_v2(events)`
-   `edit_prompt_v2(old_memories, new_events)`

Prompt 必须完整列出字段名、字段类型、允许值和操作规则；至少提供：

-   Consolidation 正常输出示例和空结果示例。
-   Editing 新事实 add 示例。
-   Editing supersede + add 替换示例。
-   Editing 空 Patch 示例。

Editing Prompt 只允许
`add`、`supersede`。明确告诉模型：重复事实、无关工具行为、没有状态变化的确认都应返回空
Patch。

Old Memories 只展示当前 Active 记录以及完成替换所需的
ID、版本、事实字段和来源信息。事件输入仍使用现有事件文本格式，不把模拟器隐藏字段直接塞进
Prompt。

### 4.3 `src/memory/validator.py`

保留 V1 Validator 接口，新增：

-   `validate_memory_draft_v2(draft, event_map)`
-   `validate_consolidation_output_v2(payload, events)`
-   `validate_edit_output_v2(payload, old_memories, new_events)`

检查至少包括：

1.  顶层只能有规定的一个键。
2.  Schema、字段类型、枚举、空值和额外字段。
3.  Event ID 存在且属于当前事件窗口。
4.  `source_event_ids` 非空、唯一。
5.  在当前合成数据中，引用事件必须是 `assert_fact`，且结构化
    `observation` 的 `subject`、`relation`、`object`、`type` 与 Draft
    一致。
6.  不允许把 `observe` 噪声事件当作事实证据。
7.  Editing 目标 ID 必须存在且为 Active。
8.  `supersede + add` 配对、相邻顺序、相同 target 和相同 source IDs。
9.  替换前后 subject/relation 一致、object 不同。
10. 新增事实不能与输入 Active Memory 的 `(subject, relation)` 冲突。
11. 时间戳可解析；替换的新值开始时间不得早于或等于旧值的 `valid_from`。
12. 不允许重复操作同一逻辑事实。

不要把"Event ID
存在"当成"事实受证据支持"。对于本轮的程序化合成数据，必须使用
`observation` 做确定性支持检查。未来处理只有自然语言、没有结构化
Observation 的数据时，应明确标记为"语义支持无法由此 Validator
确认"，不能伪称已经验证。

### 4.4 新增 `src/memory/patch_applier.py`

实现纯函数式、可测试的 Patch 应用逻辑，例如：

``` python
apply_edit_patch(
    old_memories: list[dict],
    payload: dict,
    new_events: list[dict],
) -> list[dict]
```

要求：

-   应用前调用 V2 Validator；非法 Patch 必须抛出明确异常，不得静默跳过。
-   不修改传入的 `old_memories`。
-   使用深拷贝或等价不可变处理。
-   `supersede` 更新旧版本状态及 `valid_to`，但不删除记录。
-   配对 `add` 创建新版本。
-   新增事实使用 `memory_id_for()`，版本从 1 开始。
-   替换事实复用原 `memory_id`，版本递增。
-   所有派生字段均由程序生成。
-   不生成自指向 Link。
-   不允许目标不存在、目标非 Active、版本冲突或逻辑 ID 碰撞。
-   支持幂等重放：同一 Patch
    已经完整应用时，再次应用不得创建重复版本；若当前状态与 Patch
    冲突，应明确报错。
-   任一操作失败时，不得返回部分更新结果。

同时提供用于生成 Gold Patch 的程序化函数（可以放在 `src/memory/edit.py`
或新模块），输入 `old_memories + new_events`，输出与 V2 Patch Schema
完全一致的最小 Gold Patch。不要复用 V1 的完整 Record Payload 格式。

### 4.5 `src/memory/consolidate.py` 与 `src/memory/edit.py`

保留 V1 的
`latest_active_facts()`、`operations_between()`、`apply_operations()`，避免破坏旧数据和旧测试。

如需共享逻辑，新增 V2 专用函数：

-   将完整 Gold Memory 转成 Draft。
-   从事件历史推导 `valid_from` 和版本。
-   生成 V2 Gold Patch。

不要把 V1 函数悄悄改成另一种输入/输出协议。

### 4.6 `src/ingestion/store.py`

在保留现有 V1 Store API 的前提下，增加最小的 V2 版本化 Patch
持久化接口：

-   增加读取全部 Memory Record 的方法，返回普通 dict，并正确反序列化
    `source_event_ids` 和 `links`。
-   增加
    `MemoryStore.apply_patch(payload, new_events)`：读取当前记录，调用纯函数
    Patch Applier 得到完整新状态，再在单个 SQLite transaction 中更新被
    supersede 的旧版本并插入新版本。
-   对旧版本更新使用 `memory_id + version + status='active'`
    条件，检查影响行数；发现并发/版本冲突时回滚。
-   新版本使用普通 `INSERT`，不能使用 `INSERT OR REPLACE` 覆盖已有
    `(memory_id, version)`。
-   已应用 Patch 的幂等重放不得创建重复版本。
-   `confidence` 为 `null` 时直接存 SQLite NULL；不要调用
    `float(None)`。
-   任意更新或插入失败时必须 rollback，旧状态保持不变。
-   不需要在本轮实现 Agent 事件监听、后台调度或 Link Graph 服务。

### 4.7 `src/ingestion/synthesize_v2.py`

新增独立的 V2 数据生成器；可以复用 V1
的关系词表、时间工具和基础事件构造，但不能改变 V1 生成结果。

V2 只训练本轮两个目标任务：

-   `CONSOLIDATE`
-   `EDIT`

每个样本必须包含：

``` text
schema_version = "2.0"
dataset_version = "memops-v2.0"
sample_id
trajectory_id
split
task
scenario_type
prompt
target
```

同时保留评测所需的 Gold 信息：

-   Consolidation：`events`、`gold_memories`。
-   Editing：`old_memories`、`new_events`、`gold_operations`、`gold_memories`（最终状态）。

**重要：** Gold 信息只能用于评估和自动校验，不能进入模型 Prompt 或训练
Target 以外的额外输入字段。

#### 必须覆盖的 Editing 场景

采用固定 seed 可复现的场景分配，至少包含以下六类：

  ----------------------------------------------------------------------
  `scenario_type`     输入情况                       Gold Patch
  ------------------- ------------------------------ -------------------
  `replace_multi`     多个已有事实发生变化           多组 supersede +
                                                     add

  `replace_single`    只有一个已有事实变化           一组 supersede +
                                                     add

  `add_only`          新事实出现，旧事实不变         单个 add，target 为
                                                     null

  `add_and_replace`   新事实与已有事实变化同时出现   add + supersede/add

  `noop_duplicate`    新事件只是重复确认已有事实     空 operations

  `noop_noise`        只有无关事件或工具行为         空 operations
  ----------------------------------------------------------------------

场景必须在 train/dev/test 中都有覆盖。分配必须由 seed
决定，不得依赖运行时随机状态。

推荐默认配置：

-   `n_trajectories=1250`
-   `seed=42`
-   train quota：`CONSOLIDATE=1000`、`EDIT=1000`
-   每条轨迹各生成一个 Consolidation 和一个 Editing 样本
-   训练集共 2,000 条监督样本
-   使用现有 trajectory-level 80/10/10 切分方法，保证同一轨迹不跨 split

在 seed 42 下，现有 split 函数对 1,250 条轨迹产生 1,006 个 train、109 个
dev、135 个 test 轨迹，满足上述 1,000 条/任务 quota。若用户改变 seed 后
quota 不满足，manifest 必须标记失败并由构建脚本明确退出或要求显式降低
quota，不得静默声称成功。

#### 场景构造要求

-   `replace_multi`：可沿用 V1 的两个关系变化轨迹。
-   `replace_single`：只保留一个关系值变化，另一个关系在新窗口中重复原值。
-   `add_and_replace`：将一个关系的首次陈述放入 new
    window，同时保留至少一个旧事实变化。
-   `add_only`：让一个关系首次出现在 new
    window；其他旧事实只重复原值，不得偷偷发生替换。
-   `noop_duplicate`：旧状态已经包含当前事实；new window
    仅包含该事实的重复陈述及可选噪声。
-   `noop_noise`：旧状态已完整；new window
    只有无关事件，不包含事实变化。

No-op 事件必须有新的、唯一的 Event ID 和晚于旧状态的时间戳。Gold Patch
必须严格为 `{"operations": []}`。

为避免模板记忆，至少增加有限的事件表述变体，并由 seed
确定选择；保持结构化 Observation
与自然语言文本一致。不要在本轮无限扩展关系种类或引入外部教师标注。

#### Gold Serializer

-   Consolidation `target` 使用
    `{"memories": [MemoryDraft, ...]}`，不能再使用完整 Memory Record。
-   Editing `target` 使用 `{"operations": [V2 operations...]}`。
-   Gold Memory Record 仍保留在样本评估字段中。
-   对每条 EDIT 样本，程序执行 Gold Patch 后，Active Memory facts 必须与
    Gold Final State 完全一致。
-   所有 Gold Patch 必须通过 V2 Validator。

### 4.8 新增 `scripts/build_memops_data_v2.py`

构建脚本应：

-   默认输出到 `data/memops_train_v2/`，绝不覆盖 V1。
-   默认使用 1,250 trajectories、seed 42、两任务各 1,000 条 train
    quota。
-   支持 `--out`、`--trajectories`、`--seed`。
-   输出：
    -   `samples.jsonl`
    -   `manifest.json`
    -   `sft/train.jsonl`
    -   `sft/test.jsonl`（沿用当前 dLLM 兼容约定：此文件装 dev，不是最终
        held-out test）
-   真正 held-out test 只保留在 `samples.jsonl` 中，不得写入 SFT
    train/dev 文件。
-   若目标目录已存在，默认拒绝覆盖；只有显式 `--force` 才允许重建。
-   Manifest 至少记录 schema/dataset version、seed、trajectory 数、split
    计数、任务计数、scenario 计数、train quota、label source、dev/test
    使用约定和构建参数。

------------------------------------------------------------------------

## 5. V2 生成评测与指标

### 5.1 评测协议

保留 V1 `score_generation()` 行为；新增 V2 分支或独立 scorer，由
`sample["schema_version"] == "2.0"` 选择。

当前 `scripts/run_generative_eval.py` 已支持
`--samples`、`--split`、`--tasks`、`--out`，优先复用，不要无必要复制整套模型推理脚本。

V2 scorer 要求：

-   不要用 `_as_dicts()` 静默过滤错误元素后再判定 Schema 成功。
-   JSON 解析失败仍计入总样本均值，按空预测处理。
-   Schema 或证据验证失败时，不得应用 Patch；预测状态保持旧状态。
-   记录原始模型文本、JSON 错误、Schema 错误、证据错误和 Patch
    应用错误。
-   Gold 不得参与 Prompt、检索或 Patch 应用。
-   V2 输出写入独立目录，例如 `outputs/generative_dev_v2/...`，不覆盖
    V1。

### 5.2 Consolidation 指标

保留现有：

-   `json_ok_rate`
-   `schema_ok_rate`
-   `fact_precision`
-   `fact_recall`
-   `fact_f1`
-   `event_coverage`
-   `redundancy`
-   `compression_ratio`

增加：

-   `evidence_precision`
-   `evidence_recall`
-   `evidence_f1`
-   `unsupported_fact_rate`

Evidence 指标按 `(fact_key, source_event_id)` 对计算，不能只检查 Event
ID 是否存在。

### 5.3 Editing 指标

保留或兼容现有指标，并增加：

-   `operation_precision`
-   `operation_recall`
-   `operation_f1`
-   `strict_patch_exact_match`：完整比较有序操作、op、target、source IDs
    和 payload。
-   `final_active_fact_exact_match`：比较最终 Active
    `(subject, relation, object)` 集合。
-   `final_state_exact_match`：比较完整版本状态，至少包含
    `memory_id`、`version`、`status`、`type`、`subject`、`relation`、`object`、`valid_from`、`valid_to`、`source_event_ids`；不比较未校准的
    `confidence` 和系统管理的 `links`。
-   `stale_fact_rate`
-   `unchanged_fact_retention`
-   `unsupported_edit_rate`
-   `no_op_accuracy`：只在 Gold Patch 为空的样本子集上聚合，不能把非
    No-op 样本混入分母。

`update_exact_match`
如需保留兼容字段，应明确其定义；不得再把只比较部分字段的指标称为 Strict
Exact Match。

无效 Patch
不得被静默应用。无效输出导致状态保持旧状态，并计入相应失败指标。

### 5.4 `src/evaluation/generative.py`

-   保留 V1 评测接口和旧指标。
-   增加 V2 解析、验证、物化、Patch 应用和指标路径。
-   `summarize()` 对 V1 样本不应改变结果；V2 的 No-op 指标只从 No-op
    子集计算。
-   确保每个 task 的 metric row 字段一致，避免 `mean_metrics()`
    因字段缺失报错。

------------------------------------------------------------------------

## 6. 测试要求

新增 `tests/test_memory_v2.py`。不要删除或弱化现有测试。

至少测试：

### Schema / Prompt

1.  合法 Memory Draft 通过。
2.  Draft 缺字段、多字段、错误 type、空 subject、空 source IDs 均失败。
3.  Consolidation Prompt 中包含完整 Draft Schema 和空结果规则。
4.  Editing Prompt 只允许 add/supersede，并明确新 add、替换、No-op
    的规则。
5.  V1 Prompt 和 Schema API 仍可使用。

### Validator

6.  合法 Consolidation 输出通过。
7.  未知 Event ID 失败。
8.  引用 noise/observe 事件失败。
9.  引用事件的 subject/relation/object/type 与 Draft 不一致时失败。
10. 合法的新事实 add 通过。
11. 合法 supersede + add 配对通过。
12. 孤立 supersede、孤立替换 add、target 不一致、source IDs
    不一致、重复操作、未知 target、旧 target 非 Active 均失败。
13. `update`、`deprecate`、`link` 在 V2 失败。
14. 替换事件时间早于或等于旧值 `valid_from` 时失败。

### Patch Applier

15. 新事实 add 生成稳定 ID 和 version 1。
16. 替换保留旧行、将旧版本标记 superseded、设置 `valid_to`，并创建
    version + 1。
17. 未受影响记忆完全保留。
18. No-op 不改变任何记录。
19. 不修改输入 `old_memories`。
20. 非法 Patch 抛出明确异常，不返回部分状态。
21. 同一 Patch 重放不产生重复版本；冲突重放明确报错。
22. 规范化 ID 碰撞时拒绝覆盖。
23. SQLite Patch
    持久化在成功时一次性写入；故意触发插入/更新错误时事务回滚，数据库状态不变。
24. `confidence=null` 可以写入和读回 SQLite。

### 数据集 V2

25. seed 固定时生成结果完全可复现。
26. train/dev/test trajectory 互不重叠。
27. 六种 Editing scenario 都出现，且 train/dev/test 均有覆盖。
28. No-op Gold Patch 为空。
29. `add_only` 只有新事实 add，不得出现 supersede。
30. `replace_single` 只有一组 supersede + add。
31. `replace_multi` 至少有两组替换。
32. 所有 Gold Patch 通过 V2 Validator。
33. Gold Patch 应用后的最终 Active facts 与 Gold Final State 一致。
34. V2 SFT target 不含
    `memory_id`、`version`、`valid_from`、`valid_to`、`confidence`、`links`、`status`。
35. `data/memops_train/` 与 `outputs/` 中的 V1 数据和评测产物不被覆盖。

### Evaluation

36. 合法 Gold Consolidation Target 得到 JSON / Schema 成功和 Fact F1=1。
37. 合法 Gold Edit Patch 得到 Strict Patch Exact Match=1、Final State
    Exact Match=1。
38. 空 Gold Patch 的正确预测得到 No-op Accuracy=1。
39. 非法 Patch 不应用，预测状态保持旧状态。
40. JSON 解析失败仍保留在总样本数和均值中。

------------------------------------------------------------------------

## 7. 数据构建与验收命令

Cursor 完成后，在 `agentic-dlm-memory/` 目录执行：

``` bash
PYTHONPATH=src pytest -q
```

再构建 V2：

``` bash
PYTHONPATH=src python scripts/build_memops_data_v2.py \
  --out data/memops_train_v2 \
  --trajectories 1250 \
  --seed 42
```

对生成结果执行完整数据校验。可由构建脚本内置校验，或提供独立检查函数；不要依赖人工抽查作为唯一验收方式。

必须满足：

-   `manifest.json` 中 `schema_version` 为 `2.0`。
-   `train` 中 Consolidation = 1,000，Editing = 1,000。
-   `sft/train.jsonl` 总计 2,000 条。
-   `sft/test.jsonl` 只包含 dev，不包含 held-out test。
-   `samples.jsonl` 保留 train/dev/test。
-   六种 Editing scenario 都有样本。
-   Gold Validator errors = 0。
-   Gold Patch 应用后的最终状态一致率 = 100%。
-   `data/memops_train/` 与 `outputs/` 中的 V1
    数据和评测产物不得被覆盖或重写；共享源码的 V1 兼容性由原有测试验证。

如果当前环境缺少
`rank_bm25`，记录依赖错误并说明；不要修改检索模块绕过它。其他新增测试必须独立运行并通过。

**不要在本任务中启动模型推理或训练。** 训练与 Dream/Qwen
公平对照留待用户审阅 V2 Schema、数据和测试结果后再安排。

------------------------------------------------------------------------

## 8. 交付要求

Cursor 完成后，最终回复必须包含：

1.  修改文件清单，并标明新增/修改。
2.  V2 Schema 的实际输出示例。
3.  六种 Editing scenario 的实际样本数。
4.  V2 Manifest 的关键计数。
5.  测试命令、通过/失败数量和失败原因。
6.  Gold Patch 验证数、Patch 应用一致率。
7.  V1 是否保持不变。
8.  尚未解决的问题和需要用户决策的事项。

不得只回复"已完成"，不得声称执行了没有实际运行的测试。

**不要自动 commit、push 或修改 Git 分支。** 等用户审阅后再决定是否提交。

------------------------------------------------------------------------

## 9. 本轮完成后的下一步（不属于本次 Cursor 任务）

用户审阅 V2 代码和数据后，再开展后续训练与评测。当前已完成原始 Step 6--8；后续修订路线为：

-   Step 6：原始 Dream Base / Qwen Instruct Smoke 已完成；为新增轨道补充 Dream Instruct 的同样本 Smoke。
-   Step 7：保留已完成的 Dream Base SFT 与 Qwen Instruct SFT；新增 `Dream-v0-Instruct-7B → Memory SFT`，三条轨道使用同一 MemOps V2 数据、Dev 选型规则和生成预算。
-   Step 8：Dream Instruct 补齐三个随机种子并进行 Held-out Test；复用并核验原 Dream Base / Qwen Instruct Test 结果，完成三轨配对统计。
-   不增加 `Qwen2.5-7B` Base SFT；这是基于时间和计算预算的有意取舍，不是遗漏。
-   本次模型补充实验不要求修改本文件定义的 V2 Schema、Patch、Validator、Simulator、Gold 数据或评分协议。

在 Dream Instruct 补充实验完成并分析结果之前，不启动 Recall、Latent Memory 或完整 Agent Benchmark。
