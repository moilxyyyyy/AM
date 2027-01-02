# 当前研究状态 · KB-20270102-08

## NATIVE_CROSS_01 · WAIT_USER_HANDOFF · NOT_ASSESSED · DESIGN_FROZEN

**完整 2×2 训练配方与推理交叉对照已冻结，待用户转交。尚无新推理或效果裁决。** [正式任务书](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/TASK.md) · [代码锁](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/CODE.sha256) · [执行](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/runner.py) · [复算合同](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/protocol.py) · [评价](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/contrasts.py)

唯一主要比较为官方变长下原 INTACT 减 B13 FIX。固定同一 57 来源，原 INTACT-V 输出和首封只读复用。新增 FIX-V、FIX-F、INTACT-F 共 171 请求，硬限 43776 次顶层前向、183180288 输入位置、单共享 A100 80GB 分格 8/3/3 共 14 卡时。F 下配方差、各自 V−F 与交互只作辅助。

顾问已回读冻结分支，核对 152 个父树输入与 8 个新增文件，CPU 冷启动、满额合成台账、38 项变异、历史评分及官方分块外层夹具通过。真实 torch 张量对照、挂载、推理、显存与时间仍待现场核验。

必须由用户转交后，Cursor 才能执行冻结的三格。顾问不启动推理或派发。不训练、不重抽、不扩样、不另做探针。若收到回执，先锁 research/native-cross-01 的实际 TIP 与父链，按任务书第 6 节独立验收。新 171 条先打散判读、首封并回读，再解绑定，沿用 D 原判双路复算。已有 started 或状态不明不重启，交付故障只修交付。

## 既往预检 · NATIVE_CROSS_00 · COMPLETE

