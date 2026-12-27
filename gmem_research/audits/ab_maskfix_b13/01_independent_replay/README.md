# B13 独立只读复核（01_independent_replay）

时间：2026-12-27（UTC 约 08:35–08:37）。基准提交 `60c39969d949d1377ff6ab26637cfc84c0002ba6`。
纯 CPU、只读，不导入仓库 `gmem` 模块，不加载模型。依据为研究者转交的独立复审建议第 1–4 步。

## 文件

| 文件 | 内容 |
|---|---|
| `audit.py` | 独立核验脚本原文（未改动，含个别未使用变量） |
| `audit.json` | 结果：检查分类计数、不一致计数、终点摘要、B2 运行记录要点、按 n 的解析汇总、来源文件与 tokenizer 文件摘要 |
| `snapshot.py` | 事前/事后快照脚本（SHA256、大小、mtime_ns、HEAD、git status） |
| `before.json` / `after.json` | 两次快照原件，二者逐字节相同（243 个文件） |
| `environment.json` | 环境信息（运行后在同一主机、同一虚拟环境采集） |

原件仍在 `/tmp/b13_audit.MZvQht/`，复制后逐字节比对一致。该目录下的 `hf/` 为缓存位置，没有归档。

## 实际运行命令

脚本内固定了仓库根 `/data/lxy/agent_memory`。脚本文件用 heredoc 写入临时目录后执行：

```bash
unset LD_LIBRARY_PATH; T=$(mktemp -d /tmp/b13_audit.XXXXXX)   # 实际得到 /tmp/b13_audit.MZvQht
python3 -B $T/snapshot.py $T/before.json
# 随后有一段内联只读脚本，仅打印记录的字段名
cd $T && CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HOME=$T/hf \
  /data/lxy/agent_memory/gmem_research/.venv/bin/python -B audit.py $T/audit.json
python3 -B snapshot.py $T/after.json
# 随后有内联只读脚本比对两次快照、打印 audit.json 汇总和 raw 行首末 gpu_wall_seconds
```

内联脚本没有单独存成文件。`audit.py` 的控制台输出（原样抄录）：

```
checks 26865 mismatches 0
```

## 检查分类（合计 26,865，不一致 0）

每次 `check()` 调用计一项。逐组明细见 `audit.json` 的 `checks_by_group`。

| 类别 | 前缀 | 项数 | 内容 |
|---|---|---:|---|
| 终点权重 | `adapter.*` | 22 | 文件字节、整体与逐张量摘要、ADAPTER_OK、清单 |
| B2 运行记录 | `runtime.*` | 16 | 单次 attempt、设备、ticket、锁、读取越界、终点张量摘要 |
| 锁与封存 | `lock.*`、`counts.*`、`B_J.*`、`inputs.*` | 15 | 原始/派生/去重摘要、计数、B_J 有理数、非法请求对账 |
| 逐请求来源 | `rows.*` | 574 | 顺序与唯一性、O/H/N/plan 公共摘要、run_id、终点锁、张量摘要 |
| AR 机械 | `ar.*` | 1,299 | 逐槽前缀重建、96 与 8192 上限、EOS、前向数、特殊 token |
| FIX-J 机械 | `fix.*` | 22,768 | 初始画布、64 轮、提交数与位置、残留 MASK、trace 回放 |
| 解析与派生 | `parse.*`、`derived.*` | 2,171 | 首 EOS 解码、单次 JSON 解析、派生字段逐项比对 |

## 证据边界

- 没有每步 logits：不能复核熵排序、贪心取词和数值有限性，也不能证明 token 确由该模型产生。
- 权重实际挂载只有运行时记录可证；这里核对的是文件字节、张量摘要与记录一致。
- `read_audit` 只覆盖受守卫目录，不是进程的全部文件读取。
- 本次复核时延迟件没有事前公开摘要，结论是本地材料内部自洽，不能排除整套材料在复核前被一起改写。
- tokenizer、prompts/v3 为被核对的输入；前缀与解析逻辑是独立重写的，但所依据的序列化约定来自阅读仓库源码。
- 不含任何语义判断。
