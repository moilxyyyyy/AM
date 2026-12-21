# 纠错轮次与现有导入器兼容说明

现有协议 `gmem-ai-gemini-grok-chatgpt-v2` 和导入器 **没有** 独立的证据纠错轮次。

导入器对 Gemini / Grok 的硬性要求：

- `round` 必须等于 `1`。`round=2` 只用于 ChatGPT 仲裁。
- `prompt_sha256` 必须等于原始 `manifest.prompt_sha256`，即 `gemini_primary.md` / `grok_secondary.md` 的 SHA。
- `queue_sha256` 必须等于原始 reviewer queue SHA。
- 导入文件必须覆盖完整 row_key 集合：Gemini 266 行，Grok 39 行。单独的 1 行或 8 行纠错结果不能直接 import。
- `_verify_export_hashes()` 要求当前 `review_prompts/*.md` 仍与导出时 manifest 一致。因此原始 Prompt 文件不得改写。
- `submitted_at` 仍被导入器要求为带时区的 ISO-8601。本轮不伪造该字段。

兼容方案（不改代码）：

1. 纠错 Prompt 单独保存，其 SHA 只写入纠错包 `package_manifest.json`，作为审计链，不写入待导入记录。
2. 模型返回的纠错记录继续使用原始 `prompt_sha256`、原始 `queue_sha256`、`round=1`、原 reviewer 身份。
3. 纠错结果单独保存，不覆盖原始 `gemini.jsonl` / `grok.jsonl`。
4. 研究者确认后，再生成合并副本：只替换这 1 条 Gemini 和 8 条 Grok 记录，其余行保持原样。
5. 合并副本通过完整预检后，才能进入 inbox 并 import。
6. 原始提交、纠错包、纠错返回、合并副本的 SHA256 一并保留。

本轮只准备材料，不执行合并、import、ChatGPT packet 或 G0 decide。
