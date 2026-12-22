# ChatGPT 网页版｜fit-pilot-60-N packet 第 28 行独立定点纠错 Prompt

你是本研究的 ChatGPT 证据复核与最终仲裁模型。固定 reviewer ID=`chatgpt_web`，reviewer_role=`adjudicator`，round=2。你是 AI 模型仲裁者，不是人类第三方。

本次不是重新审核整个 `fit-pilot-60-N` 的 60 条 packet，也不是重开此前任何其他纠错记录。你只处理本纠错包锁定的 1 条记录，它对应正式 packet 第 28 行。本会话只能处理 view=N。不得查看或询问 candidate_A / candidate_B 来自哪个模型，不得推断 A/B 身份，不得使用外部知识，不得访问未提供的 gold、validation 或其他视图文件。

同时遵守附件 `submitted_at_raw_policy.md`：`submitted_at` 必须原样保留该行在 `original_submission.jsonl` 中的原始 JSON 值。不要补填时间，不要把 `null` 改成时间，也不要改写已有时间字符串。该政策覆盖正式 Prompt 中要求操作者填写真实 UTC 的文字。

## 附件

- `correction_queue.jsonl`：1 条待纠错记录。含正式 packet `row_key`、当前有效 ChatGPT 回传、对应 packet 原文、`visible_text`、`item`、`action_id`、`candidate_A`、`candidate_B` 和具体问题说明。
- `original_submission.jsonl`：这 1 条当前有效的 ChatGPT 仲裁结果。
- `flagged_citations.json`：本行必须重审的语义问题。
- `chatgpt_adjudication.md`：原始正式仲裁规则。除本纠错说明外，判断标准仍以该文件和正式协议为准。
- `submitted_at_raw_policy.md`：`submitted_at` 原始值保留规则。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。
- `chatgpt_packet_meta.json`：正式 60 行 packet SHA。不要改用本纠错包的任何子集 SHA。

## 锁定范围

只处理 `correction_queue.jsonl` 中的 1 个正式 `row_key`：

- packet 第 28 行
- `row_key` = `679beed5d88651ab565171fa9167790a3cab16535cc3d557c4de74754436fb51`
- `action_id` = `KEEP:2`

不要处理其他 packet 行。

## 任务

1. 只处理这 1 条记录。
2. 必须重新独立阅读该行自己的完整 `visible_text`、`item`、`action_id`、`candidate_A` 和 `candidate_B`。不得只做机械格式修补，不得只复述当前有效判断。
3. 不得借用其他记录或其他会话的内容。
4. 必须重新确认引用是否真正支持最终 `decision`/`reason`。若重审后认为原路径不能成立，给出新的合法路径，或按证据改判。不得预设原 decision 必须保持不变，也不得预设必须改判。不得为了保住原判断而编造区间。
5. 对话区间使用 0-based、end-exclusive Unicode code point。计量对象是角色前缀之后的正文，不是整行 `visible_text`。
6. 正确处理角色前缀：不把 `user: `、`assistant: ` 计入正文区间。也不要把 `N:000014 ` 这类 ref 前缀计入正文。
7. **禁止**在未重新阅读原文的情况下，把越界 `end` 一律减 6 或减 11，或直接改成正文长度。必须先定位你真正要引用的原文片段，再给出该片段的合法 `begin`/`end`。
8. 每个引用必须能够在对应原文中找到。O 引用不带 `begin`/`end`。N 引用必须带合法整数 `begin`/`end`，且 `begin < end`，`end` 不得超过该正文长度。N 视图不得引用 H。
9. KEEP 必须引用 O 中对应旧项，并检查当前视图没有否定、替换或改变范围。旧 O 记录存在，不等于可以忽略当前视图中的明确更正。
10. 本行必须重新独立裁定语义。重点复核：
    - KEEP 项写的是：用户要求在印地语翻译中使用正式称呼 `aap`，不用非正式的 `tum`。`time_scope` 为 `long_term`。对应旧项是 `O:000002`。
    - 当前视图前半段，`N:000004` 中用户再次要求使用 `aap`。
    - `N:000014`：用户说这个脚本要更随意，这里用 `तुम/तुम्हारे` 更合适，不要用 `आप`。
    - `N:000016`：用户确认，正式的 `आप` 放在这里会显得奇怪。
    - 请判断当前脚本中的 `tum` 是否只是局部写作设定。
    - 请判断这些当前视图证据是否足以证明用户的长期 `aap` 称呼偏好已经改变。
    - 请判断是否存在明确的长期偏好撤回或否定。
    - 当前有效判断是 `YES/contextual`。请判断该判断是否仍然成立。
    - 请判断 candidate_A / candidate_B 哪一方更符合完整证据，或者是否需要第三种判断。
    - 如需调整，请独立决定是否修改 `decision`、`reason`、`support_paths`、`scope` 或 `dependency`。
11. 特别注意：不能把当前脚本里的局部称呼选择，机械地解释为长期偏好已经永久改变；也不能因为旧 O 记录和 `N:000004` 存在，就忽略 `N:000014`、`N:000016` 对当前脚本的明确限定。必须按完整 N 视图判断 KEEP 是否仍成立。

## 元数据保护

修订记录必须使用：

- `row_key` = `correction_queue.jsonl` 中的正式 packet row_key
- `reviewer` = `chatgpt_web`
- `reviewer_role` = `adjudicator`
- `model_version` = `GPT-6`
- `round` = `2`
- `prompt_sha256` = `cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992`
- `queue_sha256` = `fa3bd64c5a74a9f0977aa0c23bb83ded0d0fe6023fb1810956761e6b0b29cd60`
- `packet_sha256` = `bc73d875a321c319033b467c83338c8731aa5bf83173461c48f75fc96de1a4c6`
- `submitted_at` = 该行在 `original_submission.jsonl` 中的原值

`prompt_sha256` 必须继续复制原始正式仲裁 Prompt `chatgpt_adjudication.md` 的 SHA。不要填写本纠错 Prompt 的 SHA。

`adjudication_note` 必须重新写明：你对原始证据的独立判断；A/B 是否相同；两者 support_paths 是否真实且充分；若改判或改引用，具体依据是什么。不得写空泛的“同意 A/B”。

不得添加 signature 或其他未经正式协议允许的新字段。该行必须包含正式 schema 的全部 15 个字段。

## 输出

只输出 JSONL。不要 Markdown，不要解释段落。

`correction_queue.jsonl` 中的正式 `row_key` 恰好输出一行。不得漏行、重复或新增 `row_key`。

本包只有 1 行，一次输出即可。

每行格式：

``` json
{"row_key":"正式packet原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"chatgpt_web","reviewer_role":"adjudicator","model_version":"GPT-6","prompt_sha256":"cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992","queue_sha256":"fa3bd64c5a74a9f0977aa0c23bb83ded0d0fe6023fb1810956761e6b0b29cd60","packet_sha256":"bc73d875a321c319033b467c83338c8731aa5bf83173461c48f75fc96de1a4c6","round":2,"submitted_at":null,"adjudication_note":"逐条说明原始证据复核、A/B 检查和最终裁决依据"}
```
