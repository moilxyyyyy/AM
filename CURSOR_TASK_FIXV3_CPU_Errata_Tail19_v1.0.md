# FIX-V3 历史 CPU 勘误与 19 个来源的单点尾部干预

**Cursor 执行任务书 v1.0　｜　FIXV3_TAIL19_01　｜　2026-12-27**

`EXPLORATORY_ONLY · POST_HOC_SELECTION · H_ONLY · S_ASSUMED · INNER_DEV · ORACLE_PLAN · SINGLE_ENDPOINT · NO_AI_REVIEW · REPORT_ONLY`

## 0　授权、估计对象与终止线

完成 C（历史 CPU 勘误）、T（19 对同卡推理）、V（独立回放与机械诊断）、D（增量归档与 GitHub 核验）后暂停。CPU 只指勘误与复算。T 需要 GPU。允许新增同条件 J0 复现作为配对校验，唯一干预臂为 T1，这里的 T1 只是臂名，所有数据任务均为 **T2-H**。每来源一对，不采种子、不扩样、不调参。

问题是固定同一终点、输入和联合解码算法时，把第一槽末位刚提交的 220 改为 EOS 一次，会不会改变最终可见正文，尤其是**从未直接编辑的第二槽 value**。估计本次选定来源中的路径敏感性。该位仅相对历史 J 的最终首 EOS 属于尾部，干预当时首 EOS 可能尚未确定。不能断言 padding 是根因，不能分离 EOS 身份、位置、全局提交配额和注意力的作用，不能推算全体增益。已知下一轮会分叉，不拿它当新发现。

禁止改写旧协议、旧代码、历史工件、封存状态及本轮开始前已有的任何文件。禁止 AI Review、语义评审包、人工标注、S 审核、FIX-S、A_REL、E2V、训练或续训、Value-only/FILL-only 实施、DINGO 再推理、AR 推理、其他干预、输出修复后回灌。B13 维持 WAIT_CHANNEL、B_J=7/57、STOP_DELIVERY。DINGO 维持 SEALED、INCONCLUSIVE_REPORT_ONLY。新结果始终 semantic=NOT_ASSESSED、coordination=NOT_ESTIMABLE、next_allowed=REPORT_ONLY。本文独立授权诊断，不通过旧 CLI 推进旧状态机。

## 1　工作边界、文件与指纹

