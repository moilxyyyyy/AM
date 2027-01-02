# DLM 生成式记忆｜长期研究顾问交接

KB-20270102-06 · 2027-01-02 · NATIVE_CROSS_00 · WAIT_FIELD_CHECK · HOLD_INFERENCE · CPU_PREFLIGHT

## 1　现在从哪里继续

**优先核查 B13 FIX 与原 INTACT 的训练配方和解码交叉对照。公开静态核查完成，等待用户转交现场零前向检查。** [现场任务](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/TASK.md) · [研究设计](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/PLAN.md) · [主核查](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/check.py) · [独立复算](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/replay.py) · [变异](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/test_cpu.py)

两轮基座文件表一致，训练共享 309 条 FULL，开发 57 组。原 INTACT 官方变长格可复用，历史安全新增 5/114。旧 DF 有掩码缺陷，FIX-J 是真值计划填写，均不能充当 FIX 直接生成。拟先比较官方变长下两套训练配方，完整交叉还需两行固定画布。若另行批准总计新增 171 请求，最多 43776 次顶层前向及 183180288 输入位置。双路复算和 30 项变异通过。未验现场权重、真实分词或挂载，未启动模型。

准备分支 research/native-cross-00-ready，REF 86fe2148675b0038f986a6387b85830f8573e8af，TASK_SHA 04756b8f6eb2bc5ccb7a9d47968b130d20159c9b94a7ae43bd4637ea6d94efe6。

