# Cursor 执行任务：MemOps V2 Step 6--8 训练与最终评测

> **任务规格版本：** 1.0\
> **创建日期：** 2026-12-11\
> **目标仓库：** `https://gitee.com/ur-lab/Agent-Memory.git`\
> **基准提交：** `49d2b5d`\
> **实施范围：** Step 6 小规模过拟合测试、Step 7 Dream / Qwen
> 公平对照、Step 8 held-out test 评测\
> **执行原则：**
> 先验证训练链路，再训练和选型；开发集负责选择，测试集只做最终报告；保留
> V1 和 V2 数据。

------------------------------------------------------------------------

## 0. 给 Cursor 的执行指令

请先完整阅读本文件和仓库当前实现，再执行。不要只输出建议；应在用户工作区中完成必要的训练/评测脚本、实际运行训练与生成评测，并提交完整实验报告。

### 0.1 仓库状态

开工先执行：

``` bash
git status --short
git branch --show-current
git rev-parse --short HEAD
git remote -v
```

预期基准：

-   branch：`main`
-   HEAD：`49d2b5d`
-   `origin`：`https://gitee.com/ur-lab/Agent-Memory.git`

如果 HEAD 与基准不同，不要
reset、rebase、切换分支或覆盖工作区；先检查差异并在报告中说明。不得丢弃用户现有改动。

### 0.2 模型与环境预检

依据 `PROGRESS_1.md` 和 `configs/versions.yaml`，默认本地模型路径为：

``` text
/data/lxy/agent_memory/models/Dream-v0-Base-7B
/data/lxy/agent_memory/models/Dream-v0-Instruct-7B
/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct
```

默认训练环境：

``` text
Conda: /data/lxy/conda_envs/diffusion_memory
Python: 3.11.18
GPU: 2 × NVIDIA A100-SXM4-80GB
dLLM commit: ca176752fbceec49c6b4777a2c18ae88e4eb10ed
transformers: 4.57.0
accelerate: 1.11.0
peft: 0.17.1
datasets: 4.2.0
```

开始训练前必须检查：

1.  Dream Base、Dream Instruct、Qwen Instruct
    三个目录存在，且模型权重、`config.json`、Tokenizer 文件完整。
2.  `third_party/dllm` 存在，代码与记录的 dLLM commit / 本地补丁一致。
3.  Python、PyTorch、Transformers、Accelerate、PEFT、Datasets
    版本符合当前实验环境。
4.  至少两张可用 GPU，支持 BF16。
5.  `data/memops_train_v2/` 的 Manifest 和文件计数符合本规格。

**不要自动下载或重新下载模型。** 如果模型目录、权重或 GPU
不可用，停止在预检阶段，报告缺失项，不要继续跑空训练。

V1 的旧 LoRA `adapter_model.safetensors`
没有上传到仓库；不要尝试加载不完整的 V1
checkpoint。本轮从本地基座重新训练 V2 Adapter。

### 0.3 执行边界

-   不修改 `third_party/dllm/` 的训练目标或模型实现。
-   不修改 V2 Schema、Prompt、Simulator、Validator、Patch Applier 和
    Gold 数据。
-   不覆盖 `data/memops_train/`、`data/memops_train_v2/`、V1 `outputs/`
    或 V1 预测/指标。
-   不修改 V1 的 `train_dlm.sh`；新增 V2 专用脚本。
-   不把基座权重、Adapter 权重或大型 checkpoint 提交到 Git。
-   不自动 commit、push 或修改 Git 分支。
-   训练和评测必须保存可复现配置、日志、checkpoint 路径、预测和指标。
-   训练按顺序执行，不要同时启动多个 7B 训练进程争抢显存。

------------------------------------------------------------------------

## 1. 当前仓库审查结论与本轮需要补齐的接口

V2 协议和数据已具备进入训练阶段的条件。当前
`data/memops_train_v2/manifest.json` 应包含：

  项目                                      数量
  -------------------------------------- -------
  Train Consolidation                      1,000
  Train Editing                            1,000
  Dev Consolidation                          109
  Dev Editing                                109
  Held-out Test Consolidation                135
  Held-out Test Editing                      135
  SFT train                                2,000
  SFT dev（文件名为 `sft/test.jsonl`）       218
  完整 samples                             2,488

