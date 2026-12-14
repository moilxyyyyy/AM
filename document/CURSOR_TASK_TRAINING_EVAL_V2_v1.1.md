## Changelog

- **v1.1｜2026-12-12**
  - 根据首轮 Step 6--8 已完成的实验结果，新增 `Dream-v0-Instruct-7B → Memory SFT` 补充实验。
  - 将原 `Dream-v0-Base-7B SFT`、`Qwen2.5-7B-Instruct SFT` 及其三种子结果明确保留为已完成的历史基线；Cursor 本轮不得重复训练、覆盖或重跑这些结果。
  - 补充 Dream Instruct 的 Smoke、Dev 学习率与 Diffusion Steps 选择、三种子训练、Held-out Test、配对统计及独立产物目录。
  - 明确不训练 `Qwen2.5-7B` Base；不修改 V2 Schema、Gold 数据、Validator 或 dLLM 训练目标。
- **v1.0｜2026-12-11**：原始 Step 6--8 训练与评测任务规格。

# Cursor 执行任务：MemOps V2 Step 6--8 训练与最终评测（含 Dream Instruct 补充实验）

> **任务规格版本：** 1.1\
> **创建日期：** 2026-12-12\
> **目标仓库：** `https://gitee.com/ur-lab/Agent-Memory.git`\
> **原始训练任务基准提交：** `49d2b5d`\
> **补充实验预期基准提交：** `47b3817`（用户报告的当前 main；执行时仍须核验实际 HEAD）\
> **实施范围：** 原始 Step 6--8 作为已完成基线保留；本次仅执行第 13 节 `Dream-v0-Instruct-7B → Memory SFT` 补充实验。\
> **执行原则：**
> 复用已完成的 V2 数据、代码、配置和基线结果；只新增 Dream Instruct 训练与评测产物；Dev 负责选型，Test 只做最终报告；保留 V1 和 V2 数据。

------------------------------------------------------------------------

## 0. 给 Cursor 的执行指令

请先完整阅读本文件和仓库当前实现，再执行。不要只输出建议；应在用户工作区中完成第 13 节规定的必要训练/评测脚本、实际运行 Dream Instruct 补充实验，并提交完整实验报告。

**版本优先级与执行范围（重要）：** 本文件第 1--12 节记录的是原始 V1.0 任务设计及其已完成实验基线；用户已确认原始 Step 6--8 已执行并提交。本轮实际可执行范围仅为第 13 节及其明确引用的最小兼容修改。不得因为第 1--12 节保留了原始执行命令而重新训练 Dream Base 或 Qwen Instruct，不得重跑或覆盖其既有结果。若第 13 节与旧章节存在冲突，以第 13 节为准。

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
-   本次补充实验参考 HEAD：`47b3817`（用户报告的当前 main）
-   原始训练任务曾从 `49d2b5d` 开始；该哈希仅用于追溯历史任务。
-   `origin`：`https://gitee.com/ur-lab/Agent-Memory.git`

如果实际 HEAD 与 `47b3817` 不同，不要 reset、rebase、切换分支或覆盖工作区；先检查是否包含后续用户提交，并在报告中说明。不得丢弃用户现有改动。不得为了匹配任务书而回退仓库。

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

1.  Dream Base、Dream Instruct、Qwen Instruct 三个目录存在，且模型权重、`config.json`、Tokenizer 文件完整；本轮尤其必须确认 Dream Instruct 权重与 Tokenizer 可独立加载。
2.  记录 Dream Base 与 Dream Instruct 的本地模型 revision / 文件清单哈希；不要假设两个目录的 Tokenizer、Chat Template 或配置完全相同。
3.  `third_party/dllm` 存在，代码与记录的 dLLM commit / 本地补丁一致。
4.  Python、PyTorch、Transformers、Accelerate、PEFT、Datasets 版本符合当前实验环境。
5.  至少两张可用 GPU，支持 BF16。
6.  `data/memops_train_v2/` 的 Manifest 和文件计数符合本规格。

**不要自动下载或重新下载模型。** 如果模型目录、权重或 GPU
不可用，停止在预检阶段，报告缺失项，不要继续跑空训练。

原始 V1 的旧 LoRA `adapter_model.safetensors` 没有上传到仓库；不要尝试加载不完整的 V1 checkpoint。本轮 Dream Instruct Adapter 必须从本地 `Dream-v0-Instruct-7B` 权重重新训练。

### 0.3 执行边界

