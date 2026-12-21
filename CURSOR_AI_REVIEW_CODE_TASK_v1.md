# Cursor 执行任务：实现 Gemini + DeepSeek + ChatGPT G0 联合审核（仅代码）

## 0. 任务边界

- 仓库：moilxyyyyy/AM
- 工作分支：ai-review-ensemble-v1
- 代码基线：1b80571cae24ac2fa2d80d3a3411d14a8614d2f2
- 当前分支已有文档专用提交：2e20bebda1caeae603e6a15efa02f9bbb0f406b1；从当前分支 HEAD 开始实现，不得 reset 到代码基线或覆盖已定稿文档。
- 新 run：v3_pilot42_reaudit_ai01

**Cursor 只负责代码、配置、测试和运行。所有研究文档、审核协议和三个 reviewer prompt 已由研究者定稿。严禁修改、重写、润色或自动格式化任何 Markdown 文档。**

必须先阅读 CURSOR_TASK_DLM_Generative_Memory_v3.2.md、DLM_Generative_Memory_Research_Plan_v3.2.md、gmem_research/document/AI_REVIEW_PROTOCOL_GEMINI_DEEPSEEK_CHATGPT_v1.md 和三份 reviewer prompt。

不要执行或修改 cursor_v3_repair_instructions.md；它是此前独立工程任务，不属于本次审核改造。不要更改当前 private_reviews 配置路径、权限或目录策略。

## 1. 不可改变的研究约束

1. 不改变原始数据、gold、证据标准、I/L/S/F 定义、来源组锁、20% 双评比例、G0 数量阈值、G1/G2/G3/G4 门槛或实验参数。
2. 不覆盖旧 run：v3_pilot42、v3_pilot42_reaudit、v3_pilot42_reaudit_private01。
3. 不得将 AI 模型审核描述为人工审核、人工签名或人类认证。
4. 不得把 UNCLEAR、CONFLICT、缺失行、导入错误转换成 NO。
5. 不得启动正式 Smoke、E2F、E2V、E3/E4 或任何正式训练。
6. 不得提交或推送 GitHub。完成后停在工作区 diff 和验收报告。

## 2. 代码范围

主要文件：
- src/gmem/experiment/review.py
- src/gmem/report/decision_v3.py
- src/gmem/cli_v3.py
- src/gmem/experiment/e0_v3.py
- configs/v3/base.yaml
- tests/test_v3_review.py
- tests/test_v3_decision.py

允许新增 Python 模块和测试。不得编辑任何研究 Markdown 或 reviewer prompt。

## 3. 必须实现的 G0 evidence S 工作流

### 3.1 逻辑批次与视图隔离

- 逻辑批次仍为 fit-pilot-60、后续 fit 60 组批次和 inner-dev。
- 每个逻辑批次拆成 D、N、H 三个独立视图子批次；每个子批次有独立 batch_id、manifest、queue、inbox 和 receipt。
- 对每个逻辑批次的唯一 group_key 集合，按 sha256("double|" + group_key) 排序，取前 ceil(0.20 × 来源组数) 个来源组。这个双评来源组集合只计算一次，并在同一逻辑批次 D/N/H 子批次间复用。
- Gemini 接收每个视图子批次全部动作行。
- DeepSeek 只接收锁定 20% 来源组的全部动作行。
- ChatGPT 对同一双评子集全部行仲裁。
- D/N/H 必须分文件、分网页会话。N 队列不能包含 H 或 D 文本；任何单一 reviewer 会话不得同时收到同一来源其他视图。
- 不能因拆分视图重新抽取不同的双评来源组；不能按动作行抽 20%。

### 3.2 队列结构

每个视图子批次 outbox：
- queue.jsonl：当前视图完整队列。
- gemini_queue.jsonl：全部行。
- deepseek_queue.jsonl：锁定双评来源组的行。
- manifest.json：协议、logical_batch_id、batch_id、view、split、ordered_row_keys、n_rows、n_groups、double_review_groups、prompt_sha256、reviewer_queue_sha256、content_sha256。
- row_groups.json：仅程序侧 row_key -> group_key 映射。

