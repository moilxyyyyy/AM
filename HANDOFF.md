# HANDOFF｜DLM as Generative Memory

写给完全没有上下文的新会话。先读本文件，再读根目录现行协议。不要把 `gmem_research/document/` 里带 `_bak` 的文件当成现行设计。

日期：2026-12-24  
工作区：`/data/lxy/agent_memory`  
Git 根：同一目录  
当前分支：`h-explore-s-assumed-v1`  
HEAD：`b4990058e45823ec9cbd74980de8e05dccef513a`  
GitHub：`git@github.com:moilxyyyyy/AM.git`（remote 名 `github`）  
Gitee：`git@gitee.com:ur-lab/Agent-Memory.git`（remote 名 `origin`）  
回复语言：简体中文。

相关分支：

| 分支 | 作用 |
|---|---|
| `h-explore-s-assumed-v1` | 当前工作分支。H-only 探索轨道。 |
| `ai-review-ensemble-v1` | G0 AI 审核入账停在 `fit-pilot-60-D` 导入完成。 |
| `main` | 更早基线，不是当前执行分支。 |

## 1. 我们在做什么

研究项目是 **DLM as Generative Memory**：比较自回归模型与扩散语言模型，在同样且足以判断的输入下，谁能更好地写出一组新记忆事实并正确更新状态。

现在有两条并行轨道，工件必须隔离：

| 轨道 | 目的 | 当前状态 |
|---|---|---|
| 正式 v3.2 | G0 evidence S 审核、G1、正式训练与正式评估 | 六批 G0 审核均已 IMPORTED；`G0.json` 仍是旧 HOLD 快照，尚未重跑 decide |
| H-only 探索 | 在 S 未审核时，用 fit T2-H 做一次有限探索训练，并在 inner_dev T2-H 上做开发集诊断 | EXP0/EXP1/四臂 SFT 已完成；EXP2 已完成严格字符串评分，语义审核仍 PENDING |

正式总设计仍是：

- `DLM_Generative_Memory_Research_Plan_v3.2.md`
- `CURSOR_TASK_DLM_Generative_Memory_v3.2.md`

探索轨道现行协议：

- `DLM_Generative_Memory_H_Exploratory_Track_v1.1.md`
- 历史基线：`DLM_Generative_Memory_H_Exploratory_Track_v1.0.md`，保持不变

探索轨道标识：

- 训练：`gmem-3.0-h-explore-s-assumed-v1`
- 评估：`gmem-3.0-h-explore-eval-v1`
- Banner：`EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS`

`S_assumed=YES_EXPLORATORY_ONLY` 不是已审核的 `S=YES`，也不是 `S_cert=YES`。探索轨道完成不代表 G0 或 G1 通过。

## 2. 正式 G0 / G1 现状

审核 run 仍是 `gmem_research/runs/v3_pilot42_reaudit_grok01`。  
审核工件目录：`experiment_artifacts/v3_pilot42_reaudit_grok01/`。

六批 evidence S 审核都已正式 IMPORTED。这是 AI 联合审核，不是人工审核，Cursor 不得代签。`human_signed=false`。

| 批次 | 协议 | Round 1 主审 | Round 1 双评 | Round 2 仲裁 | 状态 | 最终 YES/NO/UNCLEAR/CONFLICT |
|---|---|---|---|---|---|---|
| `inner-dev-H` | `gmem-ai-gemini-grok-chatgpt-v2` | Gemini 266 | Grok 39 | ChatGPT 39 | IMPORTED | 199 / 25 / 15 / 27 |
| `inner-dev-D` | `gmem-ai-gemini-grok-chatgpt-v2` | Gemini 156 | Grok 19 | ChatGPT 19 | IMPORTED | 86 / 37 / 33 / 0 |
| `inner-dev-N` | `gmem-ai-grok-gemini-chatgpt-v3` | Grok 321 | Gemini 55 | ChatGPT 55 | IMPORTED | 215 / 27 / 45 / 34 |
| `fit-pilot-60-N` | v3 | Grok 296 | Gemini 60 | ChatGPT 60 | IMPORTED | 219 / 10 / 35 / 32 |
| `fit-pilot-60-H` | v3 | Grok 236 | Gemini 40 | ChatGPT 40 | IMPORTED | 172 / 8 / 28 / 28 |
| `fit-pilot-60-D` | v3 | Grok 139 | Gemini 23 | ChatGPT 23 | IMPORTED | 88 / 0 / 50 / 1 |