其中 `sft/test.jsonl` 实际是 dev，不是 held-out
test。训练器可以把它映射为 eval split；最终 test 只能从 `samples.jsonl`
读取。

当前源码中需要补齐的工程接口：

1.  `scripts/train_dlm.sh` 仍然使用 V1 `data/memops_train/sft`，不能用于
    V2。
2.  尚无 Qwen V2 LoRA SFT 训练脚本。
3.  `QwenWriter` 当前没有加载 PEFT Adapter 的接口。
4.  `run_generative_eval.py` 已可通过 `schema_version == "2.0"` 调用 V2
    Scorer，但 Qwen 分支目前没有把 `--adapter` 传给 Writer。
5.  当前模型权重和 Adapter 权重不在仓库内；训练产物必须留在本地
    `outputs/`。

V2 评测器已通过 Gold-as-Prediction 检查：Dev 的 Consolidation 和 Editing
指标均可达到 1.0，说明本轮不需要重新设计 V2 指标。

------------------------------------------------------------------------

## 2. 实验总流程与防止测试集泄漏

严格按以下顺序：

``` text
V2 数据 / 模型 / GPU 预检
        │
        ▼
Step 6：192 条样本的 Dream + Qwen 小规模过拟合测试
        │
        ▼
Step 7：完整 2,000 条训练集
        ├── Dream：3 个 Learning Rate，seed 42
        └── Qwen：3 个 Learning Rate，seed 42
        │
        ▼
在 218 条 Dev 上评测并选择各模型配置
        │
        ▼
锁定配置（LR、Dream diffusion steps、生成长度）
        │
        ▼
Step 8：补齐 seed 123 / 3407 训练
        │
        ▼
在 270 条 Held-out Test 上评测
        │
        ▼
跨 seed 统计、paired bootstrap、实验报告
```

**Test 不得参与学习率、Diffusion Steps、Prompt、生成长度或模型选择。**\
测试集只在 Dev
配置锁定后运行一次正式评测。若需要修复评测代码，修复后必须重新跑
Dev，再重新锁定配置；不能根据 Test 结果调参。

------------------------------------------------------------------------

## 3. Step 6：小规模过拟合测试

### 3.1 构建固定的 Smoke 子集

新增：

``` text
scripts/prepare_memops_v2_smoke.py
data/memops_train_v2_smoke/
```

从 V2 `train` split 中确定性抽取 **192 条样本**：

-   96 条 `CONSOLIDATE`。
-   96 条 `EDIT`。
-   96 条 EDIT 必须在六种 `scenario_type` 中各取 16 条。
-   选择规则由固定 seed 决定，默认 seed 42。
-   不得从 dev 或 test 选样本。

生成：

``` text
data/memops_train_v2_smoke/
├── samples.jsonl
└── sft/
    ├── train.jsonl
    └── test.jsonl
```

`train.jsonl` 和 `test.jsonl` 都包含同一组 192 条
`messages`。这是刻意设计的 memorization / overfit
smoke，不是泛化评测。必须在 Manifest 中标注
`evaluation_purpose: intentional_overfit_smoke`，不能把结果写成 Dev
性能。

### 3.2 Dream 和 Qwen 都跑 Smoke

使用同一组 192 条样本，分别验证 Dream DLM SFT 和 Qwen AR SFT。

建议 Smoke 参数：

  ------------------------------------------------------------------------------------------------
  参数                                配置
  ----------------------------------- ------------------------------------------------------------
  LoRA rank / alpha                   16 / 32

  LoRA dropout                        0.05

  Target modules                      `all-linear`；若某模型不支持，使用明确的线性投影列表并记录

  Precision                           BF16

  Max sequence length                 2,048

  Epoch                               5

  Learning rate                       `5e-5`

  Per-device batch                    2

  Gradient accumulation               2

  GPU 数                              2

  Effective batch                     8

  Warmup                              3%

  Scheduler                           cosine

  Optimizer                           AdamW

  Seed                                42
  ------------------------------------------------------------------------------------------------

Dream 必须继续使用现有 dLLM Dream SFT Pipeline 和 masked discrete
diffusion objective，不得改训练算法。Qwen 使用标准 causal next-token
objective。

### 3.3 Smoke 评测

对 Dream 和 Qwen：

