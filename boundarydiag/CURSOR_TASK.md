# MEMORY_BOUNDARY_01　边界推进与前部候选提交时点

状态为推理前冻结。执行分支 `research/memory-boundary-01`。DOC 指用户启动消息给出的本文件所在完整提交，唯一父提交必须为 `5a24d9a15c7cf039d26b7ba12486727beaa5fc9f`。只接受 DOC 新增 boundarydiag 内文件。Cursor 只执行第 4、5 节，不解释结果。

## 1　复审依据与问题

基线 [L](../experiment_artifacts/memory_length_evidence_01) 的 MANIFEST.sha256 摘要为 `52dacf1096bc26b91f1b31725c0ee8e927d392b4b37c97256353b618434537f2`。题目及证据见 [P](../experiment_artifacts/memory_topic_recognition_01/free/panel)。顾问上轮非盲标签文件摘要为 `a47f216fca4a9e63df0a9536e09c1bb1d5fb37ac54cac465de20938def9dc855`，保留在独立复审包，推理不读取它。

- 上轮限制槽内位置 0–7 的 EOS 后，15 个短输出都变长，但 48 个请求的严格事实只从 6 到 8。两次救回都是来源 7 的目标 0，合法且正确仍为 6。保持 UNRESOLVED，停止扩展最低长度。第 57 轮遮掉位置 16 时，更靠左的 EOS 往往已写入。
- [历史复算](CPU_TESTS.txt) 显示所有请求第一轮就有 EOS。第 48 轮末，15 个短例与 15 个非短例的最左 EOS 都在 17。到第 56 轮，短例中 14 个到 9，1 个到 8，非短例最左仍至少 14。短例第 49 轮还有 2–15 个自由位的首选非 EOS。这里的 16 是第 49 轮可能推进到的边界，不能称作全局首个 EOS。
- 据此只问一次提前提交前部候选会否改变其他前部位置的即时预测，并最终救回完整事实。竞争解释包括边界仅反映先前已经失败的内容选择、提前固定错误或格式词造成损害、局部预测受影响但不足以改变完整事实。面板与时点均经历史观察选择，是探索性机制诊断，不能作为独立泛化验证。

## 2　先复核旧选择行，不新增选择请求

[history.py](history.py) 回放 L 的公开验收，按两个模型各 16 个玩具锚点加 12 个固定目标 × 4 排列 × 5 视图核对旧分数。每个目标只有一个来源，排列不是样本。other+ 指无关对话保留相关旧记忆，other- 删除相关旧记忆。四候选最高同分记未决，保持旧结论。TRI other+ 有 9/48 并列，其中旧值和弃答 7 个、当前值和弃答 2 个，超过原门禁 6。含并列的最高与次高差 ≤0.125 有 18/48，other- 有 16/48。AR 相同两视图均为 0。0.125 仅为历史描述线。

计划阶段逐一读取 A/.local_runs/memory_length_evidence_01/rows/evidence/{TRI,AR}/请求ID/1.f32。独立检查 SHA、宽度 155136 或 152064、有限性、全词表 argmax、字母词元四分数、并列数和分差。precision.json 保存这些行的引用、四分数、分差、并列数及全行低 16 位全零的元素数 aligned。顾问按模型报告 aligned/宽度的范围及全行对齐行数，并按视图列并列和近并列。高度对齐与较粗的数值网格相容，不能定位舍入环节或恢复原始精度。低对齐也不证明同分是语义不确定。不得以首字母胜出、加噪、删并列或更换阈值解除 TRI 的 INTERFACE_HOLD。AR 仍 UNRESOLVED。行缺失或实质不符立即停，不以新推理补档。网格分布本身不决定是否运行下节。

## 3　唯一新增对照

保持同一 TRI 适配器、原始盲输入、96 位画布、64 轮、原始禁用集合和 _choose。轮号从 1 起，槽坐标从 0 起。48 请求为 12 来源 × 每来源 2 目标 × front/near。每对严格同 id、同输入、同第 48 轮结束状态。按 L 的 natural 排序前 32 轮各取 2 位、后 16 轮各取 1 位，验收器另从 write 重建，验证第 49 轮输入摘要。只恢复已提交词元，不给模型历史未来预测、标签或键表。raw_logits 只依赖当前整幅输入，未传轮号或上次缓存。

1. 第 49 轮共享一次前向。全部自由位按屏蔽非法特殊词后的熵升序、同熵按位置升序。natural 始终写第一位的贪心词。
2. 当且仅当第一位为位置 16 且贪心词为 EOS 2，同时位置 0–7 有首选非 EOS 的自由位，early 取其中原排序最早的一位及其原贪心词。位置 16 保留 MASK 5。无强制替词、无最低长度、无后续补写义务。可能提前的是标点、子词或错题内容。
3. 第 50–64 轮各自重新计算并恢复自然规则。未触发的 22 对按策略恒等，early 存 null，计分复用 natural，不重复前向。触发 26 对含全部 15 个历史短例和 11 个非短例。每个请求留全槽 token，按首 EOS 前解码，不清理空格。

