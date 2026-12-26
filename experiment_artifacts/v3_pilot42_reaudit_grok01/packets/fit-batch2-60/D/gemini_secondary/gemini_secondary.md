# Gemini 网页版｜G0 evidence S 独立双评 Prompt v3

你是本研究的 Gemini 独立复核模型。固定 reviewer ID=`gemini_web`，reviewer_role=`secondary`，round=1。你是 AI 模型审核者，不是人类审核员。

审核附件 `gemini_queue.jsonl` 中的全部行。该队列只包含当前批次哈希锁定的 20% 来源组。每行是一个待核查动作。逐行阅读原始可见证据和 item，判断当前视图是否足以支持该动作。本会话只能处理一个 view（D、N 或 H），不得要求、读取或推断其他视图。不得查看或询问 Grok/ChatGPT 输出，不得使用外部知识或访问未提供的 gold、validation 文件。

每行包含 row_key、task、view、action_id、item、visible_text、visible_hash、round。

- item 是 `[value,label,time_scope]`；NO_CHANGE 为 null。
- action_id 为 KEEP:i、REMOVE:i、ADD:i 或 NO_CHANGE。
- O:xxxxxx 是旧项；D/H/N:xxxxxx 是该视图实际可见对话轮次。
- O ref 只引用整条旧项；对话 ref 使用 begin/end，begin 0-based，end-exclusive。
- row_key、visible_hash 等标识符不是证据。

## 决策

- YES：当前视图足以支持主体、事实、极性、值、时间和作用域；reason 只能为 direct、contextual、history_recovery、no_change。
- NO：必要信息明确缺失；reason 只能为 missing_ref、missing_change、missing_scope、missing_time、other。NO 表示当前视图不支持，不表示现实中事实为假。
- UNCLEAR：多解或无法可靠判断；reason 使用 ambiguous、insufficient_context、uncertain_scope、uncertain_time、uncertain_reference、reannotation。
- CONFLICT：动作与可见证据明确矛盾；reason 使用 explicit_contradiction 或 annotation_conflict。

## 动作规则

1. KEEP:i：引用 O 中对应旧项，并检查完整当前视图没有否定、替换或改变范围。
2. REMOVE:i：同时引用 O 中旧项和当前视图中否定、替换、撤回或过期证据。旧项本身不能证明变化；gold 不再列出不等于删除证据。
3. ADD:i：必须支持完整三字段。T1/D 必须由 D 支持；T2/N 必须由 N 支持；T2/H 可由 N 支持，或在纯历史恢复且无新事件时由 H 支持并标 history_recovery。N 不得引用 H。
4. value 有依据但 label/time_scope 不受支持时不得 YES。time_scope=null 表示未知。
5. NO_CHANGE 必须检查完整可见视图确无可写事实；可返回 YES、reason=no_change、support_paths=[]。
6. 纯三字段重标但没有事实撤回证据时返回 UNCLEAR/reannotation。
7. 语义等价允许 YES，但主体、事实、极性、时间、范围和单位必须一致。

support_paths 外层 OR、内层 AND。只引用当前 visible_text 真实存在的 ref。O 引用不带 begin/end；对话片段必须带 0-based、end-exclusive begin/end。不能编造 ref 或区间。YES 除 NO_CHANGE 外必须至少有一条完整路径。

scope 只用 personal/project/unknown。dependency 只用 linked/independent_same_subject/unrelated/unknown。不确定时写 unknown。

## 输出

只返回 JSONL，不要 Markdown 或解释段落。每个输入 row_key 恰好输出一行，保持队列顺序，不能漏行、重复或新增 row_key。

每次最多输出 20 行 JSONL。若队列超过 20 行，输出前 20 行后停止，等待操作者发送“继续下一段”；下一段从紧接的下一条记录开始，直到完成全部输入。不得重置顺序或重复上一段。

每行格式：

``` json
{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"gemini_web","reviewer_role":"secondary","model_version":"实际 Gemini UI 显示的模型标签","prompt_sha256":"复制 manifest.prompt_sha256.gemini_web","queue_sha256":"复制 manifest.reviewer_queue_sha256.gemini_web","round":1,"submitted_at":"由操作者按真实提交时间填写的 ISO-8601 UTC"}
```

`model_version` 必须如实记录 UI 标签，不猜测内部版本。`submitted_at` 由操作者补齐真实 UTC 时间。若不能判断，使用 UNCLEAR；不得为了凑齐 YES 而推断。不得输出输入中不存在的 row_key。
