# G0 证据审核协议：Gemini + DeepSeek + ChatGPT v1

版本：gmem-ai-web-ensemble-v1  
生效日期：2026-12-21  
性质：AI 模型联合审核，不是人工审核。

本协议取代旧“人工主审 / 第二人复核 / 第三人仲裁”安排。不改变数据划分、证据标准、YES/NO/UNCLEAR/CONFLICT 定义、20% 来源组双评比例、G0 数量阈值、G1 条件或实验参数。

## 1. 适用范围与实施状态

| 审核任务 | 三模型角色 | 本 v1 状态 |
|---|---|---|
| G0 dev evidence S（D/N/H 中 KEEP/ADD/REMOVE/NO_CHANGE） | Gemini 全量主审；DeepSeek 锁定 20% 来源组双评；ChatGPT 对双评子集逐行复核并最终仲裁 | 本轮唯一代码实现范围 |
| label="null" 特殊标签复核 | 同一角色原则，但须专用标签 schema/prompt | PENDING |
| validation D/N/H/C/R/B2 evidence S | 同一角色原则，但须专用封存与解封 schema | PENDING |
| 语义匹配（MATCH 等） | Gemini 全量；DeepSeek 20% 来源组；ChatGPT 仲裁双评子集 | PENDING |
| E4 QA yes/no 裁判 | Gemini 全量；DeepSeek 20% 来源组；ChatGPT 仲裁双评子集 | PENDING |

G0 evidence S 导入完成不代表 label-null、validation、语义或 QA 审核完成。不得把本 evidence schema 用于其他任务。后续任务必须先定义自己的输入字段、标签空间、证据引用、row_key、prompt 哈希和导入校验。

## 2. 固定审核角色

| 模型 | reviewer ID | reviewer_role | 覆盖范围 |
|---|---|---|---|
| Gemini 网页版 | gemini_web | primary | 每个视图队列全部 row_key |
| DeepSeek 网页版 | deepseek_web | secondary | 锁定 20% 来源组内全部 row_key |
| ChatGPT 网页版 | chatgpt_web | adjudicator | 同一双评子集全部 row_key |

这些 ID 是协议角色标识，不是账号身份认证。记录网页端实际显示的模型标签/版本和真实提交时间。若网页端未公开内部版本，记录实际 UI 标签并注明“内部版本不可见”，不得猜测版本号。

## 3. 独立性与顺序

1. Gemini 只看当前单一视图的完整队列，不得看到 DeepSeek 或 ChatGPT 输出。
2. DeepSeek 只看当前单一视图的锁定双评子集，不得看到 Gemini 输出。
3. 两份结果完整后，工具生成匿名 candidate_A / candidate_B 的 ChatGPT packet，不含模型身份、reviewer ID、角色、模型版本或提交时间。
4. ChatGPT 必须逐行重新阅读原始证据。A/B 一致也必须复核；不得只复制一致意见或按多数票决定。
5. 分歧时说明分歧点、支持路径、主体/时间/作用域/依赖问题和最终理由。证据不足用 UNCLEAR；明确矛盾用 CONFLICT。
6. ChatGPT 是知晓 A/B 的仲裁者，不是第三个独立盲评者，不计入 Gemini/DeepSeek 独立一致性。
7. D、N、H 分别导出、分别使用独立网页会话。N 队列不得包含 H 或 D 内容；同一 reviewer 会话不得同时看到同一来源的 N/H/D。不得用 H 补证 N。

## 4. 批次和来源组锁定

- fit 按 sha256("fit-review|" + group_key) 排序，先导 60 组；后续每批 60 组。inner_dev 按当前预注册规则全量导出。
- 每个逻辑批次拆为 D/N/H 三个视图子批次；三个子批次复用同一双评来源组锁。
- 对逻辑批次唯一 group_key 按 sha256("double|" + group_key) 升序，取前 ceil(0.20 × 来源组数)。20% 是来源组比例，不是动作行比例。
- 锁定组在 D/N/H 子批次中出现的全部动作行都进入 DeepSeek/ChatGPT 子集；没有动作的视图不得伪造行。
- 仅 I=1 的自然可装入视图进入队列；I=0、I 未知和未入预登记批次的来源不补抽。

## 5. 文件与输入

每个视图子批次 outbox 包含 queue.jsonl、gemini_queue.jsonl、deepseek_queue.jsonl、manifest.json、row_groups.json 和 README.txt。

inbox 文件：

| 文件 | 生成者 | 覆盖范围 |
|---|---|---|
| gemini.jsonl | Gemini | 全部 row_key |
| deepseek.jsonl | DeepSeek | 锁定双评来源组的全部 row_key |
| chatgpt_packet.jsonl | 工具 | 两份独立输出完整后自动生成 |
| chatgpt.jsonl | ChatGPT | packet 全部 row_key |

每条队列记录至少含 row_key、task、view、action_id、item、visible_text、visible_hash、round。row_key 沿用现有确定性公式：sha256(canonical_json([uid, visible_hash, kind, action_id, round]))；本轮不得更换已有 row_key 语义。item 是 [value,label,time_scope] 三字段数组，NO_CHANGE 为 null。

visible_text 中旧项必须逐项显示 O:000000、O:000001 等；对话保留真实 D/H/N ref、role 和原文。O 引用只用 ref；对话引用使用 ref、begin、end，begin 为 0-based，end-exclusive Unicode 字符偏移。只允许引用当前视图实际显示的 ref 和文本。

reviewer-facing 队列不需要暴露 group_key。row_key、visible_hash 等标识符不是证据。不得提供隐藏输入、validation gold、模型预测、分数、自动匹配结论、gold 内部 reasoning 或其他视图内容。

