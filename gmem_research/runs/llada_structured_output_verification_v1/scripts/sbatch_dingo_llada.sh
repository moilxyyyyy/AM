#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:mid:1
#SBATCH -J dingo_llada
#SBATCH -D /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
#SBATCH -o /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/dingo_llada_%x_%j.out
#SBATCH -e /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/dingo_llada_%x_%j.err

set -euo pipefail
echo "host=$(hostname) job=$SLURM_JOB_ID mode=${CONSTRAINT_MODE}"
nvidia-smi -L
export MODEL_PATH=/data/lxy/agent_memory/models/LLaDA-8B-Instruct
export LOG_DIR=/data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/raw/dingo
bash /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/scripts/run_dingo_json.sh
