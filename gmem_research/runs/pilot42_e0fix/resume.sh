#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python -m gmem pipeline --through E0 --config configs/base.yaml --run pilot42_e0fix --resume
