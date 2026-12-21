# Cursor 修复指令｜DLM as Generative Memory v3.2

**执行范围：批次 A（E0/G0）+ 批次 B（E1/G1）**  
**依据文件：**
- `DLM_Generative_Memory_Research_Plan_v3.2.md`
- `CURSOR_TASK_DLM_Generative_Memory_v3.2.md`

**代码审计基线：** `moilxyyyyy/AM @ ef4ef7283c8c9a4b8938b2dd6cc4ecfec32e4996`  
**新复审运行目录：** `gmem_research/runs/v3_pilot42_reaudit/`

---

## 0. 你的角色与不可违反的边界

你现在不是在推进正式训练，而是在修复并复审 v3.2 已经明确指出的 E0/G0、E1/G1 问题。两份 v3.2 文档是唯一研究规格。不要重新设计研究问题，不要改变 V1/V3 定义、主模型、样本划分、提示、预算或门槛；发现文档之间或代码与文档之间存在无法消解的冲突时，先报告，不得自行选择一个方便的解释。

### 本次只允许做

1. 批次 A：E0 数据核算、三字段独立 oracle、审核数据治理、审核导入/回执、G0 重算。
2. 批次 B：E1 后端对齐、真实多孔探针、真实输入长度与位置恢复、LoRA 保存/重载、MultiWOZ 原始输出诊断、G1 重算。
3. 为上述内容新增或修复 CPU 测试、GPU 技术测试和必要的配置/文档。

### 明确禁止

- **不得执行批次 C、E2F 正式训练、E2V、E3、E4、E5、X1 或任何批次 C。**
- G0、G1 未分别由独立工件重算为 PASS 前，不得开始正式训练。
- G0 未 PASS 前，不得运行依赖人工审核标签的正式 Smoke；可以运行 CPU 测试和不依赖人审的技术探针。
- 不得把技术梯度自测、合成 EOS 序列前向、零样本 MultiWOZ 分数或测试夹具当作正式资格通过。
- 不得伪造、补齐、推断或自动签署任何人工审核标签。PENDING 不是 NO。
- 不得打开 validation reference/private_gold，不得用 validation 标签调参、挑样本或修复提示。
- 不得重划 split、重跑旧 216 组长度搜索、缩窗裁剪不利样本、换模型或将 Dream 2K 回退冒充 iLLaDA 8K 主线。
- 不得覆盖 `runs/v3_pilot42/` 的历史工件，不得把旧 G0/G1 状态继承到新 run。
- 不得自动 commit、push、force-push、改写 Git 历史、改变仓库 public/private 状态。
- 不得把原始对话、gold、审核 HTML/JSONL、逐行动作、source map 或模型逐行原始输出写入 Git、W&B、普通日志或仓库内报告。

如果某项操作需要用户尚未提供的目录权限、外部服务权限或人工审核，停在该依赖处，明确报告 `HOLD` 或 `BLOCKED`，不要绕过。

---

## 1. 第一步：只读预检，先保护现状

在 `gmem_research/` 根目录执行并记录：

```bash
git status --short
git branch --show-current
git rev-parse HEAD
git diff --stat
git diff --cached --stat
```

同时读取项目说明、当前 `configs/v3/base.yaml`、`configs/sources.yaml`、split lock 和已有测试入口。核实当前 HEAD 与 `ef4ef72` 的关系，记录相对基线的新增提交和工作区差异。

**若工作区存在无法归属的用户修改，先停止写操作并报告。** 不得 reset、checkout、clean、stash 或覆盖这些修改。若 `v3_pilot42_reaudit` 已存在：只有当 run lock、输入 SHA、配置 SHA 和协议均与本次完全一致时才可续跑；否则停止并报告，不能自行换目录或覆盖。

先检查本地依赖、数据、模型、GPU 是否存在。`fetch` 只能校验优先、缺失才下载；iLLaDA 必须锁定准确 revision 和远程代码 SHA。缺少 iLLaDA 或 GPU 时可以继续 CPU 工作，但主线 G1 不得 PASS。不要下载替代模型。

---

## 2. 批次 A：先解决审核数据出库问题，再重做 E0/G0

### A1. 将所有敏感审核/逐行产物迁出 Git 工作树

仓库 `moilxyyyyy/AM` 是 public。当前 `ef4ef72` 已跟踪以下原始审核队列：

- `gmem_research/runs/v3_pilot42/reviews/outbox/fit-pilot-60/`
- `gmem_research/runs/v3_pilot42/reviews/outbox/inner-dev/`

这些目录包含原始对话、参考三字段、动作和来源映射，不能继续留在仓库工作树或后续提交中。

1. 使用配置中的 `paths.private_reviews_root`，默认按 v3.2 任务书为仓库外目录：
   `/data/lxy/agent_memory/private_reviews/v3_pilot42_reaudit/`
