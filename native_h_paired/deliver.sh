#!/usr/bin/env bash
set -euo pipefail
umask 077
: "$REF" "$DOC" "$REMOTE" "$TASK_SHA" "$W"
branch=refs/heads/research/native-h-paired-01
out=experiment_artifacts/native_h_paired
[[ $REF =~ ^[a-f0-9]{40}$ && $DOC =~ ^[a-f0-9]{40}$ && $TASK_SHA =~ ^[a-f0-9]{64}$ && $REMOTE =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]]
[[ $(git rev-parse --show-toplevel) == "$PWD" && $(git rev-parse HEAD) == "$DOC" ]]
[[ $(git show -s --format=%P "$REF") == 070e4aee41c74fe9bfad4e6be7c8790af6008a62 ]]
git merge-base --is-ancestor "$REF" "$DOC"
git diff --exit-code --quiet "$REF" "$DOC" -- . ':(exclude)native_h_paired/launch.sh' ':(exclude)native_h_paired/deliver.sh'
git diff --exit-code --quiet
git diff --cached --exit-code --quiet
[[ -z $(git ls-tree "$DOC" -- "$out") ]]
for u in "$(git remote get-url "$REMOTE")" "$(git remote get-url --push --all "$REMOTE")"; do
    [[ $u =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)moilxyyyyy/AM(\.git)?$ ]]
done
printf '%s  native_h_paired/TASK.md\n' "$TASK_SHA" | sha256sum -c -
(cd native_h_paired; sha256sum -c CODE.sha256)
export CUDA_VISIBLE_DEVICES=''
python -I -B native_h_paired/runner.py publish "$W" "$REF" "$DOC"
python -I -B native_h_paired/runner.py verify "$out" "$REF" "$DOC"
tmp=$(mktemp -d)
export GIT_INDEX_FILE="$tmp/index"
git read-tree "$DOC"
for f in steps.jsonl bindings.jsonl queue.jsonl run.json MANIFEST.sha256; do
    oid=$(git hash-object -w --no-filters "$out/$f")
    git update-index --add --cacheinfo "100644,$oid,$out/$f"
done
tree=$(git write-tree)
unset GIT_INDEX_FILE
[[ $(git diff --name-only "$DOC" "$tree" | wc -l) -eq 5 ]]
tip=$(git commit-tree "$tree" -p "$DOC" -m 'Paired repaired H arm only; await independent review')
echo "LOCAL_TIP=$tip"
mkdir "$tmp/local"
git archive "$tip" "$out" | tar -x -C "$tmp/local"
diff -r "$out" "$tmp/local/$out"
refs=$(git ls-remote --heads "$REMOTE" "$branch")
[[ -z "$refs" ]]
git push "$REMOTE" "$tip:$branch"
git fetch --no-tags "$REMOTE" "$branch"
[[ $(git rev-parse FETCH_HEAD) == "$tip" && $(git show -s --format=%P "$tip") == "$DOC" ]]
git archive FETCH_HEAD "$out" | tar -x -C "$tmp"
diff -r "$out" "$tmp/$out"
python -I -B native_h_paired/runner.py verify "$tmp/$out" "$REF" "$DOC"
echo "WAIT_INDEPENDENT_REVIEW TIP=$tip NO_RERUN"
