# HANDOFF｜DLM as Generative Memory

写给完全没有上下文的新会话。先读本文件，再读根目录当前总设计和任务书。不要把 `gmem_research/document/` 里带 `_bak` 的文件当成现行设计。

日期：2026-12-23  
工作区：`/data/lxy/agent_memory`  
Git 根：同一目录  
当前分支：`ai-review-ensemble-v1`  
GitHub：`git@github.com:moilxyyyyy/AM.git`（remote 名 `github`）  
Gitee：`git@gitee.com:ur-lab/Agent-Memory.git`（remote 名 `origin`）  
回复语言：简体中文。

## 1. 我们在做什么

研究项目是 **DLM as Generative Memory**：比较自回归模型与扩散语言模型，在同样且足以判断的输入下，谁能更好地写出一组新记忆事实并正确更新状态。

当前执行范围只有 **G0 / G1 复审**，不是正式训练。

- 研究总设计：`DLM_Generative_Memory_Research_Plan_v3.2.md`
- Cursor 任务书：`CURSOR_TASK_DLM_Generative_Memory_v3.2.md`
- 代码与运行：`gmem_research/`
- 当前审核 run：`gmem_research/runs/v3_pilot42_reaudit_grok01`
- 审核工件目录：`private_reviews/v3_pilot42_reaudit_grok01/`

G0 要完成的是 **dev evidence S**：对 D / N / H 视图中的 KEEP、ADD、REMOVE、NO_CHANGE 做 AI 模型证据充分性审核。这是 AI 联合审核，不是人工审核，Cursor 不得代签。

当前审核制度是混合的：

| 批次 | 协议 | Round 1 主审 | Round 1 双评 | Round 2 仲裁 | 状态 |
|---|---|---|---|---|---|
| `inner-dev-H` | `gmem-ai-gemini-grok-chatgpt-v2` | Gemini 全量 266 | Grok 20% 39 | ChatGPT 39 | IMPORTED |
| `inner-dev-D` | `gmem-ai-gemini-grok-chatgpt-v2` | Gemini 全量 156 | Grok 20% 19 | ChatGPT 19 | IMPORTED |
| `inner-dev-N` | `gmem-ai-grok-gemini-chatgpt-v3` | Grok 全量 321 | Gemini 20% 55 | ChatGPT 55 | IMPORTED |
| `fit-pilot-60-N` | v3 | Grok 296 | Gemini 60 | ChatGPT 60 | PENDING，审核包已核验，待启动 Round 1 |
| `fit-pilot-60-H` | v3 | Grok 236 | Gemini 40 | ChatGPT 40 | PENDING，尚未开始模型审核 |
| `fit-pilot-60-D` | v3 | Grok 139 | Gemini 23 | ChatGPT 23 | PENDING，尚未开始模型审核 |

H / D 已按 v2 入账，**不得重导、不得改角色、不得按 v3 重做**。`inner-dev-N` 已按 v3 完成三方入账。剩余三批 `fit-pilot-60-N/H/D` 继续使用方案二 / v3：Grok 4.7 全量主审，Gemini 锁定 20% 来源组双评，ChatGPT 继续 Round 2 仲裁。推进顺序是 N → H → D。

G0 当前 **HOLD**。`certified` 计数仍为 0。PENDING 不是 NO。G0 与 G1 都 PASS 之前，禁止正式 Smoke 之后的训练，也禁止批次 C、E2F、E2V、E3、E4、E5、X1。

## 2. 已经完成了什么

### 2.1 研究与工程基线

- 研究设计已从六字段改到 V3 三字段：`value`、`label`、`time_scope`。V1 仅 `value` 是预注册消融。
- 历史 run `v3_pilot42`、`v3_pilot42_reaudit`、`v3_pilot42_reaudit_ai01`、`v3_pilot42_reaudit_private01` 只读。
- 当前活动 run 是 `v3_pilot42_reaudit_grok01`。
- E0 基础检查在历史工件中已通过：split、输入隔离、三字段回放、schema。当前 G0 仍 HOLD，因为 AI 审核未完成。
- G1 在既有 run 中仍为 HOLD。`v3_pilot42_reaudit_grok01` 目前只有 `decisions/G0.json`，没有单独的 G1 判定文件。

### 2.2 审核协议迁移

