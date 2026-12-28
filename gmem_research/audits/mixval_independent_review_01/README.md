# MIXVAL CPU 验收器独立复审

**拒绝本次验收器的 READY 声明。** 保留历史工程 INCOMPLETE、formal_route=null、semantic=NOT_ASSESSED、next_allowed=REPORT_ONLY。只认可下述文本复算范围。此分支不修订或重封任何历史包，也不把测试缺陷归因为主观造假。

复审点为 0540cfcee46ace0f42913f5859aa005909ced312。相对 9c870f1eeee03816730c2c324057a430c650a028 新增 50 项，均属 mixval_cpu_audit_01。27a15ea 至交付未见 src、tests、spec 改动。原 ZIP 的 SHA256 与声明相符，内部 47 个清单项和清单自身完整。与 Git 单独比对过 driver、challenge_runtime、certify、scoring、findings 五份源码，任务书与用户所附文件一致。以下行号均指复审点的 gmem_research/audits/mixval_cpu_audit_01/src。

## 实测反例

review.py 在独立临时目录内解包固定摘要的 ZIP。直接调用 driver.main 末尾使用的 challenge_runtime.dispatch_extra，覆盖正式 certify 及 verify-package 分支。业务判卷直接调用同一模块的 judge_case。未模拟这些返回值。当前环境缺 safetensors，未执行依赖训练模块的 CLI 顶层导入。原件和所有数据文件只读。

- certify 原样返回 0。删除 M17 或将 H07 耗时改为负值均返回 10，证明可触发拒绝。但另外 9 个独立错误副本全部返回 0，见 result.json。最严重的是用同一条虚构 stdout 路径和 PASS 替换所有 97 项记录，或移走全部 baseline、diffs、disabled 和 mutation 证据。改 dL 符号、改候选路由、将 J04、K03 或 DISABLED_E 标成 FAIL、重复 H07 键、错报 M17 规则均未被拦截。
- 对 M17、M43 的真实 findings，原版通过、只给基线失败。将预定第 5 步报成第 6 步，或将变异后的 21 报成 19，仍然通过。M48 只留下 873 行中的 EMPTY_EVIDENCE 和 ROUTE_PRIORITY 各一条，同样通过。原记录确有 114 条 RECEIPT_MISSING，测试目的是证明即使删掉它们判卷仍通过。
- 重打包且同步更新外部 SHA。未改成员的重打包通过，重复路径被拒。删除 decision.json 或更改其路由仍通过。独立使用固定原清单进行成员与内容检查，三种变异均被拒绝。

## 为什么原测试会全绿

1. challenge_runtime.py 537–572 主要按新增规则名判断，未绑定变异对象和实际数值。H17–20 仅重写单臂 sources，未联动 paired 和汇总。M43 的实际差分仍有 O/REPORT.md 的 observed=0，无法当作全链同步变异。
2. 788–857 的替身实验直接检查替身自身，E 仅凭遇到 P03 或 P05 即置成功。不能证明正式判卷拒绝了失能套件。失能报告仅存 details_n，未交付逐项证据和三份可复核补丁。
3. 859–957 的 J 测试另用 certify_bundle，识别 WRONG、reused 等人为标记，允许合成索引，未走正式 certify.py。J00 两分支均写 PASS 且随后被清空。正式 certify 对不存在但非空的日志路径放行，只对 M/P/H 强制 judge=PASS。97 项 stdout 均是原机绝对路径，20 项 stderr 为空，23 项耗时记为零。按任务书 §8 缺索引目标不能计分。无法由此判断原机是否曾执行全部任务。
4. 1058–1124、1157–1167 的 K01 最终按成员集合变化判成功，K03 按字节变化判成功。正式验包缺少独立成员及内容清单比对。958–969 的 fresh 虽算 same_findings，返回码只依赖子进程退出 10。不能由这些通过记录推断全部一致。
5. 未交付 §8 的完整逐曝光、步骤、逐轮、词表行、读取记录和测试证据。未重建两次失败尝试的运行历史。不得把 97 个索引键解释为 97 个可证实的成功测试。

## 数值证据边界

用 GitHub 历史 sources 的已解码文本和 cuts 与 gold 按 request_id 联表，核每臂 57 个文本列表摘要与新审计包一致。重新实现提取、过滤、去重、排列匹配、Q 和配对区间，逐来源核三套分数与排列。另与此前独立复审 CSV 的 238 槽文本逐项一致，CSV 未上传，本脚本无需该文件。Q_VAL 由 0 更正为 22，dL_relax 由 −0.079801 更正为 −0.091359。dL 为 −0.079801，区间 [−0.132111, −0.026501]，满足第一条停止条件。这个辅助复算只检验文本到分数，不能替代任务书从原始 token 开始的业务验收。未重新解码、核本机适配器、浮点词表或 GPU 随机流。没有事实质量结论。

## 复现与后续

在本分支仓库根目录使用 Python 3.12.16、NumPy 2.3.5 或兼容环境。脚本仅对固定 ZIP 执行取证，若哈希不符会拒绝执行包内代码。运行两次输出一致。返回 10 表示成功复现误放，20 表示未决，其他异常不得计通过。

```bash
p=gmem_research/audits/mixval_independent_review_01
work=$(mktemp -d)
rc=0
TMPDIR="$work" python -I -B "$p/review.py" "$PWD" > "$work/result.json" || rc=$?
test "$rc" -eq 10 && cmp "$p/result.json" "$work/result.json"
```

建议停止原验收循环。仅在需要新的工程合格声明时重建独立判卷。判卷应要求逐项证据可达、摘要与对象一致，精确比对变异位置和前后值，拒绝未证实的联动。所有替身和 J/K 必须走同一正式入口，有未变基线、正反对照和独立外部清单。优先保全原机已有日志，不补写已缺失的历史记录。仅凭 GitHub 无法追认本机独有证据。此脚本是固定版本的反证工具，不签发新 PASS。