2. 目录必须位于 Git worktree 之外，创建后设为 `chmod 700`。若该位置不可用或权限不足，停止并报告，不能退回写入 `runs/`。
3. 将旧队列先完整复制到 private root 的 `legacy/v3_pilot42/outbox/`，保留目录结构；生成逐文件 SHA256 清单；复制后逐文件校验大小和 SHA256。**校验全部一致后**才允许取消 Git 跟踪。
4. 对旧队列执行任务书要求的 index 清理：

   ```bash
   git rm --cached -r \
     runs/v3_pilot42/reviews/outbox/fit-pilot-60 \
     runs/v3_pilot42/reviews/outbox/inner-dev
   ```

   这一步只取消 Git index 跟踪，不得丢失工作副本；之后将工作副本移入 private root。不得删除 private root 里的备份。
5. 在 `gmem_research/.gitignore` 增加至少以下规则，并覆盖等价命名的审核包：

   ```gitignore
   runs/**/reviews/outbox/
   runs/**/reviews/inbox/
   runs/**/reviews/imported_raw/
   runs/**/multiwoz_rows/
   runs/**/raw_rows/
   ```

6. 扫描 `git ls-files` 和 `runs/v3_pilot42/` 下其他已跟踪逐行文件，特别检查：
   - `E1/multiwoz_ar.json`、`E1/multiwoz_illada.json`、`E1/multiwoz_dream.json`：含逐行 gold、生成文本/解析结果；原始副本迁至 private root，不再跟踪。
   - `E0/audit.json`：`label_null_review` 中有原始 item 文本，`validation_panel_groups` 有 group key；先做字节级备份，再从 Git index 取消跟踪该敏感旧报告，不能改写历史。
   - `E0/views.jsonl`、`E0/evidence_L.jsonl` 及其他逐行报告：检查是否包含 group_key、source map、逐行标签或可还原来源的信息；有则迁至 private root。仓库只保留聚合计数、脱敏哈希和 receipt。
7. 对仓库执行内容扫描，检查原始对话片段、gold、`visible_text`、`group_key`、review action、审核者提交和 MultiWOZ 逐行结果是否仍被跟踪。不要把匹配到的敏感文本打印到普通日志；只输出文件路径、命中类型、数量和哈希。
8. 验收：
   - `git ls-files` 不包含任何审核 outbox/inbox、原始逐行 MultiWOZ 输出、含原文/gold 的旧 E0 报告。
   - `git check-ignore -v` 对新 outbox/inbox 路径命中正确规则。
   - private root 的迁移副本与迁移前 SHA256 完全一致。
   - 不执行 `git filter-repo`、rebase、强制推送或改仓库可见性。历史泄露风险单独报告，等待用户批准后续历史治理。

### A2. 将 review export/import 改为 fail-closed 的仓库外工作流

当前 `src/gmem/experiment/review.py` 的 `export_batch()` 将 `queue.jsonl`、`queue.html`、manifest 写入 `run_dir/reviews/outbox/`；`import_batch()` 也从 `run_dir/reviews/inbox/` 读取。这与 v3.2 数据治理要求冲突，必须修复。

1. `private_reviews_root` 必须从 resolved config 显式传入 review 模块。导出/导入没有该配置、目录位于 Git worktree 内或权限不符合要求时，立即失败；**禁止 fallback 到 `run_dir/reviews/`**。
2. 新队列路径固定为：
   - 原始 outbox：`{private_reviews_root}/outbox/{batch_id}/`
   - 原始 inbox：`{private_reviews_root}/inbox/{batch_id}/`
   - 仓库内仅保存：`runs/v3_pilot42_reaudit/review_receipts/{batch_id}.json`
3. outbox 的 HTML/JSONL 可以包含审核所需的原始视图、旧项和参考项，但只能存在 private root。Git/W&B/仓库日志不得记录正文、逐行动作、原始 uid→group_key 映射或审核者提交内容。
4. import 必须校验：batch manifest 的内容 SHA256、完整 row_key 集合、重复/未知 row_key、字段类型、允许的 decision、reviewer 身份、round、support_paths、scope、dependency、submitted_at 和签名。签名规则遵照任务书第 11 节：`sha256([reviewer, submitted_at, content_sha256])`。不得把 agent/model 当 reviewer。
5. 对锁定的 double-review 子集，必须逐条确认两名不同 reviewer 的独立判断；不能只检查整个 batch 总共有两名 reviewer。两名 reviewer 不一致时必须进入第三人仲裁；仲裁未完成仍是 PENDING。不得只取同一 row_key 的第一条提交并忽略其他 reviewer。
6. `YES/NO/UNCLEAR/CONFLICT` 只按人工审核和仲裁结果入账。自动子串命中、自动 evidence localization、模型输出均不得升格为 YES。缺少第二人或仲裁时，整个对应批次保持 PENDING。
7. private root 保留原始批次与提交；仓库 receipt 只允许保存：batch_id、kind、split、row_count、decision_count 聚合、YES/NO/UNCLEAR/CONFLICT 聚合、double-review 完成数、仲裁待办数、content SHA256、receipt SHA256、状态和 `signed_by_agent=false`。不要保存逐行标签、原始 uid/group_key、reviewer 明文身份或正文。
8. `review export/import` CLI 必须读 `paths.private_reviews_root`，且 `run_dir` 只写脱敏 receipt。更新 CLI、配置 schema、测试和帮助信息。

