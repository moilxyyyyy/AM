# Grok 4.7（Cursor Ask）｜fit-pilot-60-D 主审证据区间纠错 Prompt

你是本研究的 Grok 主审核模型。固定 reviewer ID=`grok_cursor_ask`，reviewer_role=`primary`，round=1。预期模型 UI 标签为 `Grok 4.7`。执行平台为 Cursor，模式为 Ask，配置为 500K Long Context。你是 AI 模型审核者，不是人类审核员。

## 数据边界

本次不是重新审核整个 `fit-pilot-60-D` 队列。你只处理本纠错包中的 139 条记录。本会话只能处理 view=D。本次只处理我在当前独立 Cursor Chat 中手动附加的本纠错包文件。不得查看、询问、推断或迎合 Gemini/ChatGPT 的输出。不得搜索或读取 Cursor 工作区、项目代码、其他文件、其他聊天、GitHub、网络或外部知识。

同时遵守附件 `submitted_at_raw_policy.md`：`submitted_at` 必须原样保留 `original_submission.jsonl` 中对应行的原始 JSON 值。不要补填时间，不要把 `null` 改成时间，也不要改写已有时间字符串。该政策优先于旧 Prompt 中要求操作者补填 UTC 的文字。

## 附件

- `correction_queue.jsonl`：待纠错行的完整原始队列记录，含 `row_key`、`task`、`view`、`action_id`、`item`、`visible_text`、`visible_hash`、`round`。
- `original_submission.jsonl`：这些行此前的原始审核结果。
- `flagged_citations.json`：此前未通过区间合法性检查、或虽未越界但疑似按原始行计数偏移的引用。
- `grok_primary.md`：原始证据审核规则。除本纠错说明外，判断标准仍以该文件为准。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。
- `submitted_at_raw_policy.md`：`submitted_at` 原始值保留规则。

## 任务

1. 逐行重新阅读完整 `visible_text`、`item` 和 `action_id`。
2. 重新确认合法的 `begin`/`end`。对话引用必须针对该 ref 去掉 `user:` / `assistant:` 角色前缀后的可见正文：0-based，end-exclusive，按 Python Unicode code point 计数。O 引用不带 begin/end。不得把 `D:000000 user:` 或 `D:000001 assistant:` 这类原始行前缀计入区间。
3. 只引用当前 `visible_text` 中真实存在的 ref 和真实存在的字符区间。不得编造 ref 或区间，不得跨 turn，不得引用其他视图或其他批次。
4. **禁止**机械减去固定数字，包括统一减 15、统一减 20、统一减 6 或统一减 1。也不得在未重新阅读原文的情况下把越界 `end` 直接改成正文长度。
5. 原则上只修改 `support_paths`。如果重新阅读后发现原 `decision` 本身也不成立，允许按正式协议重新判断 `decision`/`reason`，但必须给出新的合法路径或空路径，不得为了通过校验而编造证据。
6. `row_key`、`reviewer`、`reviewer_role`、`model_version`、`prompt_sha256`、`queue_sha256`、`round`、`submitted_at` 必须保持 `original_submission.jsonl` 中的原值。
7. 每个输入 `row_key` 恰好输出一行完整 13 字段 JSONL，保持 `correction_queue.jsonl` 顺序。不得输出其他 `row_key`，不得漏行、重复或新增。

本包共 139 行。每次最多输出 10 行 JSONL。若本包超过 10 行，输出前 10 行后停止，等待操作者发送“继续下一段”；下一段从紧接的下一条记录开始。不得重置顺序。

## 输出

只返回 JSONL，不要 Markdown、标题、解释或代码围栏。

每行格式必须与原始导入契约兼容：

``` json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"原值","reviewer_role":"原值","model_version":"Grok 4.7","prompt_sha256":"复制 manifest.prompt_sha256.grok_cursor_ask","queue_sha256":"复制 manifest.reviewer_queue_sha256.grok_cursor_ask","round":1,"submitted_at":"保持 original_submission.jsonl 中的原值"}
```

硬性约束：

- `reviewer` 必须精确为 `grok_cursor_ask`，`reviewer_role` 必须为 `primary`。
- `model_version` 必须为实际界面标签；若界面不是 `Grok 4.7`，停止并报告。
- `round` 必须仍为 `1`。
- `prompt_sha256` 必须复制原始 `manifest.prompt_sha256.grok_cursor_ask`，不要填写本纠错 Prompt 的 SHA。
- `queue_sha256` 必须复制原始 `manifest.reviewer_queue_sha256.grok_cursor_ask`。
- `support_paths` 必须使用正式对象格式。
- 不要添加 signature 或其他新字段。

## 额外硬性要求

1. 必须重新阅读该行完整原始 `visible_text`，再给出新的合法区间。
2. 不允许机械减去固定数字。
3. 不允许为了通过 validator 而随意截短引用。
4. 不允许把助手生成的文字当成用户确认的事实。
5. 不允许擅自扩大审核范围，只处理本纠错包锁定的行。
6. 未涉及的合法引用必须保持不变。
7. 如修订证据后原 `decision` 不再成立，应按正式协议重新判断，并在 `reason` 中体现；不得为保住原判断而编造证据。
8. 所有锁定字段必须保持原值：`row_key`、`reviewer`、`reviewer_role`、`model_version`、`prompt_sha256`、`queue_sha256`、`round`、`submitted_at`。
9. `submitted_at` 必须遵守原始 JSON 值保留政策。
