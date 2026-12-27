# FIX-V3 终点的 DINGO 约束解码实验任务书 v1.0

**协议 `FIXV3_DINGO_JOINT_01`　｜　2026-12-27　｜　交给 Cursor 执行**

> EXPLORATORY_ONLY · T2_H · S_ASSUMED · INNER_DEV · ORACLE_PLAN · SINGLE_SEED · NO_AI_REVIEW · NOT_FOR_FORMAL_CLAIMS

## 0　授权范围和完成定义

只新增一个推理臂 **FIX-J+DINGO**（下称 DGO），在 B13 的 FIX-V3 第 174 步终点上，按冻结顺序运行 57 个来源、119 个槽。全程不更新权重。原始 FIX-J（J）和 AR 直接读取 B13 文件。另由 J 在 CPU 上计算一次固定的补尾参照 CLOSE。**核心比较是 DGO 对 CLOSE，DGO 对 J 描述总变化，AR 仅提供任务参照。**

本轮要判断约束解码能否在廉价闭合已经能修好的部分之外，增加整组严格可交付、包含多个不同文本且不照抄保留旧值的候选。旧 DINGO 的普通合法率曾达 57/57，按更严格口径只有 33/57。语法可接受、字段非空白、文本不同、事实正确是四个层次。本轮只能实测前三层。数据已看过并用于设计，不能作独立确认性检验。

执行止于 **独立封存、机械评分、回放验收、报告和归档**。不得调用 B13 CLI，不得推进其状态，禁止新旧输出 AI Review、人工语义打分、注册、CAL、制包及外部模型调用。禁止 FIX-S、其他模型推理、重训、等算力追加臂、参数搜索、历史输出复评、recovery、A_REL、E2V、S 审核、修改正式 v3.2 或旧任务书。禁止按生成内容挑选请求、跳过失败、修正 DGO 输出、切换语法或重抽。任务书中的 DGO 是独立探索协议，不修改原任务书 §9 禁用约束的 B13 判定。

B13 的 `status.execution=WAIT_CHANNEL`，`decision.execution=WAIT_REVIEW`。二者分别保留。原 `B_J=7/57`、`STOP_DELIVERY / NOT_ASSESSED / NOT_ESTIMABLE / REPORT_ONLY`、`FIX-S=SKIP_UPPER_BOUND` 均不变。DGO 成功也不触发任何后续实验。

## 1　基线、路径和变更边界