-   本轮只新增 Dream-v0-Instruct-7B 的 Memory SFT；**不训练 Qwen2.5-7B Base**。
-   不重新训练 Dream Base SFT 或 Qwen2.5-7B-Instruct SFT；不覆盖、不删除、不重跑原有 Smoke、Dev、Test、checkpoint、预测、指标、`locked_config.json`、`test_summary.*` 或 `PROGRESS_2.md`。
-   不修改 `third_party/dllm/` 的训练目标或模型实现；优先复用现有 Dream SFT pipeline。
-   不修改 V2 Schema、Prompt 语义、Simulator、Validator、Patch Applier、Gold 数据或 V2 评分定义。
-   不覆盖 `data/memops_train/`、`data/memops_train_v2/`、V1 `outputs/` 或原始 V2 实验产物。
-   若现有 Dream 训练入口将模型路径硬编码为 Base，只能做向后兼容的模型路径/配置参数化，或新增 Dream Instruct 专用 wrapper/config；默认行为必须仍指向 Base。
-   不把基座权重、Adapter 权重或大型 checkpoint 提交到 Git。
-   不自动 commit、push 或修改 Git 分支。
-   训练和评测必须保存可复现配置、日志、checkpoint 路径、预测和指标。
-   训练按顺序执行，不要同时启动多个 7B 训练进程争抢显存。
-   不根据 Test 结果修改 Prompt、Gold、Validator、学习率、Diffusion Steps 或生成预算。

------------------------------------------------------------------------

## 1. V2 数据规格与已完成基线核验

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

根据用户提供的 Cursor 完成报告，原始 Step 6--8 已实现并运行了 V2 Dream Base SFT、Qwen Instruct SFT、Dev 选型、三种子 Test 和统计汇总。补充实验开始前，Cursor 必须核验以下既有产物是否真实存在且完整，而不是重新实现或重新训练：

1.  Dream V2 SFT 入口、Qwen V2 SFT 入口、`QwenWriter` Adapter 加载和 `run_generative_eval.py` V2 评测链路。
2.  原始 `outputs/v2_training/`、`outputs/generative_v2/`、`outputs/v2_experiments/locked_config.json`、`PROGRESS_2.md`。
3.  原始 Dream Base 与 Qwen Instruct 的三种子 Adapter、Test `predictions.jsonl` / `metrics.json` / `run_config.json` 或 `run_manifest.json`。
4.  Dream Instruct Zero-shot 的 Dev/Test 参考结果（若原始报告中已有）及其配置。

上述文件缺失或 Manifest 不匹配时，先报告具体缺项。只有在不覆盖原结果、且能够使用原锁定配置复现时，才允许把缺失结果写入新的补充目录；不得擅自重跑整套旧实验。

V2 评测器已通过 Gold-as-Prediction 检查。此次不重新设计 V2 指标，也不修改 V2 数据协议。

------------------------------------------------------------------------

## 2. 实验总流程与防止测试集泄漏

原始 Step 6--8 已完成并保留为基线。本轮只追加以下流程：

``` text
核验原始 Dream Base / Qwen Instruct 产物与锁定配置
        │
        ▼
Dream Instruct 模型 / Tokenizer / dLLM 兼容性预检
        │
        ▼
复用同一 192 条 Smoke 子集
        ├── Dream Instruct Zero-shot
        └── Dream Instruct 5-epoch Smoke SFT
        │
        ▼
完整 2,000 条 Train：Dream Instruct，seed 42
        └── LR = 1e-5 / 2e-5 / 5e-5
        │
        ▼
218 条 Dev：选择 Dream Instruct LR
        └── 选择 Dream Instruct diffusion steps = 64 / 128 / 256
        │
        ▼
写入独立 supplement locked config
        │
        ▼
Dream Instruct：补齐 seed 123 / 3407
        │
        ▼
270 条 Held-out Test：只评测锁定后的 Dream Instruct 三种子
        │
        ▼
复用原 Dream Base / Qwen Instruct Test 结果做配对比较
        │
        ▼
补充统计与独立报告（不覆盖原汇总）
```

**Test 不得参与学习率、Diffusion Steps、Prompt、生成长度或模型选择。**\
测试集只在 Dev
配置锁定后运行一次正式评测。若需要修复评测代码，修复后必须重新跑
Dev，再重新锁定配置；不能根据 Test 结果调参。

------------------------------------------------------------------------

## 3. Step 6：小规模过拟合测试（原始实验，已完成）

> 本节记录原始 Dream Base + Qwen Instruct Smoke 方案及其历史设置。原实验已完成；本轮 Dream Instruct Smoke 见第 13.4 节。不得重新运行本节的 Base/Qwen Smoke。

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

