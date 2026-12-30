# MEMORY_OPENING_01　正文开头形成机制 · 第一阶段正式任务书

2026-12-30 · v1.0 · 仅限固定状态只读诊断 · 210 次前向上限

**授权范围**　用户转交启动词后，由 Cursor 完成第 3–5 节的现场执行和交付。不得续写答案、运行第二阶段、训练、另做推理预检、扩充样本或自行评分。第一阶段内的 root、pilot、rest 是同一批实验的三个工程批次。结束即停，等待长期研究顾问独立复审。历史正文生成的 FORMAT_HOLD 保留。

## 1　版本、对象与不可变条件

仓库 moilxyyyyy/AM。冻结分支 `research/memory-opening-01-ready`，REF 与任务书原字节 SHA-256 由用户启动词给出。REF 唯一父为[上一轮独立终审](https://github.com/moilxyyyyy/AM/commit/de68dd70fb038bdaff7189141a04ec22f507ccd1)，仅新增 opening 下八个文件。DOC 为实际现场代码提交，默认等于 REF。结果 TIP 在新分支 `research/memory-opening-01`，唯一父为 DOC。知识分支和所有历史分支均不写入。

[既有运行](https://github.com/moilxyyyyy/AM/tree/1a18080625491e6a42a904ce0aba30a87c94e59b/experiment_artifacts/memory_value_generation_01)及[逐轮表](../gmem_research/audits/memory_value_generation_01/advisor/rounds.csv)已在父提交。沿用完整 O/N、指定单题、原 V 提示、COUNT 与单槽 96 位、原始 iLLaDA-8B-Instruct、同一 TRI LoRA、原禁词与熵排序。等长 B 和自然 V 的历史记录保留为背景，不重跑 B、旧面板或自然后缀。只取新面板 V 全部 48 条，按 seq 6、13、18、26、29、31、36、37、40、44、51、56，目标 0/1，各 front 后 near。不得按终态筛选。位置从 0 起，轮次从 1 起，状态指该轮写入前。

[panel.py](panel.py)校验旧清单、输入和逐请求摘要，按历史实际提交恢复状态。[check.py](check.py)独立按写入坐标和逐轮键表构造预期，验证全部状态。计划按顺序绑定 210 组请求 ID、状态名和完整画布摘要，固定 SHA-256 为 `65f5d8d2853fb4c504c0ff17e5b76dda78937dd4901d4fa695ba17745208ef07`。历史后续输出、题键和得分不进入模型。复用[原画布构造](../basediag/run_local.py)和[原选择函数](../gmem_research/src/gmem/experiment/h_explore_eval_generate.py)，不调完整生成循环。

## 2　冻结干预

第 40 轮首位 0 仍自由且未被自然选中，第 38–40 轮该位首选为同一个 f，排除 EOS 2 和数组起始 7257，原定单次提交为 EOS。符合者 27 条，按上述来源顺序为 4、3、4、3、2、4、1、0、0、1、4、1。其中 20 条 f=6087，余 7 条来自来源 6 和 26。未触发的 21 条只核 X，保留分配，不填零效应。触发者原定位置均为 24，原始第 40–51 轮依次向 24 至 13 写入 EOS。这是历史一致性断言，任何不符都停，不能重新定义触发。f 是模型已有首选，未认定为有效正文。

| 状态 | 每条独立从对应历史状态复制 | 次数 |
|---|---|---:|
| X | 第 40 轮自然状态，所有请求 | 48 |
| D | X 的位置 24 写 EOS，应精确等于第 41 轮 | 27 |
| F | X 的位置 0 写 f，24 仍为 MASK 5 | 27 |
| FD | X 同时写 0=f、24=EOS，禁止中间重算 | 27 |
| L | 第 52 轮自然状态，13–95 均为 EOS | 27 |
| near | L 仅将 13 恢复 MASK，应精确等于第 51 轮 | 27 |
| far | L 仅将 24 恢复 MASK | 27 |

near 为探针名，与题面放置位置 near 分开。上述状态各调用一次未移位 raw_logits，单条、无缓存、无采样，仅读取预测。禁止在各状态间传递预测或补写位置。除表内坐标外，整个输入保持不变。

| 批次 | 唯一执行内容 | 前向 / 累计 | 私有行 / 累计 |
|---|---|---:|---:|
| root | 全部 X，先通过一致性核验 | 48 / 48 | 1200 / 1200 |
| pilot | 顺序前四个触发请求各 D、F、FD、L、near、far | 24 / 72 | 448 / 1648 |
| rest | 余下 23 个触发请求同序执行 | 138 / 210 | 2576 / 4224 |

首批已计入。每批自动检查通过才继续，同一设备、同一模型会话，不以观察到的效果决定是否运行余批。

## 3　现场准备与启动

先核本任务本地工作树、进程、锁、已交付 ID、远端结果分支。已有记录先按第 5 节处理。仅用本任务已分配的 A100 物理编号，G0 是逗号分隔白名单，不把历史设备号当授权。无从确认分配时先查本地调度记录，仍不清楚则停在零前向。对可用分配卡按剩余显存取最大，正余量就尝试，平手按输入顺序。共享有 OOM 风险，无空卡、低利用率或固定显存门槛，不清卡、不杀他人进程。

从启动词取得 REF 和 TASK_SHA，核实 G0，在持久 Bash 会话运行。下面是默认现场布局，路径变更须在调用前核实。

```bash
set -Eeuo pipefail
umask 077
: "${REF:?}" "${TASK_SHA:?}" "${G0:?}"
export REF TASK_SHA G0
export A=/data/lxy/agent_memory R=/data/lxy/agent_memory_opening01
export W="$A/.local_runs/memory_opening_01" REMOTE=github
cd "$A"
case "$(git remote get-url "$REMOTE")" in
 https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
 *) exit 2 ;;
esac
test "$(git remote get-url --push "$REMOTE")" = "$(git remote get-url "$REMOTE")"
for p in "$W" "$R"; do test ! -e "$p"; test ! -L "$p"; done
test -d "$A/.local_runs"
test -x "$A/gmem_research/.venv/bin/python"
refs=$(git ls-remote --heads "$REMOTE" refs/heads/research/memory-opening-01)
test -z "$refs"
git fetch "$REMOTE" refs/heads/research/memory-opening-01-ready
test "$(git rev-parse FETCH_HEAD)" = "$REF"
test "$(git rev-list --parents -n 1 "$REF")" = "$REF de68dd70fb038bdaff7189141a04ec22f507ccd1"
git worktree add --detach "$R" "$REF"
cd "$R"
test "$(sha256sum opening/TASK.md | cut -d' ' -f1)" = "$TASK_SHA"
df -h "$A/.local_runs"
bash opening/site.sh run
```

[RUNTIME](runtime.py)要求 Python 3.11 与历史 context 的六包版本，隔离导入，禁网络下载。私有目录预留 4 GiB，4224 行约 2.44 GiB。模型文件和 TRI 适配器相对 A 定位，传给加载器的路径必须绝对。实际模板和词元列表逐条精确等于历史计划，224 层 default 激活且未合并，进出状态摘要一致。严禁另跑模型探针或 GPU 烟测。

### 现场核验

- 每次前向前独占写入 W/started 序号，绑定 ID、状态和输入摘要。单槽所有自由位按原规则取首选与熵，禁 0、1、5、6，允许 EOS 2。按熵升序、位置升序排。自然 X/D/L/near 的完整排序、词元、十六进制熵与历史首行摘要精确一致。真实冲突保留首错即停。
- 公开 rank 行为槽内位置、首选 ID、熵 hex、行 SHA-256、EOS 分数、最佳允许非 EOS 的 ID 和分数。私有按排序保存每行 155136 个小端 FP32。现场逐行核全词表 argmax、次选定义、分数、有限性、摘要与双精度熵误差小于 0.0001。最高分并列按最小合法 ID，分差为零单列。公有工件不能替代私有验算。
- 每批有前链锁，含 REF、DOC、计划、累计前向与私有行、阶段文件摘要。脚本自动检查，最终复验私有行并生成 W/verified。禁止看效果挑样、调整阈值或覆盖任何既有工件。

## 4　交付

只交付 experiment_artifacts/memory_opening_01 下七个文件，root、pilot、rest 各一份 .json 和 .lock，加 MANIFEST.sha256。逐一检查允许字段及差异，无额外文件后在原会话执行：

```bash
cd "$R"
bash opening/site.sh deliver
```

[site.sh](site.sh)仅在分离 HEAD 上提交新增结果，提交前后核范围，普通推送到新分支，抓回 TIP 解包比对并执行公共验收。禁止强推、覆盖、合入 main 或改旧研究与审计。私有浮点、日志、权重、令牌、缓存、聊天一律不上传。候选单词元解码只在现场保留，回执可列五个 f 的 ID 与单词元解码，禁止据此评判效果。

回执给出 REF、DOC、TIP、差异及测试、清单与三锁路径和摘要、设备型号与峰值、48/27/10、各批实际前向和总行数、重复缺失、回读结果、未验项。若阻塞给首错、已开始的序号及证据路径，不发全量日志。结束标记 WAIT_INDEPENDENT_REVIEW，第二阶段未批准。

## 5　异常与适配

路径、设备识别、启动、网络和交付允许最小适配，优先环境配置。必要代码变更仅在 REF 后于独立工作树新增线性提交，限 opening/site.sh 与 opening/runtime.py 的现场部分，保留原 REF、实际 DOC 和差异，按影响复测。不得改科学逻辑、名单、状态、模型、解码、证据、预算、计分或门槛。禁止 reset、强推、任意删除。故障保留原件。

仅在确认零前向且没有在途进程后可排障重启，原工作目录原样留档并使用干净入口。任一 started 标记都按可能已前向处理。进度不明先查本任务进程、序号、锁、日志、已交付文件和远端。发生前向后中断、语义或数值冲突均停止并报告，不自动续跑。完成推理后仅修核验或交付。交付失败先查本地 TIP、远端和清单，已有同一结果只做回读，已有不同结果停。不能通过重跑、重复提交、清除锁或重置分支恢复。若需修复已提交后的发布，保持 DOC 与唯一结果提交，按第 4 节同等范围核验和解包回读。

## 6　顾问独立复审规约，Cursor 不执行

先核 BASE→REF→DOC→TIP、差异和所有清单，独立重建全部画布和配对，另路从公开分数重算对照后才比对 [review.py](review.py)。公开复算只确认可见证据。无语义生成，不重判历史答案。CPU 环境及模拟限制见 [CPU_TESTS.txt](CPU_TESTS.txt)。

共同读数只用位置 1–7。每位 g 为 EOS 原始分数减最高允许非 EOS 分数，G 为七位均值，N 为七位首选非 EOS 数。首位与人工编辑位均不计入。每项先请求内配对，再来源内均值，10 个触发来源等权。另列全 48 的触发与未触发明细，不把未触发算零。来源升序，按项重置 PCG64(2701)，同规模有放回抽来源 10000 次，线性 2.5% 和 97.5% 分位，列正零负、全部留一、f=6087 与其他词元分层。2 个来源的其他词元层仅描述。已看开发轨迹选时点，不能确认性外推。

- 唯一主要机制量为 G(FD)−G(D)，即保留原定 EOS 后写首位的效应。同步报告 N 差。对照 F−X、D−X、FD−F、F−D，交互为 (FD−D)−(F−X)。F−D 是联合替换差，不能视作纯推迟效应。
- 后期看 near−L、far−L、near−far 的 G、N，并另列位置 0 的 g、首选与双向翻转。近远同量比较只检验本位置对的差别，EOS 换 MASK 同时改变信息可见性。若近远 G 差 ≤−0.5、至少 8 来源下降、留一均负且 N 差正，记录边界位置线索。不能声称 EOS 唯一病因。
- 主量 ≤−0.5、至少 8/10 来源严格下降、任一留一仍负、N 差均值为正，四项同时成立仅进入下一步讨论。若去掉任一来源，或任一 f 词元组后主量均值不再为负，列 HOLD 和分层反例，不自动放行。主量未过而仅 F−X 改善时，结合 FD−F 与交互讨论位置竞争。仅近远过线则转议边界。两组均弱则停止扩大当前时点。冲突、关键证据缺失或双路不符先暂停核验。局部预测不证明最终事实收益、首位优于任意非 EOS 位置或架构优劣。任何结果均不得执行第二阶段。
