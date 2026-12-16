# E0 审计

协议 `gmem-2.0`，数据 AlpsBench `9930dc7c86aefc17b6833838b87453368807789c`，`dataset_version=v4`。

公开文件按 checkout 里的 LFS 指针核对了 SHA256 和字节数后才替换指针。没有读取 hidden 或 private_gold。validation 的金标没有进入容量搜索；容量只在 fit 上计算。

- dev 与 validation 的 session 没有交集，5-gram Jaccard≥0.85 的跨划分冲突为 0。
- 两个任务共享 session，因此共享划分。908 条 dev 行分成 fit 770 行、inner_dev 138 行。
- dev 上 908 条的 delta 重放全部通过。
- 按预定规则选中的共享容量是 `old_cap=8`、`insert_cap=6`、`slot_width=64`、`plan_width=48`、`full_width=384`。fit 覆盖率 T1 0.927、T2 0.956。这是达到 90% 后预留画布最小的组合。
- 证据可见性目前只是自动子串代理：fit 的 T2 里有文本证据的条目，约 0.804 能在可见对话里找到原文。人工标注仍是 pending，这个比例不是人工可见率。

G0 证据已写入 `runs/pilot42/locks/G0.evidence.json`，`decide --gate G0` 的结果是 PASS。
