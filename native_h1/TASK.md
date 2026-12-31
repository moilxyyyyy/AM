# NATIVE_H_INTACT_01｜单卡训练及两臂变长生成冻结任务书

仅在用户亲自转交本版短启动词后执行。范围是一份全新 iLLaDA-8B-Instruct LoRA 及配对开发生成，完成后停在 WAIT_INDEPENDENT_REVIEW。顾问负责后续独立审计及判读。禁止追加模型调用、选优重采、外部评审、上传权重或改变金标。不得修改 main、准备分支、旧研究或审计，不强推、不清卡、不删旧记录。所有路径取绝对路径，隔离新工作树，唯一结果分支 research/native-h-intact-01。

## 1 版本及证据

REF 及 TASK_SHA 见用户转交词。REF 单父 [阶段 0B](https://github.com/moilxyyyyy/AM/commit/b9b184592c96140bdf25a28bb28a53578c5c9f88)。按该版本的 [计划](../native_h0b/steps.csv)、[评价](../native_h0b/EVALUATION.md)、[逐行判词](../native_h0b/judgments.tsv) 和 [阶段 0 实测](../experiment_artifacts/native_h0/lengths.jsonl)。0B 清单 2f3820916d6c894097e9a29b081c1bbcc5fb35272a2140d403cff5efeb7073da。训练与开发分离，S_assumed，单种子，开发探索。只读既有模型和本机环境。

必要工程适配仅限路径、环境、启动、网络、日志、等价交付。只能在新工作树内 native_h1 下另交最小补丁，保留 REF、实际 DOC、首错和差异。TASK.md、科学逻辑和数字不得改，等价性不明则停。禁止安装来源不明的包、访问外部模型服务、运行上游仓库安装脚本。官方唯一外部依赖为一份锁定的 Python 推理源文件。只使用本机通过历史指纹的基础模型，隔离本地动态模块缓存。

## 2 训练条件

- 复用 [历史项目配置](../gmem_research/configs/ab/mixval.yaml) 的适配规模及优化器量级。原始 Instruct BF16、全部冻结，PEFT FP32 LoRA，32 层 q/k/v/o_proj 及 gate/up/down_proj，r=16、alpha=32、dropout=0.05、bias=none、非 rsLoRA，默认初始化 B 为零。448 个可训练张量，41,943,040 参数。没有已训练适配器热启动。SDPA 双向，非重入梯度检查点，禁用缓存，不传 labels。随机种子 42。
- 仅 T2 FULL。309 训练与 57 开发均按阶段 0 入口重建并逐条匹配所有摘要，开发只取提示，不使用回答、计划或实际目标长度参与生成。每微批一条，无填充、无拼接，位置从 0 重置，提示加独立编码正文再加单 EOS 2。第 e 轮（0 起）Random(42+e) 洗牌，独立 Random(2000042+e) 按样本连续抽 q=0.001+0.999u 及全序列逐位均匀数，小于 q 替换为 5，空抽不补。无权重调整、无截断。必须复现 0B 的布局与噪声联合摘要 e02ecf740e8d57d03be98b2abe5e5b57855766cfcfd044ae620996c72e660617。
- 逻辑批分界严格照表。步内 12–20 条，58,959–67,877 有效词元。每微批同位 FP32 掩码 CE 求和除以 q 与本逻辑批有效词元总数，逐微批累积，不再除累积次数。每次最多取 128 个被遮位置计算 FP32 CE 及其对 logits 的导数，回填后每条只向模型反传一次。全遮、未遮、角色和 EOS 均按相同规则。尾批保留。
- 单卡 AdamW，betas=(0.9,0.999)，eps=1e-8，weight_decay=0.01，全步梯度范数裁剪 1.0。步 t 从 1 到 228，前 12 步线性升至 5e-5，此后乘 0.5×(1+cos(π×(t−12)/217))，按小数点后 15 位舍入。保留前期约 5% 预热，余弦零点设在预算外第 229 步，最后一步学习率为正。每步一次清梯度、一次裁剪和一次更新。
- 只评第 228 步。第 1 步及每轮末留私有适配器快照，验冻结基座摘要、可训练张量和回读；不可据训练损失或开发表现选检查点。不保存优化器用于自动恢复。重新加载原始模型单独生成 BASE，再从全新同指纹模型装载第 228 步适配器，核对全部张量后生成 INTACT。两者 eval，无合并或历史适配器。

## 3 推理、评价和算力边界

直接调用 [官方 var_generate](https://github.com/ML-GSAI/LLaDA/blob/9182493720ed723ef8031210d85959364e51cbe0/generate.py)，对照 [评测代码](https://github.com/ML-GSAI/LLaDA/blob/9182493720ed723ef8031210d85959364e51cbe0/eval_illada.py) 和 [参数示例](https://github.com/ML-GSAI/LLaDA/blob/9182493720ed723ef8031210d85959364e51cbe0/eval_illada.sh)。两个臂按原 57 行顺序各一次，一条一进程内请求，无 PAD、额外 BOS、真值提示或未来块。gen_length=640，block_length=32，steps=32 **每块**，temperature=0，cfg_scale=0，low_confidence，mask_id=5。只用模板 EOS 作为 stop_tokens。无 EOS 抑制、无思维结束增强，不额外删思维段。JSON 任务没有思维结束要求，因此不套用上游部分推理基准的 100 增强。640 是本项目预留。INTACT 和 LoRA 也是项目适配，不能标作官方完整复刻。

保留官方块末检测与解码后第一次 EOS 文本截断，skip_special_tokens=False。私有保留原始返回及完整生成词元，公开保留 EOS 前原样文本，严禁整理、裁 JSON、洗残余 MASK 或重试。达到上限未出现 EOS 标 capped，正文残留 MASK 标 residual；严格保留结果并按 0B 处理截断和无效项。全量均须绑定。唯一主效应为 INTACT 减 BASE 的 57 组来源等权可安全写回新增覆盖。沿用 104/88/53、9 项共同解释敏感性和原 119/102/45。执行者不评分、不报告分臂效果。

| 阶段 | 预算与停止 |
|---|---|
| 训练 | 1 张已分配 A100 80GB，12 轮，3708 次顶层模型调用和对应反传，228 步，14,476,584 有效词元，至多 6 小时 |
| 生成 | 同卡，114 请求，每条 1–20 块，32–640 次顶层调用。两臂合计至多 72,960 次，301,603,840 输入词元位置，至多 16 小时 |
| 汇总 | 顶层前向最多 76,668。训练中梯度检查点的内部重算、反传和模型载入计时，不计作额外顶层前向。两段不借时，合计上限 22 卡时，非实测或耗尽目标 |

计时从训练模型装载前开始，到释放训练模型后分段，含相应读盘、日志及快照。每个顶层调用开始前与步或请求结束检查，达到时限不再发起调用，正在执行的操作可能造成少量超时。环境核查、CPU 夹具与交付不计模型预算。所有首批均计入。不得额外跑探针或以吞吐为由分卡。

- 第一步 16 条、65,631 位，核实更新非零、冻结摘要、实际 loss、裁剪前范数及显存。最长训练条目第 176 行首次在第 14 步，长度 7613，另记峰值。上述为同一次运行的自动检查点，不得再跑。每轮末复核。每次生成先核对原始提示摘要，再记逐次 started。
- 版本、指纹、切分、同位监督、层或参数数量、非有限值、整步零信号、冻结权重变化、读回、参数和计数冲突，立即 HOLD。共享 OOM、异常退出、预算到限也停，保留首错与实际消耗。不得改长度、精度、LoRA、采样、种子或跳过来源。低质量、空答案和未终止本身是研究结果，不选样停机。
- 已分配卡中选空闲显存最多且有正余量的一张，无固定余量要求，不抢卡、不清他人缓存。先查同任务进程、工作树、started、锁、日志与远端。只有确证零次真实前向才可排障后换全新私有目录再次启动；一旦有 started 或不确定，禁止重复、回滚或自动接续。若已完成仅修交付。不要为了恢复缺失文件重跑训练。

## 4 现场执行

在已有本地仓库用 Bash 与持久会话。确认 REMOTE 的拉取和推送地址均为 moilxyyyyy/AM 且只有一个推送地址，结果分支尚不存在。检查磁盘留足模型加载缓存、13 份私有适配器与日志。建议既有 gmem_research/.venv，Python 3.11 或 3.12，torch 2.6.0（含本机 CUDA 后缀）、transformers 4.57.0、peft 0.17.1、tokenizers 0.22.2、NumPy、safetensors。不要从网络拉权重。

由启动词给 REF、TASK_SHA。设置 REMOTE、R（全新工作树）、W（全新私有目录，在工作树外）、MODEL（历史 iLLaDA-8B-Instruct 绝对路径）、G0（已获分配的当前可见 CUDA 逻辑序号，逗号隔开）及私有 TMPDIR。保留原 CUDA 可见性，在子进程内选卡。LOG 在工作树外。已有官方文件可只设 OFFICIAL，否则按下列命令取得并先验 SHA，受阻可经本地已核 Git 对象或镜像取得相同字节。严禁切换上游版本。

```bash
set -euo pipefail
umask 077
export REF TASK_SHA REMOTE R W MODEL G0 TMPDIR
git fetch --no-tags "$REMOTE" refs/heads/research/native-h-intact-01-ready
test "$(git rev-parse FETCH_HEAD)" = "$REF"
test "$(git show -s --format=%P "$REF")" = b9b184592c96140bdf25a28bb28a53578c5c9f88
git worktree add --detach "$R" "$REF"
cd "$R"
printf '%s  native_h1/TASK.md\n' "$TASK_SHA" | sha256sum -c -
if [[ -z "${OFFICIAL:-}" ]]; then
    OFFICIAL=$(mktemp "$TMPDIR/illada-official.XXXXXXXX")
    curl -fsSL --retry 2 https://raw.githubusercontent.com/ML-GSAI/LLaDA/9182493720ed723ef8031210d85959364e51cbe0/generate.py -o "$OFFICIAL"
fi
export OFFICIAL
export DOC=$(git rev-parse HEAD)
export INTACT_EXECUTE=USER_HANDOFF
LOG=$(mktemp "$TMPDIR/native-h1.XXXXXXXX")
echo "$LOG"
bash native_h1/launch.sh 2>&1 | tee "$LOG"
```

如有批准范围内工程补丁，在相同工作树提交后重取 DOC，先查是否允许重启。launch 先验版本及分支、0B 两路验收、顾问 CPU 夹具、现场 PyTorch 合成张量反传与官方两块合成输出，再选择单卡。顾问环境没有 torch，最后这组张量与上游实际执行检查必须现场通过。无真实探针。成功打印 COMPLETE 后审查交付范围。

## 5 交付及回执

仅 experiment_artifacts/native_h1 下 run.json、steps.jsonl、bindings.jsonl、queue.jsonl、MANIFEST.sha256。steps 是逻辑批摘要及按百万倍取整的损失和梯度范数。queue 仅含打散键、开发行号、生成文本及终止诊断；bindings 单独存臂别与摘要。交付前检查意外敏感内容，若发现密钥、非研究隐私、提示整段复现或越界材料，保留私有结果暂停，禁止擅改文本。不得上传原始对话、词元、私有矩阵、模型、权重、日志、缓存或本机路径。发布后不能承诺双盲。

完成交付白名单检查后执行 `bash native_h1/deliver.sh`。以 DOC 为单父首次发布、抓回逐字节比对和公开复算。若 W/completed.json 已完整而输出目录尚未完成，可仅执行 `python -I -B native_h1/field_run.py publish "$W" "$REF" "$DOC"`。若已生成 LOCAL_TIP 或远端存在，先核对同一提交和清单，禁止重复提交、重跑或覆盖。发布脚本遇网络故障仅处理交付。无完整结果不造成功凭据。

回执给 REF、DOC、差异、TIP/FETCH_HEAD、父链、任务书与清单摘要、适配器摘要、环境和设备、训练步数与前向、生成请求与实际前向、两段用时、首步和第 14 步显存、峰值、started 连续性、私有目录与日志位置、首错和未验项。不要附答案、评分或效果。停止在 WAIT_INDEPENDENT_REVIEW。顾问回读时先验工程绑定，不看分臂效果，按 0B 冻结表另行逐条判读首封后配对复算。
