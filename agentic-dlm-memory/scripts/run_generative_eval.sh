#!/usr/bin/env bash
# Stage 1-2 generative eval. One writer per process so the two GPUs stay separate.
set -euo pipefail
source /root/miniconda3/etc/profile.d/conda.sh
conda activate /data/lxy/conda_envs/diffusion_memory
export HF_HOME=/data/lxy/agent_memory/.cache/huggingface
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
export PYTHONUNBUFFERED=1
cd /data/lxy/agent_memory/agentic-dlm-memory
exec python scripts/run_generative_eval.py "$@"
