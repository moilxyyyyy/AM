#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:mid:1
#SBATCH -J cfg_llada
#SBATCH -D /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
#SBATCH -o /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/cfg_llada_%x_%j.out
#SBATCH -e /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/cfg_llada_%x_%j.err

set -euo pipefail
echo "host=$(hostname) job=$SLURM_JOB_ID constrained=${CONSTRAINED}"
nvidia-smi -L
export CFG_MODEL_PATH=/data/lxy/agent_memory/models/LLaDA-8B-Instruct
export MODEL_NAME=GSAI-ML/LLaDA-8B-Instruct
export OUTPUT_FILE=${OUTPUT_FILE:?}
bash /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/scripts/run_cfg_json.sh
