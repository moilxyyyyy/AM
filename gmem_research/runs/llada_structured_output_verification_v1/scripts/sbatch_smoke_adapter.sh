#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:low:1
#SBATCH --time=00:30:00
#SBATCH -J adp_smoke
#SBATCH -D /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
#SBATCH -o /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/smoke_adapter_%j.out
#SBATCH -e /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/smoke_adapter_%j.err

set -euo pipefail
ROOT=/data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
nvidia-smi -L
export PYTHONPATH="$ROOT/vendor/DINGO/src:${PYTHONPATH:-}"
export DINGO_ADAPTER_PATH=/data/lxy/agent_memory/gmem_research/runs/v3_h_exploratory_01/train/illada_v1/adapter
cd "$ROOT/vendor/DINGO/src"
"$ROOT/env/illada/bin/python" main.py \
  --dataset json_mode \
  --model /data/lxy/agent_memory/models/iLLaDA-8B-Instruct \
  --write_file True \
  --overwrite_results True \
  --constraint_mode unconstrained \
  --steps 64 --gen_length 128 --block_length 128 \
  --num_shots 4 --do_cot True --enable_oppurtunistic True \
  --log_dir "$ROOT/raw/smoke_adapter_v1" \
  --start_idx 0 --end_idx 2
