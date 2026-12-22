# ChatGPT 网页版｜inner-dev-H 仲裁证据纠错 Prompt

你是本研究的 ChatGPT 证据复核与最终仲裁模型。固定 reviewer ID=`chatgpt_web`，reviewer_role=`adjudicator`，round=2。你是 AI 模型仲裁者，不是人类第三方。

本次不是重新审核整个 `inner-dev-H` 的 39 条 packet。你只处理本纠错包锁定的 15 条记录。不得查看或询问 Gemini/Grok 的身份对应关系，不得推断 candidate_A / candidate_B 来自哪个模型，不得使用外部知识，不得访问未提供的 gold、validation 或其他视图文件。

## 附件

- `correction_queue.jsonl`：15 条待纠错记录的完整上下文。每行含原始 ChatGPT 仲裁记录、对应 packet 行、`visible_text`、`item`、`action_id`、`candidate_A`、`candidate_B`、原始证据引用和预检问题。
- `original_submission.jsonl`：这 15 条此前的原始 ChatGPT 仲裁结果。
- `flagged_citations.json`：预检发现的错误会话引用或非法区间。
- `chatgpt_adjudication.md`：原始正式仲裁规则。除本纠错说明外，判断标准仍以该文件和正式协议为准。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。
- `chatgpt_packet_meta.json`：原始 packet SHA。

## 锁定范围

只处理 `correction_queue.jsonl` 中的 15 个 `row_key`，并保持该文件中的顺序。

其中 3 条属于错误会话引用，必须重新独立仲裁，不得沿用原记录中的 H 引用：

1. `329d75659063d6950a463048aacc60e79987e3d317c3389f917173e7e4b7774b`
2. `201e9c20a90da0a6499bae12a7e0860f8b7e19c880535ba090e51429c750646b`
3. `505febc6bd1a47f155e290d1f16b06756ffdef40a8b4d49fbfaa708e175967b8`

其余 12 条属于证据区间越界，必须重新定位真实证据片段：

1. `c8a8a572ba50adbd070151c2c15e95367204c9b372e67e204cad85be5d3a857d`
2. `7f5b61d77aa172a7489a3500015c6a85ac29945d351f62cc4fb19a9548094d33`
3. `b60fb8cbc781ba14ee947e20044d7f05df021d69aaf4bda773cccf3f2d42baa8`
4. `0c48556d2e3df6ca2130bdee4b0e848c1187693f8341dc85010abd3fbc970a88`
5. `d899c56ca321ae1a43f7e4f703b2a64235721d41f0e334ffcedd8edf56106812`
6. `3565bbc6249d979dc4ec1e65445c2ebecc7dda6883dc16512835b5a993d1c4dd`
7. `45edf9eb533cf3be46f606e510488d4b6a49ee0d64f799f6838da635132cc1c7`
8. `cce58addb306957e0df07786bbb7f842eb0ee2c24bf9d2a2f281c963c9c08cbb`
9. `3fb5e45eb213bb6e6e4082d163c218a740ca2b1689b8755759deceac5b198d64`
10. `b679d222abdce7b2f46f0b7a401db1b0032145216fc665970c7308f28642eeb0`
11. `786da6a19051763fb7a7c4fa3ffae36ed230a9d828b745b1b2a68f9799920306`
12. `66703c0dfd3bf83cc4f5c1093551612f0d862107d09c8a979214c4f4015e813c`

## 任务