1.  先在 192 条 Smoke 样本上跑各自基座零样本结果。
    -   Dream 使用 Dream-v0-Base-7B，不加载 Adapter。
    -   Qwen 使用 Qwen2.5-7B-Instruct，不加载 Adapter。
2.  分别完成 5 epoch Smoke SFT。
3.  使用新 Adapter 在同一组 192 条样本上生成并评分。
4.  输出训练 Loss、有效训练步数、可训练参数量、生成耗时、JSON
    合法率、Schema 通过率、Fact F1、Evidence F1、Strict Patch Exact
    Match、Final State Exact Match 和 No-op Accuracy。

Smoke 的通过标准：

-   两个训练进程均正常结束，Loss 为有限值，没有 NaN / Inf。
-   训练样本数为 192，不能因长度过滤或数据映射意外丢样本。
-   训练目标确实只对 Assistant Target 计算 Loss。
-   Adapter 能保存并被对应 Writer 重新加载。
-   训练后相对各自零样本基座，在 JSON / Schema /
    任务综合指标上出现明确改善。

若任一模型训练报错、样本被静默截断，或训练后生成完全没有改善，**停止完整训练和测试集评测**，先修复训练/推理链路并报告原因。不要通过修改
Gold 标签或放宽 Validator 来让 Smoke 通过。

Smoke 输出统一放在：

``` text
outputs/v2_training/smoke/dream/seed_42/
outputs/v2_training/smoke/qwen/seed_42/
outputs/generative_v2/smoke/dream_base/
outputs/generative_v2/smoke/dream_sft/
outputs/generative_v2/smoke/qwen_base/
outputs/generative_v2/smoke/qwen_sft/
```

------------------------------------------------------------------------

## 4. Step 7：Dream / Qwen 公平对照

### 4.1 统一训练数据

两种模型必须使用完全相同的：

-   `data/memops_train_v2/sft/train.jsonl`：2,000 条。
-   `data/memops_train_v2/sft/test.jsonl`：218 条 Dev。
-   样本顺序与数据版本。
-   训练 Epoch、有效 Batch Size、Max Sequence Length。
-   LoRA Rank / Alpha / Dropout。
-   Precision、Optimizer、Warmup、Scheduler。
-   Seed 和 Learning Rate 候选集合。

训练目标有意不同：

-   Dream：masked discrete diffusion SFT，仅对被 Mask 的 Assistant
    Target Token 计算 Loss。
-   Qwen：causal next-token SFT，仅对 Assistant Target Token 计算 Loss。

不得把两者训练目标强行改成相同；应保持各模型原生训练目标，并报告这一差异。

### 4.2 统一训练配置

完整训练采用：

  参数                    Dream                Qwen
  ----------------------- -------------------- ---------------------
  Base Model              Dream-v0-Base-7B     Qwen2.5-7B-Instruct
  LoRA rank / alpha       16 / 32              16 / 32
  LoRA dropout            0.05                 0.05
  Target modules          all-linear           all-linear
  Epoch                   3                    3
  Learning Rate Grid      1e-5 / 2e-5 / 5e-5   1e-5 / 2e-5 / 5e-5
  Precision               BF16                 BF16
  Optimizer               AdamW                AdamW
  Warmup                  3%                   3%
  Scheduler               cosine               cosine
  Max sequence length     2,048                2,048
  Per-device batch        2                    2
  Gradient accumulation   8                    8
  GPU 数                  2                    2
  Effective batch         32                   32
  Seed（Dev 选型）        42                   42

每个模型先用 seed 42 分别训练三个 Learning
Rate，共六个完整训练配置。按顺序执行，避免显存竞争。

### 4.3 新增 Dream V2 训练入口

新增：

``` text
scripts/train_dream_v2.sh
configs/memops_v2_sft.yaml
```

要求：

-   使用 `third_party/dllm/examples/dream/sft.py`。
-   使用 `data/memops_train_v2/sft/`。
-   调用现有 `scripts/patch_dllm_json.py`，保持其幂等行为。
-   使用本地 Dream Base 路径。
-   传入 seed、learning rate、epoch、batch、gradient
    accumulation、LoRA、max length、output dir 等参数。
-   使用 `--mask_prompt_loss True`。
-   使用 `--truncation filter`，禁止把 Assistant Target 从右侧静默截断。
-   启动前检查目标输出目录；已有目录只有在训练 Manifest
    与当前配置完全一致且 checkpoint 完整时才能复用，否则停止，不得覆盖。
