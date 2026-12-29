#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export OPENBLAS_NUM_THREADS=1 CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1
bash -n boundarydiag/execute.sh
python -B - <<'PY'
from pathlib import Path
import sys,numpy
print(sys.version,numpy.__version__)
for p in sorted(Path('boundarydiag').glob('*.py')):
    compile(p.read_bytes(),str(p),'exec')
    print('compiled',p)
PY
python -B -u boundarydiag/history.py
python -B -u boundarydiag/test_cpu.py

# Standalone process check with 48 synthetic pairs and all-no judgments.
python -B -u boundarydiag/smoke_cli.py
