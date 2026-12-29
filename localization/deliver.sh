#!/usr/bin/env bash
# Publish only verified TRI records, after the operator has reviewed the allow-list.
set -Eeuo pipefail
trap 'printf "STOP line=%s rc=%s cmd=%s\n" "$LINENO" "$?" "$BASH_COMMAND" >&2' ERR
: "${A:?}" "${R:?}" "${W:?}" "${REF:?}" "${TASK_SHA:?}"
[[ "$A" = /data/lxy/agent_memory && "$R" = /data/lxy/agent_memory_localization01 && "$W" = "$A/.local_runs/memory_evidence_localization_01" ]]
cd "$R"
DOC=$(cat "$W/code")
test "$(git rev-parse HEAD)" = "$DOC"
git merge-base --is-ancestor "$REF" "$DOC"
sha256sum --quiet -c "$W/verified"
test "$(sha256sum localization/TASK.md | cut -d' ' -f1)" = "$TASK_SHA"
test -z "$(git diff --name-only)"
test -z "$(git diff --cached --name-only)"
case "$(git remote get-url github)" in
 https://github.com/moilxyyyyy/AM|https://github.com/moilxyyyyy/AM.git|git@github.com:moilxyyyyy/AM.git) ;;
 *) exit 2 ;;
esac
test "$(git remote get-url --push github)" = "$(git remote get-url github)"
source "$A/gmem_research/.venv/bin/activate"
unset PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 PYTHONPATH="$R/gmem_research/src"
D=experiment_artifacts/memory_evidence_localization_01
BR=refs/heads/research/memory-evidence-localization-01
test -d "$D"
test ! -L "$D"
check_remote() {
 git fetch github refs/heads/research/memory-evidence-localization-01-ready
 test "$(git rev-parse FETCH_HEAD)" = "$REF"
 local refs
 refs=$(git ls-remote --heads github "$BR")
 test -z "$refs"
}
check_remote
python -B -c 'import sys;sys.path.insert(0,"localization");import stage_comp;stage_comp.revision(*sys.argv[1:])' "$REF" "$DOC"
python -B localization/audit_run.py "$D" "$DOC"
test ! -e "$W/logs/delivery.started"
( set -C; echo "$DOC" > "$W/logs/delivery.started" )
git add -f -- "$D"
git diff --cached --quiet -- . ":(exclude)$D/**"
git diff --cached --quiet --diff-filter=DMRTUXB
test "$(git diff --cached --name-only | wc -l)" -eq 252
git commit -m "Archive three-arm TRI trajectories for MEMORY_EVIDENCE_LOCALIZATION_01"
TIP=$(git rev-parse HEAD)
test "$(git rev-list --parents -n 1 HEAD)" = "$TIP $DOC"
git diff --quiet "$DOC" "$TIP" -- . ":(exclude)$D/**"
verify_tree() {
 local vdir
 vdir=$(mktemp -d "$W/readback.XXXXXXXX")
 git archive "$1" -- "$D" | tar -x -C "$vdir"
 diff -qr "$D" "$vdir/$D"
 python -B localization/audit_run.py "$vdir/$D" "$DOC"
}
verify_tree "$TIP"
check_remote
git push --force-with-lease="$BR:" github "HEAD:$BR"
git fetch github "$BR"
test "$(git rev-parse FETCH_HEAD)" = "$TIP"
verify_tree FETCH_HEAD
printf 'MEMORY_EVIDENCE_LOCALIZATION_01_WAIT_INDEPENDENT_REVIEW DOC=%s TIP=%s FETCH_HEAD=%s forwards=15488 semantic=NOT_ASSESSED natural_single=NOT_ESTIMABLE next_allowed=INDEPENDENT_REVIEW_ONLY\n' "$DOC" "$TIP" "$(git rev-parse FETCH_HEAD)"
