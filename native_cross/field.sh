#!/usr/bin/env bash
# Run only from the dedicated detached worktree after a user handoff.
set -euo pipefail
umask 077
: "${REF:?}" "${TASK_SHA:?}" "${REMOTE:?}" "${PY:?}" "${REPORT:?}"
[[ ${CROSS_CHECK:-} == USER_HANDOFF && $REF =~ ^[0-9a-f]{40}$ && $TASK_SHA =~ ^[0-9a-f]{64}$ ]]
[[ "$PY" == /* && -x "$PY" && "$REPORT" == /* && $(git rev-parse --show-toplevel) == "$PWD" ]]
[[ $(git rev-parse HEAD) == "$REF" && $(git show -s --format=%P "$REF") == 5cff0234fd9097a3e1e3f469575f18852d0d63fb ]]
if git symbolic-ref -q HEAD >/dev/null; then exit 2; fi
[[ -z $(git status --porcelain) ]]
branch=refs/heads/research/native-cross-00
for url in "$(git remote get-url "$REMOTE")" "$(git remote get-url --push --all "$REMOTE")"; do
    [[ $url =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)moilxyyyyy/AM(\.git)?$ ]]
done
refs=$(git ls-remote --heads "$REMOTE" "$branch")
[[ -z $refs ]]
printf '%s  native_cross/TASK.md\n' "$TASK_SHA" | sha256sum -c -
(cd native_cross && sha256sum -c CODE.sha256)
export CUDA_VISIBLE_DEVICES='' HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
case "$1" in
  check)
    : "${MODEL:?}" "${FIX:?}" "${INTACT:?}" "${OFFICIAL:?}"
    [[ ! -e $REPORT && ! -L $REPORT ]]
    "$PY" -I -B native_cross/test_cpu.py
    "$PY" -I -B native_cross/replay.py
    "$PY" -I -B native_cross/check.py field "$REF" "$TASK_SHA" "$REPORT" "$MODEL" "$FIX" "$INTACT" "$OFFICIAL"
    ;;
  publish) ;;
  *) exit 2 ;;
esac
"$PY" -I -B native_cross/check.py verify "$REF" "$TASK_SHA" "$REPORT"
if [[ $1 == publish ]]; then
    path=experiment_artifacts/native_cross_00/report.json
    [[ -f $REPORT && ! -L $REPORT && ! -e ${path%/*} && ! -L ${path%/*} ]]
    mkdir "${path%/*}"
    cp "$REPORT" "$path"
    git add -f -- "$path"
    [[ $(git diff --cached --name-only) == "$path" ]]
    git diff --quiet
    git commit -m 'Record zero-forward adapter and prefix checks only' -- "$path"
    tip=$(git rev-parse HEAD)
    [[ $(git show -s --format=%P "$tip") == "$REF" && $(git diff --name-only "$REF" "$tip") == "$path" ]]
    git show "$tip:$path" | cmp - "$REPORT"
    git push "$REMOTE" "$tip:$branch"
    git fetch --no-tags "$REMOTE" "$branch"
    [[ $(git rev-parse FETCH_HEAD) == "$tip" ]]
    git show "FETCH_HEAD:$path" | cmp - "$REPORT"
    echo "TIP=$tip WAIT_INDEPENDENT_REVIEW forwards=0"
fi