每条 reviewer-facing queue row 至少包含 row_key、task（T1/T2）、view（D/N/H）、action_id、item（三字段数组或 null）、visible_text、visible_hash、round。reviewer-facing 文件不需要 group_key。

### 3.3 visible_text 必须可引用

修改 _visible_blocks，使旧项逐项显示稳定 ref，例如 O:000000、O:000001；对话块保留真实 D/H/N ref、role 和原文。O ref 代表完整旧项，不带 begin/end；对话 ref 的 begin/end 是从 0 开始、end-exclusive 的 Unicode 字符偏移。

不得把 O 整体压成无索引 JSON 数组，否则 reviewer 无法生成可校验的 O support_path。

### 3.4 Prompt 与哈希

从 gmem_research/review_prompts 读取三份已定稿 prompt，按原始文件字节计算 SHA256：
- gemini_primary.md
- deepseek_secondary.md
- chatgpt_adjudication.md

manifest.prompt_sha256 固定记录三者。导出后 prompt 文件发生变化时，旧批次拒绝导入，必须重新导出。

reviewer_queue_sha256：
- gemini_web：gemini_queue.jsonl SHA
- deepseek_web：deepseek_queue.jsonl SHA
- chatgpt_web：原始完整 queue.jsonl SHA

ChatGPT packet 另计算 chatgpt_packet_sha256。ChatGPT 输出必须同时带 queue_sha256 和 packet_sha256。

### 3.5 导入顺序与覆盖要求

每个视图子批次 inbox：
1. gemini.jsonl：覆盖 Gemini queue 全部 row_key。
2. deepseek.jsonl：覆盖 DeepSeek queue 全部 row_key。
3. 两份完整且校验通过后，程序自动生成匿名 chatgpt_packet.jsonl。
4. chatgpt.jsonl：覆盖 packet 全部 row_key。

ChatGPT packet 每行包含原始队列字段、candidate_A、candidate_B。候选包括 decision、reason、support_paths、scope、dependency；不得包含 reviewer ID、role、模型版本、提交时间或能推断来源模型的字段。A/B 顺序按 row_key 确定性打乱。

ChatGPT 必须对双评子集每行给最终 decision，即使 A/B 一致也必须输出。最终 accepted：非双评行采用 Gemini；双评行采用 ChatGPT；DeepSeek 结果保留在 row_audit 中用于一致性分析，不直接覆盖最终裁决。

### 3.6 严格导入验证

拒绝或保持 PENDING：
- reviewer ID、reviewer_role、round 不匹配；
- model_version 缺失或仍是 OPERATOR_FILL 占位；
- submitted_at 不是带时区的 ISO-8601；
- prompt SHA、reviewer queue SHA 或 ChatGPT packet SHA 不匹配；
- row_key 未知、重复、缺失或额外；
- support_paths ref 不存在或 begin/end 越界；
- YES（NO_CHANGE 除外）没有有效支持路径；
- ChatGPT 缺少 adjudication_note。

固定 reviewer 映射：
- gemini_web / primary / round=1
- deepseek_web / secondary / round=1
- chatgpt_web / adjudicator / round=2

不要使用 signature 字段，不要把哈希称为身份签名。模型版本由操作者从网页端实际显示值填写；网页端未公开内部版本时允许记录实际 UI 标签并注明版本不可见，不得猜测。提交时间由操作者填写真实 UTC 时间。

### 3.7 决策与证据校验

保持 YES/NO/UNCLEAR/CONFLICT 定义和 KEEP/ADD/REMOVE/NO_CHANGE 规则不变。reason 按协议限定：
- YES：direct、contextual、history_recovery、no_change
- NO：missing_ref、missing_change、missing_scope、missing_time、other
- UNCLEAR：ambiguous、insufficient_context、uncertain_scope、uncertain_time、uncertain_reference、reannotation
- CONFLICT：explicit_contradiction、annotation_conflict

