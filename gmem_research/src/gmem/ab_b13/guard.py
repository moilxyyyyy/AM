"""Per-role read/write whitelist enforced with an audit hook.

Everything under ``experiment_artifacts/``, ``gmem_research/runs/`` and the
benchmark data is denied unless whitelisted for the role. Code, models and the
virtual environment are outside the guarded trees.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from gmem.ab_b13.util import Violation

_STATE: dict = {"installed": False, "guarded": (), "allow": (), "deny": (), "opened": set(), "denied": [], "no_subprocess": False}


def _under(path: str, roots) -> bool:
    return any(path == r or path.startswith(r + os.sep) for r in roots)


def _hook(event: str, args) -> None:
    if not _STATE["guarded"]:
        return
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        path = os.path.realpath(os.fsdecode(args[0]))
        if not _under(path, _STATE["guarded"]):
            return
        allowed = _under(path, _STATE["allow"]) and not _under(path, _STATE["deny"])
        if not allowed:
            _STATE["denied"].append(path)
            raise Violation(f"read not whitelisted: {path}")
        if event == "open":
            _STATE["opened"].add(path)
    elif event == "socket.connect":
        raise Violation("network access is disabled")
    elif event == "subprocess.Popen" and _STATE["no_subprocess"]:
        command = " ".join(str(a) for a in (args[1] if len(args) > 1 and args[1] else [args[0]]))
        if "git" in command.split()[0]:
            raise Violation(f"subprocess not allowed in this role: {command[:80]}")


def guarded_roots(ctx) -> list[Path]:
    return [ctx.root / "experiment_artifacts", ctx.package / "runs", ctx.vendor / "alps-v4" / "benchmark_data"]


def role_allow(ctx, role: str, arm: str | None = None) -> tuple[list[Path], list[Path]]:
    d, o = ctx.data, ctx.out
    dev_t2 = ctx.vendor / "alps-v4" / "benchmark_data" / "dev" / "task2"
    split = ctx.split_lock
    parent = [ctx.aout / "locks" / "panel.json", ctx.aout / "locks" / "parity.json", ctx.aout / "status.json", ctx.aout / "env" / "model_fingerprints.json"]
    adata = [ctx.adata / "source" / "qualification.jsonl", ctx.adata / "freeze" / "train.jsonl", ctx.adata / "freeze" / "eval_panel.json", ctx.adata / "audit" / "masks.jsonl"]
    if role == "freeze":
        return [o, d, dev_t2, split, *parent, *adata], []
    if role == "train":
        allow = [o, d / "freeze", d / "train" / arm, d / "probe", d / "orphans", ctx.adata / "audit" / "masks.jsonl"]
        if arm == "FIX":
            allow.append(d / "train" / "FIX4")
        if arm == "B0":
            allow += [d / "train" / "BUG4", d / "train" / "FIX4"]
        return allow, [o / "structural.json"]
    if role == "infer":
        endpoint = "AR" if arm == "AR" else "FIX"
        return [o / "locks", o / "runtime", o / "run.json", o / "structural.json", d / "infer", d / "train" / endpoint / "adapter", d / "pred" / "raw", d / "pred" / "attempts"], []
    if role == "cpu":
        # Scheduling, verification, parsing, review packaging and reporting.
        return [o, d, dev_t2, split, *parent, *adata], []
    raise ValueError(role)


def install(ctx, role: str, arm: str | None = None) -> None:
    allow, deny = role_allow(ctx, role, arm)
    _STATE["guarded"] = tuple(os.path.realpath(p) for p in guarded_roots(ctx))
    _STATE["allow"] = tuple(os.path.realpath(p) for p in allow)
    _STATE["deny"] = tuple(os.path.realpath(p) for p in deny)
    _STATE["opened"] = set()
    _STATE["denied"] = []
    _STATE["no_subprocess"] = role in ("train", "infer")
    if not _STATE["installed"]:
        sys.addaudithook(_hook)
        _STATE["installed"] = True


def disable() -> None:
    _STATE["guarded"] = ()


def report() -> dict:
    return {"opened": sorted(_STATE["opened"]), "denied": sorted(set(_STATE["denied"]))}