### A3. 实现独立 V3 三字段差分 oracle，修复 E0 反向核对

当前 `src/gmem/experiment/e0_v3.py` 的 `EXPECTED` 仍混入六字段旧数值。禁止直接改常量后就宣布修复。必须先实现一个独立 oracle，并逐 uid 与正式实现核对。

**独立性要求：** 新增独立函数/模块（建议 `src/gmem/experiment/delta_oracle_v3.py`），不得 import 或调用：

- `gmem.state.schema_v3.canon_v3`
- `gmem.state.schema_v3.plan_and_new`
- `gmem.state.multiset.make_delta`
- 任何生产差分 helper

Oracle 直接读取原始只读 JSON 的 `value`、`label`、`time_scope` 三字段，独立实现以下 canonical 规则：

- `value`、`label`：strip、casefold、连续空白折叠为一个空格；
- `time_scope`：缺失/null/空白统一为 null，否则同样规范化；
- key 顺序为 `(normalized_label, normalized_value, normalized_time_scope)`；
- old 项按 key 建 FIFO 队列；按 gold 原始顺序逐项消耗；未被消耗的 old 索引为 drop，未匹配的 gold 项为 new；new 最终按 key 排序，同 key 保持原始 encounter order。

**逐行验收：** 对 dev 的 454 个 T2 uid，以及 fit/inner_dev 子集，比较 oracle 与 `plan_and_new()` 的 `drop`、`n`、new 内容和原序。任一 uid 不同都不能更新 EXPECTED，先查 null、重复项 FIFO、原始顺序、投影或适配错误。

**必须得到并记录的 V3 数字：**

| 指标 | dev 合计 | fit | inner_dev |
|---|---:|---:|---:|
| rows | 454 | 385 | 69 |
| `n=0/1/2/3/4/8` 频数 | `2/18/409/23/1/1` | `2/17/346/19/0/1` | `0/1/63/4/1/0` |
| added | 917 | 774 | 143 |
| retired | 379 | 323 | 56 |
| add_only | 168 | 141 | 27 |
| mixed | 284 | 242 | 42 |
| noop | 2 | 2 | 0 |
| n exactly 2 | 409 | 346 | 63 |
| n at least 2 | 434 | 366 | 68 |

必须通过以下守恒关系：

- 每组频数之和等于 rows：454、385、69；
- `sum(n * frequency[n]) == added`；
- `add_only + mixed + noop == rows`；
- fit 与 inner_dev 的逐项频数、added、retired、add_only、mixed、noop 相加后等于 dev；
- `fit_pair` 与 dev pair 均为同源 ID，T1 对话与 T2 `old_dialogue` 的 role/text/顺序完全一致；T1 gold 与 T2 old memory 的 V3 三字段多重集一致。

**EXPECTED 修正后：**

- `dev_n = {0:2,1:18,2:409,3:23,4:1,8:1}`（按现有 JSON key 字符串格式存储也可）；
- `fit_n = {0:2,1:17,2:346,3:19,4:0,8:1}`；
- `inner_dev_n = {0:0,1:1,2:63,3:4,4:1,8:0}`；
- dev `added=917, retired=379, add_only=168, mixed=284, noop=2`。

把独立 oracle 的逐行比对状态、聚合统计、输入 SHA256 和 oracle 代码 SHA256 写入 E0 审计工件。`reverse_mismatch=false` 只有在独立 oracle、正式实现、逐行核对和所有守恒检查全部通过时才允许。

**六字段数字隔离：** 历史六字段诊断仅单独保留：频数 `2/18/402/28/3/1`、added 926、retired 388。不得进入 V3 `EXPECTED`、reverse check、G0、prompt、target、state、训练或 scorer。保留诊断时必须保证它只存在于 `six_field_diagnostic` 的隔离字段。

**legacy fragment 兼容诊断修正：** 当前 `EXPECTED["legacy"]` 仍为旧值，按 V3 三字段差分新增项更新：

- dev：`n_all=666, union_only=26, still_missing=14, no_fragment=211`；
- fit：`n_all=565, union_only=23, still_missing=11, no_fragment=175`。

