# FIX-V3 固定提交位置对照实验

**Cursor 执行任务书 v1.0　·　FIXV3_FIXED_POS19_01　·　2026-12-27**

`EXPLORATORY_ONLY · POST_HOC_PANEL · T2_H · INNER_DEV · S_ASSUMED · P_STAR · SINGLE_ENDPOINT · NO_AI_REVIEW · REPORT_ONLY`

## 0　执行决定

从 GitHub [c5ce868](https://github.com/moilxyyyyy/AM/commit/c5ce8680cfdb7114f4bc8f65221070106b3d9237) 读取已封存的 Tail19。只新生成 **Fixed-J0、Fixed-T1 各 19 个请求**。使用同一终点、同一原始盲输入、同一联合画布和同一完整 64 轮位置表。每轮必须对本臂当前画布重新前向，重新选择每个位置的 token。位置表只指定去哪里写。唯一外部改值为 Fixed-T1 在原干预轮自然写完后，将第一槽末位从 220 改为 EOS=2 一次。

完成 CPU 基线校验、隔离、测试、冻结、首批、其余推理、独立回放、机械统计、只读终验、增量打包及 GitHub 远端核查后暂停。不得启动 AI Review、语义标注、S 审核、FIX-S、AR、原 J0/T1 或 DINGO 重推、训练、FILL-only、Value-only、按槽分配名额或其他新臂。禁止修改任何历史源码、任务书、状态、预测或锁。B13 仍为 WAIT_CHANNEL / STOP_DELIVERY，DINGO 保留 INCONCLUSIVE_REPORT_ONLY，Tail19 保留原始失败链和补正结论。新实验始终 semantic=NOT_ASSESSED，coordination=NOT_ESTIMABLE，next_allowed=REPORT_ONLY。

### 0.1　科学问题与反事实

记 A 为是否注入，P₀、P₁ 为历史自然 J0、T1 的实际提交位置序列。每个序列含 64 个有序三元位置组。Y 是每臂按自己状态逐次生成的结果。

|臂|来源|A|位置|作用|
|---|---|---:|---|---|
|J0|Tail19 封存|0|自然 P₀|基准|
|T1|Tail19 封存|1|自然 P₁|允许提交位置随干预改变|
|Fixed-J0|本轮运行|0|固定 P₀|验证固定执行器能精确复现 J0|
|Fixed-T1|本轮运行|1|固定 P₀|检测相同提交位置下的剩余敏感性|

主要比较是同一来源的自然差异 d(J0,T1) 与固定差异 d(Fixed-J0,Fixed-T1)。另报 d(T1,Fixed-T1)，不把三种距离作相加分解。Fixed-J0 复现通过后，固定臂之间若产生第二槽 ID 差异，就表明位置变化不是这种差异的必要条件。显著减弱只支持固定在 P₀ 下的位置调度依赖。固定位置同时控制跨槽名额、槽内选位和揭示时序，仍允许先前已写入的 ID 影响后续两槽。不能估计中介百分比、证明注意力是唯一机制，或把文字变化直接称为事实变化。

P₀ 本身依赖历史生成，未来位置不是部署时可获得的独立信息。19 例通过 DINGO 历史首改写事后选出，不声称对 57 例或其他模型总体有效。本次不以提升正确率为目标，不根据结果调阈值。

## 1　根目录、工作树与锁

~~~text
BASE = c5ce8680cfdb7114f4bc8f65221070106b3d9237
branch = h-explore-s-assumed-v1
R = /data/lxy/agent_memory
P = R/gmem_research
B = R/experiment_artifacts/ab_maskfix_b13
L = P/runs/ab_maskfix_b13
T = R/experiment_artifacts/fixv3_tail19_01
H = P/runs/fixv3_tail19_01
C = P/audits/fixv3_tail19_01/parent_scope_correction_01
V = P/runs/v3_h_exploratory_01/dingo_hfill_v1
D = R/experiment_artifacts/fixv3_fixed_pos19_01
O = P/runs/fixv3_fixed_pos19_01
W = R/.local_runs/fixv3_fixed_pos19_01
~~~

### 1.1　路径边界

新增路径只有 R 根本文和 CURSOR_START_FIXV3_FixedPositions19_v1.0.txt、P/src/gmem/fixv3_fixed19/、P/tests/fixv3_fixed19/、P/configs/ab/fixv3_fixed19.yaml、D、O、W。新包至少分离 __main__、util、parent、extract、guard、engine、worker、dispatch、replay、metrics、verify、deliver。W 放临时文件、锁、独占缓存及交付回执，永不提交。不得复用旧 run_id、输出目录或调用带副作用的旧 CLI。不得将本轮文件写入 Tail19 目录。

只使用指向 moilxyyyyy/AM 的 GitHub remote，先 fetch 核对 BASE 与原分支。禁止推 Gitee、force、改 Git 配置、git add -A、stash、reset 或恢复用户文件。首次本地 HEAD 必须等于 BASE，index 无暂存。已执行部分步骤时仅允许 BASE 之后有本实验限定的新增路径，按锁恢复。发现远端无关推进时暂停交付，不自动变基。

### 1.2　解决上轮 HOLD_PARENT 的强制规则

**保护集合由 BASE 定义，绝不由 bootstrap 当时工作目录下有哪些文件定义。** 建三种独立清单。

1. 记录 BASE 全部跟踪路径、模式和对象 ID，使用 git ls-tree -r -z。基于 BASE 清单对工作树物化文件逐个计算类型、实际字节 SHA256、可执行位，软链接记录链接目标字节，不跟随外部链接。比较开始前与终验时的同一集合。受保护旧输入、旧源码及依赖必须可用且等于 BASE。用 git diff --no-renames 比较 BASE 与代码提交及交付提交，只允许本轮清单的 A。不要用 HEAD 的全树替代 BASE，不把任何本轮新增源码、测试、配置列入历史父快照。
2. 首次 bootstrap 记录 git status --porcelain=v1 -z 的既有例外。允许根目录 DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md 已有未暂存删除，须 BASE 有该 blob、index 未变、前后都缺失、提交树仍是同一 blob；如在启动时存在则保持原状。不能为了通过检查制造或恢复该删除。其他已有无关未跟踪文件原地保留，不纳入提交。旧实验目录 B、L、T、H、C 和历史 DINGO 的 runs 与 experiment_artifacts 另存受保护文件的实际路径集合与摘要，包括忽略的 FIX adapter，排除 __pycache__。新增、丢失、模式或内容差异均 HOLD_PARENT。mtime 仅记录，不单独拒绝。禁止扫描整个 src/tests/configs 的实时清单后作为父比较。
3. 新源码、测试、配置、说明文件仅在测试通过并作本地代码提交 CODE 后以 git diff BASE CODE 的精确新增清单锁定。冻结前可在本轮开发范围修改，最终再测试。冻结后比较 CODE blob、磁盘内容和锁三方。为避免锁失效，所有关键文件拒绝符号链接，代码测试目录禁止遗留未跟踪可导入文件。D、O 运行输出走阶段封存，不属于代码锁或父快照。源码漂移 HOLD_DRIFT。终验不能因新增本轮测试而污染父集合，也不能排除整个历史目录掩盖变更。

写 O/parents/{base_tree,before,worktree_exceptions,after,diff}.json，before 和 base_tree 一次创建，after/diff 在终验单独创建。重试不能刷新 before。只读历史文件的哈希核对可由独立 CPU 审计进程执行，禁止解析 gold、历史审核材料或将它们传入新推理。

### 1.3　必须满足的摘要

下列为原文件 SHA256，张量行除外。缺失或不符先 HOLD_DATA，不自动补造。旧 status.json 的 HOLD_GATE 和 decision.json 的 PENDING_FINAL 预期保留。以 C/supplemental_verify_final.json 的原 HOLD_PARENT、补正 PASS、SEALED_WITH_DOCUMENTED_CORRECTION 及 C/supplemental_decision.json 的 CROSS_SLOT_VALUE_SENSITIVE 为历史验收依据，不要求旧 final.json 存在。

~~~text
H/locks/protocol.json            cbc91bddfe6bbef866a721d3704bd9d4ff5b13581204b9d33d98e9d0a8baf4b2
T/pred/seal.json                 ac758c4e7bc0a0544da8b5e7b0677e1687c0714b8a7eb3534863d93416800bd2
C/supplemental_verify_final.json 2f513904cef29415bdaf30975aefd6d98f0ac699e8a29bb6f7c96582085dbee4
T/panel/selected.csv             efdea017ab0648add173e5253f7d46ce5a165926a442d4c0d9b99f27d13abc50
T/pred/raw/J0.jsonl              701c7eff0afc8e427157dd5a076814afdd676fbce2097785e57c29fdbec264a7
T/pred/raw/T1.jsonl              a6b41747ae955d263ff8710452f79be725a40833c8422e192a56d3c83d9d1c97
B/infer/inputs.jsonl             7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0
L/locks/endpoints.json           2186d859c816714f7518e722a576db209a5fe06b95c9772cea4f3d2462695d9b
FIX adapter_model.safetensors    ca9ba3692a67067714b1fa6f4bb00196ebc8a1e05b7ead865ea923093732aa5b
FIX mounted tensor digest        b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57
D/schedule/positions.jsonl       7cdfbbe292ec659186213bde15c6f3febbab5dcfcb54e10dfd95576a724644b4
~~~

最后一行是应由本轮提取得到的**新工件**，extract 后才校验。核对历史 seal.requests 三位 seq 对应 T/requests/NNN.json 的 19 项实际 SHA，原件与 raw 行、freeze、plan、request_id、初始画布摘要、slot_positions、endpoint 一致，raw 不能代替 requests 的 rounds。复核 H/locks/protocol.json 的 files、parents，模型目录按 L/env/model_fingerprints.json 的 files.illada 重算。按 L/locks/endpoints.json 的 endpoints.FIX.adapter_dir 定位 B/train/FIX/adapter，核 ADAPTER_OK.json、summary.json、provenance.json、174 步终点和重载通过。不能以挂载记录代替实际权重文件哈希。

## 2　新配置、面板和无 token 的位置表

P/configs/ab/fixv3_fixed19.yaml 逐项固定如下。拒绝未知键、重复键、错类型、隐式覆盖、缺项和从环境改变实验参数。

~~~yaml
run_id: fixv3_fixed_pos19_01
base_commit: c5ce8680cfdb7114f4bc8f65221070106b3d9237
parent: fixv3_tail19_01
model: /data/lxy/agent_memory/models/iLLaDA-8B-Instruct
endpoint: FIX
task: T2
view: H
panel: inner_dev
assumption: S_ASSUMED
plan: P_STAR
schema: value_label_time_scope
seed: 42
arms: [Fixed-J0, Fixed-T1]
schedule: J0_POSITIONS_ONLY
decode: {mode: joint, width: 96, slots: 2, steps: 64, k: 3, context: 8192, batch_size: 1, mask: 5, eos: 2, temperature: 0, cfg_scale: 0}
edit: {arm: Fixed-T1, slot: 0, offset: 95, old_id: 220, new_id: 2, when: after_commit, times: 1}
pilot: [2, 3]
gpu: {max_workers: 2, shared: true, poll_seconds: 30, resource_retry: 1}
decision: {same_min: 9, change_max_for_dependence: 4, change_min_for_persistence: 10, max_loss: 1}
train: false
serial: false
review: false
~~~

### 2.1　面板与方向

seq 和轮次为 1-based，槽号、offset、绝对 token 位置为 0-based，slot_positions 两端均含。历史 T1 是 Tail19 干预臂名，全体任务为 T2。以 T/panel/selected.csv 原行顺序和 request_id 关联 B/infer/inputs.jsonl，不重新选样。CSV 的 seq、p、t_star 必须逐列为：

~~~text
seq     2    3    4   12   13   16   17   19   20   21   25   28   41   42   43   45   46   50   53
p    2980 2459 3639 5149 1889 4399 2460 2907 4191 5648 5664 3964 1970 3250 2540 2342 3789 2847 1943
t_star  5    5    3    3    3    4    5    4    4    3    3    4    3    4    2    4    5    4    3
~~~

不使用 j_cut0、t_second、正确率、预测文本、类别、历史排名等选样或控制解码。19×2 槽全部保留，含历史残片。

### 2.2　独立 CPU 导出

先由 CPU audit 验旧锁并重算历史读数，退出进程。extract 独立读取原请求，只从 arms.J0.rounds[t-1].commits 每个二元组的第一列取绝对位置，沿用原提交顺序，不按绝对位置另排序。禁止导出第二列、熵、rank、正文、EOS 边界或终态。不得使用 T1、DINGO 或历史最终 token 构造位置。每行只允许两个键。以下代码给出精确编码，本文全部伪代码的生产校验须显式抛错，不依赖可被 -O 禁用的 assert。

~~~python
def position_line(rec):
    rows = rec["arms"]["J0"]["rounds"]
    positions = [[pair[0] for pair in row["commits"]] for row in rows]
    obj = {"seq": rec["seq"], "positions": positions}
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
~~~

按 19 行拼接 D/schedule/positions.jsonl，无 BOM。每个 positions 为 64×3 的整数数组，拒绝 bool、字符串、浮点及额外嵌套。单行 192 个位置无重，恰等两槽位置并集；p 只在 t_star 轮出现，且为第一槽索引 95。CPU 用 B/pred/raw/FIX-J.jsonl 的 trace 的 commits 第一列再独立校验。seq 2 的前六轮应为：

~~~json
[[2885,2986,3081],[3080,3077,2968],[3078,2971,3079],[2969,2970,3076],[2980,3075,2972],[2976,3074,2978]]
~~~

全表 1,216 轮、3,648 个位置。每轮分给第二槽 0/1/2/3 位的次数分别为 155/391/577/93。所有来源两槽各 96 次。任一不符 HOLD_SCHEDULE。导出文件只读，原始预测只在 CPU 审计和生成后的独立验证进程可用。生产 worker 在导入模型前复核位置文件 SHA 与 schema，模型输入里不拼接位置表。不能根据历史数字恰好等于某个 token ID 就拒绝一个合法的绝对位置，应验证来源、类型、覆盖与哈希。

## 3　推理边界与唯一解码算法

### 3.1　允许复用的代码

按 BASE 下 P/src/gmem/ 读取源码。仅复用纯函数和模型加载逻辑，禁止直接调用旧运行状态机。

|路径|规定|
|---|---|
|fixv3_tail19/worker.py|参考 Backend、PEFT、画布、同步计时、逐臂 seed。重建新 worker，禁止沿用可读旧工件的上下文|
|fixv3_tail19/engine.py|参考 free、aligned、_choose、rank、x/y/z；必须替换实际选位逻辑，历史 ranked_raw[:3] 只作为影子诊断|
|ab_b13/freeze.py|pseudo_source(record)、request_digest(record)，不调用全量 freeze|
|experiment/h_explore_eval_generate.py|原 _dlm_fill_ids、_choose、parse_json_text、parse_item、apply_plan|
|ab/panel.py、ab_b13/infer.py、ab_b13/train.py|digest、decode_slot、state_digest|
|fixv3_tail19/metrics.py|只读定义参考，禁止调用写文件的 compare；历史 replay.py 的自然 top-3 规则不能用来验 Fixed-T1|

父进程 CPU，无模型。worker 为全新 exec 子进程，禁止 fork 继承持有历史对象的进程。票据仅含 run_id、freeze_sha256、attempt、uuid、out_dir、schedule_sha256、pairs；pairs 每项恰 [seq,request_id,p,t_star]。输入为 B/infer/inputs.jsonl 对应的 O、H、N、plan 原值和 request_id。令 ids,slots = _dlm_fill_ids(backend,pseudo_source(record),record["plan"],2)，复用原 special-token 处理、原 chat template、PLAN 与 SLOT 标头。H 包括 O+H₀+N₀。全量输入 ≤8192，禁止重构提示、加 padding 或截断，所有槽初始为 5，输入长度或身份不符 HOLD_INPUT。固定区每轮不动。CPU 回放用 SimpleNamespace(tokenizer=tok,mask_id=5) 同法重建。

worker 仅可读取票据、位置表、固定配置、盲输入、基座、FIX adapter、L/locks/endpoints.json、必要项目源码、解释器库和本进程独占缓存。使用纯标准库启动，加载票据后先安装细粒度 realpath 审计，再读配置、数据或模型。读取源码限必要运行依赖，禁止读取独立 CPU 审计或测试源码中的历史预期。禁止读取父实验 requests/pred、历史轨迹、计划 CSV、审计输出、评估表、训练行、参考、报告、压缩包、Git 对象和其他 worker 输出。不得把整个 runs、.local_runs、父目录或 sys.prefix 的宽泛上级加入白名单，V/.venv 仅精确放行解释器依赖。写只在独占 attempt 下，读写模式须分别获准。禁止目录遍历旁路、同名软链、联网和额外推理子进程。必要本地编译工具记日志。输出审计记录及覆盖局限，Python hook 不构成系统级隔离。外部传参不得包含历史 token、候选或预期结果。调度器只持盲票据，独立 CPU 核验在子进程退出后读历史结果。

### 3.2　模型与性能条件

首选 V/.venv/bin/python，其次 P/.venv/bin/python，保留 venv 入口路径。要求 Python 3.11.18、torch 2.6.0+cu124、transformers 4.57.0、peft 0.17.1。记录实际可执行文件、GPU、驱动、dtype、注意力实现、tokenizers 与 numpy。沿用 Backend("illada",cfg["model"],"cuda:0").load()、use_cache=False、PeftModel.from_pretrained(base,adapter,is_trainable=False)、eval()，挂回 backend.model。检查 default adapter 启用、未禁用未合并、448 张量、mask_id=5、eos_id=2。加载、每对结束与退出前以 state_digest(get_peft_model_state_dict(model).items()) 对 §1.3 锁。禁止量化、替换内核、采样、复用模型状态或进行推理加速重写。

固定臂每轮只有一对同源位置集合，不存在按臂分别构造两张位置表的步骤。同一来源同 GPU、进程、加载实例，先 Fixed-J0 再 Fixed-T1。每臂重新复制初始 ids，重置 Python random、NumPy、torch CPU/CUDA seed=42。torch.inference_mode()，逐臂同步计时并 reset_peak_memory_stats。不共享 logits、前缀计算或最终画布。即使两臂状态恰好相同也分别运行完整前向。

### 3.3　核心循环

~~~python
# P 为本请求的 64 个位置三元组。rank 只记录当前臂本轮的观察。
x = list(ids)
banned = set(backend.tokenizer.all_special_ids or []) | {5}
pool = slots[0] + slots[1]
for t in range(1, 65):
    free = [q for q in pool if x[q] == 5]
    chosen = P[t-1]
    assert len(free) == 195 - 3*t
    assert len(chosen) == len(set(chosen)) == 3 and set(chosen) <= set(free)
    logits = backend.aligned_logits(torch.tensor(x, dtype=torch.long, device=backend.device))
    assert logits.ndim == 2 and logits.shape[0] == len(x)
    assert torch.isfinite(logits[pool].float()).all().item()
    rank = [(*_choose(logits[q], banned, 2), q) for q in free]
    rank.sort(key=lambda a: (a[0], a[2]))
    # 独立校验另外计算，不从 rank/current 取值，也不增加前向
    check_ids = []
    for q in chosen:
        scores = logits[q].detach().float().clone()
        for v in banned - {2}:
            if 0 <= v < scores.numel():
                scores[v] = float("-inf")
        check_ids.append(int(scores.argmax().item()))
    del logits
    current = {q: (v, i) for i, (h, v, q) in enumerate(rank, 1)}
    shadow = [[q, v] for h, v, q in rank[:3]]
    commits = [[q, current[q][0]] for q in chosen]
    assert check_ids == [v for q, v in commits]
    chosen_ranks = [current[q][1] for q in chosen]
    y = list(x)
    for q, v in commits:
        assert y[q] == 5 and (v == 2 or v not in banned)
        y[q] = v
    z, edits = list(y), []
    if t == t_star:
        assert p == slots[0][95] and x[p] == 5 and [p, 220] in commits
        if arm == "Fixed-T1":
            z[p] = 2
            edits = [[p, 220, 2]]
    record_round(x, y, z, rank, chosen, chosen_ranks, shadow, commits, edits, check_ids, t)
    x = z
~~~

三个位置同时从同一份 x 的 logits 取词，禁止槽内串行更新。_choose 先在 float32 屏蔽非 EOS 特殊项，再做 argmax，按原函数算熵。禁止提前写 EOS、把注入算作自然提交、按 shadow 改选、因低置信度延迟、重掩、重排、回填 J0/T1、截去首 EOS 后的待生成位或启用 DINGO。若 p 未自然得到 220，立刻 HOLD_PARITY，绝不强制写成 220。提交记录保留自然 220，单独 edits 记录 2。其后该位因已经提交而不重写。shadow 是固定轨迹当前状态下的假想自由提交，仅在尚未分叉时能与历史自然臂直接对照。

### 3.4　可核验的新日志

JSON/JSONL 与位置表同编码，每个对象末尾单 LF。文件 SHA 按字节，画布按原 gmem.ab.panel.digest(list[int])，相互不得混用。D/requests/NNN.json 沿用 Tail19 请求键，NNN 为原 seq 补零。明确写以下字段：

- 顶层 schema_version=1、run_id、freeze_sha256、schedule_sha256、seq、request_id、request_input_digest、attempt、worker_uuid、checkpoint_sha256、adapter_tensors_digest、exit_adapter_digest、length、plan、input_sha256、slot_positions（两对闭区间）、p、t_star、arms。arms 精确两键 Fixed-J0、Fixed-T1。
- 臂内 forwards、input_positions、seconds、peak_allocated_bytes、final_canvas_sha256、slots、rounds。每槽 index、token_ids（全 96）、eos_index（首 2 的偏移或 null）、text。用 decode_slot 从首 EOS 前原样解码，缺 EOS 解满 96，禁止修复或 strip。
- 每轮 t、active=[0,1]、left=65−t、free_before、k=3、forward_index=t、finite、x_sha256、y_sha256、z_sha256、eos_x/y/z（各双索引，缺失 null）、rank（按熵升序再按位置，元素 [q,v,float(h).hex()]）、fixed_positions、chosen_ranks（按 chosen 顺序，排名从 1 起）、shadow_commits、commits、edits。无须保存完整 logits。每个选定位置另用本轮原始 logits 的独立 float32 合法 argmax 复核，保存 check_ids[3]，不得从 rank 复制该检查值；不追加前向。
- 双臂共 38 个请求执行、2,432 轮前向、8,443,904 个输入位置、7,296 个自然提交、237,120 条排名、19 次人工编辑。每臂每来源 64 轮、192 次提交、6,240 条排名，每臂总输入 4,221,952。失败尝试不得计入正式数。

## 4　独立验收与止损

### 4.1　首批和全量

首批固定原 seq 2、3，分别代表干预后下一轮指定位置会出现与不会出现自然取词差异的情况。双卡各一对，单卡连续两对。首批成功计入正式 19 对。独立 CPU 进程通过 pilot 后才发其余 17 对。下列每项都先在首批子集执行，面板合计仅全量强制。任何不符保留首个 seq、arm、t、q、期望和实测，终止后续派发，不得换样、调阈值或按结果重跑。

1. **轨迹完整性。** replay.py 禁止导入新 engine、worker 或使用写盘 compare。用锁定 tokenizer 和原盲输入重建初始 ids、digest、request_digest、slot_positions。独立从 T 中 J0 的位置重建 P，逐轮验证 x 摘要、MASK 集、rank 全覆盖无重复、候选范围与禁词、有限熵及排序、shadow、指定位置和实际值。按下列恒等式重建 y、z、EOS、固定区、摘要与终态。检查摘要链、无残留 MASK、原文一致。错误 HOLD_REPLAY。

~~~text
positions(commits) = P[t−1] = fixed_positions                 # 同序
commits[j].id = rank[chosen_ranks[j]−1].id = check_ids[j]
rank[chosen_ranks[j]−1].position = P[t−1][j]
positions(shadow_commits) = positions(rank[:3])
edits = [[p,220,2]] 仅当 Fixed-T1 且 t=t_star，其他为空
MASK(x_Fixed-J0,t) = MASK(x_Fixed-T1,t) 对所有 t
~~~

2. **无干预复现。** Fixed-J0 与封存 J0 在所有轮次必须 active、有序 commits、x/y/z 摘要、槽界、最终 token IDs、首 EOS 与解码文本相同。每轮 shadow_commits=commits。失败 HOLD_PARITY。跨运行未提交位置的候选或熵末位差异另列，不能放宽已提交结果。无权通过强制复写旧 token 达到一致。
3. **配对共同前缀。** 到 t_star 含该轮为止，两个固定臂的 x、rank（含熵）、commits、y 必须逐项相同。此前 z 相同，干预轮 z 只差 p 一个 ID。Fixed-T1 与历史自然 T1 在这些轮次也必须 x/y/z 摘要和 commits 相同。全量 t_star 之和 71。干预后的任意轮次若某位已经提交，则后续不得改变。两臂终态 Hamming（含 p）恰等于 1 加各轮自然 commits 同位置不同 ID 总数。出现回写、计数不符 HOLD_REPLAY。
4. **关键反复制检查，只允许 CPU 验收读取这些预期。** 在 t_star+1，Fixed-T1 的 x 必须等于历史 T1 当轮 x。CPU 从历史 T1 当轮 rank 生成 position→candidate 映射，仅作事后核验。按本轮固定位置取出的 3 个现场 ID 应与该映射相同。Fixed-T1 的 shadow_commits 应等于历史 T1 当轮 commits，且位置集合在全部 19 组均与固定位置集合不同。此时 Fixed-T1 的实际 commits 不应被要求等于历史 T1、J0 或 DINGO。允许个别请求的取词与 J0 碰巧相同，判据是各自现场 logits。**从这一轮的 y 开始，禁止继续要求与历史 T1 或 DINGO 轨迹一致。**

|t_star+1 校验项|由历史工件预先重建的期望|
|---|---|
|指定位置合计|57；其中 33 个在现场自然前三之外，最深排名 11|
|相对 J0 同位自然 ID 不同|19 个位置，全部在第一槽，均由非 EOS 变成 EOS|
|出现上述差异的来源|2、4、12、13、21、25、28、43、45、53，共 10 组|
|第一槽差异偏移分布|87 有 1、91 有 5、92 有 4、93 有 9|
|第二槽指定位置 ID 不同数|0；不意味着全部未提交候选相同|

首批对照中 #02 应有两个指定 ID 差异，#03 为零。按每组实际历史 rank 动态计算预期和计数，禁止将表写成生成器规则、把 token 映射传入 worker 或把检查值当观测值。指定 ID 或 shadow 不一致 HOLD_PREFIX。若只有第 4 名之后的相对排名漂移、实际 ID 与前三均不变，记录 NUMERIC_NOTE，最大名次 11 仅作数值复现参考。此检查不能单独证明后续每轮均未复制，须同时通过权限隔离、伪造输入负测、全轮 check_ids 与源码检查。

5. **资源与权限。** 双臂同请求身份、同 attempt 和 UUID。模型及适配器摘要、前向计数、无额外调用、无读写拒绝均合格。拒绝访问 HOLD_GUARD，非有限值或装载错误 HOLD_IMPL。O/verify/{pilot,raw}.json 写每例 prefix、复现、差异和所有实算计数，禁止将预计总数直接写入报告。
6. **封存。** 全量 raw 先验 19 个请求各一次，再按 seq 升序为每臂写 D/pred/raw/{Fixed-J0,Fixed-T1}.jsonl，臂内字段除 rounds 外连同顶层非 arms 字段、arm、request_sha256、rounds_sha256（rounds 整数组按规范单行含 LF）扁平化。D/pred/seal.json 绑定 freeze、位置文件、终点、原 seal、每个请求相对路径与摘要、两份 raw、运行清单和计数。seal 写成后只读，才可运行 compare。pilot 只做回放和门禁，不打分。

### 4.2　必须通过的 CPU 测试

使用独立临时目录，禁止写历史路径。pytest 全通过，无跳过、xfail 或测试期 GPU。覆盖下列场景，写 O/tests/cpu.xml 和逐条测试映射。

- 用合成且依赖 x 的 logits 跑足两臂各 64 轮。模拟原自然选位执行器生成 J0 与位置表，Fixed-J0 精确复现。设置某轮固定三位与自然前三完全不交、同位当前最佳 ID 不同于假历史 ID、熵并列、EOS 合法、MASK 禁止。确认只在指定位置写入当前 argmax。spy 断言每轮恰一前向且收到前一轮 z。验证 q 的绝对位置与 slot offset 不混用。
- 在合成副本仅替换历史 commits 第二列和历史终态，不改变第一列。**仅测试纯 position_line 函数**的输出字节不变，生产原始校验必须拒绝被篡改历史。另在位置文件完全不变时替换合成 logits，验证现场 ID 随之改变。生成器必须能在历史原件不可访问时仅凭盲输入、位置表、模型与票据运行。
- 验证 220 未自然出现、提前写入、两次编辑、错轮次、跳过 EOS 后位置、commits 从最终值回填、shadow 误用、候选非有限、少一次前向、每槽独立改排、位置重叠、位置表带 token 或多余字段、末轮仍 MASK 等均失败。真实面板验证摘要、19×64 与直方图，CPU 验证 §4.1 的历史单步期望，无需模型。
- 权限负测覆盖历史请求、rank、T/pred、gold、审计、ZIP、软链接、读写混合权限，另测双卡分派、外部显式空卡、OOM 回收、已完成请求防重复。
- 造微型 Git 仓库复现上轮场景。bootstrap 后修改新源码并新增测试，CODE 前允许；修改任一 BASE 文件、把旧文件移出保护集合、CODE 后修改新增文件均必须失败。已有非暂存删除前后保持不变通过，其他删除拒绝。测试加入新包不能使原父集合膨胀。
- 模拟已封存 metrics、round_pairs、report、seal、测试 XML 各改一字节，final 必须失败，且故意损坏的字节不能被 final 改回。终验重复调用不得触发生成、重写结果或修改历史状态。测试边界见 §5。

## 5　评价指标与判定

所有主表以来源配对，保留原 19 行和 38 槽。只对自然组和固定组各比较一次，另作 T1 对 Fixed-T1 的描述。禁止合并两槽作为 38 个独立来源。无金标打分、无语义盲评、无显著性宣称。

### 5.1　逐轮机制诊断

从原始 rounds 复算，按 seq,t 保存 D/eval/round_pairs.jsonl 共 1,216 行。记录各臂有序位置、各槽提交数、相同位置 ID 差异数、首 EOS、固定臂每个指定位置的自然名次。每行带 request_id、freeze_sha256。定义：

- 对历史 J0/T1 分槽报告当轮位置集合对称差大小、共同提交位置 ID 不同数、名额差、无序 (q,id) 集合首次不同的轮次。首差时若一方是另一方的真子集，检查差集是否全 EOS。预期第二槽 19/19 首差伴随名额变化，18/19 仅 EOS，例外 #21。t_star+1 全局提交位置分叉 19/19、第二槽集合分叉 5/19。
- 对两个固定臂，位置和每槽名额始终相同。按槽记录当前自由位中不同 top1 的个数和分母、选中位不同 ID 数、EOS↔非 EOS 数、非 EOS↔非 EOS 数、z 差位数（另报排除 p 版）。计算首次候选不同、首次实际自然 ID 不同、首次共同正文内实际 ID 不同的轮次，缺失用 null。共同正文只含两臂终态首 EOS 之前的交集，排除首 EOS 和尾部。区分未提交候选、写入和最终可见值。
- 对 Fixed-T1，off_top3=|set(fixed_positions)−set(shadow_positions)|，每轮 0…3。统计干预后每来源累计、首次非零 t、指定位置名次中位和最大值。另报每个指定位置相对该轮第三小熵的正差 max(0,h_selected−h_3)。熵用 float.fromhex 还原。这一偏离反映强制调度代价，不能视为概率意义上的置信度损失。t_star+1 后不得把 shadow 当成历史 T1。
- 从 T1 和 Fixed-T1 各自画布分别计算最终差异，不能跨两条已分叉路径直接以未提交候选比较作机制判断。固定两臂首个不同 ID 一旦写入便不会再消失；仅首 EOS 之前的差异可能进入输出。

### 5.2　结构与文字

每个臂按同一规则重解码。首 EOS 前正文，若无 EOS 则全部 96 位。保留原文、body_ids、cut、eos、有无 MASK、解析错误、value/label/scope、原始首字段、归一化值和状态。原 parse_json_text 和 parse_item(schema="value_label_time_scope") 单次解析，禁修复，slot_strict 为三元组可解析、value 和 label 去空白都非空、有 EOS 且无 MASK。scope 可为字符串或 null，分开统计空串、null 和缺字段。组严格要求两槽严格且原 apply_plan 成功。历史 J0 严格槽 8/38、组 2/19，T1 为 7/38、0/19。按臂报告首 EOS 偏移分布、无 EOS、空白、重复及与未删除 O 的 value 相交。重复定义为两槽均可读且 N(value) 相同；旧值相交按每来源去重可读集合与归一化保留旧 value 集交集大小求和。另标结构是否可交付，不把只读出首字段当成成功写入。

value 提取延续 Tail19，独立于整槽 JSON 是否合法。N(s)=" ".join(unicodedata.normalize("NFKC",s).casefold().split())。原文从 `["` 开始才尝试 json.JSONDecoder().raw_decode(text,1)，异常或非字符串为 MISSING；归一化后无 isalnum 字符为 EMPTY，等于 user、user is、user has 任一为 SHORT，其余 READABLE。两臂都 READABLE 时按 N 是否一致判 SAME/CHANGE；仅对照可读 LOSS，仅干预可读 GAIN，均不可读 UNKNOWN。空白和残片不可作 SAME。每槽每比较五类加到 19。纯交换只在四个 value 均可读、有序不同而 Counter 相同判 true，不足则 null。相近措辞的交换无法由这个指标识别。

D/eval/slot_pairs.jsonl 38 行，按 (seq,slot) 嵌套四臂及三对文字比较。列出完整 token Hamming（第一槽另排除 p）、首 EOS 前 token 序列是否不同、共同正文 Hamming、正文原文及 N(text) 是否不同、首 EOS 位移、结构变化和 label/scope 是否改变（双方可解析才比）。D/eval/source_pairs.jsonl 19 行，列出两槽五分类、重复、纯交换、可读集合是否不同、任一槽与双槽正文变化、首次分叉轮、命中主分析集合。D/eval/metrics.json 给各分子、分母和来源列表。三对统一按 (J0,T1)、(Fixed-J0,Fixed-T1)、(T1,Fixed-T1) 顺序，左为对照、位移一律右减左。每个输出有身份与冻结摘要，不能用固定 57 或 119 作分母。

### 5.3　主分析与预设止损

先仅用历史 J0/T1 重建下表。顺序 SAME、CHANGE、LOSS、GAIN、UNKNOWN。

|槽|五类|正文原文变化|
|---|---|---:|
|0|1 / 13 / 1 / 2 / 2|17/19|
|1|0 / 14 / 0 / 1 / 4|16/19|

主分析集合 K 是历史第二槽双方可读且文字改变的 14 组，正好等于 J0 第二槽可读集合。固定为 4、12、13、19、20、21、25、28、41、42、43、45、46、50。其余 #02、03、16、17、53 必须照常运行并纳入 19 组全表，不能拿其中的 GAIN 抵消 K 中的 LOSS。

对 K 按 Fixed-J0 与 Fixed-T1 第二槽分类。S=同值，C=仍异值，L=干预后不可读。因 Fixed-J0 必须等于 J0，S+C+L=14，GAIN/UNKNOWN 在 K 中均为 0，否则 HOLD_SCORE。主报 S/14、C/14、L/14 及最保守未证明相同的 (C+L)/14。补报 C/(S+C)，分母零写 null。对 C 再列 Fixed-T1 等于自然 T1、三者均不同两类。另给全 19 组按槽分别制作自然→固定五类转移矩阵、19 组正文及严格组的配对增减，单列 #19、45、46、50 原文，禁止自动给事实结论。

阈值为本轮在新推理前制定的探索性分流线。要求至少约三分之二来源支持同一方向，同时防止不可读结果带来虚假稳定。不得照搬 Tail19 的 C1≥5 作为本轮成功门。

~~~python
def route(S, C, L):
    assert min(S, C, L) >= 0 and S + C + L == 14
    if L >= 2:
        return "READABILITY_LIMITED"
    if S >= 9 and C <= 4:
        return "POSITION_DEPENDENCE"
    if C >= 10:
        return "PERSISTENT_UNDER_FIXED_POSITIONS"
    return "MIXED_REPORT_ONLY"
~~~

只在所有工程检查完成后使判定生效。测试至少覆盖 (9,4,1)、(9,5,0)、(10,4,0)、(4,10,0)、(4,9,1)、(12,0,2)、(0,0,14) 和非法分母。另列将 S 下限、C 上限、持续 C 下限从 (9,4,10) 同时改为宽松 (8,5,9)、严格 (10,3,11) 的敏感性，L 门不变。不得择优或把机械判定升级为语义改善。

|结果|只写入研究建议，不在本轮启动|
|---|---|
|POSITION_DEPENDENCE|考虑下一步仅固定每轮各槽提交数量，允许槽内自然排序，分离名额竞争与槽内选位|
|PERSISTENT_UNDER_FIXED_POSITIONS|优先考虑尾部可见性和上下文传递，不能把所有变化归为名额竞争|
|READABILITY_LIMITED|先检查强制低排名写入、截断与字段残片，不把失去可读性解释为抑制变化|
|MIXED_REPORT_ONLY|保留不确定，按来源报告，不增加种子、臂或手选子集|

哪怕达到第一类，若结构交付变差或可读值只是恢复原来的错误，仍只报文字敏感性减弱。所有情况结束后暂停。

## 6　状态机、调度与可重复执行

### 6.1　CLI 实现顺序

下列是须由新包实现的命令，不得套用旧 CLI。执行前读取本任务书，完成代码、测试和配置。新包 __init__.py 仅放版本常量，CLI 延迟导入，避免 worker 提前加载含历史记录的模块。先把本文和启动文本保存到 R，确认无凭证。bootstrap 用标准库，不加载 GPU，记录首次父快照和 O/env.json，写 W/python.path。测试使用选定解释器，pytest 不可用时仅合成 CPU 测试可转用 P/.venv 同一兼容栈并记录。CPU 使用 W 下专属缓存，禁止生成旧目录字节码。以下为首次执行命令，按阶段执行并实际检查返回值和暂存范围。

~~~bash
set -euo pipefail
cd /data/lxy/agent_memory/gmem_research
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=42 PYTHONPATH="$PWD/src"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
export FIXED19_VISIBLE="${CUDA_VISIBLE_DEVICES-__UNSET__}"
export CUDA_VISIBLE_DEVICES=""
W=/data/lxy/agent_memory/.local_runs/fixv3_fixed_pos19_01
CFG="$PWD/configs/ab/fixv3_fixed19.yaml"
.venv/bin/python -m gmem.fixv3_fixed19 --config "$CFG" bootstrap
PY="$(cat "$W/python.path")"
fixed19_run() { "$PY" -m gmem.fixv3_fixed19 --config "$CFG" "$@"; }
fixed19_run audit
fixed19_run extract
fixed19_run test
git -C .. add -- gmem_research/src/gmem/fixv3_fixed19 gmem_research/tests/fixv3_fixed19 gmem_research/configs/ab/fixv3_fixed19.yaml CURSOR_TASK_FIXV3_FixedPositions19_v1.0.md CURSOR_START_FIXV3_FixedPositions19_v1.0.txt
git -C .. diff --cached --name-status --no-renames
# 在此检查所有暂存项仅为上述新文件，发现无关内容立刻停下
git -C .. commit -m "Freeze paired fixed-position decoding implementation and tests"
fixed19_run freeze
fixed19_run verify ready
fixed19_run dispatch --phase pilot
fixed19_run verify pilot
fixed19_run dispatch --phase rest
fixed19_run verify raw
fixed19_run seal
fixed19_run compare
fixed19_run report
fixed19_run verify final
fixed19_run deliver
fixed19_run status
~~~

bootstrap 后先从 CSV 生成 D/schedule/panel.jsonl，仅含 seq、request_id、p、t_star（audit 命令完成，调度器依此发票据）。audit 只读核历史摘要和臂数据、重建 §5 历史面板等，写 O/audit.json；extract 写位置表和 O/schedule_check.json。test 执行 python -m pytest -q -p no:cacheprovider tests/fixv3_fixed19 --junitxml=runs/fixv3_fixed_pos19_01/tests/cpu.xml。每次 audit/extract/test 完成记录实际新源码、配置、测试的内容指纹。若冻结前修补了代码，按最新内容重新执行这三步，旧尝试移至 O/dev_attempts/ 下只增不改，不刷新首次历史快照。若同一位置表已存在且字节一致，仅重新验证。若任一输出错误，先保留证据再处理，不能用已有文件存在代替门禁。

freeze 检查工作树新源码等于 CODE 和最后成功 audit/extract/test 对应版本，锁 O/locks/protocol.json，含协议版本、CODE、BASE、环境、配置、源码/测试/文档、旧锁、位置表、四字段调度面板、模型指纹、CPU 校验、测试 XML、决策阈值摘要。生成 O/freeze_sha256.txt，锁内禁止包含自身或未来结果。冻结后禁止改代码、配置、阈值、面板或重置锁。verify ready 只验证锁、票据模式、权限隔离、独立重建输入画布、可用路径和试运行状态；另由只读 CPU 审计核对历史。冻结后遇到代码缺陷立即 HOLD，禁止擅自二次冻结、覆盖结果或放宽检查。

### 6.2　调度、计量和恢复

- CPU 父进程按调用前允许集合识别设备。显式空串不是未设置。按 UUID 或物理索引筛选授权可见的 A100 80GB，free MiB 降序、UUID 升序，至多两卡。每个独立 exec 子进程 CUDA_VISIBLE_DEVICES 仅一个 UUID，逻辑 cuda:0，启动核对实际 UUID。共享卡允许，记录启动负载，不因他人占用而拒绝，不触碰他人进程。两卡并行不同来源，禁止跨卡拆一对或分布式训练。
- 首批 #02、03 后按剩余 seq 升序轮转分配，同卡串行。单卡可完成全流程。只有加载或计算时实际资源不足才释放本进程并换可用卡或等待 30 秒重试一次。无可用授权设备或二次失败 WAIT_RESOURCE。已通过退出和完整性检查的对不重跑。若有完整结果但退出状态不明或冲突则隔离、HOLD_IMPL，禁止自动重跑选优。无 GPU 时间上限。
- 每对写 W/attempts/<attempt>/out/NNN.json 临时文件，fsync，worker 成功退出且退出摘要通过才由父进程排他发布到 D/requests。失败尝试与半对结果隔离，不拼接臂。保留 O/runtime/<attempt>/ 票据、环境、进程退出码、guard 报告、stdout/stderr、资源错误和重试原因。临时锁只在 W，原子发布防并发重复，恢复按已有终态锁和摘要逐条核验，再派未完成来源。
- O/meter/ledger.jsonl 按 session_id 记 REQUEST、每 30 秒 HEARTBEAT、finally 中 RELEASE，记录单调纳秒、UTC、UUID、负载和已完成 seq。gpu_wall_seconds 为各设备占用区间并集之和，gpu_elapsed_seconds 为所有设备时间并集。均含申请、加载、失败、释放过程。未闭合标 incomplete，不补造。分别报告正式和失败开销、每臂模型解码时长以及各请求峰值最大值，不用最后一例冒充全程峰值。
- O/commands.jsonl、events.jsonl、status.json 只记录控制流，不进入自引用锁。首错不可覆盖，追加新事件。status 只读。退出码 0 成功，10 WAIT_RESOURCE，20 HOLD_*，30 HOLD_GUARD。任何非零立即停链，不执行 deliver 掩盖首错。不得修改旧状态。只允许按原锁恢复资源中断或重新做无副作用的验证、传输。首次环境变量的授权范围不能因恢复时沿用 CPU 空串意外丢失或自行扩大。

## 7　只读终验与交付

### 7.1　终验必须能发现被改写的结果

compare 生成一次 D/eval 下四份文件，report 生成 O/REPORT.md、CASES.md、decision.json、OPEN_ISSUES.md。decision 写 candidate_verdict、semantic、coordination、next_allowed 及计算输入，是否生效由独立 final 回执决定，不再回写 decision。CASES 按 19 个 seq、38 个槽并排四臂原文、首 EOS、可读性、结构和第一处真实差异来源，完整原文用转义代码块，附输入与参考的路径和 request_id 供顾问会后复审。禁止模型或人工语义打标签。REPORT 至少包含四臂表、K 的每例分类、两槽转移矩阵、指定位置与影子排名、首分叉、#19/45/46/50、资源、偏差、解释边界与后续建议。

**禁止**使用“先执行 compare 写回原件，再读 saved 判断相等”。执行如下：

1. compare 和 report 各自成功结束后生成不可覆盖的 O/locks/{eval,report}.json，分别记录本阶段已发布的结果文件相对路径和 SHA，不纳入锁自身、未完成状态日志或未来文件。先读已有 bytes 并验证锁，冻结内存副本；校验失败立即 HOLD_SCORE。verify final 进程禁止调用带写盘的原生产管线。只允许向 W 下新临时目录、O/parents/{after,diff}.json 和新的验收回执写入。控制日志由父进程追加。
2. 独立 verify.py 从原始请求、原位置表、盲输入和历史只读请求重算。不得导入新 metrics、engine、worker 或调用旧 compare。独立实现 §4 回放、首字段提取、分类、主要计数和分流。所有派生表按唯一键集合、行数、字段、值对照，不得只验存在或汇总。浮点误差仅限诊断统计绝对误差 1e−12，ID、哈希、排名、文本、计数和状态精确相同。报告核对表格与决定输入，原件校验前后 SHA 必须不变。核对测试 XML、原始请求、前向计数、4 臂表、授权读取日志、父快照、CODE 和两次 seal。
3. 通过才新建 O/verify/final.json，绑定历史和新 freeze、seal、CODE、位置表、19 份请求、全部派生表、报告、decision、测试 XML、父快照和异常日志摘要，engineering=SEALED，next_allowed=REPORT_ONLY。失败只写独立错误记录，保留首错与所有原件，不生成 PASS。再次运行仅重验，已有通过回执不重写。最终控制日志与交付清单独立锁定，避免自引用。
4. 任何代码或协议问题在冻结后只能报告，不能仿照上次补正自行创建放行通道。父资产被改时先隔离证据，禁止替用户恢复其文件。即使研究结果很强也不突破工程门禁。

### 7.2　增量交付

deliver 先只读确认 final 回执及全部绑定摘要。将命令日志与状态封在 PACKAGE_READY 快照后停止对它们写入，打包和远端传输日志另存 W/receipt.json。只纳入新包、测试、配置、两份本轮说明、D 和 O 的正式工件、失败记录与核验材料。排除 W、delivery 本身、基座、adapter、HF 缓存、凭据、原始对话及历史整包副本。必要时对新增且被忽略的正式工件按白名单逐文件 git add -f，不修改 .gitignore。

O/delivery/ 下生成 artifact_inventory.tsv（相对路径、字节数、SHA256、模式、类别、纳入理由或排除理由）、manifest.sha256（纳入项及 inventory）、FIXV3_FixedPositions19_Review_01.zip（manifest 所列文件加 manifest 本身）及 .zip.sha256。检查 ZIP 路径唯一、无越界、解压测试与字节对账。先冻结所有包内文件再打包，封包后不得修改 status、commands、报告或任何 ZIP 成员。

仅暂存受控新文件，交付提交必须以 CODE 为父。推送前复核 BASE→交付只有白名单新增，无历史删除、修改或重命名。仅快进推到 GitHub 的 h-explore-s-assumed-v1，fetch 后核完整 SHA、每项 blob、模式、大小、实际字节 SHA256、清单与 ZIP。推送受阻 HOLD_GIT，保留完整本地交付，不重跑推理。凭证与未暂存历史删除禁止进入提交。

### 7.3　回传与停止

成功后回复 FIXED_POS19_COMPLETE_WAIT_INDEPENDENT_REVIEW，返回以下项目。若失败只报实际停点，不得用草案判断放行。

1. 分支、完整 BASE/CODE/交付 SHA、冻结和 seal 摘要、原件保护及既有删除状态、GitHub 核验数量。
2. 位置表摘要、无 token/无历史回灌的源码与测试证据、两臂各 19 请求与 1,216 轮统计、首批和全量回放、干预后首轮的独立校验。
3. 四臂表、两槽五类与转移矩阵、K 上 S/C/L 和来源列表、首个自然 ID 差异、影子偏离与结构代价、预设判定和敏感性。不得把字符串改变包装成事实得失。
4. 完整链接至源码、测试 XML、位置表、每请求轨迹、两份 raw、seal、全部 eval、CASES、REPORT、decision、final 回执、异常与计量、manifest、ZIP 和 SHA256。
5. 资源、共享、重试、异常、证据限制及尚未完成项。不得启动任何后续实验。

## 附录　实现前与交付前的自查

|易错点|必须看到的证据|
|---|---|
|误锁 token 或熵排名|位置文件只有 seq 和 positions，固定位置在替换 logits 后写入的 ID 会变化，worker 无权访问历史预测|
|名义固定而实际仍用 top-3|干预后首轮现场选位和 shadow 集合分叉 19/19，指定 57 位中 33 位不在 shadow|
|误把 t_star+1 当长期共同前缀|与历史 T1 对齐到该轮 x；当轮 y 起允许不同，后续逐轮只按现场分布回放|
|将不可读算成稳定|K 固定 14，S+C+L=14，报告 LOSS，另报完整 19 组与终态正文|
|把早期 EOS 改写直接当正文变化|全 96 位、有效正文交集、实际解码文本、首字段和整组严格交付分别报告|
|父快照混入本轮开发|BASE 树固定历史路径，CODE 单独锁本轮，回归测试重演上次两种差异|
|验收覆盖原结果|先锁现有文件再独立只读计算，篡改负测确认错误字节保持原状|
|报告或 ZIP 在认证后漂移|final 绑定报告，交付控制日志先封口，远端回执放包外|
