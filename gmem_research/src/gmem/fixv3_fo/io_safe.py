"""Canonical serialization, hashing, and exclusive publication."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


class Hold(Exception):
    def __init__(self, code, message="", evidence=None):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code
        self.message = message
        self.evidence = evidence


class Wait(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.code = "WAIT_RESOURCE"


def require(cond, code, message="", evidence=None):
    if not cond:
        raise Hold(code, message, evidence)


def dumps(obj) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def array_line(obj) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_bytes().decode())


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_bytes().decode().split("\n") if line]


def write_new(path, data: bytes):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.exists(), "HOLD_IMPL", f"exists {path}")
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.link(tmp, path)
    os.unlink(tmp)
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def write_json(path, obj):
    write_new(path, dumps(obj))


def write_jsonl(path, rows, arrays=False):
    write_new(path, b"".join((array_line(r) if arrays else dumps(r)) for r in rows))


def replace_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(dumps(obj))
    os.replace(tmp, path)
