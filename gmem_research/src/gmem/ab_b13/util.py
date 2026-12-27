"""Digests, atomic writes and append-only logs."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

EXIT_OK, EXIT_WAIT, EXIT_HOLD, EXIT_VIOLATION = 0, 10, 20, 40


class Hold(RuntimeError):
    """A named HOLD condition (exit 20)."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


class Wait(RuntimeError):
    """Waiting for external input or a resource (exit 10)."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


class Violation(RuntimeError):
    """Isolation or integrity violation (exit 40)."""


def require(condition, code: str, message: str = "") -> None:
    if not condition:
        raise Hold(code, message)


def canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def csha(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def atomic_write(path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with tmp.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def write_json(path, payload) -> None:
    atomic_write(path, (json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))


def read_json(path):
    return json.loads(Path(path).read_bytes().decode("utf-8"))


def jsonl_bytes(rows) -> bytes:
    """One object per line; writer serialization keeps field order."""
    return "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n" for row in rows).encode("utf-8")


def write_jsonl(path, rows) -> None:
    atomic_write(path, jsonl_bytes(rows))


def read_jsonl(path) -> list:
    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_bytes().decode("utf-8").split("\n") if line]


def append_jsonl(path, row) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as handle:
        handle.write(jsonl_bytes([row]))
        handle.flush()
        os.fsync(handle.fileno())


class FileLock:
    """Non-blocking process lock; holding it never affects other users' jobs."""

    def __init__(self, path):
        self.path = Path(path)
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+")
        try:
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            raise Hold("HOLD_BUSY", f"{self.path.name} is held by another live process")
        self.handle.seek(0)
        self.handle.truncate()
        self.handle.write(f"{os.getpid()}\n")
        self.handle.flush()
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.handle, fcntl.LOCK_UN)
        self.handle.close()


def git(root, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), "-c", "core.quotePath=false", *args]).decode("utf-8").strip()


def frac(value: Fraction) -> dict:
    return {"num": value.numerator, "den": value.denominator, "value": float(value)}