## 4. Step 7：Dream Base / Qwen Instruct 公平对照（原始实验，已完成）

> 本节是原始 Base-Dream vs Instruct-Qwen 比较的历史规格。原始训练与结果必须保留。本轮新增的 Dream Instruct SFT 是第三条实验轨道，具体执行规则见第 13 节。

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

## 5. Dev 配置选择（原始实验，已完成）

> 本节的 LR / Diffusion Steps 选型规则继续作为补充实验的统一评分规则；Dream Instruct 的配置须独立选型，并写入新的 supplement locked config，不得改写原 `locked_config.json`。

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

## 6. Step 8：Held-out Test 最终评测（原始实验，已完成）

> 本节的原始 Dream Base / Qwen Instruct 三种子 Test 已完成。补充实验只新增 Dream Instruct SFT Test；原始 Test 预测和指标仅在确认 Manifest 完全匹配后复用，不得覆盖。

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

1.  原始比较使用 `Dream-v0-Base-7B → Memory SFT` 与
    `Qwen2.5-7B-Instruct → Memory SFT`，两者的通用指令对齐起点不对称。
    本次增加 `Dream-v0-Instruct-7B → Memory SFT`，用于检验 Dream 家族内部
    Base / Instruct 初始化差异，以及更接近 Instruct-to-Instruct 的 Dream / Qwen
    比较。**不训练 Qwen2.5-7B Base**，因此仍不能把 Dream Instruct 与 Qwen
    Instruct 的差异解释为完全隔离预训练和后训练因素后的架构因果效应。
2.  Dream 与 Qwen 的训练目标不同：Dream 使用 masked discrete diffusion
    objective，Qwen 使用 causal next-token objective。这是模型族本身的差异；
    应明确报告，不应强行统一损失函数。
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
7.  Dream Base SFT 与 Dream Instruct SFT 的差异可用于分析 Dream
    指令对齐起点的影响，但两者的模型训练历史并非只差一个可控变量；应称为
    **初始化方案对照**，不要过度表述为严格因果效应。
8.  Dream Instruct SFT 与 Qwen Instruct SFT 是本轮更有解释力的主比较，
    但两者的预训练语料、后训练方法、Tokenizer 和生成机制仍不相同。
    不训练 Qwen Base 是基于计算预算的有意取舍，必须在报告中披露。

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

本次补充实验还必须额外交付：
15. Dream Instruct Smoke 是否通过及其相对零样本结果。
16. Dream Instruct 三个 LR 的 seed 42 训练、Dev 选型和 diffusion steps 选择结果。
17. Dream Instruct seed 42 / 123 / 3407 是否全部完成，以及 Test 主要指标。
18. Dream Instruct SFT 对 Dream Instruct Zero-shot、Dream Base SFT、Qwen Instruct SFT 的配对比较和 Bootstrap CI。
19. 原始基线产物是否完整复用；是否发生任何覆盖或重跑（理想情况均为否）。
20. 新增报告、独立 locked config、产物目录和测试结果路径。

**不得只回复"完成"。不得伪造训练、测试或统计结果。若在任一阶段失败，应保留已有日志和产物，在报告中明确停止位置及原因。不要自动
commit 或 push。**

------------------------------------------------------------------------

## 13. 补充实验：Dream-v0-Instruct-7B → Memory SFT（本轮唯一执行范围）

### 13.1 研究目的与比较范围

原始实验已经完成两条训练轨道：

- **Dream Base SFT：** `Dream-v0-Base-7B → MemOps V2 SFT`。
- **Qwen Instruct SFT：** `Qwen2.5-7B-Instruct → MemOps V2 SFT`。

原始结果显示 Dream Base SFT 明显落后于 Qwen Instruct SFT，但两者的起始指令对齐状态不对称。为检验这一差异是否显著影响 Dream 的记忆任务表现，本轮只补充：

- **Dream Instruct SFT：** `Dream-v0-Instruct-7B → MemOps V2 SFT`。

明确不做：

- 不训练 `Qwen2.5-7B` Base。
- 不重跑 Dream Base SFT 或 Qwen Instruct SFT。
- 不重新生成 V2 数据，不修改 V2 Schema、Gold、Prompt 语义或 Validator。
- 不开展 Recall、外部 Benchmark、Latent Memory 或 Agent 端到端实验。

本轮最终形成三条可比较轨道：

