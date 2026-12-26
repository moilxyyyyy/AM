#!/usr/bin/env bash
# Scope a0-a1 only: CPU commands of task §11.1. Logs stdout, stderr and exit code per step.
# Usage: scripts/ab_run_a0a1.sh <step> [<step> ...]
#   steps: tests preflight sources parity mask archive report verify status
set -u
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT/gmem_research"
unset LD_LIBRARY_PATH
export PYTHONPATH="$PWD/src"
export PYTHONHASHSEED=42 CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
PY="$PWD/.venv/bin/python"
OUT="$PWD/runs/ab_maskfix_12"
DATA="$ROOT/experiment_artifacts/ab_maskfix_12"
mkdir -p "$OUT/logs" "$OUT/tests"

ab() { "$PY" -m gmem.ab --config configs/ab/maskfix_v12.yaml --data-root "$DATA" "$@"; }

run() {
  local name="$1"; shift
  local log="$OUT/logs/$name"
  { echo "command: $*"; echo "started: $(date -u +%Y-%m-%dT%H:%M:%SZ)"; echo "head: $(git rev-parse HEAD)"; } > "$log.meta"
  "$@" > "$log.stdout" 2> "$log.stderr"
  local code=$?
  { echo "exit_code: $code"; echo "finished: $(date -u +%Y-%m-%dT%H:%M:%SZ)"; } >> "$log.meta"
  echo "== $name exit=$code"; tail -n 40 "$log.stdout"; grep -v -i 'libtinfo' "$log.stderr" | tail -n 8
  return "$code"
}

overall=0
for step in "$@"; do
  case "$step" in
    tests) AB_TEST_OUT="$OUT/tests" run pytest_ab "$PY" -m pytest -q -p no:cacheprovider tests/ab -m "not gpu and not real_review and not later_stage" --junitxml="$OUT/tests/junit_ab.xml" ;;
    preflight) run preflight ab preflight ;;
    sources) run audit_sources ab audit sources ;;
    parity) run audit_parity ab audit parity ;;
    mask) run audit_mask ab audit mask ;;
    archive) run audit_archive ab audit archive ;;
    report) run report ab report --scope a0-a1 ;;
    verify) run verify ab verify --scope a0-a1 ;;
    status) run status ab status --scope a0-a1 ;;
    *) echo "unknown step $step" >&2; exit 2 ;;
  esac
  code=$?
  [ "$code" -ne 0 ] && overall=$code
done
exit "$overall"