H / D 的 inner-dev 批次已按 v2 入账，不得重导、不得改角色、不得按 v3 重做。其余四批按 v3 入账。v2 与 v3 的 κ 必须分开报告。

当前 receipt SHA256：

| 对象 | SHA256 |
|---|---|
| `inner-dev-H` | `33b96d66f6fe8ad74b71fcb8a323f11aa4e34e68174931b6a9d0a9ceedf7cfc7` |
| `inner-dev-D` | `1293f27a84e81a3f13c16cfb70bb10f23fb463614b84ffb26b10082aee06c3d7` |
| `inner-dev-N` | `49cf727371bc6437b655823e3528e3304870b529cff5dd69c672a92061fe0414` |
| `fit-pilot-60-N` | `c39f2696827e073ea00a375f7a5f9fed981f5ef5ff732b8b0088b790001059db` |
| `fit-pilot-60-H` | `7104ebb32d4568fd2b63d7ce08a445f63e75c08cc4e42853985698e03d4779a8` |
| `fit-pilot-60-D` | `140a00a1285714c5a890f7c4fd70e5c24fdaf4bacaf11ffded572cfcfb126506` |
| `decisions/G0.json` | `04f72bc448e697ce056cd4fcbdfb0b94cab51e8eb7154aa5cb932911d5782e9f` |

`G0.json` 仍是旧快照：

- `status=HOLD`
- `reason_code=pending:S,T2_N,T2_N_multi,D,NH_pair,inner_T2_N_multi`
- `measured.review_complete=false`
- `measured.certified` 全 0
- `measured.review_protocol` 仍写 v2
- 文件内记录的 receipt SHA 已与当前六份 receipt 全部不一致

因此：**审核导入已经完成，但 G0 判定还没有按新 receipt 重跑。** 在用户明确授权 `decide --gate G0` 之前，不要为了刷新状态去改 `G0.json`，也不要根据旧快照把 G0 写成已经重新判定。PENDING、UNCLEAR、CONFLICT 都不是 NO。

`v3_pilot42_reaudit_grok01` 没有单独的 G1 判定文件。历史 run 里的 G1 仍是 HOLD。正式 Smoke 之后的训练，以及批次 C、E2F、E2V、E3、E4、E5、X1，仍须等正式 G0 与 G1 都 PASS，并且用户明确授权。

label-null、validation 语义审核、E4 QA 仍 PENDING。

## 3. H-only 探索轨道现状

执行依据：`DLM_Generative_Memory_H_Exploratory_Track_v1.1.md`。  
Run：`gmem_research/runs/v3_h_exploratory_01`。  
含原文的预测：`experiment_artifacts/v3_h_exploratory_01/`。  
进度快照：`DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md`。

| 阶段 | 状态 | 说明 |
|---|---|---|
| EXP0 数据与隔离检查 | PASS | fit T2-H，`H_common=309/385` |
| EXP1 技术检查 | PASS | AR 与 iLLaDA 均通过；不是正式 G1 |
| 四臂探索性 SFT | PASS | seed=42，epoch=3，每臂 174 次更新 |
| SFT metadata 修订 | 完成 | 只补 banner，权重 tensor 未改 |
| 并行训练偏差归档 | 完成 | 保留权重，不重训 |
| 协议 v1.1 | 已建立 | 只修订后续训练的双 GPU 调度 |
| EXP2 inner_dev T2-H 评估 | COMPLETE | 方法已跑完并完成严格字符串评分；不是质量门禁 PASS |
| S=128 AD FILL 旁路诊断 | 完成 | 不改 EXP2 锁定 S |
| 语义审核 | PENDING | 专用 schema/importer 未实现 |

