# gmem_research

DLM as Generative Memory。当前研究协议与实验设计以仓库根目录的研究计划及 Cursor 任务书为准；v2 入口仅保留兼容。

## 安装

```bash
cd /data/lxy/agent_memory/gmem_research
python -m venv .venv --system-site-packages
export TMPDIR=/data/lxy/agent_memory/gmem_research/.tmp
export PIP_CACHE_DIR=/data/lxy/agent_memory/gmem_research/.tmp/pip
.venv/bin/python -m pip install -e '.[test]'
```

虚拟环境可使用机器上已有的 PyTorch；新包只写入该环境，不修改共享 site-packages。模型使用项目已有本地目录，不重新下载已有权重。

## 测试

```bash
.venv/bin/python -m pytest -q -m 'not gpu and not external'
.venv/bin/python -m pytest -q -m gpu
```

## 当前 G0 审核制度

协议：`gmem-ai-gemini-grok-chatgpt-v2`

- Gemini 网页版：`gemini_web`，全量主审。
- Grok 4.7：`grok_cursor_ask`，通过独立 Cursor Chat / Ask / 500K Long Context，复核锁定的 20% 来源组。
- ChatGPT 网页版：`chatgpt_web`，对双评子集逐行复核并最终仲裁。

D/N/H 必须分别使用独立队列和独立会话。Grok 不得使用主 Cursor 工程对话，也不得读取项目工作区的其他文件。所有审核结果均为 AI 模型判断，不是人工审核。

当前新 run 目标为 `v3_pilot42_reaudit_grok01`。旧 run `v3_pilot42_reaudit_ai01` 是 DeepSeek 协议历史记录，不得导入 Grok 结果或覆盖。

G0 evidence S 是当前协议唯一实现范围。label-null、validation 语义审核和 E4 QA 需要专用 schema 与导入器，继续 PENDING。没有完整导入 Gemini、Grok、ChatGPT 结果并满足原门槛前，G0 必须 HOLD；G0/G1 均 PASS 前不得正式训练。
