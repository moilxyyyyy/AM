#!/usr/bin/env bash
# One fresh run only. The operator separately invokes deliver.sh after inspection.
set -Eeuo pipefail
trap 'printf "STOP line=%s rc=%s command=%s\n" "$LINENO" "$?" "$BASH_COMMAND" >&2' ERR
: "${REF:?}" "${TASK_SHA:?}" "${G0:?}" "${A:?}" "${W:?}" "${R:?}"
umask 077
[[ "$A" = /data/lxy/agent_memory && "$R" = /data/lxy/agent_memory_localization01 && "$W" = "$A/.local_runs/memory_evidence_localization_01" ]]
cd "$R"
test "$(pwd -P)" = "$R"
DOC=$(git rev-parse HEAD)
export DOC REF G0
printf 'REF=%s DOC=%s GPU candidates=%s\n' "$REF" "$DOC" "$G0"
git diff --stat "$REF" "$DOC"
test -z "$(git status --porcelain)"
test "$(sha256sum localization/TASK.md | cut -d' ' -f1)" = "$TASK_SHA"
D=experiment_artifacts/memory_evidence_localization_01
for f in "$D" "$W"; do test ! -e "$f"; test ! -L "$f"; done
case "$(git remote get-url github)" in
 https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
 *) exit 2 ;;
esac
test "$(git remote get-url --push github)" = "$(git remote get-url github)"
git fetch github refs/heads/research/memory-evidence-localization-01-ready
test "$(git rev-parse FETCH_HEAD)" = "$REF"
refs=$(git ls-remote --heads github refs/heads/research/memory-evidence-localization-01)
test -z "$refs"
source "$A/gmem_research/.venv/bin/activate"
unset PYTHONOPTIMIZE
export CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$R/gmem_research/src"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 WANDB_DISABLED=true SWANLAB_MODE=disabled
python -VV
df -h "$A/.local_runs"
python -B -c 'from gmem.models.adapters import Backend; from gmem.ab_b13.train import state_digest; from gmem.experiment.h_explore_eval_generate import _choose; from peft import PeftModel'
python -B -c 'import sys,os;sys.path.insert(0,"localization");import stage_comp;stage_comp.checkout(os.environ["DOC"])'
for step in plan pilot rest export; do
    date -u +%FT%TZ
    python -B -u localization/stage_comp.py "$step"
    if [[ "$step" != export ]]; then test -s "$W/public/$step.lock"; fi
    echo "$step rc=0"
    date -u +%FT%TZ
done
test "$(find "$W/rows" -type f -name '*.f32' | wc -l)" -eq 15488
test "$(find "$D" -type f | wc -l)" -eq 252
(cd "$D" && sha256sum --quiet -c MANIFEST.sha256)
python -B localization/audit_run.py "$D" "$DOC"
test -z "$(git diff --name-only)"
test -z "$(git diff --cached --name-only)"
sha256sum "$D"/{MANIFEST.sha256,plan.lock,pilot.lock,rest.lock}
sha256sum "$D/MANIFEST.sha256" > "$W/verified"
echo 'VERIFIED_LOCAL ready for scope review only'
