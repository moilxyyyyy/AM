# DLM as Generative Memory｜研究计划 v3.3（审核制度修订）

版本日期：2026-12-22  
代码基线：`moilxyyyyy/AM`，分支 `ai-review-ensemble-v1`，基线提交 `71309e2e6172c335c6676033629a3fd2f17d723e`。  
继承关系：本文件只修订 v3.2 中的审核制度、审核执行状态及相关依赖；**v3.2 中未被本文件明确修改的研究问题、实验设计、数据划分、指标、门槛和停止规则全部原样继承**。本文件不得被解释为重新设计核心实验。

## Changelog

- v3.3：将 G0 evidence S 的第二审核模型由 DeepSeek 网页版更换为 **Grok 4.7（Cursor Ask，500K Long Context）**。
- 新审核协议标识为 `gmem-ai-gemini-grok-chatgpt-v2`，第二审核者 ID 为 `grok_cursor_ask`。
- 保持 Gemini 全量主审、20% 来源组独立双评、ChatGPT 对双评子集逐行复核并最终仲裁。
- 不改变证据判断标准、YES/NO/UNCLEAR/CONFLICT 定义、D/N/H 隔离、来源组锁定算法、20% 比例、G0/G1/G2/G3/G4 数值门槛及实验参数。
- 旧 DeepSeek 协议与旧 run 仅作历史记录，不与新协议混用。

## 1. 本次变更的边界

本次变更只解决第二审核模型的实际文件读取能力问题，不改变研究的科学问题。

| 项目         | v3.3 决定                                                                                  |
|--------------|--------------------------------------------------------------------------------------------|
| 主审核模型   | Gemini 网页版，全部审核记录                                                                |
| 独立复核模型 | Grok 4.7，通过 Cursor 独立 Chat、Ask 模式执行，审核锁定的 20% 来源组                       |
| 仲裁模型     | ChatGPT 网页版，对同一双评子集逐条复核并最终裁决                                           |
| G0 审核对象  | 仅 dev evidence S：D/N/H 视图中的 KEEP、ADD、REMOVE、NO_CHANGE                             |
| 未实现任务   | label-null、validation 语义审核、E4 QA 仍须专用 schema、Prompt、导入器和门禁，继续 PENDING |

这是一套 **AI 多模型联合审核**，不是人工审核，也不能将三模型结果解释为三名独立人类审核者的意见。ChatGPT 看过匿名 A/B 后执行仲裁，不计入 Gemini 与 Grok 的独立一致性。

## 2. Grok 容量测试证据与边界

### 2.1 已完成的测试

Grok 4.7 在独立 Cursor Chat 中使用 Ask 模式和 500K Long Context，读取原 DeepSeek 最大字节队列：

`fit-pilot-60-H/deepseek_queue.jsonl`

- 文件大小：635,813 bytes。
- 预期记录：40。
- Grok 返回：40/40。
- 格式错误：0；重复 `row_key`：0。
- 必需字段完整：40/40；`visible_text` 非空：40/40。
- 首条、末条完整；无读取截断。
- 主 Cursor 对 Grok 返回的 40 条 `row_audit` 与原始 JSONL 逐行比对：`line_no`、`row_key`、`action_id`、`visible_hash` 完全匹配 40/40，不匹配 0。
- 原始文件 SHA256：`15ae3ed482361c5db11b24dab397f5790490123abc5acf680ad791e44fdb617f`，与旧 manifest 中该队列的 SHA256 一致。

**结论：Grok 4.7 对最大字节量的第二审核队列，文件读取与逐行覆盖核验 PASS。**

### 2.2 不应过度解释

这项测试只证明文件读取、JSONL 解析和行覆盖能力，不证明 Grok 的证据判断质量，也不代表正式审核已完成。40 条 `row_audit` 是读取核验，不是正式 YES/NO/UNCLEAR/CONFLICT 结果。

DeepSeek 网页版对同一队列只解析 11/40 行，存在 1 条畸形行并发生截断，因此不再作为本轮第二审核者。

Gemini 对 `inner-dev-H` 的 266 行队列报告完整读取（4,454,793 bytes），但该结果没有像 Grok 一样做逐行 `row_audit` 的本地独立比对；应记录为网页端自报的容量测试结果，不夸大为独立逐行验证。

