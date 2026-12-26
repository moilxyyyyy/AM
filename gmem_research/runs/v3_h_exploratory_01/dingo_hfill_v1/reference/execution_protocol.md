# LLaDA / iLLaDA 结构化输出能力验证：执行协议

日期：2026-12-24  
性质：独立探索性验证，不进入正式 v3.2 主实验，不修改 EXP2 工件。  
依据：`Verification_Plan_for_Structured_Output_Capabilities_of_LLaDA_iLLaDA_v1.0.md`

## 本机运行约束

- GPU 只能通过 Slurm / gpuq 提交。登录节点直接跑 CUDA 会被拒绝。
- 个人账号 `u_cj`：单任务最多 2 张整卡；所有排队+运行任务合计最多 2 张。
- 默认池为 high（GPU 4-7，最长 48 h）。low 池仅调试。
- 提交时不设置 `CUDA_VISIBLE_DEVICES`。
- 为提高墙钟效率，优先提交两个独立的 1-GPU 任务，而不是一个占满 2 卡后必须整组释放的任务。

## 文档效力

现行执行依据是本验证方案，而不是过时交接说明：

- `HANDOFF.md` 与进度快照仍写 EXP2 在原机器 tmux 中运行、双卡评估。本工作区是 GitHub 克隆，EXP2 进程不在本机，adapter 目录只有配置、没有权重。
- 原 README / HANDOFF 中的 `gmem_research/.venv` 与已有共享模型在本克隆中不存在。
- 验证方案写 CFG JSON 集为 272 条；官方仓库 `eval/figures/dllm.py` 写 269。实际下载的 `eth-sri/json-mode-eval-extended` test split 为 **269** 条。完整跑完这 269 条，不抽样，并在报告中记录与方案 272 的差异。
- DINGO 官方代码加载的是 `anon2525/json-mode-eval-rgx`（JSON-Mode-Eval 加 regex），不是裸的 `NousResearch/json-mode-eval`。EXP-A 跟随作者代码与数据。

## 模型

下载到 `/data/lxy/agent_memory/models/`：

- `GSAI-ML/LLaDA-8B-Instruct`
- `GSAI-ML/iLLaDA-8B-Instruct`
- `Qwen/Qwen2.5-7B-Instruct`

H 探索轨道 DLM-V1 / DLM-V3 adapter 权重未随 Git 提供。该项按方案等待 EXP2，且当前无法加载缺失权重。

## 实验臂

EXP-A（论文复现，不改算法）：

1. DINGO + JSON-Mode-Eval，LLaDA-8B-Instruct  
   unconstrained / greedy constrained (`ar_constrained`) / DINGO (`diffusion_constrained`)  
   gen_length=128, steps=64, block_length=128
2. CFG constrained decoding + JSON Schema，LLaDA-8B-Instruct  
   vanilla / constrained（含与不含有效补全采样，按官方 checker 分别报告）  
   max tokens=256, steps=32, temperature=0.2, seed=0。按当前决定，seed=0 足够，不再跑 seed 1-3。

EXP-B：同一测试集、Prompt、评估脚本，换 iLLaDA 与 Qwen。约束代码若因 mask id / 词表不兼容，只记录兼容性，不改约束算法后宣称复现成功。

## 指标

分别报告 JSON Parse Rate、Schema Valid Rate、Exact / Functional Accuracy、Completion Rate、End-to-end Valid Rate。不做事后 JSON 修复。
