# 实验进度（截至 2026-12-10）

本文给外部读者看。规划原文是 `agentic_dlm_memory_experiment_plan_v1.md`。代码、模拟数据和评测结果在本仓库。基座模型和 LoRA 权重因为体积没有放上来，见文末「仓库里有什么」。

当前停在规划第 10 节第 2 步：开发集上的整合和编辑已经生成并打分，JSON 合法率、事实 F1、更新精确匹配都有数，但没有达到第 6 节的通过条件。第 3 步的 DLM 召回、公开基准和 Stage 4/5 都还没做。

## 1. 要回答的问题

在相同记忆预算、检索器和下游 Reader 条件下，扩散语言模型（DLM）是否比同规模自回归模型更适合维护可更新、可追溯、可迁移的 Agent 记忆。规划把验证拆成五阶段：整合、编辑、联想召回、潜变量记忆、智能体效用。Stage 4 和 Stage 5 在文本 DLM 还没超过自回归对照之前保持关闭。

最小实验顺序（第 10 节）是：

1. 用 2k–5k 条 MemOps 样本训练一个 Dream 7B 多任务 LoRA。
2. 先做 Global Refinement 与 Editing，看 JSON 合法率、事实 F1 和更新准确率。
3. 加入混合检索，做 Associative Recall。
4. 在 LongMemEval-S、LoCoMo 上对比；通过后再跑 LongMemEval-V2 和 AMA-Bench。
5. 最后接 MemoryArena；只有端到端有收益，才做 Latent Memory。

第 9 节是八周里程碑，比第 10 节更宽。下面两节分开写，避免把「最小实验走到第 2 步」说成「八周计划的第 2 周已经交付」。

## 2. 已经完成的部分

### 2.1 环境和代码

- Conda 环境在本地 `/data/lxy/conda_envs/diffusion_memory`，Python 3.11.18。不在本仓库里。
- 机器是两张 NVIDIA A100-SXM4-80GB。训练和生成评测都已跑完，GPU 现在空闲。
- 训练框架是 dLLM，commit `ca176752fbceec49c6b4777a2c18ae88e4eb10ed`，代码在 `third_party/dllm`。相对上游有三处本地改动：`dllm/data/utils.py` 可以直接读本地 JSONL，并把 `dev` 映射成训练器使用的 `test` split；`dllm/core/__init__.py` 和 `dllm/pipelines/__init__.py` 改成懒导入，避免训练时安装 `lm_eval` 和 `trl`。
- 依赖版本见 `agentic-dlm-memory/configs/versions.yaml`：transformers 4.57.0，accelerate 1.11.0，peft 0.17.1，datasets 4.2.0。Deepspeed、flash-attn、bitsandbytes、vllm、trl、lm-eval 没有安装。
- 实验代码在 `agentic-dlm-memory/src`：记忆 schema 与校验、整合/编辑/召回提示、模拟器、BM25 + BGE-M3 混合检索、指标、Dream/Qwen 生成器、生成评测。

### 2.2 数据

数据来自自建状态/事件模拟器，不是 MSC、ALFWorld，也不是教师模型标注。`data/memops_train/manifest.json` 写明 `label_source: program_state`。1000 条轨迹，种子 42。每条轨迹产出 CONSOLIDATE、EDIT、RECALL、ABSTRACT 四个样本。

划分按 `sha256(f"{seed}:{traj_id}")`，不是正好 800/100/100。实际计数：

| 划分 | 每任务条数 | 四任务合计 | 用途 |
|---|---:|---:|---|
| train | 见下表配额 | 2000 | SFT |
| dev | 81 | 324 | 训练器的 eval split，也是这次生成评测 |
| test | 110 | 440 | 未参与 SFT，也未做生成评测 |

训练集配额：CONSOLIDATE 500、EDIT 600、RECALL 500、ABSTRACT 400。文件：

- `agentic-dlm-memory/data/memops_train/samples.jsonl`：完整样本，约 23MB。
- `agentic-dlm-memory/data/memops_train/sft/train.jsonl`：2000 条 `messages`。
- `agentic-dlm-memory/data/memops_train/sft/test.jsonl`：324 条开发集 `messages`。

需要知道的数据限制：

