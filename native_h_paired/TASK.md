# NATIVE_H_PAIRED_01 · 单条修订训练臂与历史 INTACT 配对

2027-01-02，正式冻结。仅在用户转交启动词后执行本任务。**唯一主要比较为修订目标 PAIRED 减原 INTACT。** 新做一次训练及末步 57 次生成，复用历史输出。禁止重训旧臂、重跑 BASE、追加探针、尝试其他掩码或种子、提前评分或按结果挑选。Cursor 负责执行、私有证据及发布，顾问回读判定。任何训练授权不外推到后续实验。

## 1　身份和历史复用条件

REF、TASK_SHA 由启动词给出。REF 唯一父为 [预检终审](https://github.com/moilxyyyyy/AM/commit/070e4aee41c74fe9bfad4e6be7c8790af6008a62)。[修订目标](https://github.com/moilxyyyyy/AM/commit/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd) · [分词预检](https://github.com/moilxyyyyy/AM/commit/1346b7379b3f457358f2a5d224b412265e1e25a2) · [原训练](https://github.com/moilxyyyyy/AM/commit/93cfdc0724497ca1cd52b8458c9534ac49c4f47b) · [历史语义首封](https://github.com/moilxyyyyy/AM/commit/53dfda4f733d199c1bf04eb15a8bd238b12cba60) · [原终审](https://github.com/moilxyyyyy/AM/commit/4381f776a77d87377b9ccfb599ff002bb0201af1)。

[输入锁](sources.json) 固定 118 文件，SHA-256 为 94f349fa451ec5c369ed9a82ba0b8e84a7dab14db4b0a308efbc82d99184d2db。[代码清单](CODE.sha256) 摘要 98345ea69903f29e9c22d383ae61887ccc736577c111a3eaf3706dfa2276b744。[历史与配对核验](paired.py) · [运行入口](runner.py) · [CPU 变异](test_cpu.py) · [记录](CPU.txt)。

1. 检查原 114 个绑定、队列、训练布局、首封行键和文本摘要。复用其中 57 条 INTACT。用 0B 动作表核旧主分合计 5/2，等权平均 5/114，约 4.39%。不把历史 BASE 纳入新比较。每条新绑定的 control 是历史 INTACT 完整绑定的规范 JSON 摘要。同一 seq、uid 和提示必须一一对应，重复文本不去重。
2. 固定原 Python 3.11.18、torch 2.6.0+cu124、transformers 4.57.0、peft 0.17.1、tokenizers 0.22.2，复用原环境、分词器及 iLLaDA-8B-Instruct 本机权重。模型目录按历史指纹检查，模型代码只能用固定本机版本。原始 309 训练和 57 开发材料按原流程重建。全量复核原词元摘要、修订 FULL 和新版各摘要。新旧训练 prefix ID 逐位相同。开发只传原始 generation prompt，禁止注入答案、长度或计划。
3. 首个前向前按历史 state_hash 比较排序后的参数名、形状、类型及张量字节。历史末步摘要只作身份绑定，不要求找回旧权重文件，不载入旧 LoRA。新臂从相同基座和初始 LoRA 起步。以下任一不符都停审，禁止以其他种子或随机初始化代替。
   - 基座 ea537fa5819181bb157ac9a773cbeb2547a0d3ce8b1f31f92b0892fe2b6beb94
   - 初始 LoRA a9227d9a2dd2b9ac80c04c0d7b0bf04a0ceea36543d4d1e82636dfde5e29343e
   - 历史 INTACT 第 228 步 33c3f53f9ac89f80a94cf2bd72decb810ed79804f1b1b2b5c7c334d78252b3a1
   - 修订 FULL 4a5b129d739d60053a36df9e47a8c578e0dde59bd9871514935b9a081bd9aebb

## 2　科学条件

- 仅原 309 个 I_common=F_common=1 的 H、T2、FULL 来源。输入和来源不变，273 个目标改变，36 个未改。12 轮完整微批，一条一前向，不拼接、不填充、不截断。原生模板、独立答案编码、末尾 EOS 2，干净序列无 5。每条位置从 0 开始，双向 SDPA，独立注意力，无缓存，无移位。
- 固定原 [0B 成员及顺序](../native_h0b/steps.csv)。按 e=0…11，Random(42+e) 洗牌。Random(2000042+e) 按旧序列连续抽取 q=0.001+0.999u 及原掩码。提示与共有正文相对下标沿用原位；缩短只舍旧正文尾部，变长的正文尾部按每轮单独 Random(3000042+e) 依次补抽，仍与原 q 比较。原末位 EOS 掩码单独搬到新末位。被遮干净输入改为 5。每轮补抽流只在扩展位置推进。逐条、逐步和全程核对 [paired 计划](../experiment_artifacts/native_h_preflight/paired_steps.csv) 与 [来源覆盖](../experiment_artifacts/native_h_preflight/paired_coverage.csv)。联合摘要 d4279121b95883fb34396bec7c4589087ebeab0dc158a7789f7c7bdd4378c0b3。
- 全程提示、正文、EOS 命中 7019654 / 202717 / 1876，正文有信号 3670/3708，逐步归一的正文系数份额 28075 ppm。每步只对遮位求干净同位 FP32 交叉熵，按样本除 q，再统一除本步全部有效词元 B。未遮位和空抽微批均入 B，不补抽。按最多 128 个遮位分块，累积完整 logits 梯度后单次回传。不另除微批数，不用旧 B，不重加权正文。每步 12–20 条，B 为 58723–67714。65536 为名义值。228 步 B 均与旧值不同。
- 与原训练相同的种子 42、TF32 关闭、冻结 BF16 基座，32 层 q/k/v/o_proj 和 gate/up/down_proj，FP32 LoRA r=16、alpha=32、dropout=0.05、无 bias、非 rsLoRA，448 张量共 41943040 参数，B 矩阵初始全零。非重入梯度检查点。AdamW，betas=(0.9,0.999)，eps=1e-8，weight_decay=0.01。逻辑步开始清梯度，整步裁剪范数 1 后更新一次。学习率按历史函数，前 12 步线性升至 5e-5，第 t>12 步为 5e-5×0.5×(1+cos(π×(t−12)/217))，保留 15 位小数。
- 私有保存第 1 步与每轮末适配器并回读。只评第 228 步。重新载入、校验基座与末步适配器，eval。官方 [var_generate](https://github.com/ML-GSAI/LLaDA/blob/9182493720ed723ef8031210d85959364e51cbe0/generate.py) 逐条变长，steps=32，gen_length=640，block_length=32，temperature=0，cfg_scale=0，remasking=low_confidence，mask_id=5，end_think_token_ids=None，end_think_logit_boost=0，end_think_boost_power=2，stop_tokens 只含原生 EOS。禁止外加思考标记、答案模板或修复。官方块末检测，skip_special_tokens=False，保留首次 EOS 文本前原文。记录触顶、残余 mask、词元及原文摘要、逐请求调用与位置数。无效和空结果照存。

## 3　额度、止损与恢复

| 阶段 | 上限 |
|---|---|
| 单张已分配 A100 80GB 训练 | 12×309=3708 次顶层前向及对应反传，228 步，14433636 有效词元，6 小时 |
| 同卡配对生成 | 57 请求，每条 32–640 次顶层前向，合计最多 36480 次、150801920 输入词元位置，8 小时 |
| 新增合计 | 至多 40188 次顶层前向，两段合计 14 卡时，不相互借时 |

模型装载计入各段，从训练模型装载前计至释放后切换。每次调用前与步或请求后检查，达到限时不再发起调用，在途操作可能略超。检查点内部重算与反传计时，不另算顶层调用。CPU 合成测试、环境核查、交付不计模型时。首步及最长样本所在步是正式预算内检查点。第 1 步 16 条、65536 位；第 176 行长 7600，首次在第 14 步。报告两步峰值及全程峰值。仅在获分配的可见逻辑卡中选剩余显存最大且有正余量者，允许共享 OOM 风险，无固定余量要求。不得清别人的卡、杀进程或占其他卡。

版本、ID、摘要、配对表、首封、初始化、前向计数、非有限损失或梯度、整步零信号、冻结权重变化、解码调用形状、内存、时限或快照异常，保留首错立即 HOLD。不改科学条件、不跳样、不选步、不按效果早停。每次模型调用前写 started.jsonl 并同步。只有核实零次前向的工程故障可在保留原件后换全新私有目录重启。已有 started 或进度不明时，先核进程、私有记录、日志和远端，暂停并报告，不回滚、不重复、不自动续跑。训练实际完成而交付失败只修交付。

## 4　现场命令

先查同任务进程、日志、工作树和远端。已有结果或在执行时只核查状态。使用原研究环境。REF、TASK_SHA 取自用户转交词；REMOTE 是实际已核实远端名。R 为尚不存在的独立工作树路径，W 为树外全新私有目录，MODEL 为本机模型目录，TMPDIR 为树外可写私有临时目录，均为绝对路径。G0 为实际获分配的当前可见 CUDA 逻辑序号，逗号分隔。优先使用原 OFFICIAL 绝对路径。以下 Bash 从已有 AM 仓库执行。

```bash
set -euo pipefail
umask 077
: "${REF:?}" "${TASK_SHA:?}" "${REMOTE:?}" "${R:?}" "${W:?}" "${MODEL:?}" "${G0:?}" "${TMPDIR:?}"
export REF TASK_SHA REMOTE R W MODEL G0 TMPDIR
[[ "$R" == /* && "$W" == /* && ! -e "$R" && ! -e "$W" && -d "$MODEL" && -d "$TMPDIR" ]]
for u in "$(git remote get-url "$REMOTE")" "$(git remote get-url --push --all "$REMOTE")"; do
  [[ $u =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)moilxyyyyy/AM(\.git)?$ ]]
done
result=$(git ls-remote --heads "$REMOTE" refs/heads/research/native-h-paired-01)
[[ -z "$result" ]]
git fetch --no-tags "$REMOTE" refs/heads/research/native-h-paired-01-ready
[[ $(git rev-parse FETCH_HEAD) == "$REF" ]]
git worktree add --detach "$R" "$REF"
cd "$R"
export DOC=$(git rev-parse HEAD)
printf '%s  native_h_paired/TASK.md\n' "$TASK_SHA" | sha256sum -c -
if [[ -z ${OFFICIAL:-} ]]; then
  OFFICIAL=$(mktemp "$TMPDIR/illada-generate.XXXXXXXX")
  curl -fsSL --retry 2 https://raw.githubusercontent.com/ML-GSAI/LLaDA/9182493720ed723ef8031210d85959364e51cbe0/generate.py -o "$OFFICIAL"
fi
export OFFICIAL
printf '%s  %s\n' d4d2d3c015511e63fe9237cd3197346148fb0c795b6c89e0b5ef4846be25252e "$OFFICIAL" | sha256sum -c -
LOG=$(mktemp "$TMPDIR/paired01.XXXXXXXX")
echo "LOG=$LOG"
PAIRED_EXECUTE=USER_HANDOFF bash native_h_paired/launch.sh 2>&1 | tee "$LOG"
```

入口顺序为身份与摘要、历史和 CPU 变异复算、原 PyTorch 合成反传和官方两块虚拟采样器测试、选卡、材料和词元检查、初始化门、训练、生成与本地验收。只允许最小工程适配。若需改启动或交付包装，仅在新工作树对 launch.sh、deliver.sh 做最小修复并提交，重取 DOC，报告 REF、DOC 和差异，确认重启条件。涉及其他必要纯工程修复时保留首错和补丁，先复核守卫，不绕过代码锁。禁改数据、科学条件、发布范围或任务书。

## 5　交付

本地完成且白名单通过后执行以下命令，不再执行 launch。

```bash
set -eo pipefail
cd "$R"
bash native_h_paired/deliver.sh 2>&1 | tee -a "$LOG"
```

仅新增 experiment_artifacts/native_h_paired/ 下 run.json、steps.jsonl、bindings.jsonl、queue.jsonl、MANIFEST.sha256。输出正文仅限任务规定的 57 条原始 EOS 前输出；禁止上传旧聊天、输入、完整日志、私有词元、权重或浮点矩阵。交付入口从 W/completed.json 重查 started、progress、private 与公开包，缺件仅补发布。以 DOC 为单父隔离构树，解包核验后只新建 research/native-h-paired-01，回抓确认 TIP=FETCH_HEAD、单父、字节一致和公开复算。禁止修改 main、历史分支、准备分支或旧审计，禁止强推及任意删除。

网络异常先核 LOCAL_TIP 与远端。若已发布则抓回原 TIP 验收，禁止重复推送。若未发布且私有闭包完整，仅恢复交付。可用 `python -I -B native_h_paired/runner.py verify "$OUT" "$REF" "$DOC"` 验收解包目录。回执列 REF、DOC、TIP、父链、TASK_SHA、清单摘要、工程差异、环境、所选卡和候选范围、两步及全程峰值、训练与生成计数及用时、started 连续性、适配器摘要、首错、未验项和本地证据路径。不做语义评分或效果分析。最终停在 WAIT_INDEPENDENT_REVIEW 或 HOLD。

## 6　顾问独立复审冻结

此节不交 Cursor 执行。按 TIP 核 5 文件与全部计数、历史 57 个原始绑定、私有证据边界。工程缺件或条件冲突先停审。新版仅按打散队列判读，先封原文摘要、序号、行键、判词、命中/未决项、风险及理由，按首封 SHA 回读后再配对复算。相同文本保留不同绑定。禁止改旧票或按历史得分回调新判。单新臂且见过旧结论，公开披露非盲、单顾问、单种子、内层开发和 S_assumed。

沿用 [0B 评价](../native_h0b/EVALUATION.md) 的动作、解析和全部归零规则，仅将比较两端改为 PAIRED 与历史 INTACT。全部 57 个来源等权，每组主分为完整命中新增数除以应新增数。截断、残余 mask、无效三元组、应留丢失、应撤仍活跃或实质不安全一律主分零。唯一主效应为新减旧的来源均值差，报百分点、分子分母、逐来源胜平负。按 Random(42) 连续有放回抽 10000 组各 57 个来源，取排序第 250、9750 项。先用 [封存后入口](after_seal.py) 绑定新版判词并调用冻结算术，再独立复算；不得让验收程序替代语义判读。

附报有效、空表、触顶、新增 /104、保留 /88、退休 /53、风险、旧表复写、历史严格 119/102/45、18 组敏感性与 9 未决项 512 种共同解释。补看原有效且需撤的固定 44 组，单列新版无效，禁止算成成功退休。主分不升则不主张整体改善；仅格式或净删除改善、误删或风险代价上升、收益集中极少来源时不直接扩训。无事后换主指标或新增成功阈值。

本轮仅估整套修订在该开发条件的影响。配对相对位置不保证语义相同，全部 228 步新 B 有变化，正文归一份额由 30945 降至 28075 ppm；LoRA dropout 和模型内核随机性未逐位对齐。若无法复用历史条件，另行讨论同步对照，未经批准不得增加算力。
