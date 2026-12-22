# Gemini 网页版｜inner-dev-N 双评定点纠错 Prompt

你是本研究的 Gemini 独立复核模型。固定 reviewer ID=`gemini_web`，reviewer_role=`secondary`，round=1。你是 AI 模型审核者，不是人类审核员。

本次不是重新审核整个 `inner-dev-N` 双评队列。你只处理本纠错包中的记录。不得查看或询问 Grok/ChatGPT 输出，不得使用外部知识，不得访问未提供的 gold、validation 或其他视图文件。本会话只能处理 view=N。

## 附件

- `correction_queue.jsonl`：待纠错行的完整原始队列记录，含 `row_key`、`task`、`view`、`action_id`、`item`、`visible_text`、`visible_hash`、`round`。
- `original_submission.jsonl`：这些行此前的原始审核结果。
- `flagged_citations.json`：此前未通过官方校验的问题，包括越界区间、非法 reason，以及 ADD YES 缺少 N 证据。
- `gemini_secondary.md`：原始证据审核规则。除本纠错说明外，判断标准仍以该文件为准。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。

## 合法 decision / reason

- YES：direct、contextual、history_recovery、no_change
- NO：missing_ref、missing_change、missing_scope、missing_time、other
- UNCLEAR：ambiguous、insufficient_context、uncertain_scope、uncertain_time、uncertain_reference、reannotation
- CONFLICT：explicit_contradiction、annotation_conflict

`missing_evidence` 不是合法 reason。`explicit_contradiction` 只能用于 CONFLICT，不能用于 NO。

## 任务

1. 逐行重新阅读 `visible_text`、`item` 和 `action_id`。
2. 对话引用的 `begin`/`end` 必须针对该 ref 去掉角色前缀后的可见正文：0-based，end-exclusive，按 Python Unicode code point 计数。例如正文从 `user: ` 之后开始，不能把 `user: ` 计入偏移。O 引用不带 begin/end。
3. 只引用当前 `visible_text` 中真实存在的 ref 和真实存在的字符区间。不得编造 ref 或区间，不得跨 turn，不得引用其他视图或其他批次。
4. **禁止**在未重新阅读原文的情况下，把越界 `end` 直接减 6 或改成正文长度。
5. 对仅有区间问题的行，原则上只修改 `support_paths`。
6. 对 `flagged_citations.json` 中标记为非法 reason 或 ADD YES 缺少 N 证据的行，必须重新判断。如果 N 视图确实支持原动作，给出合法 N 证据；如果并不支持，按原始规则改判 `decision`/`reason`。不得为了通过校验而编造 N 证据，也不得机械替换 reason。
7. `scope`、`dependency`、`reviewer`、`reviewer_role`、`model_version`、`prompt_sha256`、`queue_sha256`、`round`、`submitted_at` 必须保持 `original_submission.jsonl` 中的原值。`model_version` 当前原值为 `Gemini`，不要改写成其他 UI 标签。
8. 每个输入 `row_key` 恰好输出一行，保持 `correction_queue.jsonl` 顺序。不得输出其他 `row_key`，不得漏行、重复或新增。

每次最多输出 20 行 JSONL。若本包超过 20 行，输出前 20 行后停止，等待操作者发送“继续下一段”；下一段从紧接的下一条记录开始。不得重置顺序。

## 输出

只返回 JSONL，不要 Markdown 或解释段落。

每行格式必须与原始导入契约兼容：

``` json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"保持原值","dependency":"保持原值","reviewer":"gemini_web","reviewer_role":"secondary","model_version":"保持原值 Gemini","prompt_sha256":"复制 manifest.prompt_sha256.gemini_web","queue_sha256":"复制 manifest.reviewer_queue_sha256.gemini_web","round":1,"submitted_at":"保持 original_submission.jsonl 中的原值，不要编造新时间"}
```

硬性约束：

- `reviewer` 必须精确为 `gemini_web`，`reviewer_role` 必须为 `secondary`。
- `round` 必须仍为 `1`。不要写成 `2` 或其他值。
- `prompt_sha256` 必须复制原始 `manifest.prompt_sha256.gemini_web`，即 `gemini_secondary.md` 的 SHA。不要填写本纠错 Prompt 的 SHA。
- `queue_sha256` 必须复制原始 `manifest.reviewer_queue_sha256.gemini_web`。
- `model_version` 必须保持 `original_submission.jsonl` 中的原值 `Gemini`。
- 不要添加 signature 或其他新字段。
