# LLaDA / iLLaDA 结构化输出能力验证报告 v1

日期：2026-12-24  
性质：独立探索性验证，非正式主实验结果。  
目录：`gmem_research/runs/llada_structured_output_verification_v1/`

未做事后 JSON 修复。Parse、Schema、Exact 分开报告。超时为 0，因此 Completion Rate 均为 100%，End-to-end Valid Rate 等于 Schema Valid Rate。

## 1. 数据与代码

| 项目 | 实际使用 | 说明 |
|---|---|---|
| DINGO 代码 | `uiuc-focal-lab/DINGO` `38b0cd8` | JSON 配置：gen_length=128, steps=64, block_length=128 |
| DINGO 数据 | `anon2525/json-mode-eval-rgx`，100 条 | 官方代码加载该集，不是裸 `NousResearch/json-mode-eval` |
| CFG 代码 | `eth-sri/constrained-diffusion` `eda1590` | max tokens=256, steps=32, temp=0.2, seed=0 |
| CFG 数据 | `eth-sri/json-mode-eval-extended` test，**269** 条 | 方案写 272，官方图脚本写 269，以实际条数为准 |
| LLaDA | `models/LLaDA-8B-Instruct` | SHA256 见 `protocol/model_sha256.txt` |
| iLLaDA | `models/iLLaDA-8B-Instruct` | 同上 |
| Qwen | `models/Qwen2.5-7B-Instruct` | AR 对照 |

H 探索轨道 DLM-V1 / DLM-V3 adapter 已从上传包移回 `train/illada_v1/adapter` 与 `train/illada_v3/adapter`。`adapter_model.safetensors` SHA256 分别为 `da0a24b0...` 与 `ebb1d86d...`，与包内清单一致。推理加载 `adapter/`，不把 `checkpoint.pt` 当作 PEFT 目录。

## 2. EXP-A：LLaDA-8B-Instruct 复现

### 2.1 DINGO + JSON-Mode-Eval（n=100）

| 方法 | Parse | Schema | Exact | 论文 Parse / Schema |
|---|---:|---:|---:|---|
| Unconstrained | 28/100 = 28% | 27/100 = 27% | 18/100 = 18% | 91% / 87% |
| Greedy Constrained | 98/100 = 98% | 97/100 = 97% | 23/100 = 23% | 79% / 78% |
| Best of Unconstrained + Greedy | 99/100 = 99% | 98/100 = 98% | — | 99% / 99% |
| DINGO | 98/100 = 98% | 98/100 = 98% | 28/100 = 28% | 100% / 100% |

无约束结果明显低于论文。失败样本常见 markdown 代码块和单引号 Python 字典；官方 evaluator 按严格 JSON parser 计失败。约束解码接近论文，但 DINGO 未达到 100%。剩余失败主要是 JSON 字符串中的控制字符，以及个别 schema 枚举不匹配。

当前公开 DINGO 仓库已不是论文投稿时的原始快照，这是复现差异的候选原因之一，尚未把差异直接归因于模型能力。

### 2.2 CFG Constrained Decoding + JSON Schema（n=269，seed=0）

论文主表是 4 个 seed 的汇总；本轮先完整跑 seed=0。

| 方法 | Parse | Schema | Exact / Functional | 论文 Syntax / Functional |
|---|---:|---:|---:|---|
| Vanilla | 215/269 = 79.9% | 201/269 = 74.7% | 121/269 = 45.0% | 77.5% / 43.1% |
| Constrained，不采样有效补全 | 239/269 = 88.8% | 236/269 = 87.7% | 134/269 = 49.8% | 89.0% / 49.5% |
| Constrained，采样有效补全 | 269/269 = 100% | 266/269 = 98.9% | 134/269 = 49.8% | 100% / 49.5% |

CFG 复现与论文接近。100% 只出现在“采样有效补全”的 Parse 上；Schema 仍是 98.9%，Exact 仍约 50%。格式有效不等于内容正确。

按当前决定，CFG 只保留 seed=0，不再跑 seed 1–3。

## 3. EXP-B：迁移验证

### 3.1 iLLaDA 兼容性

- 官方 DINGO LLaDA 环境 `transformers==4.38.2` 无法加载 iLLaDA tokenizer。EXP-B 改用 `transformers==4.52.2`，未改约束算法。
- iLLaDA chat template 拒绝 system role。运行时把 system 文本并入 user，prompt 内容不变。
- iLLaDA mask id 是 5，不是 LLaDA 的 126336。DINGO / CFG 的 mask 解析改为读取 tokenizer，约束算法未改。

### 3.2 iLLaDA DINGO 设置（n=100）

| 方法 | Parse | Schema | Exact |
|---|---:|---:|---:|
| Unconstrained | 0/100 = 0% | 0/100 = 0% | 0/100 = 0% |
| Greedy Constrained | 97/100 = 97% | 96/100 = 96% | 1/100 = 1% |
| DINGO | 99/100 = 99% | 97/100 = 97% | 1/100 = 1% |

无约束输出全部以 `<think>` 开头，128 token 预算内几乎完不成 JSON。约束解码能把格式有效率拉到 96%–97%，但 Exact 只有 1%。这说明格式约束没有解决内容正确性。

