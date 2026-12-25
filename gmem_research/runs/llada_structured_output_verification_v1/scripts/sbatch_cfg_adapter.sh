#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:mid:1
#SBATCH -J cfg_adp
#SBATCH -D /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
#SBATCH -o /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/cfg_adp_%x_%j.out
#SBATCH -e /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/cfg_adp_%x_%j.err

set -euo pipefail
echo "host=$(hostname) job=$SLURM_JOB_ID constrained=${CONSTRAINED} adapter=${CFG_ADAPTER_PATH}"
nvidia-smi -L
export MODEL_NAME=GSAI-ML/LLaDA-8B-Instruct
export CFG_MODEL_PATH=/data/lxy/agent_memory/models/iLLaDA-8B-Instruct
export CFG_ADAPTER_PATH=${CFG_ADAPTER_PATH:?}
export OUTPUT_FILE=${OUTPUT_FILE:?}
export CONSTRAINED=${CONSTRAINED:?}
bash /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/scripts/run_cfg_json.sh
