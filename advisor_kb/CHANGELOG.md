# 知识库变更

## KB-20270102-08 · 2027-01-02 北京时间

**完整 2×2 训练配方与推理交叉对照已冻结，待用户转交。尚无新推理或效果裁决。** [正式任务书](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/TASK.md) · [代码锁](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/CODE.sha256) · [执行](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/runner.py) · [复算合同](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/protocol.py) · [评价](https://github.com/moilxyyyyy/AM/blob/17a55c33b44a0e8e467560cb35f435acf7fbce36/native_cross_01/contrasts.py)

唯一主要比较为官方变长下原 INTACT 减 B13 FIX。固定同一 57 来源，原 INTACT-V 输出和首封只读复用。新增 FIX-V、FIX-F、INTACT-F 共 171 请求，硬限 43776 次顶层前向、183180288 输入位置、单共享 A100 80GB 分格 8/3/3 共 14 卡时。F 下配方差、各自 V−F 与交互只作辅助。

顾问已回读冻结分支，核对 152 个父树输入与 8 个新增文件，CPU 冷启动、满额合成台账、38 项变异、历史评分及官方分块外层夹具通过。真实 torch 张量对照、挂载、推理、显存与时间仍待现场核验。

必须由用户转交后，Cursor 才能执行冻结的三格。顾问不启动推理或派发。不训练、不重抽、不扩样、不另做探针。第 6 节七项约定保持原字节。

## KB-20270102-07 · 2027-01-02 北京时间

**B13 FIX 与原 INTACT 交叉预检已终审，静态复用条件通过，建议进入方案冻结。未批准推理。** [任务书](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/TASK.md) · [交付](https://github.com/moilxyyyyy/AM/blob/8d4134db9a65cb986c3fed7bb809714e82fb1ee3/experiment_artifacts/native_cross_00/report.json) · [终审](https://github.com/moilxyyyyy/AM/blob/9393804748f643b02f320a2f0a42dcdb9e3d8d83/native_cross_review/REVIEW.md) · [独立复算](https://github.com/moilxyyyyy/AM/blob/9393804748f643b02f320a2f0a42dcdb9e3d8d83/native_cross_review/audit.py) · [设计建议](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/PLAN.md)

两个终点各 448 键。现场报告 57 对真实前缀一致，公开绑定、历史 INTACT 官方变长 57 条及 0B 评分已复算，安全新增 5/114。新 FIX 统一摘要 1d02be31cce1 已锁，未独立观察私有权重或运行时挂载。历史 DF、FIX-J 均不能代替 FIX FULL。零前向，不重复现场核查。

建议一次冻结完整 2×2，唯一主要比较为官方变长下 INTACT 减 FIX。补 FIX-V、FIX-F、INTACT-F 共 171 请求，最多 43776 次顶层前向、183180288 输入位置，14 卡时仅为建议。若后续获批，先核活动挂载和统一摘要。现场零前向预检与复审完成。未授权新实验、训练、推理、GPU 或派发 Cursor。

## KB-20270102-06 · 2027-01-02 北京时间

**优先核查 B13 FIX 与原 INTACT 的训练配方和解码交叉对照。公开静态核查完成，等待用户转交现场零前向检查。** [现场任务](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/TASK.md) · [研究设计](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/PLAN.md) · [主核查](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/check.py) · [独立复算](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/replay.py) · [变异](https://github.com/moilxyyyyy/AM/blob/86fe2148675b0038f986a6387b85830f8573e8af/native_cross/test_cpu.py)

两轮基座文件表一致，训练共享 309 条 FULL，开发 57 组。原 INTACT 官方变长格可复用，历史安全新增 5/114。旧 DF 有掩码缺陷，FIX-J 是真值计划填写，均不能充当 FIX 直接生成。拟先比较官方变长下两套训练配方，完整交叉还需两行固定画布。若另行批准总计新增 171 请求，最多 43776 次顶层前向及 183180288 输入位置。双路复算和 30 项变异通过。未验现场权重、真实分词或挂载，未启动模型。

准备分支 research/native-cross-00-ready，REF 86fe2148675b0038f986a6387b85830f8573e8af，TASK_SHA 04756b8f6eb2bc5ccb7a9d47968b130d20159c9b94a7ae43bd4637ea6d94efe6。

只查 research/native-cross-00 是否已有结果。待现场回执后，独立核 REF、单父 TIP、唯一报告、两套参数摘要、基座与 57 对前缀。无结果保持等待，遇 HOLD 先查首错。确认与推翻短材料暂缓。仅 CPU 零前向静态预检和用户转交。未授权训练、推理、GPU、新实验或顾问派发。

## KB-20270102-05 · 2027-01-02 北京时间

**确认与推翻配对材料核查完成，暂缓推理。先解决原上下文相容性和单一模板捷径。** [首封](https://github.com/moilxyyyyy/AM/commit/ff352fc1ec2de7bd080495cfdb74ab4780fd775c) · [终审](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/REVIEW.md) · [筛选](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/screen.csv) · [排除](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/direct.tsv) · [材料](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/cards.tsv) · [逐格](https://github.com/moilxyyyyy/AM/blob/5cff0234fd9097a3e1e3f469575f18852d0d63fb/native_h_evidence/cells.csv)

按 0B 语义筛 57 组，单撤、有留且旧项无未决 30，目标原在末尾 8，原文仅改一处可签收 0。另做人工排序 8 组 64 格、直陈 4 组 16 格。排序中按关系词和词序就能确定全部方向。组内提示、证据位置、参考答案均字节对齐，但提示仅为原长的中位 8.46%，未验真实词元。独立来源按任务分开计，不能合并推断。首封及两路静态复验通过。没有模型调用，历史主判不变。

建议讨论保留原 H 与安全 N 前缀能否双向成立，优先核 1、24，另备不共享排序模板的自然复述。建议至少 8 个完整来源，再核真实分词和容量。尚未冻结或放行。仅已完成配对材料零前向审计。未授权新实验、训练、推理、GPU 或派发 Cursor。

## KB-20270102-04 · 2027-01-02 北京时间

同型示范与局部更新零前向核查完成。保留修订材料，暂停扩训，优先辨别更正能否改变写入内容并保全旁支。[首封](https://github.com/moilxyyyyy/AM/commit/feacf626eb77855145b8a9376b4768dca043b3de) · [终审](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/REVIEW.md) · [训练](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/training.csv) · [开发](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/development.csv) · [匹配](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/matches.csv) · [旧值](https://github.com/moilxyyyyy/AM/blob/da1cb6adc68c456db918009c8486e68eba21a4ad/native_h_local/copy.csv)。28 组持续残留中明确并存 17→9，缺纠正核心 5→13。7 组从并存变为无核心，全部只写旧表已有值。重新残留 14、33、44 也只写旧值并丢应留项。新版有效撤净 10 组，6 组未补全、2 组核心正确却丢旁支、2 组可用（16、45）。零前向，首封回读和双路复算通过。非盲事后描述，不推断模型内部机制。原 57 组主分差仍为零。仅已完成既有材料的零前向核查。未授权新实验、训练、推理、GPU 或派发 Cursor。第 6 节不变。


## KB-20270102-03 · 2027-01-02 北京时间

PAIRED 同源对照已终审，安全新增覆盖未见净增益。保留修订材料，暂停扩训。[任务书](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/TASK.md) · [结果](https://github.com/moilxyyyyy/AM/tree/0aa8b1b7844ab25e76e5470cdf642e8f73e8b9af/experiment_artifacts/native_h_paired) · [首封](https://github.com/moilxyyyyy/AM/commit/6b9d39d20460ba5e2523c5f18d6de34606f73aa9) · [终审](https://github.com/moilxyyyyy/AM/blob/0d42a332a6ed5cae5762b60a7956474bd147bd01/native_h_paired_review/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/0d42a332a6ed5cae5762b60a7956474bd147bd01/native_h_paired_review/sources.csv) · [转移](https://github.com/moilxyyyyy/AM/blob/0d42a332a6ed5cae5762b60a7956474bd147bd01/native_h_paired_review/transitions.txt)。REF=DOC ae8d89b348 → TIP 0aa8b1b784 → 首封 6b9d39d204 → 终审 0d42a332a6。公开验收、历史复用、独立掩码和分母重建、首封回读与双路复算通过。3708+4704 次前向，6816+2446 秒。现场私有数值、权重及设备未独立复验。单顾问、非盲、单种子、内层开发、S_assumed。正文归一份额下降，位置配对不保证语义和 dropout 一致，不能证明等效或单因归责。仅复审既有交付。未授权新实验、训练、推理、GPU 或派发 Cursor。第 6 节不变。


## KB-20270102-02 · 2027-01-02 北京时间

长期研究顾问冻结 NATIVE_H_PAIRED_01。[正式任务书](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/TASK.md) · [CPU 验收](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/CPU.txt) · [运行入口](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/runner.py) · [历史与掩码](https://github.com/moilxyyyyy/AM/blob/ae8d89b348b17ea161d12c4279efa7578bc01372/native_h_paired/paired.py)。唯一主要比较为修订目标 PAIRED 减历史原 INTACT。固定历史 57 组输出和首封，0B 主分合计 5/2，均值 5/114。只训练 309 个 H 原来源的修订版。3708 微批、228 步，配对 q、提示、共同正文相对位置和 EOS，按新 B 归一。只评第 228 步的 57 请求。训练 6 小时、生成 8 小时，最多 40188 次顶层前向。仅在用户转交后由 Cursor 按任务书执行一次新臂训练及末步生成。顾问不自行派发、不运行模型，不追加算力、旧臂、种子或其他实验。第 6 节原字节不变。

## KB-20270102-01 · 2027-01-02 北京时间

长期研究顾问完成预检回读与双路复算。[任务书](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/TASK.md) · [现场](https://github.com/moilxyyyyy/AM/tree/1346b7379b3f457358f2a5d224b412265e1e25a2/experiment_artifacts/native_h_preflight) · [终审](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/REVIEW.md) · [独立复算](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/independent.py) · [未改来源诊断](https://github.com/moilxyyyyy/AM/blob/070e4aee41c74fe9bfad4e6be7c8790af6008a62/native_h_preflight_review/diagnostics.json)。修订目标预检通过，建议有条件复用历史 INTACT，只设计一条 paired 修订臂。仅完成零前向预检复审。未批准新实验、训练、推理、GPU 或派发。第 6 节原字节保留。

## KB-20270101-02 · 2027-01-01 北京时间

长期研究顾问冻结 NATIVE_H_REPAIR_PREFLIGHT。[正式任务书](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/TASK.md) · [CPU 验收](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/CPU.txt) · [入口](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/preflight.py) · [布局核算](https://github.com/moilxyyyyy/AM/blob/a9dabd078fa666bbc56b40b3e37ba01a745e50c5/native_h_preflight/layout.py)。本地重放原 INTACT 228 步、3708 条完整曝光，旧 0B 分批及覆盖表字节一致。32 个错误副本被拒绝。已回读冻结文件并隔离重测。新版真实词元数、步数与曝光均待现场核实，不能引用合成夹具代替。只允许用户转交后现场按任务书做 CPU 离线真实分词与静态核算。前向、训练、推理、读权重、GPU 及自行派发均未批准。协作约定未变。

## KB-20270101-01 · 2027-01-01 北京时间

长期研究顾问同步 NATIVE_H_REPAIR_01。309 个 H 来源的修订目标已封存，值得设计同源对照，训练先等真实分词。[首封](https://github.com/moilxyyyyy/AM/commit/ecec62bcfb4f1d3973b041e03179dc9c007a1c5c) · [终审](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/REVIEW.md) · [逐项](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/targets.csv) · [改写](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/edits.txt) · [对照](https://github.com/moilxyyyyy/AM/blob/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd/native_h_repair/cases.csv)。建议先讨论并另批零前向真实分词、模板、EOS、容量、布局及掩码可比性预检。若通过，再议修订目标 INTACT 对原目标 INTACT，保持 57 个开发来源与 0B 口径。只完成材料修订与 CPU 验收。没有新实验、现场预检、训练、推理、算力或派发授权。第 6 节原字节不变。

## KB-20261231-07 · 2026-12-31 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/8aa41e39ed509320bd17fecbc372d2e87fbd6c4c)后完成 NATIVE_H_TARGETS_01。[判读首封](https://github.com/moilxyyyyy/AM/commit/a59cb6707a080dbb2d8cda748054f15811b83f51) · [终审](https://github.com/moilxyyyyy/AM/blob/7a1ab6161572e1f5390588d8ba55bf56f7c0ff06/gmem_research/audits/native_h_targets_01/REVIEW.md) · [训练逐条](https://github.com/moilxyyyyy/AM/blob/7a1ab6161572e1f5390588d8ba55bf56f7c0ff06/gmem_research/audits/native_h_targets_01/training_cases.csv) · [开发对照](https://github.com/moilxyyyyy/AM/blob/7a1ab6161572e1f5390588d8ba55bf56f7c0ff06/gmem_research/audits/native_h_targets_01/development_cases.csv)。
- H 训练目标零前向复核已完成，建议先修监督，再验证模型执行。只完成零前向审计。未批准新实验、训练、推理、算力、改标或派发。第 6 节七项保持不变。

## KB-20261231-06 · 2026-12-31 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/44829e8138bacf4f93b75f37eb1a797f8ea12208)后接收 NATIVE_H_INTACT_01 结果。[任务书](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/TASK.md) · [现场](https://github.com/moilxyyyyy/AM/tree/93cfdc0724497ca1cd52b8458c9534ac49c4f47b/experiment_artifacts/native_h1) · [首封](https://github.com/moilxyyyyy/AM/commit/53dfda4f733d199c1bf04eb15a8bd238b12cba60) · [独立终审](https://github.com/moilxyyyyy/AM/blob/4381f776a77d87377b9ccfb599ff002bb0201af1/gmem_research/audits/native_h1/advisor/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/4381f776a77d87377b9ccfb599ff002bb0201af1/gmem_research/audits/native_h1/advisor/sources.csv)。
- INTACT 基线已终审，保留基线，建议暂停扩训。本轮已结束。无新实验、训练、推理、算力或派发授权。第 6 节七项保持原字节。

## KB-20261231-05 · 2026-12-31 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/d2a8fe51a30f0ef68f98c53ae80849611a66b65f)后冻结 NATIVE_H_INTACT_01，[正式任务书](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/TASK.md) · [现场入口](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/field_run.py) · [CPU](https://github.com/moilxyyyyy/AM/blob/73ca2e10b3290a93e2d540d5941ddb2f49fa8593/native_h1/CPU.txt) · [冻结评价](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/EVALUATION.md)。
- 仅用户转交后由现场按任务书执行。顾问未运行模型，不自行派发或追加实验。 第 6 节七项不变。

## KB-20261231-04 · 2026-12-31 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/bcd113a4c8fad32797138eda64495f364271a8e8)后采用 INTACT，[首封](https://github.com/moilxyyyyy/AM/commit/ed24e8bfe2911974844552ebf4659784e237d223) · [0B 终审](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/REVIEW.md) · [分批](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/steps.csv) · [评价冻结](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/EVALUATION.md)。
- 阶段 0B 零前向核查已完成。未授权训练、推理、GPU、额外实验或自行派发 Cursor。 第 6 节七项不变。

## KB-20261231-03 · 2026-12-31 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/948ed322ddc8381cda2441a63b3e43013628c2f0)后完成 NATIVE_H_STAGE0 公开复算。[现场](https://github.com/moilxyyyyy/AM/tree/e996a55cf39929fe58c1632a88636f4cac326b46/experiment_artifacts/native_h0) · [独立终审](https://github.com/moilxyyyyy/AM/blob/4201f273688cecb5f41367a7702ba711a3c3bbca/gmem_research/audits/native_h0/advisor/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/4201f273688cecb5f41367a7702ba711a3c3bbca/gmem_research/audits/native_h0/advisor/sources.csv)。切窗与完整段监督未通过，HOLD_TRAINING。
- 阶段 0 已闭环。INTACT 仅建议，未批准新实验、训练、推理、GPU 或自行派发 Cursor。 第 6 节七项不变。

## KB-20261231-02 · 2026-12-31 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/436b37b69f119bf2957e1009592f6216acae6727)后完成原生 H 基线零前向核查，[任务书](https://github.com/moilxyyyyy/AM/blob/12d03a48ab7291ed61b4a4da43670de6797a72ab/native_h0/TASK.md) · [离线核查](https://github.com/moilxyyyyy/AM/blob/12d03a48ab7291ed61b4a4da43670de6797a72ab/native_h0/REVIEW.md) · [动作表](https://github.com/moilxyyyyy/AM/blob/12d03a48ab7291ed61b4a4da43670de6797a72ab/native_h0/actions.tsv)。等待用户转交，仅批准 CPU 分词。旧裁决移入断点 opening02，七项约定不变。

## KB-20261231-01 · 2026-12-31 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/4f8ea9484354342ec15426073e3a1ea9067f572b)后优先讨论 iLLaDA 官方方法 H 基线。核对论文、代码和历史数据。指定主题材料暂缓。没有新任务冻结、训练或推理授权。原裁决和七项约定不变。

## KB-20261230-10 · 2026-12-30 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/3e6e07c04b1bb8eaa48e9eb5d76eece65d9de677)后完成[零前向材料核查](https://github.com/moilxyyyyy/AM/blob/0baf323315b4252998b01df3b3697bbb61062611/topic_material/REVIEW.md)。原文按本次筛法 0/20，另查 27。仅有 8 组重述文本候选，真实词元未核，暂缓推理。不改终审及协作约定。

## KB-20261230-09 · 2026-12-30 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/409991ffe4e75bac6ce322f9e97862a3c050fa27)后已同意优先讨论指定主题控制。补记[原面板换序筛查、有效来源与备选对照](CURRENT_STATE.md)。不改终审，不立项，不派发。交接第 6 节原字节不变。

## KB-20261230-08 · 2026-12-30 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/5f6b1c71a8aa54586cda05525b178c0b87a0da2f)后，第二阶段完成交付及独立复审。[第二阶段终审](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/REVIEW.md) · [首封](https://github.com/moilxyyyyy/AM/commit/63b28108adb80d5b20e4b8c6d5c5515bede963b6) · [逐臂统计](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/result.json) · [轨迹](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/trajectory.csv)。按冻结首关停止扩大调度，进入研究讨论。第 6 节七项约定未改。
- 更新版本链、权限、语义与工程证据，记录主题选择、证据时序和类型混杂。没有新实验授权。

## KB-20261230-07 · 2026-12-30 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/21a965bf6a5dac083572b89847a108800e396a90)后第二阶段获批。[第二阶段任务书](https://github.com/moilxyyyyy/AM/blob/8abf9df76989565b57a5e8838ce1207c711eb568/continuation/TASK.md) · [CPU 记录](https://github.com/moilxyyyyy/AM/blob/8abf9df76989565b57a5e8838ce1207c711eb568/continuation/CPU_TESTS.txt)。准备分支已回读并再次通过 CPU 测试。用户转交执行，等待现场回执。未运行模型，未做第二阶段判读。
- 固定 E 对 N，T 仅辅助。冻结复用、预算、语义首封和止损。第一阶段终审保留在 phase1，七项协作约定原字节不变。

## KB-20261230-06 · 2026-12-30 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/5e3589afa0fe5aa0637f40fe37992c7fdcf71bbe)后第一阶段已交付、回读并完成独立复审。[第一阶段终审](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/REVIEW.md) · [逐条对照](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/requests.csv) · [统计](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/statistics.json)。长期顾问进入研究讨论，第二阶段仍未批准。历史判读与交接第 6 节不变。

## KB-20261230-05 · 2026-12-30 北京时间

- [上版](https://github.com/moilxyyyyy/AM/commit/b26fccac194a58a7b6dbe48c5c80504f000eba07)后，仅正文开头第一阶段获批。[正式任务书](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/TASK.md) · [CPU 记录](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/CPU_TESTS.txt)。准备分支已回读，等待用户转交，尚无现场结果。第二阶段须复审后另决。
- 同步恢复点、实验入口及证据边界。上一轮正式断点信息保留在 previous_study，第 6 节七项执行约定保持原字节。


## KB-20261230-04 · 2026-12-30 北京时间

- 在[上一版本](https://github.com/moilxyyyyy/AM/commit/b1d336328469e04119759bee9642f9bc3efa17f4)基础上，同步已选方向与[已有轨迹的可行性检查](CURRENT_STATE.md)。长期研究顾问继续讨论正文开头形成机制。时点、阈值和预算未冻结，未批准推理、训练、算力或 Cursor 派发。
- 保持 MEMORY_VALUE_GENERATION_01 的 COMPLETE、FORMAT_HOLD 与 RESEARCH_DISCUSSION，不重开复审。第 6 节七项协作约定不变。

## KB-20261230-03 · 2026-12-30 北京时间

- 补全首轮[精简交接](HANDOFF.md)第 6 节的七项执行约定，包括独立分支、冻结交付、共享设备和失败恢复。公开版不复刻私人对话。用户发送的[启动词](START.txt)明确授权范围，文档本身不产生权限。
- [上一版本](https://github.com/moilxyyyyy/AM/commit/7060b4da79a3ce4bc2efc7225d08fad4daefca51)的阶段和裁决不变。断点另存第 6 节摘要，防止更新研究状态时意外删减。原启动词仍可读到完整交接。

## KB-20261230-02 · 2026-12-30 北京时间

- 新增[精简交接](HANDOFF.md)与[固定启动词](START.txt)。长期顾问负责同一提交同步交接、断点及摘要，发布后按固定版本重新读取验证。
- [上版知识库](https://github.com/moilxyyyyy/AM/commit/cde14df7293ceb6fd10424069434072dcc2ebfac)的研究裁决及证据不变。本次仅调整接续方式，没有新实验或重新判读。

## KB-20261230-01 · 2026-12-30 北京时间

- 首次建立独立知识库，基线为 [建库时 main](https://github.com/moilxyyyyy/AM/commit/1b80571cae24ac2fa2d80d3a3411d14a8614d2f2)。保留正文生成轮 [独立终审](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/REVIEW.md) 的 FORMAT_HOLD，未重复推理、重新判读或变动原判。
- 收录研究沿革、28 条既存分支的版本地图、协作约定、工程与独立复审规程。由长期顾问决定是否分流、准备交接并主动维护记录。当前任务为方向讨论。
- 原审计阶段性 DRAFT 与旧 WAIT 仅备追溯。历史长度标签仍缺失。当前知识库的实际提交由 Git 分支解析，精简交接另附已验证快照。
