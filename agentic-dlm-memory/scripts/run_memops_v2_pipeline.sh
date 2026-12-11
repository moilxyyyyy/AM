#!/usr/bin/env bash
# Sequential MemOps V2 smoke, dev selection, and held-out test.
# One 7B training job at a time. Safe to re-run: completed runs are reused.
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
export WANDB_PROJECT="${WANDB_PROJECT:-memops-v2}"
export WANDB_MODE="${WANDB_MODE:-offline}"
export WANDB_DIR="${WANDB_DIR:-/data/lxy/agent_memory/agentic-dlm-memory/outputs/wandb}"
unset WANDB_BASE_URL
mkdir -p "$TMPDIR" "$WANDB_DIR" outputs/v2_experiments
rm -f outputs/v2_experiments/eval_queue.json

ROOT=/data/lxy/agent_memory/agentic-dlm-memory
cd "$ROOT"
DREAM=/data/lxy/agent_memory/models/Dream-v0-Base-7B
INSTRUCT=/data/lxy/agent_memory/models/Dream-v0-Instruct-7B
QWEN=/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct
SAMPLES=data/memops_train_v2/samples.jsonl
SMOKE=data/memops_train_v2_smoke
FULL=data/memops_train_v2/sft
AUDIT=outputs/v2_experiments/token_audit.json
LOCK=outputs/v2_experiments/locked_config.json
DREAM_BATCH="${DREAM_EVAL_BATCH:-32}"
QWEN_BATCH="${QWEN_EVAL_BATCH:-16}"

lr_tag() {
  python -c 'import sys; value=float(sys.argv[1]); print(f"{value:.0e}".replace("e-0","e-").replace("e+0","e+"))' "$1"
}

EVAL_QUEUE=outputs/v2_experiments/eval_queue.json

