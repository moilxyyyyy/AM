#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1
for f in competitiondiag/*.sh; do bash -n "$f"; done
python -B - <<'PY'
import sys,numpy
from pathlib import Path
print(sys.version.split()[0],numpy.__version__)
for p in sorted(Path('competitiondiag').glob('*.py')):
 compile(p.read_bytes(),str(p),'exec')
 print('compiled',p)
PY
python -B competitiondiag/test_cpu.py
python -B boundarydiag/audit_boundary.py experiment_artifacts/memory_boundary_01 92f34284abe7260bcc42a70b537b2fe134c59d9a
