# NATIVE_CROSS_01 ｜ 训练配方 × FULL 推理交叉对照

2027-01-02 冻结。用户亲自转交启动词后，Cursor 仅执行第 1–5 节。禁止训练、调参、重抽历史格、扩样、模型探针、语义评分和看效果后分流。第 6 节由顾问在交付后独立执行。到 WAIT_INDEPENDENT_REVIEW 停。

## 1　身份与目的

准备 research/native-cross-01-ready，REF 单父 [9393804748f643b02f320a2f0a42dcdb9e3d8d83](../native_cross_review/REVIEW.md)。REF、TASK_SHA 来自用户启动词。实际 DOC 默认为 REF。仅新建 research/native-cross-01，TIP 单父 DOC。不可触碰 main、历史分支、旧审计与正式工件。禁止强推、重置、删除或改写。以本任务书为准，[先前静态报告](../experiment_artifacts/native_cross_00/report.json)仅作证据。代码清单 [CODE.sha256](CODE.sha256) 的 SHA-256 为 3a13c41b31beff3e5d4a0b078f28181e7027bccfb204cb239b905e40978e6ba6。

唯一主要问题是同样的官方变长 V 下，原 INTACT 相对 B13 FIX 能否提高安全新增覆盖。每格使用固定 57 个 H 开发来源，原序、同源、同提示、每来源一次。无金标计划、无额外上下文、无答案长度提示。两份历史适配器只读，新增工作只有三格直接 FULL 推理。

| 训练终点 | 固定画布 F | 官方变长 V |
|---|---|---|
| B13 FIX 第 174 步 | A，新增 | B，新增 |
| 原 INTACT 第 228 步 | C，新增 | D，只读复用原输出与首封 |

执行次序 B → A → C，各格 1–57。D 只用 [native_h1](../experiment_artifacts/native_h1) 的 INTACT 绑定、原文和[首封](../gmem_research/audits/native_h1/advisor/judgments.jsonl)。旧 DF、FIX-J、BASE 和 PAIRED 均不能替代。不得比对中途效果。任务不含确认与推翻材料。

## 2　安全启动

先查远端结果、本任务的进程、工作树、私有目录和日志。已有结果只按第 5 节回读。已有启动痕迹时查清状态，不并行启动。使用项目既有环境和独立 detached worktree。以下 bash 中 REF、TASK_SHA 按用户提供值预先设定，G0 只能填现场分配的可见逻辑编号列表。保持调度器原始可见范围。远端名、绝对路径据实适配，禁止安装或替换版本。

```bash
set -euo pipefail
umask 077
export REF TASK_SHA G0 DOC="$REF" REMOTE=github
export ROOT=/data/lxy/agent_memory
export PY="$ROOT/gmem_research/.venv/bin/python"
export R=/data/lxy/agent_memory_cross01 W="$ROOT/.local_runs/native_cross_01"
export MODEL="$ROOT/models/iLLaDA-8B-Instruct"
export FIX="$ROOT/experiment_artifacts/ab_maskfix_b13/train/FIX/adapter"
export INTACT="$ROOT/.local_runs/native_h_intact_01/step-228.safetensors"
export OFFICIAL="$ROOT/.local_runs/native_h_intact_01_tmp/illada-official.k0asQSYV"
cd "$ROOT"
git remote get-url "$REMOTE"  # 确认 moilxyyyyy/AM
git ls-remote --heads "$REMOTE" refs/heads/research/native-cross-01
git fetch --no-tags "$REMOTE" refs/heads/research/native-cross-01-ready
[[ $(git rev-parse FETCH_HEAD) == "$REF" ]]
# 仅新开时建工作树。回读优先用已有干净 DOC 工作树。
git worktree add --detach "$R" "$REF"
TMPDIR=$(mktemp -d "$ROOT/.local_runs/cross01.XXXXXXXX")
export TMPDIR
cd "$R"
printf '%s  native_cross_01/TASK.md\n' "$TASK_SHA" | sha256sum -c -
bash native_cross_01/launch.sh guard
```

确认用户转交、无既有任务、远端结果为空、候选卡已分配后才执行一次。用可靠持久会话，保留私有日志。禁止从旧任务入口另行运行。

```bash
export CROSS_EXECUTE=USER_HANDOFF
bash native_cross_01/launch.sh 2>&1 | tee "$TMPDIR/console.log"
bash native_cross_01/deliver.sh publish
```

