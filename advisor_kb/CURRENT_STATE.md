# 当前研究状态 · KB-20261230-01

**FORMAT_HOLD。暂停扩大本版纯正文指令。** 本轮的独立核验、判读、封存、双路统计、历史敏感性和轨迹核对已结束。下一步限于研究讨论。新实验、训练、算力使用和 Cursor 执行尚未获批。

## 本轮究竟比较什么

固定 iLLaDA-8B-Instruct 与同一 TRI 适配器，给完整旧记忆 O、新对话 N 和指定单题。原三字段 A、等长三字段 B、纯正文指令 V。主比较为新面板 V−B，12 个来源各 2 题、每题 2 个位置，每臂 48 条。先按来源配对再等权，不能将 48 条当作独立来源。

| 指标 | A | B | V |
|---|---:|---:|---:|
| 严格正确 | 0 | 0 | 0 |
| 要点覆盖 | 9/144 | 10/144 | 0/144 |
| 切题 | 7 | 8 | 0 |
| 残片 | 39 | 35 | 47 |

B 合法数组 13 条，越过 12 条门槛。V 纯正文 0 条、比 B 净增 0 条，低于 24 和 12。47 条首 EOS 前为空，唯一非空的 56/0 front 输出数组且转答另一题。格式关先失败。严格正确率差为零无法说明两种格式等效。严格阈值改用 5、10、15 个百分点均不改变裁决。旧面板每臂 80 条，严格正确 A/B/V 为 2/1/0，旧 A 严格判定与历史一致，不能替代新面板主比较。

## 下一次讨论要区分的机制

47 条空输出的首位在第 56 轮均首选结束符 EOS，第 60 轮为 46 条。首 EOS 实际写入第 62、63、64 轮各 2、1、44 条。V 的首 EOS 后没有非 EOS 词元，调展示截断无法找回正文。候选会变，不能据此推断 EOS 是唯一病因。

先区分开头未稳定与后期 EOS 占位。旧前八位禁 EOS 和第 49 轮提前写入的严格增益都集中于来源 7。若讨论新方案，说明如何在保留未动基线、等长 B/V、完整 O/N 和相同预算时，区分提前写入前部与挤出其他位置的作用。预先定义无候选处理，保留全体分配。若只多出残片或错题，转查主题选择。固定时点与阈值均未立项。

## 证据边界

同一开发池、指定单题、固定 TRI 和措辞，不能估计自然单更新、真实检索、联合协同或跨架构因果。单顾问判读，外壳可能泄露条件。公开 CPU 回放与服务器现场是不同证据。未独立检验真实分词器、权重、私有浮点矩阵或 GPU 现场。

[独立终审](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/REVIEW.md) · [工程核验](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/engineering.json) · [历史敏感性](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/sensitivity.csv) · [时间线](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/timeline.csv) · [逐轮表](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/rounds.csv) · [逐题表](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/triples.csv) · [逐请求表](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/votes.csv)。用程序筛选所需字段，不把大表整体展开。