### 3.3 iLLaDA CFG 设置（n=269，seed=0）

| 方法 | Parse | Schema | Exact |
|---|---:|---:|---:|
| Vanilla | 221/269 = 82.2% | 218/269 = 81.0% | 147/269 = 54.6% |
| Constrained，不采样有效补全 | 237/269 = 88.1% | 235/269 = 87.4% | 148/269 = 55.0% |
| Constrained，采样有效补全 | 264/269 = 98.1% | 261/269 = 97.0% | 148/269 = 55.0% |

在 CFG 的 256 token 预算下，iLLaDA 无约束 Parse 高于同设置 LLaDA；约束后 Exact 也略高。仍未达到 100% Schema。

### 3.4 Qwen2.5-7B-Instruct AR 对照

| 数据集 | n | Parse | Schema | Exact |
|---|---:|---:|---:|---:|
| JSON-Mode-Eval | 100 | 94% | 93% | 79% |
| JSON Schema | 269 | 100% | 98.9% | 60.2% |

Qwen 在相同 prompt 和严格 JSON 评分下，Exact 明显高于当前 DLM 设置。

### 3.5 H 轨道 DLM-V1 / DLM-V3 adapter

这两臂是探索性 SFT 权重，不是正式主实验。测试集、prompt 和解码配置与上面的 iLLaDA EXP-B 相同。

DINGO 设置，JSON-Mode-Eval，n=100：

| 模型 | 方法 | Parse | Schema | Exact |
|---|---|---:|---:|---:|
| iLLaDA base | Unconstrained | 0/100 = 0% | 0/100 = 0% | 0/100 = 0% |
| DLM-V1 | Unconstrained | 62/100 = 62% | 62/100 = 62% | 49/100 = 49% |
| DLM-V3 | Unconstrained | 51/100 = 51% | 51/100 = 51% | 42/100 = 42% |
| iLLaDA base | DINGO | 99/100 = 99% | 97/100 = 97% | 1/100 = 1% |
| DLM-V1 | DINGO | 100/100 = 100% | 100/100 = 100% | 7/100 = 7% |
| DLM-V3 | DINGO | 100/100 = 100% | 100/100 = 100% | 6/100 = 6% |

CFG 设置，JSON Schema，n=269，seed=0：

| 模型 | 方法 | Parse | Schema | Exact |
|---|---|---:|---:|---:|
| iLLaDA base | Vanilla | 221/269 = 82.2% | 218/269 = 81.0% | 147/269 = 54.6% |
| DLM-V1 | Vanilla | 73/269 = 27.1% | 59/269 = 21.9% | 16/269 = 5.9% |
| DLM-V3 | Vanilla | 117/269 = 43.5% | 106/269 = 39.4% | 37/269 = 13.8% |
| iLLaDA base | Constrained，不含补全 | 237/269 = 88.1% | 235/269 = 87.4% | 148/269 = 55.0% |
| DLM-V1 | Constrained，不含补全 | 125/269 = 46.5% | 125/269 = 46.5% | 26/269 = 9.7% |
| DLM-V3 | Constrained，不含补全 | 161/269 = 59.9% | 160/269 = 59.5% | 42/269 = 15.6% |
| DLM-V1 | Constrained，含有效补全 | 262/269 = 97.4% | 260/269 = 96.7% | 26/269 = 9.7% |
| DLM-V3 | Constrained，含有效补全 | 262/269 = 97.4% | 257/269 = 95.5% | 42/269 = 15.6% |

H SFT 对两类任务的影响方向相反。在 DINGO / JSON-Mode-Eval 上，adapter 明显提高了无约束格式有效率和 Exact，约束后 Schema 到 100%，但 Exact 仍很低。在 CFG / JSON Schema 抽取任务上，adapter 的无约束和约束 Exact 都明显低于未微调 iLLaDA。失败样本里常见字符串被截断或插入空格，例如 `"PRO "TOTYPE-G-GAMMA-FAIL-03"`。

## 4. 对验证问题的回答

1. 论文数字能否独立复现？  
   CFG seed=0 与论文接近。DINGO 约束臂接近，但无约束臂显著偏低，100% 未复现。
2. 100% 是模型自身能力，还是约束解码？  
   主要来自约束解码。LLaDA 无约束 DINGO Parse 仅 28%；CFG 的 100% Parse 依赖有效补全采样，Exact 仍约 50%。
3. iLLaDA 是否具备类似能力？  
   在官方 DINGO 的 128 token 设置下，无约束几乎不能产出合法 JSON；加上约束后格式有效率可到 97% 左右，但 Exact 极低。CFG 256 token 设置下表现更好。
4. H 轨道低格式有效率是否可能来自训练或推理配置？  
   会。H SFT 提高了 JSON-Mode 无约束格式有效率，但 CFG JSON Schema 抽取的 Exact 明显下降。推理预算、chat template、mask id 和是否约束同样会改变格式有效率。不能把 H 轨道低合法率单独归因于 DLM 架构。

## 5. 未完成项

- CFG 论文 seed 1–3 按当前决定不再跑，seed=0 作为本轮充分结果。
- DINGO 无约束复现差异的进一步核对：代码版本、解码细节、是否存在未公开的后处理。
- 这些 adapter 结果只属于探索性验证，不登记为正式主实验。
