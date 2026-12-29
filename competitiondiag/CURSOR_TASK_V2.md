# MEMORY_COMPETITION_01 · 第二次 CPU 准备任务书

2026-12-29　PREP2　仅核验修订输入，零前向，回读后交顾问复审

**本次只执行本文第 5–7 节。** 启动消息的 PREP 指本版固定提交，TASK_SHA 是本文件的原始字节 SHA-256。旧版 CURSOR_TASK.md、CPU_TESTS.txt 留作历史记录，禁止按旧版执行。启动词与本文不符即停。

## 1　研究问题与首轮裁决

给定同一份旧记忆 O、同一目标与近期对话 N 中的原始目标证据，把另一项真实更新及相关复述改成同语言、同词元位置的非个人材料，能否提高指定目标的完整写入率？当前只判断对照是否成立。上轮 MEMORY_BOUNDARY_01 维持 HOLD。本轮没有新回答，不能判定事实竞争、模型能力或训练方向。

[第一版 CPU 交付](https://github.com/moilxyyyyy/AM/tree/e90973a8fd9aa5514cb1e62261c4b2e7e10f3ed1/experiment_artifacts/memory_competition_01_prep) 已通过公开工件核对，材料为 NEEDS_EDIT。19 个片段少 1–16 个词元，影响 13 个目标。另有来源/目标 4/0、7/1、42/0 的总长相同但保护区发生变化。按片段对齐后再比保护区，12/1、23/1、45/1 同时有长度与边界问题。48 对中只有 16 对通过，12 个来源均未保全两个目标。禁止只取通过的子集。第一版遇首个等长候选即停，组合后能发现越界却不会回溯，本次改变搜索和验收顺序。

## 2　固定依赖和分工

- 唯一父提交 BASE 为 `e90973a8fd9aa5514cb1e62261c4b2e7e10f3ed1`。首版清单 SHA-256 为 `1245566864871783a4e7aba172e8054949a71fc818ae8b4c47c3dc0b34737439`。PREP 相对 BASE 仅在 competitiondiag 内新增或修改文件。保持已有分支、工件、样本顺序和评分程序。
- 研究定义沿用[原方案](https://github.com/moilxyyyyy/AM/blob/0ec21d286d2776cf1243a51c4b154332fd2b120c/competitiondiag/CURSOR_TASK.md)第 1–4 节，包括第 2.1 节的题键和逐题例外。第 2.2 节的材料、选择规则与验收按本文替换。原始 P 为 memory_topic_recognition_01/free 下的 panel 与 TRI 计划，必须与 memory_boundary_01 交叉一致。原始 N 取 ab_maskfix_b13/infer/inputs.jsonl。来源编号从 1 起，目标及原始 N 下标从 0 起。锁定 12 来源 × 2 目标 × front/near 两位置 × original/neutral 两条件，共 96 条、48 对。每个目标两位置共用同一份改写。不得改角色、题目、目标证据、O、其他 N、窗口、指令、聊天模板、COUNT/SLOT 头、长度阈值或解码规则。
- 顾问负责材料、实现、独立复审、统计与下一次是否授权。Cursor 负责现场资产、真实分词、执行已冻结程序、检查交付范围、发布与回读。禁止加载模型执行推理、训练、pilot、GPU 探测、改代码、代判、抽样删题或启动下一阶段。即便自动核验全通过也暂停。

## 3　新材料和选取规则

1. [scenes.txt](scenes.txt) 的 SHA-256 为 `f5cdb2d574ccf01d3294c35abf57788425672fcc0e97f757f9f6d2f3e11a3e3c`。51 处保留 26 处首版选文，另 25 处为首版 19 处长度失败及来源/N 键 4/11、7/6、12/9、42/10、42/11、45/13。按花括号选项从左到右做笛卡尔积，保序去重。共 184,754 个局部候选，逐段选择。禁止临场改写、裁剪、填空白或添加特殊词元。
2. [panel.py](panel.py) 仅替换当前片段，在两份原始完整聊天渲染中测量。每侧均须总长度差为零、与片段相交的词元占据同一组绝对下标、区间内 ID 序列有变化、区间外每个 ID、绝对序号与还原后的字符偏移一致。跨边界词元按相交计，区间外字符另做逐字检查。等长越界继续搜索，首次双侧全部通过才停止。穷尽时按失败侧数、两差绝对值最大值、绝对值之和、候选序号依次最小化，只作诊断。差值为 neutral 减 original。
3. [inspect_panel.py](inspect_panel.py) 使用另一份坐标与独立枚举，解析实际 DATA、核对原始 O/N 及题键、重选候选，再用真实分词核验全部组合。必须逐片和组合同时通过。两侧前缀等长、占位数正且一致、绝对词元区间相等、保护区 ID 及还原偏移逐项一致。禁止用相反长度差抵消。
4. [precheck.py](precheck.py) 额外锁住首版原始区间及保护区摘要、逐对核长度差加和、拒绝照抄原始计划。精确对要求每段有变动且改动完全限于指定区间。已拒绝的诊断对也要核区间之间的词元序列，仅诊断时容纳每个相邻边缘至多一个词元的差异，更深的改动报 PROTECTED_GAP 硬停。此例外永远不能用于放行。公开回放不重建真实词元偏移，无权替代现场核验。

## 4　验收与证据边界

- 终端 miss 三数依次为非零长度差片段数、任一侧未通过的片段数、组合后位置未通过的原始请求数。前两项按 51 个来源/N 键计，第一项包含在第二项中。第三项按 48 个 original ID 计。三项不可相加。任一非零为 NEEDS_EDIT。三项全零仅为 WAIT_TEXT_REVIEW。硬错误一律不继续。
- [CPU_TESTS_V2.txt](CPU_TESTS_V2.txt) 记录顾问侧公开数据和模拟测试。测试覆盖首版 32 个失败请求、等长越界、仅一侧失败、保护区反例、历史 TRI 48 条轨迹及模拟评分。顾问环境不含现场真实分词器，测试输出的 Python 和 NumPy 版本不替代现场锁。
- 收到远端七文件后顾问逐题审阅 24 组两种位置，检查语言、对话衔接、新事实、引语、假设、残余线索、答案泄漏及目标损伤。4、7、20 的共享线索等限制保留。合格也须另行授权才可开展后续实验。语义判读、96 条标签冻结和双路统计均不在本次执行范围。

## 5　Cursor 本次执行 · 独立准备分支，CPU 零前向

先读全书。只运行第 5–7 节指定的准备和归档动作。不得修改任何代码、模板、历史工件、Git 配置或主工作树文件。不得恢复曾被用户删除的进展文档。允许当前会话设置必要的 SSH 环境。提前查同任务进程、工作树和已发布状态，避免重复启动。启动消息给定 PREP、TASK_SHA 后，在同一 Bash 中执行。输出目录冲突先报告，不删除、不复用。

```bash
set -Eeuo pipefail
: "${PREP:?}" "${TASK_SHA:?}"
export PREP TASK_SHA
export A=/data/lxy/agent_memory
export R=/data/lxy/agent_memory_competition01_prep2
export W="$A/.local_runs/memory_competition_01_prep2"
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
refs=$(git ls-remote --heads github refs/heads/research/memory-competition-01-panel2)
test -z "$refs"
git fetch github refs/heads/research/memory-competition-01-prep2
test "$(git rev-parse FETCH_HEAD)" = "$PREP"
test "$(git rev-list --parents -n 1 "$PREP")" = "$PREP e90973a8fd9aa5514cb1e62261c4b2e7e10f3ed1"
git worktree add --detach "$R" "$PREP"
cd "$R"
test "$(sha256sum competitiondiag/CURSOR_TASK_V2.md | cut -d' ' -f1)" = "$TASK_SHA"
LOG=$(mktemp "$A/.local_runs/competition-prep2-console.XXXXXXXX")
printf 'LOG=%s\n' "$LOG"
bash competitiondiag/prepare.sh 2>&1 | tee "$LOG"
```

- Python 3.11，使用 `$A/gmem_research/.venv`。六包锁读 `experiment_artifacts/memory_layers_01/proof/packages.txt`。预检调用旧 asset_check，离线读取两套已有基座文件摘要与适配器 CPU 张量，不构建模型，只加载本机 iLLaDA 快速分词器。请预留至少 1 GiB 工作树以外临时空间。无需 GPU 或 G0。
- [prepare.sh](prepare.sh) 调用 `test_cpu.py`，以及 `precheck.py local "$W/public" "$PREP"`、`precheck.py public "$W/public" "$PREP"`。输出限下表。测试中的模拟记录只存临时目录，不能混入交付。候选搜索按完整模板重复分词，运行期间不要重入。
- 正常返回只有 NEEDS_EDIT 或 WAIT_TEXT_REVIEW，均需上传 CPU 证据并停下。前者保留全部未匹配键及各自选中的诊断候选，不得用差一词元等变通方法放行。后者只表示自动位置核验通过。其他异常按第 7 节处理。
- 在本机抽读 4、7、20、42 两方向的实际文本和差值，核文件名和无隐私越界。不得自行选择新文案。若发现异常先保留证据并报告。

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

[deliver.sh](deliver.sh) 只允许从 PREP 新增 `experiment_artifacts/memory_competition_01_prep2/` 下表列 7 个文件。先核原件、目录、清单，提交唯一子 TIP，检查 git archive 后非强制推送到新分支 `research/memory-competition-01-panel2`。必须 FETCH_HEAD=TIP，远端归档与本机公开目录一致且公开回放成功。不写准备分支。严禁上传私有行、完整日志、权重、密钥及白名单外文件。若推送后回读异常，只读确认远端，不再推送。

## 6　旧判与其他工作隔离

首轮已回报 Length_Evidence_Audit.zip 及匹配原始 labels.jsonl 缺失。本次保持 MISSING，不重复全盘检索，不重构、不代签、不建审计分支。若获得新的原件线索，只报告来源和摘要，分开处理。缺失影响历史旧判敏感性，不改变本轮输入验收。

## 7　异常和短回执

- 首个非零退出、摘要不符、目录冲突、发现同任务正在运行或远端已有交付时立即停。保留工作树、W、LOG、PID、原命令、退出码及最短必要错误上下文。断线先查进程、started、verified、远端。禁止重入、覆盖、清理、改守卫、改 Git 配置、强推或追加修正提交。只在本机保留完整日志。
- 成功短报 BASE、PREP、任务书 SHA-256、TIP、FETCH_HEAD、分支、固定链接、七文件清单 SHA-256、两脚本起止时间及退出码、三项 miss 计数、未通过片段键和位置 ID 清单所在文件、抽读范围、旧判状态、R/W/LOG 与偏离。工件原文不刷屏。
- 停在 `MEMORY_COMPETITION_01_PREP2_WAIT_ADVISOR`，附 `NEEDS_EDIT` 或 `WAIT_TEXT_REVIEW`，以及 `forwards=0`、`semantic=NOT_ASSESSED`、`natural_single=NOT_ESTIMABLE`、`next_allowed=REVIEW_ONLY`。不得继续运行。
