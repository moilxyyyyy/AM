# Cursor 工程修复任务：v3.2 私有目录迁移、G1 门禁加固与 8K OOM 恢复

## 一、任务背景与目标

项目根目录：

`/data/lxy/agent_memory`

代码仓库：

`/data/lxy/agent_memory/gmem_research`

本轮工作以 GitHub `main` 上的 `4d5cc30` 为参考基线。若本地 HEAD
已有后续提交，以实际工作区为准，不得回退代码。

研究项目：DLM Generative Memory Research v3.2。

本轮只处理三个问题：

1.  将 `private_reviews` 迁回项目根目录内部。
2.  修复 G1 判定逻辑，使其真正检查原始实验结果和所有必要的硬性条件。
3.  对 AR/Qwen 和 iLLaDA 的真实 8K 训练负载进行 OOM 排查与恢复。

本轮不是正式训练阶段，也不是扩大实验阶段。

**最终目标是让工程和实验能够正确、可靠地继续推进，而不是为了让门禁显示
PASS 而修改指标或降低标准。**

------------------------------------------------------------------------

## 二、最高优先级：保护历史记录

现有运行：

`v3_pilot42_reaudit`

必须作为历史记录保留。

禁止：

-   覆盖旧 run 的配置快照。
-   覆盖旧 run 的 G0/G1 决策文件。
-   直接使用新配置对旧 run 执行 `--resume`。
-   修改历史实验结果来掩盖失败。
-   将旧 run 的 HOLD 改成 PASS。
-   删除原始审计记录或技术探针记录。

本轮创建一个全新的运行：

`v3_pilot42_reaudit_private01`

对应目录：

``` text
/data/lxy/agent_memory/gmem_research/runs/v3_pilot42_reaudit_private01/

/data/lxy/agent_memory/private_reviews/v3_pilot42_reaudit_private01/
```

新 run 必须生成自己的：

-   配置快照；
-   运行锁；
-   G0/G1 决策；
-   E0/E1 工件；
-   私有审核数据；
-   原始技术探针记录；
-   SHA256 校验记录。

不得继承旧 run 的 G0/G1 PASS 状态。

旧 run
的实验数据可以作为重新核验的参考，但必须区分原始结果、迁移数据和本次新运行产生的结果。

------------------------------------------------------------------------

## 三、阶段 A：修改 private_reviews 目录策略

### A1. 修改配置

文件：

`configs/v3/base.yaml`

注意：配置项位于 `paths` 下面，不是 YAML 根级别。

修改为：

``` yaml
paths:
  project_root: /data/lxy/agent_memory
  private_reviews_root: /data/lxy/agent_memory/private_reviews
```

其他路径保持原样。

最终路径应当是：

``` text
/data/lxy/agent_memory/
├── gmem_research/
│   ├── configs/
│   ├── src/
│   ├── scripts/
│   └── runs/
│       ├── v3_pilot42_reaudit/
│       └── v3_pilot42_reaudit_private01/
│
├── private_reviews/
│   ├── v3_pilot42_reaudit/
│   └── v3_pilot42_reaudit_private01/
│
├── models/
└── ...
```

### A2. 修改 private_root.py

文件：

`src/gmem/experiment/private_root.py`

当前代码通过 `git_worktree()` 强制要求 private root 必须位于 Git
worktree 外部。

这一限制现在正式取消。

新的要求：

1.  `private_reviews_root` 必须是绝对路径。

2.  必须位于配置的 `project_root` 内。

3.  规范路径必须落在：

    `/data/lxy/agent_memory/private_reviews/`

4.  每个 run 自动追加自己的运行名称。

5.  必须检查 `run_name`，禁止路径穿越。

6.  必须解析符号链接，防止最终实际路径意外逃离项目根目录。

7.  创建目录时自动设置权限 `0700`。

8.  已有目录权限不符合要求时，按明确的修复流程调整。

9.  保留目录可读、可写、可执行检查。

最终解析结果：

``` python
operational_private_root(
    config,
    "v3_pilot42_reaudit_private01"
)
```

必须得到：

``` text
/data/lxy/agent_memory/private_reviews/v3_pilot42_reaudit_private01/
```

**不再检查该目录是否处于 Git worktree 内。**

不需要为了满足 GitHub 公开仓库的隔离策略而把项目文件迁到其他目录。

