# Cursor 任务书增补｜DLM as Generative Memory v3.3（Grok 审核制度）

版本：2026-12-22  
基线分支：`ai-review-ensemble-v1`  
基线提交：`71309e2e6172c335c6676033629a3fd2f17d723e`  
继承文件：`CURSOR_TASK_DLM_Generative_Memory_v3.2.md`

## 0. 文件性质与优先级

本文件是 v3.2 主任务书的受控增补，只替换 G0 evidence S 的第二审核模型及其导入、预检和文档引用。v3.2 中其余研究设计、模型实验、训练、评分、G0/G1/G2/G3/G4 门槛和停止规则全部继续有效。

若 v3.2 中出现 DeepSeek 作为 G0 第二审核者的条款，以本增补和 `AI_REVIEW_PROTOCOL_GEMINI_GROK_CHATGPT_v2.md` 为准。不得把本增补解释为允许启动 E2F、E2V 或正式训练。

## 1. 当前审核制度

- Gemini 网页版：`gemini_web`，`primary`，round 1，当前视图全部记录。
- Grok 4.7（Cursor Ask）：`grok_cursor_ask`，`secondary`，round 1，当前逻辑批次锁定的 20% 来源组内全部记录。
- ChatGPT 网页版：`chatgpt_web`，`adjudicator`，round 2，双评子集全部记录。
- 协议 ID：`gmem-ai-gemini-grok-chatgpt-v2`。
- 审核模式：`ai_gemini_grok_cursor_chatgpt_ensemble`。
- 所有审核结果必须称为 AI 模型联合审核，不得称为人工审核或人类认证。

## 2. 不变的研究规则

证据标准、四类 decision、reason code、support_paths OR/AND 语义、D/N/H 视图隔离、来源组锁定算法、20% 比例、G0 数量阈值、G1 门槛及所有实验参数均不变。

- Gemini 与 Grok 独立提交，不得互看。
- ChatGPT 对匿名 A/B packet 逐条重新核查，不得简单投票。
- 非双评行最终采用 Gemini；双评行最终采用 ChatGPT 仲裁结果。
- Grok 结果用于一致性统计；ChatGPT 不计入 Gemini–Grok 独立一致率。
- UNCLEAR、CONFLICT、缺失、截断均不得转成 NO。
- label-null、validation 语义审核、E4 QA 继续 PENDING，除非另有专用实现和门禁。

## 3. 批次与文件契约

每个 D/N/H 子批次必须生成：

| 文件                 | 用途                                                                |
|----------------------|---------------------------------------------------------------------|
| `queue.jsonl`        | 当前视图完整队列                                                    |
| `gemini_queue.jsonl` | 与完整队列逐字节一致                                                |
| `grok_queue.jsonl`   | 仅含锁定 20% 来源组内的全部动作行                                   |
| `manifest.json`      | 协议、批次、来源组、ordered row keys、角色、执行元数据和所有 SHA256 |
| `row_groups.json`    | `row_key → group_key`                                               |
| `row_index.json`     | `row_key → uid/group/view/task/action_id`                           |
| `gemini.zip`         | Gemini 队列、manifest、Gemini prompt                                |
| `grok.zip`           | Grok 队列、manifest、Grok prompt                                    |

Inbox 文件：

- `gemini.jsonl`：Gemini 全量结果。
- `grok.jsonl`：Grok 双评结果。
- `chatgpt_packet.jsonl`：Gemini 与 Grok 完整导入后自动生成。
- `chatgpt.jsonl`：ChatGPT 对 packet 的完整仲裁结果。

禁止继续使用 `deepseek_queue.jsonl`、`deepseek.zip`、`deepseek.jsonl` 或 `deepseek_web` 作为新协议的活动字段。

## 4. Manifest 必需字段

至少包括：

