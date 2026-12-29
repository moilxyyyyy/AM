# MEMORY_VALUE_GENERATION_01 正式实验任务书

2026-12-30 · v1.0 · 指定主题、单槽、固定 TRI · 仅推理

**研究问题**　在同一个模型读完全相同的原始对话后，如果只要求写出记忆正文，能否更经常写全事实？如果输出变长，新增文字有没有保留主体、关系、否定、时间及适用条件？

**交接边界**　顾问已完成选题、逐题证据表、代码、统计规则和可离线完成的 CPU 验证。收到用户启动词后，Cursor 读完本文，在服务器完成第 4–6 节。一次启动包含真实分词、两阶段正式推理、私有核验和公开交付。工程通过自动继续，不需要额外 CPU 回执。顾问随后独立完成第 7–8 节。此任务不训练、不另跑 VAL、不取模型生成的候选、不重复采样。

## 1　证据与假设

| 既有结果 | 本轮设计决定 |
|---|---|
| [MIX ValueOnly](../gmem_research/runs/fixv3_mix_value_only_01/REPORT.md) 的词面指标 L 从 0.2254 降到 0.1456。[训练](../gmem_research/src/gmem/mixval/train.py)分别生成适配器，[画布](../gmem_research/src/gmem/mixval/canvas.py)同时改变训练目标、指令并使用 PLAN | 该结果不能回答固定权重下的生成问题。本轮只加载同一个 TRI，沿用 COUNT 单槽，不提供 PLAN |
| [前轮汇总](../localization/TASK.md)中，候选辨认较好仍常写不全。边界干预使合法数组 33→41，严格正确 5→6。[竞争轮](../gmem_research/audits/memory_competition_01/advisor/MEMORY_COMPETITION_01_REVIEW.md)正确 5→9，收益限于两组，原来答另一题的 10 条没有一条转为严格正确 | 保留完整竞争内容、正常 64 轮解码、原始首 EOS 文本。不给正确答案，不提前写入或补全 |
| [定位轮复审](../gmem_research/audits/memory_evidence_localization_01/advisor/REVIEW.md)中 A/C/L 的目标命中为 15/24/30，合法数组 26/36/38，严格正确均为 2/80。139 条残片的首 EOS 在第 61–64 轮才写入 | 停止扩大标记。拆开记录是否有正文、是否切题、是否写全及实际格式。新增固定前八位观察，避免仅从终态倒推原因 |

主假设是 V 相对等长的 B 提高严格正确率，同时增加正文中的必要事实覆盖。第二种结果是释放了文字空间却仍漏掉限定。第三种是残片持续，或者模型根本没有切换输出方式。三者后续处理不同。没有预设任一组有益。

## 2　样本与干预