- 规划第 9 节第 2 周的 MemOps-Train v1（MSC、ALFWorld、教师标注、约 1000 条人工抽检、2–3 万条）没有做。第 10 节第 1 步允许先用 2k–5k 条，所以最小实验的第 1 步可以用这 2000 条算完成，八周计划的第 2 周不能算完成。
- 编辑标签里实际只有 `supersede` 和 `add`。`update`、`deprecate`、`link` 出现在提示和代码枚举里，金标操作次数是 0。记忆字段里的 `links` 不是操作 `op: link`。
- 整合提示只要求输出 `{"memories": [...]}`，没有把 schema 的全部字段名写进提示。严格 schema 要求 `memory_id`、`type`、`subject`、`relation`、`object`、`valid_from`、`valid_to`、`confidence`、`source_event_ids`、`links`、`version`、`status`，且 `additionalProperties: false`。
- 事实 F1 是规范化三元组 `(subject, relation, object)` 的精确匹配。同义改写记 0。JSON 解析失败按空预测计入均值，该条事实指标为 0。

### 2.3 第 10 节第 1 步：一次多任务 LoRA

只训练了一个模型，四个任务共用，没有按任务拆开。基座是本地 Dream-v0-Base-7B，revision `6572adb5535263e4d1a337b56942ba48b6dee2a9`。配置在 `agentic-dlm-memory/configs/dream_sft.yaml`。

- LoRA r=16，alpha=32，dropout=0.05，全部线性层。可训练参数 40,370,176 / 7,655,986,688（0.5273%）。
- 2 张 GPU，每卡 batch 2，梯度累积 8，有效 batch 32。
- 最大长度 2048，学习率 5e-5，warmup 3%，cosine，bf16，AdamW。
- 1 个 epoch，种子 42，63 步，`train_runtime` 497.877 秒。平均训练损失 0.2436。
- 规划里的完整设置是 2–3 个 epoch、学习率还要比较 1e-5 和 2e-5、最终对比至少 3 个种子。这些都没跑。这次是 1 个 epoch、1 个种子、学习率 5e-5 的冒烟训练。

训练损失（每 5 步记录一次）：5/0.284，10/0.267，15/0.602，20/0.229，25/0.214，30/0.298，35/0.211，40/0.130，45/0.198，50/0.157，55/0.139，60/0.122。第 15 步那次 0.602 是单批尖峰。结束时开发集 teacher-forced 指标：eval_loss 0.01818，eval_nll 0.01528，eval_ppl 1.01539。这个 ppl 是随机掩码下、正确答案大部分仍可见时的去噪损失，不是开放生成质量。曲线在 `outputs/dream-memory-multitask/seed_42/checkpoint-63/trainer_state.json`。没有 wandb 图。

### 2.4 检索基线（还不是第 3 步的 DLM 召回）

CPU 流水线已经能跑通，金标校验错误为 0。`structured_latest`、`structured_edit`、`structured_rule`、`oracle` 直接读模拟器字段，事实 F1 和编辑精确匹配都是 1。它们是指标上限和流水线自检，不是模型结果。

开发集（每项 n=81）上，不调用 DLM/AR 的结果：

- 整合 `raw_store`：事实 F1 0.800，精确率 0.667，召回 1，事件覆盖 1。
- 编辑 `no_edit`：事实 F1 0.5，过期事实率 1，未改事实保留率 1，更新精确匹配 0。
- 召回：评测用的是模拟器打乱后的 7 个候选，不是全库 top-20 再重排。BM25 总 recall@1 0.667、recall@5 1。其中联想问句（n=27）BM25 recall@1 是 0、recall@5 是 1。BGE-M3 稠密检索和 BM25+稠密混合在这批合成数据上 recall@1、recall@5、MRR 都是 1，包括联想问句。稠密检索已经顶满，这批数据上看不到 DLM 重排的空间。

对应文件：

- `outputs/memops_dev/metrics.json`、`outputs/memops_test/metrics.json`：BM25。
- `outputs/memops_dev_bge/metrics.json`、`outputs/memops_test_bge/metrics.json`：加了 BGE-M3。测试集 n=110，数量级与开发集一致。

### 2.5 第 10 节第 2 步：开发集生成评测

只评了开发集，每个写作任务 81 条，三个写作任务共 243 条。RECALL 没有做生成评测。测试集没有生成。

三个写者：

| 写者 | 权重 | 是否在 MemOps 上训练 |
|---|---|---|
| Dream LoRA | Dream-v0-Base-7B + `checkpoint-final` | 是，上面那一次 SFT |
| Dream-Instruct | Dream-v0-Instruct-7B | 否，零样本 |
| Qwen2.5-7B-Instruct | 官方 Instruct | 否，零样本。规划第 7.2 节「同一批样本训练 AR」没有做 |

