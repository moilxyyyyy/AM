# 研究顾问知识库｜按问题取证

KB-20261231-04 · 2026-12-31 · **NATIVE_H_STAGE0B 已终审，INTACT 可行，待训练决策**。日常接续用[固定启动词](START.txt)，同一提交完整读取[精简交接及第 6 节七项约定](HANDOFF.md)和[断点](CHECKPOINT.json)，没有新问题时到此为止。

| 当前要解决的问题 | 先读 | 何时打开原文 |
|---|---|---|
| INTACT 阶段 0B | [首封](https://github.com/moilxyyyyy/AM/commit/ed24e8bfe2911974844552ebf4659784e237d223) · [0B 终审](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/REVIEW.md) · [分批](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/steps.csv) · [评价冻结](https://github.com/moilxyyyyy/AM/blob/b9b184592c96140bdf25a28bb28a53578c5c9f88/native_h0b/EVALUATION.md) | 计划工程冻结前。训练未授权 |
| 阶段 0 独立验收 | [任务书](https://github.com/moilxyyyyy/AM/blob/12d03a48ab7291ed61b4a4da43670de6797a72ab/native_h0/TASK.md) · [离线核查](https://github.com/moilxyyyyy/AM/blob/12d03a48ab7291ed61b4a4da43670de6797a72ab/native_h0/REVIEW.md) · [动作表](https://github.com/moilxyyyyy/AM/blob/12d03a48ab7291ed61b4a4da43670de6797a72ab/native_h0/actions.tsv) | [现场](https://github.com/moilxyyyyy/AM/tree/e996a55cf39929fe58c1632a88636f4cac326b46/experiment_artifacts/native_h0) · [独立终审](https://github.com/moilxyyyyy/AM/blob/4201f273688cecb5f41367a7702ba711a3c3bbca/gmem_research/audits/native_h0/advisor/REVIEW.md) · [逐来源](https://github.com/moilxyyyyy/AM/blob/4201f273688cecb5f41367a7702ba711a3c3bbca/gmem_research/audits/native_h0/advisor/sources.csv)，0 前向 |
| iLLaDA 官方方法 H 基线 | [当前讨论](CURRENT_STATE.md) | 核对论文、上游变长解码、历史 FULL 与 309 组资格表。不启动实验 |
| 指定主题、顺序与纠正 | [零前向材料核查](https://github.com/moilxyyyyy/AM/blob/0baf323315b4252998b01df3b3697bbb61062611/topic_material/REVIEW.md) · [可行性讨论](CURRENT_STATE.md) | [历史索引](EXPERIMENT_INDEX.md)中的竞争、定位、主题辨认。不启动新实验 |
| 正文开头第二阶段 | [第二阶段任务书](https://github.com/moilxyyyyy/AM/blob/8abf9df76989565b57a5e8838ce1207c711eb568/continuation/TASK.md) · [CPU 记录](https://github.com/moilxyyyyy/AM/blob/8abf9df76989565b57a5e8838ce1207c711eb568/continuation/CPU_TESTS.txt) | [路径验证](https://github.com/moilxyyyyy/AM/blob/8abf9df76989565b57a5e8838ce1207c711eb568/continuation/verify.py) · [语义统计](https://github.com/moilxyyyyy/AM/blob/8abf9df76989565b57a5e8838ce1207c711eb568/continuation/score.py) · [第二阶段终审](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/REVIEW.md) · [首封](https://github.com/moilxyyyyy/AM/commit/63b28108adb80d5b20e4b8c6d5c5515bede963b6) · [逐臂统计](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/result.json) · [轨迹](https://github.com/moilxyyyyy/AM/blob/b2b61d0d55b67db91dffba2acde8c81ffe6aa413/gmem_research/audits/memory_opening_02/advisor/trajectory.csv) |
| 正文开头第一阶段 | [正式任务书](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/TASK.md) · [CPU 记录](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/CPU_TESTS.txt) | [第一阶段终审](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/REVIEW.md) · [逐条对照](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/requests.csv) · [统计](https://github.com/moilxyyyyy/AM/blob/c4aa2379eaf2d29984d837bc6a082798b7a9c259/gmem_research/audits/memory_opening_01/advisor/statistics.json) |
| 上轮结论、证据边界、下一步 | [当前状态](CURRENT_STATE.md) | 质疑数字或因果解释时看[独立终审](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/REVIEW.md)对应章节 |
| 是否重复旧实验 | [研究沿革](RESEARCH_HISTORY.md) | 设计开头与 EOS 实验前查[固定版本索引](EXPERIMENT_INDEX.md)中长度、边界两行 |
| 定位数据、实现、首封、正式结果 | [实验索引](EXPERIMENT_INDEX.md) | 按精确 SHA 读取目标文件与直接依赖，勿默认 main |
| 如何分工、是否分流、交回什么 | [协作约定](COLLABORATION.md) | 专用对话交接见该页第 7 节 |
| 测试、现场差异、交付故障 | [工程核验](ENGINEERING_GUIDE.md) | 核对对应入口、版本、保护区和首错 |
| 封存顺序、复审恢复 | [独立复审](REVIEW_PROTOCOL.md) | 适用当轮协议。未封存时勿看带结果的历史资料 |
| 何时更新、如何处理并发 | [维护规程](MAINTENANCE.md) | [变更记录](CHANGELOG.md)与[文件摘要](SHA256SUMS)用于验收 |

知识分支 `advisor/research-knowledge` 负责导航。读取时先解析分支 HEAD，后续文件固定在同一提交。实验按各自的不可变提交定位。旧 WAIT、DRAFT 及缺少本地缓存不构成重做理由。这里包含既往结果，不是盲审材料。