- `review_protocol = gmem-ai-gemini-grok-chatgpt-v2`
- `review_mode = ai_gemini_grok_cursor_chatgpt_ensemble`
- `reviewer_roles`：`gemini_web: primary`、`grok_cursor_ask: secondary`、`chatgpt_web: adjudicator`
- `reviewer_execution.grok_cursor_ask`：`platform=Cursor`、`interface=Ask`、`model_expected=Grok 4.7`、`context_window=500K Long Context`、`submission_mode=manual_attachment`
- `prompt_sha256`：三个 reviewer ID 各自的 prompt SHA。
- `reviewer_queue_sha256`：Gemini、Grok、ChatGPT 对应队列 SHA。
- `n_double_review_groups`、`n_double_review_rows`、`double_review_groups`。
- `row_groups_sha256`、`row_index_sha256`。
- `signed_by_agent=false`、`human_signed=false`。

Grok JSONL 的 `reviewer` 必须为 `grok_cursor_ask`，`reviewer_role=secondary`，`round=1`，`model_version` 必须为界面实际显示值（本轮预期精确值 `Grok 4.7`）。

## 5. 代码验收范围

代码实现只允许修改审核代码、配置和测试；不允许 Cursor 修改本增补、研究计划、协议或三个 Prompt。

至少检查：

- `src/gmem/experiment/review.py`
- `src/gmem/experiment/review_metadata.py`
- `src/gmem/experiment/review_preflight.py`
- `src/gmem/report/decision_v3.py`
- `src/gmem/cli_v3.py`（仅在必要时）
- `configs/v3/base.yaml`
- 对应 `tests/test_v3_review*.py` 与 `tests/test_v3_decision.py`

必须保证旧协议 `gmem-ai-web-ensemble-v1`、旧 reviewer ID `deepseek_web` 的 receipt 无法进入新 run 的 G0 认证。

## 6. 新 Run

新 run 名称：`v3_pilot42_reaudit_grok01`。

旧 run `v3_pilot42_reaudit_ai01` 及更早 run 全部只读。不得覆盖旧 run，不得把 DeepSeek 的容量失败记录导入新 run。

新 run 必须复用同一 split lock 和相同的输入数据。重新生成 E0 与审核队列后，逐项比较：

- D/N/H 的 ordered `row_key`；
- `double_review_groups`；
- `row_groups.json` 和 `row_index.json`；
- Gemini 全量队列内容；
- Grok 双评队列应与旧 run 的 DeepSeek 双评队列内容一致（只改文件名和 reviewer 元数据，不改变队列行）。

任何样本、来源组、顺序或可见文本变化都必须 HOLD，不能为了迁移模型而重新抽样。

## 7. 完整测试与停止点

必须运行：

``` bash
python -m pytest -q -m 'not gpu and not external'
python -m pytest -q -m gpu
python -m compileall -q src/gmem scripts
git diff --check
```

新增测试至少覆盖：

- Gemini 全量覆盖、Grok 锁定子集覆盖、ChatGPT 仲裁覆盖。
- Grok reviewer ID、role、round、model_version 错误拒绝。
- prompt SHA、queue SHA、packet SHA 错误拒绝。
- `row_groups` / `row_index` 顺序、对象、SHA 和可信 E0 views 交叉校验。
- 缺失行保持 PENDING；UNCLEAR/CONFLICT 不转换为 NO。
- A/B 匿名，不泄露 `gemini_web`、`grok_cursor_ask` 或模型版本。
- Gemini–Grok agreement、kappa 和 group-clustered agreement 计算正确。
- 旧 DeepSeek 协议和旧 receipt 无法通过新 G0。
- G0 数量阈值与证据标准完全不变。

完成后在新 run 执行 doctor、E0 audit、review export、只读 preflight 和 G0 decide。没有真实模型结果时 G0 必须 HOLD，certified 必须为 0。

**本任务停止条件：** 六个 D/N/H 队列重新导出，完整性和容量报告完成，所有测试通过，新 run 的 G0 正确保持 HOLD。不得启动正式 Smoke、E2F、E2V、批次 C 或训练。

## 8. 明确禁止

- 不得修改研究文档、AI Review Protocol 或 reviewer prompts；这些文件由研究者手动放入工作区。
- 不得修改、迁移、重命名或讨论现有 `private_reviews` 路径和目录策略。
- 不得修改原始数据、gold、split lock、样本、20% 双评集合、证据标准或任何 G0/G1/G2/G3/G4 阈值。
- 不得提交或推送 GitHub，除非研究者另行明确授权。
- 不得启动正式 Smoke、E2F、E2V 或正式训练。