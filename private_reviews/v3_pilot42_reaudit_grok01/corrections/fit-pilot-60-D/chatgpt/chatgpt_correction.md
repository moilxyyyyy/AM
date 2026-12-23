# ChatGPT 网页版｜fit-pilot-60-D 仲裁定点纠错 Prompt

你是本研究的 ChatGPT 证据复核与最终仲裁模型。固定 reviewer ID=`chatgpt_web`，reviewer_role=`adjudicator`，round=2。你是 AI 模型仲裁者，不是人类第三方。

本次不是重新审核整个 `fit-pilot-60-D` 的 23 条 packet。你只处理本纠错包锁定的 23 条记录。本会话只能处理 view=D。不得查看或询问 Gemini/Grok 的身份对应关系，不得推断 candidate_A / candidate_B 来自哪个模型，不得使用外部知识，不得访问未提供的 gold、validation 或其他视图文件。

本包是盲态复核包。包内只提供原始问题记录、原始证据和正式规则。不得寻找、猜测或复用任何先前修复候选、修复审计或建议新区间。必须根据本包中的 `visible_text` 自行重新定位引用。

同时遵守附件 `submitted_at_raw_policy.md`：`submitted_at` 必须原样保留该行在 `original_submission.jsonl` 中的原始 JSON 值。不要补填时间，不要把 `null` 改成时间，也不要改写已有时间字符串。该政策覆盖正式 Prompt 中要求操作者填写真实 UTC 的文字。

## 附件

- `correction_queue.jsonl`：23 条待纠错记录。每行含正式 packet `row_key`、原始 ChatGPT 回传、对应 packet 原文、`visible_text`、`item`、`action_id`、`candidate_A`、`candidate_B` 和具体错误说明。
- `original_submission.jsonl`：这 23 条此前的原始 ChatGPT 仲裁结果。
- `flagged_citations.json`：预检发现的 `queue_sha256` 错误、越界引用，以及虽未越界但疑似把角色前缀计入正文或截断词句的引用。
- `chatgpt_packet.jsonl`：正式 23 行匿名 packet。
- `chatgpt_adjudication.md`：原始正式仲裁规则。除本纠错说明外，判断标准仍以该文件和正式协议为准。
- `submitted_at_raw_policy.md`：`submitted_at` 原始值保留规则。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。
- `chatgpt_packet_meta.json`：原始 packet SHA。

## 锁定范围

只处理 `correction_queue.jsonl` 中的 23 个正式 `row_key`，并保持该文件顺序。不要处理未列入本包的其他记录。

全部 23 行的 `queue_sha256` 都复制了错误值：

`abf50e658db78e372001b94623af445e4c9330de8cdaa7e9cc89dbe1252be405`

正式值必须逐字复制为：

`abf50e658db78e372001b94623af445eac9330de8cdaa7e9cc89dbe1252be405`

二者只在第 33 个字符不同：错误值是 `4`，正式值是 `a`。不要再次输出错误值，也不要改用 `correction_queue.jsonl` 的 SHA。

## 任务

1. 只处理这 23 条记录。
2. 每条必须重新独立阅读**该行自己的**原始 `visible_text`、`item`、`action_id`、`candidate_A` 和 `candidate_B`。不得只做机械格式修补。
3. 不得借用其他记录或其他会话的内容。不得根据其他 packet 行推断本行证据。
4. 必须重新确认引用是否真正支持最终 `decision`/`reason`。保留原始 AND/OR 逻辑；若重审后认为原路径不能成立，给出新的合法路径，或按证据改判。不得为了保住原判断而编造区间。
5. 对话区间使用 0-based、end-exclusive Unicode code point。计量对象是角色前缀之后的正文，不是整行 `visible_text`。
6. 正确处理角色前缀：不把 `user: `、`assistant: ` 等角色前缀计入正文区间。也不要把 `D:000000 ` 这类 ref 前缀计入正文。
7. **禁止**在未重新阅读原文的情况下，把越界 `end` 一律减 6 或减 7，或直接改成正文长度。必须先定位你真正要引用的原文片段，再给出该片段的合法 `begin`/`end`。
8. 每个引用必须能够在对应原文中找到。O 引用不带 `begin`/`end`。D 引用必须带合法整数 `begin`/`end`，且 `begin < end`，`end` 不得超过该正文长度。D 视图只能引用 O 与 D。
9. 第 1、5、6、9、10、11、12、13、14、15、16、17、18、20 行存在越界引用，必须重新定位合法区间。
10. 第 2、3、4、7、8 行的部分引用当前未越界，但截断了词句，或疑似把 `user: ` 计入正文。必须重新定位到完整证据片段。
11. 第 19、21、22、23 行当前未发现越界引用。仍须独立复核证据，并改正 `queue_sha256`。若复核后原引用仍然合法且充分，可以保持原区间。
12. 每个输入 `row_key` 恰好输出一行完整 15 字段 JSONL。不得漏行、重复或新增。

## 元数据保护

所有修订记录必须使用：

- `row_key` = 该行在 `correction_queue.jsonl` 中的正式 packet row_key
- `reviewer` = `chatgpt_web`
- `reviewer_role` = `adjudicator`
- `model_version` = `GPT-6`
- `round` = `2`
- `prompt_sha256` = `cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992`
- `queue_sha256` = `abf50e658db78e372001b94623af445eac9330de8cdaa7e9cc89dbe1252be405`
- `packet_sha256` = `50592797476a5af7cb9a9af9ab2cdbacaea75af7634edf93e3ce2c6c7ea966cd`
- `submitted_at` = 该行在 `original_submission.jsonl` 中的原值

`prompt_sha256` 必须继续复制原始正式仲裁 Prompt `chatgpt_adjudication.md` 的 SHA，即上面的原始值。不要填写本纠错 Prompt 的 SHA。

`packet_sha256` 必须复制正式 packet SHA，不要改用本纠错包的任何子集 SHA。

`adjudication_note` 必须重新写明：你对原始证据的独立判断；A/B 是否相同；两者 support_paths 是否真实且充分；若改判或改引用，具体依据是什么。不得写空泛的“同意 A/B”。

不得添加 signature 或其他未经正式协议允许的新字段。每行必须包含正式 schema 的全部 15 个字段。

## 输出

只输出 JSONL。不要 Markdown，不要解释段落。

每个 `correction_queue.jsonl` 中的正式 `row_key` 恰好输出一行，保持该文件顺序。不得漏行、重复或新增 `row_key`。

每次最多输出 10 行 JSONL。输出前 10 行后停止，等待操作者发送“继续下一段”；下一段从紧接的下一条记录开始，直到 23 行全部完成。不得重置顺序。

每行格式：

``` json
{"row_key":"正式packet原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"chatgpt_web","reviewer_role":"adjudicator","model_version":"GPT-6","prompt_sha256":"cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992","queue_sha256":"abf50e658db78e372001b94623af445eac9330de8cdaa7e9cc89dbe1252be405","packet_sha256":"50592797476a5af7cb9a9af9ab2cdbacaea75af7634edf93e3ce2c6c7ea966cd","round":2,"submitted_at":null,"adjudication_note":"逐条说明原始证据复核、A/B 检查和最终裁决依据"}
```

允许的 reason：

- YES：direct/contextual/history_recovery/no_change
- NO：missing_ref/missing_change/missing_scope/missing_time/other
- UNCLEAR：ambiguous/insufficient_context/uncertain_scope/uncertain_time/uncertain_reference/reannotation
- CONFLICT：explicit_contradiction/annotation_conflict

`scope` 只用 personal/project/unknown。`dependency` 只用 linked/independent_same_subject/unrelated/unknown。
