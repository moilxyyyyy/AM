# MEMORY_COMPETITION_01 · 正式配对实验任务书（共享 GPU 版）

2026-12-30　TRI 单适配器　冻结面板第三版　允许共享 A100 和现场工程适配

**面板已通过，收到配套启动词即执行第 4–6 节。** 取消旧版独占条件和固定显存下限。已有其他计算进程、利用率高或看不到其他 PID 均不构成等待理由。不再启动独立材料预检。历史任务书中的执行命令不适用于本次。不得训练、切换模型、改题、补跑、代判或启动后续实验。

## 1　研究问题和边界

给定同一份旧记忆 O、近期对话 N 中相同的指定目标证据、同一题面和解码规则，把另一项真实更新及其复述替换成同语言、相同词元位置的非个人场景后，指定事实的严格完整写入率是否上升？

上轮 MEMORY_BOUNDARY_01 的非盲独立复审为 HOLD。合法数组由 33 增至 41，严格完整由 5 增至 6，错题由 11 增至 16。仅凭边界改变不足以说明内容改善。本次只干预输入。先前结果不用于选样，也不作为本轮标签。

[第三版固定交付](https://github.com/moilxyyyyy/AM/tree/9176be466e5aba012090168f70ceec3b8770e26f/experiment_artifacts/memory_competition_01_prep3) 的自动状态仍为 WAIT_TEXT_REVIEW。顾问以独立程序逐项核对公开证据并读完全部 24 组的实际对话。每侧合计 25,016 个前缀位置，20,860 个保护位无 ID 变化，102 个允许区间各有实际变化。36 处保留文本在两位置共 72 处与第二版词元一致。15 处重选没有改变区间外 ID。11 个整组保留目标共 22 对的改写 ID、文本、计划与位置行不变。

| 上轮退修的来源/目标 | 本次证据和裁决 |
|---|---|
| 7/1 | N6 只假设书名相似，N7 确认例子。未扩大原年份约束。插入例子略突兀，保留去共享组分析 |
| 35/1 | N6 问院子哪边，N7 给出东墙旁。未引入距离承诺或真实住处 |
| 45/1 | N12 询问怎样描述桥，N13 引语交代桥连接两岸小径，N14–15 有明确指代 |
| 50/1 | N6 问岛两侧波浪差异，N7 给出定性高低比较。无精确数值，情境也未给出足够的定量条件 |

通过的范围限于这套探索性对照。O 旧值仍在，4、7、20 有共享线索，33、50 有主题重叠。场景替换也改变语用、纠正语气和词汇分布。结果不能直接证明注意力机制，不能外推自然单更新、模型架构优劣或联合协同。历史长度轮原始独立标签仍为 MISSING，禁止重建、代签或反推。无新原件线索不重复查找。

## 2　冻结依赖与分工

- 面板 BASE 为 `9176be466e5aba012090168f70ceec3b8770e26f`。共享版 REF 的父提交为旧入口 `09535e7f9be420102bbeaeacd263ae23d4108eaf`，旧启动词停用。启动词给出 REF、TASK_SHA。DOC 是实际执行时的提交，由程序读取，可等于 REF 或包含现场工程修正。原 competitiondiag、basediag、topicdiag、boundarydiag、gmem_research 和全部旧工件保持原样。
- [第三版准备任务书](../competitiondiag/CURSOR_TASK_V3.md) 位于 PREP `e95dd57c2af888bfcea770049bde74026cfbb633`，摘要 `844444c86b425bc9729d3be5e7c4c76c6b8608d78b7c728f2474f775ae7efe12`。输入仅用 BASE 的 experiment_artifacts/memory_competition_01_prep3。MANIFEST.sha256 本身的 SHA-256 为 `773b0cd32c98ee37f798056860d8d18bb64952709beced8007f7a589988fded5`。不得重新生成或重排面板。
- [原方案](../competitiondiag/CURSOR_TASK.md) 第 1–4 节的假设、逐题必要命题、证据坐标、解码及评分继续冻结。材料以本次批准的第三版为准。后续真实执行的范围、入口和分阶段门禁以本文为准。读 ab_maskfix_b13/infer/inputs.jsonl、topicdiag/items.tsv、memory_topic_recognition_01/free/panel 和 TRI、memory_boundary_01 进行审计。数据路径以 experiment_artifacts 为根，代码路径以仓库为根。
- 顾问负责编写及回读代码、CPU 回归、材料批准、后续独立回放、判读、统计与研究裁决。Cursor 负责服务器环境核对、指定命令、在场监控、保存私有证据、范围检查、发布和回读。现场不打开生成文本做语义判断。可直接调整现场命令、启动和设备适配代码，按第 4 节记录。研究问题、输入和科学验收保留。
- [blind_tri.py](blind_tri.py) 只从固定 blind.jsonl 和 plan.json 取模型输入，另读上一步锁的原始字节以核摘要。它不读键、旧轨迹、样例答案、标签或统计。父进程负责审计，文件分工不等于操作系统隔离。

## 3　运行规则与计数

12 来源各 2 目标，每题 front 和 near，original 与 neutral 同一位置成对，按原盲表顺序处理 96 个唯一 ID。两条件均从 96 个全新 MASK 开始，严禁重用旧输出或第 48 轮状态。一次只处理一个请求。

使用同一张可共享 A100、现有离线 iLLaDA-8B-Instruct 和 `$A/.local_runs/fixv3_mix_value_only_01/train/TRI/adapter`。按 [既有挂载逻辑](../topicdiag/worker.py) 核验有效层 224，进出张量摘要必须为 `da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510`。使用原 Backend、eval、inference_mode、[run_one](../basediag/run_local.py) 和原 _choose。整幅前向，词表 155136，EOS 2，MASK 5，禁用 0、1、5、6。64 轮按熵升序、位置破同分，前 32 轮各写两位，其余各写一位。不加 floor、early、探针或额外采样。保留所有词元和首 EOS 前未清理文本。无 EOS 时长度记 96 且结构不合格。

| 阶段 | 增量配对 | 增量请求 | 增量前向及私有行 | 累计前向 |
|---|---:|---:|---:|---:|
| plan | 0 | 0 | 0 | 0 |
| pilot，来源 4、7 | 8 | 16 | 1,024 | 1,024 |
| rest，其余十个来源 | 40 | 80 | 5,120 | 6,144 |

[stage_comp.py](stage_comp.py) 和 [audit_run.py](audit_run.py) 规定如下。

1. plan 核对代码、父链、包版本、基座和适配器资产、历史证据、跨版本保留片段、两位置词元及 48 条历史原始轨迹。用真实快速分词器在正式运行入口重放第三版固定材料、重核首个合格候选及偏移，核后原字节复制盲表和计划。无模型前向。禁止创建另一版面板。
2. pilot、rest 各自仅加载一次模型。每轮记录全排序、实际提交、输入和后状态摘要，只保留第一处提交的全词表小端 FP32 行。私有行约 3.55 GiB，留在 W/rows。每步用冻结 verify_trace 和 basediag/audit.py 复原自由位、排序、提交、摘要链与终态。本机重验解码、逐行摘要、有限性、禁用后 argmax 和双精度熵，容差严格小于 1e-4。每个 original 除 wall 外逐字段等于对应历史 TRI 原件。任一漂移按工程失败处理。
3. 三锁各绑定 DOC、累计 ID 序列、计数、原件摘要与上一步锁摘要。pilot 完整验收及复验通过后自动继续 rest，试跑样本计入正式结果。禁止据语义选择继续或替换样本。两次设备编号、GPU UUID 摘要、设备名和挂载须一致。导出前再验累计私有行、资产、轨迹及解码。
4. 公开回放只能复核提交的原件、历史对照、逻辑链和摘要。它无法独立证明真实设备运行、未上传的浮点数、新文本解码或未保存的次提交与其他位置的全词表值。锁不具备签名证明力。

## 4　现场启动

先确认同任务未启动、无已有结果分支。沿用服务器已分配给本任务的 A100。G0 为允许使用的 nvidia-smi 数字编号，单卡如 `1`，两卡均可用时设 `0,1`。不得扩大调度器分配范围。pilot 之前查询每张候选卡的实时剩余显存，挑选正剩余量最大的单卡，平手按候选顺序。rest 继续使用同一物理卡。全程不检查或等待其他进程退出，不以利用率、PID 可见性或 24 GiB 为门槛。

剩余显存大于零即尝试，不保证装得下模型。共享时显存可能变化，速度可能下降。禁止清卡、杀其他任务或改动他人进程。保留磁盘空间 10 GiB 另加工作树。用持久 Bash 会话持续监控，不能因安静重复发起。记录实时显存与阶段时间，日志只留本机。先在同一 Bash 导出 REF、TASK_SHA 与 G0。

### 取得参考代码

```bash
set -Eeuo pipefail
umask 077
: "${REF:?}" "${TASK_SHA:?}" "${G0:?}"
export REF TASK_SHA G0 A=/data/lxy/agent_memory
export R=/data/lxy/agent_memory_competition01
export W="$A/.local_runs/memory_competition_01"
cd "$A"
case "$(git remote get-url github)" in
 https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
 *) exit 2 ;;
esac
test "$(git remote get-url --push github)" = "$(git remote get-url github)"
test -d "$A/.local_runs"
test -r "$A/gmem_research/.venv/bin/activate"
for f in "$R" "$W"; do test ! -e "$f"; test ! -L "$f"; done
refs=$(git ls-remote --heads github refs/heads/research/memory-competition-01)
test -z "$refs"
git fetch github refs/heads/research/memory-competition-01-shared
test "$(git rev-parse FETCH_HEAD)" = "$REF"
test "$(git rev-list --parents -n 1 "$REF")" = "$REF 09535e7f9be420102bbeaeacd263ae23d4108eaf"
git worktree add --detach "$R" "$REF"
cd "$R"
test "$(sha256sum competitionrun/TASK.md | cut -d' ' -f1)" = "$TASK_SHA"
```

### 按现场需要适配并运行

正常情况直接执行下方命令。遇到路径、环境激活、设备标识、资源查询、日志、发布等兼容性问题，Cursor 已获授权自主解决，无需等待顾问另发版本。可改外层命令或使用本机会话配置。若需改仓库代码，在上述独立工作树中按需修改 competitionrun 下 execute.sh、deliver.sh、stage_comp.py、blind_tri.py 的工程部分。先做相关语法及最小针对性验证，检查差异没有凭据、私有数据或无关内容，用 git add 指定实际修改的文件并 git commit 提交，之后直接执行。可有多个线性工程提交，不覆盖 REF。入口自动取 HEAD 作为 DOC 并记录实际代码摘要。若无需改动，DOC 等于 REF。不得修改研究面板、入模内容、模型与适配器、解码算法、样本次序、轮次数、评分、漂移标准或私有行核验来掩盖错误。

若是上一次本任务在零前向时留下的工作树，可核验远端、内容和 HEAD 后直接复用已对齐的新工作树，跳过创建步骤。若旧版路径已占用，请先确认归属，保留现有工作并调整新路径，不删除任何既有工件。

```bash
cd "$R"
LOG=$(mktemp "$A/.local_runs/competition-console.XXXXXXXX")
printf 'LOG=%s\n' "$LOG"
bash competitionrun/execute.sh 2>&1 | tee "$LOG"
```

Python 3.11 和 memory_layers_01/proof/packages.txt 六包锁由入口检查。plan 期间可见 GPU 为空，只有生成子进程按选定 UUID 暴露一张卡。检查 W/logs、阶段状态与文件数。避免重复执行已有前向的阶段。CPU_TESTS.txt 仅为顾问侧冻结回归记录，无需复跑。

## 5　交付与暂停

仅在上一命令返回 0，出现 VERIFIED_LOCAL、W/verified、三锁且数量均正确后继续。检查白名单和隐私范围。相对实际执行提交 DOC，结果提交 TIP 仅新增 experiment_artifacts/memory_competition_01 下 105 个文件。

| 文件 | 数量 |
|---|---:|
| blind.jsonl、plan.json、context.json | 3 |
| pilot.json、rest.json | 2 |
| plan.lock、pilot.lock、rest.lock | 3 |
| runs 下按输入 ID 命名的 json 原始轨迹 | 96 |
| MANIFEST.sha256 | 1 |

不发布 W、日志、私有行、权重、密钥、旧判或人工评分。使用同一 Bash、相同变量，执行一次。

```bash
cd "$R"
bash competitionrun/deliver.sh 2>&1 | tee -a "$LOG"
```

[deliver.sh](deliver.sh) 先公开回放，以实际 DOC 为唯一父提交创建 TIP，只向空缺的新分支 research/memory-competition-01 非强制推送。要求提交范围、git archive、远端 FETCH_HEAD、归档字节与公开回放一致。若有现场工程提交，它们随结果分支发布，须在回执中列出。不得混入密钥和无关改动。不动运行准备分支或任何历史分支，不推 main 或 Gitee。

## 6　异常与短回执

- 零前向的启动问题可自行修复并继续，无需再次授权。确认没有存活同任务、没有生成过任何前向，且没有在途或已有交付后，可把本次失败的 W 连同日志原样改名留档，按需修正并提交工程改动，重新从第 4 节的运行命令开始。禁止误用其他任务目录。无卡有正剩余显存时可重新查询，有可用显存就尝试。
- 若现场确有 OOM、设备不可用等错误，按实际错误处理，不通过降低精度、缩短输入等方式改变实验。若已开始前向或无法确认进度，保留运行目录及日志，不覆盖结果，不重放已完成的样本。断线后先查存活进程。仅发布或网络问题可在核实本地 TIP、远端状态和归档一致性后，单独完成尚未完成的交付，不重复推理或重复提交。若输入摘要、挂载、历史对照或科学验收冲突，暂停并报告最短错误证据。
- 成功只回传 REF、实际 DOC、现场适配提交与原因（如有）、TIP、FETCH_HEAD、父链、分支与固定链接、任务书及清单和三锁摘要、各阶段起止与退出码、增量与累计请求和前向、设备型号及编号和峰值、原始对照一致数、私有行数、公开文件数、R/W/LOG、偏离。禁止输出猜测的准确率、挑样例或自行判读。
- 最终状态为 MEMORY_COMPETITION_01_WAIT_INDEPENDENT_REVIEW，附 forwards=6144、semantic=NOT_ASSESSED、natural_single=NOT_ESTIMABLE、next_allowed=INDEPENDENT_REVIEW_ONLY。禁止下发后续工作。

## 7　顾问下一轮独立复审，现场不执行

先核提交范围、全部阶段及历史漂移，再逐对重建实际 O/N 和未清理文本。按[原方案第 4 节](../competitiondiag/CURSOR_TASK.md)先独立判读本轮 96 条输出，逐条绑定并固定标签字节摘要，再运行 [score_core.py](../competitiondiag/score_core.py) 与 [check_score.py](../competitiondiag/check_score.py)。已见历史结果，明确非盲。对可用的旧 natural 标签按绑定比较，仍缺的原判单列。不得借旧分数替换任一臂。

唯一主指标为严格正确率 neutral 减 original。12 来源等权，按来源聚类重采样 10,000 次，PCG64 种子 2701。列留一、去 33/50、去 4/7/20、同时去五个来源、前后置、原始短例、纠正目标、两种宽判、合法率与错误去向。工程不合格先停。主差非正为 STOP_NEUTRAL。达到 10 个百分点且所有预设跨来源、稳健性与安全条件通过才为 REPLICATE_ONLY，其余正差 HOLD。5 和 15 个百分点仅作敏感性。另按原规则核对 rival 与 target 及净转移，禁止把严格正确率增加自动解释为竞争机制成立。