解码：温度 0。Dream 使用 `alg=entropy`、512 步、最多 640 个新 token。Qwen 是贪心解码，同样最多 640 个新 token。金标目标 token：最少 132，中位数 445，95 分位 522，最大 526。512 步是揭开掩码的轮数，不是生成 512 个 token。官方示例默认是 128 步、128 个新 token、温度 0.2。

JSON 解析失败保留在均值里，按空答案计。指标文件：

- `outputs/generative_dev/dream-sft-seed42/metrics.json`
- `outputs/generative_dev/dream-instruct/metrics.json`
- `outputs/generative_dev/qwen2.5-7b-instruct/metrics.json`

原始输出在各自目录的 `predictions.jsonl`。

开发集结果，四舍五入到三位小数：

整合 CONSOLIDATE，n=81：

| 指标 | LoRA | Dream-Instruct | Qwen |
|---|---:|---:|---:|
| JSON 合法率 | 0.395 | 0.679 | 1.000 |
| schema 通过率 | 0 | 0 | 0 |
| 事实 F1 | 0.002 | 0 | 0 |
| 证据归因 | 0.012 | 0 | 0 |
| 事件覆盖 | 0.265 | 0.475 | 0.835 |

编辑 EDIT，n=81：

| 指标 | LoRA | Dream-Instruct | Qwen |
|---|---:|---:|---:|
| JSON 合法率 | 0.852 | 0.901 | 0.988 |
| schema 通过率 | 0.160 | 0.185 | 0.235 |
| 事实 F1 | 0.663 | 0.522 | 0.704 |
| 更新精确匹配 | 0 | 0 | 0 |
| 冲突解决 | 0.111 | 0.025 | 0.333 |
| 过期事实率 | 0.765 | 0.901 | 0.012 |
| 未改事实保留 | 0.988 | 1.000 | 0.926 |
| 无依据编辑 | 0 | 0 | 0.187 |

抽象 ABSTRACT，n=81。第 10 节第 2 步正文点名的是整合和编辑，抽象是同一次多任务评测顺带测的：

| 指标 | LoRA | Dream-Instruct | Qwen |
|---|---:|---:|---:|
| JSON 合法率 | 0.222 | 0.852 | 0.469 |
| schema 通过率 | 0 | 0.099 | 0 |
| 事实 F1 | 0 | 0 | 0 |

通过条件（第 6 节）：

- Stage 1：相同 token 预算下，事实 F1 或覆盖率稳定高于对照，且证据归因不下降。LoRA 的整合事实 F1 是 0.002，事件覆盖 0.265，都低于 Qwen 的覆盖率 0.835。未通过。
- Stage 2：新状态更新正确，同时不破坏未被新证据影响的旧事实。三个模型的更新精确匹配都是 0。LoRA 过期事实率 0.765。Qwen 过期事实率 0.012、事实 F1 0.704，是三者里最接近的，但精确匹配仍是 0。未通过。

因此第 2 步是「测完了，没通过」，不是「还没测」。

### 2.6 一条具体的失败样本

`dev_CONSOLIDATE_traj_0004` 的 Dream LoRA 输出在 `outputs/generative_dev/dream-sft-seed42/predictions.jsonl`。原始字符串 1743 个字符、635 个 token，没有超过 640 token 上限。解析错误是 `Expecting ',' delimiter: line 1 column 739`。第一个记忆在 `pollen` 后面写成了 `}},{`，数组里的对象结束后多了一个 `}`。

这段输出不是纯噪声。它写出了 `user_0004`、过敏原 `pollen`、饮料 `barley tea` 和若干 `evt_0004_*`。格式是崩的：`links_to` 出现 25 次，`links_from` 出现 19 次，而整个 `samples.jsonl` 里这两个字段一次都没有；同一对象里 `status`、`subject`、`relation` 重复；用了 `id` 而不是 `memory_id`，关系写成 `allergy` / `preference`，金标是 `allergic_to` / `prefers_drink`。长度预算被这段循环用掉，第三个记忆停在 `source_event_ids` 半截。

