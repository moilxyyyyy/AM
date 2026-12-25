#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:mid:1
#SBATCH -J cfg_model
#SBATCH -D /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
#SBATCH -o /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/cfg_%x_%j.out
#SBATCH -e /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/logs/cfg_%x_%j.err

set -euo pipefail
echo "host=$(hostname) job=$SLURM_JOB_ID constrained=${CONSTRAINED} model=${CFG_MODEL_PATH}"
nvidia-smi -L
export MODEL_NAME=GSAI-ML/LLaDA-8B-Instruct
export OUTPUT_FILE=${OUTPUT_FILE:?}
export CFG_MODEL_PATH=${CFG_MODEL_PATH:?}
bash /data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1/scripts/run_cfg_json.sh
