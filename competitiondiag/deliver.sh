#!/usr/bin/env bash
# Publish only CPU material, after the operator has reviewed the allow-list.
set -Eeuo pipefail
trap 'printf "STOP line=%s rc=%s cmd=%s\n" "$LINENO" "$?" "$BASH_COMMAND" >&2' ERR
: "${A:?}" "${R:?}" "${W:?}" "${PREP:?}" "${TASK_SHA:?}"
[[ "$A" = /data/lxy/agent_memory && "$R" = /data/lxy/agent_memory_competition01_prep2 && "$W" = "$A/.local_runs/memory_competition_01_prep2" ]]
cd "$R"
test "$(git rev-parse HEAD)" = "$PREP"
test "$(cat "$W/started")" = "$PREP"
test "$(cat "$W/verified")" = "$PREP"
test "$(sha256sum competitiondiag/CURSOR_TASK_V2.md | cut -d' ' -f1)" = "$TASK_SHA"
test -z "$(git status --porcelain)"
case "$(git remote get-url github)" in
 https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
 *) exit 2 ;;
esac
test "$(git remote get-url --push github)" = "$(git remote get-url github)"
source "$A/gmem_research/.venv/bin/activate"
unset PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 PYTHONPATH="$R/gmem_research/src"
D=experiment_artifacts/memory_competition_01_prep2
BR=refs/heads/research/memory-competition-01-panel2
test ! -e "$D"
test ! -L "$D"
check_remote() {
 git fetch github refs/heads/research/memory-competition-01-prep2
 test "$(git rev-parse FETCH_HEAD)" = "$PREP"
 local refs
 refs=$(git ls-remote --heads github "$BR")
 test -z "$refs"
}
check_remote
python -B competitiondiag/precheck.py public "$W/public" "$PREP"
cp -R "$W/public" "$D"
git add -f -- "$D"
git diff --cached --quiet -- . ":(exclude)$D/**"
git diff --cached --quiet --diff-filter=DMRTUXB
test "$(git diff --cached --name-only | wc -l)" -eq 7
git commit -m "Record CPU-only paired input checks for MEMORY_COMPETITION_01"
TIP=$(git rev-parse HEAD)
test "$(git rev-list --parents -n 1 HEAD)" = "$TIP $PREP"
git diff --quiet "$PREP" "$TIP" -- . ":(exclude)$D/**"
verify_tree() {
 local vdir
 vdir=$(mktemp -d "$W/readback.XXXXXXXX")
 git archive "$1" -- "$D" | tar -x -C "$vdir"
 diff -qr "$W/public" "$vdir/$D"
 python -B competitiondiag/precheck.py public "$vdir/$D" "$PREP"
}
verify_tree "$TIP"
check_remote
git push github "HEAD:$BR"
git fetch github "$BR"
test "$(git rev-parse FETCH_HEAD)" = "$TIP"
verify_tree FETCH_HEAD
printf 'MEMORY_COMPETITION_01_PREP2_WAIT_ADVISOR PREP=%s TIP=%s FETCH_HEAD=%s forwards=0 semantic=NOT_ASSESSED next_allowed=REVIEW_ONLY\n' "$PREP" "$TIP" "$(git rev-parse FETCH_HEAD)"