输出达到长度上限时允许按 manifest 顺序分段，操作者原样拼接 JSONL；不得重排或省略。导入器验证最终 row_key 完整且无重复。

## 6. 决策标准

| decision | 含义 | reason |
|---|---|---|
| YES | 当前视图足以支持主体、事实、极性、值、时间和作用域 | direct/contextual/history_recovery/no_change |
| NO | 当前视图缺少作出 YES 所必需的信息，不表示事实在现实中为假 | missing_ref/missing_change/missing_scope/missing_time/other |
| UNCLEAR | 多解、歧义或无法可靠判断 | ambiguous/insufficient_context/uncertain_scope/uncertain_time/uncertain_reference/reannotation |
| CONFLICT | 待核查动作与可见证据明确矛盾或有标注问题 | explicit_contradiction/annotation_conflict |

- KEEP:i：必须引用 O 中对应旧项，并检查当前视图没有否定、替换或改变范围。
- REMOVE:i：必须引用 O 中旧项及当前视图中的否定、替换、撤回或过期证据。旧项本身不能证明变化；gold 不再列出不等于有删除证据。
- ADD:i：必须支持完整三字段。T1/D 必须有 D 证据；T2/N 必须有 N 证据；T2/H 可由 N 支持，或在纯历史恢复且无新事件时由 H 支持并标 history_recovery。N 不得引用 H。
- value 有依据但 label/time_scope 不受支持时不能 YES。time_scope=null 表示未知，不得补成长短期。
- NO_CHANGE 必须检查完整视图确无可写事实；允许 YES、reason=no_change、support_paths=[]。
- 纯三字段重标而无事实撤回证据，使用 UNCLEAR/reannotation。
- 语义等价允许 YES，但主体、事实、极性、时间、范围和单位必须一致。
- support_paths 外层 OR、内层 AND。O 引用不带 begin/end；D/H/N 片段必须有合法 begin/end。YES 除 NO_CHANGE 外必须有完整路径。
- scope 只用 personal/project/unknown；dependency 只用 linked/independent_same_subject/unrelated/unknown。time_scope 仍由 item 第三字段表达。

## 7. 输出字段

Gemini/DeepSeek：

~~~json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"gemini_web 或 deepseek_web","reviewer_role":"primary 或 secondary","model_version":"OPERATOR_FILL_FROM_WEB_UI","prompt_sha256":"复制 manifest.prompt_sha256 对应值","queue_sha256":"复制 manifest.reviewer_queue_sha256 对应值","round":1,"submitted_at":"OPERATOR_FILL_ISO8601_UTC"}
~~~

ChatGPT：

~~~json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"chatgpt_web","reviewer_role":"adjudicator","model_version":"OPERATOR_FILL_FROM_WEB_UI","prompt_sha256":"复制 manifest.prompt_sha256.chatgpt_web","queue_sha256":"复制 manifest.reviewer_queue_sha256.chatgpt_web","packet_sha256":"复制工具生成的 chatgpt_packet_sha256","round":2,"submitted_at":"OPERATOR_FILL_ISO8601_UTC","adjudication_note":"说明原始证据复核、A/B 路径检查、分歧或一致性检查及最终裁决依据"}
~~~

model_version 和 submitted_at 必须由操作者按实际 UI 标签和真实提交时间填写。未替换的占位符必须被拒绝。prompt/queue/packet SHA 从 manifest/packet metadata 逐字复制。不要使用 signature 字段；SHA256 仅用于内容完整性，不是身份签名。

## 8. 导入与最终入账

1. Gemini 覆盖当前视图全部 row_key；DeepSeek 覆盖锁定子集全部 row_key。
2. 两份结果完整后生成匿名 ChatGPT packet。
3. ChatGPT 覆盖 packet 全部 row_key；A/B 一致也必须 adjudication_note。
4. 最终 accepted：非双评行采用 Gemini；双评行采用 ChatGPT 最终裁决；DeepSeek 结果保留用于一致性分析。
5. 缺失/重复/额外 row_key、身份/角色/轮次错误、占位版本、错误时间、prompt/queue/packet SHA 不符均拒绝导入或保持 PENDING。
6. UNCLEAR、CONFLICT 和缺失行不得转换为 NO。

## 9. 统计与解释

- Gemini/DeepSeek 仅在双评子集计算混淆矩阵、原始一致率、分歧数和 Cohen's κ。
- κ 只称“Gemini–DeepSeek 模型间一致性 κ”，不得称为人类评审信度。动作行嵌套于来源组，区间估计按来源组聚类。
- ChatGPT 仲裁覆盖率、改判数和最终标签单独报告；ChatGPT 看过 A/B，不计入三模型独立一致率。
- G0 certified 仍按独立来源组计数，不按动作行计数。一个视图所有必要动作最终均 YES 且 I=1、F=1 才能计入。
- 报告须如实说明模型版本、提示词、队列、模型间依赖与仲裁程序。

## 10. 禁止事项

不得让 Gemini/DeepSeek 互看；不得混合 D/N/H；不得把动作行当来源组；不得把 L 命中升级为 S=YES；不得把 UNCLEAR/CONFLICT/缺失转成 NO；不得让 ChatGPT 只按投票；不得改 gold、标准、样本锁、门槛或实验参数；不得把模型结果称为人工签名或人类认证。

## 11. 当前停止点

本 v1 只覆盖 G0 dev evidence S。新 run 完成 E0 和审核导出后，模型结果尚未导入时 G0 必须 HOLD。不得启动正式 Smoke、E2F、E2V 或训练。label-null、validation 语义和 QA 继续 PENDING，直到专用 schema、prompt、导入校验和门禁另行实现。