1. 最早协议是 Gemini + DeepSeek + ChatGPT v1。DeepSeek 网页版读不完最大队列，已废弃。
2. 随后改为 Gemini 主审 + Grok 20% 双评 + ChatGPT 仲裁，协议 `gmem-ai-gemini-grok-chatgpt-v2`。
3. `inner-dev-H`、`inner-dev-D` 已按 v2 完成纠错、ChatGPT Round 2 和正式导入。
4. `inner-dev-N` 的 Gemini v2 主审中断：格式失败、部分保存到 160/321、Gemini auto 不能按协议完成全量主审。
5. 用户选择方案二。未导入四批改为 `gmem-ai-grok-gemini-chatgpt-v3`。重导后 `row_key`、全量队列 SHA、双评来源组锁保持不变。
6. 变故记录见 `gmem_research/document/G0_REVIEW_PROTOCOL_CHANGE_v3_NOTE.md`。该记录写于 v3 重导刚完成时，其中 “inner-dev-N 需重做 Round 1” 已经过时；以本 HANDOFF 和当前 receipt 为准。

### 2.3 inner-dev-N 的 v3 审核链（已 IMPORTED）

原始回传已保存，且必须保持原样：

- `Save_temporarily/inner-dev-N_v3_grok_primary.jsonl`  
  SHA256 `4cae25c93d531d9d0534212d6729d9ceba2f47d5d540f8ae3836877897bf77a9`  
  321 行。`reviewer=grok_cursor_ask`，`reviewer_role=primary`，`model_version=Grok 4.7`。
- `Save_temporarily/inner-dev-N_v3_gemini_secondary.jsonl`  
  SHA256 `87ab1c2690c0f05dea2815f44a81dd9dbf02bd5a88343bca4ecf884667c11495`  
  55 行，文件末尾无换行。`reviewer=gemini_web`，`reviewer_role=secondary`。

原始回传不能直接导入：

- Grok 的 `support_paths` 把原子写成了数组，例如 `["O:000000"]`、`["N:000010",0,196]`。官方导入器要求对象 span：`{"ref":...}` 或 `{"ref":...,"begin":...,"end":...}`。
- Gemini 有非法 span、非法 reason，以及 ADD 缺少 N 证据。

当时完成、随后已正式导入的修复链：

1. Grok 格式归一化是可逆的，只转换原子形状，不改 AND/OR 嵌套。  
   归一化候选：`Save_temporarily/inner-dev-N_v3_grok_primary_normalized_candidate.jsonl`  
   SHA256 `cbf7b9504132b4f79765139549cb821c52ba2596fe0b41501677feaead590664`
2. 归一化后仍有 17 条 Grok 非法 span，另做定点纠错包。Grok 返回 17 行后通过语义审计。
3. Gemini 27 条定点纠错返回后，官方校验能过，但 span 呈统一 `-6`，并且改动了一条原本合法的 `N:000012 [14,104]`。当时判定 `BLOCKED — MANUAL_REVIEW_REQUIRED`，没有合并。
4. 随后按可见文本做语义复审：26 条修订引用可接受；原本合法的 `N:000012 [14,104]` 从原始 55 行提交恢复；第 33 / 50 / 52 行按语义接受。
5. 独立最终候选已生成，官方校验 PASS：  
   - Grok：`Save_temporarily/inner-dev-N_v3_grok_primary_final_candidate.jsonl`  
     SHA256 `a8a9f56352bd8686c0caf2202c5ef0aa3f02df531617339b2f4bc5913e612bd2`  
   - Gemini：`Save_temporarily/inner-dev-N_v3_gemini_secondary_final_candidate.jsonl`  
     SHA256 `5d4ce6831db66665285a3852024a2337f766570aa2e971cf355fe62e4ec899f0`  
   - 清单：`Save_temporarily/final_candidate_manifest.json`  
     状态 `PASS — INNER_DEV_N_V3_FINAL_CANDIDATES_READY`

纠错包与返回在：

- `private_reviews/v3_pilot42_reaudit_grok01/corrections/inner-dev-N/grok_primary/`
- `private_reviews/v3_pilot42_reaudit_grok01/corrections/inner-dev-N/gemini_secondary/`

v3 专用辅助代码：

- `gmem_research/src/gmem/experiment/review_correction_v3.py`
- `gmem_research/tests/test_v3_review_correction_v3.py`

旧 v2 纠错模块 `review_correction.py`、`review_correction_grok.py`、`review_correction_chatgpt.py` **不能**直接用于 inner-dev-N 的 v3 角色。

### 2.4 当前保护状态

以下文件在本交接时保持不变：

