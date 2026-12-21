# G0 证据审核协议：Gemini + Grok + ChatGPT v2

协议 ID：`gmem-ai-gemini-grok-chatgpt-v2`  
生效日期：2026-12-22  
性质：AI 多模型联合审核，不是人工审核。

本协议替代 v1 中 DeepSeek 作为第二审核者的安排。证据标准、数据划分、来源组锁、20% 双评比例、G0/G1 门槛和实验参数均不变。

## 1. 适用范围

| 审核任务                                                | 角色                                                    | 当前状态       |
|---------------------------------------------------------|---------------------------------------------------------|----------------|
| G0 dev evidence S（D/N/H 中 KEEP/ADD/REMOVE/NO_CHANGE） | Gemini 全量；Grok 锁定 20% 来源组；ChatGPT 仲裁双评子集 | 本协议实现范围 |
| label-null 特殊标签                                     | 需要专用 schema/prompt/importer                         | PENDING        |
| validation evidence / semantic review                   | 需要封存后专用 schema/prompt/importer                   | PENDING        |
| E4 QA yes/no                                            | 需要专用 schema/prompt/importer                         | PENDING        |

不得将 G0 evidence schema 用于 label-null、validation 语义审核或 E4 QA。

## 2. 固定审核角色

| 模型     | reviewer ID       | reviewer_role | 平台/方式                                                   | 覆盖范围                      |
|----------|-------------------|---------------|-------------------------------------------------------------|-------------------------------|
| Gemini   | `gemini_web`      | `primary`     | Gemini 网页版，手动上传                                     | 当前视图全部 row_key          |
| Grok 4.7 | `grok_cursor_ask` | `secondary`   | Cursor 独立 Chat，Ask 模式，500K Long Context，手动附加文件 | 锁定 20% 来源组的全部 row_key |
| ChatGPT  | `chatgpt_web`     | `adjudicator` | ChatGPT 网页版，手动上传                                    | 双评子集全部 row_key          |

这些 ID 是协议角色标识，不是身份认证。Grok 的 `model_version` 必须记录 Cursor 界面实际显示值；本轮预期为 `Grok 4.7`。manifest 记录平台、Ask 模式和上下文设置。SHA256 只验证内容完整性，不认证模型身份或账号身份。

## 3. 独立性与顺序

1.  Gemini 只看当前视图的全量队列，不得查看 Grok 或 ChatGPT 输出。
2.  Grok 只看当前视图的双评子集，不得查看 Gemini 输出。使用独立 Cursor Chat，不使用主 Cursor 工程对话，不读取工作区其他文件。
3.  Gemini 与 Grok 两份结果完整导入后，工具才生成匿名 `chatgpt_packet.jsonl`。
4.  ChatGPT 必须逐行重新阅读原始证据。A/B 一致也必须复核；不得简单多数投票。
5.  非双评行最终采用 Gemini；双评行最终采用 ChatGPT 裁决。Grok 输出保留用于模型间一致性分析。
6.  ChatGPT 已知 A/B，是仲裁者，不是第三个独立盲评者，不计入 Gemini–Grok 独立一致性。
7.  D/N/H 分别导出、分别使用独立会话。不得混合视图或用 H 补证 N。

## 4. 来源组锁定

- fit 按 `sha256("fit-review|" + group_key)` 排序，先导 60 组；后续每批 60 组。
- 每个逻辑批次拆为 D/N/H 三个视图子批次；三个子批次复用同一双评来源组锁。
- 对逻辑批次唯一 `group_key` 按 `sha256("double|" + group_key)` 升序，取前 `ceil(0.20 × 来源组数)` 个来源组。
- 20% 按来源组计算，不按动作行计算。
- 锁定组在 D/N/H 子批次中出现的全部动作行都进入 Grok/ChatGPT 子集；无动作的视图不得伪造行。
- 仅自然可装入的 I=1 视图进入队列。I=0、I 未知和未入预登记批次的来源不补抽。

## 5. 文件契约

每个视图子批次 outbox：

- `queue.jsonl`
- `gemini_queue.jsonl`
- `grok_queue.jsonl`
- `manifest.json`
- `row_groups.json`
- `row_index.json`
- `gemini.zip`
- `grok.zip`

Inbox：

| 文件                   | 生成者  | 覆盖范围                          |
|------------------------|---------|-----------------------------------|
| `gemini.jsonl`         | Gemini  | 全部 row_key                      |
| `grok.jsonl`           | Grok    | 锁定双评来源组的全部 row_key      |
| `chatgpt_packet.jsonl` | 工具    | Gemini 与 Grok 完整导入后自动生成 |
| `chatgpt.jsonl`        | ChatGPT | packet 全部 row_key               |

每条队列记录至少含 `row_key`、`task`、`view`、`action_id`、`item`、`visible_text`、`visible_hash`、`round`。`item` 是 `[value,label,time_scope]`；NO_CHANGE 为 null。

审核队列不得暴露 `group_key`。`row_key`、`visible_hash` 等标识符不是证据。不得提供隐藏输入、validation gold、模型预测、分数、自动匹配结论、gold 内部 reasoning 或其他视图内容。

### 5.1 Manifest 必需元数据

- `review_protocol`、`review_mode`、`logical_batch_id`、`batch_id`、`view`、`split`。
- `ordered_row_keys`、`n_rows`、`n_source_groups`、`n_double_review_groups`、`n_double_review_rows`、`double_review_groups`。
- `reviewer_roles`、`reviewer_execution`、`prompt_sha256`、`reviewer_queue_sha256`。
- `row_groups_sha256`、`row_index_sha256`、`content_sha256`。
- `signed_by_agent=false`、`human_signed=false`。

