#!/usr/bin/env bash
# Qwen2.5-7B-Instruct causal LoRA SFT for MemOps V2.
set -euo pipefail
source /root/miniconda3/etc/profile.d/conda.sh
conda activate /data/lxy/conda_envs/diffusion_memory
export PIP_CACHE_DIR=/data/lxy/agent_memory/.cache/pip
export TMPDIR=/data/lxy/agent_memory/.tmp
export HF_HOME=/data/lxy/agent_memory/.cache/huggingface
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0,1}"
export TOKENIZERS_PARALLELISM=false
export PYTHONUNBUFFERED=1
export WANDB_PROJECT="${WANDB_PROJECT:-memops-v2}"
export WANDB_MODE="${WANDB_MODE:-offline}"
export WANDB_DIR="${WANDB_DIR:-/data/lxy/agent_memory/agentic-dlm-memory/outputs/wandb}"
export WANDB_START_METHOD=thread
unset WANDB_BASE_URL
mkdir -p "$TMPDIR" "$WANDB_DIR"

ROOT=/data/lxy/agent_memory/agentic-dlm-memory
MODEL=/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct
OUTPUT=""
DATA=""
SAMPLES=""
LR=""
SEED=42
EPOCHS=3
GRAD_ACCUM=8
BATCH=2
GPUS=2
MAX_LENGTH=2048
EXPECTED_TRAIN=""
EXPECTED_EVAL=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output-dir) OUTPUT="$2"; shift 2 ;;
    --data) DATA="$2"; shift 2 ;;
    --samples) SAMPLES="$2"; shift 2 ;;
    --learning-rate) LR="$2"; shift 2 ;;
    --seed) SEED="$2"; shift 2 ;;
    --epochs) EPOCHS="$2"; shift 2 ;;
    --grad-accum) GRAD_ACCUM="$2"; shift 2 ;;
    --per-device-batch-size) BATCH="$2"; shift 2 ;;
    --num-gpus) GPUS="$2"; shift 2 ;;
    --max-length) MAX_LENGTH="$2"; shift 2 ;;
    --expected-train) EXPECTED_TRAIN="$2"; shift 2 ;;
    --expected-eval) EXPECTED_EVAL="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 1 ;;
  esac
done

if [[ -z "$OUTPUT" || -z "$DATA" || -z "$LR" || -z "$EXPECTED_TRAIN" || -z "$EXPECTED_EVAL" ]]; then
  echo "missing required arguments" >&2
  exit 1
fi
python "$ROOT/scripts/audit_memops_v2_tokens.py" \
  --sft-dir "$DATA" \
  --tokenizer qwen \
  --qwen "$MODEL" \
  --max-length "$MAX_LENGTH" \
  --expected-train "$EXPECTED_TRAIN" \
  --expected-eval "$EXPECTED_EVAL"

LOG=$(mktemp "$TMPDIR/qwen-v2-XXXXXX.log")
PEAK=$(mktemp "$TMPDIR/qwen-v2-peak-XXXXXX")
echo 0 > "$PEAK"
python - "$PEAK" <<'PY' &
import sys, time, subprocess
from pathlib import Path
path = Path(sys.argv[1])
peak = 0
while True:
    try:
        text = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
        )
        used = max(int(line.strip()) for line in text.splitlines() if line.strip())
        peak = max(peak, used)
        path.write_text(str(peak))
    except Exception:
        pass
    time.sleep(20)
PY
WATCH=$!

SAMPLE_ARG=()
if [[ -n "$SAMPLES" ]]; then
  SAMPLE_ARG=(--samples "$SAMPLES")
fi
set +e
cd "$ROOT"
accelerate launch \
  --config_file "$ROOT/configs/accelerate_ddp.yaml" \
  --num_processes "$GPUS" \
  scripts/train_qwen_sft_v2.py \
  --model "$MODEL" \
  --data "$DATA" \
  --output-dir "$OUTPUT" \
  --learning-rate "$LR" \
  --seed "$SEED" \
  --epochs "$EPOCHS" \
  --per-device-batch-size "$BATCH" \
  --grad-accum "$GRAD_ACCUM" \
  --num-gpus "$GPUS" \
  --max-length "$MAX_LENGTH" \
  --expected-train "$EXPECTED_TRAIN" \
  --expected-eval "$EXPECTED_EVAL" \
  "${SAMPLE_ARG[@]}" \
  2>&1 | tee "$LOG"
STATUS=${PIPESTATUS[0]}
set -e
kill "$WATCH" 2>/dev/null || true
wait "$WATCH" 2>/dev/null || true
if [[ -d "$OUTPUT" ]]; then
  cp "$LOG" "$OUTPUT/train.log"
  python - "$OUTPUT" "$PEAK" <<'PY'
import json, sys
from pathlib import Path
out, peak = sys.argv[1:]
manifest_path = Path(out) / "run_manifest.json"
if not manifest_path.exists():
    raise SystemExit(0)
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
manifest["peak_gpu_memory_mib"] = int(Path(peak).read_text().strip() or "0")
text = json.dumps(manifest, indent=2) + "\n"
manifest_path.write_text(text, encoding="utf-8")
(Path(out) / "training_config.json").write_text(text, encoding="utf-8")
PY
fi
if [[ "$STATUS" -ne 0 ]]; then
  echo "qwen training failed with status $STATUS" >&2
  exit "$STATUS"
fi