| 轨道 | 起始模型 | MemOps V2 SFT | 角色 |
|---|---|---:|---|
| A | Dream-v0-Base-7B | 已完成 | Dream Base 历史基线 |
| B | Dream-v0-Instruct-7B | 本轮新增 | 核心补充实验 |
| C | Qwen2.5-7B-Instruct | 已完成 | AR Instruct 历史基线 |

三组比较回答不同问题：

1. **B vs A：** Dream Instruct 初始化是否比 Dream Base 初始化更适合学习当前记忆任务。
2. **B vs C：** 两种 Instruct 起点分别经过同一 MemOps V2 下游监督后，Dream DLM 与 Qwen AR 的表现差异。
3. **B SFT vs Dream Instruct Zero-shot：** 记忆任务 SFT 对 Dream Instruct 的增益。

B vs C 是本轮最重要的对照，但仍不是完全隔离架构变量的因果实验。两者预训练、通用后训练、Tokenizer 和生成机制不同。由于时间和计算预算限制，不增加 Qwen Base SFT；报告中必须明确披露这一取舍。

### 13.2 既有数据、代码和结果的复用规则

必须复用：

- `data/memops_train_v2/manifest.json`。
- `data/memops_train_v2/sft/train.jsonl`：2,000 条 Train。
- `data/memops_train_v2/sft/test.jsonl`：218 条 Dev（文件名虽为 `test`，实际是 Dev）。
- `data/memops_train_v2/samples.jsonl` 中 `split=test` 的 270 条 Held-out Test。
- 原始 V2 Prompt、Validator、Scorer 和 Gold 数据。
- 原始 Smoke 的 192 条固定样本及其样本 ID；若文件不存在，才允许按原始 `prepare_memops_v2_smoke.py` 和相同 seed 42 确定性重建，并核对与原报告中的样本 ID / SHA256 一致。

开工时先核验以下历史结果：

- Dream Base SFT 三种子 Adapter、Dev/Test 预测和指标。
- Qwen Instruct SFT 三种子 Adapter、Dev/Test 预测和指标。
- Dream Instruct Zero-shot 的 Dev/Test 预测和指标。
- 原始 `outputs/v2_experiments/locked_config.json`。
- 原始 `outputs/generative_v2/aggregate/test_summary.json` 与 `.md`。
- 原始 `PROGRESS_2.md`。

对每份可复用预测，核对 Dataset Version、样本文件 SHA256、sample IDs、Prompt / Scorer 版本、`max_new_tokens`、模型 revision、解码参数和 `run_config` / `run_manifest`。只有完全兼容时才能纳入同一张汇总表。

如果某份历史预测缺失或不兼容：

1. 先在报告中列出差异。
2. 不得覆盖原目录。
3. 只有本地原 Adapter 与原锁定配置均可用时，才可在新的 `outputs/generative_v2/supplement_dream_instruct/reused_baselines/` 下重跑对应基线评测。
4. 如果无法严格复现，停止该项比较并报告，不得用不同预算或不同 Prompt 的结果冒充公平对照。

### 13.3 模型、训练链路和数据预检

本轮 Dream Instruct 模型路径：

```text
/data/lxy/agent_memory/models/Dream-v0-Instruct-7B
```

继续使用原实验环境和已固定的 dLLM commit：

```text
Conda: /data/lxy/conda_envs/diffusion_memory
Python: 3.11.18
GPU: 2 × NVIDIA A100-SXM4-80GB
dLLM commit: ca176752fbceec49c6b4777a2c18ae88e4eb10ed
transformers: 4.57.0
accelerate: 1.11.0
peft: 0.17.1
datasets: 4.2.0
```

预检必须完成：

1. Dream Instruct 权重、`config.json`、Tokenizer 文件可从本地完整加载；不自动下载模型。
2. 记录 Dream Instruct 模型目录的 revision / 文件哈希，记录 Tokenizer 配置与 Chat Template。
3. 确认 Dream Instruct 能被当前 `third_party/dllm/examples/dream/sft.py` 正确加载，模型类型、LoRA target modules、BF16 和生成 Writer 均兼容。
4. 确认训练数据的 Prompt / Assistant Target 分界正确，`mask_prompt_loss=True` 时只对 Assistant Target 的被 Mask Token 计算 DLM loss。
5. 使用 Dream Instruct 自己的 Tokenizer 审计 Train / Dev / Test / Smoke 长度；不能直接沿用 Dream Base 的 Token 统计。
6. 确认完整序列不超过 2,048 tokens，且 Assistant Target 不会被静默截断。
7. 核对两张 GPU 可用、BF16 可用、磁盘空间足够。