| 对象 | 状态 | SHA256 |
|---|---|---|
| `inner-dev-H` receipt | IMPORTED / v2 | `33b96d66f6fe8ad74b71fcb8a323f11aa4e34e68174931b6a9d0a9ceedf7cfc7` |
| `inner-dev-D` receipt | IMPORTED / v2 | `1293f27a84e81a3f13c16cfb70bb10f23fb463614b84ffb26b10082aee06c3d7` |
| `inner-dev-N` receipt | IMPORTED / v3 | `49cf727371bc6437b655823e3528e3304870b529cff5dd69c672a92061fe0414` |
| `fit-pilot-60-N` receipt | PENDING / v3 | `84cfc2767835280e94c45ae8872f772acc3b05de8fa15125c0cd576ffc33f4d8` |
| `fit-pilot-60-H` receipt | PENDING / v3 | `f538a6c9bbcfb4b12204d86d3229a79e496858cc3f01f0eb3947d7c6b3780558` |
| `fit-pilot-60-D` receipt | PENDING / v3 | `bee77614f87393b9388350226690a4a2fa287576df2f4a1e538874e806a22526` |
| `decisions/G0.json` | HOLD | `04f72bc448e697ce056cd4fcbdfb0b94cab51e8eb7154aa5cb932911d5782e9f` |

`inner-dev-N` 已 IMPORTED：Grok / Gemini / ChatGPT 分别为 321 / 55 / 55。inbox 含 `grok.jsonl`、`gemini.jsonl`、`chatgpt.jsonl` 与 ChatGPT packet / 纠错审计链。imported ledger 已写入。G0 `reason_code` 仍是旧快照 `pending:S,T2_N,T2_N_multi,D,NH_pair,inner_T2_N_multi`。注意：当前 `G0.json` 的 `measured.review_protocol` 仍写着 v2，这是尚未重跑 `decide --gate G0` 的旧快照，不能据此把剩余批次改回 v2。三个 fit-pilot-60 inbox 仍为空。

inner-dev-N v3 outbox 关键 SHA：

- `grok.zip` `17f8c7f4a423d13b9b7dd7ef290f1fda1238c597e2c549a943989263093914d8`
- `gemini.zip` `54dd1ce4111c3bc20b605034f69d3d4711f69fcc9d81b9846b83788b79152a60`
- `manifest.json` `b6ead11c89c2eb8808e22644baa52236ab4e4182bde4c7308de18148278ad047`
- 全量 / Grok 队列 `bcdcf5046e51dec22a4d0a00cf27705598253201b7160da1e94d8852d4d65a76`
- Gemini 队列 `da90830e88de04b8f51e1d59a206b768a2c7630b8bbb4fcc73c6695afd23ce1d`
- Prompt：grok_primary `98954393ded65f37b39603965623bc3b50680486aee811fbedd1a9bfbf90c62b`；gemini_secondary `15e2da05898b0396aec2c64eae8b9cc3e022ad4a4cb97f417283da2f5d0ffe82`；chatgpt_adjudication `cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992`

### 2.5 文档现状

根目录现行文件：

- `DLM_Generative_Memory_Research_Plan_v3.2.md`：当前研究总设计
- `CURSOR_TASK_DLM_Generative_Memory_v3.2.md`：当前配套任务书
- `HANDOFF.md`：本交接

已归档、不要再当成现行总设计或任务书：

- `gmem_research/document/G0_AI_REVIEW_DEEPSEEK_TO_GROK_SECONDARY_v2_PLAN_NOTE_bak.md`  
  原名 `DLM_Generative_Memory_Research_Plan_v3.3.md`。内容只是 DeepSeek 第二审核者换成 Grok 的 v2 审核说明。
- `gmem_research/document/CURSOR_G0_AI_REVIEW_DEEPSEEK_TO_GROK_SECONDARY_v2_TASK_NOTE_bak.md`  
  原名 `CURSOR_TASK_DLM_Generative_Memory_v3.3.md`。
- `gmem_research/document/CURSOR_GROK_REVIEWER_MIGRATION_CODE_TASK_v1_bak.md`  
  原名 `CURSOR_GROK_REVIEWER_MIGRATION_CODE_TASK_v1.md`。Grok 替换 DeepSeek 的代码迁移任务，已完成。

## 3. 当前卡在哪

`inner-dev-N` 已正式 IMPORTED。当前停在 **fit-pilot-60-N 的 v3 Round 1 审核尚未开始**。

