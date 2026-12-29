#!/usr/bin/env bash
set -euo pipefail
export CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
bash -n lengthdiag/execute.sh
python -B -c "import numpy,sys; print(sys.version, numpy.__version__)"
python -B lengthdiag/baseline.py
python -B -u lengthdiag/test_cpu.py