可以保留原来的 `git_worktree()`
工具函数供其他诊断使用，但不得继续让它阻止合法的项目内 private root。

### A3. 迁移现有私有数据

原目录：

`/data/lxy/private_reviews/v3_pilot42_reaudit/`

目标目录：

`/data/lxy/agent_memory/private_reviews/v3_pilot42_reaudit/`

执行顺序：

1.  检查源目录和目标目录。
2.  检查是否存在符号链接、重名文件和冲突。
3.  复制全部文件及目录结构。
4.  逐文件计算 SHA256。
5.  对比迁移前后的文件数量、相对路径、文件大小和 SHA256。
6.  验证目录权限为 `0700`。
7.  生成迁移清单，记录源路径、目标路径、文件数量和校验结果。

只有在逐文件核验完全一致之后，才能处理旧位置的副本。

可以将旧位置的副本迁入项目内部的
`_migration_backup/`，作为回滚备份。不要误删
`/data/lxy/private_reviews/` 下其他运行的数据。

### A4. 检查所有硬编码路径

全局搜索：

-   `/data/lxy/private_reviews`
-   `v3_pilot42_reaudit`
-   `git_worktree`
-   `outside the git worktree`
-   `private_reviews_root`

重点检查：

-   `scripts/v3_e1_real.py`
-   `scripts/v3_merge_real_e1.py`
-   `src/gmem/report/decision_v3.py`
-   `src/gmem/experiment/private_root.py`
-   相关测试和任务文档。

特别注意：

`v3_e1_real.py` 当前调用：

``` python
require_private_root(
    config,
    "v3_pilot42_reaudit",
    create=True
)
```

必须改为根据实际运行目录获取：

``` python
require_private_root(
    config,
    run_dir.name,
    create=True
)
```

不能让新 run 的原始数据继续写入旧 run 的私有目录。

`v3_merge_real_e1.py` 当前也有硬编码：

``` python
RUN = Path("runs/v3_pilot42_reaudit")
```

改为接收运行名称参数，确保能够正确合并新 run 的 E1 工件。

G0/G1 的 `resume_command` 也必须动态使用：

``` python
run_dir.name
```

不能继续指向旧 run。

### A5. 更新测试

修改：

`tests/test_v3_repo_hygiene.py`

原来测试：

-   private root 必须在 worktree 外；
-   worktree 内必须拒绝；

现在均应调整。

新的测试应覆盖：

-   项目内指定 private_reviews 路径允许使用；
-   项目根目录之外的路径拒绝；
-   符号链接逃逸拒绝；
-   目录权限不是 0700 时拒绝或按创建流程修复；
-   正确追加 run_name；
-   不同 run 不能意外共用同一个私有目录。

现有 Git ignore 和历史文件检查可以保留，但不再把 worktree
外部存储作为必要条件。

------------------------------------------------------------------------

## 四、阶段 B：修复 G1 门禁逻辑

文件：

`src/gmem/report/decision_v3.py`

这是本轮非常重要的工作。

### B1. 修复 8K backward 检查漏洞

当前 `E1/lengths.json` 中：

AR：

``` json
{
  "target": 8192,
  "token_count": 8138,
  "ok": true,
  "backward_ok": false,
  "backward_oom": true
}
```

iLLaDA：

``` json
{
  "target": 8192,
  "token_count": 8147,
  "ok": true,
  "backward_ok": false,
  "backward_oom": true
}
```

但当前 `decide_g1()` 只检查顶层：

``` python
if payload.get("ok") is False:
    reasons.append(label)
```

这会漏掉内部反向传播失败。

必须改为逐模型、逐长度检查。

主模型：

-   AR/Qwen
-   iLLaDA

两个模型都必须检查：

  目标长度   必须检查
  ---------- -------------------
  1K         forward、backward
  2K         forward、backward
  4K         forward、backward
  8K         forward、backward

8K 是主线硬门槛。

8K 行必须满足：

-   实际输入长度不超过 8192；
-   真实输入，无 EOS/PAD 填充；
-   forward 成功；
-   forward 输出有限；
-   backward 至少完成一次；
-   backward 无 OOM；
-   loss 有限；
-   梯度有限；
-   梯度有效且非零；
-   对应模型和输入 SHA 完整。

缺少 8K 行、缺少 backward
结果、`backward_ok=false`、`backward_oom=true`，均不得通过该项验收。

