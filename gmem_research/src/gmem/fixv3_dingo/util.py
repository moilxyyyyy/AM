"""Paths, hashing, strict JSON, locks and the command log. Standard library only."""

from __future__ import annotations

import datetime as _dt
import fcntl
import hashlib
import json
import os
import subprocess
from pathlib import Path

EXIT_OK, EXIT_WAIT, EXIT_HOLD, EXIT_VIOLATION = 0, 10, 20, 40


class Hold(Exception):
    def __init__(self, code: str, message: str = "", evidence=None):
        super().__init__(f"{code}: {message}" if message else code)
        self.code, self.message, self.evidence = code, message, evidence


class Wait(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.code = "WAIT_RESOURCE"


def require(cond, code: str, message: str = "", evidence=None) -> None:
    if not cond:
        raise Hold(code, message, evidence)


def now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="milliseconds")


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def csha(obj) -> str:
    return sha_bytes(canonical(obj))


def line_bytes(row) -> bytes:
    """New JSONL rows: UTF-8, sorted keys, compact, LF. Lone surrogates are escaped, never replaced."""
    return (json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


def read_json(path):
    return json.loads(Path(path).read_bytes().decode("utf-8"))


def read_jsonl(path) -> list:
    if not Path(path).is_file():
        return []
    return [json.loads(x) for x in Path(path).read_bytes().decode("utf-8").split("\n") if x]


def fsync_dir(path) -> None:
    fd = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fsync_dir(path.parent)


def write_json(path, obj) -> None:
    atomic_write(path, (json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))


def write_jsonl(path, rows) -> None:
    atomic_write(path, b"".join(line_bytes(r) for r in rows))


def publish_new(path, data: bytes) -> None:
    """Publish a terminal file that must not already exist."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.link(tmp, path)
    os.unlink(tmp)
    fsync_dir(path.parent)


def append_jsonl(path, row) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "ab") as f:
        f.write(line_bytes(row))
        f.flush()
        os.fsync(f.fileno())


class FileLock:
    def __init__(self, path):
        self.path = Path(path)
        self.fd = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(self.fd)
            self.fd = None
            raise Hold("HOLD_BUSY", f"lock held: {self.path.name}")
        return self

    def __exit__(self, *exc):
        if self.fd is not None:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            os.close(self.fd)
            self.fd = None


def git(root, *args) -> str:
    return subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args], check=True, capture_output=True, text=True).stdout


def git_bytes(root, *args) -> bytes:
    return subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args], check=True, capture_output=True).stdout


class Ctx:
    """All paths of one run. Tests point ``root`` at a temporary directory."""

    def __init__(self, root, cfg: dict, cfg_path=None):
        self.root = Path(root).resolve()
        self.cfg = cfg
        self.cfg_path = Path(cfg_path).resolve() if cfg_path else None
        self.pkg = self.root / "gmem_research"
        self.b = self.pkg / "runs" / "ab_maskfix_b13"
        self.t = self.root / "experiment_artifacts" / "ab_maskfix_b13"
        self.v = self.pkg / "runs" / "v3_h_exploratory_01" / "dingo_hfill_v1"
        self.o1 = self.pkg / "runs" / RUN
        self.d1 = self.root / "experiment_artifacts" / RUN
        self.w = self.root / ".local_runs" / RUN
        self.model = Path(cfg["model"]) if Path(cfg["model"]).is_absolute() and self.root == Path("/data/lxy/agent_memory") else self.root / "models" / "iLLaDA-8B-Instruct"
        self.qwen = self.root / "models" / "Qwen2.5-7B-Instruct"

    def lock(self, name: str) -> Path:
        return self.o1 / "locks" / name

    def request_file(self, seq: int) -> Path:
        return self.d1 / "requests" / f"{seq:03d}.json"



from gmem.fixv3_dingo import RUN_ID as RUN  # noqa: E402
