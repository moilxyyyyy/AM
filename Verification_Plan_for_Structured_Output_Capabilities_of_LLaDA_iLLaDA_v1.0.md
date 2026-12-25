# LLaDA / iLLaDA 结构化输出能力验证方案 v1.0

**性质：** 独立探索性验证  
**目标：** 复现公开论文中的 DLM 结构化输出结果，并检验其在当前 iLLaDA 模型上的可迁移性。

## 1. 验证目的

验证以下两个公开研究结论：

1. 原始 LLaDA-8B-Instruct 在 JSON 结构化生成任务中，可以达到较高的 JSON 格式有效率。
2. 采用 DLM 专用约束解码后，可以显著提高结构化输出的语法有效率，部分实验达到 100%。

重点回答：

- 论文中的数字能否独立复现？
- 100% 是模型自身能力，还是约束解码带来的结果？
- iLLaDA 是否也具备类似能力？
- 当前 H 探索轨道的低格式有效率是否可能来自训练或推理配置，而非 DLM 架构本身？

## 2. 公开研究及待验证指标

### 研究 A：DINGO

论文：*DINGO: Constrained Inference for Diffusion LLMs*（NeurIPS 2025）。

测试模型：LLaDA-8B-Instruct。

数据集：JSON-Mode-Eval，共 100 条测试样本。

论文报告：

| 解码方法 | JSON 可解析率 Parse | Schema 有效率 Acc |
|---|---:|---:|
| Unconstrained | 91% | 87% |
| Greedy Constrained | 79% | 78% |
| Best of 两种方法 | 99% | 99% |
| DINGO | 100% | 100% |

注意：91% 指 JSON 语法可解析率，不是 Schema 通过率；87% 才是同时满足 JSON 语法和指定 Schema 的比例。

DINGO 使用 JSON Schema 转换得到的正则表达式约束 DLM 解码。

论文主要配置：
- 输出长度：128 tokens
- Diffusion steps：64
- Blocks：1

### 研究 B：Constrained Decoding of Diffusion LLMs with Context-Free Grammars

论文：Niels Mündler 等，ICLR 2026。

测试模型：LLaDA 8B，以及其他三个 DLM。

JSON 数据集：272 条经验证的合成样本。

LLaDA 8B 的结果：

| 解码方法 | JSON 语法有效率 | Functional Correctness |
|---|---:|---:|
| Vanilla | 77.5% | 43.1% |
| Constrained（不采样有效补全） | 89.0% | 49.5% |
| Constrained（采样有效补全） | 100% | 49.5% |

主要配置：
- Diffusion steps：32
- 最大输出长度：256 tokens
- Temperature：0.2

重要区别：100% 指语法有效率，不代表生成内容正确。论文中 Functional Correctness 只有 49.5%。

## 3. 实验设计

### EXP-A：原始论文复现

使用原始模型：

`GSAI-ML/LLaDA-8B-Instruct`

分别复现：

1. DINGO + JSON-Mode-Eval。
2. CFG Constrained Decoding + 272 条 JSON Schema 数据。

尽可能使用论文作者公开的原始代码、数据、Prompt 和推理配置，不自行修改算法。

每个数据集必须运行完整测试集，不得挑选容易样本。

### EXP-B：iLLaDA 迁移验证

使用：

`GSAI-ML/iLLaDA-8B-Instruct`

在 EXP-A 相同的测试集、Prompt 和评估脚本上运行。

至少测试：
- iLLaDA 原始 Base/Instruct 权重，无约束解码。
- iLLaDA 原始 Base/Instruct 权重，约束解码。
- H 探索轨道的 DLM-V1 adapter。
- H 探索轨道的 DLM-V3 adapter。

H adapter 测试必须等 EXP2 完成后进行，不得干扰正在运行的 EXP2。

同时使用 Qwen2.5-7B-Instruct 作为 AR 对照。

如果官方约束解码代码与 iLLaDA 不兼容，先记录兼容性问题，不得擅自修改约束算法后宣称复现成功。

## 4. 统一评价指标

必须分别报告以下指标：

| 指标 | 定义 |
|---|---|
| JSON Parse Rate | 输出能否被 JSON Parser 正确解析 |
| Schema Valid Rate | 是否满足全部必需字段、类型和 Schema 约束 |
| Exact / Functional Accuracy | 字段内容是否正确，与标准答案比较 |
| Completion Rate | 是否完整结束，无截断、超时或异常终止 |
| End-to-end Valid Rate | 将超时、截断等失败也计入分母后的整体有效率 |

不得将 JSON 可解析率、Schema 有效率和语义正确率混为一谈。

不得使用事后 JSON 修复、字段补全或人工修改来提高主指标。

约束解码必须作为独立实验臂报告，不能替代无约束生成结果。

## 5. 验收标准

1. EXP-A 能够使用公开数据、公开模型和作者代码复现论文结果。
2. 对每项结果提供样本数、成功数、失败数和百分比。
3. DINGO 的 100% 结果必须单独报告语法有效率、Schema 有效率及超时情况。
4. EXP-B 单独报告 iLLaDA 与原始 LLaDA 的差异，不得直接套用原论文指标作为预期结果。
5. 分析约束解码对语义正确率的影响，不能仅凭格式有效率判断方法成功。

若复现结果与论文有明显差异，先检查模型版本、数据版本、Prompt、推理参数和代码版本，不得直接归因于模型能力。

## 6. 交付物

保存至独立实验目录，建议：

`gmem_research/runs/llada_structured_output_verification_v1/`

至少包含：

- 实验协议与配置。
- 模型和数据版本、SHA256。
- 两个公开数据集及其完整性记录。
- 各模型、各解码方法的原始生成 JSONL。
- 自动评价代码。
- 逐样本评价结果。
- 汇总报告及失败案例分析。
- 环境、代码版本和运行日志。

## 7. 实验边界

- 不进行任何 SFT 重训。
- 不修改现有 adapter 或 checkpoint。
- 不修改 EXP2 运行工件。
- 不修改正式 v3.2 研究协议、G0、G1 或正式验证集。
- 不将本实验结果登记为正式主实验结果。

**最终目标：** 独立验证 DLM 是否能够可靠生成严格结构化输出，并区分模型自身生成能力、SFT 训练影响和约束解码的贡献。

本实验完成后，再决定是否需要针对 iLLaDA 的结构化输出问题开展专门的训练或推理消融研究。

---

## 参考文献

1. Suresh et al. (2025). *DINGO: Constrained Inference for Diffusion LLMs*. NeurIPS 2025.
   https://arxiv.org/abs/2505.23061

2. Mündler et al. (2026). *Constrained Decoding of Diffusion LLMs with Context-Free Grammars*. ICLR 2026.
   https://arxiv.org/abs/2508.10111

3. DINGO 官方代码：
   https://github.com/uiuc-focal-lab/DINGO

4. CFG Constrained Decoding 官方代码：
   https://github.com/eth-sri/constrained-diffusion

5. LLaDA 官方模型：
   https://huggingface.co/GSAI-ML/LLaDA-8B-Instruct

6. iLLaDA 官方模型：
   https://huggingface.co/GSAI-ML/iLLaDA-8B-Instruct