因此：

- inner-dev-H / inner-dev-D / inner-dev-N 均已 IMPORTED
- fit-pilot-60-N / H / D 仍 PENDING，reviewer counts 全 0
- 下一步只启动 fit-pilot-60-N，不要同时启动 H、D
- G0 继续 HOLD
- G1 继续 HOLD
- 正式训练未启动

另外，`G0.json` 仍是旧快照；在用户明确授权重跑 decide 之前，不要为了“刷新状态”去改它。

## 4. 下一步计划

必须等用户逐步授权。默认顺序：

1. 先完成 `fit-pilot-60-N` 的 v3 Round 1：Grok 独立会话审完全部 296 行，Gemini 独立会话审完锁定 60 行。二者不得互看。
2. 原始回传分别保存，不覆盖。做 SHA、格式、row_key、证据区间和语义检查；必要时走独立定点纠错。
3. 官方 validator 通过后，才考虑 Round 1 定向导入。两份结果正式入账后，才生成匿名 ChatGPT packet。
4. ChatGPT 独立完成 Round 2；完成纠错、合并、验收和正式导入。
5. N 完整封存后，再用新会话启动 H，随后启动 D。
6. 三个 fit 批次都导入后，才重跑 G0。即使 G0 PASS，也还要单独完成正式 Smoke 和 G1，不能直接启动 E2F。

Grok 必须用独立 Cursor Chat、Ask 模式、500K Long Context，不能用主工程对话，也不能读工作区其他文件。在用户没有明确说“导入 / 写 inbox / 生成 packet / 改 G0”之前，新会话只做只读检查。

## 5. 踩过的坑，绝对不要再踩

### 5.1 协议与角色

- 不要把已导入的 inner-dev-H / inner-dev-D 按 v3 重导或改角色。
- 不要把 inner-dev-N 的旧 v2 回传改角色后拼进 v3。隔离文件是：  
  `Save_temporarily/inner-dev-N_v2_gemini_partial_160.jsonl`  
  `Save_temporarily/inner-dev-N_v2_grok_secondary_55.jsonl`
- 不要用 ChatGPT、本地 Qwen、Kimi 或其他未登记模型替换锁定 reviewer。`allow_model_api=false`。
- 本地 `Qwen2.5-7B-Instruct` 是实验 AR / Reader，不能当 G0 审核者，也不能拿来当 tokenizer 替代去做审核验收。
- v3 中 Grok 是 `primary`，Gemini 是 `secondary`。不要沿用 v2 的 Gemini 主审 / Grok 双评角色。
- 非双评行在 v3 最终采用 Grok；双评行采用 ChatGPT。不要把 Gemini 双评结果直接入账。
- ChatGPT 已知 A/B，是仲裁者，不计入 Grok–Gemini 独立一致性。
- v2 批次和 v3 批次的 κ 必须分开报告。

### 5.2 审核执行

- D / N / H 必须分队列、分会话。N 不得借用 H 或 D 的证据。
- Grok 审核必须在独立 Cursor Chat 中进行，Ask 模式，附加对应 zip。主工程对话里的 Grok 不能当正式审核者。
- 不要让主审和双评互看输出。
- 不要把 PENDING、缺失、截断、UNCLEAR、CONFLICT 改成 NO。
- 不要把自动子串命中 L 升级成 S=YES。
- 官方 span：去掉 role prefix 后，按 Python Unicode code point，0-based，end-exclusive。Gemini 曾把 `user: ` 这 6 个字符算进 offset。
- 不要只因为 span 统一 `-6` 就接受修订。必须回到 `visible_text` 看引用是否真的覆盖证据。
- 纠错返回如果改动了原本合法的引用，先停，标 `MANUAL_REVIEW_REQUIRED`，不要直接合并。
- `submitted_at` 是 AI reviewer 实际生成的原始回传字段。按模型原始 JSON 值保留；允许时间字符串、占位文字、空字符串、`null` 或其他合法 JSON 值。导入器不校验时间格式/真实性、不转换、不补填；操作者不得事后改写，也不得因该值阻断导入。此规则覆盖旧 Prompt 中要求操作者补填真实 UTC 的文字；所有审核与纠错会话须同时遵守 `gmem_research/review_prompts/submitted_at_raw_policy.md`（SHA256：`171e94515a63b8525919ff20ee504349dd39f1a234ecfeafb107d96705bffcbe`）。
- 不要使用旧 v2 纠错模块直接修 v3 inner-dev-N。
- 不要把用户示例里被展平的 `support_paths` 当成真实格式。真实结构是外层 OR、内层 AND，原子才是对象 span。
- Cursor 不得签署审核，不得把 AI 结果写成人工审核或人类认证。

