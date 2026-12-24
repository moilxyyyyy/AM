# 文档时效提醒

本目录同时放着现行协议、历史协议和已归档旧稿。不要按文件名新旧或标题里的版本号判断效力。

日期：2026-12-24  
进度以根目录 `HANDOFF.md` 和当前 receipt 为准。本文件只说明文档效力，不替代交接进度。

## 现行依据

冲突时按这个顺序判断：

1. `../../HANDOFF.md`
2. `../../DLM_Generative_Memory_Research_Plan_v3.2.md`
3. `../../CURSOR_TASK_DLM_Generative_Memory_v3.2.md`
4. 若继续 H-only 探索轨道：`../../DLM_Generative_Memory_H_Exploratory_Track_v1.1.md`
5. `AI_REVIEW_PROTOCOL_GROK_GEMINI_CHATGPT_v3.md`
6. 仅当处理已按 v2 导入的 `inner-dev-H` / `inner-dev-D` 时，再读 `AI_REVIEW_PROTOCOL_GEMINI_GROK_CHATGPT_v2.md`

根目录两份 v3.2 才是现行正式总设计和任务书。本目录里的同名 `*_bak.md` 不是现行稿。

`DLM_Generative_Memory_H_Exploratory_Track_v1.1.md` 只约束探索轨道，不修改、不放宽、不替代 v3.2。历史基线 `DLM_Generative_Memory_H_Exploratory_Track_v1.0.md` 保持不变，不作为当前执行依据。

## 本目录里还有效的文件

| 文件 | 效力 |
|---|---|
| `AI_REVIEW_PROTOCOL_GROK_GEMINI_CHATGPT_v3.md` | 现行 v3 审核协议。约束已按 v3 导入的 `inner-dev-N`、`fit-pilot-60-D/N/H` 的角色、入账规则和 κ 口径。这四批现已 IMPORTED，不得按“尚未导入”重做 Round 1。 |
| `AI_REVIEW_PROTOCOL_GEMINI_GROK_CHATGPT_v2.md` | 没有整份作废。只约束已按 v2 导入的 `inner-dev-H`、`inner-dev-D`。不得用来重导这两批，也不得拿它覆盖 v3 批次。 |
| `G0_REVIEW_PROTOCOL_CHANGE_v3_NOTE.md` | 只用于理解为何切到方案二。其中 “inner-dev-N 需重做 Round 1” 以及四批仍 PENDING 的进度表已过时；进度以 `HANDOFF.md` 和当前 receipt 为准。 |

当前六批审核状态：

| 批次 | 协议 | 状态 |
|---|---|---|
| `inner-dev-H` | v2 | IMPORTED |
| `inner-dev-D` | v2 | IMPORTED |
| `inner-dev-N` | v3 | IMPORTED |
| `fit-pilot-60-N` | v3 | IMPORTED |
| `fit-pilot-60-H` | v3 | IMPORTED |
| `fit-pilot-60-D` | v3 | IMPORTED |

审核导入完成不等于 G0 已重新判定。`gmem_research/runs/v3_pilot42_reaudit_grok01/decisions/G0.json` 仍是旧 HOLD 快照，在用户明确授权重跑 decide 之前不要改它。

v2 与 v3 的角色不能混用：

- v2：Gemini `primary`，Grok `secondary`，非双评行采用 Gemini
- v3：Grok `primary`，Gemini `secondary`，非双评行采用 Grok

v2 批次和 v3 批次的 κ 必须分开报告。

H-only 探索轨道的 `S_assumed=YES_EXPLORATORY_ONLY` 不是本目录任何审核协议下的 `S=YES`，也不能写成 `S_cert=YES`。探索评估使用的 inner-dev-H 历史 v2 ledger 不得升级为 v3 认证结果。

## 已过时，不能当现行设计

带 `_bak` 的文件，以及已被替换的旧协议，只作历史记录：

- `*_v3.2_bak.md`、`*_v3.2_root_bak.md`、`*_v3.1_bak.md`、`*_v2.0_bak.md`
- `G0_AI_REVIEW_DEEPSEEK_TO_GROK_SECONDARY_v2_PLAN_NOTE_bak.md`
- `CURSOR_G0_AI_REVIEW_DEEPSEEK_TO_GROK_SECONDARY_v2_TASK_NOTE_bak.md`
- `AI_REVIEW_PROTOCOL_GEMINI_DEEPSEEK_CHATGPT_v1.md`
- `CURSOR_AI_REVIEW_CODE_TASK_v1_bak.md`
- `CURSOR_GROK_REVIEWER_MIGRATION_CODE_TASK_v1_bak.md`
- `CURSOR_G0_AI_REVIEW_PREFLIGHT_AND_HARDENING_v1_bak.md`
- `CURSOR_G0_METADATA_INTEGRITY_HARDENING_v1_bak.md`
- `CURSOR_REPAIR_INSTRUCTION_DLM_Generative_Memory_v3.2_AB_bak.md`
- `cursor_v3_repair_instructions_bak.md`
- `Cursor任务书_E0最小化修复与重新验收_bak.md`

两份 `*_v2_PLAN_NOTE_bak.md` / `*_v2_TASK_NOTE_bak.md` 正文标题仍写着 v3.3。它们不是比 v3.2 更新的总设计或任务书，只是 DeepSeek 换成 Grok 时的 v2 审核说明。不要把它们重新命名回 `..._v3.3.md`。

`*_root_bak.md` 开头仍写 DeepSeek 审核制度，不能覆盖根目录现行 v3.2 文首的 v3 更新。

`DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md` 是探索轨道进度快照，不是协议。其中 EXP2 进度可能落后于当前评估日志和 `HANDOFF.md`。

## 常见误导

1. 把本目录的 v3.2 副本当成现行总设计。
2. 把标题写着 v3.3 的归档文件当成更新版总设计。
3. 用 v2 的 Gemini 主审 / Grok 双评处理 `inner-dev-N` 或三个 fit 批次。
4. 用变故记录里的旧进度覆盖 `HANDOFF.md` 和当前 receipt。
5. 把 README “关键文档”里列出的 `_bak` 文件当成还要执行的现行任务。
6. 把已 IMPORTED 的 v3 四批重新当成“尚未导入、待启动 Round 1”。
7. 把 H-only 探索轨道协议或探索结果当成正式 G0/G1 已通过的依据。
8. 把 `G0.json` 旧快照里的 `review_protocol=v2` 理解成剩余批次应改回 v2。该文件尚未按新 receipt 重跑 decide。
