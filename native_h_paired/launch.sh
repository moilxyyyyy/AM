#!/usr/bin/env bash
# Only after user handoff; run in a dedicated worktree.
set -euo pipefail
umask 077
: "$REF" "$DOC" "$REMOTE" "$MODEL" "$W" "$TASK_SHA" "$G0" "$OFFICIAL" "$TMPDIR"
[[ $PAIRED_EXECUTE == USER_HANDOFF && $REF =~ ^[0-9a-f]{40}$ && $DOC =~ ^[0-9a-f]{40}$ && $TASK_SHA =~ ^[0-9a-f]{64}$ ]]
[[ $REMOTE =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ && $G0 =~ ^[0-9]+(,[0-9]+)*$ ]]
[[ $W == /* && $MODEL == /* && $OFFICIAL == /* && -d $MODEL && -d $TMPDIR && -f $OFFICIAL ]]
[[ ! -e $W && ! -L $W && ! -e experiment_artifacts/native_h_paired && ! -L experiment_artifacts/native_h_paired ]]
[[ $(git rev-parse --show-toplevel) == "$PWD" && $(git rev-parse HEAD) == "$DOC" && -z $(git status --porcelain --untracked-files=all) ]]
[[ $(git show -s --format=%P "$REF") == 070e4aee41c74fe9bfad4e6be7c8790af6008a62 ]]
git merge-base --is-ancestor "$REF" "$DOC"
git diff --exit-code --quiet "$REF" "$DOC" -- . ':(exclude)native_h_paired/launch.sh' ':(exclude)native_h_paired/deliver.sh'
for u in "$(git remote get-url "$REMOTE")" "$(git remote get-url --push --all "$REMOTE")"; do
    [[ $u =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)moilxyyyyy/AM(\.git)?$ ]]
done
branch=refs/heads/research/native-h-paired-01
refs=$(git ls-remote --heads "$REMOTE" "$branch")
[[ -z "$refs" ]]
printf '%s  native_h_paired/TASK.md\n' "$TASK_SHA" | sha256sum -c -
printf '%s  %s\n' d4d2d3c015511e63fe9237cd3197346148fb0c795b6c89e0b5ef4846be25252e "$OFFICIAL" | sha256sum -c -
(cd native_h_paired; sha256sum -c CODE.sha256)
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
tmp=$(mktemp -d)
echo "PRIVATE_TMP=$tmp"
CUDA_VISIBLE_DEVICES='' python -I -B native_h_paired/test_cpu.py | tee "$tmp/cpu.txt"
cmp native_h_paired/CPU.txt "$tmp/cpu.txt"
CUDA_VISIBLE_DEVICES='' python -I -B native_h1/field_run.py cpu "$OFFICIAL"
refs=$(git ls-remote --heads "$REMOTE" "$branch")
[[ -z "$refs" ]]
selection=$(python -I -B native_h1/field_run.py select "$G0")
echo "$selection"
gpu=$(tail -1 <<<"$selection")
[[ -n "$gpu" && "$gpu" != *,* ]]
CUDA_VISIBLE_DEVICES="$gpu" python -I -B -u native_h_paired/runner.py run "$REF" "$DOC" "$W" "$MODEL" "$OFFICIAL"