若 Dream Instruct 与当前 dLLM 训练入口存在不兼容：

- 先定位是模型加载、Tokenizer / Chat Template、LoRA target modules 还是生成 Writer 问题。
- 允许在项目层增加模型路径参数、单独配置或 wrapper。
- 不允许修改 `third_party/dllm/` 的扩散训练目标或核心模型实现来“迁就”实验。
- 如果需要修改底层训练目标或模型实现才能运行，停止并报告，等待用户决定。

### 13.4 Step A：Dream Instruct Smoke

使用原始 192 条 Smoke 子集，不重新抽样：

- 96 条 `CONSOLIDATE`。
- 96 条 `EDIT`。
- EDIT 六种 `scenario_type` 各 16 条。

依次执行：

1. 使用 Dream-v0-Instruct-7B，不加载 Adapter，在同一 192 条样本上生成 Zero-shot 预测。
2. 使用 Dream-v0-Instruct-7B 进行 5 epoch Smoke SFT。
3. 使用 Smoke Adapter 在相同 192 条样本上生成 SFT 预测。
4. 用原 V2 Scorer 计算 JSON Valid Rate、Schema Pass Rate、Fact F1、Evidence F1、Strict Patch Exact Match、Final State Exact Match、No-op Accuracy、Unsupported Fact / Edit Rate。
5. 保存训练 loss、训练步数、可训练参数量、训练耗时、生成耗时、生成 Token 数、模型 revision 和完整配置。

Smoke 参数沿用原始 Smoke 方案：

| 参数 | Dream Instruct Smoke |
|---|---|
| Base Model | `Dream-v0-Instruct-7B` |
| LoRA rank / alpha | 16 / 32 |
| LoRA dropout | 0.05 |
| Target modules | `all-linear`；若不支持，先报告实际模块差异，不得静默换配置 |
| Precision | BF16 |
| Max sequence length | 2,048 |
| Epoch | 5 |
| Learning rate | `5e-5` |
| Per-device batch | 2 |
| Gradient accumulation | 2 |
| GPU 数 | 2 |
| Effective batch | 8 |
| Warmup | 3% |
| Scheduler | cosine |
| Optimizer | AdamW |
| Seed | 42 |

Smoke 通过条件：

- 192 条样本全部进入训练和评测，无静默丢样本或 Assistant Target 截断。
- 训练正常结束，Loss 有限且无 NaN / Inf。
- Adapter、Tokenizer、Trainer State 均能保存，并能由 Dream Writer 重新加载。
- SFT 在 JSON / Schema / 任务综合表现上相对同一 Dream Instruct Zero-shot 基线出现可解释的改善；不能要求每个单项指标都同时上升。
- 不得修改 Gold、放宽 Validator 或更改 Prompt 来使 Smoke 通过。

若训练报错、模型无法加载、样本丢失、Target 被截断或 SFT 结果完全没有改善，停止后续完整训练和 Test；保留日志与产物并报告原因。

独立输出目录：

```text
outputs/v2_training/supplement_dream_instruct/smoke/seed_42/
outputs/generative_v2/supplement_dream_instruct/smoke/zero_shot/
outputs/generative_v2/supplement_dream_instruct/smoke/sft/
```

### 13.5 Step B：Dream Instruct 完整 SFT 与 Dev 选型

#### 训练数据与目标

使用与原实验完全相同的：

- Train：2,000 条。
- Dev：218 条。
- V2 Dataset Version、文件 SHA256、样本顺序和任务比例。
- Assistant Target 定义、Prompt 语义、V2 Gold 与 Scorer。

Dream Instruct 使用 Dream 原生 masked discrete diffusion SFT objective；Prompt 保持可见，只对被 Mask 的 Assistant Target Token 计算 loss。训练入口必须启用 `--mask_prompt_loss True`，并保留原 Dream V2 Pipeline 的 `--truncation filter` 安全设置；但在训练启动前必须先完成长度审计，任何超长样本都应先停止并报告，不能依赖过滤参数静默丢弃。不得改成 AR loss，也不得把 Prompt 计入 Target loss。

#### 训练配置

