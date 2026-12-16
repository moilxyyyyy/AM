# gmem_research

DLM as Generative Memory，协议 `gmem-2.0`。这个目录不读取旧的 MemOps 训练配置、adapter 或输出。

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

长任务放在 tmux 里。训练配置里的 WandB 是离线项目 `gmem-2.0`，目录 `runs/wandb`。不要设置 `WANDB_BASE_URL`。

```bash
run_gmem() { .venv/bin/python -m gmem "$@" --config configs/base.yaml --run pilot42; }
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

E0 已完成，记录在 `runs/pilot42/E0/audit.md`。选中的容量在 `runs/pilot42/locks/capacity.json`。正式训练还没有开始。
