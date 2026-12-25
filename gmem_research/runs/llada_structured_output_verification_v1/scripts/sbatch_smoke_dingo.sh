#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:low:1
#SBATCH --time=00:40:00
#SBATCH -J dingo_smoke
#SBATCH -D /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
#SBATCH -o /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/smoke_dingo_%j.out
#SBATCH -e /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/smoke_dingo_%j.err

set -euo pipefail
echo "host=$(hostname) job=$SLURM_JOB_ID"
nvidia-smi
export MODEL_PATH=/data/lxy/agent_memory/models/LLaDA-8B-Instruct
export CONSTRAINT_MODE=unconstrained
export LOG_DIR=/data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/raw/smoke_dingo
export START_IDX=0
export END_IDX=2
bash /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/scripts/run_dingo_json.sh