| 参数 | Dream Instruct |
|---|---|
| Base Model | `Dream-v0-Instruct-7B` |
| LoRA rank / alpha | 16 / 32 |
| LoRA dropout | 0.05 |
| Target modules | `all-linear` |
| Epoch | 3 |
| Learning Rate Grid | `1e-5 / 2e-5 / 5e-5` |
| Precision | BF16 |
| Optimizer | AdamW |
| Warmup | 3% |
| Scheduler | cosine |
| Max sequence length | 2,048 |
| Per-device batch | 2 |
| Gradient accumulation | 8 |
| GPU 数 | 2 |
| Effective batch | 32 |
| Dev 选型 Seed | 42 |

三个学习率配置按顺序训练，不能并行争抢显存。每个训练目录必须有独立配置、日志、Trainer State、Adapter、Tokenizer、完成标记和 Run Manifest。已存在的目录只有在 Manifest 与配置完全一致、Checkpoint 完整时才能复用；否则停止，不得覆盖。

建议输出目录：

```text
outputs/v2_training/supplement_dream_instruct/tuning/lr_1e-5/seed_42/
outputs/v2_training/supplement_dream_instruct/tuning/lr_2e-5/seed_42/
outputs/v2_training/supplement_dream_instruct/tuning/lr_5e-5/seed_42/
```

#### Token 与生成预算

- 使用 Dream Instruct Tokenizer 单独审计所有 split。
- 生成预算沿用原始实验 `locked_config.json` 中的共同 `max_new_tokens`，不得只为 Dream Instruct 单独增加预算。
- 若 Dream Instruct 的 Gold Target 长度超过原锁定预算，或完整输入超过 2,048 tokens，停止并报告具体 sample ID。不得截断，也不得单方面提高预算；若确需提高共同预算，必须由用户批准，并对所有比较模型使用同一预算重新生成评测结果。
- 记录 Dream Instruct Tokenizer 下的 p50 / p95 / max 和超长样本列表。

#### Dev 评测与配置选择

三个 LR Adapter 均在同一 218 条 Dev 上评测。使用原有 Dev Macro Score：

```text
Consolidation Score
  = (Fact F1 + Evidence F1) / 2

Editing Score
  = (Strict Patch Exact Match + Final State Exact Match) / 2

Macro Score
  = (Consolidation Score + Editing Score) / 2
```

每个模型独立选择 Dev Macro Score 最高的 LR；并列时选较低 LR。必须同时报告 JSON Valid Rate、Schema Pass Rate、Unsupported Fact / Edit Rate、No-op Accuracy、Unchanged Fact Retention、Stale Fact Rate、生成 Token 数和延迟。

在 Dream Instruct 最佳 LR 确定后，使用同一个 Adapter 扫描：

```text
diffusion steps = 64 / 128 / 256
temperature = 0.0
alg = entropy
```

按同一 Dev Macro Score 选择 Steps；并列时选择较少 Steps。Dream Instruct 的 Steps 必须独立选择，不得直接复制 Dream Base 的最佳 Steps。

写入新的配置文件：

```text
outputs/v2_experiments/locked_config_supplement_dream_instruct.json
```

至少包含：

- 原始 `locked_config.json` 的路径与 SHA256。
- Dataset Version、train/dev/test SHA256。
- Git commit、dLLM commit、依赖版本。
- Dream Instruct 模型路径、revision / 文件哈希、Tokenizer 哈希。
- 三个 LR 的 Dev 结果、选中 LR 和选择规则。
- 选中的 diffusion steps 及 64/128/256 的 Dev 结果。
- LoRA、Epoch、Batch、Gradient Accumulation、Max Length。
- 沿用的共同 `max_new_tokens`、temperature、alg。
- Seed 42、配置锁定时间及全部 Guardrail 指标。

不得修改原始 `outputs/v2_experiments/locked_config.json`。

### 13.6 Step C：Dream Instruct 三种子训练与 Held-out Test

最终 Dream Instruct SFT 使用：

```text
seed = 42 / 123 / 3407
```

- seed 42：复用本节选中 LR 的完整训练 Adapter，不重复训练。
- seed 123、3407：使用选中的 LR、相同 2,000 Train、218 Dev、3 Epoch 和其余锁定训练配置分别训练。
- 不读取 Held-out Test 的 Prompt / Gold Target 做训练、早停或配置选择。

输出目录：

```text
outputs/v2_training/supplement_dream_instruct/final/seed_42/
outputs/v2_training/supplement_dream_instruct/final/seed_123/
outputs/v2_training/supplement_dream_instruct/final/seed_3407/
```

对 270 条 Held-out Test（135 Consolidation + 135 Editing）评测三个 Dream Instruct SFT Adapter。Dream Instruct 使用本补充实验锁定的 Steps、`temperature=0`、`alg=entropy` 和共同 `max_new_tokens`。

