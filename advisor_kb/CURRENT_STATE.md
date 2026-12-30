# 当前研究状态 · KB-20261230-07

## MEMORY_OPENING_02 · PHASE2_READY · PENDING

**第二阶段已获批并冻结，待用户转交 Cursor，尚无现场结果或语义裁决。** [第二阶段任务书](https://github.com/moilxyyyyy/AM/blob/8abf9df76989565b57a5e8838ce1207c711eb568/continuation/TASK.md) · [CPU 记录](https://github.com/moilxyyyyy/AM/blob/8abf9df76989565b57a5e8838ce1207c711eb568/continuation/CPU_TESTS.txt)。准备分支 `research/memory-opening-02-ready`，REF `8abf9df76989565b57a5e8838ce1207c711eb568`，TASK_SHA `0d2208eb5ef9b66e864c984ec693938fcc70eefd0271483d2c1c7fb9637a4467`。唯一父为[第一阶段终审](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/REVIEW.md)。交付到 `research/memory-opening-02`。用户负责转交，顾问不派发、不使用 GPU。

唯一主要比较为提前写入 E 对历史自然 N，严格正确率差按全 48 对、12 来源等权计算。T 延后一轮仅作诊断。沿用 27 条触发，22 条在第 42 轮前汇合，其余仅来源 6、26。N 不重跑，未触发 21 条原样保留。E 新增 598 次，T 最多新增 66 次，含首批合计不超过 664 次。禁止重跑第一阶段、额外前向、训练或扩样。

收到回执或检查结果分支时先核 REF、实际 DOC、TIP、差异、两锁五文件与逐步复用。按任务书第 6–7 节独立回放、隐藏臂别判读、首封回读后双路复算。未见结果不推断进度。只增加非空或长度即停止扩大。全部过线最多建议新来源复现，仍须另批。

## MEMORY_OPENING_01 · 第一阶段 COMPLETE · REVIEW_FOR_DISCUSSION_ONLY

[第一阶段终审](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/REVIEW.md) · [逐条对照](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/requests.csv) · [统计](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/statistics.json) · [运行清单](https://github.com/moilxyyyyy/AM/blob/5122eb86ad5c5dc4e021fb0895b70029aa123f00/experiment_artifacts/memory_opening_01/MANIFEST.sha256)。无现场代码差异。按冻结协议复审 210 个画布和 4224 个自由位行，129 个自然等价状态与历史精确吻合。双路复算 1421 个结果项一致，六个真实副本变异被拒。私有行及实际设备未独立核实。结论只适用于这批开发请求的局部预测。

- G 是位置 1–7 的 EOS 分数减最佳允许非 EOS 分数的均值，N 是非 EOS 首选位数。10 来源等权。保留原定位置 24 EOS 的首位效应为 −4.0193，来源留一 −4.1911 至 −3.8843，N 增 2.15。27 条 G 全降，16 条 N 增、11 条已满。剔除任一首词组后仍为负。主要门槛通过。
- 已写首位时补回位置 24 的 G 差 −0.0073。近撤 13 对远撤 24 的 G 差 −0.2238，10 来源均降但未达 −0.5。后期 EOS 位置作用较小，不排除多位置累积。
- 第一阶段建议提前对自然，保留全部 48 请求、12 来源，重点看切题、事实、限定和新增错误。原拟提前与延迟路径 22/27 在第 42 轮开始前输入相同，未汇合仅 6 和 26 两来源。此为已有排序推演，未运行完整生成。第二阶段现已获批，不重复第一阶段。

## 上一轮 MEMORY_VALUE_GENERATION_01 · COMPLETE · FORMAT_HOLD

暂停扩大本版纯正文指令。独立核验、判读、封存、双路统计、历史敏感性和轨迹核对已结束。

固定 iLLaDA-8B-Instruct 与同一 TRI 适配器，给完整旧记忆 O、新对话 N 和指定单题。原三字段 A、等长三字段 B、纯正文指令 V。主比较为新面板 V−B，12 个来源各 2 题、每题 2 个位置，每臂 48 条。先按来源配对再等权，不能将 48 条当作独立来源。

| 指标 | A | B | V |
|---|---:|---:|---:|
| 严格正确 | 0 | 0 | 0 |
| 要点覆盖 | 9/144 | 10/144 | 0/144 |
| 切题 | 7 | 8 | 0 |
| 残片 | 39 | 35 | 47 |

B 合法数组 13 条，越过 12 条门槛。V 纯正文 0 条、比 B 净增 0 条，低于 24 和 12。47 条首 EOS 前为空，唯一非空的 56/0 front 输出数组且转答另一题。格式关先失败。严格正确率差为零无法说明两种格式等效。严格阈值改用 5、10、15 个百分点均不改变裁决。旧面板每臂 80 条，严格正确 A/B/V 为 2/1/0，旧 A 严格判定与历史一致，不能替代新面板主比较。

## 第一阶段设计依据

47 条空输出的首位在第 56 轮均首选结束符 EOS，第 60 轮为 46 条。首 EOS 实际写入第 62、63、64 轮各 2、1、44 条。V 的首 EOS 后没有非 EOS 词元，调展示截断无法找回正文。候选会变，不能据此推断 EOS 是唯一病因。

先区分开头未稳定与后期 EOS 占位。旧前八位禁 EOS 和第 49 轮提前写入的严格增益都集中于来源 7。本轮只比较局部预测，原 B/V 留作历史参照。

**已有轨迹的可行性检查。** 按[固定运行工件](https://github.com/moilxyyyyy/AM/tree/1a18080625491e6a42a904ce0aba30a87c94e59b/experiment_artifacts/memory_value_generation_01/runs)和终审逐轮表，新 V 第 40 轮首位仍自由、非自然提交、首选非 2 和 7257 且连续三轮同词元、原定提交为 EOS 的有 27/48，涉及 10 个来源，20 条同为 6087。前八位以外若要求未选非 EOS 候选、熵差不超过 0.5 且名次差不超过自由位数的 20%，仅 1 条匹配。不能按 27 个独立来源计算，也不把非数组首词当成正文。以上为开发面板描述，未新增前向。

讨论同画布上分别写入首位、原定位置及两者同时写入，另比较后期近端与远端 EOS。区分即时预测、总策略收益和终局归因，不能用单步差直接判定事实改善。

## 证据边界

同一开发池、指定单题、固定 TRI 和措辞，不能估计自然单更新、真实检索、联合协同或跨架构因果。单顾问判读，外壳可能泄露条件。公开 CPU 回放与服务器现场是不同证据。未独立检验真实分词器、权重、私有浮点矩阵或 GPU 现场。

[独立终审](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/REVIEW.md) · [工程核验](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/engineering.json) · [历史敏感性](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/sensitivity.csv) · [时间线](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/timeline.csv) · [逐轮表](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/rounds.csv) · [逐题表](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/triples.csv) · [逐请求表](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/votes.csv)。用程序筛选所需字段，不把大表整体展开。
