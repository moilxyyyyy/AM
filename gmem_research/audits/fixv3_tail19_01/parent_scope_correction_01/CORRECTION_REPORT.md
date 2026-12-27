# FIXV3_TAIL19_01 父快照范围补正

- original_verify_final = HOLD_PARENT
- parent_scope_correction = PASS
- historical_parent_integrity = PASS
- frozen_asset_integrity = PASS
- supplemental_verify_final = PASS
- engineering = SEALED_WITH_DOCUMENTED_CORRECTION
- semantic = NOT_ASSESSED
- next_allowed = REPORT_ONLY

## 原错误

原始 `verify final` 在 2026-12-27T15:18:50Z 返回 HOLD_PARENT。`parent_after.json` 记录的差异是：

- 新增 `gmem_research/tests/fixv3_tail19/test_gates.py`
- 变更 `gmem_research/src/gmem/fixv3_tail19/audit.py`

原因是 bootstrap 写下的 `parent_before.json` 把整个 `gmem_research/src`、`tests`、`configs` 纳入父快照，而本轮新包在 bootstrap 时已经存在。`audit.py` 的修补和 `test_gates.py` 的新增发生在 bootstrap 之后、freeze 之前。原始比较没有把这些本轮新增路径从历史父资产中分开。

原始失败证据保持原字节：`status.json`、`commands.jsonl`、`parent_before.json`、`parent_after.json` 均未改写。原始 `status.json` 仍记录后续 `deliver` 因 `final` 未完成而返回的 HOLD_GATE。

## 授权与修正

授权仅针对父快照范围定义错误。冻结源码、协议、模型、数据、推理结果和研究阈值均未改动。补充程序位于本目录，只读原始工件。

排除规则同时要求：路径属于本轮授权新增范围、BASE `e778420af666c182a2fe2f3a76cbc67f741dcf93` 中不存在、并且属于代码提交 `4e919fa4468824e6b677b54c0c295524798f1e64`。没有排除整个 `src`、`tests` 或 `configs`。

精确排除 17 个路径，见 `excluded_paths.json`。排除后，相对当前磁盘和相对原始 `parent_after.json`，历史资产的新增、删除、内容变化和模式变化均为 0。非内容元数据差异为 0。

## 冻结资产

冻结摘要仍为 `cbc91bddfe6bbef866a721d3704bd9d4ff5b13581204b9d33d98e9d0a8baf4b2`。seal 摘要仍为 `ac758c4e7bc0a0544da8b5e7b0677e1687c0714b8a7eb3534863d93416800bd2`。

`audit.py` 当前摘要 `d708c8c6c5e97216e7fc1377546403b6387a73f706a8b2cbfa87522867541a5a` 与 freeze 锁和代码提交一致。`parent_before` 中的旧摘要是 `9e283620ed3a13213468a319e13143db3ca8781dc1ed6d9830761c8531b58761`。成功的 audit 命令结束于 freeze 之前。

`test_gates.py` 不在 `parent_before` 中，摘要 `e6372319ab40102e5a4f6a7b98295c36878ccb1935af7708dd9c26240ffb2528` 与 freeze 锁和代码提交一致。成功的 test 命令结束于 freeze 之前。

## 独立复算

19 对请求按原 seal 重放通过。J0 与历史 FIX-J 的 64 轮 active、commits 和最终 token 一致。T1 与历史 DINGO 的共同前缀为 958 个 x/y、939 个此前 z。T1 干预合计 19 次，J0 为 0 次。

独立于 `metrics.py` 的复算结果：

| 槽 | SAME | CHANGE | LOSS | GAIN | UNKNOWN |
|---|---:|---:|---:|---:|---:|
| 0 | 1 | 13 | 1 | 2 | 2 |
| 1 | 0 | 14 | 0 | 1 | 4 |

C1=14，R1=14，L1=1，纯交换 0。研究判断 `CROSS_SLOT_VALUE_SENSITIVE`。高线改为 4 或 6 时触发项不变。这些数字由原始 token 和解码文本重建，并与原草案逐项一致。

## 工作树删除

`DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md` 在 BASE、代码提交和当前 HEAD 中仍是同一 blob `65c42613753ed9cca7b4df659bf85d5b56f8fedf`。工作树中该文件当前不存在。本轮没有恢复、删除或提交该路径。Git 不保存未提交删除的时间戳，因此删除发生在本轮开始前这一点，不能由仓库对象单独证明。详见 `worktree_deletion.json`。

## 与原始失败的关系

补充验收不把原始 HOLD_PARENT 改写成首次成功。原始 `verify final` 仍然失败。补充状态单独记录在 `supplemental_verify_final.json`。
