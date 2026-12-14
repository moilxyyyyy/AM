#!/usr/bin/env bash
# Dream-v0-Base-7B masked-diffusion LoRA SFT for MemOps V2.
# Does not modify third_party/dllm or scripts/train_dlm.sh.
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
DLLM=/data/lxy/agent_memory/third_party/dllm
MODEL=/data/lxy/agent_memory/models/Dream-v0-Base-7B
OUTPUT=""
DATA=""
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
OUTPUT=$(realpath -m "$OUTPUT")
DATA=$(realpath -m "$DATA")
MODEL=$(realpath -m "$MODEL")
mkdir -p /data/lxy/agent_memory/outputs/logs
python "$ROOT/scripts/patch_dllm_json.py" "$DLLM"
python "$ROOT/scripts/audit_memops_v2_tokens.py" \
  --sft-dir "$DATA" \
  --tokenizer dream \
  --dream "$MODEL" \
  --max-length "$MAX_LENGTH" \
  --expected-train "$EXPECTED_TRAIN" \
  --expected-eval "$EXPECTED_EVAL"

DECISION=$(python - "$OUTPUT" "$MODEL" "$DATA" "$LR" "$SEED" "$EPOCHS" "$BATCH" "$GRAD_ACCUM" "$GPUS" "$MAX_LENGTH" <<'PY'
import json, sys
from pathlib import Path
output, model, data, lr, seed, epochs, batch, accum, gpus, max_length = sys.argv[1:]
fingerprint = {
    "model_family": "dream",
    "model_path": str(Path(model).resolve()),
    "data_dir": str(Path(data).resolve()),
    "learning_rate": float(lr),
    "seed": int(seed),
    "epochs": float(epochs),
    "per_device_train_batch_size": int(batch),
    "gradient_accumulation_steps": int(accum),
    "num_gpus": int(gpus),
    "max_length": int(max_length),
    "lora_r": 16,
    "lora_alpha": 32,
    "lora_dropout": 0.05,
    "target_modules": "all-linear",
    "precision": "bf16",
    "optimizer": "adamw",
    "warmup_ratio": 0.03,
    "lr_scheduler_type": "cosine",
    "mask_prompt_loss": True,
    "truncation": "filter",
    "perbatch_cutoff": False,
    "resp_cutoff_ratio": 0.0,
    "objective": "masked discrete diffusion SFT",
}
path = Path(output)
if not path.exists():
    print("train")
    raise SystemExit(0)
manifest = path / "run_manifest.json"
checkpoint = path / "checkpoint-final"
weights = list(checkpoint.glob("adapter_model.safetensors")) + list(checkpoint.glob("adapter_model.bin"))
if manifest.exists() and weights:
    saved = json.loads(manifest.read_text(encoding="utf-8"))
    if saved.get("status") == "complete" and saved.get("fingerprint") == fingerprint:
        print("reuse")
        raise SystemExit(0)
log = path / "train.log"
if weights and log.exists() and "train_loss" in log.read_text(encoding="utf-8", errors="replace"):
    print("finalize")
    raise SystemExit(0)
print("refuse")
PY
)
if [[ "$DECISION" == "reuse" ]]; then
  echo "reusing complete run: $OUTPUT"
  exit 0
fi
if [[ "$DECISION" == "refuse" ]]; then
  echo "$OUTPUT exists and does not match this config; refusing to overwrite" >&2
  exit 1
fi

if [[ "$DECISION" == "finalize" ]]; then
  echo "finalizing completed checkpoint: $OUTPUT"
  LOG="$OUTPUT/train.log"
  PEAK=$(mktemp "$TMPDIR/dream-v2-peak-XXXXXX")
  echo 0 > "$PEAK"
  WATCH=""
else
LOG=$(mktemp "$TMPDIR/dream-v2-XXXXXX.log")
PEAK=$(mktemp "$TMPDIR/dream-v2-peak-XXXXXX")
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

set +e
cd "$DLLM"
accelerate launch \
  --config_file "$ROOT/configs/accelerate_ddp.yaml" \
  --num_processes "$GPUS" \
  examples/dream/sft.py \
  --model_name_or_path "$MODEL" \
  --dataset_args "$DATA" \
  --lora True \
  --target_modules all-linear \
  --r 16 \
  --lora_alpha 32 \
  --lora_dropout 0.05 \
  --max_length "$MAX_LENGTH" \
  --truncation filter \
  --mask_prompt_loss True \
  --perbatch_cutoff False \
  --resp_cutoff_ratio 0 \
  --num_train_epochs "$EPOCHS" \
  --learning_rate "$LR" \
  --warmup_ratio 0.03 \
  --lr_scheduler_type cosine \
  --per_device_train_batch_size "$BATCH" \
  --per_device_eval_batch_size "$BATCH" \
  --gradient_accumulation_steps "$GRAD_ACCUM" \
  --bf16 True \
  --report_to wandb \
  --run_name "$OUTPUT" \
  --logging_steps 5 \
  --eval_strategy epoch \
  --save_strategy epoch \
  --save_total_limit 2 \
  --overwrite_output_dir False \
  --seed "$SEED" \
  --output_dir "$OUTPUT" \
  2>&1 | tee "$LOG"
STATUS=${PIPESTATUS[0]}
set -e
if [[ -n "$WATCH" ]]; then
  kill "$WATCH" 2>/dev/null || true
  wait "$WATCH" 2>/dev/null || true
