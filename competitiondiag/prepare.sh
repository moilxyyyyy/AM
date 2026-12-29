#!/usr/bin/env bash
# CPU only. Creates one new local record. No inference or automatic commit/push.
set -Eeuo pipefail
trap 'printf "STOP line=%s rc=%s cmd=%s\n" "$LINENO" "$?" "$BASH_COMMAND" >&2' ERR
: "${PREP:?}" "${A:?}" "${R:?}" "${W:?}" "${TASK_SHA:?}"
[[ "$A" = /data/lxy/agent_memory && "$R" = /data/lxy/agent_memory_competition01_prep2 ]]
[[ "$W" = "$A/.local_runs/memory_competition_01_prep2" && "$PREP" =~ ^[0-9a-f]{40}$ ]]
cd "$R"
test "$(pwd -P)" = "$R"
test "$(git rev-parse HEAD)" = "$PREP"
test -z "$(git status --porcelain)"
test ! -e "$W" && test ! -L "$W" || exit 2
test ! -e experiment_artifacts/memory_competition_01_prep2
test "$(sha256sum competitiondiag/CURSOR_TASK_V2.md | cut -d' ' -f1)" = "$TASK_SHA"
case "$(git remote get-url github)" in
  https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
  *) exit 2 ;;
esac
test "$(git remote get-url --push github)" = "$(git remote get-url github)"
git fetch github refs/heads/research/memory-competition-01-prep2
test "$(git rev-parse FETCH_HEAD)" = "$PREP"
source "$A/gmem_research/.venv/bin/activate"
unset PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 PYTHONPATH="$R/gmem_research/src"
mkdir "$W"
printf '%s\n' "$PREP" > "$W/started"
python -VV
df -h "$W"
python -B competitiondiag/test_cpu.py
python -B -u competitiondiag/precheck.py local "$W/public" "$PREP"
python -B competitiondiag/precheck.py public "$W/public" "$PREP"
(cd "$W/public" && sha256sum --quiet -c MANIFEST.sha256)
test -z "$(git status --porcelain)"
printf "%s\n" "$PREP" > "$W/verified"
printf 'CPU_EVIDENCE_ONLY prep=%s forwards=0 next=REVIEW_ONLY\n' "$PREP"