Dream 只要求 2K 对照，不得将 Dream 的结果替代 AR 或 iLLaDA。

### B2. Canvas 原始 trace 核验

当前 G1 主要检查：

-   私有 trace 是否存在；
-   SHA 是否匹配。

这还不够。

需要从：

`private_reviews/<run>/e1/canvas_trace_illada.json`

重新核验原始数据。

检查：

1.  真实 fit 来源组数量和唯一性。
2.  1、2、3、6 槽覆盖。
3.  W=96。
4.  初始化 MASK 正确。
5.  固定 token 未被改变。
6.  槽位置不重叠。
7.  Serial 未来槽保持 MASK。
8.  最终没有遗留 MASK。
9.  单槽 Joint/Serial 一致。
10. 右侧普通可见文本扰动确实发生。
11. 右侧扰动没有改变 MASK/EOS/PAD 数量、序列长度和位置。
12. 右侧可见文本扰动对 iLLaDA 左侧 logits 的影响超过 `1e-5`。

单槽没有右侧第二个槽的情况，应按不适用处理，不得错误判失败。

当前两个真实样本超过 8K：

-   14612 tokens
-   23769 tokens

继续保留为 overflow。

禁止：

-   截断；
-   伪装成完整输入；
-   删除失败记录；
-   为了通过门禁临时替换不利样本。

如果当前确定性抽样仍然产生 overflow，必须如实报告并保持 HOLD。

### B3. 分离 Canvas 和 Length 原始工件

建议修改 `v3_e1_real.py` 和合并脚本，使 Canvas 和 Length
各自拥有独立的原始 trace SHA。

例如：

``` text
private_reviews/<run>/e1/
├── canvas_trace_ar.json
├── canvas_trace_illada.json
├── canvas_trace_dream.json
├── length_trace_ar.json
├── length_trace_illada.json
└── length_trace_dream.json
```

对应公开聚合文件记录：

-   canvas_trace_sha256；
-   length_trace_sha256；
-   原始输入数量；
-   实际 token 数；
-   失败数量；
-   OOM 数量；
-   失败原因。

G1 必须验证两个 SHA，而不是仅凭某个私有文件存在就认为通过。

原文、逐 token IDs 和金标仍放在项目内的 private_reviews 中。

### B4. 修复合并逻辑

文件：

`scripts/v3_merge_real_e1.py`

要求：

-   通过参数指定 run。
-   不再硬编码旧 run。
-   AR 和 iLLaDA 是 G1 主模型。
-   Dream 是 2K 参照，不应因为 Dream 缺失而单独否决主模型的长度门槛。
-   主模型的缺失、失败、OOM 必须正确反映到聚合结果。
-   顶层 `ok` 必须从子项重新计算。

### B5. G1 状态和原因码

保持原有语义：

-   PASS：所有必要条件真实满足。
-   HOLD：证据尚未完成或门槛尚未满足。
-   BLOCKED：资源或数据条件无法满足，或规定的恢复流程耗尽后仍然 OOM。

特别是：

如果 8K OOM 恢复流程全部执行后仍失败，必须记录 `BLOCKED`，而不是用普通的
HOLD 或 PASS 掩盖。

同时：

-   G0 未通过，G1 不得 PASS。
-   正式 Smoke 未通过，G1 不得 PASS。
-   technical_only 的 LoRA 测试不得代替正式 Smoke。
-   零样本 MultiWOZ 不得替代正式训练验证。

不得修改 G0/G1 的实验阈值。

### B6. 动态恢复命令

修改 G0/G1 的恢复命令生成逻辑。

所有命令使用当前 `run_dir.name`。

禁止新 run 的决策文件继续指向：

`v3_pilot42_reaudit`

------------------------------------------------------------------------

## 五、阶段 C：8K OOM 诊断和恢复

这是本轮 GPU 工作的核心。

### C1. 先修正现有测试方法

当前：

`scripts/v3_e1_real.py`

中的 `length_one()` 使用：

``` python
loss = logits.float().pow(2).mean()
loss.backward()
```

同时直接对完整基座模型执行反向传播。

这个测试不能代表项目真实的 LoRA 训练负载。

原因：

