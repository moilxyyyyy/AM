"""Paths, hashing, strict JSON and locks. Standard library only."""

from __future__ import annotations

import datetime as _dt
import fcntl
import hashlib
import json
import os
import subprocess
from pathlib import Path

EXIT_OK, EXIT_WAIT, EXIT_HOLD, EXIT_GUARD = 0, 10, 20, 30

REGISTERED = {
    "run_id": "fixv3_fixed_pos19_01",
    "base_commit": "c5ce8680cfdb7114f4bc8f65221070106b3d9237",
    "parent": "fixv3_tail19_01",
    "model": "/data/lxy/agent_memory/models/iLLaDA-8B-Instruct",
    "endpoint": "FIX",
    "task": "T2",
    "view": "H",
    "panel": "inner_dev",
    "assumption": "S_ASSUMED",
    "plan": "P_STAR",
    "schema": "value_label_time_scope",
    "seed": 42,
    "arms": ["Fixed-J0", "Fixed-T1"],
    "schedule": "J0_POSITIONS_ONLY",
    "decode": {"mode": "joint", "width": 96, "slots": 2, "steps": 64, "k": 3, "context": 8192, "batch_size": 1, "mask": 5, "eos": 2, "temperature": 0, "cfg_scale": 0},
    "edit": {"arm": "Fixed-T1", "slot": 0, "offset": 95, "old_id": 220, "new_id": 2, "when": "after_commit", "times": 1},
    "pilot": [2, 3],
    "gpu": {"max_workers": 2, "shared": True, "poll_seconds": 30, "resource_retry": 1},
    "decision": {"same_min": 9, "change_max_for_dependence": 4, "change_min_for_persistence": 10, "max_loss": 1},
    "train": False,
    "serial": False,
    "review": False,
}


class Hold(Exception):
    def __init__(self, code, message="", evidence=None):
        super().__init__(f"{code}: {message}" if message else code)
        self.code, self.message, self.evidence = code, message, evidence


class Wait(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.code = "WAIT_RESOURCE"


def require(cond, code, message="", evidence=None):
    if not cond:
        raise Hold(code, message, evidence)


def now():
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="milliseconds")


def sha_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def csha(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_bytes().decode("utf-8"))


def read_jsonl(path):
    return [json.loads(x) for x in Path(path).read_bytes().decode("utf-8").split("\n") if x]


def write_bytes(path, data: bytes):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_json(path, obj):
    write_bytes(path, canonical(obj) + b"\n")


def write_jsonl(path, rows):
    write_bytes(path, b"".join(canonical(r) + b"\n" for r in rows))


def publish_new(path, data: bytes):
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


def append_jsonl(path, row):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "ab") as f:
        f.write(canonical(row) + b"\n")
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
            raise Hold("HOLD_BUSY", self.path.name)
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


def _no_dupes(loader, node, deep=False):
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        require(key not in mapping, "HOLD_CONFIG", f"duplicate key {key}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


def load_config(path) -> dict:
    import yaml

    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_dupes)
    raw = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=Loader)
    require(isinstance(raw, dict) and set(raw) == set(REGISTERED), "HOLD_CONFIG", "config keys")
    for key, want in REGISTERED.items():
        got = raw[key]
        if isinstance(want, dict):
            require(isinstance(got, dict) and set(got) == set(want), "HOLD_CONFIG", key)
            for sub, val in want.items():
                require(type(got[sub]) is type(val) and got[sub] == val, "HOLD_CONFIG", f"{key}.{sub}")
        elif isinstance(want, list):
            require(type(got) is list and got == want and all(type(a) is type(b) for a, b in zip(got, want)), "HOLD_CONFIG", key)
        else:
            require(type(got) is type(want) and got == want, "HOLD_CONFIG", key)
    return raw


class Ctx:
    def __init__(self, root, cfg, cfg_path=None):
        self.root = Path(root).resolve()
        self.cfg = cfg
        self.cfg_path = Path(cfg_path).resolve() if cfg_path else None
        self.pkg = self.root / "gmem_research"
        self.b = self.root / "experiment_artifacts/ab_maskfix_b13"
        self.l = self.pkg / "runs/ab_maskfix_b13"
        self.t = self.root / "experiment_artifacts/fixv3_tail19_01"
        self.h = self.pkg / "runs/fixv3_tail19_01"
        self.c = self.pkg / "audits/fixv3_tail19_01/parent_scope_correction_01"
        self.v = self.pkg / "runs/v3_h_exploratory_01/dingo_hfill_v1"
        self.o = self.pkg / "runs/fixv3_fixed_pos19_01"
        self.d = self.root / "experiment_artifacts/fixv3_fixed_pos19_01"
        self.w = self.root / ".local_runs/fixv3_fixed_pos19_01"
        self.model = Path(cfg["model"])

    def request_file(self, seq: int) -> Path:
        return self.d / "requests" / f"{seq:03d}.json"

    def freeze_sha(self) -> str:
        return (self.o / "freeze_sha256.txt").read_text(encoding="utf-8").strip()
