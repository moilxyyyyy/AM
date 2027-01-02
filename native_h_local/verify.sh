#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c MANIFEST.sha256
sha256sum -c SEAL.sha256
python -I -B bind.py
python -I -B analysis.py
python -I -B second.py | cmp - copy.csv
python -I -B check.py | cmp - checks.json
python -I -B test_checks.py
echo "PASS 309 / 44 dual replay, 8 mutations, model calls 0"
