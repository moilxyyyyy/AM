"""Digests and small file writers. File digests use raw bytes."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def struct_sha(obj) -> str:
    return sha256_bytes(canonical(obj).encode("utf-8"))


def atomic_write(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def write_json(path: Path, payload) -> None:
    atomic_write(path, (json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))


def write_jsonl(path: Path, rows) -> None:
    atomic_write(path, "".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n" for row in rows).encode("utf-8"))


def read_json(path: Path):
    return json.loads(Path(path).read_bytes().decode("utf-8"))


def read_jsonl(path: Path) -> list:
    return [json.loads(line) for line in Path(path).read_bytes().decode("utf-8").split("\n") if line.strip()]


def git(root: Path, *args: str, binary: bool = False):
    out = subprocess.check_output(["git", "-C", str(root), *args])
    return out if binary else out.decode("utf-8").strip()
