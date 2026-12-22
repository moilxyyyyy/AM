# `submitted_at` 原始回传字段统一规则（v3）

**适用范围：** Grok primary、Gemini secondary、ChatGPT adjudication，以及所有 v3 纠错、合并和导入回合。

## 唯一规则

`submitted_at` 是 AI reviewer 实际生成的原始回传字段，不是由操作者补造的系统时间，也不是审核结论的真实性证明。

- 原样保留模型实际输出的 JSON 值，包括 ISO-8601 时间字符串、模型生成的占位文字、空字符串、`null`，以及模型实际输出的其他合法 JSON 值。
- 不解析时间、不校验格式或真实性、不做时区转换、不标准化、不替换、不补填。
- 不得因为值是占位文字、空字符串或 `null` 而拒绝审核结果或阻断导入。
- 操作者不得把占位文字改成时间，也不得把 `null` 改成估计值。
- 纠错和合并只按各自授权字段处理；不得借纠错之名改写原始提交中的 `submitted_at`。
- 既有 JSONL 行结构仍按对应 schema 验收；本政策不改变 reviewer 身份、角色、round、prompt/queue/packet SHA、决策枚举或证据引用校验。

## 与旧 Prompt 的关系

任何旧 Prompt 中“由操作者填写真实 UTC 时间”“占位符必须拒绝”或同类要求，均由本规则覆盖。执行 reviewer 或 correction 会话时，必须把本文件与对应 Prompt 一并提供。本文件只统一元数据字段的保留方式，不改变审核判断标准。

## 已有批次

已提交的 Grok/Gemini 原始回传、纠错返回、候选文件和 manifest 均保持原样。不得为统一规则而回填或重写历史值，也不得重算既有批次的 prompt/queue SHA。