1.  完整基座模型没有按照正式训练配置冻结。
2.  没有正确模拟 LoRA 训练。
3.  没有启用正式配置要求的梯度检查点。
4.  `logits.float()` 会产生完整 FP32 logits 张量。
5.  `pow(2)` 会产生额外张量。
6.  这个 loss 不是 v3.2 的实际训练目标。

因此，现有 OOM 结果必须保留为历史技术诊断，但不能直接推断正式 LoRA
训练必然 OOM。

**重新建立符合真实训练配置的 8K 技术负载测试。**

### C2. 严格使用正式训练配置

依据 `configs/v3/base.yaml`。

必须保留：

  配置                     要求
  ------------------------ ---------------
  基座精度                 BF16
  micro batch              1
  单卡梯度累积             16
  gradient checkpointing   开启
  checkpointing            non-reentrant
  use_cache                false
  optimizer                AdamW
  LoRA r                   16
  LoRA alpha               32
  dropout                  0.05
  LoRA bias                none
  RSLoRA                   false
  target modules           七类投影

LoRA target：

``` text
q_proj
k_proj
v_proj
o_proj
gate_proj
up_proj
down_proj
```

必须冻结基座参数。

不得意外解冻 embedding 或 lm_head。

必要时使用：

``` python
model.gradient_checkpointing_enable(
    gradient_checkpointing_kwargs={"use_reentrant": False}
)
```

若模型架构不支持该接口，必须检查实际支持方式，不能静默跳过。

只有确实需要时才启用 `enable_input_require_grads()`。

### C3. 使用真实 8K 输入

从当前锁定的真实 fit 数据中选择最接近 8K 的样本。

使用：

-   真实 chat template；
-   真实 O/H/N/D；
-   固定计划；
-   真实槽标题；
-   W=96；
-   真实特殊 token；
-   完整实际编码。

不能：

-   用 EOS/PAD 填充；
-   重复文本凑长度；
-   截断证据；
-   修改 tokenizer；
-   修改模型权重；
-   更换模型 revision。

记录实际输入 token 数和 SHA256。

技术测试可以使用确定性 synthetic target 进行梯度与显存检查，但必须标记：

`technical_only=true`

不得使用未审核 gold 进行事实恢复评分，不得将技术测试包装成正式 Smoke。

AR 和 iLLaDA 必须分别测试。

### C4. 按规定顺序恢复 OOM

严格按照以下顺序处理。

**步骤 1：micro-batch**

确认 micro-batch=1。

**步骤 2：关闭 cache**

确认 `use_cache=false`。

**步骤 3：BF16**

确认基座实际使用 BF16，禁止静默退回 FP32。

**步骤 4：梯度检查点**

启用 non-reentrant gradient checkpointing。

**步骤 5：SDPA**

在模型和当前 PyTorch 环境支持的情况下启用 SDPA。

**步骤 6：分块计算交叉熵**

当前 `models/objective.py` 的 `masked_ce()` 对完整 logits 执行
`log_softmax`。

检查能否实现数学等价的分块版本：

-   仅选择有效 loss positions；
-   按 32 个位置分块；
-   分块计算 cross entropy；
-   保留原来的权重归一化；
-   保留原来的 loss mask；
-   不改变训练目标。

在 1K/2K 小样本上验证新旧 loss 和梯度一致性。

如果模型支持从 hidden states 选择目标位置再执行
lm_head，可以进一步减少完整 logits 的显存占用。

但必须先与原始输出进行数值对照，保证位置对齐规则没有改变。

AR 继续遵守 `p-1` 预测规则，iLLaDA 继续遵守 `p` 预测规则。

**步骤 7：释放不必要的显存对象**

检查并优化：

-   logits；
-   hidden states；
-   临时 loss；
-   逐步历史；
-   不必要的缓存；
-   backward 后的计算图引用。

OOM 后在独立进程中重新加载模型，避免残留显存污染下一次实验。

每个步骤记录单独结果，不能只报告最后一次成功。

### C5. LoRA 技术梯度检查

检查：

`scripts/v3_e1_probe.py`

当前第一次 backward 就检查全部 LoRA 参数梯度是否非零，可能受到 LoRA
零初始化的影响。

通常 LoRA B 矩阵初始化为零，第一次反向传播时 A
矩阵梯度为零可能是正常现象。

修改技术检查：

