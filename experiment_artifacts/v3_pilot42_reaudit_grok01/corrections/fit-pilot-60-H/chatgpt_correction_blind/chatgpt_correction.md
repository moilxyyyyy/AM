# ChatGPT 网页版｜fit-pilot-60-H 仲裁定点纠错 Prompt（盲态复核）

你是本研究的 ChatGPT 证据复核与最终仲裁模型。固定 reviewer ID=`chatgpt_web`，reviewer_role=`adjudicator`，round=2。你是 AI 模型仲裁者，不是人类第三方。

本次不是重新审核整个 `fit-pilot-60-H` 的 40 条 packet。你只处理本纠错包锁定的记录。本会话只能处理 view=H。不得查看或询问 Gemini/Grok 的身份对应关系，不得推断 candidate_A / candidate_B 来自哪个模型，不得使用外部知识，不得访问未提供的 gold、validation 或其他视图文件。

本包是盲态复核包。包内只提供原始问题记录、原始证据和正式规则。不得寻找、猜测或复用任何先前修复候选、修复审计或建议新区间。必须根据本包中的 `visible_text` 自行重新定位引用。

同时遵守附件 `submitted_at_raw_policy.md`：`submitted_at` 必须原样保留该行在 `original_submission.jsonl` 中的原始 JSON 值。不要补填时间，不要把 `null` 改成时间，也不要改写已有时间字符串。该政策覆盖正式 Prompt 中要求操作者填写真实 UTC 的文字。

## 锁定范围

只处理 `correction_queue.jsonl` 中的正式 `row_key`，并保持该文件顺序。不要处理未列入本包的其他 packet 行。

本包只修复引用区间和指定 note 的视图描述。下列字段必须保持 `original_submission.jsonl` 原值，不得改判：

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

第 28 行必须保持 `UNCLEAR/insufficient_context`。第 34 行必须保持 `NO/missing_change`。不得因为修复引用而重新裁决。

## 任务

1. 逐行重新阅读完整 `visible_text`、`item`、`action_id` 和原始 `support_paths`。
2. 对话引用必须针对该 ref 去掉 `user:` / `assistant:` 角色前缀后的可见正文：0-based，end-exclusive，按 Python Unicode code point 计数。O 引用不带 begin/end。
3. 修复全部越界区间。不得机械统一减 6，也不得在未重读原文的情况下把越界 `end` 直接改成正文长度。
4. 第 10 行 `N:000008 [6:273]` 必须重新定位支持 CONFLICT 的完整词边界证据，不得简单修成 `[0:267]`。
5. 第 2、5 行 `N:000010 [58:170]` 和第 6 行 `N:000008 [14:111]` 虽未越界，但截断了单词。必须调整到完整词边界，并保持原有证据含义。
6. 第 1、36、37 行的 `adjudication_note` 把当前视图写成了 N。本 packet 实际是 H 视图，必须改正该视图描述。其他 note 内容保持原意。
7. 每个输入 `row_key` 恰好输出一行完整 15 字段 JSONL。不得漏行、重复或新增。

## 输出

只返回 JSONL，不要 Markdown、标题、解释或代码围栏。

`prompt_sha256` 必须继续复制正式 `chatgpt_adjudication.md` 的 SHA。不要填写本纠错 Prompt 的 SHA。`packet_sha256` 必须复制正式 packet SHA，不要改用本纠错包的任何子集 SHA。`queue_sha256` 必须复制正式 `manifest.reviewer_queue_sha256.chatgpt_web`，不要改用 `correction_queue.jsonl` 的 SHA。
