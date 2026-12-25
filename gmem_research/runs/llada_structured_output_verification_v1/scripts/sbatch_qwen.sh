#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:mid:1
#SBATCH -J qwen_json
#SBATCH -D /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
#SBATCH -o /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/qwen_%x_%j.out
#SBATCH -e /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/qwen_%x_%j.err

set -euo pipefail
ROOT=/data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
nvidia-smi -L
DATASET=${DATASET:?}
MAX_NEW=${MAX_NEW:?}
TEMP=${TEMP:-0.0}
OUT=${OUT:?}
"$ROOT/env/cfg/bin/python" "$ROOT/scripts/run_qwen_json.py" \
  --dataset "$DATASET" \
  --model /data/lxy/agent_memory/models/Qwen2.5-7B-Instruct \
  --output "$OUT" \
  --max-new-tokens "$MAX_NEW" \
  --temperature "$TEMP"
