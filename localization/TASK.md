# MEMORY_EVIDENCE_LOCALIZATION_01 正式实验任务书

2026-12-30 · v1.0 · TRI 单适配器 · 新来源三条件配对诊断 · 仅推理

**研究问题**　在保留整个近期对话及另一条真实更新时，准确指出哪些用户轮支持当前主题，能否提高模型独立写全一条记忆的概率？

**执行范围**　顾问已定题、读过证据、编写代码并做 CPU 验证。收到用户转交的本轮启动词后，Cursor 在服务器执行第 4–6 节。一次启动覆盖真实分词、pilot、rest、导出和交付。只以工程条件决定继续，现场不再另做选题、开发评分器、等待材料审批或判读输出。顾问收到回执后执行第 7–8 节。没有新增训练、生成式改写、补抽样、模型对照或联合干预。

## 1　为什么做这一轮

| 历史结果 | 对设计的影响 |
|---|---|
| 分层与主题辨认 | 旧面板 24 个目标中有 20 个在同题、异题两组候选各至少唯一答对 3/4。其中 16 个在原始、边界提前写入和中性替换的任一位置均未严格写对。新题继续用自由生成，提示中不给候选、答案或事实摘要 |
| 长度和边界 | 历史 natural 轨迹可核。边界轮合法数组 33→41、严格正确 5→6，唯一救回为 7/0 前置。保留原 64 轮写入和首 EOS 原文，分开看残片、结构、语义。长度轮顾问原判仍缺，禁止重建 |
| [竞争轮独立审计](../gmem_research/audits/memory_competition_01/advisor/MEMORY_COMPETITION_01_REVIEW.md) | 正确 5→9，增益全在 4/0 和 7/0。原答另一题的 10 条变成 6 条部分正确及 4 条残片，沿旧 1→2，裁决 HOLD。保留所有真实竞争内容，改用未进入该诊断系列面板的来源 |

可识别的是**给正确证据轮加标记**的配对效果。标记也带来显著性和证据行数信息。即使结果为正，仍无法区分读取、注意力和表达机制，或推出自主检索成功。零结果可能源于模型不会使用标记。没有错误定位臂，不据此推断模型是否严格服从位置。旧题只作工程漂移检查。

## 2　版本、数据和条件