**B13 FIX 与原 INTACT 交叉预检已终审，静态复用条件通过，已用于本次冻结。** [任务书](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/TASK.md) · [交付](https://github.com/moilxyyyyy/AM/blob/8d4134db9a65cb986c3fed7bb809714e82fb1ee3/experiment_artifacts/native_cross_00/report.json) · [终审](https://github.com/moilxyyyyy/AM/blob/9393804748f643b02f320a2f0a42dcdb9e3d8d83/native_cross_review/REVIEW.md) · [独立复算](https://github.com/moilxyyyyy/AM/blob/9393804748f643b02f320a2f0a42dcdb9e3d8d83/native_cross_review/audit.py) · [设计建议](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/PLAN.md)

两个终点各 448 键。现场报告 57 对真实前缀一致，公开绑定、历史 INTACT 官方变长 57 条及 0B 评分已复算，安全新增 5/114。新 FIX 统一摘要 1d02be31cce1 已锁，未独立观察私有权重或运行时挂载。历史 DF、FIX-J 均不能代替 FIX FULL。零前向，不重复现场核查。

当时仅核查静态复用。当前以本页首节及新任务书为准。

## NATIVE_H_EVIDENCE_PAIRS_01 · COMPLETE · HOLD_INFERENCE · RESEARCH_DISCUSSION

**确认与推翻配对材料核查完成，暂缓推理。先解决原上下文相容性和单一模板捷径。** [首封](https://github.com/moilxyyyyy/AM/commit/ff352fc1ec2de7bd080495cfdb74ab4780fd775c) · [终审](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/REVIEW.md) · [筛选](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/screen.csv) · [排除](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/direct.tsv) · [材料](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/cards.tsv) · [逐格](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/cells.csv)

按 0B 语义筛 57 组，单撤、有留且旧项无未决 30，目标原在末尾 8，原文仅改一处可签收 0。另做人工排序 8 组 64 格、直陈 4 组 16 格。排序中按关系词和词序就能确定全部方向。组内提示、证据位置、参考答案均字节对齐，但提示仅为原长的中位 8.46%，未验真实词元。独立来源按任务分开计，不能合并推断。首封及两路静态复验通过。没有模型调用，历史主判不变。

建议讨论保留原 H 与安全 N 前缀能否双向成立，优先核 1、24，另备不共享排序模板的自然复述。建议至少 8 个完整来源，再核真实分词和容量。尚未冻结或放行。仅已完成配对材料零前向审计。未授权新实验、训练、推理、GPU 或派发 Cursor。

## NATIVE_H_LOCAL_UPDATE_01 · COMPLETE · HOLD_EXPANSION · RESEARCH_DISCUSSION

**同型示范与局部更新零前向核查完成。保留修订材料，暂停扩训，优先辨别更正能否改变写入内容并保全旁支。** [首封](https://github.com/moilxyyyyy/AM/commit/feacf626eb77855145b8a9376b4768dca043b3de) · [终审](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/REVIEW.md) · [训练](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/training.csv) · [开发](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/development.csv) · [匹配](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/matches.csv) · [旧值](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/copy.csv)

核 309 个 H、252 个明确替换与固定 44 组。按同操作、同撤旧数、同有无保留义务，有示范 40/44，持续残留 25/28，转好 1/2，重新残留 3/3。再对齐旧表撤留位置和附加条数则持续残留 15/28。操作匹配不能认证语义充分。

28 组持续残留中明确并存 17→9，缺纠正核心 5→13。7 组从并存变为无核心，全部只写旧表已有值。重新残留 14、33、44 也只写旧值并丢应留项。新版有效撤净 10 组，6 组未补全、2 组核心正确却丢旁支、2 组可用（16、45）。零前向，首封回读和双路复算通过。非盲事后描述，不推断模型内部机制。原 57 组主分差仍为零。

建议先讨论同旧表、对称确认与推翻的材料可识别性，分开看证据跟随、旧值冲突和无关保留。先查历史差分、定位及竞争干预，不重复已做条件。仅已完成既有材料的零前向核查。未授权新实验、训练、推理、GPU 或派发 Cursor。

## NATIVE_H_PAIRED_01 · COMPLETE · HOLD_EXPANSION · RESEARCH_DISCUSSION

**PAIRED 同源对照已终审，安全新增覆盖未见净增益。保留修订材料，暂停扩训。** [任务书](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/TASK.md) · [结果](https://github.com/moilxyyyyy/AM/tree/0aa8b1b7844ab25e76e5470cdf642e8f73e8b9af/experiment_artifacts/native_h_paired) · [首封](https://github.com/moilxyyyyy/AM/commit/6b9d39d20460ba5e2523c5f18d6de34606f73aa9) · [终审](https://github.com/moilxyyyyy/AM/blob/0d42a332a6ed5cae5762b60a7956474bd147bd01/native_h_paired_review/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/0d42a332a6ed5cae5762b60a7956474bd147bd01/native_h_paired_review/sources.csv) · [转移](https://github.com/moilxyyyyy/AM/blob/0d42a332a6ed5cae5762b60a7956474bd147bd01/native_h_paired_review/transitions.txt)

唯一主要比较 PAIRED 减历史 INTACT，57 组等权均为 2.5/57（4.39%），差 0.00 个百分点，2 胜 52 平 3 负，描述区间 −4.39 至 +5.26。512 种共同解释不变。旧→新有效 49→52，完整新增 6→8/104，保留 50→49/88，退休 12→13/53，风险 41→38/57。固定旧有效有撤旧义务的 44 组，退休均 12/48，保留 45→40/71，新版 3 组无效。16、45 转好，8、51、56 回退。

REF=DOC ae8d89b348 → TIP 0aa8b1b784 → 首封 6b9d39d204 → 终审 0d42a332a6。公开验收、历史复用、独立掩码和分母重建、首封回读与双路复算通过。3708+4704 次前向，6816+2446 秒。现场私有数值、权重及设备未独立复验。单顾问、非盲、单种子、内层开发、S_assumed。正文归一份额下降，位置配对不保证语义和 dropout 一致，不能证明等效或单因归责。

已接续上方零前向核查。

## NATIVE_H_REPAIR_PREFLIGHT · COMPLETE · READY_FOR_PAIRED_DESIGN · RESEARCH_DISCUSSION

**修订目标预检通过，建议有条件复用历史 INTACT，只设计一条 paired 修订臂。** [任务书](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/TASK.md) · [现场](https://github.com/moilxyyyyy/AM/tree/1346b7379b3f457358f2a5d224b412265e1e25a2/experiment_artifacts/native_h_preflight) · [终审](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/REVIEW.md) · [独立复算](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/independent.py) · [未改来源诊断](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/diagnostics.json)

309 对均通过，正文 37416→33837，最长含 EOS 307。每轮 1202803 词元，12 轮共 3708 微批、228 步。主要核算 dynamic 仅 7 个来源换步，但与 fixed 一样，提示掩码全同仅 14/3708，EOS 翻转 1850。36 条未改目标的正文仍有 27157/54828 个位置翻转。paired 保留原批次、q、提示、共同正文相对位置和 EOS 的掩码，未改 432 次全部复现。所有 228 步 B 均变。

paired 正文被遮 202717，3670 次有信号，每来源至少 10 次。归一正文系数份额 30945→28075 ppm，非实际损失。旧输出只适合作单种子历史对照。相同位置不保证同事实，LoRA dropout 及内核未严格配对。目标为整套修订的开发收益。事前 dynamic 主核算不变，paired 是下一阶段建议。独立核对 912 步与 1236 行覆盖，汇总字节一致。私有词元未独立重分词。

配对冻结状态见页首。

## NATIVE_H_REPAIR_01 · COMPLETE · HOLD_FOR_TOKENIZER

**309 个 H 来源的修订目标已封存，值得设计同源对照，训练先等真实分词。** [首封](https://github.com/moilxyyyyy/AM/commit/ecec62bcfb4f1d3973b041e03179dc9c007a1c5c) · [终审](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/REVIEW.md) · [逐项](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/targets.csv) · [改写](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/edits.txt) · [对照](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/cases.csv)

来源、输入与旧审计不变，273 条目标改变。252 个明确替换来源中写对、撤旧且保留的示范 135→252，兼有撤留义务的 109→199（共 199）。934 项中撤 276、保留 616，另 42 项未决留 6、撤原断言 36。按修订规则旧错残留 97→0，误删 36→0。原新增 620 项逐项处理。单顾问非盲，S_assumed，构造覆盖不能当模型准确率。两路还原 309 条字节相同，40 个变异按预期拒绝。

共 1290→1180 项，答案总字节下降但 64 条变长。未重分词，不沿用旧答案边界或直接认定 228 步仍可比。保守剔除未决与既有风险的计分为 118→222，分母仍为 252。230 号分离机型和快充，234 号八项改称谓，145 号保留罚单。历史开发 44 个可判替换来源有 34 个仍含旧值。新旧训练目标同时改变内容、范围、时间和长度，仅可检验整套修订。

零前向预检状态见页首。

## NATIVE_H_TARGETS_01 · COMPLETE · REPAIR_SUPERVISION_FIRST

H 训练目标零前向复核已完成，建议先修监督，再验证模型执行。[判读首封](https://github.com/moilxyyyyy/AM/commit/a59cb6707a080dbb2d8cda748054f15811b83f51) · [终审](https://github.com/moilxyyyyy/AM/blob/7a1ab6161572e1f5390588d8ba55bf56f7c0ff06/gmem_research/audits/native_h_targets_01/REVIEW.md) · [训练逐条](https://github.com/moilxyyyyy/AM/blob/7a1ab6161572e1f5390588d8ba55bf56f7c0ff06/gmem_research/audits/native_h_targets_01/training_cases.csv) · [开发对照](https://github.com/moilxyyyyy/AM/blob/7a1ab6161572e1f5390588d8ba55bf56f7c0ff06/gmem_research/audits/native_h_targets_01/development_cases.csv)

309 组中 252 组明确需替换，245 组表达纠正，93 组旧错仍在，其中 90 组新旧并存。155 组写对并撤旧，135 组还保全明确应留项，真正兼有撤与留的有效示范 109/199。旧 934 项中应撤 276、应留 616、未决 42，残留 97、误删 36。未逐字复审所有历史或认证每个新增。单顾问非盲，S_assumed。沿用 57 组开发原判。44 组需撤且有效，34 组残留，12 组误删。原开发目标明确旧项均处理正确的其中 20 组仍有 18 组模型残留。不能从观察分解监督与执行的因果份额。训练 230、270 删除后再写回旧错，88 正确改语言却丢失排查任务。训练 77 能撤无车，开发 24 仍新旧并列。阶段 0B 义务与上轮原判不变。双路复算、10 个错误变异及 13 项边界检查通过。后续修订见页首。

## NATIVE_H_INTACT_01 · COMPLETE · BASELINE_ONLY_HOLD_EXPANSION

**INTACT 基线已终审，保留基线，建议暂停扩训。** [任务书](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/TASK.md) · [现场](https://github.com/moilxyyyyy/AM/tree/93cfdc0724497ca1cd52b8458c9534ac49c4f47b/experiment_artifacts/native_h1) · [首封](https://github.com/moilxyyyyy/AM/commit/53dfda4f733d199c1bf04eb15a8bd238b12cba60) · [独立终审](https://github.com/moilxyyyyy/AM/blob/4381f776a77d87377b9ccfb599ff002bb0201af1/gmem_research/audits/native_h1/advisor/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/4381f776a77d87377b9ccfb599ff002bb0201af1/gmem_research/audits/native_h1/advisor/sources.csv)

REF 73ca2e10b3 → DOC 186e6d6258 → TIP 93cfdc0724，首封 53dfda4f73，终审 4381f776a7。启动修复符合范围。309 条训练 12 轮 228 步，只评末步，3708 + 41568 次顶层前向，共 6 小时 32 分 46 秒。五文件、公开训练布局、末步绑定、预算、114 条首封与双路复算通过。现场设备、私有权重及数值未独立复验。

唯一主比较 INTACT−BASE，57 组等权安全新增覆盖 4.39% 对 0，差 +4.39 个百分点，4 胜 53 平 0 负，描述区间 +0.88 至 +9.65，512 种共同解释不变。有效列表 49 对 0，完全成功 1 对 0。INTACT 语义新增 6/104、保留 50/88、退休 12/53，41/57 有风险。BASE 全部以思考标记开头，52 条触顶。共同有效为零，不能隔离格式以外的事实选择增益。单顾问、非双盲、单种子、内层开发。

需退休且有效的 44 组仍有 34 组保留旧错，其中 28 组逐字含整张旧表。45 号严格新增命中巴萨偏好却同列相反项。57 号明确代译仍留本人摄影意向。51 号撤回个人冶金兴趣成功却漏防传闻约束。仅 53 号完整成功。建议先讨论零前向核查训练目标中的明确纠正、旧值残留与应保留项，区分示范问题和模型未执行。未开展该核查。本轮已结束。无新实验、训练、推理、算力或派发授权。

## INTACT 阶段 0B 终审 · READY_FOR_TRAINING_DESIGN

[首封](https://github.com/moilxyyyyy/AM/commit/ed24e8bfe2911974844552ebf4659784e237d223) · [0B 终审](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/REVIEW.md) · [分批](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/steps.csv) · [评价冻结](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/EVALUATION.md) · [逐项判词](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/judgments.tsv)。历史核查。

- 单条微批，独立双向注意力，位置重置，每条独立概率，同位 CE/p 除全步有效词元。不再除累积数。19 步每轮，12 轮 228 步，步内 12–20 条，58,959–67,877 位，无补齐。3708 次全完整，3674 次正文有监督，按 1/p 的位置权重正文约 3.09%。EOS 有 7 组仅 1–2 次被遮。双路复算及 27 个变异通过，未验实机、模型和 LoRA。
- 57 组中 40 组 73 项首封，193 项沿用历史 YES。语义新增 104、保留 88、退休 53。9 项未决共用解释做两臂敏感性，另有 8 排除与 4 元数据。原三字段 119/102/45 并列。唯一主要比较拟用同一官方变长解码下 INTACT LoRA 减原始 Instruct 的安全写回新增覆盖，57 组来源等权。冻结评价，不用开发集选择检查点。

## iLLaDA 官方方法 H 基线 · 阶段 0 终审 · HOLD_TRAINING

2026-12-31。[任务书](https://github.com/moilxyyyyy/AM/blob/12d03a48ab7291ed61b4a4da43670de6797a72ab/native_h0/TASK.md) · [离线核查](https://github.com/moilxyyyyy/AM/blob/12d03a48ab7291ed61b4a4da43670de6797a72ab/native_h0/REVIEW.md) · [动作表](https://github.com/moilxyyyyy/AM/blob/12d03a48ab7291ed61b4a4da43670de6797a72ab/native_h0/actions.tsv)。[现场](https://github.com/moilxyyyyy/AM/tree/e996a55cf39929fe58c1632a88636f4cac326b46/experiment_artifacts/native_h0) · [独立终审](https://github.com/moilxyyyyy/AM/blob/4201f273688cecb5f41367a7702ba711a3c3bbca/gmem_research/audits/native_h0/advisor/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/4201f273688cecb5f41367a7702ba711a3c3bbca/gmem_research/audits/native_h0/advisor/sources.csv)。原切窗继续 HOLD_TRAINING。维持 STOP_EXPANSION 和 FORMAT_HOLD。

- 309 组 FULL 共 1,206,382 位，正文 37,416，末端 EOS 309。开发 57 组 223,260 位。366 条现场模板严格一致，最长 7613，容量通过。按公开长度独立重放报告全字节一致，未重跑私有分词器。完整 1692/3708，零次 4 组，至少三次 265 组，门槛 279。至少三次完整且有正文监督 262 组，零次 4 组重合。正文被遮位 97,569/220,502 在完整段。
- 旧 v2 的待审 73 项由上方 0B 复核，历史金标不变。
- [论文 §2.1–2.3、附录 A](https://arxiv.org/pdf/2606.25331) 的 SFT 将指令串联，单终止 EOS，8192 窗口有 30% 概率随机分两段，整段同位掩码恢复，交叉熵按掩码概率倒数加权。不要套用旧 LLaDA 的仅回答加噪。HF 实现传 labels 会移位。[生成](https://github.com/ML-GSAI/LLaDA/blob/9182493720ed723ef8031210d85959364e51cbe0/generate.py)及[评测入口](https://github.com/ML-GSAI/LLaDA/blob/9182493720ed723ef8031210d85959364e51cbe0/eval_illada.py)用 var_generate 逐块追加，步数按块计。
- [资格表](https://github.com/moilxyyyyy/AM/blob/0540cfcee46ace0f42913f5859aa005909ced312/experiment_artifacts/ab_maskfix_12/source/qualification.jsonl)与[训练行](https://github.com/moilxyyyyy/AM/blob/0540cfcee46ace0f42913f5859aa005909ced312/experiment_artifacts/ab_maskfix_b13/freeze/train.jsonl)的 309 个 FULL 来源一致，完整状态 1290 项，S_assumed。开发 57 来源有 119 新增、102 保留、45 退休。[旧 FULL](https://github.com/moilxyyyyy/AM/blob/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/v3_h_exploratory_01/evaluation/full_metrics.csv) V3 DF 同 UID，9 条合法，精确 New-F1 无正值。旧掩码缺陷、训练任务和生成器均有差异，不能当成受控对照。B13 FIX-J 另有真值计划。
- 原窗口造成 1763 次损失，额外二切再损失 253 次。只去二切仍有 3 组零完整。已转向 INTACT。

## 指定主题能否控制事实选择 · 暂缓，未冻结

2026-12-30。已选定研究方向，尚未授权新实验。以下是历史资料筛查和方案建议。最近完成的研究及正式裁决仍是下文第二阶段 STOP_EXPANSION。

### 材料静态核查 · 暂缓推理

[零前向材料核查](https://github.com/moilxyyyyy/AM/blob/0baf323315b4252998b01df3b3697bbb61062611/topic_material/REVIEW.md) · [材料卡](https://github.com/moilxyyyyy/AM/blob/0baf323315b4252998b01df3b3697bbb61062611/topic_material/cards.tsv) · [静态检查](https://github.com/moilxyyyyy/AM/blob/0baf323315b4252998b01df3b3697bbb61062611/topic_material/checks.txt)。独立审计分支 audit/topic-material-feasibility-01，提交 0baf323315b4252998b01df3b3697bbb61062611。未动历史分支、未做模型前向。下方换序初筛是本次复核前的记录。

- 按所列切点与语义标准，已有候选 8 和保留 12 无一能直接签收。保留池 9 组在所提切点保角色，仍有跨段回指、否定、代写或助手复述。52 删旧值仍有笔误提示，9 换序改变最终指令。另查 27 双请求。
- 取 19、24、38、41、55，保留池 11、17 及单列 27。受控英文重述和人工旧值，8 个不同来源，不能视作原文无损换序。固定 A near 外壳，96 格，换题与换序各 48 对，单条旧值对照 64 对。题面不复用同组两段证据和四条旧谓语的英文整词。旧值替换保持与两段的词面重合计数。旧值变化包含词义差异，不能推广到显式纠正。
- 仅文本候选，未正式冻结。须复核 19 和 41 同一事件、11 请求约束、遮住 N 后是否仍能推出新细节及真实模板词元边界。若不足 8 组就停。未授权推理、训练、扩样或派发。

### 历史对照

- [主题辨认](https://github.com/moilxyyyyy/AM/blob/8e82d25c7f94e4447ce9d9dbcfb5adeb9184629d/topicdiag/CURSOR_TASK_Topic_Control_Fact_Recognition_v1.0.md)用 12 个局部窗口，24 题轮换。按[题表](https://github.com/moilxyyyyy/AM/blob/8e82d25c7f94e4447ce9d9dbcfb5adeb9184629d/topicdiag/items.tsv)和原定重点纠正标签，纠正目标 5 个编号 0、7 个编号 1，全部较晚。给候选和自由生成不同。
- [竞争终审](https://github.com/moilxyyyyy/AM/blob/fe49278f2743925058734e397ae5872beecc7f44/gmem_research/audits/memory_competition_01/advisor/MEMORY_COMPETITION_01_REVIEW.md)中 20 个目标在同题与真实异题辨认均至少 3/4。其中 16 个在原始、提前和替换中始终未严格写对。移除对手后，原先 10 次答另一题均未转严格。按[原始侧](https://github.com/moilxyyyyy/AM/blob/fe49278f2743925058734e397ae5872beecc7f44/gmem_research/audits/memory_competition_01/advisor/pairs.csv)配对，两题都唯一切题仅 near 的来源 4、23，均未双严格。
- [定位终审](https://github.com/moilxyyyyy/AM/blob/99d1eb86fff1d24acb65f8b29212562e17652791/gmem_research/audits/memory_evidence_localization_01/advisor/REVIEW.md)保留两题。等格式 C→L 切题 24→30/80，严格 2→2。重配[票据](https://github.com/moilxyyyyy/AM/blob/99d1eb86fff1d24acb65f8b29212562e17652791/gmem_research/audits/memory_evidence_localization_01/advisor/votes.csv)，40 个来源×提示位置中两题均切题 1→4，双严格均零。L 换题还改变标记，不能单独归因题面。
- [完整面板](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/valuegen/evidence.tsv)32 来源里 31 个含较晚纠正，例外 27 是两项请求。按[旧 B 票据](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/votes.csv)同来源同位置换题，64 对里 15 对两边有命题、来自 9 个来源，双切题 0。第二阶段 E 有命题的双答仅 6 front、13 front、26 near，均偏向第 1 号题。不同面板、角色和格式不能直接合并。

### 无损换序初筛

按[原 N](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl)与固定证据表，N 从 0 起。保留首证据之前的前缀。块一从早题首个证据轮到晚题首轮之前，块二从晚题首轮至末尾，用户和助手一起移动。只核原文、角色与语义依赖，未生成换序输入、未做新分词或前向。要求交换后逐位角色序列不变是本次保守筛法。其他切法须重查。

- 新 12 中 6、13、44、51、56 的角色序列会变。18 引用上一答，29 接上文提问，40 规则改变适用时点。26 的复习指代、36 的家系与村名、37 的重复指令有交叉风险。仅 31 暂留，须再核视频请求与后续回顾。三组 E 双有命题者无一稳妥。
- 旧 20 中角色可保留 5、16、19、21、24、27、38、41、46、48、52、55。5 的答复语言、21 的出行撤回、46 的赚币建议、48 的追问语境有风险，27 单列同类型。合计 19/32 过角色筛，8 个异类型候选仍需复核。候选 16、19、24、31、38、41、52、55 在旧 B 仅 24、41 两题前缀等长。仅 24、52、55 有双命题，交集仅 24。严禁据结果反选材料。
- 原 12 个局部窗口以同法只有 4 保留角色，连续用户轮、浆果线索及应答关联使其不宜直接并入。其他 12 个保留来源无冻结双题表，49 按原单题处理。均不能直接计为有效来源。

### 讨论建议

优先评估另建成对诊断材料是否可行。两主题均有新事实，固定同一自然解码和题面位置。每来源交叉两种指定主题、两种独立块顺序、三种旧记忆状态（都无冲突、只与甲冲突、只与乙冲突）。旧记忆改动只解释为旧值冲突效应，不能推广到显式纠正措辞。8 格可比较纠正归属，12 格可分别测被问项及对手的冲突效应，不估两者同时冲突。

每个背景换题两次都写中各自唯一主题且有完整事实点才计成功。残片保留在分母，另记同一事实固着、反向、严格和错误。先检查能否观察两边有命题，不能按输出挑来源。预算讨论为每来源 12×64，8 来源 6144，含首批 30 来源上限 23040。只适合大效应诊断，未批、未启动，不自动追加样本。

## MEMORY_OPENING_02 · COMPLETE · STOP_EXPANSION

**第二阶段已终审，停止扩大提前写入调度。** [第二阶段终审](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/REVIEW.md) · [首封](https://github.com/moilxyyyyy/AM/commit/63b28108adb80d5b20e4b8c6d5c5515bede963b6) · [逐臂统计](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/result.json) · [轨迹](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/trajectory.csv)。REF=DOC 8abf9df769，TIP c2e185026a，首封 63b28108ad，终审 b2b61d0d55。等待讨论下一方向。禁止重跑、扩样、训练、使用新算力或自行派发 Cursor。

[结果清单](https://github.com/moilxyyyyy/AM/blob/c2e185026aff9b9686341c63755854f8d9394bda/experiment_artifacts/memory_opening_02/MANIFEST.sha256) · [重放与双路复算](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/README.md)

唯一主要比较 E−N，全 48 对，12 来源等权。严格 0→0，实质切题 0→3（来源 6 和 13），覆盖 0→4/144。未达 6 条和 4 来源。纯正文 0→10，残片 47→37，错题 1→4，新增虚构 1、范围错 2，有重叠。维持 FORMAT_HOLD。公开两锁五文件通过。598 次新输入均属 E，6923 行，25 条活跃 T 在第 42/43 轮分别汇合 22/3 条，2 条回退。T 无独立时点对照。27 份新增票先封后算，144 个绑定，两路 5416 项一致。单顾问，非双盲。未独立核实服务器私有行、started 原件、模型、解码和设备。

16 条触发只留一个词元，位置 1 在第 62–64 轮写入 EOS。第一阶段局部效应成立，终局未得到完整事实。E 新增 10 条有命题的答文都涉及目标 1，含 3 条错题。3 条实质命中在旧 A/B 同题同位置均已部分命中相同要点。12 来源中目标 1 均为后出现的纠正，目标 0 为较早的请求或活动。不能分离时序与类型。建议先讨论保留双题真证据、交叉改变指定主题与独立证据块顺序，检查能否双向随题切换。未批准新实验。

## MEMORY_OPENING_01 · 第一阶段 COMPLETE · REVIEW_FOR_DISCUSSION_ONLY

[第一阶段终审](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/REVIEW.md) · [逐条对照](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/requests.csv) · [统计](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/statistics.json) · [运行清单](https://github.com/moilxyyyyy/AM/blob/5122eb86ad5c5dc4e021fb0895b70029aa123f00/experiment_artifacts/memory_opening_01/MANIFEST.sha256)。无现场代码差异。按冻结协议复审 210 个画布和 4224 个自由位行，129 个自然等价状态与历史精确吻合。双路复算 1421 个结果项一致，六个真实副本变异被拒。私有行及实际设备未独立核实。结论只适用于这批开发请求的局部预测。

- G 是位置 1–7 的 EOS 分数减最佳允许非 EOS 分数的均值，N 是非 EOS 首选位数。10 来源等权。保留原定位置 24 EOS 的首位效应为 −4.0193，来源留一 −4.1911 至 −3.8843，N 增 2.15。27 条 G 全降，16 条 N 增、11 条已满。剔除任一首词组后仍为负。主要门槛通过。
- 已写首位时补回位置 24 的 G 差 −0.0073。近撤 13 对远撤 24 的 G 差 −0.2238，10 来源均降但未达 −0.5。后期 EOS 位置作用较小，不排除多位置累积。
- 第一阶段建议提前对自然，保留全部 48 请求、12 来源，重点看切题、事实、限定和新增错误。原拟提前与延迟路径 22/27 在第 42 轮开始前输入相同，未汇合仅 6 和 26 两来源。此为已有排序推演，未运行完整生成。后续终局结果见上。

## 上一轮 MEMORY_VALUE_GENERATION_01 · COMPLETE · FORMAT_HOLD

暂停扩大本版纯正文指令。独立核验、判读、封存、双路统计、历史敏感性和轨迹核对已结束。

固定 iLLaDA-8B-Instruct 与同一 TRI 适配器，给完整旧记忆 O、新对话 N 和指定单题。原三字段 A、等长三字段 B、纯正文指令 V。主比较为新面板 V−B，12 个来源各 2 题、每题 2 个位置，每臂 48 条。先按来源配对再等权，不能将 48 条当作独立来源。

| 指标 | A | B | V |
|---|---:|---:|---:|
| 严格正确 | 0 | 0 | 0 |
| 要点覆盖 | 9/144 | 10/144 | 0/144 |
| 切题 | 7 | 8 | 0 |
| 残片 | 39 | 35 | 47 |

B 合法数组 13 条，越过 12 条门槛。V 纯正文 0 条、比 B 净增 0 条，低于 24 和 12。47 条首 EOS 前为空，唯一非空的 56/0 front 输出数组且转答另一题。格式关先失败。严格正确率差为零无法说明两种格式等效。严格阈值改用 5、10、15 个百分点均不改变裁决。旧面板每臂 80 条，严格正确 A/B/V 为 2/1/0，旧 A 严格判定与历史一致，不能替代新面板主比较。

## 第一阶段设计依据

47 条空输出的首位在第 56 轮均首选结束符 EOS，第 60 轮为 46 条。首 EOS 实际写入第 62、63、64 轮各 2、1、44 条。V 的首 EOS 后没有非 EOS 词元，调展示截断无法找回正文。候选会变，不能据此推断 EOS 是唯一病因。

先区分开头未稳定与后期 EOS 占位。旧前八位禁 EOS 和第 49 轮提前写入的严格增益都集中于来源 7。本轮只比较局部预测，原 B/V 留作历史参照。

**已有轨迹的可行性检查。** 按[固定运行工件](https://github.com/moilxyyyyy/AM/tree/1a18080625491e6a42a904ce0aba30a87c94e59b/experiment_artifacts/memory_value_generation_01/runs)和终审逐轮表，新 V 第 40 轮首位仍自由、非自然提交、首选非 2 和 7257 且连续三轮同词元、原定提交为 EOS 的有 27/48，涉及 10 个来源，20 条同为 6087。前八位以外若要求未选非 EOS 候选、熵差不超过 0.5 且名次差不超过自由位数的 20%，仅 1 条匹配。不能按 27 个独立来源计算，也不把非数组首词当成正文。以上为开发面板描述，未新增前向。

讨论同画布上分别写入首位、原定位置及两者同时写入，另比较后期近端与远端 EOS。区分即时预测、总策略收益和终局归因，不能用单步差直接判定事实改善。

## 证据边界

同一开发池、指定单题、固定 TRI 和措辞，不能估计自然单更新、真实检索、联合协同或跨架构因果。单顾问判读，外壳可能泄露条件。公开 CPU 回放与服务器现场是不同证据。未独立检验真实分词器、权重、私有浮点矩阵或 GPU 现场。

[独立终审](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/REVIEW.md) · [工程核验](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/engineering.json) · [历史敏感性](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/sensitivity.csv) · [时间线](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/timeline.csv) · [逐轮表](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/rounds.csv) · [逐题表](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/triples.csv) · [逐请求表](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/votes.csv)。用程序筛选所需字段，不把大表整体展开。
