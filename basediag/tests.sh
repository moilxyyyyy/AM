#!/bin/bash
set -eu
export OPENBLAS_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=""
d="$(dirname "$0")"
python -B "$d/test_cpu.py"
python -B "$d/test_flow.py"
