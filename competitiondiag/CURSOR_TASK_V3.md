# MEMORY_COMPETITION_01 · 第三次 CPU 材料验证

PREP3　仅修订文本并验证可比性　零模型前向　远端回读后暂停

**现场只执行本文第 5–7 节。** PREP 为启动消息中的唯一准备提交，TASK_SHA 为本文原始字节摘要。CURSOR_TASK.md、CURSOR_TASK_V2.md 和旧测试日志仅用于核对研究定义与历史。本次不得按旧命令执行。

## 1　裁决及执行边界

[第二次交付](https://github.com/moilxyyyyy/AM/tree/085880661bea94be2ddab70dcfe8dc057d7a516f/experiment_artifacts/memory_competition_01_prep2) 的自动状态为 WAIT_TEXT_REVIEW。公开复算得到 48 对全部对齐，前后置共 102 个片段实例均有改动，20,860 个保护词元无 ID 变化。三项 miss 均为零。该记录保持原样。独立文本裁决为 **NEEDS_EDIT**，暂缓 pilot 及正式运行。

问题在于干预是否另添可写入的用户条件、留下问答错位或异常衔接。7/1 将当前推荐的日期条件扩展到讨论中提及的其他书。35/1 问距离却只给方位。45/1 问能否跨河却收到示例句，接着问一条尚未引入的小径。50/1 问移动方向但主要答浪高。其余九组一并作有限文字修订。这些判断均发生在获取任何本轮模型输出之前。

顾问负责材料、代码、冻结、独立复审与研究判断。Cursor 只负责现场离线资产检查、分词、运行冻结代码、发布七文件和远端回读。禁止模型前向、训练、pilot、模型加载执行、GPU 探测、代判、改代码、改候选或启动后续阶段。失败时不放宽约束。全部自动通过后仍需顾问重看最终实际选文。

## 2　冻结依赖与不变量

- BASE 为 `085880661bea94be2ddab70dcfe8dc057d7a516f`，必须是本次 PREP 的唯一父提交。BASE 上第二次交付的 MANIFEST.sha256 文件摘要为 `28e95f15c6755f0584dbb5990d128b6988f4b9ebe20663d7c000ef73e54d2001`。第二次准备任务书摘要为 `3e0e1949d7e9a4f2a402f5fce1e98458b08fcd77de7d033adfbf42ff7f6370f7`。新差异仅限 competitiondiag 内的修改和新增。既有清单和交付全部保留。
- [原始研究方案](https://github.com/moilxyyyyy/AM/blob/0ec21d286d2776cf1243a51c4b154332fd2b120c/competitiondiag/CURSOR_TASK.md) 第 1–4 节继续适用。材料和选择规则以本文及[第二次任务书](https://github.com/moilxyyyyy/AM/blob/5cf0d192b84368ecdc42ea22b3d1e5b3050117a9/competitiondiag/CURSOR_TASK_V2.md)第 3 节为准。评分、统计、后续门限不变。保留去 33、50，去 4、7、20 及去五个来源的敏感性。本次无模型输出，禁止以文本验收分数代替研究结论。
- 来源从 1 起，目标与原始 N 下标从 0 起。原文由 ab_maskfix_b13/infer/inputs.jsonl、memory_topic_recognition_01/free/panel 和 topicdiag/items.tsv 固定。原 TRI 计划与 memory_boundary_01 交叉核对。保留 12 来源 × 2 目标 × front/near 两位置 × original/neutral 两条件，共 48 对、96 个输入。两位置共用改写。保持角色、O、H、D、窗口、未指定 N、目标证据、题面、例外保护文字、模板、头、排序、请求 ID 生成方式不变。不得只跑改动题。

## 3　限定修改范围

下表左列为来源/目标，右列中的 N 为该来源原始对话下标。所有条目均在前两版已允许的范围内。本次替换的是第二版候选库中 15 处的候选，其余 36 处各只允许第二版实选原文。

| 来源/目标 | 仅允许重选的片段与复审要点 |
|---|---|
| 7/1 | N6、7 局部。保留原年份和主角提法，改用书名相似的假例，不得新设筛书约束 |
| 12/1 | N9 以长椅视角承接庭院，避免重复规划第二条小径 |
| 20/0 | N4 用假设举例承接 N5，删除时间指代冲突，不新增用户发帖规则 |
| 23/0、23/1 | 分别 N16、N19。去重复地点，用村庄或山谷承接引语，N17 不动 |
| 25/0、33/0 | 分别 N13、N12。减少步道重复，给后续假设补充具体地物 |
| 35/0、35/1 | 分别 N10、N6。选定石缝条件，院内植树改问位置 |
| 45/0、45/1 | 分别 N16 和 N12、13。湖岛另起话题，桥的描述需引入两岸小径 |
| 50/0、50/1 | 分别 N10、N6。明确小石是追加假设，改问两侧水波差异 |

[scenes.txt](scenes.txt) 的 SHA-256 为 `9717ee92bafe6d970d319b1bdbec3dcd19a908d93202779d820892d79dad740d`。按花括号选项从左到右做笛卡尔积、保序去重，局部候选合计 210,524 个。禁止现场试改、填空白、截断、人工挑选或按匹配结果删题。

## 4　核验和停止条件

1. [panel.py](panel.py) 在两份原始完整聊天渲染中单独替换当前片段。两侧各自要求总长度差零、相交词元绝对下标不变、区间内 ID 有变化、区间外每个 ID、绝对位置和还原字符偏移完全相同。首个双侧都通过的候选才停止。没有合格候选时依次最小化失败侧数、差的绝对值最大值、绝对值之和、候选序号，交回诊断。差值为 neutral 减 original。
2. [inspect_panel.py](inspect_panel.py) 从原文重建，独立枚举、复核所选序号，重新核对组合画布与完整偏移。跨边界词元按相交计，保护文字另逐字核。组合后前缀必须等长，各段绝对位置和正占位数相同，改动限于指定区间且每段有变。禁止以多段差值抵消放行。
3. [precheck.py](precheck.py) 继续锁住原始区间和保护区摘要。已拒绝的诊断行只允许紧邻各边界至多一个词元的差异，深处差异硬停。新增跨版本检查。36 个保留片段双侧仍须匹配，组合后区间内 ID 序列与第二版一致。11 个完全保留的目标共 22 对的 neutral ID、计划行和位置行均须与第二版一致。保留部分漂移按硬错误处理。
4. miss 三数按长度有差的片段、任一侧未通过的片段、组合位置未通过的原始请求计，分母分别 51、51、48，不能相加。任一非零为 NEEDS_EDIT，全部为零仅为 WAIT_TEXT_REVIEW。硬错误不得发布。公开回放无法独立重建现场分词偏移或证明首个合格候选。[CPU_TESTS_V3.txt](CPU_TESTS_V3.txt) 是顾问侧回归记录，含真实历史输入与模拟反例，不能取代现场环境和分词检查。

## 5　Cursor 本次执行 · 独立准备分支，CPU 零前向

先读全书。只运行第 5–7 节指定的准备和归档动作。不得修改任何代码、模板、历史工件、Git 配置或主工作树文件。不得恢复曾被用户删除的进展文档。允许当前会话设置必要的 SSH 环境。提前查同任务进程、工作树和已发布状态，避免重复启动。启动消息给定 PREP、TASK_SHA 后，在同一 Bash 中执行。输出目录冲突先报告，不删除、不复用。

```bash
set -Eeuo pipefail
: "${PREP:?}" "${TASK_SHA:?}"
export PREP TASK_SHA
export A=/data/lxy/agent_memory
export R=/data/lxy/agent_memory_competition01_prep3
export W="$A/.local_runs/memory_competition_01_prep3"
export CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
cd "$A"
case "$(git remote get-url github)" in
 https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
 *) exit 2 ;;
esac
test "$(git remote get-url --push github)" = "$(git remote get-url github)"
test -d "$A/.local_runs"
test -r "$A/gmem_research/.venv/bin/activate"
for f in "$R" "$W"; do test ! -e "$f"; test ! -L "$f"; done
refs=$(git ls-remote --heads github refs/heads/research/memory-competition-01-panel3)
test -z "$refs"
git fetch github refs/heads/research/memory-competition-01-prep3
test "$(git rev-parse FETCH_HEAD)" = "$PREP"
test "$(git rev-list --parents -n 1 "$PREP")" = "$PREP 085880661bea94be2ddab70dcfe8dc057d7a516f"
git worktree add --detach "$R" "$PREP"
cd "$R"
test "$(sha256sum competitiondiag/CURSOR_TASK_V3.md | cut -d' ' -f1)" = "$TASK_SHA"
LOG=$(mktemp "$A/.local_runs/competition-prep3-console.XXXXXXXX")
printf 'LOG=%s\n' "$LOG"
bash competitiondiag/prepare.sh 2>&1 | tee "$LOG"
```

- Python 3.11，使用 `$A/gmem_research/.venv`。六包锁读 `experiment_artifacts/memory_layers_01/proof/packages.txt`。预检调用旧 asset_check，离线读取两套已有基座文件摘要与适配器 CPU 张量，不构建模型，只加载本机 iLLaDA 快速分词器。请预留至少 1 GiB 工作树以外临时空间。无需 GPU 或 G0。
- [prepare.sh](prepare.sh) 调用 `test_cpu.py`，以及 `precheck.py local "$W/public" "$PREP"`、`precheck.py public "$W/public" "$PREP"`。输出限下表。测试中的模拟记录只存临时目录，不能混入交付。候选搜索按完整模板重复分词，运行期间不要重入。
- 正常返回只有 NEEDS_EDIT 或 WAIT_TEXT_REVIEW，均需上传 CPU 证据并停下。前者保留全部未匹配键及各自选中的诊断候选，不得用差一词元等变通方法放行。后者只表示自动位置核验通过。其他异常按第 7 节处理。
- 在本机抽读 7、35、45、50 两方向的实际文本和差值，核文件名和无隐私越界。不得自行选择新文案。若发现异常先保留证据并报告。

| 允许上传的文件 | 内容 |
|---|---|
| edits.json | 51 个来源/原始 N 键，候选序号从 0 起、选中文本、前后置词元差 delta 及两侧 matched |
| blind.jsonl | 96 条仅含 id、n、content 的记录 |
| pairs.json | 48 个外键及来源、目标、位置和改动范围 |
| plan.json | TRI 的 96 个 prefix、headers、eos 和 special |
| positions.json | 48 对长度、片段占位数、每段的绝对词元区间 [起,止)、保护区摘要、逐对状态和三类未匹配清单 |
| report.json | BASE、PREP、代码与资产引用、包版本、状态、零前向声明 |
| MANIFEST.sha256 | 其余 6 文件的原始字节 SHA-256 |

### 发布与回读

仅在准备命令返回 0 且 `$W/verified` 存在时继续。不得自行创建该标记。使用同一 shell，禁止改变量。CPU 预检和发布各执行一次。

```bash
cd "$R"
bash competitiondiag/deliver.sh 2>&1 | tee -a "$LOG"
```

[deliver.sh](deliver.sh) 只允许从 PREP 新增 `experiment_artifacts/memory_competition_01_prep3/` 目录中上表列出的 7 个文件。先核原件、目录、清单，提交唯一子 TIP，检查 git archive 后非强制推送到新分支 `research/memory-competition-01-panel3`。必须 FETCH_HEAD=TIP，远端归档与本机公开目录一致且公开回放成功。不写准备分支。严禁上传私有行、完整日志、权重、密钥及白名单外文件。若推送后回读异常，只读确认远端，不再推送。

## 6　旧判与其他工作隔离

前两轮已回报 Length_Evidence_Audit.zip 及匹配原始 labels.jsonl 缺失。本次保持 MISSING，不重复全盘检索，不重构、不代签、不建审计分支。若获得新的原件线索，只报告来源和摘要，分开处理。缺失影响历史旧判敏感性，不改变本轮输入验收。

## 7　异常和短回执

- 首个非零退出、摘要不符、目录冲突、发现同任务正在运行或远端已有交付时立即停。保留工作树、W、LOG、PID、原命令、退出码及最短必要错误上下文。断线先查进程、started、verified、远端。禁止重入、覆盖、清理、改守卫、改 Git 配置、强推或追加修正提交。只在本机保留完整日志。
- 成功短报 BASE、PREP、任务书 SHA-256、TIP、FETCH_HEAD、分支、固定链接、七文件清单 SHA-256、两脚本起止时间及退出码、三项 miss 计数、未通过片段键和位置 ID 清单所在文件、抽读范围、旧判状态、R/W/LOG 与偏离。工件原文不刷屏。
- 停在 `MEMORY_COMPETITION_01_PREP3_WAIT_ADVISOR`，附 `NEEDS_EDIT` 或 `WAIT_TEXT_REVIEW`，以及 `forwards=0`、`semantic=NOT_ASSESSED`、`natural_single=NOT_ESTIMABLE`、`next_allowed=REVIEW_ONLY`。不得继续运行。
