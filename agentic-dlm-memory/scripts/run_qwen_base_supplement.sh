#!/usr/bin/env bash
# Qwen2.5-7B base MemOps V2 supplement. Does not overwrite Instruct, Dream, or earlier reports.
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
export PYTHONPATH=src
export WANDB_PROJECT="${WANDB_PROJECT:-memops-v2-qwen-base}"
export WANDB_MODE="${WANDB_MODE:-offline}"
export WANDB_DIR="${WANDB_DIR:-/data/lxy/agent_memory/agentic-dlm-memory/outputs/wandb}"
export WANDB_START_METHOD=thread
unset WANDB_BASE_URL
mkdir -p "$TMPDIR" "$WANDB_DIR" outputs/v2_experiments

ROOT=/data/lxy/agent_memory/agentic-dlm-memory
cd "$ROOT"
MODEL=/data/lxy/agent_memory/models/Qwen2.5-7B
SAMPLES=data/memops_train_v2/samples.jsonl
SMOKE=data/memops_train_v2_smoke
FULL=data/memops_train_v2/sft
AUDIT=outputs/v2_experiments/token_audit_qwen_base.json
PREFLIGHT=outputs/v2_experiments/qwen_base_preflight.json
LOCK=outputs/v2_experiments/locked_config_supplement_qwen_base.json
ORIGINAL_LOCK=outputs/v2_experiments/locked_config.json
QWEN_BATCH="${QWEN_EVAL_BATCH:-64}"
EVAL_QUEUE=outputs/v2_experiments/qwen_base_eval_queue.json
ORIGINAL_LOCK_SHA=$(sha256sum "$ORIGINAL_LOCK" | awk '{print $1}')

lr_tag() {
  python -c 'import sys; value=float(sys.argv[1]); print(f"{value:.0e}".replace("e-0","e-").replace("e+0","e+"))' "$1"
}

queue_eval() {
  local adapter="$1" samples="$2" split="$3" out="$4" seed="$5"
  python - "$EVAL_QUEUE" "$MODEL" "$adapter" "$samples" "$split" "$out" "$seed" "$QWEN_BATCH" 512 <<'PY'
import json, sys
from pathlib import Path
path, model, adapter, samples, split, out, seed, batch, max_new = sys.argv[1:]
jobs = json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else []
jobs.append({
    "writer": "qwen",
    "model": model,
    "adapter": adapter or None,
    "samples": samples,
    "split": split,
    "out": out,
    "steps": 128,
    "seed": int(seed) if seed else None,
    "batch": int(batch),
    "max_new_tokens": int(max_new),
})
Path(path).write_text(json.dumps(jobs, indent=2) + "\n", encoding="utf-8")
PY
}

flush_evals() {
  if [[ ! -f "$EVAL_QUEUE" ]]; then
    return
  fi
  python scripts/run_parallel_evals.py --jobs "$EVAL_QUEUE"
  rm -f "$EVAL_QUEUE"
}

echo "===== $(date -Is) preflight ====="
python scripts/preflight_qwen_base_supplement.py
python scripts/audit_memops_v2_tokens.py \
  --samples "$SAMPLES" \
  --qwen "$MODEL" \
  --max-length 2048 \
  --out "$AUDIT"
python - "$AUDIT" <<'PY'
import json, sys
audit = json.load(open(sys.argv[1], encoding="utf-8"))
qwen = audit["models"]["qwen"]
full_max = max(block["full"]["max"] for block in qwen.values())
target_max = max(block["target"]["max"] for block in qwen.values())
if audit["filtered"] or audit["truncated"] or audit["max_new_tokens"] != 512 or full_max > 2048 or target_max > 512:
    raise SystemExit(f"qwen base token audit is incompatible: full={full_max} target={target_max} budget={audit['max_new_tokens']}")
print("qwen base token audit ok", "full_max", full_max, "target_max", target_max)
PY

echo "===== $(date -Is) smoke zero-shot ====="
rm -f "$EVAL_QUEUE"
queue_eval "" "$SMOKE/samples.jsonl" train outputs/generative_v2/supplement_qwen_base/smoke/zero_shot 42
flush_evals

echo "===== $(date -Is) smoke training ====="
bash scripts/train_qwen_v2.sh \
  --model "$MODEL" \
  --output-dir outputs/v2_training/supplement_qwen_base/smoke/seed_42 \
  --data "$SMOKE/sft" --samples "$SMOKE/samples.jsonl" \
  --learning-rate 5e-5 --seed 42 --epochs 5 \
  --grad-accum 2 --per-device-batch-size 2 --expected-train 192 --expected-eval 192

echo "===== $(date -Is) smoke sft eval ====="
rm -f "$EVAL_QUEUE"
queue_eval outputs/v2_training/supplement_qwen_base/smoke/seed_42/checkpoint-final \
  "$SMOKE/samples.jsonl" train outputs/generative_v2/supplement_qwen_base/smoke/sft 42
