#!/usr/bin/env bash
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
if [[ -f "$D/snapshot.txt" ]]; then python -B "$D/check_files.py"; fi
(cd "$D" && sha256sum -c labels.sha256)
python -B competitionrun/audit_run.py experiment_artifacts/memory_competition_01 6ef1f2df840fa7a3aa17764b3cf670df4d8109ed >"$D/public.log"
python -B "$D/verify_panel.py" >"$D/panel.log"
python -B "$D/replay.py" >"$D/replay.log"
python -B "$D/score_review.py" >"$D/score.log"
if [[ -f "$D/boundary_labels.jsonl" ]]; then python -B "$D/context_check.py" >"$D/context.log"; fi
cat "$D/public.log" "$D/panel.log" "$D/replay.log"
head -n 3 "$D/score.log"