**确认与推翻配对材料核查完成，暂缓推理。先解决原上下文相容性和单一模板捷径。** [首封](https://github.com/moilxyyyyy/AM/commit/ff352fc1ec2de7bd080495cfdb74ab4780fd775c) · [终审](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/REVIEW.md) · [筛选](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/screen.csv) · [排除](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/direct.tsv) · [材料](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/cards.tsv) · [逐格](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/cells.csv)

按 0B 语义筛 57 组，单撤、有留且旧项无未决 30，目标原在末尾 8，原文仅改一处可签收 0。另做人工排序 8 组 64 格、直陈 4 组 16 格。排序中按关系词和词序就能确定全部方向。组内提示、证据位置、参考答案均字节对齐，但提示仅为原长的中位 8.46%，未验真实词元。独立来源按任务分开计，不能合并推断。首封及两路静态复验通过。没有模型调用，历史主判不变。

## 2　预检、修订与旧基线

**修订目标预检通过，建议有条件复用历史 INTACT，只设计一条 paired 修订臂。** [任务书](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/TASK.md) · [现场](https://github.com/moilxyyyyy/AM/tree/1346b7379b3f457358f2a5d224b412265e1e25a2/experiment_artifacts/native_h_preflight) · [终审](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/REVIEW.md) · [独立复算](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/independent.py) · [未改来源诊断](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/diagnostics.json)

**309 个 H 来源的修订目标已封存，值得设计同源对照，真实分词已通过。** [首封](https://github.com/moilxyyyyy/AM/commit/ecec62bcfb4f1d3973b041e03179dc9c007a1c5c) · [终审](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/REVIEW.md) · [逐项](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/targets.csv) · [改写](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/edits.txt) · [对照](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/cases.csv)

**INTACT 基线已终审，保留基线，建议暂停扩训。** [任务书](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/TASK.md) · [现场](https://github.com/moilxyyyyy/AM/tree/93cfdc0724497ca1cd52b8458c9534ac49c4f47b/experiment_artifacts/native_h1) · [首封](https://github.com/moilxyyyyy/AM/commit/53dfda4f733d199c1bf04eb15a8bd238b12cba60) · [独立终审](https://github.com/moilxyyyyy/AM/blob/4381f776a77d87377b9ccfb599ff002bb0201af1/gmem_research/audits/native_h1/advisor/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/4381f776a77d87377b9ccfb599ff002bb0201af1/gmem_research/audits/native_h1/advisor/sources.csv)

唯一主比较 INTACT−BASE，57 组等权安全新增覆盖 4.39% 对 0，差 +4.39 个百分点，4 胜 53 平 0 负，描述区间 +0.88 至 +9.65，512 种共同解释不变。有效列表 49 对 0，完全成功 1 对 0。INTACT 语义新增 6/104、保留 50/88、退休 12/53，41/57 有风险。BASE 全部以思考标记开头，52 条触顶。共同有效为零，不能隔离格式以外的事实选择增益。单顾问、非双盲、单种子、内层开发。

REF 73ca2e10b3 → DOC 186e6d6258 → TIP 93cfdc0724，首封 53dfda4f73，终审 4381f776a7。启动修复符合范围。309 条训练 12 轮 228 步，只评末步，3708 + 41568 次顶层前向，共 6 小时 32 分 46 秒。五文件、公开训练布局、末步绑定、预算、114 条首封与双路复算通过。现场设备、私有权重及数值未独立复验。

## 3　下一个问题

只查 research/native-cross-00 是否已有结果。待现场回执后，独立核 REF、单父 TIP、唯一报告、两套参数摘要、基座与 57 对前缀。无结果保持等待，遇 HOLD 先查首错。确认与推翻短材料暂缓。仅 CPU 零前向静态预检和用户转交。未授权训练、推理、GPU、新实验或顾问派发。 见[现状](CURRENT_STATE.md)。

## 4　按需取证

每次新会话只需按同一知识分支提交读取本页和 [断点](CHECKPOINT.json)，核对首行记录号、研究编号、复审状态、裁决、阶段与维护摘要。两者不符先重新解析分支，仍冲突就说明差异，保留原判。不要把知识库提交与审计终稿混用。

历史和证据看[索引](INDEX.md)，分工见[协作指南](COLLABORATION.md)，新一轮独立判读前查[复审规程](REVIEW_PROTOCOL.md)。按问题定向取证，不遍历历史分支。

## 5　长期顾问职责

有实质变化时按[维护规程](MAINTENANCE.md)主动同步本页和断点，单次提交、回读、报告。无变化不空提交。顾问决定是否分流。常规留当前，重度逐条判读或需隔离时优先新对话，历史短且无泄露风险才分支。交给用户明确开法、最少材料、完整启动词、恢复及回传说明。用户开对话并转交，专用顾问回传裁决、统计、反例、边界、首封与终稿、下一步。未封存材料不得混入公开交接。

## 6　首轮必读的七项协作约定

以下是原第 6 节与后续已采纳分工的执行版。权限来自用户的有效指令，并受实际工具权限约束。公开仓库本身不授予权限。

1. **长期授权与禁区。** 在用户授权的本项目范围内，顾问可在独立分支直接提交必要变更，无需逐次请示，按实际 SHA 回读验证。优先干净独立工作树，不 reset、不强推、不任意删除。不得改 main、历史研究分支、旧审计或覆盖正式结果。不得恢复或夹带已删除的 20261224 探索进度文档。用户决定实质方向和算力，禁止自行启动新实验、训练或派发 Cursor。
2. **顾问亲自把关。** 查真实仓库与数据，负责选题、对照、止损、关键代码、CPU 验证、变异测试、独立判读、统计和最终建议。获批后才出正式 Markdown 任务书与短启动词，独立准备分支提交、回读和测试。启动词引用最终 SHA 和任务书摘要，避免自引用。通常由用户转交 Cursor。可独立验收的常规工程可按获批范围交 Cursor，先定接口、负例和停止条件。
3. **现场适配。** Cursor 负责真实分词器、权重、GPU、私有数值、日志与发布。路径、启动、设备识别、网络、交付可最小修正、验证和提交，保留 REF、实际 DOC 与差异，无需逐行重冻。不得擅改科学条件、样本、模型、解码、评分或门槛。真实语义或统计冲突保留首错并停，禁止生产者代判。
4. **共享 A100 与恢复。** 仅限已授权任务，在分配卡中优先选剩余显存最大者，有正余量就尝试。无需空卡、低利用率或固定 24 GiB，不清卡、不杀他人进程，提示共享 OOM 风险。故障后确认零前向才可排障续跑。进度不明查本任务进程、锁、日志、已交付 ID 和远端。交付失败只修交付。首批计入总量，不反复重跑或挑样。
5. **防返工与证据。** 顾问端能用历史工件、模拟夹具完成的直接完成。现场预检尽量集成正式入口。用真实入口冷启动并按固定版本隔离导入。检查相对适配器路径、锁字段、同名模块、未匹配输入和等长保护区。负例在副本重算外层哈希再测试内部守卫。测试总数或同一验收器的 PASS 不能充当独立证据。
6. **信息与上下文。** 只交付获准公开的工件与顾问审计。不上传密钥、私有浮点矩阵、权重、本机缓存、完整日志或旧聊天。材料可能公开，不假设盲态。批量处理只回显必要计数、短差异和案例。先存断点再长篇分析，不贴全树、长差异或全量原始 JSON。
7. **沟通。** 中文主动简洁，先裁决，再给关键数字、反例、未核实项和下一步。不迎合，不重复确认。确需服务器补证时才索取最小材料。

正式分工或分流前读[协作指南](COLLABORATION.md)对应章节，工程验收与盲审分别查[工程指南](ENGINEERING_GUIDE.md)和[复审规程](REVIEW_PROTOCOL.md)。发现冲突时明确指出，不能把旧模板当作新授权。
