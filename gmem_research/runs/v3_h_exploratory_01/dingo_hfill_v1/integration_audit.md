# EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — INNER_DEV_H — NOT_FOR_FORMAL_CLAIMS

# DINGO H-FILL 集成审计

- 协议：`gmem-3.0-h-explore-dingo-fill-v1`
- 日期：2026-12-25
- 当前分支：`h-explore-s-assumed-v1`（未切换、未合并验证分支）
- DINGO 来源：`moilxyyyyy/AM` / `llada-structured-output-verification-v1` / `d885ae7961fb2eea2260a01c4d97044fb8fba965`

## 1. 源码同步

DINGO 源码已放到：

`gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/vendor/DINGO/`

同步清单：`sync_manifest.json`。未同步 CFG `vendor/constrained-diffusion/`，未同步 JSON-Mode-Eval、历史验证结果或模型权重。未覆盖原 EXP2 工件，未修改现有 H 探索代码。

## 2. 环境

未安装官方 `requirements-llada.txt`（`transformers==4.38.2`），也未覆盖 `gmem_research/.venv`。

独立环境：`dingo_hfill_v1/.venv`

| 项 | 实际值 | 说明 |
|---|---|---|
| Python | 3.11.18 | 独立 venv |
| torch | 2.6.0+cu124 | 通过 `.pth` 只读复用已安装运行库，避免重复下载 |
| transformers | 4.57.0 | 可加载 iLLaDA tokenizer；偏离官方 4.38.2 / 4.46.2 |
| peft | 0.17.1 | 用于加载现有 H Adapter |
| rustc | 1.101.0 | 本机原先没有 Rust，为构建 `rust_dfa` 安装 |
| rust_dfa | 已构建 | `RegexDFA().initialize("a(b|c)*d")` 成功 |

官方 DINGO 测试：`210 passed`。

## 3. iLLaDA tokenizer / mask / EOS

| 项 | 实测 |
|---|---|
| tokenizer | `/data/lxy/agent_memory/models/iLLaDA-8B-Instruct` |
| `mask_token_id` 属性 | `None` |
| `convert_tokens_to_ids("<[MASK]>")` | `5` |
| DINGO `get_mask_token_id()` | `5` |
| EOS | `<[EOS]>` / `2` |
| 词表大小 | 155121 |

DINGO 在找不到 mask 属性时会回退到原始 LLaDA 的 `126336`。本次实测走的是 `<[MASK]>` 分支，得到 iLLaDA 的 `5`，没有误用 `126336`。

`DFAMatrixStore.get_tok_name()` 要求路径名包含 `llada` 或 `dream`。iLLaDA 路径满足该条件。

## 4. H-FILL Schema DFA

约束定义见 `schema_regex.json`。约束只限制单槽 JSON 结构，不使用 gold，不限制 label 枚举。

| Schema | 状态数 | 边数 | 合法样例 | 非法样例 |
|---|---:|---:|---|---|
| V1 `["value"]` | 18 | 323312 | `["hello"]`、`["中文"]`、`["a\\"b"]` 可达 | `[]`、空字符串、非 JSON、双元素数组不可达 |
| V3 `["value","label",time_scope]` | 53 | 970035 | null / 字符串 / 中文可达 | 同上不可达 |

## 5. Adapter

Smoke Test 已用原路径加载 DLM-V1 / DLM-V3 Adapter：

- `illada_v1` SHA256 `da0a24b04bddad10f587307ad906510521405da3549b7c41c62b8b9e3fb517f4`
- `illada_v3` SHA256 `ebb1d86dce061ff357c168d08f8e7a487831b8fd84415e3d770683c3c267607a`

未改权重。两张 GPU 仍有未知进程各占约 36GB，本实验只能使用剩余显存，成本数字不能按独占 GPU 解释。

## 6. 原始输出保存

原 EXP2 特权方法 `OA/ODJ/ODS` 只保存了 `parsed/plan/valid/error_code/seconds/forwards`，没有保存模型原始 token、槽位文本或 EOS。非特权 FILL 也不完整：`AA/DA/DD` 没有原始 `text`。本 DINGO 实验会保存原始 token IDs、解码文本、EOS、DFA 状态、错误码和成本。不回写、不覆盖原 EXP2 封存文件。

## 7. 当前状态

Stage 0 已完成。Stage 1 Smoke Test 状态为 `PASS`，覆盖 V1/V3 单槽、null time_scope、Unicode、多槽 Joint/Serial、`n=0` NOOP 和短预算失败记录。多槽实现保留原 H-FILL MASK 揭示调度，再对每个活动槽做独立 DFA 约束。