-   不修改 `train_dlm.sh`、`dream_sft.yaml` 或 `third_party/dllm/`。

默认输出目录：

``` text
outputs/v2_training/tuning/dream/lr_1e-5/seed_42/
outputs/v2_training/tuning/dream/lr_2e-5/seed_42/
outputs/v2_training/tuning/dream/lr_5e-5/seed_42/
```

每个目录必须保存训练配置、训练日志、Trainer State、Adapter、Tokenizer
和完成标记。

### 4.4 新增 Qwen V2 LoRA SFT 训练入口

新增：

``` text
scripts/train_qwen_sft_v2.py
scripts/train_qwen_v2.sh
```

使用现有环境中的 `transformers`、`datasets`、`peft` 和
`accelerate`，不引入 TRL 或其他不必要依赖。

实现要求：

1.  从 `sft/train.jsonl` 和 `sft/test.jsonl` 读取 `messages`。
2.  使用 Qwen Tokenizer 的 `apply_chat_template()`。
3.  完整序列使用 `add_generation_prompt=False`。
4.  Prompt 使用 `messages[:-1]` 和 `add_generation_prompt=True`。
5.  验证 Prompt Token 序列确实是完整序列的前缀；不一致时直接报错。
6.  Prompt 对应 Labels 全部设为 `-100`，Assistant Target Labels 保留。
7.  保留 Chat Template 生成的 Assistant 结束 Token。
8.  不要把 Prompt Token 计入 AR 训练 Loss。
9.  LoRA 使用与 Dream 对齐的
    rank=16、alpha=32、dropout=0.05、`all-linear`。
10. 使用 BF16、AdamW、cosine、warmup 3%、max length 2048。
11. 使用 Transformers `Trainer` 和适当的动态 Padding Collator；不依赖
    TRL。
12. 训练和 Eval Dataset 行数必须与输入文件一致。
13. 训练完成后保存 `checkpoint-final/`、Adapter、Tokenizer、Trainer
    State 和配置。
14. 训练前后记录总参数量和可训练参数量。
15. 使用 `accelerate launch` 的两卡 DDP；不要在 DDP 下用
    `device_map="auto"` 加载训练模型。

Qwen 输出目录：

``` text
outputs/v2_training/tuning/qwen/lr_1e-5/seed_42/
outputs/v2_training/tuning/qwen/lr_2e-5/seed_42/
outputs/v2_training/tuning/qwen/lr_5e-5/seed_42/
```

### 4.5 Token 长度审计：禁止静默截断

新增：

``` text
scripts/audit_memops_v2_tokens.py
```

分别使用 Dream Tokenizer 和 Qwen Tokenizer，对 V2 train / dev / test
的完整 Chat Template 序列、Prompt 和 Assistant Target 统计 Token 长度。

要求：

-   报告每个模型、每个 split 的 p50、p95、max。
-   检查完整序列是否超过 2,048。
-   检查 Assistant Target 是否超过共同生成预算。
-   若完整序列超过 2,048，不允许静默过滤或截断；停止训练并报告超长
    sample ID。
-   若任何 Gold Target 超过 512 Token，则将两个模型共同的
    `max_new_tokens` 调整为
    `ceil(max_target_tokens × 1.2 / 64) × 64`，最低 256、最高
    768；若计算结果超过 768，停止并报告。
-   Dream 和 Qwen 使用相同 `max_new_tokens`，不得分别设置预算。
-   训练前确认最终训练样本数仍为 2,000，Dev 为 218，Test 为 270。

默认若所有 Gold Target 均可在 512 Token 内生成，则统一使用
`max_new_tokens=512`。

**训练脚本必须在审计通过后才可启动。** DLM 和 Qwen
都不得通过右截断来掩盖超长样本。

### 4.6 Qwen Adapter 推理支持

修改 `src/models/writers.py`：

-   `QwenWriter.__init__()` 增加可选 `adapter_path`。
-   先加载原始 Qwen Base Model，再使用 `PeftModel.from_pretrained()`
    加载 Adapter。
-   未提供 Adapter 时，保持现有零样本行为不变。
-   推理时保持 `eval()` 和确定性 Greedy Decode。

修改 `scripts/run_generative_eval.py`：

