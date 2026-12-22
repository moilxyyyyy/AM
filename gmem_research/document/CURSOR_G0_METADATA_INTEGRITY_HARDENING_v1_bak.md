# CURSOR_G0_METADATA_INTEGRITY_HARDENING_v1.md

## 1. 任务目标

在现有 `ai-review-ensemble-v1` 分支上，补充 G0 AI 联合审核的元数据完整性校验。

当前已经完成：
- Receipt SHA256 校验；
- Gemini / DeepSeek / ChatGPT 提交文件 SHA256 校验；
- ChatGPT packet SHA256 校验；
- Prompt 和 reviewer queue SHA 校验；
- 六批次只读容量预检。

本轮只处理两个尚未得到充分完整性验证的文件：

- `row_groups.json`
- `row_index.json`

目标是确保：
1. 两个文件与 manifest、queue 完全一致；
2. 两个文件之间不存在映射冲突；
3. DeepSeek queue 确实是 Gemini 全量 queue 中锁定双评来源组的原始记录；
4. G0 正式认证使用的动作索引可信；
5. 任何校验失败都不能计入 G0 certified。

本轮不改变研究设计、审核标准、审核比例或 G0 阈值。

## 2. Git 安全前置条件

仓库：`moilxyyyyy/AM`

工作分支：`ai-review-ensemble-v1`

预期基线：`ee3fb68`（以实际 Git 对象解析出的完整 SHA 为准，不要猜测或补写完整 SHA）。

开始前检查并报告：
- 当前分支；
- HEAD 完整 SHA；
- 工作区状态；
- 已跟踪和未跟踪的改动。

若分支不符、HEAD 不包含预期基线，或存在无法明确归属的用户修改，立即停止并报告。不得擅自清理或覆盖。

禁止：
- `reset`、`clean`、`stash`、`rebase`；
- 修改 `main`；
- 覆盖用户文件；
- 自动重新执行 E0；
- 重新导出六个审核批次；
- 自动修改或重建现有私有审核文件；
- 自动 commit 或 push。

## 3. 严格保护范围

以下内容必须保持原样：

- 六批次已有 manifest、queue、ZIP；
- 六批次已有 `row_groups.json`、`row_index.json`；
- `private_reviews` 下全部已有文件；
- 三个 reviewer prompt；
- 研究计划、Cursor 任务书和审核协议；
- 原始数据、gold、validation；
- 样本锁和既有 run；
- G0 原有阈值。

允许修改的范围仅限必要代码和测试，例如：

- `gmem_research/src/gmem/experiment/review.py`
- `gmem_research/src/gmem/experiment/review_preflight.py`
- `gmem_research/src/gmem/report/decision_v3.py`
- 必要的 CLI 文件；
- 对应测试文件。

原则：最小代码修改，不改变研究协议。

## 4. 任务 A：验证 row_groups.json

对每个审核批次检查：

`outbox/<batch_id>/row_groups.json`

要求：

1. JSON 结构正确，且存在 `row_groups` 字典；
2. key 集合必须与 manifest 的 `ordered_row_keys` 完全一致；
3. 不允许缺失或额外 row_key；
4. 每个 group_key 必须是有效的非空字符串；
5. 每个映射必须与 `row_index.json` 中相同 row_key 的 group_key 完全一致；
6. 唯一 group 数量必须与 manifest 中对应的来源组数量字段一致；先核实项目实际字段名和语义，不得臆造字段；
7. 若 manifest 没有足以验证该数量的字段，应报告“manifest 未提供可核对数量”，不得自行添加或改写历史 manifest。

公开预检报告不得输出原始 group_key 或 row_key。

## 5. 任务 B：验证 row_index.json

对每个审核批次检查：

`outbox/<batch_id>/row_index.json`

要求：

1. JSON 结构正确，且存在 `rows` 字典；
2. key 集合必须与 manifest 的 `ordered_row_keys` 完全一致；
3. 每条记录必须包含项目当前 schema 要求的字段，至少核实并验证：
   - `uid`
   - `group_key`
   - `view`
   - `task`
   - `action_id`
4. 字段类型正确，必要字符串不得为空；
5. `group_key` 必须与 `row_groups.json` 对应记录一致；
6. `view` 必须与 manifest 的 view 一致；
7. `task`、`view`、`action_id` 必须与 queue 对应记录一致；
8. task/view 组合必须符合当前真实协议。不得只凭任务书假设字段语义；先检查导出代码、schema 和真实样本，再实现校验。

如果当前已有的私有 `E0/views.jsonl` 能提供可信的原始视图索引，还必须交叉验证 `uid`、`group_key`、`task`、`view`。只读使用，不得修改。

重要：queue 本身若不包含 uid 或 group_key，就不能声称仅凭 queue 已验证这些字段。必须明确区分：
- queue 可直接验证的字段；
- 需要可信 E0 原始视图交叉验证的字段；
- 现有材料无法验证的字段。

## 6. 任务 C：验证 DeepSeek 双评子集

当前协议：
- Gemini 审核全部动作行；
- DeepSeek 审核锁定的 20% 来源组；
- ChatGPT 仲裁同一双评子集。

必须验证：

1. `double_review_groups` 是合法且无重复的列表；
2. 数量与 manifest 中相应计数字段一致（先核实字段名）；
3. 数量符合现有 `ceil(0.2 * n_logical_groups)` 规则及项目实际的锁定算法；
4. 根据可信来源组集合和锁定组，从完整 Gemini queue 按原顺序筛选；
5. 筛选得到的完整 JSON 对象必须与 DeepSeek queue 逐行完全一致；
6. 行数必须与 manifest 中相应计数字段一致；
7. 不得只比较 row_key 而忽略其他字段。

