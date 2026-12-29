# MEMORY_COMPETITION_01 审计目录

先看 MEMORY_COMPETITION_01_REVIEW.md。标签在上一个提交 8ef92770a780ce2bb33fa9fa21b78f91351d981a 固定，父提交是正式结果 3573a37096bc0557261f7fdc109b7005b3950eda。主结果使用该提交的任务书和两套统计程序。全部步骤仅需 CPU。

## 离线复算

压缩包含 snapshot 目录（所用 2,523 个仓库文件）与 advisor 目录。解压后在根目录先运行 sha256sum -c SHA256SUMS。若要保留原始文件，先复制一份到可写目录。用 Python 3.12.16 和 NumPy 2.3.5 测试。脚本在自己的目录重写派生 CSV、JSON 和日志，不改标签或结果分支。

```bash
cd snapshot
bash ../advisor/reproduce.sh
```

## 从 GitHub 复算

在完整检出的审计分支根目录执行下列命令。仅运行公开回放、材料复核、轨迹回放和双路统计。历史顾问标签只随离线包提供。缺旧判时主统计正常完成，跳过旧判敏感性和探索性历史扩展。需要复现扩展时，将顾问包中对应 SHA-256 的 boundary_labels.jsonl 复制至下列临时目录再运行。不要用长度轮或本轮标签代替。

```bash
D="$(mktemp -d)"
cp -R gmem_research/audits/memory_competition_01/advisor/. "$D/"
bash "$D/reproduce.sh"
```

## 索引

- pairs.csv 为全部 48 对，votes.csv 为 96 条判读、原文、绑定、首 EOS 位置与写入轮次。R 为 reading.jsonl 的一基行号。前者和后者均由 score_review.py 按绑定恢复。labels.jsonl 固定人工判读，程序不能重新生成人工判断。
- metrics.csv 含 180 行。除 end 为词元数，A 和 B 均为来源等权比例，delta 为 B 减 A，lo 和 hi 为分位区间，count_or_sum 为请求原始总计。sources.csv 为来源贡献和留一，focus.csv 行为原始、列为替换。result.json 保留两个程序逐字段核对过的完整统计。
- 离线包另含 github.json 和 snapshot.txt，列出查验时分支、父链、结果变更和依赖 blob。cases.csv、edits.csv、cross_version.csv 核对输入。traces.csv 连接运行 ID、绑定和回放摘要。完整轨迹在 snapshot/experiment_artifacts/memory_competition_01/runs。
- old_differences.json 列 13 个差异及双方理由。alternative_only.json 是对两侧应用历史口径的差异表，仅用于敏感性。alternative_metrics.csv 保留替代统计。history.csv 比较题目轮同题与异题候选、边界轮及本轮。natural 和 early 为历史原判，A 和 B 为本轮重新判读。辅助统计不改变分流。
- 离线页面从已有记录渲染，可按来源、状态、标识或文字检索。无需网络。SHA256SUMS 校验压缩包内容。不同 Python 或 NumPy 版本可能造成序列化末位差异，优先看双路核验。