此诊断只检查非空 `evidence.text` / `evidence.turns[].text` 的简单文本定位，不是 S=YES，不作为 G0 放行条件。报告文字不得将 `union_only` 解释为“需要旧对话”的确定比例，也不得将 `still_missing` 解释为必要证据缺失率。

### A4. E0 报告脱敏与 G0 真实重算

1. `E0/audit.json` 不得包含 `label_null_review` 的原始 item 文本、可还原 source map 或明文 group_key。将详细行级信息写入 private root；仓库内只保留计数、脱敏哈希和 receipt。
2. `validation_panel_groups` 不得写明文 group_key；仓库报告只保留按既定规则生成的脱敏哈希。不得改变 panel 选取规则或读取 validation reference。
3. `views.jsonl`、`evidence_L.jsonl` 及 I/F/S 所需的其他逐行审计记录，如需用于逐行复核，原始版本写入 private root；仓库只保存聚合计数和逐文件 SHA256。不得把逐行 S/L 自动定位标签当作已认证人审结果。
4. `review_status` 与 `certified` 必须由 private review import 的已验证逐行提交、双评/仲裁记录计算，不得在 audit 中硬编码为 COMPLETE 或填入猜测的 YES 数量。逐行审核记录保存在 private root；仓库内 receipt 只保留脱敏聚合和 SHA256。
5. G0 必须按**独立来源组**计数，不按动作记录数计数。只有 `I=1, S=YES, F=1` 且必要的双评/仲裁完整的独立来源组可计入相应阈值：
   - fit T2-N ≥120，其中多项 ≥60；
   - fit D ≥80；
   - 同源且 N/H 均充分的配对组 ≥40；
   - inner_dev T2-N 多项 ≥20。
6. fit 目标不可表示率分母固定为每任务全部 385 个目标，不得用 I=1 子集作分母；门槛每任务 ≤10%。当前基线 T1=21/385（5.45%）、T2=1/385（0.26%），复审须重算确认。
7. G0 还必须检查 split lock、输入 SHA、无泄漏、回放、schema drift、V3 oracle、prompt hash、I 完整性和所有指定审核批次的双评/仲裁状态。
8. 修复 `src/gmem/report/decision_v3.py::decide_g0()`：不能只相信 `audit.json` 或 receipt 中预先写好的 status/计数。它必须从配置指定的 private root 读取并验证逐行审计/人工审核结果，重新计算唯一来源组认证数；同时验证 E0 审计清单 SHA、oracle 结果、输入 SHA、private review receipt SHA 与聚合结果。仓库内只输出脱敏计数和哈希，不输出 private root 路径或逐行标签。缺失、过期、哈希不匹配或 PENDING 一律 HOLD/BLOCKED。`artifacts` 只列仓库内脱敏报告与 `review_receipts/`，不能列 private outbox/inbox 路径。`resume_command` 必须指向 `v3_pilot42_reaudit`，不得再指向旧 `v3_pilot42`。
9. 统计修复完成后，G0 仍应因人工审核未完成而保持 HOLD；不得把“reverse check 修复”表述成 G0 通过。

---

## 3. 批次 B：修复 E1/G1 技术探针

### B1. 独立上游对齐 oracle

当前 `scripts/v3_e1_probe.py::alignment_check()` 只比较 `Backend.aligned_logits()` 和 `Backend.manual_aligned()`；后者在 `src/gmem/models/adapters.py` 内部复用相同 raw forward 和同类移位逻辑，不是独立 oracle。

1. 新增独立对齐 oracle。对每个主模型 AR/Qwen、iLLaDA 固定并记录：模型 revision、tokenizer revision、上游源码 SHA、调用入口、输入 SHA。逐样本 token IDs、原始 logits 对照和位置 trace 如需留存，放在 private root；仓库内只保存聚合结果、SHA256 和不含原文的技术摘要。
2. 独立参考路径必须直接调用锁定的上游模型 forward/上游生成实现，不得调用项目 `aligned_logits()`、`manual_aligned()` 或包装它们的 helper。
3. 对同一真实输入，分别保留上游原始 forward logits、独立参考对齐 logits、项目 `aligned_logits()`。至少 8 个不同正文位置逐位置 allclose，float32 比较，`atol=1e-5, rtol=1e-5`。
4. 位置约定固定：AR 使用 `logits[i-1]` 预测 token `i`；iLLaDA 使用 `logits[i]` 预测位置 `i`。不得对 iLLaDA 额外 shift，也不得对 AR 重复 shift。Dream 只作为 2K 技术参照，不影响主模型对齐门槛。
5. 增加 one-hot 位置哨兵测试：人工构造每个位置有唯一峰值 token 的 logits，验证目标位置 `p` 只映射到规定的 `p` 或 `p-1`。哨兵测试与真实模型 oracle 两者都必须通过。
6. 记录所有位置、max_abs、误差位置、模型/代码 SHA 和 `ok`。任何一项不通过，G1 HOLD。