support_paths 外层 OR、内层 AND。O ref 只允许 ref；D/H/N 片段必须有合法 begin/end。NO_CHANGE 可允许 YES 且空 support_paths，但必须核验完整视图。

### 3.8 Receipt 与统计

Receipt/ledger 至少记录 review_protocol=gmem-ai-web-ensemble-v1、review_mode=ai_web_ensemble、reviewer_counts、required_reviewer_counts、model_versions、prompt/queue/packet SHA、三份提交文件 SHA、Gemini/DeepSeek 双评一致/分歧数、ChatGPT 仲裁覆盖/改判数、final decision counts、signed_by_agent=false、human_signed=false。

统计同时记录 action-row 数和 unique source-group 数。Cohen's κ 只作为 Gemini–DeepSeek 模型间一致性 κ；不得称为人类评审信度。对同组多动作的区间估计按来源组聚类。ChatGPT 见过 A/B，不计入独立一致性。

## 4. G0 门禁

修改 decision_v3.py，使 G0：
1. 只接受 gmem-ai-web-ensemble-v1。
2. 每个应计入的 D/N/H 视图动作必须有完整最终 accepted 结果。
3. 所有 receipt 与 ledger 必须完整、哈希匹配，reviewer_counts 等于 required_reviewer_counts。
4. 旧协议 receipt、缺失文件、PENDING、错误协议或哈希不匹配均不得通过。
5. certified 仍按独立来源组计数，规则和阈值逐字保持不变。
6. label-null、validation 语义、E4 QA 不得由本 importer 计为已完成。

未完成审核不是 NO。不能只凭 receipt.status=IMPORTED 放行，必须核验 ledger、manifest 和覆盖范围。

## 5. E0 与配置

- E0 audit 将 review_status 标为 G0 AI 模型审核 PENDING。
- label_null_review.json 的记录数和 SHA 保持原样，状态明确为 PENDING；不得使用 label_suggestion 自动补标签。
- base.yaml 增加 review protocol 与 reviewer roles 配置；不启用模型 API 调用，网页端由研究者手动提交。
- 不更改当前 private_reviews 路径、权限或目录策略。

## 6. 测试

至少覆盖：
- Gemini 全量覆盖；DeepSeek 锁定来源组覆盖；
- D/N/H 视图互相隔离，同一逻辑批次复用相同 double_review_groups；
- ChatGPT packet A/B 匿名且确定性；一致和分歧行都必须输出；
- 错误 reviewer ID/role/round、模型版本占位、无时区时间拒绝；
- 错误 prompt/queue/packet SHA 拒绝；
- row_key 缺失、重复、额外拒绝；
- 不合法 support ref/offset 拒绝；
- 缺失任一模型结果保持 PENDING；
- UNCLEAR/CONFLICT 不被转换为 NO；
- 旧协议 receipt 不能通过 G0；
- G0 阈值与基线完全一致；
- label-null 保持 PENDING。

## 7. 运行与停止点

运行：
~~~bash
python -m pytest -q -m 'not gpu and not external'
python -m pytest -q -m gpu
python -m compileall -q src/gmem scripts
git diff --check
~~~

GPU 测试若环境无 GPU，记录实际不可用原因，不得伪报通过。

测试通过后创建全新 run v3_pilot42_reaudit_ai01。运行 doctor、E0 audit、review export、G0 decide。确认 E0 工件和 SHA 完整；fit-pilot-60 与 inner-dev 均按 D/N/H 分别导出；每个逻辑批次的 20% 来源组锁在三个视图间一致；模型 ZIP 仅含各自队列、manifest 和 prompt；ChatGPT packet 等前两模型导入后再生成；无模型结果导入时 G0 保持 HOLD。

最终报告列出代码修改文件、测试真实输出、新 run 路径、各视图行数/来源组数/双评组数、ZIP 路径、G0 状态、label-null 状态和未完成事项。

**停止条件：代码、测试和新 run 导出全部完成，G0 因尚未导入真实模型结果而保持 HOLD。**
