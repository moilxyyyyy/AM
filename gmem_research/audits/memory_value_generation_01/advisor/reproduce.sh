#!/usr/bin/env bash
set -euo pipefail
export CUDA_VISIBLE_DEVICES="" OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
R=gmem_research/audits/memory_value_generation_01/advisor
D=experiment_artifacts/memory_value_generation_01
DOC=89ea948940b7bf9cb4a3aeadbd1cdc50774944ef
if [[ ! -d "${TMPDIR:-/tmp}" || ! -w "${TMPDIR:-/tmp}" ]]; then export TMPDIR="$PWD"; fi
OUT=$(mktemp -d)
printf '%s\n' "$OUT"
(cd "$R" && sha256sum -c labels.sha256 && sha256sum --quiet -c SHA256SUMS)
python -B "$R/replay.py" > "$OUT/engineering.json"
cmp "$R/engineering.json" "$OUT/engineering.json"
python -B valuegen/audit_run.py "$D" "$DOC"
python -B "$R/check_votes.py" "$R/labels.jsonl"
python -B "$R/mutate.py" > "$OUT/mutations.txt"
cmp "$R/mutations.txt" "$OUT/mutations.txt"
LABEL_SHA=8eadce4e2f4f2cbd537a47b245f94c91bc584b1a8c4b429d7a393decb22a7bc2
python -B valuegen/score.py score "$D" "$DOC" "$OUT/result.json" "$R/labels.jsonl" "$LABEL_SHA"
python -B "$R/derive.py" "$OUT/result.json" "$R/labels.jsonl" "$OUT"
python -B - "$OUT" "$R" <<'PY'
import sys,json,math
from pathlib import Path
a,b=map(Path,sys.argv[1:])
def compare(x,y):
 if isinstance(x,dict):
  assert x.keys()==y.keys()
  for k in x: compare(x[k],y[k])
 elif isinstance(x,list):
  for u,v in zip(x,y,strict=True): compare(u,v)
 elif isinstance(x,float):assert math.isclose(x,y,rel_tol=0,abs_tol=1e-11)
 else:assert x==y
compare(*(json.loads((p/'result.json').read_bytes()) for p in (a,b)))
for f in b.glob('*.csv'):
 if f.name!='statistics.csv':assert f.read_bytes()==(a/f.name).read_bytes(),f
print('REPLAY PASS')
PY
