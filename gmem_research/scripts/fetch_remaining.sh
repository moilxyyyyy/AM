#!/usr/bin/env bash
# Clone the three non-Alps first-round repos. Alps public bytes are already materialized.
set -euo pipefail
ROOT="/data/lxy/agent_memory/gmem_research"
VENDOR="$ROOT/vendor"
export TMPDIR="$ROOT/.tmp"
export GIT_LFS_SKIP_SMUDGE=1
mkdir -p "$VENDOR" "$ROOT/.tmp"
exec > >(tee -a "$ROOT/runs/fetch_remaining.log") 2>&1
echo "=== remaining start $(date -Is) ==="

pin() {
  local name="$1" url="$2" sha="$3"
  local dest="$VENDOR/$name"
  local attempt
  if [[ -d "$dest/.git" ]] && [[ "$(git -C "$dest" rev-parse HEAD 2>/dev/null || true)" == "$sha" ]]; then
    echo "PINNED $name $sha"
    return 0
  fi
  rm -rf "$dest"
  for attempt in 1 2 3 4 5; do
    if git clone --no-checkout "$url" "$dest"; then
      break
    fi
    echo "clone retry $attempt $name" >&2
    rm -rf "$dest"
    sleep $((attempt * 5))
  done
  git -C "$dest" checkout --detach "$sha"
  local got
  got="$(git -C "$dest" rev-parse HEAD)"
  if [[ "$got" != "$sha" ]]; then
    echo "SHA mismatch $name got $got" >&2
    exit 4
  fi
  echo "PINNED $name $got"
}

pin multiwoz-2.4 https://github.com/smartyfh/MultiWOZ2.4.git 6807c1d85f547fcaae10494d26991d2d37c90a63
pin dllm https://github.com/ZHZisZZ/dllm.git ca176752fbceec49c6b4777a2c18ae88e4eb10ed
pin dream-official https://github.com/DreamLM/Dream.git 31f94a60d187e3fd481fee3bbc2c732eb94a879c
echo "=== remaining done $(date -Is) ==="
