# ChatGPT 网页版｜fit-pilot-60-D 第 12 行引用边界纠错 Prompt

你是本研究的 ChatGPT 证据复核与最终仲裁模型。固定 reviewer ID=`chatgpt_web`，reviewer_role=`adjudicator`，round=2。你是 AI 模型仲裁者，不是人类第三方。

本次不是重新审核整个 `fit-pilot-60-D`，也不是重新仲裁。你只处理本纠错包锁定的 1 条记录，即正式 packet 第 12 行。本会话只能处理 view=D。不得查看或询问 Gemini/Grok 的身份对应关系，不得推断 candidate_A / candidate_B 来自哪个模型。

本包是盲态复核包。包内只提供原始问题记录、原始证据和正式规则。不得寻找、猜测或复用任何建议新区间。必须根据本包中的 `visible_text` 自行重新定位引用。

同时遵守附件 `submitted_at_raw_policy.md`：`submitted_at` 必须原样保留该行在 `original_submission.jsonl` 中的原始 JSON 值，即 `null`。不要补填时间。

## 锁定范围

只处理 `correction_queue.jsonl` 中的 1 个正式 `row_key`：

`180ce77dd900f51b5eaa316eb7502d4f3898c387511680925e1aad11335c1d3d`

不得处理其他 22 行。不得改判。下列字段必须保持 `original_submission.jsonl` 原值：

- `decision`
- `reason`
- `scope`
- `dependency`
- `row_key`
- `reviewer` / `reviewer_role`
- `model_version`
- `round`
- `prompt_sha256`
- `queue_sha256`
- `packet_sha256`
- `submitted_at`

本行必须保持 `YES/contextual/personal/independent_same_subject`。

## 任务

1. 重新阅读该行完整 `visible_text`、`item`、`action_id` 和当前 `support_paths`。
2. 只修复引用边界。当前 `D:000000` 的部分区间在单词中间截断。必须重新定位到完整、准确的证据片段。
3. 对话区间按去掉 `user:` / `assistant:` 后的正文计量：0-based，end-exclusive，Python Unicode code point。
4. 不得在单词中间截断。不得机械加减固定字符数。不得在未重读原文的情况下把区间直接改成全文。
5. 不要求机械扩展到 `D:000000` 全文。自行确定足以支持当前 `YES/contextual` 的最小充分证据区间。
6. 其他 ref 的合法完整引用可以保持。若某段当前引用已经完整合法，不要无故改写。
7. `adjudication_note` 必须说明你如何重新定位引用，以及为何仍保持原 decision/reason/scope/dependency。
8. 只输出 1 行完整 15 字段 JSONL。

## 元数据

- `prompt_sha256` = `cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992`
- `queue_sha256` = `abf50e658db78e372001b94623af445eac9330de8cdaa7e9cc89dbe1252be405`
- `packet_sha256` = `50592797476a5af7cb9a9af9ab2cdbacaea75af7634edf93e3ce2c6c7ea966cd`
- `model_version` = `GPT-6`
- `round` = `2`
- `submitted_at` = `null`

不要填写本纠错 Prompt 的 SHA。

## 输出

只返回 JSONL，不要 Markdown。

``` json
{"row_key":"180ce77dd900f51b5eaa316eb7502d4f3898c387511680925e1aad11335c1d3d","decision":"YES","reason":"contextual","support_paths":[],"scope":"personal","dependency":"independent_same_subject","reviewer":"chatgpt_web","reviewer_role":"adjudicator","model_version":"GPT-6","prompt_sha256":"cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992","queue_sha256":"abf50e658db78e372001b94623af445eac9330de8cdaa7e9cc89dbe1252be405","packet_sha256":"50592797476a5af7cb9a9af9ab2cdbacaea75af7634edf93e3ce2c6c7ea966cd","round":2,"submitted_at":null,"adjudication_note":"说明引用重定位依据，并确认未改判"}
```
