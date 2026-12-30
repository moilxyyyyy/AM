# MEMORY_OPENING_02　提前首位后的终局语义 · 第二阶段正式任务书

2026-12-30 · v1.0 · 固定 TRI · 仅推理 · 新增前向硬上限 664

**用户转交启动词后，Cursor 负责第 3–5 节。** 完整阅读本页。按已有状态继续解码，交付后停在 WAIT_INDEPENDENT_REVIEW。不得执行顾问评分、额外模型预检、重跑基线、改变首词或时点、另采样或训练。第一阶段不再执行。

## 1　问题、版本与分母

第 40 轮提前写入模型自己的稳定首词，能否使同一指定主题更常得到完整正确的事实？**唯一主要比较 E−N，唯一主要终点为全 48 对严格正确率差。** 切题且有实质内容与要点覆盖是必要的机制门槛。T 只解释路径，不参与裁决。第一阶段保留原定 EOS 的首位效应为 −4.0193，但非空已受干预机械保证，不能据此预判语义改善。

- 仓库 moilxyyyyy/AM，准备分支 `research/memory-opening-02-ready`。启动词给出 REF 和 TASK_SHA，REF 唯一父为[第一阶段终审](https://github.com/moilxyyyyy/AM/commit/c4aa2379eaf2d29984d837bc6a082798b7a9c259)，仅新增 continuation 下九个文件。实际 DOC 默认等于 REF。结果 TIP 唯一父为 DOC，新分支 `research/memory-opening-02`。
- 复用父提交中的[第一阶段三锁及清单](../experiment_artifacts/memory_opening_01/MANIFEST.sha256)、[逐请求绑定](../gmem_research/audits/memory_opening_01/advisor/requests.csv)、[正文轮原工件](../experiment_artifacts/memory_value_generation_01/MANIFEST.sha256)。[source.py](source.py) 调用第一阶段 [panel](../opening/panel.py) 和 [check](../opening/check.py)，核对旧摘要、历史输入、全部 210 个状态和 4224 行。模型只接收当前画布，不输入标签、键表、未来词元或其他路径的候选。
- 保留原新面板 V 全体 48 条。来源依次为 6、13、18、26、29、31、36、37、40、44、51、56，各目标 0、1，各 front 后 near。原始 O/N、题面、聊天模板、COUNT、SLOT 0、96 个位置不变。全体 12 个来源等权。既有 27 条触发、10 来源仅作条件分析，未触发 21 条三路同文，照常进入主分母。旧面板和 B 不运行。

## 2　逐轮操作、复用和预算

轮次从 1 起、槽位从 0 起。沿用原 iLLaDA-8B-Instruct、同一 TRI LoRA、BF16、未移位 raw_logits、单条无缓存。禁 0、1、5、6，允许 EOS 2，MASK 5。沿用[选择函数](../gmem_research/src/gmem/experiment/h_explore_eval_generate.py)，在自由位按熵升序、位置升序选位置，词元取最高允许分数，同分取最小 ID。前 39 轮完全继承。第 40–64 轮每轮写一位，到 64 轮结束，不因 EOS 提前停。首 EOS 前原样解码，禁止过滤失败、补写或拼接。

| 路径 | 唯一操作 | 后续 |
|---|---|---|
| N 自然 | 绑定原 V 的全槽和原文，0 次前向 | 保留原判 |
| E 提前 | 触发者在第 40 轮由 X 写位置 0 的原首选 f，推迟位置 24 | 第 41 轮起恢复自然规则 |
| T 延后一轮 | 先自然写 24 的 EOS。第 41 轮若 D 的位置 0 仍首选同一 f，则提交该词，否则整条复用 N | 第 42 轮起恢复自然规则 |

触发沿用[原定义](../opening/TASK.md)及实际绑定。位置 0 自由且第 38–40 轮同一首选，排除 2 和 7257，第 40 轮自然提交位置 24 的 EOS。不得以最终空输出或可用候选重新选人。T 有 25 条符合，2 条回退 N。

[engine.py](engine.py)按请求、轮次、先 E 后 T 运行。同请求前缀固定，只有完整 96 位逐词相同才可共用排序，不能按解码文本或局部相同合并。X、D、F、FD 从第一阶段原状态精确取回。第 41 轮 E 用 F 的自然首选，23 条写 24=2，于第 42 轮用 FD，其余 4 条写 1=587，从第 42 轮起算。满足条件的 T 全部在第 42 轮用 FD。22 条此时与 E 汇合，后缀只算一次。尚未汇合的 5 条限来源 6、26，其中 2 条为 T 回退，只有 3 条可能再算 T。以后每轮继续匹配，汇合即共享。不得用另一状态的旧预测代替当前前向。

| 固定批次 | 请求 | E 新增 | T 新增上限 | 本批前向上限 | 私有行上限 |
|---|---:|---:|---:|---:|---:|
| pilot | 来源 6 全 4 条 | 89 | 22 | 111 | 1288 |
| rest | 按原序余 44 条 | 509 | 44 | 553 | 6394 |
| 总计 | 48 条 × 3 路绑定 | 598 | 66 | 664 | 7682 |

E 为 23×22+4×23，T 至多 3×22。每个新增状态归首次计算路径，已缓存的写入不增加预算。实际总计 598–664 次，6923–7682 行。首批计入且只检查工程一致性。若提前汇合，严禁补足上限。上限按 7682×155136×4 字节约 4.44 GiB 私有预测行，私有目录预留 6 GiB，工作树另计。按既往吞吐仅估前向约 3.3–3.6 分钟，不能用耗时判失败。

## 3　现场启动

先查同任务进程、锁、工作树、started、结果分支和已交付 ID。已有记录转第 5 节，不创建重复作业。核实本任务已分配 A100 的物理编号，G0 为逗号分隔白名单，从现场分配记录取得，不能沿用历史卡号作为授权。分配不明则停在零前向。按实时剩余显存选最大者，同值按输入顺序，正余量就尝试。允许共享，有 OOM 风险，不要求空卡、低利用率或固定显存余量，不清卡、不杀他人进程。

在持久 Bash 会话内设好启动词中的 REF、TASK_SHA 和已核实的 G0，按现场布局执行。若默认路径或远端名不符，仅按第 5 节适配。

```bash
set -Eeuo pipefail
umask 077
: "${REF:?}" "${TASK_SHA:?}" "${G0:?}"
export REF TASK_SHA G0
export A=/data/lxy/agent_memory R=/data/lxy/agent_memory_opening02
export W="$A/.local_runs/memory_opening_02" REMOTE=github
cd "$A"
case "$(git remote get-url "$REMOTE")" in
 https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
 *) exit 2 ;;
esac
test "$(git remote get-url --push "$REMOTE")" = "$(git remote get-url "$REMOTE")"
for p in "$R" "$W"; do test ! -e "$p"; test ! -L "$p"; done
test -x "$A/gmem_research/.venv/bin/python"
test -d "$A/.local_runs"
refs=$(git ls-remote --heads "$REMOTE" refs/heads/research/memory-opening-02)
test -z "$refs"
git fetch "$REMOTE" refs/heads/research/memory-opening-02-ready
test "$(git rev-parse FETCH_HEAD)" = "$REF"
test "$(git rev-list --parents -n 1 "$REF")" = "$REF c4aa2379eaf2d29984d837bc6a082798b7a9c259"
git worktree add --detach "$R" "$REF"
cd "$R"
test "$(sha256sum continuation/TASK.md | cut -d' ' -f1)" = "$TASK_SHA"
df -h "$A/.local_runs"
bash continuation/site.sh run
```

[site_run.py](site_run.py) 在正式入口完成预检。Python 3.11、历史六包版本、离线资产与绝对适配器路径，单卡 eval、224 层 default 激活未合并，进出挂载摘要相等。真实分词逐条重建全前缀和槽头，历史 N 原文逐字重解码。保护区、历史锁、模板、候选、资产漂移均停。没有预热推理。首批私有检查通过后同一进程继续。

每次新增前向前独占记录 W/started 序号及输入摘要。每批逐序号核对请求、路径与输入摘要。每个自由位置保存小端 FP32 全行仅供现场，按排序逐行核对摘要、宽度、有限性、首选、EOS、最佳允许非 EOS 及双精度熵误差小于 0.0001。公开新增 rank 格式沿用第一阶段。[verify.py](verify.py) 独立按臂重建状态、写入、汇合、缓存命中与终态。现场复核文本。paths 中每步为排序来源、位置、词元，E43 等指首次计算的臂及轮次。无活跃路径的输出必须逐字等于 N。

## 4　发布及回执

仅允许 experiment_artifacts/memory_opening_02 下 pilot.json、rest.json、pilot.lock、rest.lock 和 MANIFEST.sha256。两锁为累计计数且前链相接。每条保存 E/T 完整终态、原文、路径、新算排序和摘要，N 由原 ID 绑定。私有矩阵、日志、账号信息、权重、缓存和聊天不上传。确认 W/verified 并复核范围后同一会话执行：

```bash
cd "$R"
bash continuation/site.sh deliver
```

[site.sh](site.sh) 使用分离 HEAD、唯一新增结果提交、普通推送、抓回比对和解包验收。不要修改 main、历史研究分支、旧审计或准备分支。不强推、不 reset、不任意删除。回执给 REF、DOC、TIP、差异与测试、三项摘要及路径、48 请求与 144 绑定、各批实际前向和行数、重复缺失、设备峰值与回读状态。仅回传工程信息，不给原文、分臂效果、语义判断或预判。停在 WAIT_INDEPENDENT_REVIEW。

## 5　故障和现场差异

允许对路径、启动、设备识别、网络和交付做最小修正。优先配置，必要时仅在线性独立提交中修改 continuation/site.sh 或 continuation/site_run.py 的现场部分，保留 REF、实际 DOC、差异和相应测试。不得改变输入、预算、科学逻辑、缓存判据、模型、验收、语义或止损。发现真实冲突保留首错和原件，停止报告。

只有确认零前向且无在途进程才可保留现场后排障重启。任何 started 序号按可能已前向处理。进度不明查本任务进程、日志、两锁、已落盘 ID 和远端。前向中断不可从头再跑，回报已开始与已封存范围。若仅核验或交付失败，只修核验或交付。先查本地结果提交及远端，已有相同结果只回读，不同则停，禁止清锁或重复生成。已提交未发布时保留原 DOC 和唯一 TIP，按同等范围复核后续交。

## 6　顾问独立复审，Cursor 禁止执行

先按固定 SHA 核父链、差异、文件集合、两锁和去重账。由独立代码从第一阶段及历史 V 重建全部输入、每轮实际提交、首次汇合、位置 24 的补写时点和终态。区分公开证据和现场私有数值。不得将复用的 T 后缀当作独立支持。工程未解或双路统计不符记 ENGINEERING_HOLD，停止科学分流。

沿用[证据表](../valuegen/evidence.tsv)的来源、目标、题面、E 用户轮、必要命题与三个要点，SHA-256 为 17d39cf1ce2f655db536e908564fc84f00f0d059b64ae549b5e327278755309f。N 依 ID、全槽与原文匹配[旧首封](../gmem_research/audits/memory_value_generation_01/advisor/labels.jsonl)，SHA-256 为 8eadce4e2f4f2cbd537a47b245f94c91bc584b1a8c4b429d7a393decb22a7bc2。保留原判。不得用旧判推补新文本。

[score.py](score.py) 的 reading 以请求 ID 和完整首 EOS 前原文生成阅读键。同一请求确切同文仅判一次，与 N 同文沿用其绑定。不同 ID 仍单列。最终按实验名、ID、臂、完整 96 词元和原文建立 144 个不同绑定，逐条保留对应票据。阅读表按摘要排序，隐藏臂别、位置、历史、是否触发及复用次数。看原始 O/N 和三要点。每批存私有断点。已知旧基线、首词与轨迹可能泄漏条件，不声称双盲。

按[原语义规则第 7 节](../valuegen/TASK.md)逐条写 JSONL，字段严格为 binding、reason、value、atoms、fact、focus、plain、supported_other、wrong_topic、fragment、omission、invented、stale、repeat、relation、scope、polarity。判读按阅读表顺序，理由注明来源/目标、证据轮、成立和缺失内容。同一来源目标同文同判。首 EOS 后不得拼接。可解析数组只取第一字符串，错误包装只去明确外壳，纯文本整段判。标签不补正文。无命题为残片。首词、套话、关键词、题面复述均不给点。错题或残片三点全否。混题不可判严格。部分要求至少一点且核心方向成立。严格 yes 须唯一切题、三点和必要限定完整、无虚构、沿旧、主体关系、范围或反向错误。单纯重复另计。真实不确定单列 unclear。

以下两步之间必须先完成全部新增判读，将票据和摘要单独首封到新审计分支并按 SHA 回读，核绑定和顺序后才能解锁聚合。OUT 是新审计目录，LABEL_SHA 从首封回读取值。二路另用独立程序逐票重算，不能以同一评分器运行两次代替。

```bash
python3 -IB continuation/score.py reading "$D" "$REF" "$DOC" "$OUT/reading.jsonl"
```

```bash
python3 -IB continuation/score.py score "$D" "$REF" "$DOC" "$OUT/result.json" "$OUT/labels.jsonl" "$LABEL_SHA"
```

## 7　统计与止损

先同题同位置相减，再按来源内四对平均，最后 12 来源等权。严格、实质切题、错误等用每臂 48 条，覆盖用 144 个要点。脚本 units 为每条得分点数，换算覆盖率须除 3。来源升序，各指标重置 PCG64(2701)，抽同等来源数有放回 10000 次，线性 2.5% 与 97.5% 分位，仅开发池描述。列救回、损坏、保持、仍失败、来源贡献与逐一剔除。另查触发层、首词 6087 和其余、题位、目标、纯正文、部分与存疑宽判、实际汇合和反例。T−N、E−T 及未汇合个案均只描述，不能替代 E−N 或改变门槛。

1. **STOP_EXPANSION**　实质切题定义为唯一切题且 yes 或 partial，并有至少一个完整要点。若 E 相对 N 净增不足 6 条、正收益来源少于 4、要点覆盖净差不正或任一留一覆盖差不正，停止扩大调度。仅长度、非空、格式、模板或错题增加不算成功。
2. **HOLD_ERROR**　通过第一关后，若虚构、沿旧、反向、关系错置、范围错误任一净增，暂停并逐条查损害。所有分流均报告每项新增和消失数。
3. **HOLD_FACT**　前两关通过，但严格正确净增不足 5/48、严格正收益来源少于 4 或任一留一严格差不正。仅保留局部或部分语义改善，不能宣布事实生成解决。
4. **REPLICATE_ONLY**　全部满足，仅建议在新来源独立复现。不得直接部署、放大、训练或自行启动后续实验。上一轮 FORMAT_HOLD 不因此自动解除。

门槛用于开发决策。净增 5 条相当于至少 10 个百分点，6 条为 12.5 个百分点。要求至少三分之一的来源有益并检查去掉单一来源后方向，防止个别来源主导。旧 N 在触发层全空，不能据此推断对原本有内容的回答无损。E−N 识别的是整个提前调度策略在该批题上的效应，不能单独分解时点、词元身份和挤出。

[CPU 验证记录](CPU_TESTS.txt)仅支持离线逻辑与模拟验收。现场真实模型、GPU、全词表行和分词器另验。