fi
mkdir -p "$OUTPUT"
cp "$LOG" "$OUTPUT/train.log"
if [[ "$STATUS" -ne 0 ]]; then
  echo "dream training failed with status $STATUS" >&2
  exit "$STATUS"
fi
fi

python - "$OUTPUT" "$MODEL" "$DATA" "$LR" "$SEED" "$EPOCHS" "$BATCH" "$GRAD_ACCUM" "$GPUS" "$MAX_LENGTH" "$EXPECTED_TRAIN" "$EXPECTED_EVAL" "$PEAK" "$ROOT" <<'PY'
import json, math, os, re, subprocess, sys
from pathlib import Path
(
    output, model, data, lr, seed, epochs, batch, accum, gpus, max_length,
    expected_train, expected_eval, peak_file, root,
) = sys.argv[1:]
out = Path(output)
log = (out / "train.log").read_text(encoding="utf-8", errors="replace").replace("\r", "\n")
examples = []
for line in log.splitlines():
    if "Num examples" in line and "=" in line:
        examples.append(int(line.split("=", 1)[1].strip().replace(",", "")))
train_seen = [int(value) for value in re.findall(r"Generating train split: (\d+) examples", log)]
eval_seen = [int(value) for value in re.findall(r"Generating test split: (\d+) examples", log)]
train_ok = int(expected_train) in examples or (train_seen and max(train_seen) == int(expected_train))
eval_ok = int(expected_eval) in examples or (eval_seen and max(eval_seen) == int(expected_eval))
state_files = [out / "trainer_state.json", *out.glob("checkpoint-*/trainer_state.json")]
state_files = [path for path in state_files if path.exists()]
if not state_files:
    raise SystemExit("trainer_state.json was not written")
state = json.loads(max(state_files, key=lambda path: path.stat().st_mtime).read_text(encoding="utf-8"))
if not train_ok or not eval_ok:
    expected_steps = math.ceil(int(expected_train) / (int(batch) * int(gpus) * int(accum))) * int(float(epochs))
    if state.get("global_step") != expected_steps:
        raise SystemExit(
            f"trainer example counts examples={examples} train_split={train_seen} eval_split={eval_seen} "
            f"do not include {expected_train} and {expected_eval}; "
            f"global_step={state.get('global_step')} expected_steps={expected_steps}"
        )
(out / "trainer_state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
for row in state.get("log_history", []):
    for key in ("loss", "eval_loss", "train_loss"):
        if key in row and not math.isfinite(float(row[key])):
            raise SystemExit(f"non-finite {key}")
checkpoint = out / "checkpoint-final"
weights = list(checkpoint.glob("adapter_model.safetensors")) + list(checkpoint.glob("adapter_model.bin"))
if not weights:
    raise SystemExit("checkpoint-final has no adapter weights")
trainable = all_params = None
for line in log.splitlines():
    if "trainable params" in line and "all params" in line:
        parts = line.replace(",", "")
        trainable = int(parts.split("trainable params:")[1].split("|")[0].strip())
        all_params = int(parts.split("all params:")[1].split("|")[0].strip())
runtime = train_loss = None
for row in reversed(state.get("log_history", [])):
    runtime = row.get("train_runtime", runtime)
    if train_loss is None and "train_loss" in row:
        train_loss = row["train_loss"]
if train_loss is None:
    found = re.findall(r"'train_loss': ([0-9.eE+-]+)", log)
    if found:
        train_loss = float(found[-1])
if runtime is None:
    found = re.findall(r"'train_runtime': ([0-9.eE+-]+)", log)
    if found:
        runtime = float(found[-1])
try:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
except Exception:
    commit = None
fingerprint = {
    "model_family": "dream",
    "model_path": str(Path(model).resolve()),
    "data_dir": str(Path(data).resolve()),
    "learning_rate": float(lr),
    "seed": int(seed),
    "epochs": float(epochs),
    "per_device_train_batch_size": int(batch),
    "gradient_accumulation_steps": int(accum),
    "num_gpus": int(gpus),
    "max_length": int(max_length),
    "lora_r": 16,
    "lora_alpha": 32,
    "lora_dropout": 0.05,
    "target_modules": "all-linear",
    "precision": "bf16",
    "optimizer": "adamw",
    "warmup_ratio": 0.03,
    "lr_scheduler_type": "cosine",
    "mask_prompt_loss": True,
    "truncation": "filter",
    "perbatch_cutoff": False,
    "resp_cutoff_ratio": 0.0,
    "objective": "masked discrete diffusion SFT",
}
manifest = {
    "status": "complete",
    "fingerprint": fingerprint,
    **fingerprint,
    "effective_batch_size": int(batch) * int(accum) * int(gpus),
    "git_commit": commit,
    "train_examples": int(expected_train),
    "eval_examples": int(expected_eval),
    "global_step": state.get("global_step"),
    "train_runtime_seconds": runtime,
    "train_loss": train_loss,
    "trainable_params": trainable,
    "all_params": all_params,
    "checkpoint": str(checkpoint),
    "peak_gpu_memory_mib": int(Path(peak_file).read_text().strip() or "0"),
    "wandb": {"project": os.environ.get("WANDB_PROJECT", "memops-v2"), "mode": os.environ.get("WANDB_MODE", "offline")},
}
(out / "training_config.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
(out / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": "complete", "global_step": state.get("global_step"), "train_loss": train_loss}))
PY