在 [GitHub 固定提交](https://github.com/moilxyyyyy/AM/commit/e778420af666c182a2fe2f3a76cbc67f741dcf93) 上工作。先确认本地分支 h-explore-s-assumed-v1、GitHub 指向 moilxyyyyy/AM、fetch 后远端头与本地 HEAD 同为 BASE。只允许本任务书和启动文本作为已有未跟踪输入。若已经有本轮增量，须证明 BASE 是祖先、差异完全限于本任务新增路径，按同一锁恢复。其他冲突 HOLD_BASE，不 reset、stash、切换他人分支或覆盖文件。只读检查不触发旧 CLI。

~~~text
BASE = e778420af666c182a2fe2f3a76cbc67f741dcf93
R = /data/lxy/agent_memory
P = R/gmem_research
B = R/experiment_artifacts/ab_maskfix_b13
L = P/runs/ab_maskfix_b13
G = R/experiment_artifacts/fixv3_dingo_joint_01
H = P/runs/fixv3_dingo_joint_01
V = P/runs/v3_h_exploratory_01/dingo_hfill_v1
D = R/experiment_artifacts/fixv3_tail19_01
O = P/runs/fixv3_tail19_01
W = R/.local_runs/fixv3_tail19_01
~~~

新增 P/src/gmem/fixv3_tail19/ 下 __init__.py、__main__.py、audit.py、panel.py、guard.py、engine.py、worker.py、dispatch.py、replay.py、metrics.py、deliver.py、util.py，P/tests/fixv3_tail19/，P/configs/ab/fixv3_tail19.yaml 与 tail19.csv，O、D、W。R 根目录收录本任务书及所给启动文本（如只收到粘贴文本，原样保存为 CURSOR_START_FIXV3_Tail19_v1.0.txt）。W 仅存隔离运行缓存、临时文件、运行回执和互斥锁，永不提交。源文件、配置、测试、文档与工件分开提交。测试不在源目录产生缓存，新增包与测试目录只放将被提交的文件。禁止全局 git add，忽略路径仅逐文件显式加入。不要提交权重、密钥、环境、缓存、旧工件副本或原始对话副本。

bootstrap 首次写 O/parent_before.json，verify final 写 O/parent_after.json。前后对 B、L、G、H、旧源码、配置、测试和两份旧任务书做 path/size/mode/SHA256 快照（常规文件含被忽略的本地适配器，排除 __pycache__，符号链接记目标并拒绝受保护数据路径越界），保存 O/parent_{before,after}.json。对 BASE 跟踪文件另校验 Git blob、模式及新增路径白名单。父目录禁止产生新缓存。历史已公开的文件字节可由独立只读 CPU 审计进程散列。新生成进程绝不可见评分文件。

### 1.1　必须匹配的 SHA256

~~~text
B/infer/inputs.jsonl               7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0
B/pred/raw/FIX-J.jsonl             19424a3c1a10042bbb4ac25f273a12ce199ff8ab0c307af8a30433851083881f
B/pred/FIX-J.jsonl                 8cb0e809d23c7f0f74e521c7bc4d3245d1ff3036b3487623ef20d6720bd38302
B/pred/seal.json                   11b1d5c0dc03ab4c1455f4284be9b1abeb3fc912ec1ce3a18fca46c7e236adc8
L/locks/endpoints.json             2186d859c816714f7518e722a576db209a5fe06b95c9772cea4f3d2462695d9b
H/locks/protocol.json              90f960b490163d133b98f6dba5ad0c9789f7ec843379a8a4ce0894738a79cb7b
G/pred/seal.json                   d3ae7c2dca15a6e4d4a6448659270e71e99d0d3e78c68156f33bddd50cf2ffe7
G/pred/raw/FIX-J+DINGO.jsonl       1eb9a0abbc3f777d6aa07ac6f4451017d06a811ffb1e0c148e8901b606754485
G/trace/rounds.jsonl               22ecd65dabe9fd8e06dabc5272312621a4fc95d271b4af859153edc6e2243066
FIX adapter_model.safetensors      ca9ba3692a67067714b1fa6f4bb00196ebc8a1e05b7ead865ea923093732aa5b
FIX mounted tensor digest          b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57
~~~

文件按原始字节算，最后一行用 ab_b13.train.state_digest。迭代 H/locks/parent.json 的 locked、L/freeze.json 引用锁、H/locks/protocol.json 的 locks 和 G/pred/seal.json 的原始、派生、轨迹、锁摘要，校验 B13 seal 两臂和 57 份 H/locks/raw.json.requests。对照 L/env/model_fingerprints.json 中 iLLaDA 对应的模型文件、tokenizer、远程建模代码，按旧锁的文件集合和算法实际重算。核查 L/locks/endpoints.json.endpoints.FIX.adapter_dir、ADAPTER_OK.json、summary、provenance、174 步、reload 和 adapter 各文件。参考 fixv3_dingo/lock.py 的 check_cross，不调用包含旧 HEAD 限制或提前评分的旧 preflight。

### 1.2　不可调配置

~~~yaml
run_id: fixv3_tail19_01
base_commit: e778420af666c182a2fe2f3a76cbc67f741dcf93
parent_run_id: b13-20261227-e4f76220
model: /data/lxy/agent_memory/models/iLLaDA-8B-Instruct
endpoint: FIX
task: T2
view: H
plan: P_STAR
assumption: S_ASSUMED
seed: 42
arms: [J0, T1]
decode: {mode: joint, steps: 64, width: 96, batch_size: 1, context: 8192, mask: 5, eos: 2, cfg_scale: 0, temperature: 0}
edit: {slot: 0, offset: 95, old_id: 220, new_id: 2, when: after_commit, times: 1}
gpu: {max_workers: 2, shared: true, poll_seconds: 30, resource_retry: 1}
decision: {high: 5, low: 1, min_readable_pairs: 12, body_low: 3}
train: false
review: false
serial: false
~~~

拒绝未知键、缺键、类型不符和数值改动。统一 1-based seq、轮次 t，0-based 绝对画布位置、槽号、偏移、首 EOS 索引。文本 UTF-8 LF。新 JSON 文件和 JSONL 每行用 json.dumps(sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False) 加一个 LF。旧文件按旧编码。画布哈希统一用 gmem.ab.panel.digest(list[int])，不得混用带换行的文件哈希。

## 2　C 阶段　CPU 增量勘误

进程 CUDA_VISIBLE_DEVICES 为空，不加载模型。只审计已封存的历史轮次，独立模块从 B、G 的原始预测和输入重建数据，不以历史 eval 表作为计算输入。离线加载两套原 tokenizer 复核首 EOS 前文本。本次只复算无参考主指标，不重算参考交集与 Dice。gold 只在历史文件校验中以字节流散列，禁止解析或向 panel、预检、调度、worker 传递。不得调用会提前读取 gold 的原入口。

1. **结构表。** 用 ab_b13/infer.py 的 decode_slot 和 experiment/h_explore_eval_generate.py 的 parse_json_text、parse_item(value_label_time_scope)、apply_plan 复核原文。每槽单次解析，三个字段为非空字符串 value、label 和字符串或 null 的 scope，严格再要求前两项 strip 非空、有 EOS、无 MASK。legacy 按完整原解析与计划应用成功，严格组要求全部槽严格且计划应用成功。CLOSE 只在 J 原解析失败且末尾追加两个字符 `"]` 后可解析时使用追加文本。CLOSE_REGEX 在此基础上另要求 re.fullmatch(V/schema_regex.json 的 value_label_time_scope, used)。每臂独立生成 119 条槽记录，绝不 fallback。9 个空 scope 被 regex 拒绝，CLOSE_REGEX 的 item_ok 从误报的 98 更正为 89。按实际 seq 和 slot 追踪，禁止用扁平索引整除 2。
2. **主指标。** 仅严格组取 values，归一化 N(x) 为 NFKC → casefold → split 后单空格 join。含至少一个 isalnum 字符才入集合 V，K 是 O 中未被 plan.drop 删除的归一化旧 value 集。U=|V−K|，F 为严格且 U=n。clean 先删除 user、user is、user has，再算 U_clean/F_clean。不严格组各得 0。按下表各列顺序对账，legacy 独立算，不从 strict 复制。

|方法|item_ok|legacy|严格 S|严格组内槽|ΣV|ΣU|ΣF|ΣU_clean|ΣF_clean|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|FIX-J|30|7|7|14|13|13|6|13|6|
|CLOSE|98|44|44|92|89|85|37|85|37|
|CLOSE_REGEX|89|39|39|81|78|75|33|75|33|
|FIX-J+DINGO|119|57|48|102|98|96|42|96|42|
|AR|119|57|57|119|117|115|53|115|53|

3. **重抽与决定。** 独立重算 DINGO 减 CLOSE、FIX-J、AR 的 strict、U、F、U_clean、F_clean。按输入顺序 np.random.Generator(np.random.PCG64(2701)).integers(0,57,size=(10000,57))，所有比较共享同一矩阵。U 系列为抽中分子之和除以抽中 n 之和，其他为组均值。每次先配对相减，再取 linear 分位 .025/.975。与 G/eval/bootstrap.json 的 15 项点估计、区间及 crosses_zero 对账，绝对误差 ≤1e-12。用原 compare.decide 的条件独立复算。F_clean 对 CLOSE 差 5/57，区间 [−1/57,11/57]，结论不升级。
4. **轨迹。** 按 G/requests/001.json 至 057.json 的 rounds 重组旧 trace，逐轮核对 x→y→z、自由位 rank 排序、提交、改写前值、MASK 集、EOS 和最终 IDs。119×96 位置、3,648 轮、7,296 前向记录、11,424 次首次揭示、434 次改写、375 个不同 (seq,p)。以每槽最终首 EOS 的 0-based c 分桶，o<c、o=c、o>c 分别 409、5、20，旧 report.py 把边界并入正文报 414。无 EOS 则 c=96，边界桶为零。E17 采用 compare.E17_TEXTS，分别列出 17 可解析、11 空白 value、2 个短语、4 单槽严格、2 严格组内槽。不要报 17 条事实恢复。
5. **归档时点。** 校验 H/delivery/FIXV3_DINGO_Review_01.zip 的 SHA256 为 daa7ff4625831de9622b5860457c4bdd116b7bef67d1fde18d244a0314d71d36，按路径无解压遍历 ZIP，对 manifest.sha256 的 427 项逐一比内容。对 BASE 预期 425 项匹配，差异只能是 H/commands.jsonl 去掉最后的 deliver 行、H/status.json 的 completed 去末项 deliver、stage 还原 final、execution 还原 RUNNING。只在内存还原，按旧 util.write_json 格式 indent=1、sort_keys、ensure_ascii=False、末尾 LF 重算。二者必须精确匹配清单。核对两次全量对应请求的 rounds、槽 token IDs 一致（旧版在 G/superseded/freeze_c9c426fa/requests）。
6. **流程偏离。** 记录旧 __main__.cmd_preflight → lock.baseline 在 seal 前解析 gold、旧 verify final 对部分指标只验存在、guard 合并读写权限、缺少显式种子/inference_mode 及旧测试覆盖不足。引用源码和日志，分开陈述未发现生成 worker 读答案与无法证明绝对隔离。旧测试 XML 16 通过只记历史结果。按 H/meter/ledger.jsonl 配对 REQUEST/RELEASE，检查未闭合会话与已记录数，不补造释放时间，按 runtime.meter_summary 以首末已知事件定区间、同卡并集求和及全卡并集报告 15,889.638 卡秒与 7,945.749 去重秒并标 incomplete，另列最终 w-9fe5e50a 两卡 8,672.845/4,336.488 秒，允许显示舍入 ±0.002 秒。
7. **只读训练附表。** 从 R/experiment_artifacts/ab_maskfix_12/audit/masks.jsonl 与 B/train/{FIX,AR}/exposures.jsonl 以 epoch、order_in_epoch、row_index、uid、mode 唯一关联，FIX 已含 FIX4 前缀，不再拼接。校验 2,778 对、共享 row weight、step、real_n，FIX 的 n_active 与审计一致。复算附录 A 的曝光计数与来源数。此步骤禁止读取 S 结果。

输出 O/cpu/{ERRATA.md,checks.json,metrics.json,bootstrap.json,archive_diff.json,exposure_counts.json}、D/cpu/{slots.jsonl,groups.jsonl,edits.jsonl}。每项 old、recomputed、expected、evidence_path、pass、impact，逐行表带方法与来源键。已列偏差符合预期即通过，仍标记历史不合规。新增未解释差异 HOLD_CPU，禁止以手填常数放行。CPU 表内 old 指原件中能直接定位的数字，无旧字段写 null 和来源说明，不能伪造历史对照。

## 3　锁定面板与泄漏边界

P/configs/ab/tail19.csv 必须逐字复制下表（含表头及末尾单个 LF、无 BOM），SHA256 为 efdea017ab0648add173e5253f7d46ce5a165926a442d4c0d9b99f27d13abc50。程序仍须从全部 57 组独立筛得相同结果，不能直接信表。以 inputs.jsonl 行号 seq 映射唯一 request_id，按 ID 关联 J、DINGO；核验 seq、plan、初始摘要和 slot_positions 一致。

~~~csv
seq,request_id,p,t_star,j_cut0,t_second
2,1c6d4d134812c6eabc675ff79fc1c90e,2980,5,2,52
3,2992fcc85137fb417cf6baef5558019a,2459,5,3,53
4,1d8e1abf913e6c22835624d437c6418e,3639,3,19,52
12,3570b052a014da1e9b6b854adc4bf42b,5149,3,30,45
13,521c6483190c2cacdce02e0a8b96e5a4,1889,3,26,51
16,329df1a2d75c5f7e4377d7f799aec53f,4399,4,32,54
17,e04364d3bef9908baa318bd3edd4f762,2460,5,1,58
19,0edec4ce47fe67b9e3e3caf66b66641f,2907,4,29,46
20,4b324ad3d570e3e7060f778f6160e2a6,4191,4,31,52
21,bfe3e344b18ad1d1ebdc2594419a6b28,5648,3,31,43
25,ec15d06b78456c99fd74f60bd068c891,5664,3,29,46
28,fb125dd90bec472791d506a2b470f739,3964,4,29,46
41,2727632a68b6269ed9ae7a33e028c090,1970,3,23,47
42,2a5e35db7f77dfdb2414dff12329777f,3250,4,23,52
43,90bb1273205d39f031baf1c2c4c4a5c1,2540,2,17,48
45,3c0259655c498a797581af3a40d91652,2342,4,15,56
46,b1abdb6f375952e264c6f2b0d4f432f3,3789,5,24,51
50,45a7840f3f9ecf0765d9c7bf2eabf613,2847,4,29,43
53,b267b0b0b4371e903062f8497c1cb64f,1943,3,3,63
~~~

**唯一筛选谓词**　p=slot_positions[0][1]（闭区间末端），t_star 是 DINGO 首个 edits 非空的轮次。仅当该轮完整 edits 恰等于 [[p,220,2]] 才入选，无改写则不入选。不得以正文长度、结果质量、下一轮是否分叉、参考内容或新结果筛选。以下是强断言，任一不符 HOLD_PANEL，绝不删换来源。

- 恰好 19 组 38 槽，n=2，p=start0+95。t_star=2/3/4/5 分别 1/7/7/4 组。J 的第一槽最终首 EOS 索引 j_cut0<95。该轮 p 仍为自由位且双方 commits 均含 [p,220]，截至该轮有序 commits 全相同。
- t_second 为其后首次出现非空 edits 的轮次（全槽合计），本批范围 43–63，合计 958。t_star+1 的提交**位置集合**两历史臂 19/19 不同，其中第二槽位置集合不同 5/19，不能写成全部第二槽均即时改变。
- 将全部 57 组的首改写、命中布尔值与原因保存 D/panel/all57.jsonl，并输出 D/panel/selected.csv 与上表字节相等。调度生成最小票据，仅含 run_id、freeze_sha256、attempt、uuid、输出目录和按序的 [seq,request_id,p,t_star]。不传 t_second、j_cut0、历史预测/轨迹、评分、参考或对照标签。无需人工选样。

**隔离**　C 和面板构造完成后退出进程。单独 ready 检查和 worker 不得导入旧 CLI、baseline、评分模块或读取历史预测。CPU ready 可校验脱敏锁与盲输入，原始参考内容始终禁入。禁止在 ready 调用全量父校验；仅由独立审计命令与 final 核对父快照。调度父进程可在子进程退出后调用独立校验进程读历史 J 和 DINGO。worker 不接受父进程传回任何预测信息。

## 4　T 阶段　复现对照与单点注入

### 4.1　复用代码，禁止改旧包

|路径（相对于 P/src/gmem）|使用方式|
|---|---|
|ab_b13/freeze.py、experiment/h_explore_eval_generate.py|pseudo_source(record)、_dlm_fill_ids(backend,source,record["plan"],2)、_choose 原函数|
|ab_b13/infer.py|dlm_generate 作为 J0 规范，CPU decode_slot、回放参考。不得用最终 out[p] 回填 T1 的历史 commits|
|models/sampler_v3.py|schedule(2,96,64,"joint")、run_infill 为无编辑金标准。新包两个臂共用一个加日志循环|
|fixv3_dingo/decode.py|仅参考 x/y/z 和 rank 字段，不实例化 RealOps、不建图、不调用第二前向或投影|
|fixv3_dingo/worker.py、ab_b13/train.py|沿用终点加载、eval、state_digest。不得调用训练入口|
|fixv3_dingo/compare.py|仅 CPU 解析与指标定义参考，不调用原硬编码 57/119 的汇总处理新面板|

使用 B/infer/inputs.jsonl 原始 O+H₀+N₀ 及固定 plan（P★）。输入不得重写、裁剪、换模板、删 N₀、改 drop 或槽顺序。盲记录按行读，禁止从其他表还原文本。与原函数一致的 chat 模板后为 `PLAN\n`、plan_json、依次 `\nSLOT 0\n` 和 `\nSLOT 1\n` 各接 96 个 MASK。只调用原函数构建，不手拼。固定区域不变，长度 ≤8192，两个槽互不相交。

环境首选 V/.venv/bin/python，其次 P/.venv/bin/python，保持解释器入口不解引用 venv 链接。Python 3.11.18、torch 2.6.0+cu124、transformers 4.57.0、peft 0.17.1，实际记录 numpy、tokenizers、CUDA、驱动、GPU UUID、attention 实现和 dtype。沿用 models.adapters.Backend("illada",model,"cuda:0").load() 及其默认精度和内核，model.config.use_cache=False，PeftModel.from_pretrained(base,adapter,is_trainable=False)，model.eval()，挂回 backend.model。确认启用且未 merge、有效 active adapter、448 个张量，用 get_peft_model_state_dict(model).items() 在挂载和退出时重验。不要量化、编译新模型、更换注意力后端、用 CPU 降级或添加 padding。离线运行。两臂开始前各重置 random、numpy、torch、CUDA seed=42，torch.inference_mode()，不为此切换后端算法。验证 token IDs 5/2。每个来源同卡同进程同权重，先 J0 再 T1，独立初始画布，禁复用 KV、logits 或共享前缀计算。

### 4.2　唯一实现定义

~~~python
# t 从 1 起，slots[j] 是绝对位置列表。强校验在生产中显式抛错。
x = ids.copy()
banned = set(backend.tokenizer.all_special_ids or []) | {5}
for t in range(1, 65):
    free = [p for s in slots for p in s if x[p] == 5]
    assert len(free) == 192 - 3*(t-1)
    logits = backend.aligned_logits(torch.tensor(x, dtype=torch.long, device=backend.device))
    assert logits.ndim == 2 and logits.shape[0] == len(x)
    assert torch.isfinite(logits[slots[0]+slots[1]].float()).all().item()
    ranked = [(*_choose(logits[q], banned, 2), q) for q in free]
    ranked.sort(key=lambda a: (a[0], a[2]))  # entropy, absolute position
    del logits
    k = (len(free)+(65-t)-1)//(65-t)
    assert k == 3
    commits = [[q,v] for h,v,q in ranked[:k]]
    y = x.copy()
    for q,v in commits:
        assert y[q] == 5 and (v == 2 or v not in banned)
        y[q] = v
    z, edits = y.copy(), []
    if t == t_star:
        assert p == slots[0][95] and x[p] == 5 and [p,220] in commits
        if arm == "T1":
            z[p] = 2
            edits = [[p,220,2]]
    record_round(x, y, z, ranked, commits, edits, t)
    x = z
~~~

不要在 t_star 前设置 EOS，不在下一轮前向之后补改，不在最终输出上替换。一次写入后该位自然不再属于 MASK 集，不反复钳制、重掩、冻结其他位或提前停止。EOS 后的所有剩余自由位照常参与。首 EOS 只用于最终解码和诊断。即使 T1 最终首 EOS 到达 95 也必须保留并标注 boundary_exposed=true（定义为 T1 槽 0 首 EOS=95）。没有其他变动。每臂 1,216 次前向、4,221,952 个输入位置，正式合计 2,432 次、8,443,904 个位置，7,296 个首次揭示、19 次人工写入。失败尝试另计。

### 4.3　输出契约

由 worker 在 W/attempts/<attempt>/out/ 先生成，父进程在退出完整性核验后把终态与已过滤凭据的日志分别收录到 D/requests 和 O/runtime/<attempt>/。缓存、临时路径与失败的部分输出留在 W，失败清单记录其摘要与原因。每对生成一个 D/requests/NNN.json（NNN 是原 seq 三位补零）。顶层 schema_version=1、run_id、freeze_sha256、seq、request_id、attempt、worker_uuid、checkpoint_sha256、adapter_tensors_digest、input_sha256、request_input_digest、plan、length、slot_positions（闭区间）、p、t_star、arms。arms 为键 J0、T1 的对象，各包含 forwards、input_positions、seconds、peak_allocated_bytes、final_canvas_sha256、slots、rounds。沿用 B13 request_digest(record) 定义，即 ab_b13.freeze.request_digest(record)，取 O/H/N/plan 的 csha。每槽 index、token_ids[96]、eos_index（无则 null）、text。文本用 B13 decode_slot，首 EOS 前 tokenizer.decode(...,skip_special_tokens=True)，无 EOS 解满槽。不 strip、不修复。

rounds[64] 各行 t、active=[0,1]、left=65−t、free_before、k、forward_index=t、finite、x_sha256、y_sha256、z_sha256、eos_x/y/z（各为两个索引或 null）、rank=[[绝对位置,候选ID,entropy.hex()],…]、commits、edits。rank 全自由位，记录原顺序。先记录 commits 中的 220，再另记 edits 的 2。记录 118,560 条 rank/臂（19×3×64×65/2）。不得只存热图、截断 rank 或用最终 token 重写轨迹。原始工件不保存全量 logits。worker 只记录自身盲输出。将冻结协议摘要通过票据传入，配置常数随已冻结的代码传递，不读取含答案的表。

在独立 attempt 目录临时写、fsync 并原子发布，worker 退出并核对退出挂载摘要后由父进程独占发布到 D/requests。每来源整对原子成功。重复执行只核验同锁已完成记录，不覆盖或选优。D/pred/raw/{J0,T1}.jsonl 各 19 行按 seq 升序，从对应请求除 rounds 外扁平展开，保留逐请求文件 SHA256 和 rounds 的新规范 JSON 摘要。D/pred/seal.json 写原始两臂文件、19 个请求、freeze、panel、终点、运行清单的摘要与计数。必须先锁定 raw 再做内容比较。

### 4.4　调度、安全与错误

- 父进程无 CUDA，按外部原有可见卡集合选允许的 A100 80GB，按可用显存降序、UUID 升序，最多两卡。首批每卡一对（#02、#03，单卡只跑 #02），CPU 验完 §5 的因果路径与回放再发其余。首批计入正式结果，不重跑。之后按未完成 seq 排序后轮转分配，可常驻进程串行多对。每 worker 仅见自身 UUID，校验逻辑 cuda:0 及真实 UUID。允许他人共享，记录负载，禁止因非空卡停止、清理或终止他人进程。
- 无 GPU 时间上限。允许卡有资源就用，不设占用率门禁。实际 OOM/设备掉线时释放自己进程，保留失败证据，已通过完整退出校验的对不重做。未完成对更换可用卡或等 30 秒后整对重试一次。仍失败 WAIT_RESOURCE，可恢复，不删样本、不调精度。无授权可用设备也返回 WAIT_RESOURCE。非资源错误立即停派，已有进程安全收尾。若已有完整输出但退出验证失败，隔离并 HOLD_IMPL，不以重跑绕过。
- 按 session_id 在 O/meter/ledger.jsonl 记录 REQUEST、每 30 秒 HEARTBEAT、finally 中 RELEASE，单调纳秒与 UTC。每卡区间并集求和为 gpu_wall_seconds，全卡区间并集为 gpu_elapsed_seconds，失败也计，未闭合标 incomplete。每臂同步后单独计时和 reset_peak_memory_stats，进程报告用各请求实测最大值并正确命名，不串入其他阶段。
- worker 在导入项目模型前安装独立 Python 审计 hook，realpath 后按路径边界及真实读写 flags 核对，禁止符号链接逃逸。受控区为 experiment_artifacts、runs、audits、W、项目数据与配置目录。仅允许读本票据、B/infer/inputs.jsonl、FIX adapter、终点锁、基座、源码、运行库和本进程独占缓存。写仅限本 attempt 的临时输出及独占缓存，写权限不推导出读权限。排除旧实验文件的目录遍历，精确放行 V/.venv 解释器依赖。禁止网络、额外推理子进程和远程跟踪，仅放行必要的本地编译工具并记日志。不得向 worker 传含全量历史摘要表的配置或命令行。保存 opened、denied、编译子进程、stdout/stderr 和退出码；报告说明 hook 的覆盖边界。拒绝访问立即 HOLD_GUARD。

## 5　V 阶段　先证明单变量成立

CPU 独立 replay.py 不导入新 engine/worker。用同一锁定 tokenizer 与原 _dlm_fill_ids 从盲输入重建全部 ids，并从原始 trace 重算。父进程先对首批执行相同校验（只按已派发 seq 子集计算期望计数，19 组总数及 5 组分叉等面板合计只在 verify raw 强制要求），全部完成后再统一核对。比较顺序如下。

1. 每轮校验 x 摘要、自由位集合无重无漏、rank 中候选 ID 合法与 finite、float.fromhex 熵有限非负（允许 −1e−6 舍入下限）、排序、前 3 commits、改写前值、y/z 和 EOS、z→下一 x、固定区、终态无 MASK、逐槽 IDs、解码文本、摘要、19×2 唯一键和前向计数。没有全 logits，不声称从概率独立验证了 argmax。
2. J0 与 B/pred/raw/FIX-J.jsonl 在 64 轮 active、有序 commits、槽区间、初始摘要、最终所有 token、解码文本完全一致。不能只看 JSON 或主体文字相同。验证双方 J0/T1 在 t_star 之前的全部状态及至该轮 y 的 rank（同进程含熵）、commits、x/y 一致，编辑后 Hamming 距离刚好 1，唯一差异 p:220→2。T1 余下 0 edits，J0 全程 0 edits。其他位置之后因自然去噪变化不计为外部编辑。
3. **第二条独立正控。** DINGO 历史在 t_second 前只有这一处投影编辑。逐来源要求 T1 与 DINGO 在 1…t_second 的 x、y 摘要及有序 commits 一致，在 1…t_second−1 的 z 一致。t_second 本轮 T1.z=T1.y，DINGO.z≠DINGO.y，二者差位严格等于当轮历史 edits。跨运行不以熵末位作硬门，另报同位置候选和熵差。19 组合计 958 个 x/y、939 个此前 z。**禁止**复制历史轨迹来强行满足正控。此后不要求与 DINGO 继续一致。
4. t_star+1 复现 §3 的集合变化。发现对照不复现、DINGO 前缀异常或轨迹损坏，分别 HOLD_PARITY、HOLD_PREFIX、HOLD_REPLAY，保存首个 seq/t/position、预期与实测和运行环境，禁止计算方向结论或改用历史 J 替代失败的现场对照。绝不因语义差、正文不变或出现空值而重跑。
5. 保存 O/verify/{pilot,replay,parity,prefix}.json，每来源布尔、轮数、首差、摘要；独立进程验完终态后 seal，seal 后 compare 禁止调用任何模型。脚本最终 verify 从封存件重算下节全部派生，按键逐项比对，不接受仅存在性检查。

## 6　评价与机械判定

以同一 seq 的 T1 对 J0 为唯一干预比较。历史 J 用于复现校验，DGO 指历史 FIX-J+DINGO，只作轨迹和结果参照。全部 19 组进入所有按来源的分母。不要把 38 槽视为独立样本。无显著性检验、无门槛寻优。

### 6.1　逐轮与终态

- 对 t>t_star，记录两臂有序提交列表、位置集合 P、共同位置 ID 不同数、每槽位置对称差、每槽本轮提交数。分别给首个仅顺序差、首个集合差、首个共同位置 ID 差、首个槽 1 集合差的轮次，未出现为 null。仅顺序差定义为列表不同但排序后的 (p,id) 多重集相同；不可把 slot 0 配额变化当作 slot 1 内容变化。每轮记录 z 的差位数（排除 p），分 MASK/已写 和两侧均已写但值不同。报告每槽轨迹曾分叉但最终原文相同的组数。
- 终态按槽独立找 EOS，记 cut 或 null。body_ids 为首 EOS 前序列，无 EOS 取全部。逐槽报告全文 raw_text、N(text)、body_ids 是否相同、首 EOS 位移（任一缺失为 null）、0…95 全槽 Hamming（槽 0 排除 p），以及双方有效正文交集 [0,min(cJ,cT)) 的 Hamming。c 无 EOS 取 96。正文变化主记录为**首 EOS 前实际解码字符串不相同**，另报归一化差异、token 差异。截断长度变化不要漏掉。若 p 成为可见边界，单独列出，不能解释为始终不可见。
- 结构按 §2 原解析，无修补。各臂给出 item_ok/38、严格组/19、U_clean/38、F_clean/19、空白、无 EOS、相同值重复与原样保留旧值。另列 label 与 scope 字段变化，均仅在双方 item_ok 时比较，scope 的 null、空串和缺字段分开。不能将这些差异当成事实变化。

### 6.2　主读数与防误判

J 有大量不完整 JSON，必须在**两臂完全相同**的规则下独立观察 value。使用 fixv3_dingo.compare.first_string 语义，原文必须以 `["` 开头，JSONDecoder().raw_decode(text,1) 成功且返回字符串才取得第一个完整字段。无需后两个字段可解析。禁止补引号、正则猜缺失字段、推断被截断内容。N(value) 按 §2。无完整字符串记 MISSING，无字母数字记 EMPTY，命中短语集记 SHORT，其他记 READABLE。READABLE 只表示可比较文字。

对每个槽 j=0,1，分类只取以下一项，汇总必须加到 19。

|分类|规则|
|---|---|
|SAME|两侧 READABLE 且 N(value) 相同|
|CHANGE|两侧 READABLE 且 N(value) 不同|
|LOSS|仅 J0 READABLE|
|GAIN|仅 T1 READABLE|
|UNKNOWN|均非 READABLE，哪怕两边残片相同|

历史 J0 应可读槽 0 为 15、槽 1 为 14，DGO 为 18、15。若不符先查关联与解析。主读数 C1=槽 1 的 CHANGE 数，附分母 19 与可比数 R1=SAME+CHANGE。L1=LOSS+GAIN 单独报告。定义 C0、R0、L0 同理。B0、B1 在本节专指各槽**原始正文变化组数**，与旧训练阶段无关。为避免歧义 JSON 键写 body_changed_0、body_changed_1。所有数量从逐行表求和。另报两槽中任一正文变化、两槽均变化、仅元数据改变（双方两槽均 item_ok、value 归一化均相同且有 label 或 scope 改变）。

**防止把槽交换当成新内容。** 四个 value 均可读时比较两臂各自两项的归一化 Counter（保留重复）。标注 pure_swap 为有序不同而 Counter 相同；报告 C1 中纯交换数，以及 Counter 改变、重复出现/消失、两条不同值保留的组数。否则 Counter 结论为 null。C1 是位置敏感性，纯交换也是槽位变化，不能记作事实得失。按槽给 J0/T1/DGO 三方可读时的 same_all、T1=DGO≠J0、T1=J0≠DGO、J0=DGO≠T1、all_different，非三方可读单列。绝不将路径相似性表述为 DINGO 收益中由尾部造成的百分比。

### 6.3　止损决策，按以下顺序首个命中

以下是本轮冻结的工程分流线。5/19 表示希望看到至少约四分之一来源存在可重复的实质字段文字响应，≤1 为罕见，2–4 留作灰区。R1≥12 要求至少保住原 14 个可读对照中的 12 个。不是统计学显著性、语义正确性或成功率认证。表中任何结论都不授权自动开新实验。

~~~python
if not engineering_pass:
    verdict = "HOLD"                     # 不出研究决定
elif C1 >= 5:
    verdict = "CROSS_SLOT_VALUE_SENSITIVE"
elif L1 >= 5 or C0 >= 5 or L0 >= 5:
    verdict = "LOCAL_OR_READABILITY_SENSITIVE"
elif R0 >= 12 and R1 >= 12 and C0+L0 <= 1 and C1+L1 <= 1 and max(B0,B1) <= 3:
    verdict = "WEAK_VISIBLE_EFFECT"
else:
    verdict = "MIXED_OR_UNRESOLVED"
~~~

- 第一类优先提出 EOS/填充与有效长度控制研究。若扣除 pure_swap 后 C1<5，明确说明强信号依赖槽交换，优先考虑槽位分工，不能声称内容集合频繁变化。
- 第二类只支持本槽或可读性受影响，拆开 LOSS 与 GAIN，报告触发项，不推断跨槽事实干扰。
- 第三类停止将单点尾部效应作为首要解释，下一步只建议单独研究训练配比和表示。弱仅针对这次干预。
- 其他一律报告不确定。若仅正文变化多，定位 JSON、scope、标签或截断；不事后追加阈值。四类均报告把高线改为 4/6 时触发项是否改变，作为透明度附表，不改变判定。禁止因分流结果不理想追加组、重复种子或转向自动语义评审。

产出 D/eval/round_pairs.jsonl（1,216 行，含 t≤t_star）、slot_pairs.jsonl（38 行）、source_pairs.jsonl（19 行）、metrics.json，逐行主键 seq、request_id 加相应 t 或 slot，每一行都带 freeze_sha256。O/CASES.md 按原 seq 排列 19 例，每例两槽原文并排展示 J0、T1、DGO，正确转义换行与管道符，列出可读状态、首 EOS、差异定位、三方关系及交换标记，链接原输入。只允许规则生成，不增加事实正确性标签。O/REPORT.md 给主表、分母与缺失、轨迹图表或计数、异常、资源及局限，另写 O/{decision.json,OPEN_ISSUES.md}。

## 7　执行顺序、测试和状态

下列均为新包须实现的入口。bootstrap 用标准库选择 §4 环境、核验路径、建 W 并写 W/python.path。CPU tests 在选定环境执行，若仅缺 pytest 可由 P/.venv 运行同一批纯 CPU 合成测试，记录差异。冻结前完成实现和更正。禁止把完整运行当调试。外部设备权限未设置与显式空串必须区别对待。

~~~bash
set -euo pipefail
cd /data/lxy/agent_memory/gmem_research
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/src"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export TAIL19_VISIBLE="${CUDA_VISIBLE_DEVICES-__UNSET__}"
export CUDA_VISIBLE_DEVICES=""
W=/data/lxy/agent_memory/.local_runs/fixv3_tail19_01
CFG="$PWD/configs/ab/fixv3_tail19.yaml"
.venv/bin/python -m gmem.fixv3_tail19 --config "$CFG" bootstrap
PY="$(cat "$W/python.path")"
tail19_run() { "$PY" -m gmem.fixv3_tail19 --config "$CFG" "$@"; }
tail19_run audit
tail19_run panel
tail19_run test
# 初次执行，已有同锁代码提交的恢复任务跳过下列三条 Git 命令
git -C .. add -- gmem_research/src/gmem/fixv3_tail19 gmem_research/tests/fixv3_tail19 gmem_research/configs/ab/fixv3_tail19.yaml gmem_research/configs/ab/tail19.csv CURSOR_TASK_FIXV3_CPU_Errata_Tail19_v1.0.md CURSOR_START_FIXV3_Tail19_v1.0.txt
git -C .. diff --cached --name-status   # 逐项确认全为本轮代码、配置、文档新增
git -C .. commit -m "Add isolated FIX-V3 CPU errata and tail19 protocol"
tail19_run freeze
tail19_run verify ready
tail19_run dispatch --phase pilot
tail19_run verify pilot
tail19_run dispatch --phase rest
tail19_run verify raw
tail19_run seal
tail19_run compare
tail19_run report
tail19_run verify final
tail19_run deliver
tail19_run status
~~~

- 每步校验前置工件内容和本步输入摘要。状态只前进，status 纯读。退出 0 成功，10 WAIT_RESOURCE，20 HOLD_*，30 HOLD_GUARD。失败即停，不得吞异常。O/status.json、commands.jsonl、events.jsonl 记录时间、参数、返回码、首错与可恢复点，避免泄露环境凭据。W 单写互斥，不能把自己刚创建的锁当成旧运行。
- freeze 前仅将新包源码、测试、CSV、YAML、文档和提示词提交到本地代码提交。校验 BASE 的所有跟踪文件未变。冻结 O/locks/protocol.json，包含 BASE、代码提交、各文件 SHA256、环境版本、旧锁、面板与 CPU 结果摘要、模型指纹、阈值和决定函数版本。以文件 SHA256 写 O/freeze_sha256.txt。禁止自引用。后续检查内容及 Git 祖先，不要求 HEAD 永远等于代码提交。冻结后不得更改任何算法、阈值或补丁，需变动则 HOLD_DRIFT，保留现场。
- test 等价于 python -m pytest -q -p no:cacheprovider tests/fixv3_tail19 --junitxml=runs/fixv3_tail19_01/tests/cpu.xml（先建目录）。要求无失败、错误、跳过、xfail。以固定合成 logits 对新循环和旧 run_infill 进行完整 64 轮等价检查，覆盖并列熵、特殊 token、强制预选点、干预前后、未来轮不重写、EOS 前后、p=95、缺 EOS、固定区。用 spy 断言前向次数，模拟输入依赖 logits，证明编辑后下一轮实际接收 z。校验真实 57 组筛选及 CSV。负测错位 94/96、错误轮次、未提交、重复编辑、提前改写、伪造最终 commits、hash 和前缀篡改、跨臂文件串用。
- 另测 CLOSE_REGEX 的空 scope、空白值、严格与 legacy 区别、EOS 边界、非法 JSON 仍可抽首字段、转义引号、两边缺失、交换、重复、阈值 1/2/4/5 和 R=11/12、独立重算发现汇总被改、前置缺失拒绝、同锁恢复、异锁拒绝、显式禁用 GPU、双卡分派、资源失败闭合、金标与旧预测禁读、写目录禁读与符号链接。禁止调用会写回旧目录的旧测试。
- ready 验证锁、独立 guard 和最小票据、无旧结果可读、每来源可重建画布。verify raw 完成 §5。report 输出待验 verdict，verify final 独立重算通过后以 O/verify/final.json 绑定 decision、报告、seal、父快照与 pytest 摘要才生效。不通过则以 HOLD 为准。无论失败原因，都不得为过门而替换样本、跳过门禁、续写旧封存或启动其他路线。

## 8　交付与暂停

deliver 先写锁定的封包前状态 PACKAGE_READY，停止对 commands、status、events 的追加，封包过程和 Git 回执只写 W/receipt.json 并在回复中报告。增量包含本轮源码、测试、配置、文档、O、D 的正式输出和全部非敏感尝试日志，不含 W 或 delivery 自身。生成 O/delivery/artifact_inventory.tsv（路径、字节数、SHA256、模式、类别、纳入/排除理由）、manifest.sha256（全部纳入文件及 inventory）、FIXV3_Tail19_Review_01.zip（清单所列加 manifest 自身）、同名 .zip.sha256。验证 ZIP 路径无重无逃逸、无额外成员、每项摘要一致。清单与 ZIP/旁置摘要不自包含。最终命令失败不许报告成功。

快进推送到原 GitHub 的 h-explore-s-assumed-v1。仅使用已配置且指向 moilxyyyyy/AM 的 GitHub remote 与授权身份，不推 Gitee、不改配置、不 force。fetch 后逐项核验远端完整 SHA、相对 BASE 只有新增、每个模式、blob、字节数和 SHA256，包含四个交付文件，验证 manifest 对远端仍完全一致。禁止把凭证、权重或运行缓存打入任一提交。若推送或远端验证失败，保留本地提交及复审包，明确 HOLD_GIT，不重跑推理。

结束回复逐项给出分支、完整提交和冻结 SHA、CPU 勘误旧/新值、训练曝光附表、面板 19/38、J0 与历史一致率、958/939 前缀对账、19 次注入、前向/位置计数、两槽五分类、C1/R1/L1、纯交换、正文改变、阈值分流、逐例表、资源/失败、旧状态与父快照、测试 XML、清单与 ZIP 摘要、GitHub 链接及未完成项。成功后只报 TAIL19_COMPLETE_WAIT_INDEPENDENT_REVIEW，保留 REPORT_ONLY。不得接着启动任何评审、训练或推理。

## 附录 A　训练配比观察，只复算，不做消融

历史混合训练每臂 FULL 927、PLAN 927、FILL 924，三轮。按 B13 train.run_steps 的 weight/real_n 求各任务在逐步平均损失中的累计系数，预期约 58.067、58.094、57.839，三项和 174。系数不等于梯度贡献。FIX 的 FILL 中 serial 235，非 serial 689。非 serial 且 realized_full 为真 178 次，按 n_slots=1/2/3 为 12/160/6，覆盖 145 个不同 uid，308 个训练 FILL 来源有 163 个没有这种曝光。双槽 160 次覆盖 133 个 uid。另有 serial 且 current_slot=0 且 realized_full 的 32 次，输入可能同样全 MASK，但只监督当前槽，不混入 178。forced_full 仅是回退标志。核对实际 n_active 与对应可写位置数。输出按槽数、serial、realized_full、epoch 分层计数，不扩展数据、重审 S 或更改权重。

这些记录只支持“直接联合全遮监督稀疏”这一描述。没有反事实训练臂，不能断言 FULL/PLAN 导致负迁移或 AR 天生更稳。后续若另获授权，优先固定三字段表示比较原混合和 FILL-only，分开匹配 FILL 曝光与优化步数两种目的。Value-only 是另一因素，不在本轮执行。