同一条上，Dream-Instruct 的 JSON 因为最外层少一个 `}` 而不合法；即便补上括号，字段名仍然对不上 schema。Qwen 的 JSON 能解析，但是字段用了 `value`，schema 不通过，事实 F1 因缺少 `object` 而为 0，事件覆盖率是 1。

读指标时有两个日志坑：

- Qwen 的 `truncated_rate` 在整合上是 1.0，不能当成真的截断。当时的代码把以 markdown 围栏结尾的合法 JSON 也标成截断。Qwen 和已经启动的 LoRA 进程用的是旧代码。后来的脚本会先去掉尾部围栏再判断。
- 日志里非编辑任务的 `exact=nan`，是因为更新精确匹配只在编辑任务上计算，打印语句仍总会输出这个字段。

## 3. 当前卡在哪里

卡在第 10 节第 2 步的通过条件。优化本身是正常的：损失下降，checkpoint 已保存，编辑任务上 LoRA 的事实 F1 有 0.663。开放生成没有形成可提交的记忆：整合 schema 通过率全是 0，编辑更新精确匹配全是 0，LoRA 的整合 JSON 合法率还低于没看过这批数据的 Dream-Instruct。

和第 9 节对照：第 1 周的环境和合成评测流水线有了。第 2 周的 MemOps-Train v1 没有。第 3–4 周只有这一次冒烟 checkpoint 和开发集指标。第 5–8 周没开始。

还没做的事：

- 同一批样本上的 Qwen SFT。现在的 AR 对照是零样本 Instruct。
- 2–3 个 epoch、1e-5 / 2e-5 学习率、至少 3 个种子。
- 扩散步数和生成长度的系统扫描。现在只有 512 步 / 640 token 这一组正式结果；更早的冒烟在 `outputs/generative_smoke/`，128 步配 1024 token 时重复字段更严重。
- 测试集生成评测。
- DLM 联想召回。BM25 和 BGE 基线已经有了。
- MSC、ALFWorld、教师标注和人工抽检。
- LongMemEval、LoCoMo、AMA-Bench、LongMemEval-V2、MemoryArena。
- Stage 4 潜变量记忆、Stage 5 智能体效用。代码里 Stage 4 会直接拒绝执行。

关于「揭码生成和训练目标看起来不一致」：多轮揭码就是 Dream 自己的生成方式，随机掩码去噪也是它的训练目标，这次没有把两套算法接错。开发集 ppl 量的是部分可见答案上的补空，生成指标量的是从全掩码开始揭开整段。这个差别是模型族自带的。实验设置改变的是差距有多大：这里要求一次写最长约 640 token 的严格 JSON，温度 0；官方示例是 128 token、温度 0.2 的短回答。

## 4. 仓库里有什么，什么没上传

Gitee 普通仓库单文件上限约 100MB。上传前的体积：

| 内容 | 体积 | 是否上传 |
|---|---:|---|
| 四个基座模型目录 `models/` | 47GB。Dream Base、Dream Instruct、Qwen 各约 15GB，bge-m3 约 4.3GB | 否 |
| Hugging Face / pip 缓存 `.cache/` | 3.1GB | 否 |
| 临时目录 `.tmp/` | 106MB | 否 |
| LoRA `adapter_model.safetensors` | 每份 161,533,192 字节（约 154MB）。`checkpoint-63` 与 `checkpoint-final` 内容相同 | 否。超过单文件上限 |
| 代码、配置、模拟数据、指标、预测、训练日志、dLLM 源码 | 去掉权重和动图后约几十 MB | 是 |

权重留在本地：

- 基座：`/data/lxy/agent_memory/models/Dream-v0-Base-7B`、`Dream-v0-Instruct-7B`、`Qwen2.5-7B-Instruct`、`bge-m3`。
- LoRA：`agentic-dlm-memory/outputs/dream-memory-multitask/seed_42/checkpoint-final/` 与同级的 `checkpoint-63/`。仓库里保留了这两处的 `adapter_config.json`、`trainer_state.json` 和分词器配套文件，没有 `adapter_model.safetensors`。`checkpoint-final` 就是第 63 步保存的那次。

本地路径写在配置和 `run_config.json` 里。换机器要先把上面的模型放到相同路径，或改配置。

训练日志在 `outputs/logs/`。`gen_dream_instruct.log` 只剩两行：SFT 结束后链式启动的第二次 Instruct 发现任务已完成，把原日志覆盖成了 `nothing pending`。Instruct 的指标以 `metrics.json` 为准，不以这个日志为准。