|阶段|新增请求|新增分叉|新增前向|累计新浮点行|
|---|---:|---:|---:|---:|
|plan|0|0|0|0|
|pilot 前 8|8|4|188|1568|
|rest 后 40|40|22|970|9648|

总前向 48×16+26×15=1158。每自然后缀 136 行，每分叉多 120 行。只准该一次启动，不重跑前 48 轮或上轮两臂。

## 4　Cursor 启动条件及命令

使用现有资产根 A、原虚拟环境 Python 3.11 和 [六包锁](../lengthdiag/stage.py) 所指的 OLD/proof/packages.txt。单张可用 A100，建议空闲至少 24 GiB，磁盘至少 10 GiB 加独立工作树空间。检查共享占用，禁止清卡、杀其他任务。先确认旧运行档案仍在、远端 github 的读写 URL 均为 moilxyyyyy/AM、无重复任务、没有旧 W 或 R。DOC 必须由用户给定，G0 取实际设备数字编号。只可在会话内配置必要的 SSH 环境。由原仓库运行以下命令，保留外层日志。

```bash
set -Eeuo pipefail
: "${DOC:?}" "${G0:?}"
export DOC G0 A=/data/lxy/agent_memory
export R=/data/lxy/agent_memory_boundary01
export W="$A/.local_runs/memory_boundary_01"
cd "$A"
test ! -e "$R" && test ! -e "$W" || exit 1
test -d "$A/.local_runs/memory_length_evidence_01/rows/evidence"
git fetch github refs/heads/research/memory-boundary-01
test "$(git rev-parse FETCH_HEAD)" = "$DOC"
git worktree add --detach "$R" "$DOC"
cd "$R"
sha256sum boundarydiag/CURSOR_TASK.md
LOG=$(mktemp "$A/.local_runs/boundary-console.XXXXXXXX")
echo "$LOG"
bash boundarydiag/execute.sh 2>&1 | tee "$LOG"
```

入口自检工作树、父提交、远端、离线依赖与历史，按 plan → pilot → rest 单向执行。plan 和 rest 校验两基座、两适配器资产清单，实际只挂 TRI，224 层激活，进出张量摘要 `da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510`。每阶段要求上阶段锁连续、请求有序、无重入。pilot 只作工程门禁，禁止看语义决定是否继续。

## 5　验收、归档与停止

[audit_boundary.py](audit_boundary.py) 不导入生产和评分模块。每步独立复原自由位、排序、实际分支、写入、状态链和终态。natural 每轮全排序及提交证据须与 L 精确相等。每次前向保留所有自由位的小端 FP32 行，本机查逐行摘要、全词表最高、EOS 和最佳非 EOS 的 ID 或数值、双精度熵与记录差小于 1e-4，复核 tokenizer 输入和输出。公开端只可检查可见元数据、历史承诺与逻辑一致性，不能独立证明未上传行、实际 GPU 运行或新文本解码。阶段锁不是防伪签名。

成功仅新增 experiment_artifacts/memory_boundary_01 下 60 文件，含 48 个请求、6 个元数据文件、两会话、三阶段锁和一份清单。execute.sh 校验清单、git archive、本地公开回放、远端仍为 DOC、非强制快进推送及 FETCH_HEAD 回读。新行约 5.58 GiB 保留在 W/rows，另保留 W/logs 与 LOG，不上传原始行、权重或标签。

任何异常立即停，保留现场，报告阶段、退出码、命令、日志和已生成文件。不得补跑、续跑、改代码、改锁或自行放宽容差。禁训练、换基座、生成长度扫描、辨认重跑、主题实验、联合比较、FIX-S、DINGO 和正式 AI Review。禁止改主工作树文件、旧分支、主分支或 Gitee。

成功回传 DOC、TIP、FETCH_HEAD、父链、链接、任务书与清单及三锁 SHA256、各阶段退出码和增量/累计数量、时段、GPU、峰值、旧 512 行和新 9648 行校验、公开文件数、R/W/LOG、异常与偏离。停在 MEMORY_BOUNDARY_01_WAIT_INDEPENDENT_REVIEW，semantic=NOT_ASSESSED，natural_single=NOT_ESTIMABLE，next_allowed=INDEPENDENT_REVIEW_ONLY。

## 6　顾问复审和冻结统计，Cursor 禁跑

顾问从 TIP 检查唯一父 DOC、只增约定目录，使用仓库外新目录 O。先独立回放，再逐题读 P 中的证据、目标、旧值和两轨迹输出，判读时不依据汇总效果改标签。顾问已见历史结果，明确为非盲。保留标签文件摘要和异议。若上轮复审包可用，按 natural 的 binding 逐条对照旧判，单列差异与旧判敏感性，不能只替换对照臂或事后择优。