1.  初始化 LoRA。
2.  记录第一次 backward 的梯度。
3.  执行一次确定性 optimizer update。
4.  清空梯度。
5.  再次执行 backward。
6.  检查 A/B 参数梯度是否有限且非零。
7.  记录每类模块的梯度统计。
8.  完成 adapter 保存。
9.  销毁原模型。
10. 重新加载原始基座和 adapter。
11. 比较 logits 和 greedy token。

保留：

`technical_only=true`

这不是正式 Smoke。

不得仅因为技术梯度检查通过，就修改 G1 为 PASS。

### C6. OOM 记录要求

每个模型、每种恢复方案均需记录：

-   模型 revision；
-   模型 SHA；
-   tokenizer SHA；
-   上游代码 SHA；
-   输入 SHA；
-   实际 token 数；
-   GPU 型号和显存；
-   micro batch；
-   gradient accumulation；
-   BF16；
-   gradient checkpointing；
-   SDPA；
-   loss 类型；
-   chunk size；
-   forward 次数；
-   backward 次数；
-   optimizer step 数；
-   CUDA peak allocated；
-   CUDA peak reserved；
-   耗时；
-   loss 是否有限；
-   梯度是否有限且非零；
-   是否 OOM；
-   恢复后是否成功。

原始 token IDs 和底层逐样本 trace 存放在：

`private_reviews/<run>/e1/`

仓库内保留脱敏摘要和 SHA。

AR 与 iLLaDA 逐个执行，不要为了测时在同一张卡上并行叠加负载。

如果 GPU 被其他进程占用，不要擅自终止其他进程，先记录资源情况。

### C7. 不允许的 OOM 解决方法

严禁：

-   将 8K 改成 4K；
-   将 8K 改成 2K；
-   删除长样本；
-   截断上下文；
-   修改原始输入；
-   重复文本凑长度；
-   改用 Dream 代替 iLLaDA；
-   改换 checkpoint；
-   降低权重精度；
-   量化基座来冒充原配置；
-   删除失败记录；
-   只报告成功的模型。

如果按规定顺序执行后仍然 OOM：

记录为 BLOCKED，保留完整可复现条件和显存报告。

------------------------------------------------------------------------

## 六、阶段 D：正式执行顺序

严格按照以下顺序。

### D1. 先完成代码和目录修改

先不启动 GPU 实验。

检查：

-   配置；
-   private_root；
-   run_name；
-   恢复命令；
-   G1 gate；
-   E1 trace；
-   merge 脚本；
-   测试。

### D2. 建立新 run

在：

`/data/lxy/agent_memory/gmem_research`

执行：

``` bash
python -m gmem doctor \
  --config configs/v3/base.yaml \
  --run v3_pilot42_reaudit_private01
```

然后重新执行 E0：

``` bash
python -m gmem audit \
  --stage E0 \
  --split dev \
  --config configs/v3/base.yaml \
  --run v3_pilot42_reaudit_private01
```

重新导出审核队列：

``` bash
python -m gmem review \
  --kind evidence \
  --split dev \
  --action export \
  --config configs/v3/base.yaml \
  --run v3_pilot42_reaudit_private01
```

重新计算 G0：

``` bash
python -m gmem decide \
  --gate G0 \
  --config configs/v3/base.yaml \
  --run v3_pilot42_reaudit_private01
```

人工审核尚未完成时，G0 保持 HOLD，这是正确结果。

Cursor 不得替研究者签署审核。

### D3. 重新运行真实 E1 探针

修复脚本中的 run_name 和 private_root 后，使用新 run 运行真实探针。

优先顺序：

1.  AR/Qwen。
2.  iLLaDA。
3.  Dream 2K 对照。

使用 `scripts/v3_e1_real.py` 及其真实参数入口，完整记录新的
Canvas、Length 和私有 trace。

不要覆盖旧 run 的任何结果。

修改后的 `v3_merge_real_e1.py` 必须针对新 run 执行。

### D4. 执行 OOM 恢复实验

AR 和 iLLaDA 分别执行 C4 中的全部步骤。

每个模型独立记录结果。

如果 8K backward 仍失败，停止在技术诊断阶段，不得继续扩大实验。

### D5. 重新计算 G1

使用新的：

-   alignment；
-   sentinel；
-   canvas；
-   lengths；
-   OOM recovery；
-   LoRA；
-   reload；
-   MultiWOZ；
-   private trace；
-   SHA256。

执行：

