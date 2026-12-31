#!/usr/bin/env bash
# Dedicated clean worktree only. Push a new branch once, never overwrite.
set -euo pipefail
: "${REF:?}" "${DOC:?}" "${REMOTE:?}"
branch=research/native-h-stage0
out=experiment_artifacts/native_h0
[[ $(git rev-parse HEAD) == "$DOC" ]]
[[ $REF =~ ^[0-9a-f]{40}$ && $DOC =~ ^[0-9a-f]{40}$ ]]
git merge-base --is-ancestor "$REF" "$DOC"
[[ -z $(git diff --name-only "$REF" "$DOC" -- . ':(exclude)native_h0/**') ]]
[[ -z $(git ls-tree "$DOC" -- "$out") ]]
git diff --exit-code --quiet
git diff --cached --exit-code --quiet
[[ $(git remote get-url --push "$REMOTE") =~ [/:]moilxyyyyy/AM(\.git)?$ ]]
python -I -B native_h0/field.py verify "$out" "$REF" "$DOC"
idx=$(mktemp -d)
export GIT_INDEX_FILE="$idx/index"
git read-tree "$DOC"
for f in lengths.jsonl runtime.json report.json MANIFEST.sha256; do
    oid=$(git hash-object -w --no-filters "$out/$f")
    git update-index --add --cacheinfo "100644,$oid,$out/$f"
done
tree=$(git write-tree)
[[ $(git diff --name-only "$DOC" "$tree" | wc -l) -eq 4 ]]
tip=$(git commit-tree "$tree" -p "$DOC" -m 'Stage 0 tokenizer and exposure audit only. No model execution.')
unset GIT_INDEX_FILE
echo "LOCAL_TIP=$tip"
refs=$(git ls-remote --heads "$REMOTE" "refs/heads/$branch")
[[ -z "$refs" ]]
git push "$REMOTE" "$tip:refs/heads/$branch"
git fetch --no-tags "$REMOTE" "refs/heads/$branch"
[[ $(git rev-parse FETCH_HEAD) == "$tip" && $(git show -s --format=%P "$tip") == "$DOC" ]]
git archive FETCH_HEAD "$out" | tar -x -C "$idx"
diff -r "$out" "$idx/$out"
python -I -B native_h0/field.py verify "$idx/$out" "$REF" "$DOC"
echo "WAIT_INDEPENDENT_REVIEW TIP=$tip FORWARDS=0"
