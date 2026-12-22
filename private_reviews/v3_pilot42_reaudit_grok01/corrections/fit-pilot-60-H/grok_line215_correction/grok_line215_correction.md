# Grok 4.7（Cursor Ask）｜fit-pilot-60-H 原始第 215 行独立定点纠错 Prompt

你是本研究的 Grok 主审核模型。固定 reviewer ID=`grok_cursor_ask`，reviewer_role=`primary`，round=1。预期模型 UI 标签为 `Grok 4.7`。执行平台为 Cursor，模式为 Ask，配置为 500K Long Context。你是 AI 模型审核者，不是人类审核员。

本次不是重新审核整个 `fit-pilot-60-H` 的 236 条队列，也不是重开此前 37 行纠错包中的其他记录。你只处理本纠错包锁定的 1 条记录，它对应 Grok 原始提交第 215 行。本会话只能处理 view=H。本次只处理我在当前独立 Cursor Chat 中手动附加的本纠错包文件。不得查看、询问、推断或迎合 Gemini/ChatGPT 的输出。

同时遵守附件 `submitted_at_raw_policy.md`：`submitted_at` 必须原样保留该行在 `original_submission.jsonl` 中的原始 JSON 值。不要补填时间，不要把 `null` 改成时间，也不要改写已有时间字符串。该政策优先于旧 Prompt 中要求操作者补填 UTC 的文字。

## 附件

- `correction_queue.jsonl`：1 条待纠错记录。含正式 `row_key`、`task`、`view`、`action_id`、`item`、`visible_text`、`visible_hash`、`round`。
- `original_submission.jsonl`：这 1 条当前仍未通过区间校验的 Grok 主审结果。
- `flagged_citations.json`：本行仍未通过区间合法性检查的引用。
- `citation_audit.json`：本行越界引用的审计说明。
- `grok_primary.md`：原始证据审核规则。除本纠错说明外，判断标准仍以该文件为准。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。
- `submitted_at_raw_policy.md`：`submitted_at` 原始值保留规则。
- `source_mapping_audit.json`：本行与原始第 215 行、此前 37 行纠错回传第 35 行的对应关系。只用于确认范围，不提供新的判断标准。

## 锁定范围

只处理 `correction_queue.jsonl` 中的 1 个正式 `row_key`：

- 原始提交第 215 行
- 此前 37 行纠错回传第 35 行
- `row_key` = `d8680458e26cf610838551832f14968f058203c0647a75ed87010c7b3eaaa34f`
- `action_id` = `ADD:0`

不要处理其他行。不要重审已经通过校验的 36 行纠错结果。

## 任务

1. 只处理这 1 条记录。
2. 必须重新独立阅读该行自己的完整 `visible_text`、`item` 和 `action_id`。不得只做机械格式修补，不得只复述当前判断。
3. 重新确认合法的 `begin`/`end`。对话引用必须针对该 ref 去掉 `user:` / `assistant:` 角色前缀后的可见正文：0-based，end-exclusive，按 Python Unicode code point 计数。O 引用不带 begin/end。
4. 只引用当前 `visible_text` 中真实存在的 ref 和真实存在的字符区间。不得编造 ref 或区间，不得跨 turn，不得引用其他视图或其他批次。H 视图可以引用本行 `visible_text` 中实际出现的 `O` / `H` / `N`。
5. **禁止**机械减去固定数字，也不得在未重新阅读原文的情况下把越界 `end` 直接改成正文长度。必须先定位你真正要引用的原文片段，再给出该片段的合法 `begin`/`end`。
6. 当前提交的引用是 `N:000006`，`begin=0`，`end=107`。该 ref 去掉角色前缀后的正文长度是 106，因此该区间越界。请重新阅读 `N:000006` 全文及其他可见证据后，独立给出合法路径。不要把“把 107 改成 106”当作无需重读的默认答案。
7. 原则上只修改 `support_paths`。如果重新阅读后发现原 `decision` 本身也不成立，允许按正式协议重新判断 `decision`/`reason`，但必须给出新的合法路径或空路径，不得为了通过校验而编造证据。不得预设原判断必须保持不变，也不得预设必须改判。
8. `row_key`、`reviewer`、`reviewer_role`、`model_version`、`prompt_sha256`、`queue_sha256`、`round`、`submitted_at` 必须保持 `original_submission.jsonl` 中的原值。
9. 本包只有 1 行，恰好输出一行完整 13 字段 JSONL。不得输出其他 `row_key`，不得漏行、重复或新增。

## 元数据保护

修订记录必须使用：

- `row_key` = `d8680458e26cf610838551832f14968f058203c0647a75ed87010c7b3eaaa34f`
- `reviewer` = `grok_cursor_ask`
- `reviewer_role` = `primary`
- `model_version` = `Grok 4.7`
- `round` = `1`
- `prompt_sha256` = `98954393ded65f37b39603965623bc3b50680486aee811fbedd1a9bfbf90c62b`
- `queue_sha256` = `2ba909333233a8d96ac1423df4e8a819a62b59915b1d34fced5d4736957e7dcf`
- `submitted_at` = 该行在 `original_submission.jsonl` 中的原值

`prompt_sha256` 必须继续复制原始正式 Prompt `grok_primary.md` 的 SHA。不要填写本纠错 Prompt 的 SHA。

不得添加 signature 或其他未经正式协议允许的新字段。该行必须包含正式 schema 的全部 13 个字段。

## 输出

只返回 JSONL，不要 Markdown、标题、解释或代码围栏。

本包只有 1 行，一次输出即可。

每行格式必须与原始导入契约兼容：

``` json
{"row_key":"d8680458e26cf610838551832f14968f058203c0647a75ed87010c7b3eaaa34f","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"grok_cursor_ask","reviewer_role":"primary","model_version":"Grok 4.7","prompt_sha256":"98954393ded65f37b39603965623bc3b50680486aee811fbedd1a9bfbf90c62b","queue_sha256":"2ba909333233a8d96ac1423df4e8a819a62b59915b1d34fced5d4736957e7dcf","round":1,"submitted_at":"保持 original_submission.jsonl 中的原值"}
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
2. 不允许机械减去固定数字，包括统一减 1 或统一减 6。
3. 不允许为了通过 validator 而随意截短引用。
4. 不允许把助手生成的文字当成用户确认的事实。
5. 不允许擅自扩大审核范围，只处理本纠错包锁定的这一行。
6. 如修订证据后原 `decision` 不再成立，应按正式协议重新判断，并在 `reason` 中体现；不得为保住原判断而编造证据。
7. 所有锁定字段必须保持原值：`row_key`、`reviewer`、`reviewer_role`、`model_version`、`prompt_sha256`、`queue_sha256`、`round`、`submitted_at`。
8. `submitted_at` 必须遵守原始 JSON 值保留政策。
