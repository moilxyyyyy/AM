#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${REF:?}" "${DOC:?}" "${TASK_SHA:?}" "${REMOTE:?}" "${W:?}" "${PY:?}" "${TMPDIR:?}"
branch=refs/heads/research/native-cross-01
out=experiment_artifacts/native_cross_01
d=native_cross_01
[[ $REF =~ ^[0-9a-f]{40}$ && $DOC =~ ^[0-9a-f]{40}$ && $TASK_SHA =~ ^[a-f0-9]{64}$ ]]
[[ $(git rev-parse --show-toplevel) == "$PWD" && $(git rev-parse HEAD) == "$DOC" ]]
if git symbolic-ref -q HEAD >/dev/null; then exit 2; fi
[[ $(git show -s --format=%P "$REF") == 9393804748f643b02f320a2f0a42dcdb9e3d8d83 ]]
git merge-base --is-ancestor "$REF" "$DOC"
[[ -z $(git diff --name-only "$REF" "$DOC" -- . ':(exclude)native_cross_01/launch.sh' ':(exclude)native_cross_01/deliver.sh') ]]
[[ -z $(git ls-tree "$DOC" -- "$out") ]]
git diff --quiet
git diff --cached --quiet
for url in "$(git remote get-url "$REMOTE")" "$(git remote get-url --push --all "$REMOTE")"; do
    [[ $url =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)moilxyyyyy/AM(\.git)?$ ]]
done
ready=$(git ls-remote --heads "$REMOTE" refs/heads/research/native-cross-01-ready)
[[ "$ready" == "$REF"$'\t'refs/heads/research/native-cross-01-ready ]]
printf '%s  %s\n' "$TASK_SHA" "$d/TASK.md" | sha256sum -c -
(cd "$d" && sha256sum -c CODE.sha256)
[[ $PY == /* && -x $PY && $W == /* && $TMPDIR == /* && -d $TMPDIR ]]
if [[ "${1:-}" == guard ]]; then exit 0; fi
[[ "$#" == 0 && "${CROSS_EXECUTE:-}" == USER_HANDOFF && -z $(git status --porcelain) ]]
[[ ! -e "$W" && ! -L "$W" && ! -e $out && ! -L $out ]]
: "${MODEL:?}" "${FIX:?}" "${INTACT:?}" "${OFFICIAL:?}" "${G0:?}"
[[ $G0 =~ ^[0-9]+(,[0-9]+)*$ ]]
for p in "$MODEL" "$FIX" "$INTACT" "$OFFICIAL"; do [[ $p == /* && -e $p ]]; done
refs=$(git ls-remote --heads "$REMOTE" "$branch")
[[ -z $refs ]]
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OPENBLAS_NUM_THREADS=1 USE_TORCH=1
CUDA_VISIBLE_DEVICES='' "$PY" -I -B "$d/test_cpu.py"
CUDA_VISIBLE_DEVICES='' "$PY" -I -B "$d/runner.py" check "$REF" "$DOC" "$MODEL" "$FIX" "$INTACT" "$OFFICIAL"
CUDA_VISIBLE_DEVICES='' "$PY" -I -B "$d/test_cpu.py" "$OFFICIAL"
selection=$("$PY" -I -B native_h1/field_run.py select "$G0")
echo "$selection"
gpu=$(tail -1 <<<"$selection")
[[ -n $gpu && $gpu != *,* ]]
CUDA_VISIBLE_DEVICES="$gpu" timeout -k 20s 50400s "$PY" -I -B -u "$d/runner.py" run "$REF" "$DOC" "$W" "$MODEL" "$FIX" "$INTACT" "$OFFICIAL"
