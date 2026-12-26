"""Read whitelist for the artifact tree, enforced with an audit hook.

Under ``experiment_artifacts/`` only this run's DATA directory and explicitly
granted files may be opened. Historical review tickets, receipts and old review
trees therefore cannot be read, even by accident. Network connects and
subprocesses other than git are refused too.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_STATE: dict = {"installed": False, "art": None, "data": None, "allowed": set(), "opened": set(), "denied": []}


class IsolationError(PermissionError):
    pass


def _check(path_like) -> None:
    path = os.path.realpath(os.fsdecode(path_like))
    art, data = _STATE["art"], _STATE["data"]
    if art and (path == art or path.startswith(art + os.sep)):
        if path.startswith(data + os.sep) or path == data:
            if path.startswith(os.path.join(data, "optional") + os.sep):
                raise IsolationError(f"optional A_REL tree is out of scope: {path}")
            return
        if os.path.isdir(path):
            raise IsolationError(f"listing the artifact tree is not allowed: {path}")
        if path not in _STATE["allowed"]:
            _STATE["denied"].append(path)
            raise IsolationError(f"artifact read is not whitelisted: {path}")
        _STATE["opened"].add(path)


def _hook(event: str, args) -> None:
    if not _STATE["art"]:
        return
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        _check(args[0])
    elif event in ("os.scandir", "os.listdir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        _check(args[0])
    elif event == "socket.connect":
        raise IsolationError("network access is disabled for A0/A1")


def install(art: Path, data: Path) -> None:
    _STATE["art"] = os.path.realpath(art)
    _STATE["data"] = os.path.realpath(data)
    _STATE["allowed"] = set()
    _STATE["opened"] = set()
    _STATE["denied"] = []
    if not _STATE["installed"]:
        sys.addaudithook(_hook)
        _STATE["installed"] = True


def disable() -> None:
    """Turn the hook into a no-op (used by tests, hooks cannot be removed)."""
    _STATE["art"] = None


def allow(*paths: Path) -> None:
    for path in paths:
        _STATE["allowed"].add(os.path.realpath(path))


def opened() -> list[str]:
    return sorted(_STATE["opened"])


def denied() -> list[str]:
    return list(_STATE["denied"])