-   `--writer qwen` 时将 `--adapter` 传入 `QwenWriter`。
-   `--writer dream` 维持现有 Adapter 加载方式。
-   `--samples` 必须显式传入 `data/memops_train_v2/samples.jsonl`。
-   `--tasks` 显式设置 `CONSOLIDATE,EDIT`，不要把 V1 ABSTRACT 混入 V2。
-   记录 `dataset_version`、样本文件 SHA256、model path、adapter
    path、seed、max_new_tokens、Dream steps、temperature、alg、batch
    size、代码 commit 和模型 revision。
-   每条 Prediction 额外记录生成 Token 数和耗时。
-   每个配置使用唯一输出目录，禁止多个配置共用一个 `predictions.jsonl`。

------------------------------------------------------------------------

## 5. Dev 配置选择

### 5.1 Dev 评测矩阵

六个 SFT 配置都在同一份 218 条 Dev 样本上评测：

-   Dream：3 个 Learning Rate，seed 42，先固定 `steps=128`。
-   Qwen：3 个 Learning Rate，seed 42。
-   Zero-shot 参考：
    -   Dream-v0-Instruct-7B。
    -   Qwen2.5-7B-Instruct。

Zero-shot 结果只作为参考，不参与 SFT 训练。

输出目录：

``` text
outputs/generative_v2/dev/dream/lr_1e-5/seed_42/
outputs/generative_v2/dev/dream/lr_2e-5/seed_42/
outputs/generative_v2/dev/dream/lr_5e-5/seed_42/
outputs/generative_v2/dev/qwen/lr_1e-5/seed_42/
outputs/generative_v2/dev/qwen/lr_2e-5/seed_42/
outputs/generative_v2/dev/qwen/lr_5e-5/seed_42/
outputs/generative_v2/dev/dream_instruct_zero_shot/
outputs/generative_v2/dev/qwen_zero_shot/
```

所有模型必须使用同一份 V2 Prompt、同一组 Dev sample IDs 和相同的生成
Token Budget。

### 5.2 Learning Rate 选择规则

为避免只凭某一个指标选模型，使用预先固定的 Dev Macro Score：

``` text
Consolidation Score
  = (Fact F1 + Evidence F1) / 2

Editing Score
  = (Strict Patch Exact Match + Final State Exact Match) / 2

Macro Score
  = (Consolidation Score + Editing Score) / 2
```

每个模型独立选择自己 Dev Macro Score 最高的 Learning
Rate，但两个模型必须使用相同候选集合、相同训练
Epoch、相同数据、相同训练预算和相同选型规则。

并列时选择较低的 Learning Rate。

同时报告以下 Guardrail，不得只报告 Macro Score：

-   JSON Valid Rate。
-   Schema Pass Rate。
-   Unsupported Fact Rate。
-   Unsupported Edit Rate。
-   No-op Accuracy。
-   Unchanged Fact Retention。
-   Stale Fact Rate。
-   生成 Token 数和延迟。

不要因为某个模型的 Macro Score 较高就隐藏其证据错误、无依据编辑或 No-op
失败。

### 5.3 Dream Diffusion Steps 选择

在 Dream 的最佳 Learning Rate 确定后，使用同一个 Dream Adapter 在 Dev
上比较：

``` text
steps = 64 / 128 / 256
```

其余参数不变：

-   `max_new_tokens` 使用共同预算。
-   `temperature=0.0`。
-   `alg=entropy`。
-   相同 Dev samples。

按同一个 Dev Macro Score 选择 Diffusion Steps；并列时选择更少的
Steps。Qwen 使用 Greedy Decode，不做对应的 Diffusion Steps 扫描。

### 5.4 锁定配置

Dev 选型完成后生成：

``` text
outputs/v2_experiments/locked_config.json
```

至少记录：

-   dataset version 和 SHA256。
-   Git commit。
-   Dream / Qwen base model 路径与 revision。
-   各自选中的 Learning Rate。
-   LoRA 配置。
-   Epoch、Batch、Gradient Accumulation、Max Length。
-   Dream 最终 Diffusion Steps。
-   共同的 `max_new_tokens`。
-   Temperature、Remasking 算法。
-   Seed。
-   Dev Macro Score 和所有 Guardrail。
-   配置锁定时间。

写入后，不得根据 Test 结果修改配置。

------------------------------------------------------------------------