独立评测输出：

```text
outputs/generative_v2/supplement_dream_instruct/test/seed_42/
outputs/generative_v2/supplement_dream_instruct/test/seed_123/
outputs/generative_v2/supplement_dream_instruct/test/seed_3407/
```

Dream Instruct Zero-shot Test 若已有完全匹配的原始预测则复用；否则在独立目录补跑一次，不覆盖旧结果：

```text
outputs/generative_v2/supplement_dream_instruct/test/zero_shot/
```

所有 Test 预测必须记录 270 个 sample IDs、数据 SHA256、模型 revision、Adapter 路径、Prompt / Scorer 版本、共同生成预算、Steps、温度、算法、代码 commit 和生成耗时。

### 13.7 Step D：三模型汇总与统计比较

新增补充汇总，或以向后兼容方式扩展现有 Aggregator；不得改变原有指标定义，不得覆盖原始汇总文件。

建议输出：

```text
outputs/generative_v2/aggregate_supplement_dream_instruct/test_summary.json
outputs/generative_v2/aggregate_supplement_dream_instruct/test_summary.md
```

至少报告：

1. Dream Base SFT：seed 42 / 123 / 3407。
2. Dream Instruct SFT：seed 42 / 123 / 3407。
3. Qwen Instruct SFT：seed 42 / 123 / 3407。
4. Dream Instruct Zero-shot：单独列示，不伪装成三种子结果。
5. 如可复用，Dream Base Zero-shot 和 Qwen Instruct Zero-shot 作为额外参考。

每条 SFT 轨道分别报告每个 seed、Mean ± Std。主要指标：

- Consolidation：Fact F1、Evidence F1。
- Editing：Strict Patch Exact Match、Final State Exact Match。
- Guardrail：JSON Valid Rate、Schema Pass Rate、Unsupported Fact / Edit Rate、No-op Accuracy、Stale Fact Rate、Unchanged Fact Retention。
- 效率：平均生成延迟、生成 Token 数、Tokens/s（可可靠测量时）、训练耗时、峰值显存（可可靠测量时）。

至少完成以下配对比较：

- **主比较：** Dream Instruct SFT − Qwen Instruct SFT。
- **初始化比较：** Dream Instruct SFT − Dream Base SFT。
- **SFT 增益：** Dream Instruct SFT − Dream Instruct Zero-shot。
- **历史比较：** Dream Base SFT − Qwen Instruct SFT（保留原结论并在同一报告中引用）。

统计要求：

- 对 Test sample IDs 做至少 10,000 次 paired bootstrap，95% CI。
- 同一次 bootstrap 对所有模型使用相同 sample indices。
- 不得将三个 seed 的预测拼成三倍样本数当作独立样本。
- 每次 bootstrap 对 sample IDs 做一次共同重采样；对每条 SFT 轨道分别计算三个 seed 在该重采样样本上的指标，再对 seed-level 指标取均值，计算模型间差值。重复至少 10,000 次后取 95% CI。
- 分别报告 seed 间波动和 sample-level bootstrap 不确定性；两者不可合并成一个区间。
- Zero-shot 只有一个确定性配置，单独报告其点估计和 sample-level CI；不得把它算作三种子 Mean ± Std。
- 如果旧模型预测的 sample IDs、Prompt、Scorer 或生成预算与新结果不一致，不得直接配对；先报告并停止该比较，或在原锁定配置下用新目录补跑。

### 13.8 允许修改与新增的文件范围

优先复用现有训练与评测代码，只做必要的向后兼容扩展。

允许新增：

```text
configs/memops_v2_sft_dream_instruct.yaml
scripts/train_dream_instruct_v2.sh
scripts/aggregate_memops_v2_supplement.py
tests/test_dream_instruct_supplement.py
```

若现有 `scripts/train_dream_v2.sh` 已支持显式传入模型路径和输出目录，可直接复用，不必新增训练脚本。若需修改，必须保持默认 Dream Base 行为完全不变。

允许小范围修改：

```text
scripts/train_dream_v2.sh
configs/memops_v2_sft.yaml
scripts/run_generative_eval.py
src/models/writers.py
scripts/aggregate_memops_v2_runs.py
```

修改前先核验实际接口；优先使用新配置和新 wrapper，不做无关重构。

不允许修改：