queue_eval() {
  local writer="$1" model="$2" adapter="$3" samples="$4" split="$5" out="$6" steps="$7" seed="$8"
  local batch="$DREAM_BATCH"
  if [[ "$writer" == "qwen" ]]; then
    batch="$QWEN_BATCH"
  fi
  python - "$EVAL_QUEUE" "$writer" "$model" "$adapter" "$samples" "$split" "$out" "$steps" "$seed" "$batch" "$MAX_NEW" <<'PY'
import json, sys
from pathlib import Path
path, writer, model, adapter, samples, split, out, steps, seed, batch, max_new = sys.argv[1:]
jobs = json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else []
jobs.append({
    "writer": writer,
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

run_eval() {
  queue_eval "$@"
  flush_evals
}

echo "===== $(date -Is) prepare and audit ====="
python scripts/prepare_memops_v2_smoke.py --seed 42 --n-per-task 96
python scripts/audit_memops_v2_tokens.py --samples "$SAMPLES" --max-length 2048 --out "$AUDIT"
MAX_NEW=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["max_new_tokens"])' "$AUDIT")
echo "shared max_new_tokens=$MAX_NEW"

echo "===== $(date -Is) step 6 smoke training ====="
bash scripts/train_dream_v2.sh \
  --output-dir outputs/v2_training/smoke/dream/seed_42 \
  --data "$SMOKE/sft" --learning-rate 5e-5 --seed 42 --epochs 5 \
  --grad-accum 2 --per-device-batch-size 2 --expected-train 192 --expected-eval 192
bash scripts/train_qwen_v2.sh \
  --output-dir outputs/v2_training/smoke/qwen/seed_42 \
  --data "$SMOKE/sft" --samples "$SMOKE/samples.jsonl" \
  --learning-rate 5e-5 --seed 42 --epochs 5 \
  --grad-accum 2 --per-device-batch-size 2 --expected-train 192 --expected-eval 192

echo "===== $(date -Is) step 6 smoke generation ====="
run_eval dream "$DREAM" "" "$SMOKE/samples.jsonl" train outputs/generative_v2/smoke/dream_base 128 42
run_eval dream "$DREAM" outputs/v2_training/smoke/dream/seed_42/checkpoint-final "$SMOKE/samples.jsonl" train outputs/generative_v2/smoke/dream_sft 128 42
run_eval qwen "$QWEN" "" "$SMOKE/samples.jsonl" train outputs/generative_v2/smoke/qwen_base 128 42
run_eval qwen "$QWEN" outputs/v2_training/smoke/qwen/seed_42/checkpoint-final "$SMOKE/samples.jsonl" train outputs/generative_v2/smoke/qwen_sft 128 42
python - <<'PY'
import json, sys
sys.path.insert(0, "scripts")
from aggregate_memops_v2_runs import smoke_improved
from pathlib import Path
pairs = [
    ("dream", "outputs/generative_v2/smoke/dream_base/metrics.json", "outputs/generative_v2/smoke/dream_sft/metrics.json"),
    ("qwen", "outputs/generative_v2/smoke/qwen_base/metrics.json", "outputs/generative_v2/smoke/qwen_sft/metrics.json"),
]
report = {}
for name, base, tuned in pairs:
    before = json.loads(Path(base).read_text())
    after = json.loads(Path(tuned).read_text())
    ok = smoke_improved(before, after)
    report[name] = {"improved": ok}
    print(name, "improved" if ok else "NOT improved")
    if not ok:
        Path("outputs/v2_experiments/smoke_gate.json").write_text(json.dumps(report, indent=2) + "\n")
        raise SystemExit(f"{name} smoke did not improve over its zero-shot base")
Path("outputs/v2_experiments/smoke_gate.json").write_text(json.dumps(report, indent=2) + "\n")
PY

echo "===== $(date -Is) step 7 full training ====="
for lr in 1e-5 2e-5 5e-5; do
  tag=$(lr_tag "$lr")
  bash scripts/train_dream_v2.sh \
    --output-dir "outputs/v2_training/tuning/dream/lr_${tag}/seed_42" \
    --data "$FULL" --learning-rate "$lr" --seed 42 --epochs 3 \
    --grad-accum 8 --per-device-batch-size 2 --expected-train 2000 --expected-eval 218
  bash scripts/train_qwen_v2.sh \
    --output-dir "outputs/v2_training/tuning/qwen/lr_${tag}/seed_42" \
    --data "$FULL" --samples "$SAMPLES" --learning-rate "$lr" --seed 42 --epochs 3 \
    --grad-accum 8 --per-device-batch-size 2 --expected-train 2000 --expected-eval 218
done

echo "===== $(date -Is) step 7 dev generation ====="
rm -f "$EVAL_QUEUE"
for lr in 1e-5 2e-5 5e-5; do
  tag=$(lr_tag "$lr")
  queue_eval dream "$DREAM" "outputs/v2_training/tuning/dream/lr_${tag}/seed_42/checkpoint-final" \
    "$SAMPLES" dev "outputs/generative_v2/dev/dream/lr_${tag}/seed_42" 128 42
done
queue_eval dream "$INSTRUCT" "" "$SAMPLES" dev outputs/generative_v2/dev/dream_instruct_zero_shot 128 ""
for lr in 1e-5 2e-5 5e-5; do
  tag=$(lr_tag "$lr")
  queue_eval qwen "$QWEN" "outputs/v2_training/tuning/qwen/lr_${tag}/seed_42/checkpoint-final" \
    "$SAMPLES" dev "outputs/generative_v2/dev/qwen/lr_${tag}/seed_42" 128 42
done
queue_eval qwen "$QWEN" "" "$SAMPLES" dev outputs/generative_v2/dev/qwen_zero_shot 128 ""
flush_evals

BEST_DREAM=$(python - <<'PY'
import sys
sys.path.insert(0, "scripts")
from aggregate_memops_v2_runs import choose_learning_rate, discover_dev_runs, format_lr
from pathlib import Path
dream, qwen, _ = discover_dev_runs(Path("outputs/generative_v2/dev"))
print(format_lr(choose_learning_rate(dream)["learning_rate"]))
PY
)
echo "best dream lr before step scan: $BEST_DREAM"
rm -f "$EVAL_QUEUE"
for steps in 64 256; do
  queue_eval dream "$DREAM" "outputs/v2_training/tuning/dream/lr_${BEST_DREAM}/seed_42/checkpoint-final" \
    "$SAMPLES" dev "outputs/generative_v2/dev/dream/lr_${BEST_DREAM}/seed_42_steps_${steps}" "$steps" 42
done
flush_evals

if [[ ! -f "$LOCK" ]]; then
  python scripts/aggregate_memops_v2_runs.py \
    --lock-dev-dir outputs/generative_v2/dev \
    --audit "$AUDIT" \
    --lock-out "$LOCK" \
    --git-commit "$(git -C /data/lxy/agent_memory rev-parse HEAD)"
fi

DREAM_LR=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["dream_learning_rate"])' "$LOCK")
QWEN_LR=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["qwen_learning_rate"])' "$LOCK")
DREAM_STEPS=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["dream_steps"])' "$LOCK")
DREAM_TAG=$(lr_tag "$DREAM_LR")
QWEN_TAG=$(lr_tag "$QWEN_LR")
echo "locked dream lr=$DREAM_TAG steps=$DREAM_STEPS qwen lr=$QWEN_TAG"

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
reuse_seed42 "outputs/v2_training/tuning/dream/lr_${DREAM_TAG}/seed_42" outputs/v2_training/final/dream/seed_42
reuse_seed42 "outputs/v2_training/tuning/qwen/lr_${QWEN_TAG}/seed_42" outputs/v2_training/final/qwen/seed_42

