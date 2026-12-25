#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:mid:1
#SBATCH -J dingo_illada
#SBATCH -D /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
#SBATCH -o /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/dingo_illada_%x_%j.out
#SBATCH -e /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/dingo_illada_%x_%j.err

set -euo pipefail
echo "host=$(hostname) job=$SLURM_JOB_ID mode=${CONSTRAINT_MODE}"
nvidia-smi -L
ROOT=/data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
export MODEL_PATH=/data/lxy/agent_memory/models/iLLaDA-8B-Instruct
export LOG_DIR=$ROOT/raw/dingo_illada
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DISABLE_XET=1
export PYTHONPATH="$ROOT/vendor/DINGO/src:${PYTHONPATH:-}"
cd "$ROOT/vendor/DINGO/src"
# Official DINGO LLaDA pin transformers==4.38.2 cannot load iLLaDA; this arm uses 4.52.2.
"$ROOT/env/illada/bin/python" main.py \
  --dataset json_mode \
  --model "$MODEL_PATH" \
  --write_file True \
  --overwrite_results False \
  --constraint_mode "$CONSTRAINT_MODE" \
  --steps 64 \
  --gen_length 128 \
  --block_length 128 \
  --num_shots 4 \
  --do_cot True \
  --enable_oppurtunistic True \
  --log_dir "$LOG_DIR"