## 6. Step 8：Held-out Test 最终评测

### 6.1 补齐三个随机种子

最终 SFT 对照使用：

``` text
seed = 42 / 123 / 3407
```

seed 42 已在 Step 7 的三个 Learning Rate
搜索中训练过。对每个模型，复用其**被选中的 Learning Rate 对应的 seed 42
checkpoint**，不要重复训练。

分别用各自选中的 Learning Rate 补训：

-   Dream seed 123、3407。
-   Qwen seed 123、3407。

所有训练仍使用同一份 2,000 条 Train 和 218 条 Dev，不能读取 Held-out
Test 的 Prompt / Gold Target 做训练或早停。

最终每个模型必须有三个完整 Adapter：

``` text
outputs/v2_training/final/dream/seed_42/
outputs/v2_training/final/dream/seed_123/
outputs/v2_training/final/dream/seed_3407/

outputs/v2_training/final/qwen/seed_42/
outputs/v2_training/final/qwen/seed_123/
outputs/v2_training/final/qwen/seed_3407/
```

### 6.2 Test 评测矩阵

配置锁定后，对 `samples.jsonl` 的 `split=test` 评测。

Test 共 270 条：

-   Consolidation：135。
-   Editing：135。

正式 SFT 评测：

-   Dream：3 seeds。
-   Qwen：3 seeds。

零样本参考也在 Test 上运行一次：

-   Dream-v0-Instruct-7B。
-   Qwen2.5-7B-Instruct。

所有模型使用同一组 270 个 Test sample IDs、同一 Prompt、同一共同
`max_new_tokens`。Dream 使用锁定的 Diffusion Steps、`temperature=0` 和
`alg=entropy`；Qwen 使用 Greedy Decode。

输出目录：

``` text
outputs/generative_v2/test/dream/seed_42/
outputs/generative_v2/test/dream/seed_123/
outputs/generative_v2/test/dream/seed_3407/

outputs/generative_v2/test/qwen/seed_42/
outputs/generative_v2/test/qwen/seed_123/
outputs/generative_v2/test/qwen/seed_3407/

outputs/generative_v2/test/dream_instruct_zero_shot/
outputs/generative_v2/test/qwen_zero_shot/
```

**测试集只运行正式锁定配置。** 不允许看完 Test 后再换 LR、Steps、Prompt
或 Token Budget。

### 6.3 最终指标

Consolidation：

-   JSON Valid Rate。
-   Schema Pass Rate。
-   Fact Precision / Recall / F1。
-   Evidence Precision / Recall / F1。
-   Event Coverage。
-   Unsupported Fact Rate。
-   Redundancy。
-   Compression Ratio。

Editing：

-   JSON Valid Rate。
-   Schema Pass Rate。
-   Operation Precision / Recall / F1。
-   Strict Patch Exact Match。
-   Final Active Fact Exact Match。
-   Final State Exact Match。
-   Stale Fact Rate。
-   Unchanged Fact Retention。
-   Unsupported Edit Rate。
-   No-op Accuracy。

效率：

-   每样本平均生成延迟。
-   生成 Token 数。
-   Tokens/s（若可可靠测量）。
-   训练总耗时。
-   推理峰值显存（若可可靠测量）。
-   Adapter 参数量 / 可训练参数量。

不得把 `update_exact_match` 旧兼容指标称为 Strict Patch Exact
Match；严格指标使用 `strict_patch_exact_match`。

### 6.4 统计汇总

新增：

``` text
scripts/aggregate_memops_v2_runs.py
```

输出：

``` text
outputs/generative_v2/aggregate/test_summary.json
outputs/generative_v2/aggregate/test_summary.md
```

要求：

1.  对 Dream / Qwen 分别报告每个 seed 的结果。
2.  报告三个 seeds 的 Mean ± Std。
3.  对 Test sample 做 paired bootstrap，至少 10,000 次重采样，给出 95%
    CI。
4.  对 Dream − Qwen 的主要指标做 paired bootstrap difference CI。
5.  主要比较指标：
    -   Consolidation：Fact F1、Evidence F1。
    -   Editing：Strict Patch Exact Match、Final State Exact Match。
6.  同时报告 JSON / Schema / Unsupported / No-op 等 Guardrail。
7.  Bootstrap 按 sample ID 配对抽样；同一轮抽样对 Dream 和 Qwen 使用相同
    sample indices。