```text
third_party/dllm/
src/memory/schema.py
src/memory/prompts.py
src/memory/validator.py
src/memory/patch_applier.py
src/ingestion/synthesize_v2.py
src/ingestion/store.py
data/memops_train/
data/memops_train_v2/
outputs/v2_training/smoke/
outputs/v2_training/tuning/
outputs/v2_training/final/
原始 outputs/generative_v2/dev/
原始 outputs/generative_v2/test/
原始 outputs/generative_v2/aggregate/
outputs/v2_experiments/locked_config.json
PROGRESS_2.md
```

允许新增且仅新增本轮训练目录 `outputs/v2_training/supplement_dream_instruct/`。所有补充评测产物必须写入 `outputs/generative_v2/supplement_dream_instruct/`，汇总写入 `outputs/generative_v2/aggregate_supplement_dream_instruct/`；不得写入或覆盖上面列出的原始目录。

### 13.9 自动化测试与验收

至少测试：

1. Dream Instruct 模型路径可通过配置或参数传入，且不会意外加载 Dream Base。
2. Dream Base 原有训练入口默认行为不变。
3. Dream Instruct Tokenizer 审计使用正确 Tokenizer。
4. Prompt Masking 正确，只对 Assistant Target 的被 Mask Token 计算训练 loss。
5. 超长输入 / Target 明确报错，不静默截断或过滤。
6. Smoke 子集样本 ID 与原始 192 条完全一致。
7. 三个 LR 训练目录互不覆盖，已有不匹配 Manifest 时拒绝复用。
8. Dream Instruct Adapter 可以被 Dream Writer 正确加载。
9. Dream Instruct 预测记录模型 revision、Adapter、Steps、预算和 sample IDs。
10. Aggregator 能同时处理 Dream Base、Dream Instruct、Qwen 三条三种子轨道及单次 Zero-shot 参考。
11. paired bootstrap 使用共同 sample IDs，不把 seeds 当作独立样本。
12. 原始 V1 / V2 测试继续通过，原始锁定配置和输出文件未被修改。

在原 Conda 环境运行：

```bash
cd /data/lxy/agent_memory/agentic-dlm-memory
PYTHONPATH=src pytest -q
```

若失败，区分本轮新增回归与原有环境问题；不得通过修改 Schema、Gold 或 Validator 规避失败。

### 13.10 执行顺序与停止条件

严格顺序：

1. Git / 环境 / 模型 / 历史产物预检。
2. Dream Instruct Tokenizer 长度审计。
3. Dream Instruct Zero-shot Smoke。
4. Dream Instruct 5-epoch Smoke SFT 与同样本评测。
5. Smoke 通过后，执行 seed 42 的三个 LR 完整训练。
6. Dev 评测并锁定 LR。
7. Dev 扫描并锁定 Dream Instruct Diffusion Steps。
8. 写入独立 supplement locked config。
9. 训练 seed 123、3407。
10. Held-out Test 评测。
11. 复用并核验旧模型预测，完成三模型汇总与 paired bootstrap。
12. 运行测试，生成 `PROGRESS_3.md` 和补充报告。

任何阶段遇到模型不兼容、数据长度超限、训练目标错误、Smoke 不通过、历史基线无法严格复用或 Test 样本不匹配，应停止相关后续步骤并保留已有产物；不得自行放宽约束或改动 Gold。

### 13.11 最终交付清单

Cursor 最终回复必须逐项报告：

1. 实际 HEAD、分支、工作区状态及原始基线产物核验结果。
2. Dream Instruct 模型路径、revision / 文件哈希、Tokenizer 和环境预检结果。
3. 新增 / 修改文件清单，并说明为何需要修改。
4. Dream Instruct Smoke 的 Zero-shot 与 SFT 结果。
5. Token 长度审计、样本数、是否有过滤或截断。
6. 三个 LR 的训练状态、loss、耗时、Dev 指标及选中 LR。
7. Dream Instruct Diffusion Steps 的 Dev 选择结果。
8. supplement locked config 路径与 SHA256。
9. seed 42 / 123 / 3407 训练和 Test 是否全部完成。
10. Dream Instruct SFT 三种子 Test 指标、Mean ± Std、Bootstrap CI。
11. 与 Dream Base SFT、Qwen Instruct SFT、Dream Instruct Zero-shot 的配对差异和 CI。
12. 原始结果是否被复用；是否有任何原始文件被覆盖（必须为否）。
13. pytest 通过 / 失败数量及原因。
14. `PROGRESS_3.md` 和补充汇总报告路径。
15. 未完成事项、失败原因及需要用户决策的事项。

**不得自动 commit 或 push。不得只回复“完成”。不得伪造训练或评测结果。**

------------------------------------------------------------------------

