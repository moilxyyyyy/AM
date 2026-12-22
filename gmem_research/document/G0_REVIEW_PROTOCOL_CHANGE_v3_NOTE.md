# G0 审核变故记录：Gemini 主审中断与方案二切换

日期：2026-12-22  
run：`v3_pilot42_reaudit_grok01`  
性质：执行记录，不是人工审核签名。

## 1. 结论

`inner-dev-H` 与 `inner-dev-D` 已经按 v2 完整导入，不必重做，也不得按 v3 重导。  
尚未导入的 `inner-dev-N`、`fit-pilot-60-D`、`fit-pilot-60-N`、`fit-pilot-60-H` 改用方案二 / 协议 v3。  
G0 继续 HOLD。四个剩余批次的 inbox 仍为空，模型审核尚未重新开始。

## 2. 缘由

原锁定协议是 `gmem-ai-gemini-grok-chatgpt-v2`：

- Gemini 网页版全量主审
- Grok 4.7 复核锁定 20% 来源组
- ChatGPT 对同一双评子集做 Round 2 仲裁

`inner-dev-H`（266 行）和 `inner-dev-D`（156 行）已按该协议完成三名 reviewer 入账。

随后 `inner-dev-N` 的 Gemini 主审中断：

1. 第一轮 Gemini / Grok 回传未通过官方 span 校验。
2. 重做后的 Gemini 前缀检查到 20 / 60 / 100 / 140 行时可通过格式验收，本地保存到 160 / 321 行。
3. 为节省额度试用 Gemini auto 后，160–180 行虽能通过格式检查，但存在语义问题，已丢弃。
4. 再次要求“继续下一段”时，Gemini auto 只返回 5 行，不能按协议完成全量主审。

当时若继续 v2，Gemini 还需完成约 832 行主审（N 剩余 161 行，加上 fit-pilot-60 的 671 行）。

在不改协议的前提下，下列替换都不能直接落地：

- 用 ChatGPT 5.6 sol 替换 Gemini 主审：ChatGPT 已是 Round 2 仲裁者，且 reviewer ID、角色、Prompt、导入器和已导入 H/D 记录都被 v2 锁定。
- 用本地 Qwen 替换 Gemini：Qwen2.5-7B-Instruct 是本实验的 AR / Reader，不能兼任 G0 审核者；协议也禁止 `allow_model_api` 和未登记 reviewer。
- 用 Kimi 网页版替换 Gemini：同样超出锁定的 `gemini_web` / `grok_cursor_ask` / `chatgpt_web` 三人组。

因此只能显式改协议，并且只改尚未导入的批次。

## 3. 方案比较与选择

比较过两种仍保留 ChatGPT 仲裁、并把 Gemini 剩余工作降到 20% 双评的方案：

| 方案 | Round 1 主审 | Round 1 双评 | Round 2 仲裁 | Gemini 剩余行数 |
|---|---|---|---|---|
| 方案一 | ChatGPT 全量 | Grok 20% | Gemini | 178 |
| 方案二 | Grok 4.7 全量 | Gemini 20% | ChatGPT | 178 |

两种方案的 Gemini 行数相同。方案二让 Gemini 做较短的独立双评，ChatGPT 继续担任已知 A/B 的仲裁者，避免把 Gemini 放到已知双方结果的仲裁位置。最终采用方案二。

## 4. 解决方案

新增协议 `gmem-ai-grok-gemini-chatgpt-v3`，只作用于尚未导入的四个批次：

- Grok 4.7（`grok_cursor_ask`，`primary`）主审当前视图全部 row_key，每段最多 10 行
- Gemini（`gemini_web`，`secondary`）复核锁定 20% 来源组，每段最多 20 行
- ChatGPT（`chatgpt_web`，`adjudicator`）继续 Round 2 仲裁，每段最多 10 行

保持不变的内容：

- 证据标准、span 规则、来源组锁、20% 双评比例
- 数据划分、G0 / G1 门槛、实验参数
- ChatGPT Prompt 文件 `chatgpt_adjudication.md` 及其 SHA
- 已导入 `inner-dev-H` / `inner-dev-D` 的 v2 回执、manifest、inbox 和验收路径

执行结果：

- 四个剩余批次已按 v3 重导；`row_key`、全量队列 SHA 和双评来源组锁与重导前一致
- 剩余工作量：Grok 主审 992 行，Gemini 双评 178 行
- 旧 `Save_temporarily/inner-dev-N_gemini.jsonl`（160 行）和 `inner-dev-N_grok.jsonl`（55 行）不能改角色后拼入 v3
- 审核相关测试：126 passed，1 skipped
- 官方 preflight 文件完整性 PASS；容量状态仍为 `CAPACITY_UNCERTIFIED`
- 未写 inbox，未导入新回传，未启动 Grok / Gemini / ChatGPT 审核

## 5. 当前批次状态

| 批次 | 协议 | 状态 | 说明 |
|---|---|---|---|
| inner-dev-H | v2 | IMPORTED | 保持原结果，不重做 |
| inner-dev-D | v2 | IMPORTED | 保持原结果，不重做 |
| inner-dev-N | v3 | PENDING | 需按新 zip / Prompt 重做 Round 1 |
| fit-pilot-60-D | v3 | PENDING | 需按新 zip / Prompt 做 Round 1 |
| fit-pilot-60-N | v3 | PENDING | 需按新 zip / Prompt 做 Round 1 |
| fit-pilot-60-H | v3 | PENDING | 需按新 zip / Prompt 做 Round 1 |

下一步从新的 v3 outbox 分别打开独立会话。Grok 使用 `grok.zip` 与 `grok_primary.md`；Gemini 使用 `gemini.zip` 与 `gemini_secondary.md`。两边都完成并导入后，才生成 ChatGPT packet。
