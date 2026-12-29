# MEMORY_COMPETITION_01 · 正式配对实验任务书

2026-12-30　TRI 单适配器　冻结面板第三版　仅一次正式运行

**顾问裁决为材料通过。** 下列授权仅在用户将配套启动词交给执行端后生效。现场完整阅读本文件，只执行第 4–6 节。不再启动独立材料预检。历史任务书中的执行命令不适用于本次。不得训练、切换模型、改题、补跑、代判或启动后续实验。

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

- 唯一 BASE 为 `9176be466e5aba012090168f70ceec3b8770e26f`。启动词给出 DOC 和 TASK_SHA。DOC 只允许在 BASE 上新增 competitionrun 下的八个文件。原 competitiondiag、basediag、topicdiag、boundarydiag、gmem_research 和全部旧工件保持原样。
- [第三版准备任务书](../competitiondiag/CURSOR_TASK_V3.md) 位于 PREP `e95dd57c2af888bfcea770049bde74026cfbb633`，摘要 `844444c86b425bc9729d3be5e7c4c76c6b8608d78b7c728f2474f775ae7efe12`。输入仅用 BASE 的 experiment_artifacts/memory_competition_01_prep3。MANIFEST.sha256 本身的 SHA-256 为 `773b0cd32c98ee37f798056860d8d18bb64952709beced8007f7a589988fded5`。不得重新生成或重排面板。
- [原方案](../competitiondiag/CURSOR_TASK.md) 第 1–4 节的假设、逐题必要命题、证据坐标、解码及评分继续冻结。材料以本次批准的第三版为准。后续真实执行的范围、入口和分阶段门禁以本文为准。读 ab_maskfix_b13/infer/inputs.jsonl、topicdiag/items.tsv、memory_topic_recognition_01/free/panel 和 TRI、memory_boundary_01 进行审计。数据路径以 experiment_artifacts 为根，代码路径以仓库为根。
- 顾问负责编写及回读代码、CPU 回归、材料批准、后续独立回放、判读、统计与研究裁决。Cursor 负责服务器环境核对、指定命令、在场监控、保存私有证据、范围检查、发布和回读。现场不打开生成文本做语义判断。不得改文件、评分或命令来消除异常。
- [blind_tri.py](blind_tri.py) 只从固定 blind.jsonl 和 plan.json 取模型输入，另读上一步锁的原始字节以核摘要。它不读键、旧轨迹、样例答案、标签或统计。父进程负责审计，文件分工不等于操作系统隔离。

## 3　运行规则与计数

12 来源各 2 目标，每题 front 和 near，original 与 neutral 同一位置成对，按原盲表顺序处理 96 个唯一 ID。两条件均从 96 个全新 MASK 开始，严禁重用旧输出或第 48 轮状态。一次只处理一个请求。

使用同一张空闲 A100、现有离线 iLLaDA-8B-Instruct 和 `$A/.local_runs/fixv3_mix_value_only_01/train/TRI/adapter`。按 [既有挂载逻辑](../topicdiag/worker.py) 核验有效层 224，进出张量摘要必须为 `da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510`。使用原 Backend、eval、inference_mode、[run_one](../basediag/run_local.py) 和原 _choose。整幅前向，词表 155136，EOS 2，MASK 5，禁用 0、1、5、6。64 轮按熵升序、位置破同分，前 32 轮各写两位，其余各写一位。不加 floor、early、探针或额外采样。保留所有词元和首 EOS 前未清理文本。无 EOS 时长度记 96 且结构不合格。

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

先在服务器确认同任务未启动、无已有结果分支、无同名工作树或运行目录。用 nvidia-smi 核实共享使用情况，选择一张可用 A100 的实际数字编号 G0，空闲至少 24576 MiB 且无计算进程。磁盘至少留 10 GiB 另加工作树空间。禁止抢占、清卡、杀进程或更改 Git 配置。只允许本会话必要的 SSH 设置。须在可持续的 Bash 会话运行并保存外层日志，持续监控到结束，不能因输出安静重复发起。启动词中的 DOC、TASK_SHA 与现场 G0 先在同一 Bash 导出。

