# fit-pilot-60-H ChatGPT 盲态最终 40 行候选审计

- 生成时间（UTC）：`2026-12-23T03:28:26Z`
- 仓库：`moilxyyyyy/AM`
- 分支：`ai-review-ensemble-v1`
- HEAD：`3f26440a2bde7bc733b3f55e9b915306109d0546`
- 本文件只记录候选构建与校验，不代表导入、commit 或 push 获准。

## 1. 源文件 SHA256

| 文件 | SHA256 |
|---|---|
| `Save_temporarily/fit-pilot-60-H_v3_chatgpt_returned.jsonl` | `228843a6f02fdcd529a659ff15bf239153f36b03bea2d340ca7753d86208b54e` |
| `Save_temporarily/fit-pilot-60-H_v3_chatgpt_correction_blind_returned.jsonl` | `4f6e4e985e7de7597eefc57f82a0abf379d5d1103d670fd22fe0d7442c6b4e25` |
| `Save_temporarily/fit-pilot-60-H_v3_chatgpt_correction_blind_note_revised_candidate.jsonl` | `f662eef2037bfab07d44ac16a8b2a6b05e71ed1ab8301f7d53ea1e499ba5e7db` |
| `Save_temporarily/fit-pilot-60-H_v3_chatgpt_correction_blind_note_revised_audit.json` | `3da36626662aa9cc348b0e530d645eb69995715a7009ffa75c212f5a4f039019` |
| `Save_temporarily/fit-pilot-60-H_v3_chatgpt_citation_repaired_candidate.jsonl` | `d7e0375841566e2ee1fc1e643a9155b45a86f1d0d98bb9ea36c021ac20c59187` |
| `private_reviews/v3_pilot42_reaudit_grok01/packets/fit-pilot-60-H/chatgpt_packet.jsonl` | `509b163ab3bc9ccaa1ad3b73c2f8ec67b9edf02467ecefb7eeb2ff1965c22121` |
| `private_reviews/v3_pilot42_reaudit_grok01/corrections/fit-pilot-60-H/chatgpt_correction_blind/correction_queue.jsonl` | `4340029e6333b7decc9dfd1facceac3a65feb46618e594da62fd7857c8cf4060` |

## 2. 合并规则

- 正式 packet 的 40 个 `row_key` 顺序作为最终顺序。
- correction queue 中的 25 个 `row_key`：采用修订后的盲态 25 行候选。
- 其余 15 个 `row_key`：采用原始 ChatGPT 40 行回传中的对应原始记录。
- 匹配键为 `row_key`，不是行号拼接。

## 3. 25 行独立验收

- 结果：**PASS**
- 25 行可解析，`row_key` 与 correction queue 顺序一致。
- 仅 packet 第 24、31、32、33、34、39、40 行 `adjudication_note` 与授权 patch 一致。
- 其余 18 行与原始盲态回传逐字段一致。
- 第 6 行保持 `N:000008 [8:105]`。
- 第 10 行保持 `O:000000 + N:000008 [18:267]`。

## 4. 40 行构建结果

- 输出：`Save_temporarily/fit-pilot-60-H_v3_chatgpt_blind_final_40_candidate.jsonl`
- SHA256：`940f69323684d23eab36185fa6be9763d6fc178d3458d6e5c17e7353ff2da67b`
- 行数：40；来自修订 25 行：25；来自原始 15 行：15
- decision 分布：YES 29，CONFLICT 7，NO 3，UNCLEAR 1
- 与原始 40 行 decision 分布一致。
- `submitted_at` 全部保留原始 JSON 值。

## 5. 官方校验

- 校验函数：`gmem.experiment.review._index_submission`
- 该函数只在内存中校验，不写 inbox、receipt 或其他正式状态。
- 官方结果：**40/40 PASS**
- 对话引用原子数：51；O 引用原子数：24
- 越界/非法引用：0
- 词中截断：0
- 校验前后 receipt/G0/inbox 未变：True

## 6. 保护状态

- fit-pilot-60-H receipt：`PENDING`
- G0：`HOLD`
- inbox/fit-pilot-60-H：空
- 未导入、未 commit、未 push
- 源文件保持不变：True

## 7. 与 Cursor 候选差异摘要

- 不同行数：9 / 40
- 字段差异计数：{'support_paths': 2, 'adjudication_note': 7}
- 完整差异见 `Save_temporarily/fit-pilot-60-H_v3_chatgpt_blind_final_40_diff_vs_cursor.md`。
- 本次未自动选择任何一方。
