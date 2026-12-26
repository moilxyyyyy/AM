#!/bin/bash
# Run official DINGO JSON-Mode experiment. Does not change decoding algorithm.
set -euo pipefail

ROOT=/data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
MODEL_PATH=${MODEL_PATH:?}
CONSTRAINT_MODE=${CONSTRAINT_MODE:?}
LOG_DIR=${LOG_DIR:-$ROOT/raw/dingo}
START_IDX=${START_IDX:-0}
END_IDX=${END_IDX:--1}

export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DISABLE_XET=1
export HF_HOME="${HF_HOME:-$ROOT/hf_home}"
export HF_CACHE="$HF_HOME"
export PYTHONPATH="$ROOT/vendor/DINGO/src:${PYTHONPATH:-}"

mkdir -p "$LOG_DIR" "$HF_HOME"

cd "$ROOT/vendor/DINGO/src"
"$ROOT/env/dingo/bin/python" main.py \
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
  --log_dir "$LOG_DIR" \
  --start_idx "$START_IDX" \
  --end_idx "$END_IDX"
