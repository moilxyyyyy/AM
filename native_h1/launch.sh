#!/usr/bin/env bash
# Only after user handoff, in the detached worktree.
set -euo pipefail
umask 077
: "${REF:?}" "${DOC:?}" "${TASK_SHA:?}" "${REMOTE:?}" "${W:?}" "${MODEL:?}" "${G0:?}" "${OFFICIAL:?}"
[[ ${INTACT_EXECUTE:-} == USER_HANDOFF && "$W" == /* && "$MODEL" == /* && "$OFFICIAL" == /* ]]
[[ ! -e "$W" && ! -L "$W" && ! -e experiment_artifacts/native_h1 ]]
[[ $(git rev-parse HEAD) == "$DOC" && -z $(git status --porcelain) ]]
[[ $(git show -s --format=%P "$REF") == b9b184592c96140bdf25a28bb28a53578c5c9f88 ]]
for addr in "$(git remote get-url "$REMOTE")" "$(git remote get-url --push "$REMOTE")"; do
    [[ $addr =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)moilxyyyyy/AM(\.git)?$ ]]
done
[[ $(git remote get-url --push --all "$REMOTE" | wc -l) -eq 1 ]]
refs=$(git ls-remote --heads "$REMOTE" refs/heads/research/native-h-intact-01)
[[ -z "$refs" ]]
printf '%s  native_h1/TASK.md\n' "$TASK_SHA" | sha256sum -c -
printf '%s  %s\n' d4d2d3c015511e63fe9237cd3197346148fb0c795b6c89e0b5ef4846be25252e "$OFFICIAL" | sha256sum -c -
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
bash native_h0b/verify.sh
CUDA_VISIBLE_DEVICES='' python -I -B native_h1/test_cpu.py
CUDA_VISIBLE_DEVICES='' python -I -B native_h1/field_run.py cpu "$OFFICIAL"
selection=$(python -I -B native_h1/field_run.py select "$G0")
echo "$selection"
gpu=$(tail -1 <<<"$selection")
[[ -n "$gpu" && "$gpu" != *,* ]]
CUDA_VISIBLE_DEVICES="$gpu" python -I -B -u native_h1/field_run.py run "$REF" "$DOC" "$W" "$MODEL" "$OFFICIAL"