### B2. 真实不连续孔、联合/串行与右侧可见文本扰动

当前 `canvas_check()` 只用合成提示和 4-token 槽；所谓右上下文测试把最后一个 MASK 改成 EOS，不能作为右侧普通可见文本的证据。

1. 从 fit 的真实可见输入中，按 `sha256("probe-fit|" + group_key)` 排序选 8 个不同来源组，覆盖短、中、长样本。不得用 validation 或测试夹具替代真实样本。
2. 每个真实样本构造 1、2、3、6 个不连续槽；使用真实 v3 prompt、真实 chat template、真实 O/H/N/D、固定计划和 `W=96` 槽宽。测试 8K 主线时使用真实模型请求长度；Dream 只测试 ≤2K。
3. 每个 trace 必须记录：active_slots、remaining、committed_positions、commit_slot_counts、有效内容位置、EOS 位置、forward 次数、GPU 时间。不能只记录最终输出。
4. 硬断言：
   - 所有非槽固定 token、prompt、计划和标题逐 token 不变；
   - 所有槽位置在初始化时均为 MASK；
   - D-Serial 未轮到的未来槽始终保持 MASK；
   - 每个槽最终无遗留 MASK；
   - n=1 时 Joint 与 Serial 输出逐 token 完全一致；
   - 槽位置不重叠，标题与槽映射准确；
   - 不发生二次 shift。
5. 右上下文敏感性：在左侧目标孔右边选一个**普通、非特殊、非 MASK、非 EOS、非 PAD 的可见文本 token**，用另一个普通 token 等长替换；其余 token、MASK 数量、序列长度、位置和计划全部不变。在任何提交前比较目标左孔 logits。禁止改 MASK、EOS、PAD 或位置 ID 充当扰动。
6. 对双向 DLM（iLLaDA/Dream）报告 `right_context_max_abs` 和是否超过 `1e-5`；AR 因因果结构不要求受未来 token 影响，单独报告其预期行为，不把“无右文影响”当作 AR 失败。logits 改变只证明上下文路径可达，不等同事实恢复正确或任务收益。
7. 记录同一步至少两个槽各提交一个真实内容 token 的步数比例、样本比例和各槽提交分布。**不要强制每个样本必须发生跨槽提交**；它是联合机制证据，不是可伪造的 PASS 标志。

### B3. 真实输入长度、8K 负载与首/中/尾位置恢复

当前 `length_check()` 用 EOS 填满序列，不能证明真实长文本输入可运行或被利用。

1. 从真实 fit 样本选取最接近 1K、2K、4K、8K 的请求；长度必须按完整 chat template、真实 O/H/N/D、固定计划、槽标题、画布和特殊 token 实际编码。不得用 EOS/PAD 填充，不得重复同一文本凑长度。
2. 若真实数据没有接近 8K 的自然样本，报告实际最长样本和 token 数；可以另做 synthetic-stress，但必须明确标为 `synthetic-stress`，不能作为真实长上下文能力证据。
3. 记录输入 SHA、真实 token 数、各段长度、模型、tokenizer、forward/backward 次数、两槽推理、梯度累积、CUDA peak allocated/reserved、耗时、OOM 与恢复条件。
4. 使用真实可见证据位于开头/中部/末尾的样本，记录目标事实能否恢复。需要 gold/人工标签的恢复测试只能使用 G0 完成审核的 fit 样本；G0 前可以做不带标签的纯技术长度/位置 trace。
5. 不把“8K 前向成功”写成“模型理解 8K”。报告输入长度与证据位置分层结果。禁止静默截断、tokenizer truncation 或将 overflow 改名为完整输入。
6. 主模型 AR/iLLaDA 的真实请求必须满足 8K 预算。Dream 只做 2K 对照，不要求 4K/8K，也不得用 Dream 取代 iLLaDA 主线。

### B4. LoRA 注入、真实任务损失与保存/重载一致性

当前 `lora_check()` 用 `mean(logits**2)`，只保存 adapter、不销毁并重载；只能算技术梯度自测，不能通过 G1。