```bash
set -euo pipefail
: "${DOC:?}" "${O:?}"
D=experiment_artifacts/memory_boundary_01
python -B boundarydiag/audit_boundary.py "$D" "$DOC"
python -B boundarydiag/evaluate.py "$D" "$DOC" > "$O/pairs.jsonl"
# 顾问保存 96 条 labels.jsonl 后
sha256sum "$O/labels.jsonl"
python -B boundarydiag/evaluate.py "$D" "$DOC" "$O/labels.jsonl" > "$O/result.json"
python -B boundarydiag/check_report.py "$D" "$DOC" "$O/labels.jsonl" "$O/result.json"
```

每条精确字段 binding、fact、reason、omission、repeat、invented、stale、wrong_topic、fragment。binding 取对应输出的 [id,模式,全槽词元,文本] 摘要。reason 写来源、目标、N 下标、必要命题和理由。fact 取 yes 完整、partial 核心正确但缺信息、no 错误或未答、unclear 有争议。后六项布尔分别指必要限定或纠正遗漏、重复、实质虚构、沿用过期值、答错主题、无可判正文。yes 仅可伴随重复。同请求相同文本须同判。主体、方向、条件、时间、否定和纠正均须成立，答对另一题不给分，坏 JSON 只按能确定的命题判，不补全残片。

**唯一主指标**为全 48 对 yes 的 early 减 natural，先同题相减，再来源内平均、12 来源等权。列两侧绝对数、救回和损坏 ID、保持正确及仍失败数。辅助列首 EOS 位置、合法性、合法且正确、六类错误、两套分别把 partial 或 unclear 并入正确的结果。合法沿用 lengthdiag/score.py 的三项 JSON 数组规则，前二项非空字符串，第三项非空字符串或 null。分列 front/near、历史首 EOS <8 和其余、26 触发、触发内短与非短，子组只对有记录的来源等权。不得把位置、排列或两种提示作独立来源。

**机制读数**只在触发对内，取第 49 轮与两臂第 50 轮共同自由的 0–7 位置，排除提前写入位。g 为 EOS 分数减最佳合法非 EOS 分数。逐位置列原值 B、只新增位置 16 EOS 后的 N、只新增前部候选后的 E。列 N−B、E−B、E−N，先位置均值再请求和来源聚合。前两项为相对同一 MASK 输入的局部替换效应。第三项和终局差值同时改变两个位置的状态，无法分离纯 EOS 延迟效应。另列第 56 轮最左 EOS 和终局首 EOS。负 E−N 仅指相对降低 EOS 优势。若 N−B 接近零而 E−B 下降，优先考虑前部候选影响。若 N−B 上升、E−B 接近零，支持该 EOS 局部推进解释。不得由局部变化声称中介机制成立。

每项按来源编号升序，以 PCG64(2701) 重置，来源有放回等大小抽 10000 次，取均值分布线性 2.5% 和 97.5% 分位。列来源值、正零负数、逐来源留一和同时排除 33、50。小样本区间仅描述。summary 的 lines 只对主比例作决策，5、15 个百分点仅敏感性。独立程序重读键、标签与原始轨迹重算所有表格及分流，不拿生产统计作预期值。两者不一致停止解释。

|冻结条件|结论与后续|
|---|---|
|主差 ≤0，即使边界后移、长度或合法性提升|STOP_PULSE，停止扩大时点和长度干预。若局部有效而事实不变，削弱边界足以解释事实失败的假设|
|主差 ≥10 个百分点、至少 4 个来源为正、任一留一仍正、排除 33/50 后正、虚构和沿旧净差均不增、两套宽判净差均正|REPLICATE_ONLY，仅建议新来源独立复现。若事实改善但局部信号不符，只支持调度策略，不归因于 EOS|
|其余主差为正，包括收益集中或副作用|HOLD，不扩大。按原题复核错题、限定遗漏和损坏，另议内容选择诊断|
|验收失败、原始证据冲突或评分复算不一致|工程暂停，无研究裁决|

所有后续路线另需用户授权。配对只识别本冻结模型和面板上的算法反事实，不能外推真实用户总体。

## 7　推理前测试证据

仓库根运行 `bash boundarydiag/tests.sh`。见 [测试源码](test_cpu.py) 和 [执行记录](CPU_TESTS.txt)。历史公开文件、真实 natural 后缀和原始提交元数据参与测试。未提交位置的浮点、early 轨迹、设备会话、人工标签和旧行对齐计数在夹具中模拟。重算三锁和清单后仍须按具体原因拒绝篡改。另测全宽假行、摘要同步后的次优词篡改、旧行精度、重复启动、三种研究分流和统计改写。未在顾问环境运行真实 tokenizer、GPU、归档私有行或生产推送流程。
