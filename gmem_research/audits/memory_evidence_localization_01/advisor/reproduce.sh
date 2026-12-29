#!/usr/bin/env bash
# Working directory must be the result snapshot root. Keep archived files intact.
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
o=$(mktemp -d "${TMPDIR:-$PWD}/loc_check.XXXXXXXX")
cp "$src"/*.py "$src"/{labels.jsonl,labels.sha256,github.json,blobs.txt} "$o/"
(cd "$o" && sha256sum -c labels.sha256)
doc=96de3e86cd893c2e46b51252e66b5560b3140c17
d=experiment_artifacts/memory_evidence_localization_01
python -B localization/score.py reading "$d" "$doc" "$o/reading.jsonl"
python -B "$o/replay.py" | tee "$o/replay.log"
python -B localization/score.py score "$d" "$doc" "$o/result.json" "$o/labels.jsonl" 60827113e6f341c0bf8fae450524b4427c2bf9c73dd40dd6d0d63a5db930aed5
python -B "$o/extract.py" >"$o/detail.log"
python -B "$o/diagnose.py" >"$o/diagnose.log"
python -B "$o/robust.py" | tee "$o/robust.log"
sha256sum "$o/result.json"
printf 'Recomputed files in %s\n' "$o"
