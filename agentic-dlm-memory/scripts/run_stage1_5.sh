#!/usr/bin/env bash
# Stage 1-3 冒烟评测。Stage 4/5 在文本 DLM 还没有增益之前不启动。
set -euo pipefail
source /root/miniconda3/etc/profile.d/conda.sh
conda activate /data/lxy/conda_envs/diffusion_memory
export HF_HOME=/data/lxy/agent_memory/.cache/huggingface
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
ROOT=/data/lxy/agent_memory/agentic-dlm-memory
cd "$ROOT"
python scripts/build_memops_data.py --trajectories 1000 --seed 42
python scripts/run_stages.py --split dev --out outputs/memops_dev
python scripts/run_stages.py --split test --out outputs/memops_test
python scripts/analyze_results.py outputs/memops_dev/metrics.json
echo "Stage 4 latent memory: closed until text DLM beats the AR baseline."
echo "Stage 5 agent benchmarks: not started in this smoke run."
