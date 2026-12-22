# gmem_research

DLM as Generative Memory。当前研究主线为 v3.2；G0 evidence S 的审核制度按批次分别使用 v2 / v3，研究问题、数据划分、指标、门槛和停止规则仍以 v3.2 总设计为准。v2 入口仅保留兼容。本目录不读取旧的 MemOps 训练配置、adapter 或输出。

## 安装

```bash
cd /data/lxy/agent_memory/gmem_research
python -m venv .venv --system-site-packages
export TMPDIR=/data/lxy/agent_memory/gmem_research/.tmp
export PIP_CACHE_DIR=/data/lxy/agent_memory/gmem_research/.tmp/pip
.venv/bin/python -m pip install -e '.[test]'
```

虚拟环境能看见机器上已经安装的 PyTorch；新包只写入该环境，不修改共享 site-packages。模型只使用本地目录：

- `/data/lxy/agent_memory/models/Dream-v0-Instruct-7B`
- `/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct`
- `/data/lxy/agent_memory/models/bge-m3`

不要重新下载这些已有权重。

## 测试

```bash
.venv/bin/python -m pytest -q -m 'not gpu and not external'
.venv/bin/python -m pytest -q -m gpu
```

## 运行与恢复

长任务放在 tmux 中。训练配置里的 WandB 使用离线项目 `gmem-3.0`，目录为 `runs/wandb`。不要设置 `WANDB_BASE_URL`。

当前 Grok 迁移 run：

```bash
run_gmem() { .venv/bin/python -m gmem "$@" --config configs/v3/base.yaml --run v3_pilot42_reaudit_grok01; }
run_gmem doctor
run_gmem decide --gate G0
```

AlpsBench 公开 jsonl 若变回 LFS 指针，在 tmux 中运行：

```bash
python3 scripts/materialize_alps_public.py
```

该脚本只下载 examples、dev、validation 的 task1 和 task2，并用指针里的 SHA256 验收。

其余三个源：

```bash
bash scripts/fetch_remaining.sh
```

从中断处继续原有 pilot42 链路：

```bash
bash runs/pilot42/resume.sh
```

`G0` 或 `G1` 没有 PASS 时，`train` 会拒绝启动。`G2` 没有 PASS 时，validation 保持封存。 `--dry-run` 只检查命令结构，不写入正式分数。

## 当前阶段与 G0 审核制度

当前主线为 v3.2 G0/G1 复审。已导入的 inner-dev-H / inner-dev-D 保持 v2：Gemini 全量主审，Grok 4.7 做 20% 双评，ChatGPT 仲裁。尚未导入的 inner-dev-N 与 fit-pilot-60-D/N/H 使用 v3：

- Grok 4.7（`grok_cursor_ask`）：通过独立 Cursor Chat、Ask 模式和 500K Long Context，主审当前视图全部记录。
- Gemini 网页版（`gemini_web`）：复核锁定的 20% 来源组内全部记录。
- ChatGPT 网页版（`chatgpt_web`）：对同一双评子集逐行复核并最终仲裁。

D/N/H 视图必须分别使用独立队列和独立会话。Grok 必须在独立 Cursor Chat 中运行，不得使用主 Cursor 工程对话，也不得读取项目工作区中的其他文件。所有审核结果均为 AI 模型判断，不是人工审核或人类认证。

当前新 run 为 `v3_pilot42_reaudit_grok01`。旧 run `v3_pilot42_reaudit_ai01` 是 DeepSeek 协议历史记录，必须保持只读，不得导入 Grok 结果或覆盖。

当前代码实现范围仅为 G0 dev evidence S。label-null、validation 语义审核和 E4 QA 需要各自专用 schema、Prompt、导入器和门禁，继续保持 PENDING。正式模型审核结果尚未完整导入，G0 当前保持 HOLD；G0/G1 均 PASS 前不得启动正式训练。

## 关键文档

- `../HANDOFF.md`
- `../DLM_Generative_Memory_Research_Plan_v3.2.md`
- `../CURSOR_TASK_DLM_Generative_Memory_v3.2.md`
- `document/AI_REVIEW_PROTOCOL_GEMINI_GROK_CHATGPT_v2.md`
- `document/AI_REVIEW_PROTOCOL_GROK_GEMINI_CHATGPT_v3.md`
- `document/G0_REVIEW_PROTOCOL_CHANGE_v3_NOTE.md`
- `document/G0_AI_REVIEW_DEEPSEEK_TO_GROK_SECONDARY_v2_PLAN_NOTE_bak.md`
- `document/CURSOR_G0_AI_REVIEW_DEEPSEEK_TO_GROK_SECONDARY_v2_TASK_NOTE_bak.md`
- `document/CURSOR_GROK_REVIEWER_MIGRATION_CODE_TASK_v1_bak.md`
- `review_prompts/gemini_primary.md`
- `review_prompts/grok_secondary.md`
- `review_prompts/grok_primary.md`
- `review_prompts/gemini_secondary.md`
- `review_prompts/chatgpt_adjudication.md`

旧 DeepSeek 协议与 Prompt 仅作为历史文件保留，不用于新 run。