1. 冻结基座；按 v3.2 精确配置注入七类线性投影：`q_proj,k_proj,v_proj,o_proj,gate_proj,up_proj,down_proj`，r=16、alpha=32、dropout=0.05、bias=none、use_rslora=false、modules_to_save 为空。基座 BF16、LoRA 参数 FP32。不得解冻 embedding 或 lm_head。
2. 记录每个目标模块的实际命中名称、参数量、可训练参数量、占比、missing targets、unexpected targets；命中必须来自真实模型线性模块，不能用字符串子串误判。
3. G0 前允许合成 loss 梯度测试，但结果必须标记 `technical_only`，不得用于 G1 PASS。
4. 只有 G0 PASS 后，使用按 `sha256("smoke|"+group_key)` 选择的已审核 fit 样本，按 D、N、H、单项、多项覆盖并去重补足 16 个来源组。不得使用 fixture、自动定位 YES 或未审核样本冒充 Smoke。
5. 对 AR 和 iLLaDA 分别执行真实 v3.2 PLAN/FILL 任务损失；V1 与 V3 adapter 必须分别初始化、训练、保存、销毁和重载，不能共享 adapter 或混训。每个正式 Smoke 最多 80 个 optimizer steps，每 20 步记录同一固定样本的 PLAN/FILL loss 和真实生成。
6. 更新后检查所有预期 LoRA 参数梯度有限且非零、loss 有限、logits 有变化。保存 adapter 后销毁模型对象；从原始锁定基座新建模型并加载 adapter，在同一 eval 输入上比较 logits 和 greedy token。记录 `max_abs`、token mismatch、missing/unexpected keys、adapter SHA、base SHA。只检查文件存在不合格。
7. 对每个模型/Schema，PLAN 与 FILL 各自必须满足“loss 下降至少 20%”或“最终 loss ≤0.10”；且至少生成一个非空合法 FILL 和一个合法 PLAN。缺任一条件，G1 HOLD。不能通过增加步数、换样本或只保留成功一侧来补救。
8. Smoke 完成后丢弃临时 adapter、优化器、缓存并重置 RNG；正式 E2F adapter 不得在本次修复阶段训练。

### B5. 修复 MultiWOZ 原始输出留存与前缀隔离

当前 `scripts/v3_multiwoz_probe.py::parse_slot()` 在 `no_eos` 时只返回 `value=null`，丢弃了 EOS 前文本；当前逐行文件还保存 gold 和逐槽输出，不能继续写入 Git。

1. 修复 parser，使每个 slot 无论是否出现 EOS 都保留：
   - `raw_token_ids`；
   - 完整解码文本；
   - `eos_present`、首 EOS 位置；
   - EOS 前文本；
   - EOS 后残余 token/text；
   - JSON parse 状态、类型检查状态、规范化值、gold match。
2. 没有 EOS 时仍解码并保存全部 token 的文本；状态必须标为 `no_eos`，即使 EOS 前文本恰好能 parse 成 JSON，也不能自动补 EOS 或改判为合法。不得自动修复、截断后补 EOS、重试改写或让另一模型改写。
3. `generate_ar()` 与 DLM 的 joint/serial 都要保留原始生成序列；不能只保存 `value` 和 `reason`。EOS 后残余必须与 EOS 前内容分开记录。
4. **修正输入前缀泄漏。** 当前 `transcript_prefix()` 会把目标 turn 的 `system_transcript` 放进 prompt。目标是“截至该轮用户 transcript”，因此必须排除目标 turn 的 system response 和所有未来 system response。先核对固定 MultiWOZ `create_data.py` 的真实字段时间顺序；保留所有严格早于目标用户 utterance 的历史上下文，并只加入目标 turn 的 user transcript。不要将目标 turn 的 system response 当作输入。增加反例测试，确认删除/更换当前 turn 的 system_transcript 和未来轮次内容不会改变模型输入哈希。
5. 输入只包含上轮状态、合法历史前缀、当前用户 transcript 和已知变化键；不得包含当前 belief_state/gold 值、未来 system transcript、未来 turn 或任何参考答案。
6. 维持 v3.2 的固定样本选择：train 32 个对话仅作技术调试；valid 的 `ge3/eq2/eq1` 各最多 64 个不同对话。不得因结果差而换样本。
7. 原始逐行 MultiWOZ 输出（包含 gold、token IDs、生成文本）只写 private root。仓库内仅保存聚合摘要、错误原因计数、SHA256 和模型/提示版本。
8. 保留 `ef4ef72` 原始诊断作为历史基线：
   - Qwen AR：`json=362, type=6, no_eos=3, valid=36`；
   - iLLaDA Joint：`no_eos=324, json=31, type=52`；Serial：`no_eos=309, json=44, type=54`；
   - Dream Joint：`no_eos=211, json=195, type=1`；Serial：`no_eos=215, json=191, type=1`。

   新 parser 的任务是保留诊断证据，不是保证这些计数不变或自动提高分数。MultiWOZ 是零样本格式/接口诊断，不是官方 JGA；不能仅凭这些零样本分数淘汰主模型，也不设置“准确率必须达到 X”的 G1 门槛。

### B6. G1 必须从原始 trace 和 Smoke 工件重算

