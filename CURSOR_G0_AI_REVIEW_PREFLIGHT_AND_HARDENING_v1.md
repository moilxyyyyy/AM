# CURSOR 补充任务：G0 联合审核完整性加固与容量预检

## 1. 目标

在 `ai-review-ensemble-v1` 分支，对现有 Gemini + DeepSeek + ChatGPT
联合审核工程做最小范围补充：

1.  加固审核结果导入后的 SHA256 完整性验证。
2.  对现有六个审核子批次做只读容量预检，统计文件大小、队列规模、重复证据比例及可确认的
    Token 信息。

不重新设计审核协议，不重新执行
E0，不重新导出审核队列，不启动实际模型审核。不得改变研究标准、数据、样本、阈值、Prompt
或实验参数。

## 2. Git 安全检查

仓库：`moilxyyyyy/AM`\
分支：`ai-review-ensemble-v1`\
预期起始 HEAD：`d0fa2e8679ae2352e7f233ba05b5452991fd37b7`

开始前检查分支、HEAD 和工作区。若分支/HEAD
不符，或存在其他未提交修改，立即停止并报告。不得
reset、clean、stash、rebase 或覆盖用户文件。不得修改
`main`。完成后只保留工作区 diff，不得自动 commit/push。

## 3. 只读范围与禁止事项

不得修改：

-   `gmem_research/document/` 下研究方案、定稿文档及历史版本；
-   `gmem_research/review_prompts/` 下三个 reviewer prompt；
-   `gmem_research/runs/` 下所有既有 run、audit、receipt、decision、lock
    和实验记录；
-   `private_reviews/` 下原始审核队列、ZIP、manifest、inbox、outbox
    和私有审核记录；
-   原始数据、gold、validation、tokenizer、数据划分文件；
-   `gmem_research/configs/v3/base.yaml` 中已有实验参数和研究配置。

禁止重新执行 E0、重新导出六个批次、覆盖现有
ZIP/manifest/queue/receipt、修改审核协议或 G0 阈值、启动
Smoke/E2F/E2V/训练，或将 private_reviews、原始审核内容提交 GitHub。

允许修改范围原则上仅限：

-   `gmem_research/src/gmem/experiment/review.py`
-   `gmem_research/src/gmem/cli_v3.py`
-   必要的 CLI 参数定义文件
-   `gmem_research/tests/test_v3_review.py`
-   必要时新增独立容量预检模块及对应测试

不得无理由扩大范围。

## 4. 任务 A：完整性校验

目标：`gmem_research/src/gmem/experiment/review.py`，重点检查
`verify_imported_batch()`。

### A1. receipt_sha256

`public_receipt()` 当前生成规则为：

`sha_text(dumps_sorted(receipt 中除 receipt_sha256 以外的所有字段))`

验证时复制 receipt、移除
`receipt_sha256`、按相同规则重算并比较。字段缺失、格式错误或哈希不一致均拒绝。必须在信任
receipt 统计字段前验证，不能把 `receipt_sha256` 自身纳入哈希对象。

### A2. 模型提交文件 SHA256

对 `gemini.jsonl`、`deepseek.jsonl`、`chatgpt.jsonl` 重新计算 SHA256：

-   Gemini 文件必须存在。
-   `n_double_review_rows > 0` 时，DeepSeek 和 ChatGPT 文件必须存在。
-   实际 SHA 必须分别与 receipt、私有 ledger 记录一致。
-   receipt 与 ledger 中的 SHA 记录也必须相互一致。
-   文件缺失、被修改或 SHA 不一致，一律拒绝认证。
-   无双评行的批次允许 DeepSeek/ChatGPT 字段为空，但不得放宽 Gemini
    检查。

### A3. ChatGPT packet

有双评行时，验证 `chatgpt_packet.jsonl`：

-   文件存在；
-   实际 SHA 与 receipt、ledger 一致；
-   `chatgpt_packet_meta.json` 中的 SHA 一致；
-   协议版本和 batch_id 与当前批次一致。

任何不一致均拒绝认证。不得仅凭 ledger 中保存的哈希就认定 packet 完整。

### A4. 不得改变门禁语义