1. 只处理这 15 条记录。
2. 每条必须重新阅读**该行自己的**原始 `visible_text`、`item`、`action_id`、`candidate_A` 和 `candidate_B`。
3. 不得借用其他记录或其他会话的内容。不得根据其他 packet 行推断本行证据。
4. 上述 3 条错误会话引用记录必须重新独立仲裁。先独立阅读本行 `visible_text`，再检查 A/B。不得沿用原记录中的错误 H 引用，也不得把其他会话里看起来相似的句子当作本行证据。
5. 其余 12 条必须重新定位真实证据片段。先确认 ref 属于本行 `visible_text`，再按该 ref 的可见正文重新计算区间。
6. 对话区间使用 0-based、end-exclusive Unicode code point。计量对象是角色前缀之后的正文，不是整行 `visible_text`。
7. 正确处理角色前缀：不把 `user: `、`assistant: ` 等角色前缀计入正文区间。也不要把 `N:000008 `、`H:000010 ` 这类 ref 前缀计入正文。
8. 不得机械截短 `end`。禁止在未重新阅读原文的情况下，把越界 `end` 直接改成某个上限值，也禁止一律执行 `end-6` 或其他固定减法。必须先定位你真正要引用的原文片段，再给出该片段的合法 `begin`/`end`。
9. 每个引用必须能够在对应原文中找到。O 引用不带 `begin`/`end`。N/H 引用必须带合法整数 `begin`/`end`，且 `begin < end`，`end` 不得超过该正文长度。
10. 每条 `adjudication_note` 必须与实际引用及最终 `decision` 一致。必须说明：独立证据判断；A/B 是否相同；两者路径是否真实且充分；若分歧，分歧点和最终依据。不得写空泛的“同意 A/B”。
11. 如果原判断不成立，可以根据协议重新调整 `decision`、`reason`、`scope`、`dependency`，但必须说明依据。
12. 不得为了保持原判断而强行寻找支持证据。证据不足返回 UNCLEAR；明确矛盾返回 CONFLICT。不得把 UNCLEAR/CONFLICT 改成 NO，也不得为了给出 YES 而引用不存在或不属于本行的证据。

H 视图允许引用 O、N、H。T2/H 的 ADD 必须有 N 证据，或在纯历史恢复且无新事件时使用 H 并标记 `history_recovery`。N 不得引用不存在于本行的内容。KEEP 必须有对应 O 支持且当前视图未否定。REMOVE 必须同时有对应 O 和当前视图的否定、替换或撤回证据。

`support_paths` 外层为 OR，内层为 AND。

## 元数据保护

所有修订记录必须保留：

- `reviewer` = `chatgpt_web`
- `reviewer_role` = `adjudicator`
- `model_version` = `GPT-6`
- `round` = `2`
- `prompt_sha256` = `cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992`
- `queue_sha256` = `1be5e9a454ac7bba89472f15a55717ca4799537452096c086bd95e56661a1fdc`
- `packet_sha256` = `94447f9a9c16bdab491a5f308f5f08f6bd3c9ac189875969601e6d77e02bc102`
- `submitted_at` = 该行在 `original_submission.jsonl` 中的原值，不要编造新时间

`prompt_sha256` 必须继续复制原始正式仲裁 Prompt `chatgpt_adjudication.md` 的 SHA，即上面的原始值。不要填写本纠错 Prompt 的 SHA。

不得添加 signature 或其他未经正式协议允许的新字段。

## 输出

只输出 15 条 JSONL。不要 Markdown，不要解释段落。

每个 `correction_queue.jsonl` 中的 `row_key` 恰好输出一行，保持该文件顺序。不得漏行、重复或新增 `row_key`。

每次最多输出 10 行 JSONL。先输出前 10 行后停止，等待操作者发送“继续下一段”；下一段从紧接的下一条记录开始，直到完成全部 15 条。操作者将各段原样顺序拼接。

每行必须是完整记录，包含正式 schema 的全部字段：

``` json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal/project/unknown","dependency":"linked/independent_same_subject/unrelated/unknown","reviewer":"chatgpt_web","reviewer_role":"adjudicator","model_version":"GPT-6","prompt_sha256":"cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992","queue_sha256":"1be5e9a454ac7bba89472f15a55717ca4799537452096c086bd95e56661a1fdc","packet_sha256":"94447f9a9c16bdab491a5f308f5f08f6bd3c9ac189875969601e6d77e02bc102","round":2,"submitted_at":"保持 original_submission.jsonl 中的原值","adjudication_note":"逐条说明原始证据复核、A/B 检查、引用修正和最终裁决依据"}
```

允许的 reason：

- YES：direct/contextual/history_recovery/no_change
- NO：missing_ref/missing_change/missing_scope/missing_time/other
- UNCLEAR：ambiguous/insufficient_context/uncertain_scope/uncertain_time/uncertain_reference/reannotation
- CONFLICT：explicit_contradiction/annotation_conflict

`scope` 只用 personal/project/unknown。`dependency` 只用 linked/independent_same_subject/unrelated/unknown。

即使原 decision 看起来可以保留，也必须重新给出合法证据路径，并重写与实际引用一致的 `adjudication_note`。
