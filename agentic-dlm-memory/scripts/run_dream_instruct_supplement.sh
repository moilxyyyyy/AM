#!/usr/bin/env bash
# Dream-v0-Instruct-7B MemOps V2 supplement. Does not overwrite the original V2 runs.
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
export WANDB_PROJECT="${WANDB_PROJECT:-memops-v2-dream-instruct}"
export WANDB_MODE="${WANDB_MODE:-offline}"
export WANDB_DIR="${WANDB_DIR:-/data/lxy/agent_memory/agentic-dlm-memory/outputs/wandb}"
export WANDB_START_METHOD=thread
unset WANDB_BASE_URL
mkdir -p "$TMPDIR" "$WANDB_DIR" outputs/v2_experiments

ROOT=/data/lxy/agent_memory/agentic-dlm-memory
cd "$ROOT"
MODEL=/data/lxy/agent_memory/models/Dream-v0-Instruct-7B
SAMPLES=data/memops_train_v2/samples.jsonl
SMOKE=data/memops_train_v2_smoke
FULL=data/memops_train_v2/sft
AUDIT=outputs/v2_experiments/token_audit_dream_instruct.json
PREFLIGHT=outputs/v2_experiments/dream_instruct_preflight.json
LOCK=outputs/v2_experiments/locked_config_supplement_dream_instruct.json
ORIGINAL_LOCK=outputs/v2_experiments/locked_config.json
DREAM_BATCH="${DREAM_EVAL_BATCH:-32}"
EVAL_QUEUE=outputs/v2_experiments/dream_instruct_eval_queue.json
ORIGINAL_LOCK_SHA=$(sha256sum "$ORIGINAL_LOCK" | awk '{print $1}')

lr_tag() {
  python -c 'import sys; value=float(sys.argv[1]); print(f"{value:.0e}".replace("e-0","e-").replace("e+0","e+"))' "$1"
}