Grok 已验证的是最大字节量队列（40 行），不是最大行数队列（60 行）。因此正式 Grok Prompt 规定分段输出，每段 10 条；导入前必须完整覆盖 manifest 中的全部 `row_key`。不能因容量测试通过而取消完整性校验。

## 3. 固定审核角色与协议

协议 ID：`gmem-ai-gemini-grok-chatgpt-v2`

| 角色       | reviewer ID       | 平台与执行方式                                                            | 覆盖范围                              |
|------------|-------------------|---------------------------------------------------------------------------|---------------------------------------|
| 主审核者   | `gemini_web`      | Gemini 网页版，用户手动上传审核文件                                       | 当前视图全部 `row_key`                |
| 独立复核者 | `grok_cursor_ask` | Cursor 独立 Chat，Ask 模式，Grok 4.7，500K Long Context；用户手动附加文件 | 哈希锁定的 20% 来源组内全部 `row_key` |
| 仲裁者     | `chatgpt_web`     | ChatGPT 网页版，用户手动上传匿名 packet                                   | 双评子集全部 `row_key`                |

`grok_cursor_ask` 的平台、模式、模型标签和上下文设置记录在 manifest 的 `reviewer_execution` 元数据中。JSONL 的 `model_version` 必须记录界面实际显示的模型标签（本轮预期为 `Grok 4.7`）。这些字段和 SHA256 只能记录执行信息及内容完整性，不能密码学认证网页或 Cursor 中实际运行的模型身份。

## 4. 审核顺序与独立性

1.  Gemini 仅查看当前单一视图的全量队列，不得查看 Grok 或 ChatGPT 输出。
2.  Grok 仅查看当前单一视图的锁定 20% 子集，不得查看 Gemini 输出。必须使用独立 Cursor Chat，不使用主 Cursor 工程对话，不检索工作区其他文件。
3.  Gemini 与 Grok 的结果均完整导入后，工具才生成匿名 `chatgpt_packet.jsonl`。
4.  ChatGPT 必须逐行重新阅读原始可见证据；A/B 一致也必须独立复核，不能简单多数投票。
5.  ChatGPT 的最终决定用于双评子集入账；非双评行采用 Gemini 决定。Grok 结果保留用于模型间一致性分析。
6.  D、N、H 分别导出并使用独立会话。N 不得借用 H 或 D 的证据；同一审核会话不得同时查看同一来源的多个视图。
7.  所有模型均可返回 UNCLEAR 或 CONFLICT。缺失、截断或无法判断不得自动转换为 NO。

## 5. 样本锁与研究门槛

- fit 先导 60 个来源组及后续每批 60 个来源组的选择规则不变。
- 每个逻辑批次的双评集合仍按 `sha256("double|" + group_key)` 排序，取前 `ceil(0.20 × 来源组数)` 个来源组。
- 20% 按来源组计算，不按动作行计算；锁定集合在同一逻辑批次的 D/N/H 三个视图间复用。
- Gemini 全量队列、Grok 双评队列、ChatGPT 仲裁 packet 的完整性均按 manifest 的有序 `row_key` 核验。
- G0 的充分来源组计数、最低数量、fit 不可表示率门槛及其他条件全部沿用 v3.2，不作任何降低。
- G0 在三模型结果全部完整导入且其他条件通过前必须保持 HOLD；G0 PASS 后仍须单独完成正式 Smoke 和 G1，不能直接启动 E2F。

## 6. 运行状态与迁移规则

- 旧 run `v3_pilot42_reaudit_ai01` 使用旧 DeepSeek 协议，保持只读，不覆盖、不导入 Grok 结果、不用于新 G0 认证。
- 新协议使用独立 run：`v3_pilot42_reaudit_grok01`。
- 新 run 必须重新生成 manifest、Prompt SHA、Gemini/Grok 队列 SHA 和 receipt；不得把旧 DeepSeek receipt 冒充 Grok receipt。
- 新旧 run 的 `row_key`、来源组锁、视图内容和队列顺序应保持一致；Cursor 必须逐项比对。若不同，停止并报告，不得自行重抽样。
- `private_reviews` 现有路径和目录策略保持不变。本次不迁移、不重命名、不调整相关配置或权限。

**当前状态：G0 HOLD。** 目前只完成了容量测试，没有任何正式审核判断结果被导入。Grok 的容量 PASS 不改变 G0 状态。