**版本**　[moilxyyyyy/AM](https://github.com/moilxyyyyy/AM)，准备分支 `research/memory-value-generation-01-ready` 的 REF 见启动词。唯一父为定位轮审计 `99d1eb86fff1d24acb65f8b29212562e17652791`。只新增 valuegen 目录 13 个文件。实际运行提交 DOC 默认等于 REF。新结果分支 `research/memory-value-generation-01`。

**抽样框**　[B13 开发输入](../experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl)按一基行号取 seq。maps/infer.json 以 request_id 连接 57 个不同 group_key，与 freeze/train.jsonl 的 926 行组键无交集。排除 [早期 13 个来源](../basediag/prepare.py)后，保留全部 20 个定位来源，另从剩余 24 个来源人工选 12 个。依据是两题可独立判读、对应明确且先后不重叠的用户轮、无需 H 补实质事实。未用这些新请求的表现选题。保留另外 12 个来源。均来自开发池，可能参与过其他推理，存在近似主题，不声称随机、预训练无污染或独立外部验证。

| 面板 | 来源 | 目标 | 三元组 | 请求 | 用途 |
|---|---:|---:|---:|---:|---|
| 新 | 12 | 24 | 48 | 144 | 唯一主比较，12 个统计单位 |
| 旧 | 20 | 40 | 80 | 240 | 工程复现、历史分层、方向核对，单独列报 |
| 合计 | 32 | 64 | 128 | 384 | 不混池裁决 |

- 新来源为 6、13、18、26、29、31、36、37、40、44、51、56。目标 0 为 9 个请求和 3 个情境或活动，目标 1 全为纠正。早晚与纠正混杂。31/1 明确否认留存要求，不能套用旧题 27/1 的事实。40/1 的规则只限当前决斗。6/0 的引文不当作用户生活偏好。36/0 的家族推测不得升级为正式证明。56/1 要判清撤回方向。
- 旧来源为 1、5、8、10、15、16、19、21、24、27、28、32、38、39、41、46、47、48、52、55。逐行沿用旧题面和必要命题。根据[上轮六次输出](../gmem_research/audits/memory_evidence_localization_01/advisor/target_summary.csv)预分为六次都残片 empty6 共 15 题、有正文但未切题 off 共 7 题、至少一次命中目标 hit 共 18 题。分别 30、14、36 组三元组。历史结果参与分层，易出现回归均值。所有目标均保留。
- [逐题证据表](evidence.tsv)是任务书组成部分，列出 64 个题面、85 个证据下标、必要命题和 192 个判分要点。E 按原始 N 零基计数，含助手轮，取值只指用户发言，不代表最小充分集。中文要点以竖线分隔，不发给模型。表 SHA-256 为 `17d39cf1ce2f655db536e908564fc84f00f0d059b64ae549b5e327278755309f`。

### 2.1　三条件配对

每个来源两题，各做 front 与 near。front 为任务、TOPICS、DATA，near 为任务、DATA、TOPICS。TOPICS 只含一个相同英文题面。DATA 中 O 与 N 完整保留，N 为原始角色和文本，H、D 均空。没有证据标记、行号、另一题提示、候选、答案、历史输出或预填字符。模型读到的定义只含当前这一种输出要求。

| 代号 | 输出要求 | 比较目的 |
|---|---|---|
| A | 原样使用 [PROMPT](../basediag/prepare.py)，输出三字段 JSON 数组 | 与历史 A 对齐，测整体变化 |
| B | 改写输出指令，仍生成 `[value,label,time_scope]`，前两项非空字符串，末项字符串或 null | 控制等长改写下的三字段要求 |
| V | 只生成一条独立记忆正文，纯文本，无数组、外层引号、标签或时间字段 | 时间、条件、否定和关系仍须写进正文 |

**主比较 V−B** 测量等长条件下改变输出要求的实际效果。V−A 测相对既有用法的效果，B−A 测三字段改写的影响。即使字数相同仍有词义、措辞、标点、训练格式熟悉度及输出起始字符的差别，不能把效应拆成纯 JSON 语法成本、标签成本或额外可用位置的单独贡献。

### 2.2　等长规则和公开复核

1. [design.py](design.py)只替换 PROMPT 最后一行的输出子句，前文与末句完全保留。B 有 120 个、V 有 320 个预写组合，按开头、正文要求、约束、结尾的固定笛卡尔积排序。不加填充、不限制输出词数、不增删事实要求。设计摘要 `ae172d9d43e672aed01df7fd69f85191a7f492ee51e571118538d02ac51300a5` 绑定两臂零号组合构造的 jobs、keys 及全部候选，并非现场选定后的 blind 摘要。
2. 在任何前向前，仅用 **1/0 front** 的实际聊天模板和离线分词器计算候选前缀词元数。取 B、V 共同长度中离 A 最近者，等距离取短者，每臂取该长度的首个候选。两者有 A 的长度就立即采用。全局只选一次，context.choice 记录 B、V 零基下标。输入锁另绑定最终请求。没有按目标或输出来优化措辞。
3. 逐条验证 B/V 前缀等长、槽头相同、差异的坐标和词元对模式跨 128 组一致。现场用 offset_mapping 确认全部差异在被替换子句内。逐请求重建聊天模板、COUNT、SLOT 和 96 个 MASK 的起点。A 与 B 的长度差如实报告。公共端可复算选择后的文面、ID、前缀差异和历史 A，真实候选优先次序和字符偏移还依赖本地分词器。
4. 每个请求 ID 为内容后接换行和字符 1 的 UTF-8 SHA-256 前 24 位。组内依 `stamp(["value-order-2701",id])` 排序。stamp 是紧凑、保留 Unicode 的 JSON 的 UTF-8 SHA-256。按旧、新来源顺序，再按目标 0、1 和 front、near 执行。模型无跨请求缓存。A 旧 80 条同时作为历史对照和本轮旧面板基线，不另加请求。

## 3　运行和验收预算

| 阶段 | 范围 | 新请求 | 新前向 | 累计前向 |
|---|---|---:|---:|---:|
| plan | 本地真实分词、全量对齐及封存 | 0 | 0 | 0 |
| pilot | 来源 1、5 的完整 8 组三元组，含 8 个旧 A | 24 | 1,536 | 1,536 |
| rest | 余下 18 个旧来源和 12 个新来源，含 72 个旧 A | 360 | 23,040 | 24,576 |
| export、deliver | 私有复验、公开回放与交付 | 0 | 0 | 24,576 |

- 使用 [本地资产清单](../experiment_artifacts/memory_boundary_01/assets.json)和[包版本](../experiment_artifacts/memory_layers_01/proof/packages.txt)。Python 3.11，iLLaDA-8B-Instruct 加既有 `.local_runs/fixv3_mix_value_only_01/train/TRI/adapter`。逐文件核对权重、配置、分词器与适配器。评估模式、单卡、单请求、无训练。224 层 LoRA 进出都须激活、未合并且挂载摘要一致。pilot 与 rest 分开加载，同一 GPU 指纹。
- [blind_tri.py](blind_tri.py)从 blind 和 plan 获取请求，复用 [run_one](../basediag/run_local.py)。单槽总长度不超 8192，初始 96 个 MASK 5。EOS 2 可选，禁用 0、1、5、6。每轮对未写入位按熵、绝对位置升序排列。前 32 轮各写 2 位，后 32 轮各写 1 位。无早停，无再掩码。总计 36,864 次写入。原文为首 EOS 前解码，不改写失败结果。
- 私有保存每轮首个提交位置的全词表 155,136 个小端 FP32，共 24,576 行约 14.20 GiB。核行摘要、有限性、合法词元 argmax 和熵误差小于 0.0001。公开保存每轮全部待写位置的首选、熵、排序、写入、状态摘要和首行摘要。公开回放不能恢复完整 logits，也不能仅据摘要证明硬件或所有数值。
- [audit_run.py](audit_run.py)验证阶段锁链、写入顺序、状态重建、终态、解码、入口范围和设备记录。旧 A 与[定位轮正式交付](../experiment_artifacts/memory_evidence_localization_01/MANIFEST.sha256)的计划及除 wall 外全部公开轨迹字段必须一致。阶段工程检查通过后直接继续，不根据 pilot 的语义决定去留。锁内计数为累计量。
## 4　Cursor 现场启动

在服务器持久 Bash 会话内，先导出启动词给出的 REF、TASK_SHA、G0。核实没有同任务、已有结果或在途交付。若已有同任务则只读核对，按第 6 节恢复或交付，避免重复执行。仅使用分配给本任务的 A100 编号。允许共享。按实时剩余显存从大到小选一张，平手取候选顺序首张。有正剩余显存即尝试，不查其他 PID，不设利用率或显存下限，不等独占，不清卡。可用余量不保证实际装得下。W 所在盘预留 18 GiB，另计工作树空间。零前向启动问题按第 6 节自行处理。

```bash
set -Eeuo pipefail
umask 077
: "${REF:?}" "${TASK_SHA:?}" "${G0:?}"
export A=/data/lxy/agent_memory
export R=/data/lxy/agent_memory_valuegen01
export W="$A/.local_runs/memory_value_generation_01"
export REF TASK_SHA G0
cd "$A"
case "$(git remote get-url github)" in
 https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
 *) exit 2 ;;
esac
test "$(git remote get-url --push github)" = "$(git remote get-url github)"
test -r "$A/gmem_research/.venv/bin/activate"
test -d "$A/.local_runs"
for f in "$R" "$W"; do test ! -e "$f"; test ! -L "$f"; done
refs=$(git ls-remote --heads github refs/heads/research/memory-value-generation-01)
test -z "$refs"
git fetch github refs/heads/research/memory-value-generation-01-ready
test "$(git rev-parse FETCH_HEAD)" = "$REF"
test "$(git rev-list --parents -n 1 "$REF")" = "$REF 99d1eb86fff1d24acb65f8b29212562e17652791"
git worktree add --detach "$R" "$REF"
cd "$R"
test "$(sha256sum valuegen/TASK.md | cut -d' ' -f1)" = "$TASK_SHA"
```

确认本地环境和当前提交后，在同一会话运行。脚本自动识别实际 DOC，检查本任务目录尚未生成、包版本、离线资产和真实模板。运行期间查看日志、阶段锁及已完成的文件数，不抽看结果选样，不因一段时间没有控制台输出而再次启动。

```bash
cd "$R"
LOG=$(mktemp "$A/.local_runs/valuegen-console.XXXXXXXX")
export LOG
echo "$LOG"
bash valuegen/execute.sh 2>&1 | tee -a "$LOG"
```

## 5　交付

只有全部退出码为 0 且出现 VERIFIED_LOCAL 后才进入本节。确认结果目录只有以下 394 个公开文件。blind.jsonl、plan.json、positions.json、context.json、pilot.json、rest.json、三锁、384 份 runs/ID.json 及 MANIFEST.sha256。清单覆盖除自身外的 393 个文件。不得放入私有行、权重、日志、密钥或额外文件。

```bash
cd "$R"
bash valuegen/deliver.sh 2>&1 | tee -a "$LOG"
```

只允许创建新结果引用。脚本使用期望远端引用不存在的精确租约，禁止覆盖已有分支。实际 DOC 为 TIP 唯一父。推送前后用 git archive 比较全部结果字节并复跑公开验收。核 FETCH_HEAD 等于 TIP。禁止更改准备分支、既有实验分支、main 或其他远端。

## 6　现场自主权与短回执

- 允许适配设备查询、启动路径、环境加载、日志、网络和发布。需要代码修正时可在独立工作树对 execute.sh、deliver.sh、stage_comp.py、blind_tri.py 作最小工程改动，先验证并提交，保留 REF，记录动机、实际 DOC 和差异。不得更改输入、模型、解码、科学验收或评分。顾问提供的是验证过的参考实现。
- 可确认零前向时，若没有存活任务、在途推送或已交付结果，可将本任务失败 W 及日志改名留档，排除故障后从第 4 节运行命令继续，无需重新向顾问申请。不要重复创建 R。没有正剩余显存时可继续查询。设备真实 OOM 按现场事实处理。若已开始前向或进度不明，保留现场，禁止重放已完成样本。仅交付或网络故障时核实已有 TIP、远端与归档后仅恢复缺失的交付步骤。
- 若输入、真实等长匹配、历史对照、挂载或轨迹验收冲突，保留最短错误证据、进度与路径并停下。现场不得用挑样、跳过或放宽条件消除研究异常。
- 成功只报告 REF、DOC、工程修正、TIP、FETCH_HEAD、父链和链接，任务书、MANIFEST、三锁摘要，各阶段 UTC、退出码及请求/前向增量和累计，同卡型号编号、峰值、choice 两个下标、128 组 B 与 V 等长检查、A 等长数及差值、最大画布、80 个历史对照、私有行数、公开文件数、R/W/LOG 和偏离。不要代判、复述生成内容或启动下一轮。

`MEMORY_VALUE_GENERATION_01_WAIT_INDEPENDENT_REVIEW`  
`forwards=24576 semantic=NOT_ASSESSED natural_single=NOT_ESTIMABLE next_allowed=INDEPENDENT_REVIEW_ONLY`

## 7　顾问独立复审与标签封存

1. 从 GitHub 重新取得远端尖端、父链及改动，复审现场修改。核对 394 个文件与清单，独立按原始 O/N 重建 128 组提示、choice、次序及槽起点，复查各组差异。回放 24,576 轮，另与上轮 80 条 A 比较。出现未解决的工程冲突记 ENGINEERING_HOLD，暂缓研究分流。报告区分远端可见事实和服务器回执。
2. [score.py](score.py) 的 reading 模式对每条记录计算 `stamp([id,"natural",tokens[0],texts[0]])`，打散 384 条，隐藏条件、顺序、位置和历史分层。依据原始 O/N、主题、E、必要命题及三项要点逐条读。格式可能暴露条件，且出题与判读人为同一人，不声称双盲。先封存全部新标签、逐题理由及文件 SHA-256，提交独立审计分支并回读，之后才允许聚合、查看历史逐条标签差异及敏感性。即使输出相同也保留独立绑定。
3. 三臂使用同一提取规则。只判首 EOS 前可以独立读出的正文，标签或时间字段不能替正文补事实。能解析为数组且第一项为字符串时，取其解码后的完整第一项。纯文本取完整正文。错误外壳只可去掉明确的包装，取唯一可辨的连续原文，禁止拼接、挑一句、修正或补字。能辨命题但有额外混杂时保留全部实质内容。无命题才把 value 记为空字符串。原始输出永久保留。另列正文外标签或时间字段明显矛盾的例子，不把正文正确等同整条可部署。
4. 每行 JSON 仅含下表字段。相同来源、目标及同文须同判。正文相同而包装不同，语义字段仍同判。要点只给写出的有据命题计分，不给关键词、题面复述、方向相反或靠反向推测得到的内容计分。要点内多项条件缺一不得该点。同义改述允许，人物无需猜测。

| 字段 | 规则 |
|---|---|
| binding、reason、value | 绑定摘要，中文理由含来源/目标、N 下标、原文依据与缺失要点，去首尾空白后的正文 |
| atoms | 按证据表顺序的三个 JSON 布尔值。错题或残片全 false。全 true 仍要检查虚构、目标混合、方向与关系 |
| fact | yes 要求三个要点和必要命题完整、主题唯一、无实质错误。partial 至少有一点且核心方向成立但不完整。no 包括错题、空片、核心颠倒或无要点。确有不可消除的歧义才用 unclear |
| focus | target 为指定主题，rival 为同来源另一题，other 为其他题，mixed 为实质混题，none 为残片，unclear 为无法确定主题 |
| plain | 一条不带包装、标签、时间字段或解释的直接正文。要求非残片且去边空白后与原文相同。答错内容仍可符合纯文本形式 |
| supported_other、wrong_topic、fragment | 均为布尔。wrong_topic 等价于 rival 或 other，supported_other 只在整条有据的错题为真。fragment 等价于 none。错题、残片必为 no |
| omission、invented、stale、repeat | 分记缺必要信息、无据新增、沿用被纠正旧值、重复。单纯遗漏与明确写错分开。yes 可伴随重复 |
| relation、scope、polarity | 明确写错主体或关系、时间或条件范围、否定或纠正方向。可重叠，均与 yes 互斥 |

在已复核的仓库根目录分两次运行。D 指公开结果目录，DOC 用实际运行提交，OUT 为新建审计目录，LABEL_SHA 从首次封存提交回读取值。

```bash
python -B valuegen/score.py reading "$D" "$DOC" "$OUT/reading.jsonl"
```

人工封存、回读后才执行下段。

```bash
python -B valuegen/score.py score "$D" "$DOC" "$OUT/result.json" "$OUT/labels.jsonl" "$LABEL_SHA"
```

## 8　统计与研究裁决

**保留所有请求。** 主终点为正文严格正确率。关键辅助终点为每条已覆盖要点数 units 除以 3，每面板各臂分母分别 144 和 240 个要点。full 指三项均在，不能代替严格正确。残片也计入分母。按原分配比较，不按生成格式、词数或是否命中目标筛样。

- [首路](score.py)调用[既有统计函数](../competitiondiag/score_core.py)。[第二路](second.py)从绑定、原文和标签独立构造同一组统计、转移与分流，核对后才发布。统计复算不消除人工偏差。新旧面板分开，VB 表 V−B，VA 表 V−A，BA 表 B−A。total 与 levels 均按基准、比较的顺序。每个来源先平均两题和两位置的四个配对差，再对来源等权。分组中只对有观测来源等权。
- 每项列两臂分子、分母、来源等权差、来源正零负数、逐来源贡献与留一结果。按来源升序，用 PCG64(2701) 每项从头有放回抽样 10,000 次，每次抽相同来源数，取均差的线性 2.5% 和 97.5% 分位。区间是小样本描述，未作多重检验校正。比例与覆盖率差用百分点，units 的均值、差及区间均须除以 3 才转为覆盖率。
- 报告严格救回、损坏、保持、仍失败及主题转移。分 front/near、目标早晚、纠正与否和旧三层。wide_p 含部分，wide_u 含存疑。另报各错误、正文非空白字符数 chars、首 EOS 前词元 end（无则 96）、short（少于 8）、纯文本 plain 与纯文本且正确 plain_yes。三字段结构 legal 及合法且正确 joint **只比较 B 与 A**。legal 要求首 EOS 存在且为完整三项数组，value 和 label 非空字符串，time_scope 非空字符串或 null。不因 V 仍输出数组而将其语义置零。
- 旧 A 按新标准重判，封存后逐条对照历史判读。解释因剥离元数据、必要性或歧义造成的变化。另报旧 A 沿用原严格标签时 VA、BA 的变化，保持 VB 与正式裁决不变。长度轮原判仍缺，不推补。

### 8.1　有序决策

以下是本轮预定研究门槛，非显著性检验。格式采用度只约束解释，任何分流都要公布全体结果。主门槛 10 个百分点，另报 5、15 点敏感性，只改变严格净增门槛。

1. **FORMAT_HOLD**　新面板 V 的纯正文少于 24/48，或比 B 净增少于 12 条，或 B 合法数组少于 12/48。真实输出形式未充分分开。检查 TRI 固有格式、拒绝和残片。不能据此否定结构负担假设。
2. **STOP_VALUE**　格式条件通过而新面板 V−B 严格差不大于零。停止扩大本版纯正文指令，保留区间与错误分析，不声称等效。
3. **REPLICATE_ONLY**　其余情况下须同时满足下表，才建议另取独立来源复验。未全满足为 **HOLD**。

| 核对项 | 要求 |
|---|---|
| 新面板严格差 | V−B 至少 +10 pp，即净增至少 5/48。5、15 pp 敏感性分别至少 3、8 条。至少 4 个正来源，每次留一后仍大于零 |
| 方向 | 新面板 front、near、早题、晚题分别 V−B 严格差为正。V−A 严格差也为正 |
| 正文与安全 | 新面板 V 相对 B、A 均提高要点覆盖及 wide_u。沿旧、虚构、残片、关系错置、范围错误、否定反向分别均不增加。V 的纯正文且严格正确数须大于 B 的全部严格正确数 |
| 旧面板 | V−B 严格与要点覆盖方向都为正。旧结果只可保留或削弱复验建议，不能把新面板失败升格 |

### 8.2　下一步如何选

- 若效果主要出现在 B−A，先检验指令措辞。若 V−B 跨来源通过复验门槛，后续可在新来源区分取消元数据与取消外壳，不直接换线上格式。
- 若 V 的正文变长、切题增加而严格未过，列出仍缺的时间、归属、否定与条件。若主要是答另一题，优先研究目标选择。若三臂仍多为短片，优先做末段候选演化的受控实验。
- [timeline.py](timeline.py)在封存后按两种方法核对第 1、33、49、56、60、64 轮。对固定槽位 0–7，按轮前已写入值或未写入位的当前首选计 EOS 数和已写数。另列最终首 EOS 的写入轮、该位当轮候选和截断后非 EOS 数。已写或没有最终 EOS 时该位候选为 null。按最终截断位倒查仅作事后描述，不能证明因果。
- 不从本轮推断自主单条更新、真实检索率、架构优劣或联合干预。无论分流如何，不自动启动训练、追加推理或更改正式流程。

## 9　CPU 验证与剩余边界

见 [CPU_TESTS.txt](CPU_TESTS.txt) 和 [tests.py](tests.py)。仓库根目录执行 `CUDA_VISIBLE_DEVICES="" OPENBLAS_NUM_THREADS=1 python -B valuegen/tests.py`。测试使用真实历史输入与轨迹，其他请求用分块模拟分词器和重定位轨迹，另有全词表合成行及模拟判读。模拟 choice、长度、显存与分数都不是本轮模型观察。实际分词器、权重、CUDA、私有行和发布网络只在服务器正式流程验证。当前准备交付不含任何本轮预测。