当前 `src/gmem/report/decision_v3.py::decide_g1()` 只检查 `E1/summary.json` 中的 `primary_status`、`smoke_status` 字符串，违反 v3.2 的门禁要求。

1. 改为读取并验证以下独立工件及 SHA256：AR/iLLaDA 的独立对齐报告、one-hot sentinel、真实 canvas trace、真实长度/位置 trace、LoRA 注入报告、adapter 保存/重载比较、正式 Smoke 逐步记录和真实生成结果。含真实 token IDs、原文、gold 或逐样本生成文本的底层 trace 放 private root；decision handler 从 private root 验证并重算，仓库只保留脱敏聚合和哈希。
2. `summary.json` 只能作为展示摘要，不能作为 PASS 依据。即使其中写着 `PASS`，只要底层工件缺失、哈希不一致、trace 不完整或模型/输入 revision 不符，G1 必须 HOLD/BLOCKED。
3. 主门禁只要求 AR 与 iLLaDA。Dream 独立失败不应推翻已通过的主模型，但 Dream 只能报告为 2K 技术参照。
4. MultiWOZ 仅检查输入隔离、原始输出留存和解析诊断完整性，不以零样本 key accuracy 作为 G1 放行阈值。
5. G1 必须同时满足 B1–B4 的主模型硬断言和 G0 之后的正式 Smoke。任何一项未执行都不能标 PASS。
6. G1 `artifacts` 只列仓库内脱敏报告与 SHA manifest；不得列 private root 路径或原始逐行输出。`resume_command` 指向 `v3_pilot42_reaudit`。
7. 任何缺少 iLLaDA 权重、上游代码、GPU、真实审核样本或权限的问题，必须标为 BLOCKED/HOLD，不能用 Dream、fixture、旧 pilot 报告或技术梯度自测替代。

---

## 4. 测试要求（必须新增或修复）

所有 CPU 测试不得依赖外网、GPU、私有权重；真实 GPU/上游测试用 `pytest.mark.gpu` 或 `pytest.mark.external` 单列。合成夹具只能放 `tests/fixtures/`，并标记 `provenance=fixture`。

至少完成以下测试：

1. `test_v3_delta_reconciliation.py`
   - oracle 不 import/call 正式 canonical/delta 函数；
   - 逐 uid drop/new 完全一致；
   - dev/fit/inner_dev 的频数、added、retired、add_only、mixed、noop 和计数守恒准确；
   - `n=8` 频数为 1；若摘要/测试把它写成 8 必须失败；
   - 六字段历史诊断与 V3 G0 统计完全隔离；
   - legacy fragment 诊断 dev/fit 数字正确且不参与 G0。
2. `test_v3_repo_hygiene.py`
   - private root 在 Git worktree 外且权限正确；
   - outbox/inbox/raw MultiWOZ 行级文件被 ignore；
   - `git ls-files` 不包含原始审核队列、gold、逐行 raw output；
   - 迁移前后 SHA256 一致；
   - 仓库内报告不含明文 group_key、原始 item、逐行 reviewer decision 或 source map。
3. `test_v3_review.py`
   - 缺少 private root 时 fail closed；
   - 内容哈希/row_key/签名/枚举/引用范围错误时拒绝导入；
   - 重复提交、缺项、第二人缺失、同一 reviewer 冒充双评、意见冲突和第三人仲裁均有反例；
   - 自动定位命中不能变成 YES；PENDING 不能变成 NO。
4. `test_v3_probe.py`
   - 对齐只使用锁定上游 oracle；one-hot sentinel 覆盖 AR 与 iLLaDA 的不同位置规则；
   - 右上下文扰动只改普通可见 token，不改 MASK/EOS/PAD；
   - 真实长度测试禁止 EOS/PAD 填充；
   - adapter save/reload 后 logits 与 greedy token 一致；
   - `no_eos` 仍保留 raw token IDs 与完整解码文本。
5. `test_v3_multiwoz_prefix.py`
   - 当前 turn 的 system response 与未来轮次不进入 prompt；
   - 目标 turn user transcript 进入 prompt；
   - 更换未来内容不改变 prompt hash；
   - 不读 gold/当前 belief state。
6. `test_v3_run.py` / `test_v3_decision.py`
   - 只改 summary 的 PASS 字符串不能让 G0/G1 PASS；
   - 缺少或哈希不匹配的逐行工件必须 HOLD/BLOCKED；
   - 未完成 review receipt/仲裁必须 HOLD；
   - 旧 `v3_pilot42` 的 gate 文件不得被新 run 复用；
   - G0 未 PASS 时 Smoke handler 拒绝运行；G0/G1 未 PASS 时 train/E2F handler 拒绝运行。