[仓库基线](https://github.com/moilxyyyyy/AM/tree/ccc792c9a8d85e5ab158bc78be9deb3c881ed62b) 为 `h-explore-s-assumed-v1` 的 `ccc792c9a8d85e5ab158bc78be9deb3c881ed62b`（下称 BASE），父提交 `60c39969d949d1377ff6ab26637cfc84c0002ba6`。B13 run_id 固定为 `b13-20261227-e4f76220`。在有本地权重的原机器执行。先记录 HEAD、分支、工作区差异，核对 BASE 祖先关系、分支、相关旧文件的工作树、索引和 BASE 的字节与模式，不重置、不覆盖用户改动。相关旧文件漂移或目标目录已有不明结果时先停。无关改动保留在原处。

| 简写 | 绝对路径或相对上级的路径 | 使用方式 |
|---|---|---|
| R | `/data/lxy/agent_memory` | Git 根 |
| P | `R/gmem_research` | 命令工作目录 |
| B、T | `P/runs/ab_maskfix_b13`、`R/experiment_artifacts/ab_maskfix_b13` | 旧结果、旧数据，只读 |
| V | `P/runs/v3_h_exploratory_01/dingo_hfill_v1` | 旧集成，只读 |
| O1、D1 | `P/runs/fixv3_dingo_joint_01`、`R/experiment_artifacts/fixv3_dingo_joint_01` | 本轮报告与锁、本轮预测与评估数据 |
| W | `R/.local_runs/fixv3_dingo_joint_01` | 本轮隔离依赖、DFA 缓存、临时文件和进程锁，禁止入库 |

只新增 O1、D1、W、`P/src/gmem/fixv3_dingo/`、`P/tests/fixv3_dingo/`、`P/configs/ab/fixv3_dingo.yaml` 及 R 下 CURSOR_TASK_DLM_Memory_FIXV3_DINGO_v1.0.md、CURSOR_START_FIXV3_DINGO_v1.0.txt。禁止修改现有包入口、旧配置、旧测试、vendor、旧工件、全局 Git 配置和 .gitignore。旧源码直接导入纯函数。建议新包按 `__main__, lock, runtime, guard, decode, replay, compare, report, deliver` 分模块。CLI 和文件契约必须遵守本文。

### 1.1　新增配置全文

```yaml
protocol: FIXV3_DINGO_JOINT_01
run_id: fixv3_dingo_joint_01
base_commit: ccc792c9a8d85e5ab158bc78be9deb3c881ed62b
parent_run_id: b13-20261227-e4f76220
arm: FIX-J+DINGO
task: T2
view: H
population: inner_dev
assumption: S_ASSUMED
plan: P_STAR
schema: value_label_time_scope
model: /data/lxy/agent_memory/models/iLLaDA-8B-Instruct
endpoint: FIX
seed: 42
decode: {mode: joint, width: 96, context: 8192, rounds: 64, temperature: 0, cfg_scale: 0, batch_size: 1, resample: false}
projection: {remaining_tokens: 0, require_complete: true, greedy: false, defer_validation: true}
scheduler: {allow_shared: true, max_workers: 2, resource_poll_seconds: 30}
bootstrap: {seed: 2701, replicates: 10000}
train: false
review: false
serial: false
formal: false
```

配置只允许上列值，拒绝未知键、重复键、环境变量覆盖研究参数和未授权 CLI 开关。实现中的常量、下列摘要、评估规则及测试与代码一起锁定。路径只定位到上述对应文件。本文中 J、DGO、CLOSE、AR 是表格简写，持久化方法键统一使用 FIX-J、FIX-J+DINGO、CLOSE、AR，CLOSE_REGEX 仅作敏感性列。

### 1.2　锁定原件

用二进制流 SHA256，以下均为文件原始字节，唯一例外是另列的张量摘要。CPU 预检和最终验收各核一次。发布清单的 28 项按 R 相对路径逐项核对摘要，不执行清单中的脚本。盲输入单独校验。预检只对 gold 做字节校验，解析 gold 限于封存后的独立评分进程。禁止解析历史审核票。

```text
P/audits/ab_maskfix_b13/prediction_release_01/manifest.sha256  2f586acedbd79cb487634390b055876001ad26590545958dee7607f35e8b0459
B/freeze.json  172964c6fe5a4f58e1a3d6e6ad188b21da7dd3c679224c9e7a4296b4222ae0ea
B/locks/endpoints.json  2186d859c816714f7518e722a576db209a5fe06b95c9772cea4f3d2462695d9b
B/env/model_fingerprints.json  2cedfb3b0cf14accecdb76912e422111a3247a1ac6657cf307dee6a2c2408dfb
B/status.json  3e3bba03c4196c712be1031a0324108e858ff08f651c4ef1ed607b70722b4605
B/decision.json  2a9a159cfa0b34f83ece04670b3f425ae3eaf48b6666e8e7daa5dbf9f4f150db
B/structural.json  f9666b898d55a77313481a03a791a6acdb6bd350997736afc013657e73b336b1
T/infer/inputs.jsonl  7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0
T/score/gold.jsonl  8a46a1d53d1916d67b9f6fae2339d0c3499eb80b0d29b3201b709efa0d28b79c
T/pred/seal.json  11b1d5c0dc03ab4c1455f4284be9b1abeb3fc912ec1ce3a18fca46c7e236adc8
T/pred/raw/FIX-J.jsonl  19424a3c1a10042bbb4ac25f273a12ce199ff8ab0c307af8a30433851083881f
T/pred/FIX-J.jsonl  8cb0e809d23c7f0f74e521c7bc4d3245d1ff3036b3487623ef20d6720bd38302
T/pred/raw/AR.jsonl  6872025376517d7d3234b4048e9f1cf6e27a489b0036f911bf7f07b347bb2eb4
T/pred/AR.jsonl  28b16558a84b7ce6fa0c1e961f3edceec2dc12d84c5f0327116060229eca4c86
T/train/FIX/ADAPTER_OK.json  1707f263563ee8779725515c613f2b448cc481b898ee3104b24505bafb84903d
T/train/FIX/adapter/adapter_config.json  f3ba2546e86867099abadd30d89515bc2945cb466522997b0c285dac59425ef6
T/train/FIX/adapter/adapter_model.safetensors  ca9ba3692a67067714b1fa6f4bb00196ebc8a1e05b7ead865ea923093732aa5b
V/dingo_fill.py  840b09f84df0085135cec4f8b9572797ed5795d4540e55d03de2989b122ad7ed
V/schema_regex.json  3ffbde4c664eee704e4c6e539e5f421684977e5789b0df38867b92b4e92e0472
V/vendor/DINGO/src/models/constrained_decode.py  497a98d76aac72186ce99533a93a6720a1ca4b4959ae7af42eaa2b09a938481c
V/vendor/DINGO/src/dfa.py  556a3a4091d382e7e98bb4b428f0ea6c761c9583ea578591a896ccaa33c6d818
```

交叉核对 freeze.eval、freeze.lock_sha256 各锁、B/locks/code.json 全部登记文件与模式、seal 中两臂摘要、structural、endpoints、ADAPTER_OK 引用的 summary 和 provenance、provenance.adapter_files。确认 T/train/FIX/summary.json 的 `checks.steps_174`、`checks.reload`、FIX 终点与请求记录一致。按 B13 freeze.py 口径核对模型目录顶层文件名、大小和 SHA256 与 B/env/model_fingerprints.json 对应项。B13 基座指纹文件与 A0 文件外层元数据不同，勿用两份文件整文件哈希互比。

另为 B、T 全部普通文件建只读快照，记录相对路径、大小、模式、mtime_ns、SHA256，包含本地未入库文件。软链接记目标且不得沿链接越界。扫描只读文件字节，不解释历史审核内容。涉及秘密或本地私有信息的清单留 W，入库给出总摘要和差异计数。前后无新增、删除、改写或触碰，忽略 atime。不得调用会写日志的旧 verify。初始和最终分别保存 `O1/parent_before.json`、`parent_after.json`。

## 2　CPU 准备、隔离和冻结

### 2.1　复用路径

先读 [B13 生成和解析](https://github.com/moilxyyyyy/AM/blob/ccc792c9a8d85e5ab158bc78be9deb3c881ed62b/gmem_research/src/gmem/ab_b13/infer.py)、[旧 DINGO 集成](https://github.com/moilxyyyyy/AM/blob/ccc792c9a8d85e5ab158bc78be9deb3c881ed62b/gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/dingo_fill.py)、[约束内核](https://github.com/moilxyyyyy/AM/blob/ccc792c9a8d85e5ab158bc78be9deb3c881ed62b/gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/vendor/DINGO/src/models/constrained_decode.py)。不要运行 V 下的 run_dingo_hfill.py 或 smoke_dingo_hfill.py。它们涉及旧路径、旧 adapter、其他臂或参考。也不要调用原 generate_dingo_fill 后再猜测中间改写。只在新包中按 §4 包装原算子。

1. 优先用 `V/.venv/bin/python`，其次 `P/.venv/bin/python`，逐一实际验证。要求 Python 3.11.18、torch 2.6.0+cu124、transformers 4.57.0、peft 0.17.1，能导入 numpy、yaml、dill、lark、tqdm、pytest 和 `rust_dfa.RegexDFA` 且可构造正则。记录可执行文件、平台、驱动、包版本、Rust 扩展实际路径与摘要。不能只检查 import rust_dfa 成功，源码目录同名空间包不算扩展。环境缺失时仅在 W 创建隔离 venv，复用匹配的本机运行库及离线依赖，可用同一提交的 Cargo.lock 在 W 副本离线构建扩展并记构建命令。禁止降级 transformers、替换内核或写入旧环境。仍不匹配则 HOLD_ENV。
2. 从 BASE 用 git 读取 V 下受控的 `vendor/DINGO/src/`、`schema_regex.json`、`dingo_fill.py` 到 W/vendor_copy，保持相对布局，校验每个受控文件的 blob 和 SHA256。拒绝链接、外来 Python 文件、旧缓存或预建 dill。将副本的 vendor/DINGO/src 和副本根加入新进程模块路径，验证 dfa、tokenization、models.constrained_decode、models.viterbi 等实际来源。设置禁写 pyc，所有临时、Triton 和动态模块缓存用 W。原 dfa.py 默认在源码旁写 dfa_store，故只在副本中构造。CPU 独占首建缓存，记录摘要，各 worker 只允许读取该次已校验缓存。拒绝加载来源不明的 dill。
3. 固定 `pattern=json.load(... )["value_label_time_scope"]`，调用副本 `build_slot_store(tok, "value_label_time_scope")`，即 `DFAMatrixStore("hfill_value_label_time_scope").build(pattern,0,tok)`。不得加枚举、空白过滤、强制 EOS、字段骨架或联合去重。记录 tokenizer_preprocessing(tok).fingerprint、eot_id、EOS、MASK、初态、终态、状态数、含 MASK 的边数、各 edge 张量按原序转 CPU 连续小端 int64 的 SHA256。记录历史参照 53 状态、970035 边，若偏离先 HOLD_DFA 核对统计口径和构建来源，禁止为对齐改图。所有 worker 须与本轮 CPU 锁逐项相符。
4. 验证 `tok.convert_tokens_to_ids("<[MASK]>")==get_mask_token_id(tok)==store.mask_token_id==5`、EOS=2、词表与基座一致。tokenizer.mask_token_id 属性可能为空，禁止回退到 126336。EOS/EOT 自环只接受原图，解析始终按 B13 首 EOS。图可接受无 EOS 的满宽文本，严格指标须单独计。

### 2.2　固定输入与只读对照

盲文件每行恰含 `request_id,O,H,N,plan`。O 为旧三元组列表，H、N 分别是完整旧、新对话的 [role,text] 列表，plan 为 `{"drop":[...],"n":2}` 同型对象。使用全体 T2-H / inner_dev / I=1 / F=1 / O+H₀+N₀，既不重筛也不裁剪。P★ 已给定 drop 和 n，不预测计划。排除 D、独立 N 视图及任何 S 结果输入，S_assumed 仅是探索假设，S_cert 未审。

- CPU 读 57 行，以物理行号 1…57 为 seq，request_id 唯一。验证 drop 递增无重且在 O 范围内，n 为整数，分布 `{1:1,2:51,3:4,4:1}`，总 119，多槽 56。按 B13 的 `freeze.request_digest` 核对每行 O/H/N/plan 的 csha。不按 UID 重新排序。
- 用本地 iLLaDA tokenizer、`SimpleNamespace(tokenizer=tok,mask_id=5)` 和 `gmem.ab_b13.freeze.pseudo_source(record)`，调用 `gmem.experiment.h_explore_eval_generate._dlm_fill_ids(backend,source,plan,n)`。沿用 BASE 提示词、转义、chat_template 与分段编码。原顺序是 chat_ids(T2,FILL,payload)，单独编码 `"PLAN\n"`、plan_json，再逐槽编码 `"\nSLOT {j}\n"` 加 96 个 5。不可将字符串拼完重新 tokenize。每行与副本 dingo_fill.fill_ids 及 J 原始 `input_sha256=gmem.ab.panel.digest(ids)`、`slot_positions=[[首位,末位],...]`（两端含）核对，槽内位置连续、不重叠、全 MASK。总长度 230398，最长 7485，单行 ≤8192。冻结 O1/locks/canvases.jsonl，仅含 seq、request_id、request_input_digest、input_sha256、length、slot_positions。
- 只在 CPU 对照进程读取封存的 J、AR。核对 run_id、arm、plan、顺序、终点、原始和派生数组。用相应 tokenizer 按 B13 infer.derive 复算并核字段，J 再用 infer.replay_dlm 验证原始单调 trace。AR 用本地 Qwen2.5-7B-Instruct tokenizer，EOS=151645，绝不加载 AR 权重。先复算 §6 固定对照的非参考计数，失败不得申请 GPU。该进程不能生成或修改任何 B13 文件。
- 冻结清单仅向生成进程提供从盲输入独立重建的画布元数据，不包含 J 的 commits、结束位置、失败分层、CLOSE、AR、G 或身份。生成端不得根据旧输出或评分结果分配资源、调整算法。

### 2.3　隔离与不可变锁

在 O1/locks 下保存 parent.json、code.json、environment.json、dfa.json、canvases.jsonl、protocol.json。code 包括本次代码提交、脚本、测试、配置、任务书、启动词、导入的旧代码和副本文件摘要。protocol 含上述其他锁摘要、全部固定设置、预期计数和本轮 run_id，最后计算其文件 SHA256 用作 freeze_sha256，禁止自哈希。先提交新实现和文档到本地，后冻结，冻结后按文件校验代码而非强求 HEAD 永不增加工件提交。冻结后不得改算法、评分规则或重新生成一把锁覆盖旧锁。

生成 worker 必须是干净的 exec 子进程，不继承已读预测的 Python 对象。以新包的审计钩子白名单隔离，保护 R/experiment_artifacts、P/runs、P/audits、P/vendor 下数据、其他评估目录。真实路径解析后只放行 T/infer/inputs.jsonl、T/train/FIX/adapter、B/locks/endpoints.json、O1 下生成必需的只读锁、自己的 ticket/运行日志及 D1 自己的请求文件。另允许只读模型、项目代码、依赖和 W 中受控副本及必要缓存。禁止读取预测、对照表、其他 worker 结果、gold、旧评审、标注、身份映射和训练数据。拒绝越界写、联网及调用其他推理进程，记录实际打开与拒绝路径，不记录秘密。父进程做 Git、快照、派发、端点及摘要验证。若复用 V/.venv，只限解释器及运行库依赖目录，禁止借此开放 V 的历史工件。先在 W 构建副本并绑定导入路径，guard 覆盖 worker 的数据访问。GPU 环境不得继承可读取其他工件的文件描述符。审计覆盖范围如实报告，不能声称为系统级沙箱。

## 3　执行与资源

- CPU 工作进程隐藏 CUDA。调度器先查 nvidia-smi 的 UUID、型号、空闲显存。对本机允许使用的两张 A100 80GB，按空闲显存降序、物理编号升序，最多各启一个 worker，每个只看自己的 UUID，进程内统一 cuda:0。两卡可用时按 seq 奇数、偶数分配，单卡全部顺序。记录实际 ticket、UUID、序号和进程。无 DDP、无模型分片、无多请求 batching。其他作业占卡可正常共用，不杀他人进程，不要求空卡或锁定他人资源。
- 无 GPU 时间上限。不因占用率、共享或预计耗时终止。无设备可用先每 30 秒轮询。真实 OOM 时释放本进程，记录失败请求和实际开销，先改派另一卡或单卡串行。两卡均不足则等待空闲显存比该卡失败时增加后再申请，不能降精度、缩上下文、换参数或反复空转。卡故障转到健康卡，环境或算法故障按 §8。没有可访问 CUDA 设备且驱动或权限错误则 HOLD_ENV。仅本轮互斥锁，禁止重复派发同一请求。
- 同 B13，seed=42，Python、NumPy、torch CPU/CUDA 设种子，PYTHONHASHSEED 在进程启动前设置。保持 B13 torch 确定性设置，不新增强制确定性或混合精度优化。离线，无在线跟踪。每 worker 用 `Backend("illada",model_path,"cuda:0").load()`，bf16，shift=False，use_cache=False。用 `PeftModel.from_pretrained(backend.model,adapter_dir)`，设置 eval、backend.model 为挂载后模型，torch.inference_mode()，不合并、不量化、不切 adapter。
- 断言 active_adapter 为 default、未禁用、448 个 adapter 张量，按 `gmem.ab_b13.train.state_digest(get_peft_model_state_dict(model).items())` 核对 **b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57** 及 endpoints.FIX。开始与退出均验，记录每次挂载。禁止旧 H 探索权重、FIX4 中间权重及其他 checkpoint。
- GPU 冒烟只用合成输入与合成 logits，不生成面板以外的模型预测。每块实际使用的卡在首个正式请求前通过 §9 冒烟。先启动的 worker 通过后等待其他已派 worker 的冒烟结果，全部在用卡就绪后再开始正式生成。因资源降级已退出的卡从屏障中移除。正式生成只有 57 个终态。每请求只允许一个活跃 owner，原子占位、临时文件 fsync 后原子发布并同步目录。完成文件不可覆盖。崩溃后仅在确认无存活 owner、无完整终态且证实基础设施中断时允许从头重做该请求，隔离残件并保留 attempt。已写终态但缺退出证据先核查，禁止直接重跑。评分低、空白、缺 EOS、解析失败都不能重试。
- 分设备从本任务申请/派发占用到释放记录单调时钟区间和 UTC，含加载、冒烟、同步、保存、退出与失败尝试。每 UUID 取并集后求和为 gpu_wall_seconds，全设备时间并集为 gpu_elapsed_seconds。按 worker 每 10 秒心跳。等待未申请时间单列。请求计时 CUDA 同步前后包围整次解码，用本次差值，不累计 B13 或上个请求。重置峰值前保存加载与热身峰值，进程峰值取各区间 allocated/reserved 的最大值，单位 MiB。内核秒数未测填 null。原 J 对照只报原 forwards、input_positions 和请求 seconds 合计，不取旧逐行 gpu_wall_seconds、末请求进程峰值作速度结论。

## 4　唯一允许的生成算法

### 4.1　两次前向、逐槽投影

使用 §2 同一画布。每轮先跨所有槽联合决定揭示位置，写入后在**更新后的整幅画布**上再做一次模型前向。所有槽共用这第二份 logits，随后每个槽独立做 96 位置的约束路径搜索。槽间通过模型共享上下文，DFA 本身没有跨槽语义条件。投影后画布进入下一轮。每轮不能只投影新位置，也不能只在最后一轮投影。

以下伪代码中的 aligned 只调用一次 backend.aligned_logits，传入一维 torch.long CUDA 张量。记录真实模型 forward 计数，断言返回 [L,Vocab] 且所有槽所有词的原始 logits 均有限，屏蔽后合法的负无穷不作原始异常。使用 BASE 的 _choose，不另写近似排序。释放上次完整 logits 后再做下次前向。

```python
ids, slots = _dlm_fill_ids(backend, pseudo_source(record), record["plan"], n)
x = ids.copy()
banned = set(backend.tokenizer.all_special_ids or []) | {5}
assert schedule(n, 96, 64, "joint") == [(tuple(range(n)), 64)]
reset_decode_validation(store)
try:
    for t in range(1, 65):
        left = 65 - t
        free = [p for s in slots for p in s if x[p] == 5]
        assert free
        L1 = aligned(x)
        rank = [(*_choose(L1[p], banned, 2), p) for p in free]
        del L1
        rank.sort(key=lambda row: (row[0], row[2]))
        k = (len(free) + left - 1) // left
        y = x.copy()
        for entropy, tok, p in rank[:k]:
            assert y[p] == 5 and tok != 5 and (tok == 2 or tok not in banned)
            y[p] = tok
        L2 = aligned(y)
        z = y.copy()
        ends = []
        for j, pos in enumerate(slots):
            m = torch.tensor([y[p] == 5 for p in pos],
                             dtype=torch.bool, device=L2.device)
            path, end = decode_block(store, L2[pos], m, store.initial_state,
                                     remaining_tokens=0, require_complete=True,
                                     greedy=False, defer_validation=True)
            a = path.detach().cpu().tolist()   # 立即复制，防 CUDA Graph 覆用缓冲
            ends.append(int(end))
            assert len(a) == 96
            for p, v in zip(pos, a):
                z[p] = int(v)
        del L2
        check_and_log(t, x, rank, k, y, z, ends)
        x = z
    validate_decode_block(store, backend.device)
finally:
    reset_decode_validation(store)
```

`_choose` 在 FP32 屏蔽除 EOS 外的特殊 token 和 MASK，计算 log_softmax、有限项熵和 argmax。先按熵小到大，再按绝对位置升序。第二次前向不得复用这一屏蔽表或第一份 logits。副本 `masked_log_scores` 对未揭示位只给 MASK 分数 0，其他为负无穷，对已揭示位禁 MASK，保留其他原始 FP32 分数。图规定可通行的 token。每槽求从 initial_state 到可接受终态的最大总分路径。**已揭示 token 可以变，已揭示位置不能再变 MASK，仍遮蔽的位置必须保持 MASK。** 不允许将已揭示词钉死、将 MASK 直接填充、跨槽续接状态、给 scope 加白名单、手补 EOS 或按 JSON 提前停机。

- 每轮检查 x/y/z 所有非槽位置等于 ids，包括槽间标题。检查 y 的改动恰好 k 个，z 与 y 的逐位遮蔽集合相同、所有 token 在词表可索引范围内、回传终态属于 store.final_states。defer_validation 的失败可能返回 MASK 哨兵，若中途断言失败，先尝试取回 pending validity 和异常证据再清理，禁止带错进入下一轮。
- 对挂载完成后的 PEFT 模型顶层 forward 另设计数钩子，在合成冒烟之后清零，与 aligned 调用数核对。每请求 64 次揭示前向 + 64 次投影前向，64n 次 decode_block，最终无 MASK。即使中途已出现 EOS 也做满。图不可满足、非有限、错位、失去固定区、越权访问属于技术故障，不能将坏轨迹记作正常失败。图接受后 B13 解码缺 EOS、空白或文本解析失败属于可观察结果，保留原件和全分母，核查实现后据实报告。

### 4.2　逐曝光证据与回放

seq 从 1 开始，槽号、绝对位置和槽内偏移从 0 开始，t 从 1 开始。序列摘要沿用 panel.digest，普通 JSON 对象用 ab_b13.util.csha。原始数据不得手改。每个终态先写 D1/requests/NNN.json（NNN 为 seq 三位补零），包含完整 raw 和 64 条 trace，再由 CPU 按 seq 合并成下列两份 UTF-8 JSONL。新 JSONL 使用 UTF-8、ensure_ascii=False、sort_keys=True、紧凑分隔符、allow_nan=False、LF。遇孤立代理码位，派生字符串用 ASCII JSON 转义无损存储，不做替换字符清洗。哈希对文件本身取值。

| 文件 | 必填字段 |
|---|---|
| D1/pred/raw/FIX-J+DINGO.jsonl | seq, request_id, arm, run_id, parent_run_id, freeze_sha256, endpoints_lock_sha256, checkpoint_sha256, adapter_tensors_digest, attempt, worker_uuid, request_input_digest, plan, input_sha256, length, slot_positions, mode, steps, forwards, reveal_forwards, project_forwards, decode_calls, input_positions, slots, final_canvas_sha256, trace_sha256, seconds, peak_allocated_mib, peak_reserved_mib |
| D1/trace/rounds.jsonl | seq, request_id, t, active, left, free_before, k, x_sha256, y_sha256, z_sha256, rank, commits, edits, end_states, eos_x, eos_y, eos_z, finite_1, finite_2, forward_indices |
| D1/pred/FIX-J+DINGO.jsonl | seq, request_id, raw_line_sha256（含 LF），B13 derive 返回的 slots、slot_status、parsed_items、legacy_valid、all_nonblank、strict_valid、nonblank_value_slots、error_code，另存每槽 §6 的解析和图检查字段 |

- raw.mode=joint，steps=64，slots 每项为 `{index,status:"GENERATED",token_ids:[96个整数],text:首EOS前原文}`。trace_sha256 为本请求按 t 排序的完整记录列表 csha。日志严禁用最终 tokens 反填早期 commits。
- rank 保存每个自由位置的 `[绝对位置,候选token,熵的float.hex()]`，按实际选取顺序，不舍入。commits 是前 k 个 [位置,token]。edits 为 y 到 z 的全量差异 `[位置,旧token,新token]`，按位置升序，无重复、无假编辑。eos_x/y/z 分别是每槽首个 2 的偏移或 null，记录尚有 MASK 的中间态。forward_indices 为 [2t−1,2t]。保留全部变更，包括 EOS 后和反复改写。真实路径可由 y 和 edits 逐位恢复。
- 独立 CPU 回放器不得调用生成循环或把 DGO 喂给 B13 replay_dlm。由冻结输入重建 x，校验 rank 完整覆盖 free、排序、熵有限且非负、候选合法、k 与前缀、commits 恰好从 MASK 揭示。应用 edits 检旧值、固定区、边界、MASK 集和三态摘要。对每槽调用 `store.reachable_states(path,store.initial_state)`，记录终态须位于可达集合与 final_states 的交集。含 MASK 时允许多条路径，不能用单状态贪心遍历。末轮另验真实无 MASK 路径、最终 IDs、摘要及首 EOS 解码。未存全 logits，回放仅验证记录和路径可行性，不能独立证明每步 argmax 或全局最优。
- **首轮自然对照**。生成进程关停、原始结果锁定后，CPU 逐来源对比 DGO 第一轮投影前的 commits 与原 J.trace[0].commits，顺序、位置、token 均须一致，共 57 组 181 个首次揭示。差异先 HOLD_PARITY，保留差异明细，不能归因给 DINGO、不能挑卡重跑。第二轮起允许分叉。首轮对照不允许在推理时读取或注入 J。

## 5　封存与对照构造

完成后父进程验证所有 worker 退出、实际挂载、guard、终态唯一。先写 O1/locks/raw.json，锁定两份合并文件、逐请求文件与截至派发结束的尝试日志摘要，然后只读回放、生成派生行。D1/pred/seal.json 记录 run_id、freeze_sha256、raw 锁摘要、派生文件摘要、逐请求/总计、全部验证结果、适配器与图摘要。相同输入重复命令只核验，禁止写第二套输出。**seal 成功才允许评分进程解析 G。** 封存后禁止任何新推理。

| 对象 | 计算方法 | 可回答的问题 |
|---|---|---|
| J | 原始 FIX-J，64 次前向/组 | 加入整个解码方案后的变化 |
| CLOSE | 原 J 的只读逐槽字符串诊断，增加 0 次模型前向 | 花额外算力是否超越简单闭合 |
| DGO | 同终点、同输入，128 次前向/组 | 本次唯一新增臂 |
| AR | 原 B13 AR，保持原生成方式，直接复算 | 任务参照，不作等算力归因 |

定义 `parse(t)` 为 parse_json_text 后若成功则 parse_item(obj,"value_label_time_scope")，同时返回错误。不能只检查 json.loads。**补尾规则固定**如下。

```python
if parse(t).ok:
    used, action = t, "unchanged"
elif parse(t + '"]').ok:
    used, action = t + '"]', "append_quote_bracket"
else:
    used, action = t, "unrepaired"
```

只追加双引号和右方括号两个字符，不 strip、替换、纠错或猜字段。保留原文、尝试后错误、used 和 action，另存 D1/eval/close.jsonl。CLOSE 继承 J 原有 EOS 和 MASK 标志，严格合法记作 **strict_proxy**，没有真实新增 token、轨迹或模型终点。不得伪造 token_ids 交给 derive。另列 `CLOSE_REGEX` 敏感性表，即在 CLOSE 已通过 parse 的槽上要求 Python `re.fullmatch(pattern,used)`，再整组重算。它只比较文本语法差异，不能代替 token DFA 验证，不参加主判定。

按原始 J 固定槽分层，依次互斥判定。A 为原样合法 30。B 为可补尾且原文以 `","long_term` 或 `","unknown` 结尾 50。C 为其余可补尾 18。D 为剩余项中原文以 `["` 起始且 `json.JSONDecoder().raw_decode(t,1)` 成功得到第一字符串 3。E 为其余 18。所有原 J 以 `["` 开头。E 中原文精确等于 `["`、`["User`、`["User is`、`["User has` 的共 17 槽，单列 E17。另一槽为 #30 槽 0。分层只用于诊断位置，不假定相同槽号对应相同事实。

## 6　机械指标和复算锚点

### 6.1　分母和错误树

所有方法保持 57 组和 119 槽。主表不丢坏组、不给非法组部分交付分。辅助表可单独检查成功槽，分母必须明示。对 J、AR、DGO 用 B13 `infer.derive` 做正式口径，并独立逐槽复核。整槽保存 96 IDs 的要求只适用于两种 DLM 原始输出。

1. 按 `tokenizer.decode(ids[:first_eos],skip_special_tokens=True)` 解析，缺 EOS 取全长。整幅槽扫描 MASK，包括首 EOS 之后。原文不 strip。记录 json_ok、item_ok、json_error_msg/pos、类型错误、EOS 是否存在及首偏移、MASK 数、首 EOS 即结束、空正文、value/label 各自为空串或 strip 后空白。可取字段时即记录，不可取记 null 并报可观察分母。另给 slot_strict = item_ok 且两个字段 strip 后均非空、有 EOS、DLM 全槽无 MASK。
2. legacy_valid 要求 n 槽全部通过单次原文解析和三元组类型检查，且 `apply_plan(O,plan,items,schema)` 成功。value、label 必须是非零长字符串，scope 可为 null 或任意字符串。strict_valid 另要求每槽 slot_strict。任一失败整组 strict=0。CLOSE 仅对 used 文本套同一规则。保存首错及全部槽错误，区分解析、schema、plan、空白、缺 EOS、MASK，可重叠统计。记录 DGO 的图终态、解码文本正则、JSON 和 strict 交叉计数。若图接受与文本不一致，保存全部差异并排查 tokenizer、EOT、转义，禁止偷偷改文。
3. scope 对每个 item_ok 分别统计 null、空串、非空纯空白、精确 long_term、精确 unknown、long_term_term、longlong、其他非空串及逐值频次。非主流名称不自动判错。另报每组任一空白字段率。单独按 n=1/2/3/4、多槽合并、A–E/E17 列槽表，来源分层用 n 和是否含 E，不能把槽层重复计作独立来源。
4. 只作结构参照，计算 `B(m)=mean_i[legacy_i × (#非空白value_i/n_i)]`，非法组为 0，使用 Fraction。J 必须精确等于 7/57，DGO 只报描述值，不套用 B13 的 0.30 触发器。

### 6.2　文本交付与内容变动

定义下列全局规范化，仅用于文本诊断，不影响解析和模型输入。

```python
def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())
def eligible(s):
    return any(c.isalnum() for c in norm(s))
```

对来源 i 和方法 m，令 K 为 O 中未被 drop 的旧 value 的 norm 集合，L 为 drop 的旧 value 的 norm 集合。仅在 strict=1 时取本组 n 个新增 value 中 eligible 者的 norm 多重集 M，失败组 M 为空。用 `Vset=set(M)`、`Uset=Vset-K` 计算以下指标。报告值和分母、每来源原始明细同时保存。下表 S 仅为严格合法计数的数学简写，代码中用 strict_groups，和输入的 S 审核无关。V 在指标表中为值计数，代码中用 distinct_values，和路径简写 V 无关。

| 名称 | 定义 | 解释边界 |
|---|---|---|
| S | 严格合法来源数 / 57 | 结构交付 |
| V | Σlen(Vset) / 119 | 同组相同值折叠 |
| U | Σlen(Uset) / 119 | **主要文本指标**，再扣除照抄保留旧值 |
| F | Σ1[len(Uset)=n] / 57 | **主要整组指标**，每个槽都有不同且不等于保留旧值的文本 |
| dup、keep、drop_copy | 分别计 len(M)−len(Vset)、len(Vset∩K)、len(Vset∩L) 的合计及有此现象的组数 | 不凭文本相同判定记忆冲突 |
| short | item_ok 中 eligible 为假或 norm 属于 user、user is、user has 的槽数，另报其中无字母数字和三短语各自计数 | 检出明显短残片，不是语义判定 |

S、V、U、F 同时报原始整数，按整数作门禁。为防极短残片抬高 U，另算 `U_clean,F_clean`，构造 M 时再剔除 norm 精确属于 {"user","user is","user has"} 的值，其余相同。报告清洗前后差异。禁止根据本轮结果追加停用词。对 J 的 E17 单列 DGO 同位置 item_ok、非空白、eligible、排除三短语后通过各项计数，并给受影响来源整组 F_clean 变化。短语排除只用于诊断。

**无序保留分析**分两层。第一层对每个槽用 JSONDecoder.raw_decode 从左括号后跳过 JSON 空白再取第一个完整字符串，失败记 null，不补字。J 可取 101/119。整组即使不合法也保留这层的非空白 norm 多重集，报告 DGO 与 J 交集（取较小重数）、仅 J、仅 DGO、纯重排及完全相同数。纯重排要求两侧 n 个值齐、计数器相同但有序列表不同。第二层对严格交付的 Uset 比较 DGO 对 CLOSE、J、AR 的交集、增加、丢失及净差。按组去重，不跨组抵扣。文本不同可能只是改写，不能称作事实增损。

**参考侧辅助指标**仅在 seal 后按 request_id 关联 T/score/gold.jsonl，核对顺序、同源 O/H/N/plan、group_key 唯一、len(G)=n，总 119。只对新增 G 计算，不用 gold_items 全库或 O 的保留项给模型加分。为每组输出 `len(Vset ∩ {norm(g[0]) for g in G})` 及全体合计。另报词面相似度，便于观察值被改写的幅度。对严格组 n 个原始新增值与 n 个 G.value 分别 norm，取连续 3 个 Unicode 码点组成的集合（含空格，长度不足 3 为空），两集合的 Dice 为 2 倍交集大小除以大小之和，任一空为 0。枚举 n! 个参考排列使配对 Dice 和最大，平局取参考下标元组字典序最小者，计算时用 Fraction。非法组为 0。报告最优总和/119 和各组最优和除 n 后的 57 组均值。该指标对复述、否定、重复、主体和时间不可靠，不作门禁、选臂或语义结论。

### 6.3　必须重现的对照值

下表均列分子。S/F 分母 57，槽数、V/U 分母 119。严格组内槽数等于 Σn×strict。V 和 U 的差异来自 K。末列只在封存后核对。

| 方法 | item_ok 槽 | legacy 组 | S | 严格组内槽 | V | U | F | 新增参考逐值精确相交合计 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| J | 30 | 7 | 7 | 14 | 13 | 13 | 6 | 1 |
| CLOSE | 98 | 44 | 44 | 92 | 89 | 85 | 37 | 1 |
| CLOSE_REGEX | 89 | 39 | 39 | 81 | 78 | 75 | 33 | 1 |
| AR | 119 | 57 | 57 | 119 | 117 | 115 | 53 | 1 |

J 的 89 个失败槽中 88 个未闭合字符串、1 个多余内容。CLOSE 新增 68 个可解析槽，9 个可解析空 scope 在原正则下不通过。核验 CLOSE 的 U_clean=85、F_clean=37。任一现成锚点不一致先 HOLD_BASELINE，逐来源输出首差。禁止用目标计数覆盖代码结果。禁止给 DGO 写预期成功率或按是否达标决定是否保存。

## 7　配对统计、轨迹和成本

- 按 seq 生成 57 行 paired.jsonl。每行列请求 ID、n、四种方法及正则敏感性结果、每对差值。主比较 DGO−CLOSE，另列 DGO−J、DGO−AR。S、F、F_clean 各给 00/01/10/11 表，第一位为参照，另列成功转失败和失败转成功的 seq。U、U_clean 给净增文本数、来源胜/平/负和同组增加与丢失并存数。报告 n≥2 的 56 组辅助表。所有比较保持来源内配对。
- 不确定性仅算 57 来源主表。NumPy `Generator(PCG64(2701)).integers(0,57,size=(10000,57))` 生成唯一索引矩阵供所有方法共享。每次两侧同抽来源，S/F/F_clean 用抽中来源均值，U/U_clean 用重抽后各自总数除该次 Σn。对差值用 `np.quantile(...,[.025,.975],method="linear")`，报告两端和零点关系。不能独立抽槽，不能只看共同成功组。区间描述小样本稳定性，不作正式显著性检验。
- 轨迹每轮报告新揭示数、其中 EOS 数、投影改写数、改写本轮新揭示和更早揭示的次数、EOS→其他和其他→EOS 次数、首 EOS 偏移变小/变大/出现/消失数。分开累计次数与至少被改写一次的唯一位置数。对每槽以 DGO 最终首 EOS 前为正文区域（无 EOS 则全长），报告区域内改写与尾部改写、最终首 EOS 位置首次揭示轮、最后写入当前 EOS 的轮次、正文全部揭示轮和正文最后改动轮。以每轮 y 再 z 的顺序计写入，空正文或缺 EOS 对应不可定义项为 null。列第 1/8/16/32/48/56/60/64 轮累计及完整逐轮表。正文区包含 JSON 标点，不能把正文修改数当作事实变化数。
- 无重试时 DGO 有效轨迹恰为 3648 轮、7296 模型前向、7616 个槽投影、11424 个首次揭示、29490944 个输入位置。J 为 3648 前向、14745472 个输入位置。失败尝试与合成测试单列，不混入有效轨迹，但实际总开销不能漏。记录每来源秒数、P50/P95（linear）、按卡占用、共享情况和峰值。结论仅针对“多一次前向并进行逐槽投影”的整体方案，不能将效果单独归因于约束，也不能用共享卡耗时宣称加速比。

## 8　门禁、验收与止损

**工程验收优先于研究判断。** 没有合法封存或全量复算时本次 DGO 工程筛选结论为 NOT_EVALUATED。退出码 0 代表当前命令完成，包括研究结论为停止的情形。10 仅用于外部资源暂缺且需要返回控制权，正常交付后等待独立复核仍返回 0，20 为技术 HOLD，40 为越权或破坏完整性。所有 HOLD 留阶段、首错、样本、证据路径、已完成数和允许的恢复动作。

| 阶段 | 必须通过 | 失败动作 |
|---|---|---|
| 启动与 CPU 冻结 | BASE、父工件、两种 tokenizer、实际 FIX 文件、代码、环境、图、对照、测试和画布匹配 | HOLD_PARENT / HOLD_ENV / HOLD_DFA / HOLD_BASELINE，禁止正式 GPU |
| 冒烟及生成 | 每 worker 真实挂载正确、隔离有效、合成验收通过、路径和数值不变量成立 | HOLD_IMPL 暂停新派发，保存现场。越界或改写父工件退出 40 |
| 封存 | 57 唯一完整终态、119 槽、首轮对照、所有轮回放、计数、锁与派生复算通过 | HOLD_INCOMPLETE / HOLD_PARITY / HOLD_REPLAY，禁止评分与重抽 |
| 评分和交付 | 所有对照、G 对齐、配对统计、报告、父快照、清单和远端验证完成 | HOLD_SCORE / HOLD_GIT，保留已封存结果，仅解决对应问题 |

**一次性资源决策**。这些是本次新增的工程筛选规则，依据同一面板 CLOSE 的实测 44、85、37 设置，不能当作语义可行性阈值或改写 B13。完整运行后按以下优先顺序只取一个值。S、U_clean、F_clean 比较分子整数，区间比较未舍入的比例差。

1. 若 DGO 的 S≤44 且 U_clean≤85 且 F_clean≤37，记 `STOP_NO_INCREMENT`。三个维度均未超越补尾，停止本配置投入。若 S>44 但 U_clean≤85 且 F_clean≤37，记 `STOP_STRUCTURE_ONLY`，格式改善没有带来这两项文本交付增量。两种停止均不等价于已证明语义无增益。
2. 否则，只有 S≥44、U_clean>85、F_clean>37 同时成立，且主比较 U_clean 和 F_clean 的配对差值区间下界均严格大于 0，才记 `CANDIDATE_FOR_SEPARATE_REVIEW`。只能向研究者建议另行决定是否值得语义评审，禁止自动启动。
3. 其余为 `INCONCLUSIVE_REPORT_ONLY`，特别列出变好与变坏的来源、清洗敏感性、区间是否跨零及成本。不得通过换正则或补做另一臂消除不确定性。

无论结果如何，本轮 `semantic=NOT_ASSESSED, coordination=NOT_ESTIMABLE, next_allowed=REPORT_ONLY, review_started=false, fix_s_started=false, formal=false`。即使 57/57 严格合法，也不承诺交付了更多真实事实。以后若授权独立语义研究，需另立协议，才能判断相对 CLOSE 的不同有据事实、完整覆盖及无据/冲突风险。本轮不准备任何评审包。

## 9　必须实现的测试

测试全部使用独立临时目录，不得触碰旧结果。CPU 测试与 CUDA 合成冒烟分别给出名称、断言、版本、通过/失败/跳过数量及日志。下列必测点不得跳过，不用测试数量替代覆盖。

1. 父 SHA 改一字节、终点错配、旧 adapter、错 tokenizer、错活动 adapter、锁漂移、重复 ID、顺序变化、删 N、缩画布、槽头越界均被拒。工作区外来结果与越界链接拒绝。用夹具验证 guard 读 gold、J、AR、历史审核、写 B/T 等尝试必失败，负例在隔离测试进程中运行，不污染真实访问账本。
2. 用真实 tokenizer 与 V3 图验证合法的中文、转义引号、null 和非空 scope，拒绝缺括号、空 value、缺字段和多余后缀。用无 MASK 的 token 序列验图，文本编码不自动加特殊 token。验证 `[" ","x",null]` 可过语法但 strict 失败，`["a","b",""]` 过 B13 parse 却不过正则。EOS 后含 MASK、首 EOS 为 0、无 EOS、纯空格 label、重复槽、非法一槽拖累整组均有夹具。
3. 使用小图和合成 logits，穷举长度不超过 4 的全部路径，确认非贪心 decode_block 取最大可行分数，包含独立 argmax 不可行、MASK 多目的边、无解、早期无效后续可行仍须报错、reset 后下请求正常。测试跨槽最小熵、同熵位置升序、同词分数 argmax、最后一轮填满、第二次前向确实读取 y、相邻两槽共用同一份 L2。构造更早已揭示词被合法改写且未揭示位保持 MASK 的例子。
4. 每卡 CUDA 冒烟使用真实图、96 位和真实词表兼容的 logits 宽度。构造两条不同合法紧凑三元组路径 `["Coffee","drink",null]` 和 `["Walk daily","habit","long_term"]`，编码后以 EOS 补满，目标词分数 10，其他 0。分别做全可见和部分置 MASK 路径（偶数偏移 MASK，对应位置只能出 5）。验证目标路径、终态、CPU 可达性、第二槽调用不覆盖第一槽已存路径。用同一固定的合成 logits 提供器模拟 backend，在两槽合成记录上，分别通过副本 generate_dingo_fill 与新循环运行 64 轮，对比全部终态 tokens 和 128 次调用。合成记录取 O=[]，H=[["user","Remember tea."]]，N=[["user","I now prefer coffee and walk daily."]]，plan={"drop":[],"n":2}，request_id="synthetic"。用 pseudo_source 转换，合成提供器对每个槽位置始终给各自目标词 10 分，固定区全 0，按实参返回同位 logits（与实际模型输出头同宽，非槽位置可用广播构造），无真实模型前向。记录 CUDA 路径实际采用 triton 或 torch，不改 vendor 分支。
5. 破坏一次 rank、k、历史编辑旧值、固定区、终态、首轮对照、EOS 位置、摘要、末轮 token 均能被回放拦住。使用模拟中断验证完整终态不覆盖、部分文件不误作完成、双 worker 无重叠、幂等 dispatch 生成 0 条。计量夹具含卡间重叠、同卡重叠和跨请求峰值。
6. 测 CLOSE 不改合法项、只添两个字符、不修改首字段，A–E 数量及 E17，严格整组归零、无序重排、同值折叠、保留与删除旧值的区别、无参考读取的预检、参考一对一排列平局、配对重抽不拆来源。覆盖 §8 所有结果，包括 44/85/37 平局、仅 S 增加、净增但区间下界为零、指标冲突、全部升级条件满足。用临时根跑通一次完整模拟命令链和重复调用。模拟文件不得写入正式 D1、O1。

## 10　执行命令、恢复与输出

下列命令是**新包须实现的 CLI 契约**，现有仓库没有这些入口。先完成代码、配置和测试文件。bootstrap 用 P/.venv 的 Python 标准库启动，先做父快照与 BASE 核验，在 W 构造副本、选择 §2 环境并将通过探测的 Python 可执行绝对路径单行写入 W/python.path。禁止将 venv 的 Python 软链接解析成系统解释器。bootstrap 在依赖选择前不得提前 import DINGO、torch 或项目训练代码。所有 CPU 子命令默认无 CUDA，dispatch 由不加载模型的父进程调用 nvidia-smi，并显式向子进程传单卡 UUID，遵守机器原有设备授权范围。若外部已限制卡集合，只能从中选取。启动 shell 显式保存原范围，不能把 CPU 隐藏变量误当外部约束。

```bash
set -euo pipefail
cd /data/lxy/agent_memory/gmem_research
export PYTHONPATH="$PWD/src" PYTHONHASHSEED=42 PYTHONDONTWRITEBYTECODE=1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export DGO_ALLOWED_VISIBLE="${CUDA_VISIBLE_DEVICES-UNSET}"
export CUDA_VISIBLE_DEVICES=""
W=/data/lxy/agent_memory/.local_runs/fixv3_dingo_joint_01
CFG=configs/ab/fixv3_dingo.yaml
.venv/bin/python -m gmem.fixv3_dingo --config "$CFG" bootstrap
PY="$(cat "$W/python.path")"
export TRITON_CACHE_DIR="$W/triton" HF_MODULES_CACHE="$W/hf_modules"
export TMPDIR="$W/tmp"
dgo_cpu() { "$PY" -m gmem.fixv3_dingo --config "$CFG" "$@"; }
dgo_cpu preflight
"$PY" -m pytest -q -p no:cacheprovider tests/fixv3_dingo --junitxml="$W/cpu_tests.xml"
dgo_cpu verify cpu
# 首次执行，确认没有他人的预暂存文件后仅提交本轮实现。
git diff --cached --quiet || { echo "HOLD_GIT"; exit 20; }
git add -- src/gmem/fixv3_dingo tests/fixv3_dingo configs/ab/fixv3_dingo.yaml \
  ../CURSOR_TASK_DLM_Memory_FIXV3_DINGO_v1.0.md ../CURSOR_START_FIXV3_DINGO_v1.0.txt
git diff --cached --check
git diff --cached --name-status
# Cursor 逐项检查上方清单，不符合 §1 时停止。
git commit -m "Add isolated FIX-V3 Joint DINGO protocol and diagnostics"
dgo_cpu freeze
dgo_cpu verify ready
dgo_cpu dispatch
dgo_cpu verify raw
dgo_cpu seal
dgo_cpu compare
dgo_cpu report
dgo_cpu verify final
dgo_cpu deliver
```

- bootstrap 创建必要目录含 W/tmp，探测与 CPU 图构建用隔离缓存。preflight 必须完成 §1、§2.1–2.2、§5 的 CPU 基线和 §6 非参考断言。§2.3 在提交受测代码后由 freeze 落锁。verify cpu 解析本次测试 XML，确认无跳过、无失败，记录受测文件哈希。冻结前可修复本轮程序缺陷并重新完整测试，不能改变协议。freeze 比对受测文件及本地提交，创建 §2.3 的锁。verify ready 再检冻结一致。dispatch 必须阻塞到所有 worker 结束或明确异常，不允许派发后马上 seal。
- `verify raw` 汇总、锁定终态并回放，`seal` 重核后派生和封存，`compare` 读取参考、生成配对表和判断，`report` 输出报告，`verify final` 以 CPU 原始文件独立重算并对比所有确定性结果与父快照，`deliver` 在通过后生成归档。另实现只读 `status`，列当前状态、已完成 seq、缺项、原因和下一条合法命令。可变命令执行前校验前置阶段和独占写锁，禁止跳级。每次记 argv、环境白名单、开始结束时间、退出码、工件摘要。验收或评分失败不重新派发 GPU。
- dispatch 中待资源可自动轮询。人工中断、重启后先在新 shell 恢复上述环境与同一解释器，执行 `dgo_cpu status`。仅证实资源中断且锁相同时允许 `dgo_cpu verify ready` 后 `dgo_cpu dispatch --resume` 处理未完成 seq。完整后再从 verify raw 继续。若已有 57 个终态，重复 dispatch 不申请 GPU，只核对并返回 generated=0。冻结后技术错误返回对应 HOLD，禁止私自修实现、重建运行目录、重跑或将已有结果混入变更协议。已完成阶段幂等，仅核对既有不可变结果，记录新事件不改锁。
- 最后检查日志和摘要的一致性。阶段事件写 O1/events.jsonl，边界时点快照入包。将 deliver 自身的退出结果和远端核验回执保存在 W 与 Cursor 回传消息中，不递归写回已封存包。报告可先标远端待核验，最终 GitHub 状态以回传回执为准。

### 10.1　最低交付清单

| 路径 | 必须包含 |
|---|---|
| O1/locks、O1/parent_*.json、O1/env、O1/tests | §1–2 和 §5 的锁及对照重算、环境、完整测试与 CUDA 冒烟、首轮对照、独立 replay 结果 |
| O1/runtime、O1/meter、O1/events.jsonl | 派发、尝试、中断、真实挂载摘要、guard、设备、时间区间、峰值、错误和恢复 |
| D1/requests、D1/pred、D1/trace | 逐请求、合并原始、派生、封存、逐轮编辑，及中断件处置说明 |
| D1/eval | close.jsonl、slots.jsonl（119 行，每行按来源和槽横列 J/CLOSE/DGO/AR）、paired.jsonl（57 行）、trace_summary.jsonl（119 行）、bootstrap.json、metrics.json |
| O1/decision.json、O1/status.json、O1/verify.json | 工程、研究、交付状态分开，保存门禁各项输入、比较结果、首错和禁止继续事项 |
| O1/REPORT.md、O1/OPEN_ISSUES.md | 必须逐项作答，零异常也明确写出 |
| O1/delivery | artifact_inventory.tsv、manifest.sha256、FIXV3_DINGO_Review_01.zip 及同名 .sha256 |

**报告顺序**。首页给出工程验收、唯一研究判断、B13 不变、未启动 AI Review/FIX-S。第二部分并列 §6 表、CLOSE_REGEX、相对 CLOSE 的得失及区间。第三部分列分层、17 个短残片、正文保留与丢失、空白、scope、重复、旧值和参考词面指标。第四部分列轨迹、首轮、算力、显存、共享和失败尝试。第五部分列所有严格合法性翻转以及 U_clean 或 F_clean 改变的来源编号、请求 ID 和定量变化，原文由完整明细定位。不得挑成功例作语义解释。末尾说明旧数据已用于方案选择、无等算力对照、无语义判定、无独立测试集、未存完整 logits、父文件完整性和待复核项。

### 10.2　GitHub 和回传

沿用研究者对本项目原始预测和工件归档的要求。只在原分支快进推送，先核对 `git remote get-url --push --all github` 唯一指向 github.com/moilxyyyyy/AM。不要推到 Gitee 的 origin，不强推、不改远端、不提交他人改动。按白名单列出跟踪、未跟踪和忽略文件，逐项检查、显式加入，必要时仅对明确可归档路径用 git add -f，禁用 git add -A。提交前检查差异只新增授权文件。远端分叉、未关联的待推提交、权限或安全问题 HOLD_GIT，保留本地证据。

- 归档新代码、配置、测试、任务书和启动词、可公开锁和报告、完整预测与变更轨迹、机械明细、日志与复审包。已公开的父文件用 BASE 链接及哈希引用，无需重复打包。新材料含方法身份，不得转交将来的盲评者。禁止提交任何权重、账号密钥、用户凭证、完整私有环境、缓存、临时构建、无关数据或未经确认可公开的敏感信息。逐项列出排除理由与可核对摘要。若新增输出涉及未获授权公开的敏感数据，隔离相关原件及包含它的包，清单记 HOLD_GIT，保留原件本地，不能擅自删改预测后当作原件上传。
- deliver 仅生成交付文件并校验本地包。由 Cursor 在命令返回后显式执行 git add、git diff --cached --check、git commit、git push github HEAD:refs/heads/h-explore-s-assumed-v1 和 git fetch github refs/heads/h-explore-s-assumed-v1，核对 FETCH_HEAD 与本地提交一致，不得由 GPU 进程推送。清单以 R 相对路径、类别、字节数、SHA256、模式、处理方式和理由登记。先冻结交付内容，再生成清单和 manifest。清单列有效载荷及排除项，manifest 覆盖入包有效载荷和清单，不自含、不含 ZIP 与其摘要。ZIP 包含有效载荷、清单和 manifest。大于 90 MiB 的单文件采用无损 gzip 或按顺序分卷，每卷 ≤90 MiB，保留原件及分卷摘要和重组说明，校验重组内容。ZIP 本身如分卷，摘要以原 ZIP 为准。推送后重新 fetch github，逐路径比较 blob 字节、模式、SHA256、数量和 BASE 差异，复核 manifest 与 ZIP，验证无父文件修改。仅全部相符报 GITHUB_VERIFIED。
- 回传分支、完整 SHA、报告/清单/原始预测/轨迹/配对表/验证结果链接和 ZIP SHA256，命令退出码、测试数量、实际双卡或单卡、总实际与有效前向、gpu_wall_seconds 和 gpu_elapsed_seconds、偏差与阻塞。贴 §6.3 加 DGO 行、S/U_clean/F_clean 配对差及区间、增减组数、空白与重复、17 槽变化、首轮及回放结果。说明任何未上传或未验证项。**回传后暂停，等待研究者独立复审。**