### 5.3 数据、划分与门槛

- 不要打开 validation reference / private_gold。
- 不要重新划分数据，不要重抽来源组，不要改 20% 双评锁。
- 不要导入 MemOps V1 / V2。
- 不要修改、重评、清理、提交或推送 `Research_v1`。
- 不要改 gold、证据标准、G0 / G1 / G2 / G3 / G4 数值门槛。
- 不要把六字段历史统计写进 V3 `EXPECTED`。dev 的 V3 `n=0/1/2/3/4/8` 频数是 `2/18/409/23/1/1`。
- label-null、validation 语义审核、E4 QA 仍 PENDING，不能拿 G0 evidence schema 去审。

### 5.4 运行与环境

- 虚拟环境：`/data/lxy/agent_memory/gmem_research/.venv`
- 长任务放 tmux。训练日志走 wandb。两张 GPU 都可以用。正式训练合同仍是 effective batch 16。
- 不要重新下载 `/data/lxy/agent_memory/models` 下已有共享模型。
- `G0` 或 `G1` 未 PASS 时，不要启动正式训练。
- 当前不要跑批次 C、E2F、E2V、E3、E4、E5、X1，除非用户之后明确要求。

### 5.5 Git 与仓库卫生

- 未明确要求时不要 commit / push。
- 不要改 git config。
- 不要 force push，不要改写 Git 历史，不要 `filter-repo`，不要改仓库可见性。
- 推 GitHub 用：  
  `GIT_SSH_COMMAND='ssh -i /root/.ssh/id_ed25519_github_moilxyyyyy -o IdentitiesOnly=yes' git push github HEAD:ai-review-ensemble-v1`
- 不要把审核队列重新提交到公开历史之外的新位置；当前 `private_reviews` 已在仓库内跟踪，这是既成事实，但不要擅自扩大出库范围。
- 下列本地残留默认不提交，除非用户之后明确要求：  
  `gmem_research/runs/v3_pilot42_reaudit/e0_fetch.log`  
  `private_reviews/v3_pilot42_reaudit_grok01/_export_backups/`  
  `private_reviews/v3_pilot42_reaudit_grok01/_import_backups/`
- 不要把带 `_bak` 的归档文件重新命名成 `DLM_Generative_Memory_Research_Plan_v3.3.md` 或 `CURSOR_TASK_DLM_Generative_Memory_v3.3.md`。这两个名字会让人误以为它们是现行总设计和任务书。

### 5.6 文档阅读顺序

新会话按这个顺序读：

1. `HANDOFF.md`
2. `DLM_Generative_Memory_Research_Plan_v3.2.md`
3. `CURSOR_TASK_DLM_Generative_Memory_v3.2.md`
4. `gmem_research/document/AI_REVIEW_PROTOCOL_GROK_GEMINI_CHATGPT_v3.md`
5. 若处理已导入 H / D，再读 `gmem_research/document/AI_REVIEW_PROTOCOL_GEMINI_GROK_CHATGPT_v2.md`
6. 需要时再读 `gmem_research/README.md` 和对应 reviewer prompt

`gmem_research/document/G0_REVIEW_PROTOCOL_CHANGE_v3_NOTE.md` 可帮助理解为何切到方案二，但它没有写到 inner-dev-N 已 IMPORTED。

## 6. 新会话开工检查清单

```bash
cd /data/lxy/agent_memory
git status --short
git branch --show-current
git rev-parse HEAD
sha256sum gmem_research/runs/v3_pilot42_reaudit_grok01/decisions/G0.json
sha256sum gmem_research/runs/v3_pilot42_reaudit_grok01/review_receipts/*.json
ls private_reviews/v3_pilot42_reaudit_grok01/inbox/inner-dev-N
ls private_reviews/v3_pilot42_reaudit_grok01/inbox/fit-pilot-60-N
```

预期：分支 `ai-review-ensemble-v1`；HEAD `f0199e53a2ce1e56d15f74ac26c0572ecea77f4a`；G0 HOLD；inner-dev-H/D/N 均 IMPORTED；三个 fit 批次 PENDING；fit-pilot-60-N inbox 为空。若任何一项不符，先停下来报告，不要自行修复审核状态。