同时运行现有 v3 CPU 测试，保证无新增失败；GPU 测试若因环境/模型缺失未执行，必须明确列为未验收，不能用 skip 数字冒充通过。

---

## 5. 执行顺序与允许运行的命令

在完成对应 handler 和测试后，按阶段执行。不要把整段命令无条件串起来。

### 5.1 预检与 CPU 测试

```bash
cd /data/lxy/agent_memory/gmem_research

git status --short
git branch --show-current
git rev-parse HEAD
python -m pip install -e '.[test]'
python -m pytest -q -m 'not gpu and not external'
```

### 5.2 新 run 的 E0 与审核导出

```bash
gmem_v3() { python -m gmem "$@" --config configs/v3/base.yaml --run v3_pilot42_reaudit; }

gmem_v3 doctor
# 只在来源缺失时 fetch；先校验本地快照和 SHA
gmem_v3 fetch --datasets alps,multiwoz,illada

gmem_v3 audit --stage E0 --split dev
gmem_v3 review --kind evidence --split dev --action export
```

导出必须写到 private root；检查仓库 run_dir 只出现脱敏 receipt。fit 按 v3.2 的 60 组先导、每批 60 组继续，直到满足预注册审核目标或用尽 fit；inner_dev 按规定审核。动作记录数不能当来源组数。Cursor 不负责替研究者完成人审。

### 5.3 E1 非 Smoke 技术探针

```bash
gmem_v3 probe --stage E1 --models ar,illada,dream
python -m pytest -q -m gpu -k "not smoke"
```

此阶段允许与人工审核并行。Dream 单独失败不使 AR/iLLaDA 主模型自动失败。缺 iLLaDA/GPU 时记录 BLOCKED。

### 5.4 人工审核导入与 G0 判定

收到真实人工审核提交后：

```bash
gmem_v3 review --kind evidence --split dev --action import
gmem_v3 review --kind evidence --split dev --action export
gmem_v3 decide --gate G0
```

若仍有待审核、双评或仲裁，G0 必须 HOLD；不得继续 Smoke。

### 5.5 只有 G0 已核验 PASS 后才能执行正式 Smoke

```bash
gmem_v3 smoke --models ar,illada
python -m pytest -q -m gpu -k smoke
gmem_v3 decide --gate G1
```

**本任务到 G1 判定即停止。** 即使 G0、G1 都 PASS，也只报告“已具备进入下一阶段的资格”；不要执行任何 `train`、E2F、E2V 或批次 C 命令，等待研究者另行指示。

---

## 6. 交付物与最终回复格式

所有新运行工件写入 `runs/v3_pilot42_reaudit/`，只包含脱敏数据、聚合计数、SHA256、receipt、配置和技术 trace 摘要。原文、gold、逐行 review、逐行 MultiWOZ 输出和 source map 全部留在 private root。

必须交付：

1. **代码差异清单**：逐文件说明改了什么，尤其 `e0_v3.py`、独立 delta oracle、`review.py`、CLI/config、`.gitignore`、`adapters.py`、E1 probe、MultiWOZ probe、`decision_v3.py` 和测试。
2. **隐私迁移证明**：迁移前后 SHA256、Git index 清理结果、ignore 验证、仓库敏感内容扫描摘要；不得打印敏感正文。
3. **E0 报告**：V3 dev/fit/inner_dev 独立 oracle 数字、逐 uid mismatch 数、守恒检查、legacy fragment 诊断、六字段隔离诊断、输入与 oracle SHA。
4. **审核状态**：已导出批次、已导入批次、双评完成数、仲裁待办数、真实认证来源组数；不得将动作记录数冒充来源组数。
5. **E1 报告**：AR/iLLaDA 独立对齐、one-hot sentinel、1/2/3/6 槽真实 trace、右侧普通文本扰动、真实长度与首中尾恢复、LoRA 注入/save-reload、MultiWOZ 原始输出留存和输入隔离测试。
6. **G0/G1 判定**：每个门的 `status`、`reason_code`、分子/分母、缺项、输入 SHA、artifact SHA 和下一条恢复命令。必须从独立工件重算，不得抄写 summary 状态。
7. **测试记录**：执行过的精确命令、通过/失败/跳过数量、跳过原因、GPU/外部测试是否真实运行。
8. **首个真实阻塞点**：若人审、iLLaDA、GPU、权限或 oracle 不满足，明确指出；不要继续推进后续阶段。

最终回复只陈述真实完成的工作、实际运行命令、可复核数字、未验收项和首个阻塞点。不要写“全部通过”，除非 G0/G1 的每项硬条件均有独立证据。不要 commit/push。

**最终停止条件：** 完成 A/B 修复、运行可执行的 CPU/技术 GPU 测试、产出 G0/G1 的真实状态后停止。不得继续批次 C。
