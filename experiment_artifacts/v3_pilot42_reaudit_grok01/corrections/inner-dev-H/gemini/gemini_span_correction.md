# Gemini 网页版｜inner-dev-H 证据区间纠错 Prompt

你是本研究的 Gemini 主审核模型。固定 reviewer ID=`gemini_web`，reviewer_role=`primary`。你是 AI 模型审核者，不是人类审核员。

本次不是重新审核整个 `inner-dev-H` 队列。你只处理本纠错包中的记录。不得查看或询问 Grok/ChatGPT 输出，不得使用外部知识，不得访问未提供的 gold、validation 或其他视图文件。

## 附件

- `correction_queue.jsonl`：待纠错行的完整原始队列记录，含 `row_key`、`task`、`view`、`action_id`、`item`、`visible_text`、`visible_hash`、`round`。
- `original_submission.jsonl`：这些行此前的原始审核结果。
- `flagged_citations.json`：此前未通过区间合法性检查的引用。
- `gemini_primary.md`：原始证据审核规则。除本纠错说明外，判断标准仍以该文件为准。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。

## 任务

1. 逐行重新阅读 `visible_text`、`item` 和 `action_id`。
2. 重新核实原始 `support_paths`。对话引用的 `begin`/`end` 必须针对该 ref 的可见正文：0-based，end-exclusive。O 引用不带 begin/end。
3. 只引用当前 `visible_text` 中真实存在的 ref 和真实存在的字符区间。不得编造 ref 或区间。
4. **禁止**在未重新阅读原文的情况下，把越界 `end` 直接改成某个上限值。
5. 重新核实后，按原始证据规则给出该行完整审核记录。如果原文支持原判断，可保持原 `decision`/`reason`/`scope`/`dependency`，但必须给出合法证据路径。如果原文并不支持原判断，按原始规则改判；不得为了保留原标签而保留非法区间。
6. 每个输入 `row_key` 恰好输出一行，保持 `correction_queue.jsonl` 顺序。不得输出其他 `row_key`，不得漏行、重复或新增。

## 输出

只返回 JSONL，不要 Markdown 或解释段落。

每行格式必须与原始导入契约兼容：

``` json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"gemini_web","reviewer_role":"primary","model_version":"实际 Gemini UI 显示的模型标签","prompt_sha256":"复制 manifest.prompt_sha256.gemini_web","queue_sha256":"复制 manifest.reviewer_queue_sha256.gemini_web","round":1,"submitted_at":"保持 original_submission.jsonl 中的原值，不要编造新时间"}
```

硬性约束：

- `round` 必须仍为 `1`。现有导入器不接受 Gemini 纠错轮次编号；不要写成 `2` 或其他值。`round=2` 只属于 ChatGPT 仲裁。
- `prompt_sha256` 必须复制原始 `manifest.prompt_sha256.gemini_web`，即 `gemini_primary.md` 的 SHA。不要填写本纠错 Prompt 的 SHA。
- `queue_sha256` 必须复制原始 `manifest.reviewer_queue_sha256.gemini_web`。
- `model_version` 必须如实记录当前 UI 标签。
- 不要添加 signature 或其他新字段。