```bash
set -Eeuo pipefail
umask 077
: "${DOC:?}" "${TASK_SHA:?}" "${G0:?}"
export DOC TASK_SHA G0 A=/data/lxy/agent_memory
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
git fetch github refs/heads/research/memory-competition-01-run
test "$(git rev-parse FETCH_HEAD)" = "$DOC"
test "$(git rev-list --parents -n 1 "$DOC")" = "$DOC 9176be466e5aba012090168f70ceec3b8770e26f"
git worktree add --detach "$R" "$DOC"
cd "$R"
test "$(sha256sum competitionrun/TASK.md | cut -d' ' -f1)" = "$TASK_SHA"
LOG=$(mktemp "$A/.local_runs/competition-console.XXXXXXXX")
printf 'LOG=%s\n' "$LOG"
bash competitionrun/execute.sh 2>&1 | tee "$LOG"
```

Python 3.11 和 memory_layers_01/proof/packages.txt 六包锁由入口检查。plan 期间可见 GPU 为空，只有生成子进程按选定 UUID 暴露一张卡。只读检查 W/logs、阶段状态与文件数，不调用子入口，不单独重跑任何阶段。CPU_TESTS.txt 仅为顾问侧冻结回归记录，无需复跑。

## 5　交付与暂停

仅在上一命令返回 0，出现 VERIFIED_LOCAL、W/verified、三锁且数量均正确后继续。检查白名单和隐私范围。仅允许新增 experiment_artifacts/memory_competition_01 下 105 个文件。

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

[deliver.sh](deliver.sh) 先公开回放，提交唯一子 TIP，只向空缺的新分支 research/memory-competition-01 非强制推送。要求提交范围、git archive、远端 FETCH_HEAD、归档字节与公开回放一致。不动运行准备分支或任何历史分支，不推 main 或 Gitee。

## 6　异常与短回执

- 任一非零、摘要不符、对照漂移、已有交付或目录冲突立即停。保留命令、进程、退出码、阶段、原件、日志与现场，报告最短必要错误。断线只查现有进程、锁与远端，禁止重入、补跑、续跑、清理、改脚本或放宽门槛。推送后异常只读查远端，不再次推送。
- 成功只回传 DOC、TIP、FETCH_HEAD、父链、分支与固定链接、任务书及清单和三锁摘要、各阶段起止与退出码、增量与累计请求和前向、设备型号及编号和峰值、原始对照一致数、私有行数、公开文件数、R/W/LOG、偏离。禁止输出猜测的准确率、挑样例或自行判读。
- 最终状态为 MEMORY_COMPETITION_01_WAIT_INDEPENDENT_REVIEW，附 forwards=6144、semantic=NOT_ASSESSED、natural_single=NOT_ESTIMABLE、next_allowed=INDEPENDENT_REVIEW_ONLY。禁止下发后续工作。

## 7　顾问下一轮独立复审，现场不执行

先核提交范围、全部阶段及历史漂移，再逐对重建实际 O/N 和未清理文本。按[原方案第 4 节](../competitiondiag/CURSOR_TASK.md)先独立判读本轮 96 条输出，逐条绑定并固定标签字节摘要，再运行 [score_core.py](../competitiondiag/score_core.py) 与 [check_score.py](../competitiondiag/check_score.py)。已见历史结果，明确非盲。对可用的旧 natural 标签按绑定比较，仍缺的原判单列。不得借旧分数替换任一臂。

唯一主指标为严格正确率 neutral 减 original。12 来源等权，按来源聚类重采样 10,000 次，PCG64 种子 2701。列留一、去 33/50、去 4/7/20、同时去五个来源、前后置、原始短例、纠正目标、两种宽判、合法率与错误去向。工程不合格先停。主差非正为 STOP_NEUTRAL。达到 10 个百分点且所有预设跨来源、稳健性与安全条件通过才为 REPLICATE_ONLY，其余正差 HOLD。5 和 15 个百分点仅作敏感性。另按原规则核对 rival 与 target 及净转移，禁止把严格正确率增加自动解释为竞争机制成立。
