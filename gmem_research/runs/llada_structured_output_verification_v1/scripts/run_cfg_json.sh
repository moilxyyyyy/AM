#!/bin/bash
# Run official CFG constrained decoding on the JSON Schema set.
set -euo pipefail

ROOT=/data/lxy/agent_memory/gmem_research/runs/llada_structured_output_verification_v1
MODEL_NAME=${MODEL_NAME:?}
CONSTRAINED=${CONSTRAINED:?}
SEED=${SEED:-0}
OUTPUT_FILE=${OUTPUT_FILE:?}
LIMIT=${LIMIT:-1000}

export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DISABLE_XET=1
export HF_HOME="${HF_HOME:-$ROOT/hf_home}"
mkdir -p "$(dirname "$OUTPUT_FILE")" "$HF_HOME"

cd "$ROOT/vendor/constrained-diffusion"
"$ROOT/env/cfg/bin/python" -m constrained_diffusion.eval.dllm.generic_inference \
  --max-tokens 256 \
  --model_name "$MODEL_NAME" \
  --seed "$SEED" \
  --temp 0.2 \
  --dataset-name jsonschema \
  --steps 32 \
  --constrained "$CONSTRAINED" \
  --trace False \
  --limit "$LIMIT" \
  --output_file "$OUTPUT_FILE"