保持 Gemini 全量覆盖、DeepSeek 锁定双评子集覆盖、ChatGPT
双评子集仲裁覆盖；非双评行采用 Gemini，双评行采用
ChatGPT。UNCLEAR、CONFLICT、缺失结果均不得转换为
NO。模型审核不得伪装成人类签名。校验失败不得计入 G0 certified。

### A5. 测试

至少测试：

-   正常 receipt 哈希通过；
-   修改 receipt 字段或删除 `receipt_sha256` 拒绝；
-   分别修改 Gemini/DeepSeek/ChatGPT JSONL 拒绝；
-   receipt 与 ledger SHA 不一致拒绝；
-   修改 packet 或 packet metadata SHA 拒绝；
-   正常完整导入通过。

全部使用临时目录和独立 fixture，不得读写真实研究数据。

## 5. 任务 B：空证据区间

目标函数：`_validate_support_paths()`。

对话证据区间必须满足
`0 <= begin < end <= len(text)`。拒绝空区间、反向区间、负数起点和超出文本范围。O
类型旧项引用不得包含 begin/end。保持 Unicode 字符偏移定义和现有
support_paths OR/AND 语义。

测试正常区间通过，以及空区间、负数、反向、越界、O 引用带 begin/end
均拒绝。

## 6. 任务 C：六批次只读容量预检

当前
run：`v3_pilot42_reaudit_ai01`。私有审核根目录必须从现有配置解析，不得硬编码覆盖。

检查六个批次：

-   `fit-pilot-60-D`
-   `fit-pilot-60-N`
-   `fit-pilot-60-H`
-   `inner-dev-D`
-   `inner-dev-N`
-   `inner-dev-H`

每批检查 Gemini/DeepSeek ZIP、manifest、reviewer queue 和
prompt。ChatGPT packet 尚未生成，标记
`NOT_GENERATED`，不得伪造或提前生成空 packet。

### C1. 只读约束

使用 `require_private_root(..., create=False)`。不得重新导出队列、生成
ZIP、修改
manifest/queue/inbox/outbox/receipt，不调用模型、不联网传输。ZIP
只读检查，不解压到私有目录。检查 CRC、成员路径安全、文件数量和重复成员。

### C2. 文件大小

每个 batch/reviewer 统计：

-   ZIP 压缩字节数；
-   ZIP 内各成员解压字节数；
-   queue、manifest、prompt 字节数；
-   ZIP 内成员解压后总字节数。

### C3. 队列规模

统计实际/manifest 预期行数、UTF-8
总字节数、字符数、最大单行字节数/字符数、单行大小 P95/P99。

### C4. 重复证据

统计总动作行数、唯一 visible_hash 数、唯一 visible_text 数、重复
visible_text 行数、visible_text
总字符数、去重后字符数、重复证据比例。报告不得输出 visible_text、原始
row_key 或其他敏感审核文本。

### C5. 完整性

检查 ZIP CRC、成员齐全、无重复成员/危险路径；ZIP 内 queue/manifest
与本地文件一致；Prompt SHA 与当前配置一致；Queue SHA 与 manifest
一致；实际行数与 manifest 一致；row_key 唯一且无缺失/额外；Gemini
覆盖完整队列；DeepSeek 仅含锁定双评子集。

### C6. Token 估算

网页端模型版本可能变化。不得用 Qwen、项目训练 tokenizer 或其他 tokenizer
冒充 Gemini/DeepSeek 的精确 Token 数。只有确认与目标网页模型版本匹配的
tokenizer 才能报告 Token 数，并注明版本；否则标记
`UNAVAILABLE`。可报告精确字符数和 UTF-8 字节数，但不得将字符数冒充 Token
数，也不得硬编码未经验证的网页上下文/上传限制。

报告区分 `EXACT_MEASUREMENT` 与 `MODEL_TOKEN_ESTIMATE`。

### C7. ChatGPT 未来容量

只报告预期双评/仲裁行数、原始证据字符规模及尚无法确定的 A/B
候选文本规模。标记 `PACKET_SIZE_PENDING_MODEL_IMPORT`，不得称为实际
packet 大小。

### C8. CLI

新增只读函数，例如 `preflight_review_batches()`，并为 review CLI 增加
`--action preflight`。参考命令：

