#!/usr/bin/env bash
set -euo pipefail
umask 077
bash native_cross_01/launch.sh guard
branch=refs/heads/research/native-cross-01
out=experiment_artifacts/native_cross_01
idx=$(mktemp -d)
verify(){
    "$PY" -I -B native_cross_01/runner.py verify "$REF" "$DOC" "$1"
}
refs=$(git ls-remote --heads "$REMOTE" "$branch")
if [[ "${1:-}" == publish ]]; then
    [[ -z $refs && "${CROSS_EXECUTE:-}" == USER_HANDOFF ]]
    verify "$out"
    export GIT_INDEX_FILE="$idx/index"
    git read-tree "$DOC"
    for f in requests.jsonl queue.jsonl run.json MANIFEST.sha256; do
        oid=$(git hash-object -w --no-filters "$out/$f")
        git update-index --add --cacheinfo "100644,$oid,$out/$f"
    done
    tree=$(git write-tree)
    tip=$(git commit-tree "$tree" -p "$DOC" -m 'Record three crossed FULL cells for independent review')
    unset GIT_INDEX_FILE
    echo "LOCAL_TIP=$tip"
    [[ $(git diff --name-only "$DOC" "$tip" | wc -l) -eq 4 ]]
    git push "$REMOTE" "$tip:$branch"
else
    [[ "${1:-}" == readback && -n $refs ]]
    tip=${refs%%$'\t'*}
fi
git fetch --no-tags "$REMOTE" "$branch"
[[ $(git rev-parse FETCH_HEAD) == "$tip" && $(git show -s --format=%P "$tip") == "$DOC" ]]
[[ -z $(git diff --name-only "$DOC" "$tip" -- . ":(exclude)$out/**") ]]
[[ $(git diff --name-only "$DOC" "$tip" | wc -l) -eq 4 ]]
[[ $(git ls-tree -r "$tip" "$out" | grep -c '^100644 blob ') -eq 4 ]]
git archive "$tip" "$out" | tar -x -C "$idx"
verify "$idx/$out"
if [[ -e $out ]]; then diff -r "$out" "$idx/$out"; else echo NO_LOCAL_COPY; fi
echo "WAIT_INDEPENDENT_REVIEW TIP=$tip NO_RERUN"
