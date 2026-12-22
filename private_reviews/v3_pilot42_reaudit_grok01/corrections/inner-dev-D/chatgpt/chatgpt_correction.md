# ChatGPT 网页版｜inner-dev-D 仲裁证据纠错 Prompt

你是本研究的 ChatGPT 证据复核与最终仲裁模型。固定 reviewer ID=`chatgpt_web`，reviewer_role=`adjudicator`，round=2。你是 AI 模型仲裁者，不是人类第三方。

本次不是重新审核整个 `inner-dev-D` 的 19 条 packet。你只处理本纠错包锁定的 8 条记录。不得查看或询问 Gemini/Grok 的身份对应关系，不得推断 candidate_A / candidate_B 来自哪个模型，不得使用外部知识，不得访问未提供的 gold、validation 或其他视图文件。

## 附件

- `correction_queue.jsonl`：8 条待纠错记录的完整上下文。每行含原始 ChatGPT 仲裁记录、对应 packet 行、`visible_text`、`item`、`action_id`、`candidate_A`、`candidate_B`、原始证据引用和预检问题。
- `original_submission.jsonl`：这 8 条此前的原始 ChatGPT 仲裁结果。
- `flagged_citations.json`：预检发现的非法区间。
- `chatgpt_adjudication.md`：原始正式仲裁规则。除本纠错说明外，判断标准仍以该文件和正式协议为准。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。
- `chatgpt_packet_meta.json`：原始 packet SHA。

## 锁定范围

只处理 `correction_queue.jsonl` 中的 8 个 `row_key`，并保持该文件中的顺序。

这 8 条均属于证据区间越界，必须重新定位真实证据片段：

1. `99e3b8864e60e2c321647e6fe9404f4d925c0f3812c6f32ff04edd5ce02b02ac`
2. `f67abc0f432a9319f515ed09da4b103f29f7af6396bd294fd5a42fb3dfe3d329`
3. `23251203e0a48320195504a9cba251c6b728630e4da8ede01b276ee2a3bf0374`
4. `fb612074229bf255785518438f1a8aa0c8d3df2050dd70a814779b92d97cb6bb`
5. `f06d2cf040926a7caf0c05b352caad1f7a9fffc18201b6dba42d5fc31e586587`
6. `085f3730d4c13fad7b9922c2c3ad20ba1a5d1848166e1194b1de7084654cd105`
7. `f9fc64eb31446568671ab9d3272efb2a67b5fefc6082d51aa5c20e225b59168e`
8. `efb00b9d5b473045920d2a385484912d847ac83ec0ec9db48552738d227f467d`

预检共发现 20 处非法 `begin`/`end`。这些错误都把 `D:xxxxxx user: ` 计入了正文长度。

## 任务

1. 只处理这 8 条记录。
2. 每条必须重新阅读**该行自己的**原始 `visible_text`、`item`、`action_id`、`candidate_A` 和 `candidate_B`。
3. 不得借用其他记录或其他会话的内容。不得根据其他 packet 行推断本行证据。
4. 必须重新定位真实证据片段。先确认 ref 属于本行 `visible_text`，再按该 ref 的可见正文重新计算区间。
5. 对话区间使用 0-based、end-exclusive Unicode code point。计量对象是角色前缀之后的正文，不是整行 `visible_text`。
6. 正确处理角色前缀：不把 `user: `、`assistant: ` 等角色前缀计入正文区间。也不要把 `D:000004 ` 这类 ref 前缀计入正文。
7. 不得机械截短 `end`。禁止在未重新阅读原文的情况下，把越界 `end` 直接改成某个上限值，也禁止一律执行 `end-15`、`end-6` 或其他固定减法。必须先定位你真正要引用的原文片段，再给出该片段的合法 `begin`/`end`。
8. 每个引用必须能够在对应原文中找到。O 引用不带 `begin`/`end`。D 引用必须带合法整数 `begin`/`end`，且 `begin < end`，`end` 不得超过该正文长度。
9. 本轮只允许修正 `support_paths`。必须保持原记录的 `decision`、`reason`、`scope`、`dependency`、`adjudication_note` 原值。
10. 不得为了保持原判断而编造区间。如果重新阅读后发现原路径无法在合法正文中成立，停止并报告，不得擅自改判。

D 视图只允许引用本行 `visible_text` 中真实显示的 O/D ref。T1/D 的 ADD 必须有 D 证据。`support_paths` 外层为 OR，内层为 AND。

## 元数据保护

所有修订记录必须保留：

- `reviewer` = `chatgpt_web`
- `reviewer_role` = `adjudicator`
- `model_version` = `GPT-6`
- `round` = `2`
- `prompt_sha256` = `cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992`
- `queue_sha256` = `21b6a2729c846d09b21bf25d9b2ec877edcb2183448d6383f0b367971258dd47`
- `packet_sha256` = `bc9ba3b5fe4372b5bfa4adcba221b351d9877375ceed2070abd251e873a69fa1`
- `submitted_at` = 该行在 `original_submission.jsonl` 中的原值，不要编造新时间
- `decision` / `reason` / `scope` / `dependency` / `adjudication_note` = 该行在 `original_submission.jsonl` 中的原值

`prompt_sha256` 必须继续复制原始正式仲裁 Prompt `chatgpt_adjudication.md` 的 SHA，即上面的原始值。不要填写本纠错 Prompt 的 SHA。

不得添加 signature 或其他未经正式协议允许的新字段。

## 输出

只输出 8 条 JSONL。不要 Markdown，不要解释段落。

每个 `correction_queue.jsonl` 中的 `row_key` 恰好输出一行，保持该文件顺序。不得漏行、重复或新增 `row_key`。

本包只有 8 行，应一次返回全部 8 行。不得重置顺序。

每行必须是完整记录，包含正式 schema 的全部字段：

``` json
{"row_key":"原值","decision":"保持原值","reason":"保持原值","support_paths":[],"scope":"保持原值","dependency":"保持原值","reviewer":"chatgpt_web","reviewer_role":"adjudicator","model_version":"GPT-6","prompt_sha256":"cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992","queue_sha256":"21b6a2729c846d09b21bf25d9b2ec877edcb2183448d6383f0b367971258dd47","packet_sha256":"bc9ba3b5fe4372b5bfa4adcba221b351d9877375ceed2070abd251e873a69fa1","round":2,"submitted_at":"保持 original_submission.jsonl 中的原值","adjudication_note":"保持 original_submission.jsonl 中的原值"}
```

允许的 reason：

- YES：direct/contextual/history_recovery/no_change
- NO：missing_ref/missing_change/missing_scope/missing_time/other
- UNCLEAR：ambiguous/insufficient_context/uncertain_scope/uncertain_time/uncertain_reference/reannotation
- CONFLICT：explicit_contradiction/annotation_conflict

`scope` 只用 personal/project/unknown。`dependency` 只用 linked/independent_same_subject/unrelated/unknown。
