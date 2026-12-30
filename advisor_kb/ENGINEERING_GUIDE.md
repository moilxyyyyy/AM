# 工程指南｜按阶段核验

本页用于已有授权的任务和针对性的故障定位。历史任务书中的命令不自动取得新授权。当前正文生成复审已结束。

## 版本与数据

1. 锁定仓库、冻结提交 REF、实际执行代码 DOC、结果 TIP、输入清单与冻结门槛。现场改动须保留补丁、原因与验证。只看主分支会错过研究分支上真实入口。服务器远端曾用 github，核实目标，勿假定 origin。
2. 逐目录验证路径集合、大小及原字节摘要，不改换行。单次提交可见文件数曾截在 300，必须检查树是否截断。精确集合内不要写审计输出。检查重复 ID、遗漏、越界和未授权附加件。
3. 从输入独立重建被试、条件、顺序、配对与预算。等长之外还需验证差异坐标、保护区、未匹配输入和长度相同的错误替换。以当轮冻结协议为准。
4. 冷启动真实入口，固定版本并隔离同名模块、相对路径和缓存。先用正确夹具验证，再复制并故意破坏关键条件，重算外层摘要，确认内部检查仍拒绝。生产验收器自身的 PASS 不足以证明独立正确。

## 现场、故障与恢复

- Cursor 负责真实分词器、模型和挂载、GPU、私有数值、日志、发布与回读。允许在冻结边界内最小修复路径、启动、设备、网络与交付。模型、样本、语义、解码、门槛、统计条件冲突须留首错并暂停。
- 获准使用共享 A100 时只在分配范围内选剩余显存最大的卡，有正余量可尝试。无需独占、等待低利用率或固定显存阈值。不能清卡或杀其他进程。明确 OOM 风险。
- 确认零前向才按原约定排障后继续。进度不明查本任务进程、锁、日志、已交付 ID 和远端。首批计入预算，交付失败只修交付，不重跑或挑样。
- 回执列出版本、实际计数、差异、首错、证据位置和未核项。禁止公开密钥、权重、私有浮点矩阵、整段日志、本机缓存和聊天材料。日志留现场，只要求解决实际冲突所需的最小证据。

## 正文生成轮核验范例

[冻结协议](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/TASK.md) 第 1–3、7–9 节记录设计、复审与边界。[输入](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/evidence.tsv)和 [锁及清单](https://github.com/moilxyyyyy/AM/blob/1a18080625491e6a42a904ce0aba30a87c94e59b/experiment_artifacts/memory_value_generation_01/MANIFEST.sha256) 为固定版本。[独立回放](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/replay.py) · [变异用例](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/mutate.py) · [验收记录](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/engineering.json) · [复算说明](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/README.md)。

本轮公开文件 394 个，清单不含自身，计划、首批、余批三锁相连。128 个三元组、384 请求、24,576 轮、1,001,472 个排序项、36,864 次写入和 80 条旧 A 历史轨迹按终审通过。曾用 Python 3.12.16、NumPy 2.3.5 完成公开 CPU 验证，不能替代服务器真实分词、模型或私有分数验证。引用这些计数时注明为既有审计结果。