8.  不要把 3 个 seed 的预测简单拼成 3 倍样本数后当作独立样本。
9.  对 seed 间波动和样本间不确定性分别报告，不得混为一个置信区间。

------------------------------------------------------------------------

## 7. 训练与评测代码的实现边界

允许新增或修改以下文件：

### 新增

``` text
agentic-dlm-memory/
├── configs/
│   └── memops_v2_sft.yaml
├── scripts/
│   ├── prepare_memops_v2_smoke.py
│   ├── audit_memops_v2_tokens.py
│   ├── train_dream_v2.sh
│   ├── train_qwen_sft_v2.py
│   ├── train_qwen_v2.sh
│   └── aggregate_memops_v2_runs.py
└── tests/
    └── test_training_v2.py
```

### 允许小范围修改

``` text
src/models/writers.py
scripts/run_generative_eval.py
```

### 不允许修改

``` text
src/memory/schema.py
src/memory/prompts.py
src/memory/validator.py
src/memory/patch_applier.py
src/ingestion/synthesize_v2.py
src/ingestion/store.py
data/memops_train/
data/memops_train_v2/
outputs/  # 允许新增本轮实验产物，不得覆盖已有文件
third_party/dllm/
scripts/train_dlm.sh
configs/dream_sft.yaml
```

如果实现中发现 V2 Schema 或 Gold
数据存在真实错误，先停止并报告具体证据，不要顺手重构 V2 协议。

------------------------------------------------------------------------

## 8. 自动化测试与验收

新增测试至少覆盖：

1.  Smoke 子集确定性和样本数：192 条、96/96。
2.  EDIT 六种场景各 16 条。
3.  Smoke 不包含 dev/test 样本。
4.  Qwen Prompt Labels 全部为 `-100`，Assistant Target Labels 保留。
5.  Qwen Chat Template Prompt 必须是完整序列前缀。
6.  Qwen 预处理遇到超长样本必须报错，不得静默截断。
7.  Qwen Writer 不带 Adapter 时保持原有行为。
8.  Qwen Writer 带 Adapter 时正确调用 PEFT Adapter 加载。
9.  `run_generative_eval.py --writer qwen --adapter ...` 确实加载
    Adapter。
10. V2 Scorer 对 JSON 失败、Schema 失败、证据失败和合法 Gold Target
    的行为保持正确。
11. Aggregator 能处理三个 seeds、配对 sample
    IDs、缺失结果和重复结果；缺失结果必须报错，不能静默忽略。
12. 旧的 V1 Writer、训练脚本和 V1 评测默认行为不发生变化。

在完整项目 Conda 环境运行：

``` bash
cd /data/lxy/agent_memory/agentic-dlm-memory
PYTHONPATH=src pytest -q
```

如缺少 `rank-bm25`，按现有 `requirements.txt`
安装项目依赖后复测；不要修改 Retriever 来绕过依赖。

------------------------------------------------------------------------

## 9. 执行命令顺序

Cursor 应先生成并检查所有脚本，然后按顺序实际执行：

### A. 预检与数据审计

``` bash
python scripts/prepare_memops_v2_smoke.py --seed 42 --n-per-task 96
python scripts/audit_memops_v2_tokens.py \
  --samples data/memops_train_v2/samples.jsonl \
  --max-length 2048
```

审计通过后才继续。

### B. Step 6 Smoke

分别训练 Dream 和 Qwen Smoke Adapter，并在 Smoke 的同一组 192
条样本上评测零样本和 SFT 结果。通过后继续。

### C. Step 7 完整训练与 Dev 选型

分别对 Dream、Qwen 运行三个 Learning Rate：

``` text
1e-5
2e-5
5e-5
```

每个配置：

``` text
epochs=3
seed=42
effective_batch_size=32
max_length=2048
```

对六个 Adapter 运行 Dev 生成评测。Dream 最佳 LR 再扫描 Diffusion Steps
64 / 128 / 256。生成并检查 `locked_config.json`。

### D. Step 8 最终训练和 Test

按锁定的 Learning Rate 补齐 Dream / Qwen 的 seed 123 和 3407；复用 seed
42 最佳 LR checkpoint。随后运行六个 SFT Test 评测和两个 Zero-shot Test
参考评测。

最后运行：

