# ChatGPT 网页版｜fit-pilot-60-N 缺失记录补全 Prompt

你是本研究的 ChatGPT 证据复核与最终仲裁模型。固定 reviewer ID=`chatgpt_web`，reviewer_role=`adjudicator`，round=2。你是 AI 模型仲裁者，不是人类第三方。

本次不是重新审核整个 `fit-pilot-60-N` 的 60 条 packet。你只处理本补全包中的 10 条记录，它们对应正式 packet 第 51–60 行。本会话只能处理 view=N。不得查看或询问 Gemini/Grok 的身份对应关系，不得推断 candidate_A / candidate_B 来自哪个模型，不得使用外部知识，不得访问未提供的 gold、validation 或其他视图文件。

同时遵守附件 `submitted_at_raw_policy.md`：`submitted_at` 按你实际输出的 JSON 值给出。不要让操作者补填时间，不要把 `null` 改成时间，也不要改写你已经给出的时间字符串。该政策覆盖正式 Prompt 中要求操作者填写真实 UTC 的文字。

## 附件

- `chatgpt_packet.jsonl`：正式 packet 第 51–60 行，共 10 条。每行含 `row_key`、`task`、`view`、`action_id`、`item`、`visible_text`、`visible_hash`、`candidate_A`、`candidate_B`。
- `chatgpt_adjudication.md`：正式 ChatGPT Round 2 仲裁规则。除本补全说明外，判断标准仍以该文件为准。
- `submitted_at_raw_policy.md`：`submitted_at` 原始值保留规则。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。
- `chatgpt_packet_meta.json`：正式完整 packet 的 SHA。补全结果必须继续使用该完整 packet SHA，不要改成这 10 行子集文件的 SHA。

## 任务

1. 只处理这 10 条记录，并保持 `chatgpt_packet.jsonl` 顺序。
2. 每条必须独立阅读该行自己的 `visible_text`、`item`、`action_id`、`candidate_A` 和 `candidate_B`。
3. 先独立形成证据判断，再检查 A/B。A/B 一致时也必须复核，不得因为一致就自动采用。
4. 对话区间按去掉 `user:` / `assistant:` 角色前缀后的正文计量：0-based，end-exclusive，Python Unicode code point。
5. 不得把角色前缀计入正文区间。不得引用其他 packet 行或其他视图。N 视图不得引用 H。
6. 输出完整 15 字段 JSONL。不得漏行、重复或新增 `row_key`。

本包共 10 行。一次输出全部 10 行后停止。

## 必须保持的元数据

- `reviewer` = `chatgpt_web`
- `reviewer_role` = `adjudicator`
- `model_version` = 实际界面模型标签；此前同一会话为 `GPT-6` 时继续使用 `GPT-6`
- `round` = `2`
- `prompt_sha256` = `cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992`
- `queue_sha256` = `fa3bd64c5a74a9f0977aa0c23bb83ded0d0fe6023fb1810956761e6b0b29cd60`
- `packet_sha256` = `bc73d875a321c319033b467c83338c8731aa5bf83173461c48f75fc96de1a4c6`
- `submitted_at` = 你实际输出的 JSON 值，允许 `null`

`prompt_sha256` 必须复制正式 `chatgpt_adjudication.md` 的 SHA，不要填写本补全 Prompt 的 SHA。

## 输出

只返回 JSONL，不要 Markdown、标题、解释或代码围栏。

每行格式：

``` json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"chatgpt_web","reviewer_role":"adjudicator","model_version":"实际界面模型标签","prompt_sha256":"cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992","queue_sha256":"fa3bd64c5a74a9f0977aa0c23bb83ded0d0fe6023fb1810956761e6b0b29cd60","packet_sha256":"bc73d875a321c319033b467c83338c8731aa5bf83173461c48f75fc96de1a4c6","round":2,"submitted_at":null,"adjudication_note":"逐条说明原始证据复核、A/B 检查和最终裁决依据"}
```