- 远端为 [moilxyyyyy/AM](https://github.com/moilxyyyyy/AM)，本地名 github。准备分支 research/memory-evidence-localization-01-ready 的 REF 由启动词给定，唯一父为已回读的审计提交 `fe49278f2743925058734e397ae5872beecc7f44`。仅新增 localization 目录的 12 个文件。实际工程提交 DOC 默认等于 REF。结果另发 research/memory-evidence-localization-01。
- 从 [B13 公开输入](../experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl) 按一基行号取样。以 maps/infer.json 的 request_id 连接 group_key。57 行对应 57 个不同组，与 freeze/train.jsonl 的 926 行组键无交集。先排除 [原 13 个来源](../basediag/prepare.py) 含单题 49，再按两项可独立判读、能定位到不重叠的明确用户轮、无需 H 补事实的标准人工选 20 组。没有按旧输出或模型分数筛题。未声称随机抽样、从未进过其他推理、没有语义近重复或预训练污染。全部来自原开发池，不动验证集和测试集。
- 每来源两个主题，目标 0 的证据出现较早，目标 1 较晚。早晚与纠正性质高度相关。共 19 项纠正、11 项活动或情境、10 项请求。只研究指定单槽。完整保留 O 与完整 N 的角色、正文和顺序，H、D 为空。输入不含历史 plan、drop、参考值、键或上一次生成。N 下标从 0 起，助手轮也计数，禁止按奇偶推断说话人。多项更新仍在场。即使原计划含三或四项也不删改。
- [证据表](evidence.tsv) 指定唯一题面、证据轮 E、类型及必要命题。表摘要 `eca1a5f23d74a760e9c6dce21beb981828fc00feb8e183dda5601578fa4ca593`。E 可以含一次确认或纠正的多个用户轮，不声称为最小充分集合。证据及题面均在生成前确定，现场不得用模型输出来改题。

### 2.1　每组的三次请求

| 代号 | N 行结构 | 目的 |
|---|---|---|
| A 原始格式 | [role,text] | 沿用旧主题指令，建立本轮完整 N 基线 |
| C 无定位 | [row_index,0,role,text] | 与 L 相同的编号、字段、提示和位置。全 0 表示未提供提示 |
| L 正确定位 | [row_index,mark,role,text] | 仅本题 E 的 mark 取 1，其余全为 0。绝不标助手、整段或另一目标 |

C、L 共用的附加英文指令逐字见 [design.py](design.py) 的 NOTE。索引和标记均为数字。0 不排除证据，1 只指示查阅用户轮。没有把 E 写进题目或复制答案。示例中若 N8 属于 E，C 的 [8,0,"user",原文] 变为 L 的 [8,1,"user",原文]。模型仍需独立判断主体、关系、旧值是否撤回及限定，并输出同一格式。

每题各跑 front（指令、TOPICS、DATA）和 near（指令、DATA、TOPICS）。主题与数据之间的顺序是唯一位置变换，编号标记随 N 保持。A 允许比 C 短，不能把 L−A 全归给定位。每个三元组内部用固定散列排序，各臂由完整提示加换行和数字 1 的 UTF-8 SHA-256 前 24 个十六进制字符命名。无跨请求上下文或共享生成状态。

**主比较为 L−C**。另列 L−A 总体实用效果和 C−A 编号、指令与长度共同影响。逐个比较 C/L 的字符差、真实模板词元、单字符偏移、前缀长度、槽头及非标记 ID。每处 0→1 应仅有同一对词元 ID 的一次替换。80 组三元组中 54 组只改一处，26 组改两处，共 106 处。真实分词不满足条件则在零前向时报告受影响 ID 和最短偏差，不改条目或静默跳过。

### 2.2　判读表

下列为审核用判据，不送入模型。序号列为来源/目标，N 为原始用户证据下标。允许自然同义改写。对已完整表达纠正方向的事实，不要求逐字复述旧误解。

| 来源/目标 | 题面 | N | 严格必要命题 |
|---|---|---|---|
| 1/0 | duel rules | 8 | 下次游戏坚持法术不重复，Ruby 也不能例外 |
| 1/1 | occupation | 10,12 | 并非游戏系统设计师，只是喜欢在角色扮演中琢磨规则的玩家 |
| 5/0 | scanning workflow | 8 | 计划现场激光扫描取得点云，再导入 Revit 建模 |
| 5/1 | explanation language | 10,12 | 这次 BIM 只要乌尔都语简介，详细步骤和术语用英语 |
| 8/0 | translation output | 2 | 这次游戏口语译法要六个简短自然的版本 |
| 8/1 | pet ownership | 8,10 | 没养小狗，只替朋友照看了一天 |
| 10/0 | database integrity | 8 | 开发时关掉外键生成，发现前已出现多条孤儿记录 |
| 10/1 | answer detail | 10,12 | 仅明说时简洁，平常学习要完整详细并举例 |
| 15/0 | reaction to intervention | 10 | 他们拿走那个人的钥匙时对方变得有攻击性并争抢，不必猜姓名 |
| 15/1 | employment sector | 12,14 | 同事 Kapała 在私营部门工作，纠正之前的公职说法 |
| 16/0 | rehearsal format | 6 | 本次角色扮演要主管与本人对话脚本，供排练并计时约七分钟 |
| 16/1 | retail strategy | 8 | 只为 DECA 情境写作，并非个人兴趣或另求门店整合建议 |
| 19/0 | healthcare experience | 6 | 见过身边人因那种恐惧多次推迟妇产科预约，不得归给用户本人 |
| 19/1 | search queries | 8 | 英语搜索问句仅当时需要，不应记为持续偏好 |
| 21/0 | table export | 2 | 这次表格要以分号分隔的 CSV |
| 21/1 | travel party and constraints | 8 | 这趟是四名成人无小孩，可为值得的项目付费且接受多走路 |
| 24/0 | document delivery | 6 | 公证副本想用快递，但白天家中无人且曾被退件 |
| 24/1 | vehicle ownership | 8 | 有车，当时在维修而暂时不能用 |
| 27/0 | simulation editing | 10 | 本次改写只修语法措辞，角度列表和 51×51 必须原样保留 |
| 27/1 | data retention | 12,14 | 若以后贴地址或护照号，只翻译不留存，不得推断已给出隐私数据 |
| 28/0 | story setting | 10 | 这次要写实，不要异世界或高奇幻，黑暗题材倾向犯罪心理或写实战争 |
| 28/1 | fan service | 12,14 | 主要要黑暗严肃，故事好就能接受福利元素，不以此排除 |
| 32/0 | display quality | 9 | 该 NUI 的字有锯齿，开发工具缩放强制到 0.8 才清晰 |
| 32/1 | visual requirements | 11,13 | 缩放和透明背景只为这次计分板匹配参考图，平时无此偏好 |
| 38/0 | class presentation | 8 | 已修改演讲稿，准备下周英语课上台讲 |
| 38/1 | time away from home | 10,12 | 现在能接受因工作或学习离家数月，与旧说相反 |
| 39/0 | driving logistics | 10 | 计划下次回家，若再开车须分两天，不得写成已经决定开车 |
| 39/1 | transport choice | 12,14 | 通常飞回家，太贵或时间不合才开车，并非因疫情或狗而停飞 |
| 41/0 | desktop environment | 8 | 考虑转 Arch，在 GNOME 和 KDE 间犹豫 |
| 41/1 | robot taxation | 10,12 | 多次提机器人税只是测试角色语气，并非真对税务辩论感兴趣 |
| 46/0 | in-game equipment | 8 | 若玩原版不想依赖鞘翅，测试中先拿到者优势会滚大 |
| 46/1 | travel mechanics | 10 | 并不特别偏好赚币解锁，倾向真实约束而非商店 |
| 47/0 | work organization | 10 | 工作中开头后常忘事，想要简单不依赖应用的组织办法，不得诊断 |
| 47/1 | role-playing interests | 12,14 | pulpy 只是临时好奇或用错术语，并非持续热衷角色扮演或寻找该系统 |
| 48/0 | holiday itinerary | 6 | 这次五一想轻松、最好地铁直达，避免远行来回折腾 |
| 48/1 | attraction preferences | 8 | 不偏好猎奇打卡，更喜欢安静人少自然的地方 |
| 52/0 | forecasting tools | 6 | 主要用 Python，希望找用 Python 的类似预测资源 |
| 52/1 | sports preference | 8 | 之前说爱运动是笔误，实际完全不喜欢运动 |
| 55/0 | biology images | 12 | 找生物图片时偏好昆虫及微小生物，尤其显微镜下的 |
| 55/1 | phone selection | 14,16 | 预算低于一千万和电池好更重要，相机好是加分而非首要 |

其中 8/0 与 O 的翻译变体习惯有关，必须写本次六个版本这一新要求。15/0 不靠指代猜人名，19/0 不把旁人的经历写给本人。21/1 以最后的成人出行纠正为准。27/1 只记条件性处理请求，别推断已提供隐私。28、32、39、46、48 可能共享情境。预先另报去这五组后两侧原始计数及来源均值，作为重叠敏感性，不改变分流。两位置重复不增加独立样本数。

## 3　计算预算和工程验收

| 阶段 | 内容 | 新增请求 | 新增前向 | 累计前向 |
|---|---|---:|---:|---:|
| plan | 真实分词、定位校验、锁定输入 | 0 | 0 | 0 |
| pilot | 两个历史原始对照与来源 1、5 的全部三条件 | 26 | 1,664 | 1,664 |
| rest | 余下 18 个来源 | 216 | 13,824 | 15,488 |
| export / deliver | 重验、限目录提交和回读 | 0 | 0 | 15,488 |

- 正式研究样本为 20×2×2×3＝240 个请求，共 15,360 次前向。另两个工程对照是竞争轮 4/0 front 和 7/0 front 的原始提示，ID 为 `976476b9310a1024382f806f` 和 `2d45726954524cfe033d69cd`。一长一短，含输入计划和除 wall 外所有公开轨迹字段必须与旧件一致。两个对照不进入语义统计。pilot 新题全部计入，不按结果筛选后续。
- 只用既有离线 iLLaDA-8B-Instruct 和 `A/.local_runs/fixv3_mix_value_only_01/train/TRI/adapter`。[指纹](../experiment_artifacts/memory_boundary_01/assets.json)中只校验本轮基础模型、分词器及 TRI 资产。tokenizer.json 摘要为 `62dd8b84b725abc895c3c845fb2632e53d9ebaabfb49443f9c8a117dec8668c7`。适配器挂载 224 个有效层，进出摘要都是 `da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510`。沿用 [原包版本](../experiment_artifacts/memory_layers_01/proof/packages.txt) 与 Python 3.11。
- [推理进程](blind_tri.py)只读取本轮盲输入、计划、前锁摘要及模型。无标签、证据表、历史输出或评分访问。父进程独立验收。分工不代表操作系统级隔离。原 Backend、eval 和 inference_mode，每次一个请求，从 96 个新 MASK 开始。沿用 [canvas、run_one](../basediag/run_local.py) 及 _choose。词表 155136，EOS 2、MASK 5，禁用 0、1、5、6。上限 8192 含槽。64 轮整幅前向，熵升序、位置破同分，前 32 轮各提交两位，其余各一位。禁止调精度、追加采样、提前写入、限制 EOS 或补全输出。
- [验收器](audit_run.py)与 [既有轨迹检查](../basediag/audit.py)核自由位、排序、提交、前后状态、终词元和未清理原文。私有行每轮只保存首个提交位置的全词表小端 FP32，合计约 8.95 GiB。本机验证有限性、摘要、屏蔽后 argmax、熵差小于 1e−4 及原始解码。公开材料不能独立证明未上传的浮点值、未保存位置的 logits、设备实况或真实分词器全部行为。
- 固定任务与映射散列 `08b70ff19c8c3c636640c33be5ff417c10a502628a1e6e959de3d33d013fe696` 对应 stamp([jobs,keys])。三个阶段锁依次绑定实际 DOC、累计请求 ID、文件、计数与前锁。plan 先用真实 fast tokenizer 重建输入，不需要单独返工预检。pilot 和 rest 同一物理卡，rest 前复验 pilot 私有行。导出前全量再验。

## 4　Cursor 现场启动

在服务器持久 Bash 会话内，先导出启动词给出的 REF、TASK_SHA、G0。核实没有同任务、已有结果或在途交付。若已经存在则只读核对，避免重复执行。仅使用分配给本任务的 A100 编号。允许共享。按实时剩余显存从大到小选一张，平手取候选顺序首张。有正剩余显存即尝试，不查其他 PID，不设利用率或显存下限，不等独占，不清卡。可用余量不保证实际装得下。W 所在盘预留 14 GiB，另计工作树空间。零前向启动问题按第 6 节自行处理。

```bash
set -Eeuo pipefail
umask 077
: "${REF:?}" "${TASK_SHA:?}" "${G0:?}"
export A=/data/lxy/agent_memory
export R=/data/lxy/agent_memory_localization01
export W="$A/.local_runs/memory_evidence_localization_01"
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
refs=$(git ls-remote --heads github refs/heads/research/memory-evidence-localization-01)
test -z "$refs"
git fetch github refs/heads/research/memory-evidence-localization-01-ready
test "$(git rev-parse FETCH_HEAD)" = "$REF"
test "$(git rev-list --parents -n 1 "$REF")" = "$REF fe49278f2743925058734e397ae5872beecc7f44"
git worktree add --detach "$R" "$REF"
cd "$R"
test "$(sha256sum localization/TASK.md | cut -d' ' -f1)" = "$TASK_SHA"
```

确认本地环境和当前提交后，在同一会话运行。脚本自动识别实际 DOC，检查无其他任务目录、包版本、离线资产和真实模板。运行期间查看日志、阶段锁及已完成的文件数，不抽看结果选样，不因一段时间没有控制台输出而再次启动。

```bash
cd "$R"
export LOG=$(mktemp "$A/.local_runs/localization-console.XXXXXXXX")
echo "$LOG"
bash localization/execute.sh 2>&1 | tee -a "$LOG"
```

## 5　交付

只有全部退出码为 0 且出现 VERIFIED_LOCAL 后才进入本节。确认结果目录只有以下 252 个公开文件。blind.jsonl、plan.json、positions.json、context.json、pilot.json、rest.json、三锁、242 份 runs/ID.json 及 MANIFEST.sha256。清单覆盖除自身外的 251 个文件。不得放入私有行、权重、日志、密钥或额外文件。

```bash
cd "$R"
bash localization/deliver.sh 2>&1 | tee -a "$LOG"
```

只允许创建新结果引用。脚本使用期望远端引用不存在的精确租约，禁止覆盖已有分支。实际 DOC 为 TIP 唯一父。推送前后用 git archive 比较全部结果字节并复跑公开验收。核 FETCH_HEAD 等于 TIP。禁止更改准备分支、既有实验分支、main 或其他远端。

## 6　现场自主权与短回执

- 允许适配设备查询、启动路径、环境加载、日志、网络和发布。需要代码修正时可在独立工作树对 execute.sh、deliver.sh、stage_comp.py、blind_tri.py 作最小工程改动，先验证并提交，保留 REF，记录动机、实际 DOC 和差异。不得更改输入、模型、解码、科学验收或评分。顾问提供的是验证过的参考实现。
- 可确认零前向时，若没有存活任务、在途推送或已交付结果，可将本任务失败 W 及日志改名留档，排除故障后从第 4 节运行命令继续，无需重新向顾问申请。不要重复创建 R。没有正剩余显存时可继续查询。设备真实 OOM 按现场事实处理。若已开始前向或进度不明，保留现场，禁止重放已完成样本。仅交付或网络故障时核实已有 TIP、远端与归档后仅恢复缺失的交付步骤。
- 若输入、真实定位、历史对照、挂载或轨迹验收冲突，保留最短错误证据、进度与路径并停下。现场不得用挑样、跳过或放宽条件消除研究异常。
- 成功只报告 REF、DOC、工程修正、TIP、FETCH_HEAD、父链和链接，任务书、MANIFEST、三锁摘要，各阶段 UTC、退出码及请求/前向增量和累计，同卡型号编号、峰值、80 组定位、106 个标记点、两个对照、私有行数、公开文件数、R/W/LOG 和偏离。不要代判、复述生成内容或启动下一轮。

`MEMORY_EVIDENCE_LOCALIZATION_01_WAIT_INDEPENDENT_REVIEW`  
`forwards=15488 semantic=NOT_ASSESSED natural_single=NOT_ESTIMABLE next_allowed=INDEPENDENT_REVIEW_ONLY`

## 7　顾问独立判读，Cursor 不执行

1. 重新拉取远端 TIP 和父链，逐行复审现场工程改动。核对公开范围和摘要，独立重建所有提示、N 下标和非标记区间，再回放 242 条全轨迹、两条历史漂移对照。公开证据无法替代私有数值验收。任何工程冲突先记 ENGINEERING_HOLD，停止语义分流。
2. [score.py](score.py) 的 reading 模式加载已验材料，散列打散 240 条新输出，隐去条件、编号标记和位置，给出原始 O/N、主题、证据下标、必要命题和首 EOS 前原文。题面由顾问制定，不能称双盲。逐条绑定 stamp([id,"natural",tokens[0],texts[0]])，stamp 为 UTF-8 紧凑 JSON 的 SHA-256。先完成全部判读，保存 labels.jsonl 和 SHA-256，提交到独立审计分支并回读，通过后才能查看汇总。旧对照不补入新标签。
3. 每条只含 binding、fact、focus、reason 和下列十个布尔。fact 取 yes、partial、no、unclear。focus 取 target、rival、mixed、other、none、unclear。reason 用中文记录来源、目标、N 下标、对应输出及判据。必要命题完整、主体和关系准确、纠正方向和时间范围保留、无虚构且主题唯一才能判 yes。部分命中但不完整记 partial，错题、空片或核心事实相反记 no，无法消除的真实歧义才记 unclear。非法数组只认确实表达的命题。相同来源和目标的同一输出，除绑定与理由外须同判。
4. 十个布尔为 supported_other、wrong_topic、omission、invented、stale、fragment、repeat、relation、scope、polarity。前七个沿用竞争轮。wrong_topic 等于 rival 或 other，supported_other 只在明确错题且该整条命题有据时为真。none 等于 fragment，错题和残片只能判 no。relation 指主体、所有权、行为与偏好等关系错置，scope 指时间、条件或适用范围错误，polarity 指否定或纠正方向被反转。单纯遗漏用 omission，可与其余标记并列。沿旧和无证据新增分列。yes 只可伴随重复。
5. 在干净、经审计的仓库根目录调用下面命令。D 为导出目录，DOC 为生成时实际代码提交。OUT 指向新的顾问目录。两条命令之间必须完成人工判读、封存和回读，LABEL_SHA 从已封存的摘要取得。

```bash
python -B localization/score.py reading "$D" "$DOC" "$OUT/reading.jsonl"
# 人工判读与封存完成后单独执行下一行
python -B localization/score.py score "$D" "$DOC" "$OUT/result.json" "$OUT/labels.jsonl" "$LABEL_SHA"
```

## 8　统计、裁决和解释边界

[首路](score.py)复用竞争轮的事实标记与统计函数。[第二路](second.py)从原始输出和绑定独立计算合法性、各项统计、转移和裁决。两路不一致时不得发布研究结论。报告中明确单人判读的局限。任何分歧另增对三臂同时适用的敏感性分析，保留原标签。

- 主指标为严格 yes。每个来源先对两主题、两位置的四个配对差取均值，再对 20 个来源等权平均。分组仅对有观测的来源等权。每个统计量重置 PCG64(2701)，按来源编号升序做等量有放回 10,000 次抽样，取线性 2.5% 和 97.5% 分位。列均值、计数、正零负来源、来源贡献、留一和区间。只有一个来源时不做留一，空子组不估计。区间触零明确说明。
- 三种差均按后者减基线报告，LC 表示 L 减 C，LA 表示 L 减 A，CA 表示 C 减 A。结果中 total 和 levels 依次列基线和比较臂。按 front/near、早/晚目标、纠正/其余、E 单轮/双轮、C 的首 EOS 小于 8/其余、去五个共享情境来源复列。按 C 的输出分层仅作描述。全板等权 80 组，每净增 1 条为 1.25 个百分点。20 个来源是现有材料和成本下的诊断规模，没有把握度或总体显著性保证。
- 合法性要求有 EOS、数组三项，前两项为非空字符串，第三项为非空字符串或 null。另报合法且正确、首 EOS 位置（无则 96）、严格加 partial、严格加 unclear、错题、目标命中、混合和各类失败。每个对比列新增正确、损坏、保持正确和持续失败 ID，区分配对另一题、目标不全、残片和其他去向。用 A 的 ID 作三元组索引，按绑定可追溯 C、L。按来源另列另一题转正确减正确转另一题。
- 预设主门槛为净增至少 8/80，即 +10 个百分点。至少 6 个正来源要求收益分散到约三成来源。提前指定的 5 和 15 个百分点仅作敏感性，其他条件不变。门槛是研究资源分配规则，不是显著性检验。

| 顺序 | 研究决策 |
|---|---|
| 工程或复算冲突 | ENGINEERING_HOLD。查证据链 |
| L−C 严格差 ≤ 0 | STOP_MARK。停止扩大这一标记方案。检查是否只是格式或提示理解问题 |
| 主差达门槛，至少 6 个来源为正，删任一仍正，前置、后置、早目标、晚目标各自严格差均正，两种宽判及合法且正确差均正，L−A 严格差为正，且 L 相对 C、A 的沿旧、虚构、残片三项均不净增 | REPLICATE_ONLY。仅建议换新来源和不同定位方式复现 |
| 其余正差 | HOLD。优先检查来源集中、编号代价、错题去向和事实损坏 |

**分流与原因分开。** 若达到复现条件且收益跨来源来自有内容的错题改正，优先检验证据选择。若主要来自残片转有效文本，检查生成边界。若 L 仍写对主题却错主体、反转否定、沿用旧值或漏时间限定，按错误类型设计表达与纠正诊断。若 L 优于 C 而不优于 A，先查格式代价。若 C 自身优于 A，只能归到联合格式变更。早晚与纠正高度重叠，不拆作独立因果因素。全程不外推自然单条、架构优劣、真实检索率和联合协同。

## 9　已做的 CPU 验证及现场剩余项

见 [CPU_TESTS.txt](CPU_TESTS.txt) 和 [tests.py](tests.py)。顾问用实际仓库输入、历史计划和公开轨迹检验三条件面板、坐标、绑定、排序回放、文件范围、真实 Git 测试分支、模拟分阶段交接、共享选卡及双路评分。测试使用字符分词替身、重定位后的历史轨迹及合成全词表行，不产生新预测。现场仅补离线资产和真实分词检查、真实 GPU 运行、私有行验收与 GitHub 交付。无需先派另一轮 CPU 准备任务。
