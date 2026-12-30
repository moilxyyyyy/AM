# 当前研究状态 · KB-20261230-05

## MEMORY_OPENING_01 · PHASE1_READY

[正式任务书](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/TASK.md) · [CPU 记录](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/CPU_TESTS.txt)。REF `ad29a0254d213cb3fb7db5155273f53711d8f5a0`，唯一父为上一轮终审。仅新增 opening 下八个文件，已回读并复跑 CPU 检查，15 个重算锁及清单的变异副本均在预期守卫被拒。未运行真实模型、分词器或 GPU。等待用户转交和现场回执，未收到 DOC、TIP 或结果。

- 仅授权第一阶段，三批依次 48、24、138 次只读前向。先验全部自然 X，触发者各增加 D、F、FD、L、near、far。禁止完整生成、训练、其他面板和第二阶段。原始历史输出不再判读。
- 第 40 轮首位连续三轮同一非 EOS、非 7257 首选，自然计划写入位置 24 的 EOS。第 52 轮分别把位置 13 或 24 的 EOS 恢复 MASK。完整条件、后期位置 0 读数、同源等权和阈值以正式任务书为准。
- 主要量为位置 1–7 的 G(FD)−G(D)。核对 10 来源等权、留一和词元集中性，单独查推迟位置与后期近远差。20/27 同为 6087。指标过线仅进入讨论。局部效应不能直接推断事实收益。
- 收到回执先核现场 DOC 差异、TIP、清单、三锁与原始画布，独立复算后再比对顾问脚本。真实冲突保留首错。已前向不重跑，交付失败只修交付。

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
