#!/usr/bin/env bash
# Dedicated clean worktree only. Push a new branch once, never overwrite.
set -euo pipefail
: "${REF:?}" "${DOC:?}" "${REMOTE:?}"
branch=research/native-h-intact-01
out=experiment_artifacts/native_h1
[[ $(git rev-parse HEAD) == "$DOC" ]]
[[ $REF =~ ^[0-9a-f]{40}$ && $DOC =~ ^[0-9a-f]{40}$ ]]
[[ $(git show -s --format=%P "$REF") == "b9b184592c96140bdf25a28bb28a53578c5c9f88" ]]
[[ -z $(git diff --name-only "$REF" "$DOC" -- native_h1/TASK.md) ]]
printf '%s  native_h1/TASK.md\n' "${TASK_SHA:?}" | sha256sum -c -
git merge-base --is-ancestor "$REF" "$DOC"
[[ -z $(git diff --name-only "$REF" "$DOC" -- . ':(exclude)native_h1/**') ]]
[[ -z $(git ls-tree "$DOC" -- "$out") ]]
git diff --exit-code --quiet
git diff --cached --exit-code --quiet
for addr in "$(git remote get-url "$REMOTE")" "$(git remote get-url --push "$REMOTE")"; do
    [[ $addr =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)moilxyyyyy/AM(\.git)?$ ]]
done
[[ $(git remote get-url --push --all "$REMOTE" | wc -l) -eq 1 ]]
python -I -B native_h1/field_run.py verify "$out" "$REF" "$DOC"
idx=$(mktemp -d)
export GIT_INDEX_FILE="$idx/index"
git read-tree "$DOC"
for f in steps.jsonl bindings.jsonl queue.jsonl run.json MANIFEST.sha256; do
    oid=$(git hash-object -w --no-filters "$out/$f")
    git update-index --add --cacheinfo "100644,$oid,$out/$f"
done
tree=$(git write-tree)
[[ $(git diff --name-only "$DOC" "$tree" | wc -l) -eq 5 ]]
tip=$(git commit-tree "$tree" -p "$DOC" -m 'INTACT final bounded training and paired generation. Await independent review.')
unset GIT_INDEX_FILE
echo "LOCAL_TIP=$tip"
refs=$(git ls-remote --heads "$REMOTE" "refs/heads/$branch")
[[ -z "$refs" ]]
git push "$REMOTE" "$tip:refs/heads/$branch"
git fetch --no-tags "$REMOTE" "refs/heads/$branch"
[[ $(git rev-parse FETCH_HEAD) == "$tip" && $(git show -s --format=%P "$tip") == "$DOC" ]]
git archive FETCH_HEAD "$out" | tar -x -C "$idx"
diff -r "$out" "$idx/$out"
python -I -B native_h1/field_run.py verify "$idx/$out" "$REF" "$DOC"
echo "WAIT_INDEPENDENT_REVIEW TIP=$tip NO_RERUN"