echo "===== $(date -Is) step 8 remaining seeds ====="
for seed in 123 3407; do
  bash scripts/train_dream_v2.sh \
    --output-dir "outputs/v2_training/final/dream/seed_${seed}" \
    --data "$FULL" --learning-rate "$DREAM_LR" --seed "$seed" --epochs 3 \
    --grad-accum 8 --per-device-batch-size 2 --expected-train 2000 --expected-eval 218
  bash scripts/train_qwen_v2.sh \
    --output-dir "outputs/v2_training/final/qwen/seed_${seed}" \
    --data "$FULL" --samples "$SAMPLES" --learning-rate "$QWEN_LR" --seed "$seed" --epochs 3 \
    --grad-accum 8 --per-device-batch-size 2 --expected-train 2000 --expected-eval 218
done

echo "===== $(date -Is) step 8 test generation ====="
rm -f "$EVAL_QUEUE"
for seed in 42 123 3407; do
  queue_eval dream "$DREAM" "outputs/v2_training/final/dream/seed_${seed}/checkpoint-final" \
    "$SAMPLES" test "outputs/generative_v2/test/dream/seed_${seed}" "$DREAM_STEPS" "$seed"
  queue_eval qwen "$QWEN" "outputs/v2_training/final/qwen/seed_${seed}/checkpoint-final" \
    "$SAMPLES" test "outputs/generative_v2/test/qwen/seed_${seed}" "$DREAM_STEPS" "$seed"
done
queue_eval dream "$INSTRUCT" "" "$SAMPLES" test outputs/generative_v2/test/dream_instruct_zero_shot "$DREAM_STEPS" ""
queue_eval qwen "$QWEN" "" "$SAMPLES" test outputs/generative_v2/test/qwen_zero_shot "$DREAM_STEPS" ""
flush_evals

python scripts/aggregate_memops_v2_runs.py \
  --input-dir outputs/generative_v2/test \
  --locked-config "$LOCK" \
  --out-dir outputs/generative_v2/aggregate
python scripts/write_progress_2.py
echo "===== $(date -Is) pipeline complete ====="
