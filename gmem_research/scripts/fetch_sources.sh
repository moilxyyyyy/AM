#!/usr/bin/env bash
# First-round sources at the pinned commits. Does not download model weights.
set -euo pipefail

ROOT="/data/lxy/agent_memory/gmem_research"
VENDOR="$ROOT/vendor"
LFS_BIN="$ROOT/.tools/git-lfs-3.6.1/git-lfs"
LOG="$ROOT/runs/fetch.log"
mkdir -p "$VENDOR" "$ROOT/runs" "$ROOT/.tmp"
export TMPDIR="$ROOT/.tmp"
export PATH="$(dirname "$LFS_BIN"):$PATH"
export GIT_LFS_SKIP_SMUDGE=1

exec > >(tee -a "$LOG") 2>&1
echo "=== fetch start $(date -Is) ==="
git lfs version

if [[ ! -x "$LFS_BIN" ]]; then
  echo "git-lfs binary missing at $LFS_BIN" >&2
  exit 3
fi

retry() {
  local attempt
  for attempt in 1 2 3 4 5; do
    if "$@"; then
      return 0
    fi
    echo "retry $attempt failed: $*" >&2
    sleep $((attempt * 5))
  done
  return 1
}

# Local-only LFS filters. Do not touch the user or archived git config.
lfs_pull() {
  local dest="$1"
  shift
  GIT_LFS_SKIP_SMUDGE=0 git -C "$dest" \
    -c filter.lfs.process="$LFS_BIN filter-process" \
    -c filter.lfs.required=true \
    -c filter.lfs.clean="$LFS_BIN clean -- %f" \
    -c filter.lfs.smudge="$LFS_BIN smudge -- %f" \
    lfs pull "$@"
}

pin() {
  local name="$1" url="$2" sha="$3"
  local dest="$VENDOR/$name"
  if [[ -d "$dest/.git" ]] && [[ "$(git -C "$dest" rev-parse HEAD 2>/dev/null || true)" == "$sha" ]]; then
    echo "PINNED $name $sha"
    return 0
  fi
  if [[ ! -d "$dest/.git" ]]; then
    rm -rf "$dest"
    retry git clone --no-checkout "$url" "$dest"
  fi
  retry git -C "$dest" fetch --tags origin
  GIT_LFS_SKIP_SMUDGE=1 git -C "$dest" checkout --detach "$sha"
  local got
  got="$(git -C "$dest" rev-parse HEAD)"
  if [[ "$got" != "$sha" ]]; then
    echo "SHA mismatch for $name: got $got expected $sha" >&2
    exit 4
  fi
  echo "PINNED $name $got"
}

pin alps-v4 https://github.com/ThisIsCosine/AlpsBench.git 9930dc7c86aefc17b6833838b87453368807789c
lfs_pull "$VENDOR/alps-v4" \
  --include="benchmark_data/artifacts/**,benchmark_data/examples/task1/**,benchmark_data/examples/task2/**,benchmark_data/dev/task1/**,benchmark_data/dev/task2/**,benchmark_data/validation/task1/**,benchmark_data/validation/task2/**"
echo "LFS_PULL alps-v4"
pin multiwoz-2.4 https://github.com/smartyfh/MultiWOZ2.4.git 6807c1d85f547fcaae10494d26991d2d37c90a63
pin dllm https://github.com/ZHZisZZ/dllm.git ca176752fbceec49c6b4777a2c18ae88e4eb10ed
pin dream-official https://github.com/DreamLM/Dream.git 31f94a60d187e3fd481fee3bbc2c732eb94a879c

if [[ -f "$VENDOR/multiwoz-2.4/.gitattributes" ]] && grep -q "filter=lfs" "$VENDOR/multiwoz-2.4/.gitattributes"; then
  lfs_pull "$VENDOR/multiwoz-2.4"
  echo "LFS_PULL multiwoz-2.4"
else
  echo "NO_LFS multiwoz-2.4"
fi

python3 - <<'PY'
from pathlib import Path
root = Path("/data/lxy/agent_memory/gmem_research/vendor/alps-v4/benchmark_data")
public = [
    root / "artifacts",
    root / "examples" / "task1",
    root / "examples" / "task2",
    root / "dev" / "task1",
    root / "dev" / "task2",
    root / "validation" / "task1",
    root / "validation" / "task2",
]
needles = []
for base in public:
    if not base.exists():
        print(f"MISSING_PUBLIC {base}")
        raise SystemExit(3)
    for path in base.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")[:200]
        if text.startswith("version https://git-lfs.github.com/spec/v1"):
            needles.append(str(path))
if needles:
    print("LFS_POINTER_REMAINING")
    for item in needles:
        print(item)
    raise SystemExit(3)
print("LFS_POINTERS_CLEAR")
PY

echo "=== fetch done $(date -Is) ==="
