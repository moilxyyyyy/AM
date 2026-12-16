#!/usr/bin/env python3
"""Replace public AlpsBench LFS pointers with the blobs named by the pinned commit.

Downloads come from media.githubusercontent.com at the pinned SHA. A file is
kept only when its size and SHA256 match the pointer already stored in the
checkout. Hidden and private_gold paths are never requested.
"""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

ROOT = Path("/data/lxy/agent_memory/gmem_research/vendor/alps-v4")
COMMIT = "9930dc7c86aefc17b6833838b87453368807789c"
DATA = ROOT / "benchmark_data"
PREFIX = (
    "https://media.githubusercontent.com/media/ThisIsCosine/AlpsBench/"
    f"{COMMIT}/benchmark_data/"
)
PUBLIC = (
    DATA / "examples" / "task1",
    DATA / "examples" / "task2",
    DATA / "dev" / "task1",
    DATA / "dev" / "task2",
    DATA / "validation" / "task1",
    DATA / "validation" / "task2",
)
LFS_PREFIX = "version https://git-lfs.github.com/spec/v1"


def pointer_meta(path: Path) -> tuple[str, int] | None:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not text.startswith(LFS_PREFIX):
        return None
    oid = None
    size = None
    for line in text.splitlines():
        if line.startswith("oid sha256:"):
            oid = line.split(":", 1)[1].strip()
        elif line.startswith("size "):
            size = int(line.split()[1])
    if not oid or size is None:
        raise SystemExit(f"broken pointer: {path}")
    return oid, size


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "gmem-research"})
    with urllib.request.urlopen(request, timeout=120) as response, dest.open("wb") as handle:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)


def main() -> None:
    pointers = []
    for base in PUBLIC:
        if not base.exists():
            raise SystemExit(f"missing public directory: {base}")
        for path in sorted(base.rglob("*")):
            if path.is_file() and pointer_meta(path):
                pointers.append(path)
    if not pointers:
        print("NO_POINTERS")
        return
    for path in pointers:
        oid, size = pointer_meta(path)
        rel = path.relative_to(DATA).as_posix()
        url = PREFIX + rel
        temporary = path.with_name(path.name + ".download")
        print(f"GET {rel} {size}", flush=True)
        download(url, temporary)
        digest = hashlib.sha256()
        got = 0
        with temporary.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
                got += len(chunk)
        if got != size or digest.hexdigest() != oid:
            temporary.unlink(missing_ok=True)
            raise SystemExit(f"hash mismatch for {rel}: got {got} {digest.hexdigest()} expected {size} {oid}")
        temporary.replace(path)
        print(f"OK {rel} {oid}", flush=True)
    print("MATERIALIZE_OK", flush=True)


if __name__ == "__main__":
    main()
