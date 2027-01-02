#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c MANIFEST.sha256
sha256sum -c SEAL.sha256
python -I -B seal.py
python -I -B engineering.py | cmp - engineering.json
cd ..
R=ae8d89b348b17ea161d12c4279efa7578bc01372
D=native_h_paired_review
E=experiment_artifacts/native_h_paired
python -I -B native_h_paired/runner.py verify "$E" "$R" "$R"
python -I -B native_h_paired/after_seal.py "$E" "$R" "$R" "$D/judgments.jsonl" fa7e4eafa37e3787759042496cfdf756e1880c0b10270154762243e5b239a493
python -I -B "$D/review.py" | cmp - "$D/results.json"
python -I -B "$D/transitions.py" | cmp - "$D/transitions.txt"
echo 'PASS independent public replay, 57 pairs'