``` bash
python -m gmem review --kind evidence --split dev --action preflight --config configs/v3/base.yaml --run v3_pilot42_reaudit_ai01
```

以现有 CLI parser 为准。结果以 JSON 输出 stdout，不写入现有
run、E0、review_receipts 或 Git 跟踪目录。

状态：

-   `PASS`：文件结构、哈希、行数和队列范围均通过；
-   `BLOCKED`：缺文件、哈希错误、重复 row_key 或结构异常；
-   `CAPACITY_UNCERTIFIED`：文件完整，但缺少匹配 tokenizer
    或已确认容量信息；
-   `NOT_GENERATED`：ChatGPT packet 尚未生成。

不得把 `CAPACITY_UNCERTIFIED` 描述为可以保证网页端完整审核。

### C9. 不自动拆分

本轮只测量，不拆分队列。发现容量风险时，报告批次、文件、字节数、行数和单行分布，并提出待研究者确认的建议。不得改动原始队列、manifest、row_key、queue
SHA 或降低覆盖率。未来若拆分，必须可按原 manifest
顺序无损合并，最终仍向导入器提供完整 JSONL。

## 7. 任务 D：容量预检测试

至少覆盖：

1.  六批次均存在时正常统计；
2.  缺 ZIP、CRC 错误、ZIP queue 不一致时 BLOCKED；
3.  manifest SHA 错误、重复 row_key、行数不一致时 BLOCKED；
4.  visible_text 重复统计正确；
5.  中文 Unicode 字符统计正确；
6.  ChatGPT packet 未生成时 NOT_GENERATED；
7.  无匹配 tokenizer 时不伪造 Token 数；
8.  预检不改变输入文件 SHA；
9.  预检不创建/修改 inbox、outbox、receipt 或 G0 decision。

全部使用 `tmp_path` 和独立测试数据。

## 8. 回归测试

工作目录：`gmem_research/`。

运行：

``` bash
python -m pytest -q tests/test_v3_review.py
python -m pytest -q -m 'not gpu and not external'
python -m pytest -q -m gpu
python -m compileall -q src/gmem scripts
git diff --check
```

报告真实输出。不得删除测试、放宽断言或跳过失败测试，不得为通过测试修改研究协议。

## 9. 最终验收报告

按以下结构汇报：

### 9.1 Git 状态

当前分支、起始/结束 HEAD、修改文件、是否修改 main、是否 commit/push。

### 9.2 修改文件

逐文件列出修改目的，说明是否仅修改代码和测试。

### 9.3 SHA 加固

分别报告 receipt、Gemini/DeepSeek/ChatGPT 提交文件、ChatGPT
packet、空证据区间的验证结果及测试名称。

### 9.4 六批次容量报告

  ---------------------------------------------------------------------------------------------
  Batch   Reviewer      Rows     ZIP   Queue   Queue    Unique   Duplicate Token    Integrity
                               bytes   bytes   chars   visible       ratio status   
                                                         texts                      
  ------- ---------- ------- ------- ------- ------- --------- ----------- -------- -----------

  ---------------------------------------------------------------------------------------------

六批次全部列出。ChatGPT 尚未生成，标记
`NOT_GENERATED`，不得填造实际大小。

### 9.5 测试

提供每条命令真实执行输出。

### 9.6 对研究流程的影响

逐项确认研究文档、三个 prompt、审核协议、数据、样本锁、既有
run、private_reviews、G0
阈值均未改；没有启动模型审核、导入结果、Smoke、E2F、E2V 或训练。

### 9.7 最终结论

只能选择：

-   `PASS`：代码加固和容量预检均通过；
-   `PASS_WITH_CAPACITY_WARNING`：完整性检查通过，但网页端容量尚未充分确认；
-   `HOLD`：发现待修复问题；
-   `BLOCKED`：环境或文件异常，无法安全执行。

不得因测试通过就声称 G0 PASS。G0 必须保持 HOLD，直到真实
Gemini、DeepSeek、ChatGPT 结果完成导入并满足原有门槛。

**任务最终停止在工作区 diff
和验收报告。等待研究者检查，不得自动提交或推送 GitHub。**