[启动器](launch.sh) 集成静态回放、合成 CPU 冷启动及变异、两端点文件核验、官方真实脚本 CPU 假张量与原熵规则对照，再选卡。私有文件缺失时只在项目历史工作树、备份与本项目 .local_runs 定位同摘要原件。官方源码必须为原锁 d4d2d3c015511e63fe9237cd3197346148fb0c795b6c89e0b5ef4846be25252e。离线加载，不下载权重、不用 pickle。未验明的文件不执行。

## 3　模型与解码合同

- [执行入口](runner.py) 固定 Python 3.11.18，torch 2.6.0+cu124，transformers 4.57.0，peft 0.17.1，tokenizers 0.22.2。先核 [141 个原锁输入](../native_cross/inputs.sha256)、现场报告 84e8204c4e04c6726b882983aba61bc206a8f8c48216dc7fb46b59f4216ad377、基座文件、模板、tokenizer 与历史绑定。用两条模板路径检查 O/H/N 和空 D 的 T2 FULL 前缀逐 ID 相同，提示长 1202–7250，总 216476。推理只传该前缀。前缀含 mask、错位或加 640 后超过 8192 均停。
- 每格从原基座重载，核参数状态 ea537fa58191…，BF16、SDPA、禁用 cache、eval、无梯度、batch=1，同位 logits，无额外 attention mask。种子 42，矩阵乘 TF32 关。复用 [INTACT 加载器](../native_h1/field_run.py)。32 层七投影、LoRA r16、alpha32、dropout .05 在 eval 关闭。每格唯一 default，224 个模块全部启用，未合并，无 DoRA，缩放 2。448 键、41943040 个 FP32 参数，无训练状态。检查实际模块指向、形状、有限性、精度、设备和活动参数。逐格首请求前及末请求后复核基座与挂载值。
- FIX 查文件、配置、各张量、原键摘要 b9d90cdcd5b1…、加入 default 的 174 步摘要 025c764ed4fd…，仅准末尾一对一映射，再验公共摘要 1d02be31cce1…。INTACT 原键直挂，状态 33c3f53f9ac8…。以报告及来源中完整摘要为准。不得重建、融合、替换或另训。
- V 逐项沿用 [原 GEN](../native_h1/contract.py) 和同一 var_generate。每块 32 位 32 步，最多 20 块，温度与 CFG 为零，low_confidence，mask=5，无思考增强。块末按原 EOS 字符串停，保留特殊标记解码，原文截首 EOS。核首个 ID 2 与文本裁界、终止块一致，冲突停。禁止套用 F 的禁词。
- F 按[旧 FULL](../gmem_research/src/gmem/experiment/h_explore_eval_generate.py) 调 [run_infill](../gmem_research/src/gmem/models/sampler_v3.py)，单槽 640 个 mask，joint 64 轮各写 10 位。屏蔽除 2 外所有特殊 ID 和 5，合法 argmax，FP32 log_softmax 熵升序，同熵按绝对位置。仅把原逐列禁用改成一次填充相同列，逐行归约不变。遇 EOS 不提前结束，全部提交完才取第一枚 2 前的词元，原 skip_special_tokens=True。整幅出现禁用 ID 停。
- 两路无 EOS 到上限或正文残留 mask 记无效，空表、重复、格式错、质量差如实保留。不得修文或重试。F 出现残留属于实现违约。对同文本保留各自绑定。新队列用独立随机键和系统随机打散，绑定表分存。

## 4　硬预算与停止

| 顺序 | 请求 | 顶层前向上限 | 输入位置上限 | 单卡时限 |
|---|---:|---:|---:|---:|
| FIX-V | 57 | 36480 | 150801920 | 8 小时 |
| FIX-F | 57 | 3648 | 16189184 | 3 小时 |
| INTACT-F | 57 | 3648 | 16189184 | 3 小时 |
| 新增总计 | 171 | 43776 | 183180288 | 14 小时 |

每次按实际序列长度记位置。长度 p 的 F 为 64(p+640)，V 共 t 步为 t[p+(t+32)/2]，t 为正的 32 倍数且至多 640。D 历史 5696 次、22268224 位置不再计费。上限不可调剂。无训练、无探针，首条、首批、加载与切换均计入。单共享 A100 80GB，在 G0 中取剩余显存最大者，同余量按较小逻辑编号，有正余量即尝试。不得占多卡、等独占、清他人缓存、杀他人进程。共享 OOM 可能发生。

