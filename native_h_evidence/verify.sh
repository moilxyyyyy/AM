#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
for file in MANIFEST.sha256 SEAL.sha256 INPUTS.sha256; do
  sha256sum --status -c "native_h_evidence/$file"
done
for name in build second test; do python -I -B "native_h_evidence/$name.py"; done
