# 独立复审与回传

这是一份工作流程。具体数目、字段、盲法、门槛及解锁顺序由每轮事前冻结的任务书决定。本文末尾包含历史封存链接，不能作为新的盲审数据源。

## 进入与恢复

- 长期顾问依据[分流规则](COLLABORATION.md)第 7 节决定是否另开。准备不含预判、臂别、旧标签或效果汇总的最小任务页，附源版本与允许读取的文件。专用顾问不运行模型、训练或派发 Cursor。
- 先确认研究编号、冻结版本、输入和阅读顺序摘要、已完成绑定、分片与首封状态。发现同一版本已有终审则承接，不凭临时目录缺失重判。已见聚合结果必须披露。若冲突，保存原件并报告影响范围。
- 审查工程差异并依协议独立验证。缺少证据时区分可查与不可查部分，工程冲突未解不得做依赖该证据的科学分流。

## 逐条与封存

1. 依事前打散顺序，按原 O/N、题面、必要命题和要点逐项核实，只对实际表达判分。输出相同仍保留不同绑定。元数据不能替正文补事实。严格区分内容、包装和错误外壳。既往本轮为单顾问，格式可暴露条件。
2. 每批写出 DRAFT 与摘要，保留精确绑定、已完成数、下一项、异常和暴露状态。可复用证据展示，不能以抽样代替全量判读。未封存只做非聚合的完整性、字段和一致性检查。无意暴露时保留记录。
3. 全部完成后先单独提交原判和摘要至该轮独立审计分支。按实际 SHA 回读全文、摘要、绑定唯一性和母集合。不得先看效果再修原判。更正须保留初稿与依据。
4. 按协议解锁分臂统计，独立复算第二路，核对分母、配对单元、转移、反例、历史敏感性和时间线。统计冲突先查首差，不挑有利版本。按冻结顺序裁决，区分形式、切题、严格事实和证据局限。
5. 回传裁决、核心统计、反例、证据边界、封存摘要和固定提交、下一步。长期顾问核版本后更新[研究断点](CHECKPOINT.json)与相关页。中断只交付断点、问题及恢复方法，不能冒充完结。

## 已完成的先例

正文生成轮的 [原冻结要求](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/TASK.md) 第 7–8 节、[原判首封](https://github.com/moilxyyyyy/AM/commit/afedc9f8b3373591908028493c3c9a9e15209451)、[完整性检查](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/check_votes.py)、[独立派生](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/derive.py) 和 [独立终审](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/REVIEW.md) 供追溯。旧 DRAFT 为过程留痕。不能把历史实验数目、门槛直接移植到下一轮。