flush_evals
python - <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from aggregate_memops_v2_runs import smoke_improved
base = json.loads(Path("outputs/generative_v2/supplement_qwen_base/smoke/zero_shot/metrics.json").read_text())
tuned = json.loads(Path("outputs/generative_v2/supplement_qwen_base/smoke/sft/metrics.json").read_text())
ok = smoke_improved(base, tuned)
Path("outputs/v2_experiments/qwen_base_smoke_gate.json").write_text(json.dumps({"improved": ok}, indent=2) + "\n")
print("smoke", "improved" if ok else "NOT improved")
if not ok:
    raise SystemExit("Qwen Base smoke did not improve over its own zero-shot baseline")
PY

echo "===== $(date -Is) full learning-rate training ====="
for lr in 1e-5 2e-5 5e-5; do
  tag=$(lr_tag "$lr")
  bash scripts/train_qwen_v2.sh \
    --model "$MODEL" \
    --output-dir "outputs/v2_training/supplement_qwen_base/tuning/lr_${tag}/seed_42" \
    --data "$FULL" --samples "$SAMPLES" --learning-rate "$lr" --seed 42 --epochs 3 \
    --grad-accum 8 --per-device-batch-size 2 --expected-train 2000 --expected-eval 218
done

echo "===== $(date -Is) dev generation ====="
rm -f "$EVAL_QUEUE"
for lr in 1e-5 2e-5 5e-5; do
  tag=$(lr_tag "$lr")
  queue_eval "outputs/v2_training/supplement_qwen_base/tuning/lr_${tag}/seed_42/checkpoint-final" \
    "$SAMPLES" dev "outputs/generative_v2/supplement_qwen_base/dev/qwen/lr_${tag}/seed_42" 42
done
flush_evals

if [[ ! -f "$LOCK" ]]; then
  python scripts/aggregate_memops_v2_qwen_base.py \
    --lock-dev-dir outputs/generative_v2/supplement_qwen_base/dev \
    --audit "$AUDIT" \
    --preflight "$PREFLIGHT" \
    --lock-out "$LOCK" \
    --git-commit "$(git -C /data/lxy/agent_memory rev-parse HEAD)"
fi
QWEN_LR=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["learning_rate"])' "$LOCK")
QWEN_TAG=$(lr_tag "$QWEN_LR")
echo "locked qwen base lr=$QWEN_TAG"

reuse_seed42() {
  local src="$1" dst="$2"
  if [[ -f "$dst/run_manifest.json" ]]; then
    return
  fi
  mkdir -p "$dst"
  cp -a "$src/checkpoint-final" "$src/training_config.json" "$src/trainer_state.json" "$src/train.log" "$src/run_manifest.json" "$dst/"
  python - "$dst" "$src" <<'PY'
import json, sys
from pathlib import Path
dst, src = sys.argv[1:]
path = Path(dst) / "run_manifest.json"
manifest = json.loads(path.read_text(encoding="utf-8"))
manifest["reused_from"] = src
path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
PY
}
reuse_seed42 "outputs/v2_training/supplement_qwen_base/tuning/lr_${QWEN_TAG}/seed_42" \
  outputs/v2_training/supplement_qwen_base/final/seed_42

echo "===== $(date -Is) remaining seeds ====="
for seed in 123 3407; do
  bash scripts/train_qwen_v2.sh \
    --model "$MODEL" \
    --output-dir "outputs/v2_training/supplement_qwen_base/final/seed_${seed}" \
    --data "$FULL" --samples "$SAMPLES" --learning-rate "$QWEN_LR" --seed "$seed" --epochs 3 \
    --grad-accum 8 --per-device-batch-size 2 --expected-train 2000 --expected-eval 218
done

echo "===== $(date -Is) held-out test ====="
rm -f "$EVAL_QUEUE"
for seed in 42 123 3407; do
  queue_eval "outputs/v2_training/supplement_qwen_base/final/seed_${seed}/checkpoint-final" \
    "$SAMPLES" test "outputs/generative_v2/supplement_qwen_base/test/seed_${seed}" "$seed"
done
queue_eval "" "$SAMPLES" test outputs/generative_v2/supplement_qwen_base/test/zero_shot ""
flush_evals

python scripts/aggregate_memops_v2_qwen_base.py \
  --zero-shot-dir outputs/generative_v2/supplement_qwen_base/test/zero_shot \
  --n-boot 10000
python scripts/write_progress_4.py
NEW_LOCK_SHA=$(sha256sum "$ORIGINAL_LOCK" | awk '{print $1}')
if [[ "$NEW_LOCK_SHA" != "$ORIGINAL_LOCK_SHA" ]]; then
  echo "original locked_config.json changed" >&2
  exit 1
fi
echo "===== $(date -Is) qwen base supplement complete ====="