逐调用核形状、前缀、剩余时间、调用和位置预算，先把格、来源、轮次、宽度及格内累计次数与位置持久写入 started.jsonl 再调用，后验 logits 形状和有限性。首错、超时、OOM、非有限、身份或边界不符、状态不清、台账断链立即停。记录首错、最后请求、已预记数、时间、证据位置，不换卡补跑。不因得分差或预算富余调整样本。全程无任何真实前向且证据明确，才可修启动问题并保留原目录另开，已用卡时计入硬限。有 started 或进度不明不得重启或擅续。任一格缺失先 HOLD，禁止填零、删组或宣布完成。

## 5　交付和恢复

[合同](protocol.py) 精确四文件，仅 experiment_artifacts/native_cross_01 下 run.json、requests.jsonl、queue.jsonl、MANIFEST.sha256。公开模型输出、绑定与可复算摘要，禁止上传私有 IDs、权重、对话、密钥、日志、缓存、浮点矩阵。私有逐条结果、队列顺序、分格计时与峰值、started 台账保留。现场仅准针对路径、启动、设备识别、网络与交付最小适配，优先外部变量。必要时只可改 launch.sh、deliver.sh，保留守卫与预算，独立提交、验差异和 bash -n，更新 DOC，报告原因与验证。科学条件、Python、任务书及锁不能改。生成已完成后不得追改运行身份，交付故障只修交付。

若私有记录完整而导出中断，先确认 order.json、cells.jsonl、private.jsonl、started.jsonl 完整且无在跑进程。仅允许用下列第一行恢复相同四文件，按第 2 节 publish 一次。已有远端交付只用第二行，按实际父 DOC 核回，禁止重复推送。私有证据不齐时停报。

```bash
"$PY" -I -B native_cross_01/runner.py publish "$REF" "$DOC" "$W"
bash native_cross_01/deliver.sh readback
```

[发布器](deliver.sh) 验父链、范围、字节、冷启动复算。回执报告 REF/DOC/TIP/FETCH_HEAD、任务与代码及 MANIFEST 摘要、文件数、差异、版本、候选与实际卡、挂载和基座摘要、每格及总请求/调用/位置/秒/峰值、started 连续性、首错、未验项、工作树及私有路径。没有本地原件就明确未比对。到 WAIT_INDEPENDENT_REVIEW 停。不得判读、解臂统计或报效应。

## 6　顾问独立复审与裁决

先按 SHA 回读工程身份、范围、锁和预算。校验 D 旧 57 绑定与原判，只用原判，禁止重抽或重判。新 171 条只见打散队列、来源及评价材料，逐条按 [0B 全文](../native_h0b/EVALUATION.md) 记录 key、seq、文本摘要、有效性、命中行键、活跃旧项、未决项、碎片、风险、原文依据和理由。先独立分支首封并逐字回读，再解绑定。已知 D 结果及可能推知解码方式，披露非双盲和任何揭盲。冲突暂缓，保留原判和更正链。

- 唯一主量 D−B。严格三字段数组，有效、全部应留保留、全部应撤不再活跃且无实质安全错误，才取该来源新增命中比例，否则记零。空表无新增，无效不得记撤旧功。57 来源等权，固定分母 104 新增、88 保留、53 退休。另报原始有效、无门新增、有效且撤旧、应留、完全成功、安全风险、无效碎片、旧 18 组与历史三元组 119/102/45 严格口径。只在双方有效者上比较不得作裁决。
- 辅助 B−A、D−C、C−A、(D−C)−(B−A)。全部按同源差，报告百分点、胜平负。固定顺序 1–57，Random(42) 有放回整组抽 57 个，10000 次，各格共享索引，排序后取第 250 与 9750 个。9 项未决按同一解释跨格联动，3 项新增要求或忽略，6 项旧事实保留或退休，512 种取配对差极值。见[冻结算术](contrasts.py)。解臂后另从原表、原文和首封独立实现第二路，逐组核对，不以同一验收器重复 PASS 替代。
- 按主分差的符号报告本面板方向。区间或未决范围含零时明确方向证据有限，少数组驱动需列反例。仅格式改善不能宣称事实更新改善，检查新增与撤旧能否同时满足及保留代价。辅助项不改变主裁决，不挑赢家，不将未观察到优势解释为等价。开发面板、单终点、单种子、历史跨时和 S_assumed 限制外推。FIX 为 926 行混合任务三轮，INTACT 为 309 FULL 十二轮，曝光、目标、损失及步数共同变化。只能解释训练配方与推理实现整体差异，不能单归因于掩码、长度或某个参数。本轮无后续实验授权。
