# 研究沿革与不能跨越的证据边界

## 1　我们在研究什么

长期目标是验证掩码扩散模型能否借助多个非连续待填区之间的双向信息，整合旧记忆和新增对话，覆盖多条不同事实，保留纠正与限定，减少跨条重复和冲突。最终要比较同一扩散模型联合与逐条生成，再与自回归对照。当前单题表现尚弱，联合与逐条的难度和机会数不同，先分清识别、主题选择、正文生成、事实保真、结构可解析性。不能把跨家族差异解释为架构因果，也不预设扩散一定更好。

## 如何使用历史结论

以下保留历次复审摘要。固定提交与[实验索引](EXPERIMENT_INDEX.md)供定向追溯。历史判读沿用原记录，本次整理未重判。旧路线的 READY、WAIT、模拟测试与生产端统计不能直接覆盖后续独立裁决。

| 路线与固定证据 | 当时结论及不可跨越的边界 |
|---|---|
| [分层诊断](https://github.com/moilxyyyyy/AM/tree/2ad5d1af0bcf71110359bfa645107ebcc0c6285b/basediag) | TRI 为微调扩散，BASE 在历史模型比较中指未挂适配器的扩散基座，AR 是微调自回归。双目标来源指定单题和输出两题覆盖机会不同。自然单条来源只有 1 个，不能估计自然单条能力。 |
| [主题与事实辨认](https://github.com/moilxyyyyy/AM/tree/8e82d25c7f94e4447ce9d9dbcfb5adeb9184629d/topicdiag) | TRI 同题 96/96，真实异题干扰 77/96，缺证据弃答 50/96 未过 72 门槛。20 个稳定辨认目标里，后置自由写全只有 3 个。轮换不是独立来源，不能断言理解过关。 |
| [长度与证据](https://github.com/moilxyyyyy/AM/tree/5a24d9a15c7cf039d26b7ba12486727beaa5fc9f/lengthdiag) | 前八位禁 EOS，残片 15→3，严格 6→8/48，合法且正确仍 6，增益仅来源 7。UNRESOLVED。TRI 缺证据 other+ 最高并列 9/48，INTERFACE_HOLD。不可按任意顺序破并列。 |
| [边界时点](https://github.com/moilxyyyyy/AM/tree/04e2f22675d1adb784c47ae6cfb630dd35f437d4/boundarydiag) | 26 对分叉、22 对恒等。第 49 轮提前提交前部候选，合法 33→41，重判完整正确 5→6/48。只救回来源 7，HOLD。干预同时改变两个位置，无法分离纯 EOS 延迟。 |
| [竞争正式结果](https://github.com/moilxyyyyy/AM/commit/3573a37096bc0557261f7fdc109b7005b3950eda) · [顾问复审](https://github.com/moilxyyyyy/AM/blob/fe49278f2743925058734e397ae5872beecc7f44/gmem_research/audits/memory_competition_01/advisor/MEMORY_COMPETITION_01_REVIEW.md) | 对真实异题作等长中性替换，严格 5→9/48，新增仅来源 4、7。10 个写成另一题的转为 6 部分、4 残片、0 严格。HOLD。前两轮材料退修，第三轮才放行。不要误读 prep、panel、run、shared 为正式结果。 |
| [定位正式结果](https://github.com/moilxyyyyy/AM/commit/7516b15d6264944e0190979ad6245ce6cf5e1207) · [顾问复审](https://github.com/moilxyyyyy/AM/blob/99d1eb86fff1d24acb65f8b29212562e17652791/gmem_research/audits/memory_evidence_localization_01/advisor/REVIEW.md) | 20 来源 40 题。A 原始、C 全零、L 正确定位，严格均 2/80，切题 15/24/30，合法 26/36/38。L−C 一救一损，STOP_MARK。139 条残片的最终首 EOS 都在第 61–64 轮才写入，不能当作展示截断或因果证明。 |
| [早期 MIXVAL](https://github.com/moilxyyyyy/AM/blob/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/fixv3_mix_value_only_01/REPORT.md) · [独立审计](https://github.com/moilxyyyyy/AM/blob/df378b4b0ac05824304e609009273f422f5a1aeb/gmem_research/audits/mixval_independent_review_01/README.md) | 词面代理约 0.2254→0.1456。旧验收器有缺口，保留 INCOMPLETE 与 formal_route=null。先看独立审计，不以 READY 覆盖。 |

竞争原判提交 `8ef92770a780ce2bb33fa9fa21b78f91351d981a`，定位原判提交 `b2c8f0ef3335d69a582b92548a4837d26c1f2d97`。定位审计在 audit/memory-evidence-localization-advisor-01，竞争审计在 audit/memory-competition-advisor-01。早期长度轮的 Length_Evidence_Audit.zip 或 labels.jsonl 原件（期望 SHA-256 `a47f216fca4a9e63df0a9536e09c1bb1d5fb37ac54cac465de20938def9dc855`）后续查找仍 MISSING。不能据 6 和 5 的汇总差推断具体哪题，也不重复派发寻找。它不妨碍本轮使用已在库的定位旧判。

追根时参照原协议 DLM_Generative_Memory_Research_Plan_v3.2.md 和 CURSOR_TASK_DLM_Generative_Memory_v3.2.md。AlpsBench v4 T2-H 完整任务为 O + H₀ + N₀。历史探索训练 fit、H、I=1、F=1 共 309/385，inner_dev 57/69 组共 119 条，采用 S_assumed，未认证 S_cert。当前诊断有自己的输入边界。历史掩码修正见 ab_maskfix_12 和 ab_maskfix_b13，结构约束见 fixv3_dingo_joint_01，尾部干预见 fixv3_tail19_01、fixv3_fixed_pos19_01。结构合法不等于事实正确，跨槽词元变化不等于语义协同。除非关键证据冲突，不必重做这些旧项目。

## 正文生成轮与后续决策

固定 TRI 去掉三字段输出要求后，V 的纯正文采用 0/48。B 原来 8 条切题在 V 下全部消失。[独立终审](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/REVIEW.md)裁决 FORMAT_HOLD。不能据此断言结构负担没有作用。见[当前状态](CURRENT_STATE.md)。

已查长度与边界干预，[正文开头第一阶段](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/TASK.md)已完成。保留 EOS 时首位效应 −4.0193，近远差 −0.2238。[第一阶段终审](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/REVIEW.md) · [逐条对照](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/requests.csv) · [统计](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/statistics.json)。[第二阶段](https://github.com/moilxyyyyy/AM/blob/8abf9df76989565b57a5e8838ce1207c711eb568/continuation/TASK.md)已完成。[第二阶段终审](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/REVIEW.md) · [首封](https://github.com/moilxyyyyy/AM/commit/63b28108adb80d5b20e4b8c6d5c5515bede963b6) · [逐臂统计](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/result.json) · [轨迹](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/trajectory.csv)。严格 0→0，实质 0→3，仅两来源，STOP_EXPANSION。E−N 评估调度策略，T 与 E 大量汇合，不能充当独立重复。新增命题全部偏向后出现的纠正题。未分离题目类型、内容与先后顺序，不能据此断言近因效应。若重新讨论联合生成、辨认与生成差距，先核单位、可答机会和信息条件，避免把轮换当作新来源。

## 原生 H 方法基线阶段 0

2026-12-31。[现场](https://github.com/moilxyyyyy/AM/tree/e996a55cf39929fe58c1632a88636f4cac326b46/experiment_artifacts/native_h0) · [独立终审](https://github.com/moilxyyyyy/AM/blob/4201f273688cecb5f41367a7702ba711a3c3bbca/gmem_research/audits/native_h0/advisor/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/4201f273688cecb5f41367a7702ba711a3c3bbca/gmem_research/audits/native_h0/advisor/sources.csv)。零模型前向。全序列切窗使长度至少 6144 的 24 组仅 34/288 次完整。即使不计二次切分仍有 3 组十二轮全跨窗。309 组单条均放得下。维持 HOLD_TRAINING，建议单列整条隔离变体，未验证训练效果。

## INTACT 阶段 0B

2026-12-31。[首封](https://github.com/moilxyyyyy/AM/commit/ed24e8bfe2911974844552ebf4659784e237d223) · [0B 终审](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/REVIEW.md) · [分批](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/steps.csv) · [评价冻结](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/EVALUATION.md)。单样本隔离解决结构切断，未改变全序列目标，不能认定改善效果或严格复刻。评价修正旧项冲突与部分任务材料归属，单顾问非盲，原表并列。训练另决。

## INTACT 训练冻结

2026-12-31。[正式任务书](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/TASK.md) · [现场入口](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/field_run.py) · [CPU](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/CPU.txt) · [冻结评价](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/EVALUATION.md)。上游生成器锁定，训练为完整样本隔离 LoRA 方法适配。未取得现场结果，不推断有效性。

## INTACT 基线终审

2026-12-31。[任务书](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/TASK.md) · [现场](https://github.com/moilxyyyyy/AM/tree/93cfdc0724497ca1cd52b8458c9534ac49c4f47b/experiment_artifacts/native_h1) · [首封](https://github.com/moilxyyyyy/AM/commit/53dfda4f733d199c1bf04eb15a8bd238b12cba60) · [独立终审](https://github.com/moilxyyyyy/AM/blob/4381f776a77d87377b9ccfb599ff002bb0201af1/gmem_research/audits/native_h1/advisor/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/4381f776a77d87377b9ccfb599ff002bb0201af1/gmem_research/audits/native_h1/advisor/sources.csv)。INTACT 基线已终审，保留基线，建议暂停扩训。唯一主比较 INTACT−BASE，57 组等权安全新增覆盖 4.39% 对 0，差 +4.39 个百分点，4 胜 53 平 0 负，描述区间 +0.88 至 +9.65，512 种共同解释不变。有效列表 49 对 0，完全成功 1 对 0。INTACT 语义新增 6/104、保留 50/88、退休 12/53，41/57 有风险。BASE 全部以思考标记开头，52 条触顶。共同有效为零，不能隔离格式以外的事实选择增益。单顾问、非双盲、单种子、内层开发。45、57 号都出现新旧并存。建议先讨论零前向核查训练目标中的明确纠正、旧值残留与应保留项，区分示范问题和模型未执行。未开展该核查。本轮已结束。无新实验、训练、推理、算力或派发授权。

## H 训练目标纠正复核

2026-12-31。[判读首封](https://github.com/moilxyyyyy/AM/commit/a59cb6707a080dbb2d8cda748054f15811b83f51) · [终审](https://github.com/moilxyyyyy/AM/blob/7a1ab6161572e1f5390588d8ba55bf56f7c0ff06/gmem_research/audits/native_h_targets_01/REVIEW.md) · [训练逐条](https://github.com/moilxyyyyy/AM/blob/7a1ab6161572e1f5390588d8ba55bf56f7c0ff06/gmem_research/audits/native_h_targets_01/training_cases.csv) · [开发对照](https://github.com/moilxyyyyy/AM/blob/7a1ab6161572e1f5390588d8ba55bf56f7c0ff06/gmem_research/audits/native_h_targets_01/development_cases.csv)。309 组中 252 组明确需替换，245 组表达纠正，93 组旧错仍在，其中 90 组新旧并存。155 组写对并撤旧，135 组还保全明确应留项，真正兼有撤与留的有效示范 109/199。旧 934 项中应撤 276、应留 616、未决 42，残留 97、误删 36。未逐字复审所有历史或认证每个新增。单顾问非盲，S_assumed。沿用 57 组开发原判。44 组需撤且有效，34 组残留，12 组误删。原开发目标明确旧项均处理正确的其中 20 组仍有 18 组模型残留。不能从观察分解监督与执行的因果份额。建议讨论同源目标纠正、保留与冲突清单，暂不修标或训练，不直接拿 135 条缩样。

## 同源监督修订

2027-01-01。**309 个 H 来源的修订目标已封存，值得设计同源对照，训练先等真实分词。** [首封](https://github.com/moilxyyyyy/AM/commit/ecec62bcfb4f1d3973b041e03179dc9c007a1c5c) · [终审](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/REVIEW.md) · [逐项](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/targets.csv) · [改写](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/edits.txt) · [对照](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/cases.csv)

来源、输入与旧审计不变，273 条目标改变。252 个明确替换来源中写对、撤旧且保留的示范 135→252，兼有撤留义务的 109→199（共 199）。934 项中撤 276、保留 616，另 42 项未决留 6、撤原断言 36。按修订规则旧错残留 97→0，误删 36→0。原新增 620 项逐项处理。单顾问非盲，S_assumed，构造覆盖不能当模型准确率。两路还原 309 条字节相同，40 个变异按预期拒绝。

共 1290→1180 项，答案总字节下降但 64 条变长。未重分词，不沿用旧答案边界或直接认定 228 步仍可比。保守剔除未决与既有风险的计分为 118→222，分母仍为 252。230 号分离机型和快充，234 号八项改称谓，145 号保留罚单。历史开发 44 个可判替换来源有 34 个仍含旧值。新旧训练目标同时改变内容、范围、时间和长度，仅可检验整套修订。

## 修订目标可比性预检

2027-01-01。309 对 H 修订目标的零前向预检已冻结，待用户转交，现场结果未知。[正式任务书](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/TASK.md) · [CPU 验收](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/CPU.txt) · [入口](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/preflight.py) · [布局核算](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/layout.py)。dynamic 沿用原动态分批和每轮连续随机流。fixed 固定旧成员，按新长度和连续流复算。paired 另配对旧 q、提示、共同正文位置和 EOS 掩码，仅对增量独立抽取。均按每步实际总词元归一。三份静态核算不产生三组训练。保留 57 个开发来源原判，无开发分词。

## 修订目标预检终审

2027-01-02。修订目标预检通过，建议有条件复用历史 INTACT，只设计一条 paired 修订臂。[任务书](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/TASK.md) · [现场](https://github.com/moilxyyyyy/AM/tree/1346b7379b3f457358f2a5d224b412265e1e25a2/experiment_artifacts/native_h_preflight) · [终审](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/REVIEW.md) · [独立复算](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/independent.py) · [未改来源诊断](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/diagnostics.json)。309 对均通过，正文 37416→33837，最长含 EOS 307。每轮 1202803 词元，12 轮共 3708 微批、228 步。主要核算 dynamic 仅 7 个来源换步，但与 fixed 一样，提示掩码全同仅 14/3708，EOS 翻转 1850。36 条未改目标的正文仍有 27157/54828 个位置翻转。paired 保留原批次、q、提示、共同正文相对位置和 EOS 的掩码，未改 432 次全部复现。所有 228 步 B 均变。paired 正文被遮 202717，3670 次有信号，每来源至少 10 次。归一正文系数份额 30945→28075 ppm，非实际损失。旧输出只适合作单种子历史对照。相同位置不保证同事实，LoRA dropout 及内核未严格配对。目标为整套修订的开发收益。事前 dynamic 主核算不变，paired 是下一阶段建议。独立核对 912 步与 1236 行覆盖，汇总字节一致。私有词元未独立重分词。

## 同源配对单臂冻结

2027-01-02。paired 修订目标单臂方案已冻结并回读，待用户转交，现场状态未知。[正式任务书](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/TASK.md) · [CPU 验收](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/CPU.txt) · [运行入口](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/runner.py) · [历史与掩码](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/paired.py)。唯一主要比较为修订目标 PAIRED 减历史原 INTACT。固定历史 57 组输出和首封，0B 主分合计 5/2，均值 5/114。只训练 309 个 H 原来源的修订版。3708 微批、228 步，配对 q、提示、共同正文相对位置和 EOS，按新 B 归一。只评第 228 步的 57 请求。训练 6 小时、生成 8 小时，最多 40188 次顶层前向。历史 118 文件已锁，57 输出与判读绑定、独立噪声、计数、合成损失和 54 个变异验证通过。首个真实前向前须核旧基座和初始 LoRA 张量摘要，不从旧末步续训。真实 PyTorch、分词复建、GPU 及新模型效果待现场。单种子、非盲，位置配对不代表事实或 dropout 完全相同。复用失败停审，不能自行重跑对照。

## 2027-01-02 · PAIRED 同源终审

**PAIRED 同源对照已终审，安全新增覆盖未见净增益。保留修订材料，暂停扩训。** [任务书](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/TASK.md) · [结果](https://github.com/moilxyyyyy/AM/tree/0aa8b1b7844ab25e76e5470cdf642e8f73e8b9af/experiment_artifacts/native_h_paired) · [首封](https://github.com/moilxyyyyy/AM/commit/6b9d39d20460ba5e2523c5f18d6de34606f73aa9) · [终审](https://github.com/moilxyyyyy/AM/blob/0d42a332a6ed5cae5762b60a7956474bd147bd01/native_h_paired_review/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/0d42a332a6ed5cae5762b60a7956474bd147bd01/native_h_paired_review/sources.csv) · [转移](https://github.com/moilxyyyyy/AM/blob/0d42a332a6ed5cae5762b60a7956474bd147bd01/native_h_paired_review/transitions.txt)

唯一主要比较 PAIRED 减历史 INTACT，57 组等权均为 2.5/57（4.39%），差 0.00 个百分点，2 胜 52 平 3 负，描述区间 −4.39 至 +5.26。512 种共同解释不变。旧→新有效 49→52，完整新增 6→8/104，保留 50→49/88，退休 12→13/53，风险 41→38/57。固定旧有效有撤旧义务的 44 组，退休均 12/48，保留 45→40/71，新版 3 组无效。16、45 转好，8、51、56 回退。

REF=DOC ae8d89b348 → TIP 0aa8b1b784 → 首封 6b9d39d204 → 终审 0d42a332a6。公开验收、历史复用、独立掩码和分母重建、首封回读与双路复算通过。3708+4704 次前向，6816+2446 秒。现场私有数值、权重及设备未独立复验。单顾问、非盲、单种子、内层开发、S_assumed。正文归一份额下降，位置配对不保证语义和 dropout 一致，不能证明等效或单因归责。

建议先讨论零前向核查同型示范覆盖与局部更新，聚焦持续残留、连带误删及真正替换。按需查历史差分和定位工作，避免重复干预。仅复审既有交付。未授权新实验、训练、推理、GPU 或派发 Cursor。

## 2027-01-02 · 同型示范与局部更新

**同型示范与局部更新零前向核查完成。保留修订材料，暂停扩训，优先辨别更正能否改变写入内容并保全旁支。** [首封](https://github.com/moilxyyyyy/AM/commit/feacf626eb77855145b8a9376b4768dca043b3de) · [终审](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/REVIEW.md) · [训练](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/training.csv) · [开发](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/development.csv) · [匹配](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/matches.csv) · [旧值](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/copy.csv)

核 309 个 H、252 个明确替换与固定 44 组。按同操作、同撤旧数、同有无保留义务，有示范 40/44，持续残留 25/28，转好 1/2，重新残留 3/3。再对齐旧表撤留位置和附加条数则持续残留 15/28。操作匹配不能认证语义充分。

28 组持续残留中明确并存 17→9，缺纠正核心 5→13。7 组从并存变为无核心，全部只写旧表已有值。重新残留 14、33、44 也只写旧值并丢应留项。新版有效撤净 10 组，6 组未补全、2 组核心正确却丢旁支、2 组可用（16、45）。零前向，首封回读和双路复算通过。非盲事后描述，不推断模型内部机制。原 57 组主分差仍为零。

建议先讨论同旧表、对称确认与推翻的材料可识别性，分开看证据跟随、旧值冲突和无关保留。先查历史差分、定位及竞争干预，不重复已做条件。仅已完成既有材料的零前向核查。未授权新实验、训练、推理、GPU 或派发 Cursor。

## 确认与推翻配对材料 · 2027-01-02

**确认与推翻配对材料核查完成，暂缓推理。先解决原上下文相容性和单一模板捷径。** [首封](https://github.com/moilxyyyyy/AM/commit/ff352fc1ec2de7bd080495cfdb74ab4780fd775c) · [终审](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/REVIEW.md) · [筛选](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/screen.csv) · [排除](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/direct.tsv) · [材料](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/cards.tsv) · [逐格](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/cells.csv)

按 0B 语义筛 57 组，单撤、有留且旧项无未决 30，目标原在末尾 8，原文仅改一处可签收 0。另做人工排序 8 组 64 格、直陈 4 组 16 格。排序中按关系词和词序就能确定全部方向。组内提示、证据位置、参考答案均字节对齐，但提示仅为原长的中位 8.46%，未验真实词元。独立来源按任务分开计，不能合并推断。首封及两路静态复验通过。没有模型调用，历史主判不变。

建议讨论保留原 H 与安全 N 前缀能否双向成立，优先核 1、24，另备不共享排序模板的自然复述。建议至少 8 个完整来源，再核真实分词和容量。尚未冻结或放行。仅已完成配对材料零前向审计。未授权新实验、训练、推理、GPU 或派发 Cursor。

## 交叉对照可行性 · 2027-01-02

**优先核查 B13 FIX 与原 INTACT 的训练配方和解码交叉对照。公开静态核查完成，等待用户转交现场零前向检查。** [现场任务](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/TASK.md) · [研究设计](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/PLAN.md) · [主核查](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/check.py) · [独立复算](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/replay.py) · [变异](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/test_cpu.py)

两轮基座文件表一致，训练共享 309 条 FULL，开发 57 组。原 INTACT 官方变长格可复用，历史安全新增 5/114。旧 DF 有掩码缺陷，FIX-J 是真值计划填写，均不能充当 FIX 直接生成。拟先比较官方变长下两套训练配方，完整交叉还需两行固定画布。若另行批准总计新增 171 请求，最多 43776 次顶层前向及 183180288 输入位置。双路复算和 30 项变异通过。未验现场权重、真实分词或挂载，未启动模型。

准备分支 research/native-cross-00-ready，REF 86fe2148675b0038f986a6387b85830f8573e8af，TASK_SHA 04756b8f6eb2bc5ccb7a9d47968b130d20159c9b94a7ae43bd4637ea6d94efe6。

只查 research/native-cross-00 是否已有结果。待现场回执后，独立核 REF、单父 TIP、唯一报告、两套参数摘要、基座与 57 对前缀。无结果保持等待，遇 HOLD 先查首错。确认与推翻短材料暂缓。仅 CPU 零前向静态预检和用户转交。未授权训练、推理、GPU、新实验或顾问派发。

## 交叉预检终审 · 2027-01-02

**B13 FIX 与原 INTACT 交叉预检已终审，静态复用条件通过，建议进入方案冻结。未批准推理。** [任务书](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/TASK.md) · [交付](https://github.com/moilxyyyyy/AM/blob/8d4134db9a65cb986c3fed7bb809714e82fb1ee3/experiment_artifacts/native_cross_00/report.json) · [终审](https://github.com/moilxyyyyy/AM/blob/9393804748f643b02f320a2f0a42dcdb9e3d8d83/native_cross_review/REVIEW.md) · [独立复算](https://github.com/moilxyyyyy/AM/blob/9393804748f643b02f320a2f0a42dcdb9e3d8d83/native_cross_review/audit.py) · [设计建议](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/PLAN.md)

两个终点各 448 键。现场报告 57 对真实前缀一致，公开绑定、历史 INTACT 官方变长 57 条及 0B 评分已复算，安全新增 5/114。新 FIX 统一摘要 1d02be31cce1 已锁，未独立观察私有权重或运行时挂载。历史 DF、FIX-J 均不能代替 FIX FULL。零前向，不重复现场核查。

建议一次冻结完整 2×2，唯一主要比较为官方变长下 INTACT 减 FIX。补 FIX-V、FIX-F、INTACT-F 共 171 请求，最多 43776 次顶层前向、183180288 输入位置，14 卡时仅为建议。若后续获批，先核活动挂载和统一摘要。现场零前向预检与复审完成。未授权新实验、训练、推理、GPU 或派发 Cursor。

## 交叉对照冻结 · 2027-01-02

**完整 2×2 训练配方与推理交叉对照已冻结，待用户转交。尚无新推理或效果裁决。** [正式任务书](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/TASK.md) · [代码锁](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/CODE.sha256) · [执行](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/runner.py) · [复算合同](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/protocol.py) · [评价](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/contrasts.py)

唯一主要比较为官方变长下原 INTACT 减 B13 FIX。固定同一 57 来源，原 INTACT-V 输出和首封只读复用。新增 FIX-V、FIX-F、INTACT-F 共 171 请求，硬限 43776 次顶层前向、183180288 输入位置、单共享 A100 80GB 分格 8/3/3 共 14 卡时。F 下配方差、各自 V−F 与交互只作辅助。

单终点、单种子、历史时间差与训练任务配比不同，不能隔离单项掩码效应。