``` bash
python -m gmem decide \
  --gate G1 \
  --config configs/v3/base.yaml \
  --run v3_pilot42_reaudit_private01
```

不得手动修改 G1 JSON 来制造通过结果。

------------------------------------------------------------------------

## 七、测试要求

新增或修改测试，至少覆盖：

### private root

-   项目内 private root 合法。
-   项目外 private root 非法。
-   symlink escape 非法。
-   权限检查正确。
-   不同 run 目录隔离。
-   运行名称安全检查。

### G1

-   顶层 `ok=true`，但 AR 8K backward OOM，必须拒绝 PASS。
-   顶层 `ok=true`，但 iLLaDA 8K backward OOM，必须拒绝 PASS。
-   缺少 8K backward 数据，必须拒绝 PASS。
-   缺少原始 trace，必须拒绝 PASS。
-   trace SHA 不匹配，必须拒绝 PASS。
-   Canvas 存在 overflow，不得静默通过。
-   Dream 缺失不能单独否决 AR/iLLaDA 主模型门槛。
-   G0 HOLD 时 G1 不能 PASS。
-   Smoke 未完成时 G1 不能 PASS。
-   `summary.json` 声称 PASS 不得影响实际判定。

### OOM

-   分块 CE 与原始 CE 的 loss 数值一致。
-   梯度一致。
-   BF16 下梯度有限。
-   LoRA 零初始化第一次梯度与更新后梯度分别记录。
-   OOM 后重新加载模型可以重新执行探针。

运行：

``` bash
python -m pytest -q -m 'not gpu and not external'
```

GPU 环境允许时：

``` bash
python -m pytest -q -m gpu
```

另外执行：

``` bash
python -m compileall -q src/gmem scripts
git diff --check
```

------------------------------------------------------------------------

## 八、本轮明确禁止启动的实验

由于 G0 目前仍为 HOLD：

-   不运行正式 Smoke。
-   不运行 E2F。
-   不启动正式训练。
-   不启动 E2V。
-   不启动 E3/E4/E5。
-   不改变实验假设。
-   不重新划分数据集。
-   不重新搜索上下文窗口。
-   不改变 LoRA 超参数。
-   不改变模型版本。

本轮的 8K 技术探针只能用于工程可行性诊断，不得冒充正式训练结果。

正式 Smoke 必须等 G0 PASS 后另行执行。

------------------------------------------------------------------------

## 九、最终交付报告

完成后，向研究者提交一份完整报告。

### 1. 目录迁移

报告：

-   原路径；
-   新路径；
-   文件数量；
-   SHA256 核验结果；
-   权限；
-   是否存在迁移冲突。

### 2. 代码修改

逐文件列出：

-   修改内容；
-   修改原因；
-   新增测试；
-   测试结果。

### 3. 8K OOM

使用表格比较：

  模型     方案             输入长度   Peak allocated Forward   Backward   OOM
  -------- -------------- ---------- ---------------- --------- ---------- -----
  AR       原始技术基线                                                    
  AR       恢复方案                                                        
  iLLaDA   原始技术基线                                                    
  iLLaDA   恢复方案                                                        

如未恢复成功，明确说明最后失败的步骤和原因。

### 4. 门禁

分别报告：

-   G0；
-   G1；
-   Canvas；
-   Length；
-   LoRA；
-   Reload；
-   Smoke。

必须区分 PASS、HOLD 和 BLOCKED。

### 5. 后续建议

明确说明：

-   是否具备启动正式 Smoke 的条件；
-   是否具备 8K 正式训练的工程条件；
-   仍然缺少哪些人工审核；
-   下一步需要研究者做什么。

**本轮完成后停下来等待研究者审阅。**

不要自行 commit、push、rebase、filter-repo 或强制推送 GitHub。

------------------------------------------------------------------------

## 十、最终原则

本研究最重要的是实验正确性和可复现性。

目录管理应服务于项目开发，而不是让项目管理反过来阻碍实验。

工程优化可以改善显存效率，但不能改变研究对象、训练目标、输入证据和预注册实验条件。

允许修复实现、提高效率、减少无意义的显存开销。

不允许为了得到 PASS 而改变验收标准。

**优先把真实的 8K LoRA
训练跑通；如果现有硬件确实无法支持，就准确记录限制，而不是伪造成功。**

完成本轮任务后，保留完整记录，等待研究者决定是否进入下一阶段。
