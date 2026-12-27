"""Paths, hashing, strict JSON, locks and the command log. Standard library only."""

from __future__ import annotations

import datetime as _dt
import fcntl
import hashlib
import json
import os
import subprocess
from pathlib import Path

from gmem.fixv3_tail19 import BASE_COMMIT, RUN_ID

EXIT_OK, EXIT_WAIT, EXIT_HOLD, EXIT_VIOLATION = 0, 10, 20, 30

REGISTERED = {
    "run_id": "fixv3_tail19_01",
    "base_commit": BASE_COMMIT,
    "parent_run_id": "b13-20261227-e4f76220",
    "model": "/data/lxy/agent_memory/models/iLLaDA-8B-Instruct",
    "endpoint": "FIX",
    "task": "T2",
    "view": "H",
    "plan": "P_STAR",
    "assumption": "S_ASSUMED",
    "seed": 42,
    "arms": ["J0", "T1"],
    "decode": {"mode": "joint", "steps": 64, "width": 96, "batch_size": 1, "context": 8192, "mask": 5, "eos": 2, "cfg_scale": 0, "temperature": 0},
    "edit": {"slot": 0, "offset": 95, "old_id": 220, "new_id": 2, "when": "after_commit", "times": 1},
    "gpu": {"max_workers": 2, "shared": True, "poll_seconds": 30, "resource_retry": 1},
    "decision": {"high": 5, "low": 1, "min_readable_pairs": 12, "body_low": 3},
    "train": False,
    "review": False,
    "serial": False,
}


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
    return canonical(row) + b"\n"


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
    atomic_write(path, canonical(obj) + b"\n")


def write_jsonl(path, rows) -> None:
    atomic_write(path, b"".join(line_bytes(r) for r in rows))


def write_text(path, text: str) -> None:
    atomic_write(path, text.encode("utf-8"))


def publish_new(path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.exists(), "HOLD_IMPL", f"refusing to overwrite {path}")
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


def load_config(path) -> dict:
    import yaml

    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    require(isinstance(raw, dict), "HOLD_CONFIG", "config is not a mapping")
    require(set(raw) == set(REGISTERED), "HOLD_CONFIG", f"config keys {sorted(set(raw) ^ set(REGISTERED))}")
    for key, want in REGISTERED.items():
        got = raw[key]
        require(type(got) is type(want) or (isinstance(want, dict) and isinstance(got, dict)), "HOLD_CONFIG", f"type of {key}")
        if isinstance(want, dict):
            require(set(got) == set(want), "HOLD_CONFIG", f"keys of {key}")
            for sub, val in want.items():
                require(type(got[sub]) is type(val) and got[sub] == val, "HOLD_CONFIG", f"{key}.{sub}")
        else:
            require(got == want, "HOLD_CONFIG", f"value of {key}")
    return raw


class Ctx:
    def __init__(self, root, cfg: dict, cfg_path=None):
        self.root = Path(root).resolve()
        self.cfg = cfg
        self.cfg_path = Path(cfg_path).resolve() if cfg_path else None
        self.pkg = self.root / "gmem_research"
        self.b = self.root / "experiment_artifacts" / "ab_maskfix_b13"
        self.l = self.pkg / "runs" / "ab_maskfix_b13"
        self.g = self.root / "experiment_artifacts" / "fixv3_dingo_joint_01"
        self.h = self.pkg / "runs" / "fixv3_dingo_joint_01"
        self.v = self.pkg / "runs" / "v3_h_exploratory_01" / "dingo_hfill_v1"
        self.o = self.pkg / "runs" / RUN_ID
        self.d = self.root / "experiment_artifacts" / RUN_ID
        self.w = self.root / ".local_runs" / RUN_ID
        self.model = Path(cfg["model"])
        self.qwen = self.root / "models" / "Qwen2.5-7B-Instruct"

    def lock(self, name: str) -> Path:
        return self.o / "locks" / name

    def request_file(self, seq: int) -> Path:
        return self.d / "requests" / f"{seq:03d}.json"

    def freeze_sha(self) -> str:
        return (self.o / "freeze_sha256.txt").read_text(encoding="utf-8").strip()
