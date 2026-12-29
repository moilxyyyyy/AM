# MEMORY_EVIDENCE_LOCALIZATION_01 独立审计

阅读 [REVIEW.md](REVIEW.md)。审计分支的第一个提交 b2c8f0ef3335d69a582b92548a4837d26c1f2d97 仅在原结果上新增 labels.jsonl 与 labels.sha256。后续报告没有改判。

## 从仓库复算

完整检出本审计分支，在仓库根运行以下命令。结果写入新临时目录。只需 Python 和 NumPy，无需 GPU。复核使用 Python 3.12.16 与 NumPy 2.3.5。不同环境的浮点序列化末位可能不同，主程序会按冻结容差进行双路核对。

```bash
bash gmem_research/audits/memory_evidence_localization_01/advisor/reproduce.sh
```

## 从离线包复算

在解压目录中核对完整性并运行。snapshot 包含 2,791 个按结果提交的 Git blob 摘要校验过的文件，未包含私有浮点行和模型。判读原件固定保留，脚本只复算审核与统计。

```bash
sha256sum --quiet -c SHA256SUMS
cd snapshot
bash ../advisor/reproduce.sh
```

## 索引

- triples.csv 每行一组三条件。A 为原始，C 为全零行标记，L 为真实定位。R 为脱条件 reading.jsonl 一基行号。votes.csv 含 240 次绑定、原文、必要命题、理由、十个布尔及结构判定。两个对照仅在 traces.csv 中。
- LC 为 L 减 C，LA 为 L 减 A，CA 为 C 减 A。moves.csv 含每项比较的完整前后 ID 与结果，flow.csv 含转移矩阵与 ID，sources.csv 为来源差、留一、另一题与正确之间的净转移。metrics.csv 为 756 项指标，before/after 是计数或词元总和，level0/level1 和区间为等权值，比例乘 100 后为百分数，end 的单位为词元。result.json 由复算生成，离线包内另有原始副本。
- markers.csv 核对 106 个标记坐标。target_summary.csv 将每题六次输出合并。fragment_history.csv、trajectory_extra.csv、cl_comparison.csv 为事后轨迹分析。sensitivity.csv 只列事后统一口径的敏感性，不改变原判。
- replay.py 不依赖项目模块。extract.py 汇集已验双路统计与逐题理由。diagnose.py 追踪可见边界。robust.py 对替代口径分别执行冻结双路核验。github.json、blobs.txt 保存核对用的提交、范围与 Git 对象摘要。单人语义判读无法由脚本自动复现。