特别注意：

不能仅凭单个 D/N/H 视图的 group 集合重新计算完整逻辑批次的锁定组，因为部分来源组可能没有该视图的动作行。

如果无法从可信的完整逻辑批次来源组集合重新验证锁定组成员身份，应明确报告限制，不得虚构验证通过。

不得因为校验不通过而重新抽样、替换来源组或改变 20% 比例。

## 7. 任务 D：统一校验入口并接入 G0

建立一个统一、只读的元数据校验函数，例如：

`validate_batch_metadata(...)`

统一负责：
- manifest / queue 基础一致性；
- row_groups 完整性；
- row_index 完整性；
- row_groups 与 row_index 交叉验证；
- 与可信 E0 views 的交叉验证（可用时）；
- DeepSeek 双评子集完整对象验证。

以下入口必须复用同一校验逻辑：

1. `review_preflight.py`；
2. `import_batch()` 及相关导入校验；
3. `decision_v3.py` 中的 G0 正式认证。

不能出现预检通过、导入通过，但 G0 使用未经验证的 row_index 的情况。

任何一个必要批次元数据校验失败：
- 该批次不得认证；
- 不得使用损坏的 row_index 构造 `actions_by_view`；
- G0 必须保持 HOLD；
- 报告明确失败原因。

现有 receipt 和 ledger SHA 规则保持不变。

历史 manifest 如果没有记录 row_groups 和 row_index 的 SHA256：
- 不得修改已有 manifest 来伪造历史 SHA；
- 对现有批次使用结构验证和可信来源交叉验证；
- 无法证明的完整性必须标为 `UNVERIFIABLE` 或等价状态；
- 不得把 `UNVERIFIABLE` 当成 PASS。

## 8. 任务 E：测试

全部使用临时目录和独立 fixture，不得修改真实审核队列。

至少覆盖：

1. 正常 row_groups、row_index 通过；
2. row_groups 缺少 row_key，拒绝；
3. row_groups 出现额外 row_key，拒绝；
4. row_groups 与 row_index 的 group_key 不一致，拒绝；
5. row_index 缺少 row_key，拒绝；
6. row_index 出现额外 row_key，拒绝；
7. row_index 的 task/view/action_id 与 queue 不一致，拒绝；
8. row_index 的 uid/group_key 与可信 E0 views 不一致，拒绝；
9. DeepSeek 双评记录顺序错误，拒绝；
10. DeepSeek 记录内容被修改，拒绝；
11. double_review_groups 数量或成员错误，拒绝；
12. 元数据校验失败不能通过审核导入；
13. 元数据校验失败不能增加 G0 certified；
14. 正常历史格式的六批次能够通过所有可验证项目；
15. 只读预检不修改任何输入文件 SHA；
16. 对无法验证的历史字段返回明确的限制状态，而不是默认为通过。

特别测试：篡改 row_index，使某个必需审核动作从 G0 动作集合中消失，G0 必须 HOLD，不能因此降低审核要求。

不得通过降低测试标准解决失败。

## 9. 任务 F：只读回归验证

首先对真实六批次做修改前 SHA 快照，至少覆盖：

- manifest；
- Gemini / DeepSeek queue；
- queue；
- row_groups；
- row_index；
- Gemini / DeepSeek ZIP；
- 已存在的 receipt、ledger 和 packet（如有）。

执行：

```bash
python -m pytest -q tests/test_v3_review.py
python -m pytest -q tests/test_v3_review_preflight.py
python -m pytest -q -m 'not gpu and not external'
python -m pytest -q -m gpu
python -m compileall -q src/gmem scripts
git diff --check
```

然后再次检查：

- 六批次原始文件 SHA 全部不变；
- 原始 row_groups.json 和 row_index.json 未改变；
- 三个 Prompt 未改变；
- 现有 receipts、queues、ZIP、manifest 未改变；
- G0 原有阈值未改变；
- 未启动模型审核、导入、Smoke、E2F、E2V 或训练。

预检报告不得泄露 row_key、uid、group_key 或 visible_text。

如果真实六批次某项历史元数据无法验证，必须逐批次列出具体缺失依据，并保持 G0 HOLD；不得为了获得全绿而重写历史文件。

## 10. 最终报告

按以下格式报告：

### 10.1 Git 状态
分支、起止 HEAD、修改文件、是否修改 main。

### 10.2 元数据完整性
逐一报告六批次的：
- row_groups 验证结果；
- row_index 验证结果；
- E0 views 交叉验证结果；
- 不可验证字段及原因。

### 10.3 DeepSeek 子集
逐批次报告双评来源组数、双评行数、顺序检查、完整对象一致性，以及锁定集合能否从可信来源重算。

### 10.4 G0 门禁
证明元数据校验失败时不能增加 certified 数量，并报告 G0 状态。

### 10.5 测试
提供所有测试的真实命令、退出码和输出摘要。

### 10.6 研究数据保护
报告修改前后 SHA 对比，确认所有已有私有审核文件不变。

### 10.7 最终状态
只能使用：
- `PASS`
- `PASS_WITH_LIMITATION`
- `HOLD`
- `BLOCKED`

不得声称 G0 PASS，除非真实审核结果已经完成且原有全部门槛均满足；本任务本身不执行审核，因此预期 G0 仍为 HOLD。

## 11. 停止条件

完成后停止在工作区 diff 和完整验收报告。

本轮不得自动 commit 或 push GitHub。

不得重新执行 E0，不得重新导出队列，不得开始实际模型审核。

本任务唯一目标：让已有六批次的审核元数据与 G0 正式认证形成一致、可靠、可审计的完整性验证链。
