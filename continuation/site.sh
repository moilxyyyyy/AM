#!/usr/bin/env bash
# Called explicitly as run or deliver. No model loads on delivery.
set -Eeuo pipefail
umask 077
trap 'echo "STOP line=$LINENO rc=$?" >&2' ERR
: "${REF:?}" "${TASK_SHA:?}" "${A:?}" "${R:?}" "${W:?}"
cd "$R"
test "$R" = "$(pwd -P)"
test "$W" = "$A/.local_runs/memory_opening_02"
test "$(sha256sum continuation/TASK.md | cut -d' ' -f1)" = "$TASK_SHA"
test -z "$(git symbolic-ref -q HEAD || true)"
REMOTE=${REMOTE:-github}
case "$(git remote get-url "$REMOTE")" in
 https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
 *) exit 2 ;;
esac
test "$(git remote get-url --push "$REMOTE")" = "$(git remote get-url "$REMOTE")"
BR=refs/heads/research/memory-opening-02
D=experiment_artifacts/memory_opening_02
preflight() {
  local refs
  git fetch "$REMOTE" refs/heads/research/memory-opening-02-ready
  test "$(git rev-parse FETCH_HEAD)" = "$REF"
  refs=$(git ls-remote --heads "$REMOTE" "$BR")
  test -z "$refs"
}
preflight
DOC=$(git rev-parse HEAD)
export DOC
export REF TASK_SHA A R W
export CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
export WANDB_DISABLED=true SWANLAB_MODE=disabled PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONOPTIMIZE
PY="$A/gmem_research/.venv/bin/python"
test -x "$PY"
if [[ "${1:-}" == run ]]; then
  : "${G0:?assigned A100 list}"
  export G0
  for p in "$D" "$W"; do test ! -e "$p"; test ! -L "$p"; done
  "$PY" -IB -u continuation/site_run.py
  echo LOCAL_ONLY_REVIEW_ALLOWLIST
  exit
fi
test "${1:-}" = deliver
test "$(cat "$W/verified")" = "$(sha256sum "$D/MANIFEST.sha256" | cut -d' ' -f1)"
"$PY" -IB -c 'import json,sys;assert json.load(open(sys.argv[1]))[:3]==sys.argv[2:]' "$W/code" "$REF" "$DOC" "$TASK_SHA"
verify() {
  "$PY" -IB continuation/verify.py "$1" "$REF" "$DOC"
  test "$(cat "$W/verified")" = "$(sha256sum "$1/MANIFEST.sha256" | cut -d' ' -f1)"
}
verify "$D"
test -z "$(git diff --name-only)"
test -z "$(git diff --cached --name-only)"
(set -C; echo "$DOC" > "$W/delivery.started")
git add -f -- "$D"
git diff --cached --quiet -- . ":(exclude)$D/**"
git diff --cached --quiet --diff-filter=DMRTUXB
test "$(git diff --cached --name-only | wc -l)" -eq 5
git commit -m "Archive phase II continuations for MEMORY_OPENING_02"
TIP=$(git rev-parse HEAD)
test "$(git rev-list --parents -n 1 HEAD)" = "$TIP $DOC"
test "$(git diff --name-only --no-renames "$DOC" "$TIP" | wc -l)" -eq 5
git diff --quiet --diff-filter=DMRTUXB "$DOC" "$TIP"
git diff --quiet "$DOC" "$TIP" -- . ":(exclude)$D/**"
readback() {
  local tmp
  tmp=$(mktemp -d "$W/readback.XXXXXXXX")
  git archive "$1" -- "$D" | tar -x -C "$tmp"
  diff -qr "$D" "$tmp/$D"
  verify "$tmp/$D"
}
readback "$TIP"
preflight
git push "$REMOTE" "$TIP:$BR"
git fetch "$REMOTE" "$BR"
test "$(git rev-parse FETCH_HEAD)" = "$TIP"
readback FETCH_HEAD
echo "WAIT_INDEPENDENT_REVIEW REF=$REF DOC=$DOC TIP=$TIP budget_max=664 next=REVIEW_ONLY"
