# gmem_research

DLM as Generative Memory，当前主研究协议为 `gmem-3.0`；v2 入口仅保留兼容。这个目录不读取旧的 MemOps 训练配置、adapter 或输出。

## 安装

```bash
cd /data/lxy/agent_memory/gmem_research
python -m venv .venv --system-site-packages
export TMPDIR=/data/lxy/agent_memory/gmem_research/.tmp
export PIP_CACHE_DIR=/data/lxy/agent_memory/gmem_research/.tmp/pip
.venv/bin/python -m pip install -e '.[test]'
```

虚拟环境能看见机器上已经装好的 PyTorch，但新的包只写进这个环境，不改共享 site-packages。模型只用本地目录：

- `/data/lxy/agent_memory/models/Dream-v0-Instruct-7B`
- `/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct`
- `/data/lxy/agent_memory/models/bge-m3`

不要重新下载这些权重。

## 测试

```bash
.venv/bin/python -m pytest -q -m 'not gpu and not external'
```

## 运行与恢复

长任务放在 tmux 里。训练配置里的 WandB 是离线项目 `gmem-3.0`，目录 `runs/wandb`。不要设置 `WANDB_BASE_URL`。

```bash
run_gmem() { .venv/bin/python -m gmem "$@" --config configs/v3/base.yaml --run v3_pilot42_reaudit_ai01; }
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

从中断处继续整条链路：

```bash
bash runs/pilot42/resume.sh
```

`G0` 或 `G1` 没有 PASS 时，`train` 会拒绝启动。`G2` 没有 PASS 时，validation 保持封存。`--dry-run` 只检查命令结构，不写入正式分数。

## 当前阶段

当前主线为 v3.2 G0/G1 复审。G0 evidence S 使用 Gemini 全量主审、DeepSeek 锁定 20% 来源组独立双评、ChatGPT 对双评子集逐行复核并最终仲裁。D/N/H 视图必须分别使用独立队列和网页会话。

本轮代码实现范围仅为 G0 dev evidence S。label-null、validation 语义审核和 E4 QA 需要各自专用 schema 与导入器，当前保持 PENDING。模型审核未完整导入且原有 G0/G1 条件未全部满足前，不启动正式训练。

详见：
- document/AI_REVIEW_PROTOCOL_GEMINI_DEEPSEEK_CHATGPT_v1.md
- review_prompts/gemini_primary.md
- review_prompts/deepseek_secondary.md
- review_prompts/chatgpt_adjudication.md
- 仓库根目录 CURSOR_AI_REVIEW_CODE_TASK_v1.md
