"""Worker read/write whitelist enforced with a Python audit hook.

Not a system sandbox: it covers Python-level open/listdir/scandir/rename/remove,
socket connections and subprocess launches inside the worker process.
"""

from __future__ import annotations

import os
import sys

_S: dict = {"on": False, "guarded": (), "read": (), "write": (), "opened": set(), "denied": [], "compilers": set()}


def _under(path: str, roots) -> bool:
    return any(path == r or path.startswith(r + os.sep) for r in roots)


def _real(p) -> str:
    return os.path.realpath(os.fsdecode(p))


def _hook(event, args):
    if not _S["on"]:
        return
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        path = _real(args[0])
        mode, flags = (args[1] if len(args) > 1 else None), (args[2] if len(args) > 2 else 0)
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND))
        if writing:
            if path != "/dev/null" and not _under(path, _S["write"]):
                _S["denied"].append("write:" + path)
                raise PermissionError(f"write outside worker area: {path}")
            return
        if _under(path, _S["guarded"]) and not (_under(path, _S["read"]) or _under(path, _S["write"])):
            _S["denied"].append("read:" + path)
            raise PermissionError(f"read not whitelisted: {path}")
        _S["opened"].add(path)
    elif event in ("os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        path = _real(args[0])
        if _under(path, _S["guarded"]) and not (_under(path, _S["read"]) or _under(path, _S["write"])):
            _S["denied"].append("list:" + path)
            raise PermissionError(f"list not whitelisted: {path}")
    elif event in ("os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.truncate", "shutil.rmtree") and args:
        for a in args[:2]:
            if isinstance(a, (str, bytes, os.PathLike)):
                path = _real(a)
                if _under(path, _S["guarded"] + _S["write"]) and not _under(path, _S["write"]):
                    _S["denied"].append("mutate:" + path)
                    raise PermissionError(f"mutation outside worker area: {path}")
    elif event == "socket.connect":
        _S["denied"].append("network")
        raise PermissionError("network disabled in worker")
    elif event == "subprocess.Popen":
        exe = os.fsdecode(args[0]) if args and args[0] is not None else ""
        argv = args[1] if len(args) > 1 and isinstance(args[1], (list, tuple)) else []
        words = [exe] + [os.fsdecode(x) for x in argv if isinstance(x, (str, bytes))]
        text = " ".join(words)
        python_child = os.path.basename(exe).startswith("python") or any(os.path.basename(w).startswith("python") for w in words[:1])
        if python_child or "gmem" in text:
            _S["denied"].append("subprocess:" + text[:200])
            raise PermissionError("launching another Python or inference process is disabled in worker")
        _S.setdefault("compilers", set()).add(os.path.basename(exe) or text[:80])


def install(read, write, guarded) -> None:
    _S.update(on=True, guarded=tuple(_real(p) for p in guarded), read=tuple(_real(p) for p in read), write=tuple(_real(p) for p in write), opened=set(), denied=[])
    if not _S.get("hooked"):
        sys.addaudithook(_hook)
        _S["hooked"] = True


def disable() -> None:
    _S["on"] = False


def report() -> dict:
    return {"opened": sorted(_S["opened"]), "denied": sorted(set(_S["denied"])), "compiler_subprocesses": sorted(_S.get("compilers", ())), "scope": "python audit hook (open/list/mutate/socket/subprocess)"}
