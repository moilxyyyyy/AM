#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:mid:1
#SBATCH -J dingo_adp
#SBATCH -D /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
#SBATCH -o /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/dingo_adp_%x_%j.out
#SBATCH -e /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/dingo_adp_%x_%j.err

set -euo pipefail
echo "host=$(hostname) job=$SLURM_JOB_ID mode=${CONSTRAINT_MODE} adapter=${DINGO_ADAPTER_PATH}"
nvidia-smi -L
ROOT=/data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
export MODEL_PATH=/data/lxy/agent_memory/models/iLLaDA-8B-Instruct
export LOG_DIR=${LOG_DIR:?}
export DINGO_ADAPTER_PATH=${DINGO_ADAPTER_PATH:?}
export PYTHONPATH="$ROOT/vendor/DINGO/src:${PYTHONPATH:-}"
cd "$ROOT/vendor/DINGO/src"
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
