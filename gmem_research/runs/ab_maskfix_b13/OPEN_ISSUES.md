# OPEN ISSUES（B13_FRESH_ONLY）

EXPLORATORY_ONLY · T2_H · S_ASSUMED · OUTPUT_REVIEW_ONLY · INNER_DEV · SINGLE_SEED · NOT_FOR_FORMAL_CLAIMS

- execution=WAIT_CHANNEL stage=review
- pending: ['review', 'score', 'decide', 'final', 'deliver']
- reason_codes: ['WAIT_CHANNEL: DATA/reviewer_registry.json is missing']
- next_command: review plan

## 当前暂停点

- WAIT_CHANNEL：缺 `DATA/reviewer_registry.json`。模板见 `DATA/reviewer_registry.template.json`（三个角色，三个不同模型族，信息须由操作者按界面实际显示填写）。
- 下一条合法命令：填好后 `review register`（status.json 的 next_command 仍显示较早的 `review plan`，plan 已完成），再 `review pack --phase CAL`。尚未生成任何评审包，零转交。
- 未完成：CAL、B 评审、review finalize、score、decide（终版）、report（终版）、verify --scope final、盲评暂缓材料的补交。

## 偏离与需说明事项

1. B2 命令序列（infer-pair → structural → infer-serial → seal → verify pred）执行了两遍。第一遍 07:25:43Z 起实际完成生成（logs/001_*），第二遍 07:59:32Z 起只做幂等复核（logs/002_*，infer-pair 返回 ALREADY_COMPLETE，未申请 GPU）。每臂仅一次 LAUNCH、57 个不重复请求。gpu.log 控制台转录只保留第二遍。
2. 冻结的报告模板缺 §14 第 3 项的逐臂空白/EOS/错误类别明细。补充表 `OUT/eval/structural_supplement.json` 由一次性脚本从封存预测计算（非冻结代码），盲评结束前暂缓公开。终版还需核对 §14 第 4、5 项是否需要同样的补充表。
3. `OUT/logs` 中 structural 命令的标准输出含两臂合法请求的汇总计数（不含映射、预测或票），按清单规则进入了归档。评审者不得获得仓库地址。
4. 冻结前有一次 preflight 返回 HOLD_EXISTING_RUN（logs/001_preflight）：CLI 自身的写锁目录被误判为既有运行。修复提交后重跑通过（logs/002_preflight）。
5. 冻结前用合成全链测试发现并修复：续训时当轮监督计数清零，会使 FIX 终点检查误报 HOLD_TRAIN。
6. 按任务书第 1 节关闭了 SwanLab 与线上跟踪（与此前“训练都挂 SwanLab”的常规要求不同）。训练曲线见 `DATA/train/<arm>/metrics.jsonl`。
7. 测试范围仅 tests/ab（按 marker 排除 gpu/real_review/later_stage）与 tests/ab_b13；未运行依赖历史评审的全仓用例。
8. deliver 命令自身的 stdout/stderr 日志在清单中是打包时刻的内容；其后续输出只写回传，打包后按清单内容还原。
9. 可选的 A_REL 未启动。

## 运行环境

运行允许共享 GPU，耗时仅描述本次环境。仅 B0 启动时观测到外部占用（所用卡约 5 GB）；B1、B2 启动时为 NOT_OBSERVED。无 OOM、无换卡、无重试。
