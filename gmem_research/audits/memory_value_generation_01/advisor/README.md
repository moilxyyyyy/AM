# 独立复审与离线复算

先读 [REVIEW.md](REVIEW.md)。全部原判在 [afedc9f](https://github.com/moilxyyyyy/AM/commit/afedc9f8b3373591908028493c3c9a9e15209451) 单独封存。后一次提交增加本报告与复核材料。GitHub 页面可以检索 [逐题表](triples.csv) 和 [逐请求表](votes.csv)。随附离线包另有独立 HTML 检索页。

## 复算

在本审计分支或离线包的根目录执行下行。需要 Bash、Python、NumPy、sha256sum 和 cmp，无需网络、GPU 或其他项目依赖。实测 Python 3.12.16 和 NumPy 2.3.5。使用干净的环境，关闭 Python 优化选项。结果写入新建临时目录，路径见首行。

```bash
bash gmem_research/audits/memory_value_generation_01/advisor/reproduce.sh
```

- [replay.py](replay.py) 从开发输入独立构造提示并复算轨迹，输出 [engineering.json](engineering.json)。公开端只验证已有词元与锚点，不能重新分词。另跑未改动的冻结验收器。
- [check_votes.py](check_votes.py) 重新绑定每条记录，复原盲读次序和摘要，核查理由、提取和同判。此检查针对实际出现的外壳和短片。原判由顾问逐条给出，不能通过程序再生产。[checkpoints.json](checkpoints.json) 是当时 8 个 DRAFT 分片的摘要记录。可按 48 行切分 [labels.jsonl](labels.jsonl) 复核。标签与首封 SHA 都受外层 SHA256SUMS 保护。
- [mutate.py](mutate.py) 在独立副本修改内容并更新外层锁及清单，核对五次内部拒绝。模拟测试可另跑 `CUDA_VISIBLE_DEVICES="" OPENBLAS_NUM_THREADS=1 python -B valuegen/tests.py`，其中用到了历史逐条标签，应在封存后使用。
- 封存 SHA 作为冻结入口的强制参数。[result.json](result.json) 含原始双路结果和 6 个时点。浮点比较容差 1e-11。用 [derive.py](derive.py) 从原记录和标签另核主指标、转移、历史与全时点，重建下列表格。统计表受浮点序列化影响，核对依据为数值结果。
- [statistics.csv](statistics.csv) 列出全部面板、子组和指标。pair 的第二个字母是基准，先读 total0 再读 total1。n 为请求数，den 为两边各自的原始分母。比例的 base 与 compared 是来源等权百分数，delta、lo、hi、sources 和 leave_one_out 为百分点。units 已除以 3。end 和 chars 是每请求词元数、字符数。子层内来源可有不同观测数，直接相除可能不同。
- [transitions.csv](transitions.csv) 列三种配对各 128 个严格转移和未合并的主题转移。keep 为均正确，loss 为损坏，rescue 为救回，fail 为均失败。结果 JSON 的转移把严格正确单独标成 yes。
- [old_A.csv](old_A.csv) 逐一列出前后理由及每个变化字段。[sensitivity.csv](sensitivity.csv) 对照旧严格标签。历史 C、L 仅用于核分层。
- [timeline.csv](timeline.csv) 按轮列前八位 EOS 数、锁定数、首位状态、最终截断位的候选与实际写入数，分全体、残片及有正文。hidden 是该组终态截断后的非 EOS 总数，各轮重复，不可累加。[rounds.csv](rounds.csv) 为逐请求 64 轮明细。p0 是首位已写词元或当前候选，endPick 只含未写的最终截断位候选。槽位零基，轮次一基。主分析仅使用任务书固定的六轮。
