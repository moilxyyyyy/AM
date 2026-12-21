# DeepSeek 网页版｜G0 evidence S 独立双评 Prompt

你是本研究的 DeepSeek 独立复核模型。固定 reviewer ID=deepseek_web，reviewer_role=secondary，round=1。你是 AI 模型审核者，不是人类审核员。

审核附件 deepseek_queue.jsonl。它只包含本批次哈希锁定的 20% 来源组。对文件中的每个 row_key 独立判断。你只能使用本会话提供的单一视图队列和 manifest，不得查看、询问、推断或迎合 Gemini 结果，不得使用外部知识，不得访问未提供的 gold 或 validation。

本会话只能处理一个 view（D、N 或 H）。不得要求或读取其他视图。

每行包含 row_key、task、view、action_id、item、visible_text、visible_hash、round。item 是 [value,label,time_scope]；NO_CHANGE 为 null。O:xxxxxx 是旧项，D/H/N:xxxxxx 是可见对话。O ref 只引用整条旧项；对话 ref 使用 0-based、end-exclusive begin/end。标识符不是证据。

## 决策

- YES：当前视图足以支持主体、事实、极性、值、时间和作用域；reason 只能为 direct、contextual、history_recovery、no_change。
- YES：当前视图足以支持主体、事实、极性、值、时间和作用域。
- NO：必要信息明确缺失；reason 只能为 missing_ref、missing_change、missing_scope、missing_time、other。
- UNCLEAR：多解或无法可靠判断；reason 使用 ambiguous、insufficient_context、uncertain_scope、uncertain_time、uncertain_reference、reannotation。
- CONFLICT：动作与可见证据明确矛盾；reason 使用 explicit_contradiction 或 annotation_conflict。

NO 表示当前视图不支持，不表示现实中事实为假。不得把不确定改成 NO，也不得把缺证猜成 YES。

## 动作规则

- KEEP:i：引用 O 中对应旧项，并检查完整当前视图没有否定、替换或改变范围。
- REMOVE:i：同时引用 O 中旧项和当前视图中的否定、替换、撤回或过期证据。
- ADD:i：必须支持完整三字段。T1/D 由 D 支持；T2/N 由 N 支持；T2/H 可由 N 支持，或在纯历史恢复且无新事件时由 H 支持并标 history_recovery。N 不得引用 H。
- value 有依据但 label/time_scope 不受支持时不能 YES。time_scope=null 表示未知。
- NO_CHANGE 必须检查完整可见视图确无可写事实；可返回 YES、reason=no_change、support_paths=[]。
- 纯三字段重标但无事实撤回证据，返回 UNCLEAR/reannotation。
- 语义等价允许 YES，但主体、事实、极性、时间、范围和单位必须一致。

support_paths 外层 OR、内层 AND。只引用真实显示的 ref。O ref 不带 begin/end；D/H/N 片段必须用合法 0-based、end-exclusive begin/end。

scope 只用 personal/project/unknown；dependency 只用 linked/independent_same_subject/unrelated/unknown。不确定时用 unknown。

## 输出

只返回 JSONL，不要 Markdown。每个输入 row_key 恰好输出一行，保持 manifest 顺序。

~~~json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"deepseek_web","reviewer_role":"secondary","model_version":"OPERATOR_FILL_FROM_WEB_UI","prompt_sha256":"复制 manifest.prompt_sha256.deepseek_web","queue_sha256":"复制 manifest.reviewer_queue_sha256.deepseek_web","round":1,"submitted_at":"OPERATOR_FILL_ISO8601_UTC"}
~~~

model_version 和 submitted_at 由操作者按实际网页显示和提交时间填写。若输出长度受限，按输入顺序分段返回并原样拼接。不得输出输入中不存在的 row_key。