``` bash
python scripts/aggregate_memops_v2_runs.py \
  --input-dir outputs/generative_v2/test \
  --locked-config outputs/v2_experiments/locked_config.json \
  --out-dir outputs/generative_v2/aggregate
```

命令参数可以按实际实现调整，但必须保留同样的数据划分和统计逻辑。

------------------------------------------------------------------------

## 10. 实验产物与进度文档

本轮所有新增产物放在独立目录：

``` text
outputs/
├── v2_training/
│   ├── smoke/
│   ├── tuning/
│   └── final/
├── v2_experiments/
│   └── locked_config.json
└── generative_v2/
    ├── smoke/
    ├── dev/
    ├── test/
    └── aggregate/
```

每个训练目录至少包含：

-   `training_config.json`
-   `trainer_state.json`
-   `train.log`
-   `checkpoint-final/`
-   `run_manifest.json`

每个评测目录至少包含：

-   `run_config.json`
-   `predictions.jsonl`
-   `metrics.json`

新增根目录进度报告：

``` text
PROGRESS_2.md
```

记录：

-   本轮基准 Git commit。
-   机器、GPU、Python 和依赖版本。
-   V2 数据集版本、SHA256 和样本计数。
-   Smoke 是否通过。
-   Dream / Qwen 每个 LR、seed 的训练配置、训练步数、训练耗时和
    checkpoint 路径。
-   Dev 选型结果与锁定配置。
-   Test 各 seed 指标、均值、标准差、Bootstrap CI。
-   Dream − Qwen 配对差值。
-   所有未通过的门槛和失败案例。
-   当前能否认为 DLM 在 Consolidation / Editing 上优于
    AR；若证据不足，明确写"尚不能得出结论"。

不要覆盖 `PROGRESS_1.md`。不要把本地权重或 Adapter 上传到 Gitee。

------------------------------------------------------------------------

## 11. 重要研究限制与结果解释

1.  Dream 使用 `Dream-v0-Base-7B`，Qwen 使用
    `Qwen2.5-7B-Instruct`。两者都接受相同 MemOps V2 下游 SFT，但预训练 /
    指令微调起点不同。因此本实验是**同下游数据与预算下的模型方案比较**，不是完全隔离架构因素的纯
    DLM-vs-AR 因果实验。
2.  Dream 与 Qwen
    的训练目标不同，这是模型族本身的差异；应明确报告，不应强行统一损失函数。
3.  生成预算统一，但 Diffusion Steps 与 AR
    解码步数不是同一种计算量。必须报告 Dream Steps、生成延迟和 Token
    数，不能只声称两者计算成本相同。
4.  当前 MemOps V2 是程序状态模拟数据。即使 Test
    表现良好，也只说明在该合成任务分布上的可行性，不代表真实用户长期记忆已得到验证。
5.  Test 结果不理想也必须如实报告；不要通过调整 Gold、Validator 或测试集
    Prompt 来改善分数。
6.  不要因为 Dream 的 Teacher-forced PPL
    较低就认定开放式生成成功。最终结论以 V2 生成评测和证据 /
    状态指标为准。

------------------------------------------------------------------------

## 12. 最终交付清单

Cursor 完成后，最终回复必须逐项给出：

1.  实际检查的 HEAD 和工作区状态。
2.  模型路径、GPU、环境预检结果。
3.  修改和新增文件清单。
4.  Smoke 子集构成、Dream / Qwen Smoke 训练与生成结果。
5.  Token 长度审计结果，是否发生过滤或截断（理想情况为 0）。
6.  Dream / Qwen 六个 Learning Rate 训练是否全部完成。
7.  Dev 选出的各自 Learning Rate 和 Dream Diffusion
    Steps，并说明选择依据。
8.  锁定配置文件位置。
9.  三个 seeds 是否全部训练完成。
10. Test 每个模型、每个 seed 的主要指标。
11. Dream / Qwen Mean ± Std、Bootstrap CI 和 paired difference CI。
12. `pytest` 实际通过 / 失败数量及失败原因。
13. `PROGRESS_2.md` 和汇总报告路径。
14. 是否有任何训练、评测或统计环节未完成。

**不得只回复"完成"。不得伪造训练、测试或统计结果。若在任一阶段失败，应保留已有日志和产物，在报告中明确停止位置及原因。不要自动
commit 或 push。**