训练条件：fit / T2 / H，`I=1 ∧ F=1`，`S_cert=NOT_REVIEWED`，`S_assumed=YES_EXPLORATORY_ONLY`。每臂 926 条派生训练行。validation gold 未打开。

四个 adapter：

| 臂 | 模型 | Schema | epoch 0/1/2 mean loss |
|---|---|---|---|
| AR-V1 | Qwen2.5-7B-Instruct | V1 value | 1.074 / 0.646 / 0.527 |
| DLM-V1 | iLLaDA-8B-Instruct | V1 value | 4.127 / 2.982 / 2.851 |
| AR-V3 | Qwen2.5-7B-Instruct | V3 value/label/time_scope | 0.913 / 0.582 / 0.484 |
| DLM-V3 | iLLaDA-8B-Instruct | V3 value/label/time_scope | 4.119 / 3.079 / 2.968 |

SwanLab 项目：[https://swanlab.cn/@moilxyyyyy/AM](https://swanlab.cn/@moilxyyyyy/AM)

历史训练按用户授权做了双 GPU 并行：GPU 0 跑 AR，GPU 1 跑 iLLaDA。这与当时 v1.0 第 8.1 节“依次训练”有偏差，已归档到 `gmem_research/runs/v3_h_exploratory_01/audit/parallel_training_protocol_deviation.md`。处理方案是保留现有权重，不重训。v1.1 允许后续训练按同样方式分卡，但不追溯认定这次历史运行已经符合 v1.1。

评估 split：inner_dev / T2 / H，69 行，与 fit 来源组隔离。

| 人口 | 行数 |
|---|---|
| ALL-H | 69 |
| INTACT-H（`I_common=1`） | 57 |
| `I_common=0` skip | 12 |
| REVIEWED-YES-v2 | 18 |
| PRIMARY-EXP-H | 18 |

PRIMARY-EXP-H 独立来源组少于 30。即使评估完成，也只做描述性比较，不作推断性显著结论。inner_dev 评估使用历史 v2 ledger，不升级为 v3 `S_cert`。

## 4. EXP2 当前进度

评估锁：

- `evaluation/locks/h_exploratory_eval_v1.json`
- `evaluation/locks/dual_gpu_eval_schedule.json`
- `evaluation/locks/decode_steps.json`
- `evaluation/locks/nonprivileged_seal.json`

双 GPU 评估调度：GPU 0 跑 AR，GPU 1 跑 iLLaDA。这是用户授权的墙钟加速，不改变样本、adapter、seed 或评分规则。

已完成：

1. 评估预检与 manifest 冻结
2. AR FULL/PLAN：`AF`、`P-A`
3. DLM 步数候选：V3 `AD_S16/32/64`
4. 开发集步数锁定：`S=64`
5. 按锁定 S 重跑 DLM `DF` / `P-D`
6. 锁定 S 后的 `AA/AD/DA/DD`
7. 非特权输出封存：`predictions_raw.jsonl` 共 1311 行，SHA256 `b940907db93225decda314923e21ff4e162ca3708702acc46f5f4ed0fa8afa0d`

`PRIMARY-EXP-H` 上 V3 `AD` 的平均 ΔF1：

| 候选 S | 平均 ΔF1 | GPU 秒 |
|---|---|---|
| 16 | 0.0 | 138.55 |
| 32 | 0.0 | 276.26 |
| 64 | 0.0463 | 553.01 |

锁定规则：最高 ΔF1；差距 ≤0.01 时取更低 GPU 秒，再取更低 S。因此锁定 `S=64`。

EXP2 已完成：

- 特权方法 `OA/ODJ/ODS` 已跑完
- 统一评分已完成
- 报告：`evaluation/exploratory_evaluation_report.md`
- `APPEND`：无注册的忠实 H 对话抽取器，状态为 BLOCKED，不从 gold 编造
- 语义审核仍为 PENDING

`EXP2=COMPLETE` 只表示评估锁、隔离、方法执行、封存和评分核对完成。它不是 G2/G3，也不代表研究假设成立。PRIMARY-EXP-H 只有 18 个来源组，只可作描述性比较。不得据此声称 DLM 优于或劣于 AR。

旁路诊断：

- S=128 AD FILL：可跑 57 条中合法 4 条，低于 S=64 的 9 条。不改锁定 S。见 `gmem_research/runs/v3_h_exploratory_01/audit/s128_ad_fill_side_diagnostic_20261224/`
- n=1 Joint/Serial 探针：见 `gmem_research/runs/v3_h_exploratory_01/audit/n1_joint_serial_probe_20261224/probe.json`

权重保留在本机 run 目录，不进入 Git。

## 5. 已经完成、但仍需知道的审核历史

正式 G0 审核链已经走完，下面这些事实仍然有效：

1. 最早协议是 Gemini + DeepSeek + ChatGPT v1。DeepSeek 网页版读不完最大队列，已废弃。
2. 随后改为 Gemini 主审 + Grok 20% 双评 + ChatGPT 仲裁，协议 v2。`inner-dev-H`、`inner-dev-D` 按 v2 导入。
3. `inner-dev-N` 的 Gemini v2 主审中断后，用户选择方案二。未导入批次改为 v3：Grok 全量主审，Gemini 锁定 20% 来源组双评，ChatGPT Round 2 仲裁。
4. 变故记录见 `gmem_research/document/G0_REVIEW_PROTOCOL_CHANGE_v3_NOTE.md`。其中“inner-dev-N 需重做 Round 1”已经过时。
5. `inner-dev-N` 原始回传必须保持原样：  
   `Save_temporarily/inner-dev-N_v3_grok_primary.jsonl`  
   `Save_temporarily/inner-dev-N_v3_gemini_secondary.jsonl`
6. 旧 v2 纠错模块不能直接用于 v3 角色。v3 辅助代码是 `gmem_research/src/gmem/experiment/review_correction_v3.py`。

三个 fit 批次的 inbox 现在都已有 `grok.jsonl`、`gemini.jsonl`、`chatgpt.jsonl`。不要再按“fit inbox 为空、下一步启动 fit-pilot-60-N”来接手。

## 6. 当前卡在哪

正式轨道：

- 六批 G0 审核都已 IMPORTED
- `G0.json` 仍是导入前的 HOLD 快照
- 下一步若要推进正式门槛，需要用户明确授权重跑 G0 decide
- 即使之后 G0 PASS，也还要单独完成正式 Smoke 和 G1，不能直接启动 E2F

探索轨道：

- EXP2 严格字符串评分已完成
- 语义审核继续 PENDING
- 探索结果不得写成正式 DLM/AR 比较结论

当前不要把探索结果写进正式 G0/G1。

## 7. 下一步计划

必须等用户逐步授权。默认顺序：

1. 语义审核继续保持 PENDING，直到专用 schema/importer 实现。
2. 正式轨道方面，六批审核已导入，但重跑 G0 必须等用户明确说“重跑 decide / 改 G0”。
3. 即使 G0 之后 PASS，正式训练仍要等 G1。探索权重不得进入正式主实验。
4. 不要改 EXP2 锁定 S，不要把 S=128 写回 EXP2。

在用户没有明确说“导入 / 写 inbox / 生成 packet / 改 G0 / 重训 / 提交”之前，新会话只做只读检查。

## 8. 踩过的坑，绝对不要再踩

### 8.1 协议与角色

- 不要把已导入的 inner-dev-H / inner-dev-D 按 v3 重导或改角色。
- 不要把 inner-dev-N 的旧 v2 回传改角色后拼进 v3。隔离文件是：  
  `Save_temporarily/inner-dev-N_v2_gemini_partial_160.jsonl`  
  `Save_temporarily/inner-dev-N_v2_grok_secondary_55.jsonl`
- 不要用 ChatGPT、本地 Qwen、Kimi 或其他未登记模型替换锁定 reviewer。`allow_model_api=false`。
- 本地 `Qwen2.5-7B-Instruct` 是实验 AR / Reader，不能当 G0 审核者。
- v3 中 Grok 是 `primary`，Gemini 是 `secondary`。不要沿用 v2 的 Gemini 主审 / Grok 双评角色。
- 非双评行在 v3 最终采用 Grok；双评行采用 ChatGPT。不要把 Gemini 双评结果直接入账。
- ChatGPT 已知 A/B，是仲裁者，不计入 Grok–Gemini 独立一致性。
- 不要把探索轨道的 `S_assumed` 写成正式 `S=YES`。
- 不要把历史 inner-dev-H v2 ledger 升级成 v3 `S_cert`。

### 8.2 审核执行

- D / N / H 必须分队列、分会话。N 不得借用 H 或 D 的证据。
- Grok 审核必须在独立 Cursor Chat 中进行，Ask 模式，附加对应 zip。主工程对话里的 Grok 不能当正式审核者。
- 不要让主审和双评互看输出。
- 不要把 PENDING、缺失、截断、UNCLEAR、CONFLICT 改成 NO。
- 不要把自动子串命中 L 升级成 S=YES。
- 官方 span：去掉 role prefix 后，按 Python Unicode code point，0-based，end-exclusive。Gemini 曾把 `user: ` 这 6 个字符算进 offset。
- 不要只因为 span 统一 `-6` 就接受修订。必须回到 `visible_text` 看引用是否真的覆盖证据。
- 纠错返回如果改动了原本合法的引用，先停，标 `MANUAL_REVIEW_REQUIRED`，不要直接合并。
- `submitted_at` 按模型原始 JSON 值保留。导入器不校验时间格式，操作者不得事后改写。须同时遵守 `gmem_research/review_prompts/submitted_at_raw_policy.md`。
- 不要使用旧 v2 纠错模块直接修 v3 批次。
- 不要把用户示例里被展平的 `support_paths` 当成真实格式。真实结构是外层 OR、内层 AND，原子才是对象 span。
- Cursor 不得签署审核，不得把 AI 结果写成人工审核或人类认证。

### 8.3 数据、划分与门槛

- 不要打开 validation reference / private_gold。
- 不要重新划分数据，不要重抽来源组，不要改 20% 双评锁。
- 不要导入 MemOps V1 / V2。
- 不要修改、重评、清理、提交或推送 `Research_v1`。
- 不要改 gold、证据标准、G0 / G1 / G2 / G3 / G4 数值门槛。
- 不要把六字段历史统计写进 V3 `EXPECTED`。dev 的 V3 `n=0/1/2/3/4/8` 频数是 `2/18/409/23/1/1`。
- 探索评估主分母不以 F=1 或预测成功筛行。
- 不要为某个 Schema 或 Writer 单独调 DLM 步数。

### 8.4 运行与环境

- 虚拟环境：`/data/lxy/agent_memory/gmem_research/.venv`
- 长任务放 tmux。探索训练监控走 SwanLab 项目 `AM`。两张 GPU 都可以用：GPU 0 跑 AR，GPU 1 跑 iLLaDA。每张卡同一时间最多一个该轨道进程。
- 正式训练合同仍是 effective batch 16。
- 不要重新下载 `/data/lxy/agent_memory/models` 下已有共享模型。
- 正式 `G0` 或 `G1` 未 PASS 时，不要启动正式训练。
- 当前不要跑批次 C、E2F、E2V、E3、E4、E5、X1，除非用户之后明确要求。
- `/data` 磁盘占用很高。不要无故复制模型或重复保存大权重。

### 8.5 Git 与仓库卫生

- 未明确要求时不要 commit / push。
- 不要改 git config。
- 不要 force push，不要改写 Git 历史，不要 `filter-repo`，不要改仓库可见性。
- 当前分支推 GitHub 用：  
  `GIT_SSH_COMMAND='ssh -i /root/.ssh/id_ed25519_github_moilxyyyyy -o IdentitiesOnly=yes' git push github HEAD:h-explore-s-assumed-v1`
- 不要把审核队列重新提交到公开历史之外的新位置。`experiment_artifacts/`（原 `private_reviews/`，2026-12-27 改名）已在仓库内跟踪，不要擅自扩大出库范围。
- 下列本地残留默认不提交，除非用户之后明确要求：  
  `gmem_research/runs/v3_pilot42_reaudit/e0_fetch.log`  
  `experiment_artifacts/v3_pilot42_reaudit_grok01/_export_backups/`  
  `experiment_artifacts/v3_pilot42_reaudit_grok01/_import_backups/`  
  探索轨道 adapter / checkpoint / `EXP1/tmp_adapter_*` / `train/_pre_swanlab_20261223_070538/`
- 不要把带 `_bak` 的归档文件重新命名成 `DLM_Generative_Memory_Research_Plan_v3.3.md` 或 `CURSOR_TASK_DLM_Generative_Memory_v3.3.md`。

### 8.6 文档阅读顺序

新会话按这个顺序读：

1. `HANDOFF.md`
2. `DLM_Generative_Memory_Research_Plan_v3.2.md`
3. `CURSOR_TASK_DLM_Generative_Memory_v3.2.md`
4. 若继续探索轨道：`DLM_Generative_Memory_H_Exploratory_Track_v1.1.md`
5. `gmem_research/document/AI_REVIEW_PROTOCOL_GROK_GEMINI_CHATGPT_v3.md`
6. 若处理已导入 H / D，再读 `gmem_research/document/AI_REVIEW_PROTOCOL_GEMINI_GROK_CHATGPT_v2.md`
7. 需要时再读 `gmem_research/README.md` 和对应 reviewer prompt

`gmem_research/document/DOCUMENT_STATUS.md` 和 `G0_REVIEW_PROTOCOL_CHANGE_v3_NOTE.md` 可帮助理解文档效力与方案二来源，但其中的进度描述可能落后于本 HANDOFF 和当前 receipt。

根目录现行文件：

- `DLM_Generative_Memory_Research_Plan_v3.2.md`
- `CURSOR_TASK_DLM_Generative_Memory_v3.2.md`
- `DLM_Generative_Memory_H_Exploratory_Track_v1.1.md`
- `HANDOFF.md`

已归档、不要再当成现行总设计或任务书：

- `gmem_research/document/G0_AI_REVIEW_DEEPSEEK_TO_GROK_SECONDARY_v2_PLAN_NOTE_bak.md`
- `gmem_research/document/CURSOR_G0_AI_REVIEW_DEEPSEEK_TO_GROK_SECONDARY_v2_TASK_NOTE_bak.md`
- `gmem_research/document/CURSOR_GROK_REVIEWER_MIGRATION_CODE_TASK_v1_bak.md`

## 9. 新会话开工检查清单

```bash
cd /data/lxy/agent_memory
git status --short
git branch --show-current
git rev-parse HEAD
sha256sum gmem_research/runs/v3_pilot42_reaudit_grok01/decisions/G0.json
sha256sum gmem_research/runs/v3_pilot42_reaudit_grok01/review_receipts/*.json
tmux ls
tail -n 20 gmem_research/runs/v3_h_exploratory_01/evaluation/logs/exp2_illada.log
ls gmem_research/runs/v3_h_exploratory_01/evaluation/
```

预期：

- 分支 `h-explore-s-assumed-v1`
- HEAD 以 `git rev-parse HEAD` 为准；本交接写入前的基线是 `b4990058e45823ec9cbd74980de8e05dccef513a`
- G0.json SHA 仍为 `04f72bc448e697ce056cd4fcbdfb0b94cab51e8eb7154aa5cb932911d5782e9f`，状态 HOLD
- 六份 receipt 均为 IMPORTED，SHA 与第 2 节一致
- EXP2 应已结束：存在 `evaluation/summary.json` 和 `exploratory_evaluation_report.md`，但仍不得写成正式结论

若任何一项不符，先停下来报告，不要自行修复审核状态，不要重跑评估，不要重训。