queue_eval() {
  local adapter="$1" samples="$2" split="$3" out="$4" steps="$5" seed="$6"
  python - "$EVAL_QUEUE" "$MODEL" "$adapter" "$samples" "$split" "$out" "$steps" "$seed" "$DREAM_BATCH" 512 <<'PY'
import json, sys
from pathlib import Path
path, model, adapter, samples, split, out, steps, seed, batch, max_new = sys.argv[1:]
jobs = json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else []
jobs.append({
    "writer": "dream",
    "model": model,
    "adapter": adapter or None,
    "samples": samples,
    "split": split,
    "out": out,
    "steps": int(steps),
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
python scripts/preflight_dream_instruct_supplement.py
python scripts/audit_memops_v2_tokens.py \
  --samples "$SAMPLES" \
  --dream "$MODEL" \
  --max-length 2048 \
  --out "$AUDIT"
python - "$AUDIT" <<'PY'
import json, sys
audit = json.load(open(sys.argv[1], encoding="utf-8"))
if audit["filtered"] or audit["truncated"] or audit["max_new_tokens"] != 512:
    raise SystemExit(f"token audit is not compatible with the shared budget: {audit['filtered']} {audit['truncated']} {audit['max_new_tokens']}")
full_max = max(block["full"]["max"] for block in audit["models"]["dream"].values())
if full_max > 2048:
    raise SystemExit(f"Dream Instruct sequence length {full_max} exceeds 2048")
print("dream instruct token audit ok", "full_max", full_max)
PY

echo "===== $(date -Is) smoke zero-shot ====="
rm -f "$EVAL_QUEUE"
queue_eval "" "$SMOKE/samples.jsonl" train outputs/generative_v2/supplement_dream_instruct/smoke/zero_shot 128 42
flush_evals

echo "===== $(date -Is) smoke training ====="
bash scripts/train_dream_v2.sh \
  --model "$MODEL" \
  --output-dir outputs/v2_training/supplement_dream_instruct/smoke/seed_42 \
  --data "$SMOKE/sft" --learning-rate 5e-5 --seed 42 --epochs 5 \
  --grad-accum 2 --per-device-batch-size 2 --expected-train 192 --expected-eval 192

echo "===== $(date -Is) smoke sft eval ====="
rm -f "$EVAL_QUEUE"
queue_eval outputs/v2_training/supplement_dream_instruct/smoke/seed_42/checkpoint-final \
  "$SMOKE/samples.jsonl" train outputs/generative_v2/supplement_dream_instruct/smoke/sft 128 42
flush_evals
python - <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from aggregate_memops_v2_runs import smoke_improved
base = json.loads(Path("outputs/generative_v2/supplement_dream_instruct/smoke/zero_shot/metrics.json").read_text())
tuned = json.loads(Path("outputs/generative_v2/supplement_dream_instruct/smoke/sft/metrics.json").read_text())
ok = smoke_improved(base, tuned)
report = {"improved": ok, "baseline": "dream_instruct_zero_shot_smoke"}
Path("outputs/v2_experiments/dream_instruct_smoke_gate.json").write_text(json.dumps(report, indent=2) + "\n")
print("smoke", "improved" if ok else "NOT improved")
if not ok:
    raise SystemExit("Dream Instruct smoke did not improve over its own zero-shot baseline")
PY

echo "===== $(date -Is) full learning-rate training ====="
for lr in 1e-5 2e-5 5e-5; do
  tag=$(lr_tag "$lr")
  bash scripts/train_dream_v2.sh \
    --model "$MODEL" \
    --output-dir "outputs/v2_training/supplement_dream_instruct/tuning/lr_${tag}/seed_42" \
    --data "$FULL" --learning-rate "$lr" --seed 42 --epochs 3 \
    --grad-accum 8 --per-device-batch-size 2 --expected-train 2000 --expected-eval 218
done

echo "===== $(date -Is) dev generation at 128 steps ====="
rm -f "$EVAL_QUEUE"
for lr in 1e-5 2e-5 5e-5; do
  tag=$(lr_tag "$lr")
  queue_eval "outputs/v2_training/supplement_dream_instruct/tuning/lr_${tag}/seed_42/checkpoint-final" \
    "$SAMPLES" dev "outputs/generative_v2/supplement_dream_instruct/dev/dream/lr_${tag}/seed_42" 128 42
done
flush_evals

BEST=$(python - <<'PY'
import sys
sys.path.insert(0, "scripts")
from aggregate_memops_v2_runs import choose_learning_rate, discover_dev_runs, format_lr
from pathlib import Path
dream, _qwen, _steps = discover_dev_runs(Path("outputs/generative_v2/supplement_dream_instruct/dev"))
print(format_lr(choose_learning_rate(dream)["learning_rate"]))
PY
)
echo "best dream instruct lr before step scan: $BEST"
rm -f "$EVAL_QUEUE"
for steps in 64 256; do
  queue_eval "outputs/v2_training/supplement_dream_instruct/tuning/lr_${BEST}/seed_42/checkpoint-final" \
    "$SAMPLES" dev "outputs/generative_v2/supplement_dream_instruct/dev/dream/lr_${BEST}/seed_42_steps_${steps}" "$steps" 42
done
flush_evals

if [[ ! -f "$LOCK" ]]; then
  python scripts/aggregate_memops_v2_supplement.py \
    --lock-dev-dir outputs/generative_v2/supplement_dream_instruct/dev \
    --audit "$AUDIT" \
    --preflight "$PREFLIGHT" \
    --lock-out "$LOCK" \
    --git-commit "$(git -C /data/lxy/agent_memory rev-parse HEAD)"
fi
DREAM_LR=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["learning_rate"])' "$LOCK")
DREAM_STEPS=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["dream_steps"])' "$LOCK")
DREAM_TAG=$(lr_tag "$DREAM_LR")
echo "locked dream instruct lr=$DREAM_TAG steps=$DREAM_STEPS"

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
reuse_seed42 "outputs/v2_training/supplement_dream_instruct/tuning/lr_${DREAM_TAG}/seed_42" \
  outputs/v2_training/supplement_dream_instruct/final/seed_42

echo "===== $(date -Is) remaining seeds ====="
for seed in 123 3407; do
  bash scripts/train_dream_v2.sh \
    --model "$MODEL" \
    --output-dir "outputs/v2_training/supplement_dream_instruct/final/seed_${seed}" \
    --data "$FULL" --learning-rate "$DREAM_LR" --seed "$seed" --epochs 3 \
    --grad-accum 8 --per-device-batch-size 2 --expected-train 2000 --expected-eval 218
done

echo "===== $(date -Is) held-out test ====="
rm -f "$EVAL_QUEUE"
for seed in 42 123 3407; do
  queue_eval "outputs/v2_training/supplement_dream_instruct/final/seed_${seed}/checkpoint-final" \
    "$SAMPLES" test "outputs/generative_v2/supplement_dream_instruct/test/seed_${seed}" "$DREAM_STEPS" "$seed"
done
HIST_STEPS=$(python -c 'import json; print(json.load(open("outputs/generative_v2/test/dream_instruct_zero_shot/run_config.json"))["steps"])')
if [[ "$HIST_STEPS" == "$DREAM_STEPS" ]]; then
  ZERO_DIR=outputs/generative_v2/test/dream_instruct_zero_shot
  echo "reusing original Dream Instruct zero-shot test at steps=$HIST_STEPS"
else
  ZERO_DIR=outputs/generative_v2/supplement_dream_instruct/test/zero_shot
  queue_eval "" "$SAMPLES" test "$ZERO_DIR" "$DREAM_STEPS" ""
  echo "original zero-shot used steps=$HIST_STEPS; generating a new one at steps=$DREAM_STEPS"
fi
flush_evals

python scripts/aggregate_memops_v2_supplement.py --zero-shot-dir "$ZERO_DIR" --n-boot 10000
python scripts/write_progress_3.py
NEW_LOCK_SHA=$(sha256sum "$ORIGINAL_LOCK" | awk '{print $1}')
if [[ "$NEW_LOCK_SHA" != "$ORIGINAL_LOCK_SHA" ]]; then
  echo "original locked_config.json changed" >&2
  exit 1
fi
echo "===== $(date -Is) dream instruct supplement complete ====="
