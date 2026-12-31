#!/usr/bin/env bash
set -euo pipefail
umask 077
: "$REF" "$DOC" "$TASK_SHA" "$REMOTE"
[[ $REF =~ ^[a-f0-9]{40}$ && $DOC =~ ^[a-f0-9]{40}$ && $TASK_SHA =~ ^[a-f0-9]{64}$ ]]
[[ $REMOTE =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]]
[[ $(git rev-parse --show-toplevel) == "$PWD" && $(git rev-parse HEAD) == "$DOC" ]]
[[ $(git show -s --format=%P "$REF") == 8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd ]]
git merge-base --is-ancestor "$REF" "$DOC"
[[ -z $(git diff --name-only "$REF" "$DOC" -- . ':(exclude)native_h_preflight/field.sh') ]]
git diff --quiet && git diff --cached --quiet || exit 1
for u in "$(git remote get-url "$REMOTE")" "$(git remote get-url --push --all "$REMOTE")"; do
    [[ $u =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)moilxyyyyy/AM(\.git)?$ ]]
done
branch=refs/heads/research/native-h-repair-preflight
check_empty(){
    local refs
    refs=$(git ls-remote --heads "$REMOTE" "$branch") || return 1
    [[ -z "$refs" ]]
}
check_empty
out=experiment_artifacts/native_h_preflight
src=native_h_preflight
[[ -z $(git ls-tree "$DOC" -- "$out") ]]
printf '%s  %s\n' "$TASK_SHA" "$src/TASK.md" | sha256sum -c -
(cd "$src"; sha256sum -c CODE.sha256)
export CUDA_VISIBLE_DEVICES='' HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 USE_TORCH=0 USE_TF=0 USE_FLAX=0
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
tmp=$(mktemp -d)
echo "PRIVATE_TMP=$tmp"
case "$1" in
run)
    [[ ! -e "$out" && ! -L "$out" && -d "$TOK" ]]
    [[ -z $(git status --porcelain --untracked-files=all) ]]
    python -I -B "$src/test_cpu.py" >"$tmp/test.txt"
    cmp "$tmp/test.txt" "$src/CPU.txt"
    python -I -B "$src/preflight.py" run "$out" "$REF" "$DOC" "$TOK"
    echo 'Local only. Verify and publish with field.sh deliver'
    ;;
deliver)
    [[ -d "$out" && ! -L "$out" ]]
    python -I -B "$src/preflight.py" verify "$out" "$REF" "$DOC"
    export GIT_INDEX_FILE="$tmp/index"
    git read-tree "$DOC"
    count=0
    for f in "$out"/*; do
        [[ -f "$f" && ! -L "$f" ]]
        oid=$(git hash-object -w --no-filters "$f")
        git update-index --add --cacheinfo "100644,$oid,$f"
        count=$((count+1))
    done
    tree=$(git write-tree)
    unset GIT_INDEX_FILE
    [[ $count == 6 || $count == 12 ]]
    [[ $(git diff --name-only "$DOC" "$tree" | wc -l) -eq $count ]]
    tip=$(git commit-tree "$tree" -p "$DOC" -m 'Report tokenizer-only H preflight and static schedule comparison')
    echo "LOCAL_TIP=$tip"
    mkdir "$tmp/local"
    git archive "$tip" "$out" | tar -x -C "$tmp/local"
    diff -r "$out" "$tmp/local/$out"
    python -I -B "$src/preflight.py" verify "$tmp/local/$out" "$REF" "$DOC"
    check_empty
    git push "$REMOTE" "$tip:$branch"
    git fetch --no-tags "$REMOTE" "$branch"
    [[ $(git rev-parse FETCH_HEAD) == "$tip" && $(git show -s --format=%P "$tip") == "$DOC" ]]
    git archive FETCH_HEAD "$out" | tar -x -C "$tmp"
    diff -r "$out" "$tmp/$out"
    python -I -B "$src/preflight.py" verify "$tmp/$out" "$REF" "$DOC"
    echo "WAIT_INDEPENDENT_REVIEW TIP=$tip files=$count forwards=0"
    ;;
*) exit 2;;
esac
