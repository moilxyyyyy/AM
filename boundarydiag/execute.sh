#!/usr/bin/env bash
# Only after an explicit local launch. Never resume a failed or interrupted run.
set -Eeuo pipefail
trap 'printf "STOP line=%s rc=%s command=%s\n" "$LINENO" "$?" "$BASH_COMMAND" >&2' ERR
: "${DOC:?}" "${A:?}" "${R:?}" "${W:?}"
cd "$R"
BR=research/memory-boundary-01
D=experiment_artifacts/memory_boundary_01
test "$(git rev-parse HEAD)" = "$DOC"
test "$(git rev-parse HEAD^)" = 5a24d9a15c7cf039d26b7ba12486727beaa5fc9f
test -z "$(git status --porcelain)"
test ! -e "$W"
test ! -e "$D"
case "$(git remote get-url github)" in
  https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
  *) echo 'Unexpected GitHub remote'; exit 2;;
esac
test "$(git remote get-url --push github)" = "$(git remote get-url github)"
git fetch github "refs/heads/$BR"
test "$(git rev-parse FETCH_HEAD)" = "$DOC"
source "$A/gmem_research/.venv/bin/activate"
unset PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" PYTHONPATH="$R/gmem_research/src"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 WANDB_DISABLED=true SWANLAB_MODE=disabled
python -VV
df -h "$A/.local_runs"
nvidia-smi --query-gpu=index,name,memory.free --format=csv
python -B -c 'from gmem.models.adapters import Backend; from gmem.ab_b13.train import state_digest; from gmem.experiment.h_explore_eval_generate import _choose; from peft import PeftModel'
python -B boundarydiag/history.py
for step in plan pilot rest; do
    python -B -u boundarydiag/dispatch.py "$step" "$W" "$A" "$DOC" "${G0:-0}"
    test -s "$W/$step.lock"
    echo "$step rc=0"
done
test "$(find "$W/rows" -type f -name '*.f32' | wc -l)" -eq 9648
python -B boundarydiag/dispatch.py export "$W" "$D" "$DOC"
(cd "$D"; sha256sum --quiet -c MANIFEST.sha256)
sha256sum "$D"/{MANIFEST.sha256,plan.lock,pilot.lock,rest.lock}
test "$(find "$D" -type f | wc -l)" -eq 60
git add -f -- "$D"
git diff --cached --quiet -- . ":(exclude)$D/**"
git diff --cached --quiet --diff-filter=DMRTUXB
git diff --cached --shortstat
git commit -m "Archive round-49 paired scheduling diagnostic"
TIP=$(git rev-parse HEAD)
test "$(git rev-parse HEAD^)" = "$DOC"
git diff --quiet "$DOC" "$TIP" -- . ":(exclude)$D/**"
verify_tree() {
    local check
    check=$(mktemp -d "${W}-check.XXXXXXXX")
    git archive "$1" -- "$D" | tar -x -C "$check"
    diff -qr "$D" "$check/$D"
    python -B boundarydiag/audit_boundary.py "$check/$D" "$DOC"
}
verify_tree "$TIP"
git fetch github "refs/heads/$BR"
test "$(git rev-parse FETCH_HEAD)" = "$DOC"
git push github "HEAD:refs/heads/$BR"
git fetch github "refs/heads/$BR"
test "$(git rev-parse FETCH_HEAD)" = "$TIP"
verify_tree FETCH_HEAD
printf 'MEMORY_BOUNDARY_01_WAIT_INDEPENDENT_REVIEW DOC=%s TIP=%s semantic=NOT_ASSESSED\n' "$DOC" "$TIP"