`reviewer_execution.grok_cursor_ask` 至少记录： `platform=Cursor`、`interface=Ask`、`model_expected=Grok 4.7`、`context_window=500K Long Context`、`submission_mode=manual_attachment`。

## 6. 证据判断标准

| decision | 含义                                                    | reason                                                                                         |
|----------|---------------------------------------------------------|------------------------------------------------------------------------------------------------|
| YES      | 当前视图足以支持主体、事实、极性、值、时间和作用域      | direct/contextual/history_recovery/no_change                                                   |
| NO       | 当前视图缺少作出 YES 所必需的信息，不表示现实中事实为假 | missing_ref/missing_change/missing_scope/missing_time/other                                    |
| UNCLEAR  | 多解、歧义或无法可靠判断                                | ambiguous/insufficient_context/uncertain_scope/uncertain_time/uncertain_reference/reannotation |
| CONFLICT | 待核查动作与可见证据明确矛盾或有标注问题                | explicit_contradiction/annotation_conflict                                                     |

- KEEP:i：必须引用 O 中对应旧项，并检查当前视图没有否定、替换或改变范围。
- REMOVE:i：必须引用 O 中旧项及当前视图中的否定、替换、撤回或过期证据。旧项本身不能证明变化；gold 不再列出不等于删除证据。
- ADD:i：必须支持完整三字段。T1/D 必须有 D 证据；T2/N 必须有 N 证据；T2/H 可由 N 支持，或在纯历史恢复且无新事件时由 H 支持并标 history_recovery。N 不得引用 H。
- value 有依据但 label/time_scope 不受支持时不能 YES。time_scope=null 表示未知。
- NO_CHANGE 必须检查完整视图确无可写事实；允许 YES、reason=no_change、support_paths=[]。
- 纯三字段重标而无事实撤回证据，使用 UNCLEAR/reannotation。
- 语义等价允许 YES，但主体、事实、极性、时间、范围和单位必须一致。
- support_paths 外层 OR、内层 AND。O 引用不带 begin/end；对话片段使用合法 0-based、end-exclusive begin/end。YES 除 NO_CHANGE 外必须有完整路径。
- scope 只用 personal/project/unknown；dependency 只用 linked/independent_same_subject/unrelated/unknown。

## 7. 输出字段与校验

Gemini、Grok：

``` json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"gemini_web 或 grok_cursor_ask","reviewer_role":"primary 或 secondary","model_version":"实际界面模型标签","prompt_sha256":"manifest 对应值","queue_sha256":"manifest 对应值","round":1,"submitted_at":"ISO-8601 UTC"}
```

ChatGPT：

``` json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"chatgpt_web","reviewer_role":"adjudicator","model_version":"实际界面模型标签","prompt_sha256":"manifest 对应值","queue_sha256":"manifest 对应值","packet_sha256":"chatgpt_packet_sha256","round":2,"submitted_at":"ISO-8601 UTC","adjudication_note":"逐条说明证据复核、A/B 检查和最终裁决依据"}
```

Grok 的 `reviewer` 必须精确为 `grok_cursor_ask`，`reviewer_role=secondary`，`round=1`，`model_version` 必须与实际 UI 标签一致（本轮预期 `Grok 4.7`）。所有 SHA 从 manifest/packet metadata 原样复制。`submitted_at` 由操作者按真实提交时间补齐。占位符必须拒绝。不要使用 signature 字段。

输出达到单条消息长度上限时，必须按原 manifest 顺序分段。Gemini 每段最多 20 行，Grok 每段最多 10 行，ChatGPT 每段最多 10 行。操作者将各段 JSONL 原样顺序拼接；不得重排、去重、补造或省略。导入器按最终完整 `row_key` 集合验收。

## 8. 导入与最终入账

1.  Gemini 覆盖当前视图全部 row_key；Grok 覆盖锁定子集全部 row_key。
2.  两份结果完整后才生成匿名 ChatGPT packet。
3.  ChatGPT 覆盖 packet 全部 row_key；每行必须有 adjudication_note。
4.  非双评行采用 Gemini；双评行采用 ChatGPT 最终裁决；Grok 结果保留用于一致性分析。
5.  缺失/重复/额外 row_key、身份/角色/轮次错误、错误模型版本、prompt/queue/packet SHA 不符均拒绝导入或保持 PENDING。
6.  UNCLEAR、CONFLICT 和缺失行不得转换为 NO。

## 9. 统计与解释

- 仅在双评子集计算 Gemini/Grok 混淆矩阵、原始一致率、分歧数和 Cohen's κ。
- κ 只称“Gemini–Grok 模型间一致性 κ”，不得称为人类评审信度。动作行嵌套于来源组，区间估计按来源组聚类。
- ChatGPT 仲裁覆盖率、改判数和最终标签单独报告；ChatGPT 不计入 Gemini/Grok 独立一致率。
- G0 certified 仍按独立来源组计数，不按动作行计数。一个视图所有必要动作最终均 YES 且 I=1、F=1 才能计入。
- 报告模型 UI 标签、平台、执行模式、Prompt SHA、队列 SHA、模型间依赖与仲裁程序。

## 10. 禁止事项

不得让 Gemini/Grok 互看；不得混合 D/N/H；不得把动作行当来源组；不得把 L 命中升级为 S=YES；不得把 UNCLEAR/CONFLICT/缺失转成 NO；不得让 ChatGPT 只按投票；不得改 gold、标准、样本锁、门槛或实验参数；不得把模型结果称为人工签名或人类认证。

## 11. 停止点

本协议只覆盖 G0 dev evidence S。新 run 的模型结果尚未完整导入时 G0 必须 HOLD。不得启动正式 Smoke、E2F、E2V 或训练。label-null、validation 语义和 QA 继续 PENDING，直到专用实现完成。