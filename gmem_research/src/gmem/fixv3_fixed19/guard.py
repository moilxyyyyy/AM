"""Worker audit hook. Write permission does not grant read permission."""

from __future__ import annotations

import os
import sys

_S = {"on": False, "guarded": (), "read": (), "write": (), "opened": set(), "denied": [], "compilers": set()}


def _under(path, roots):
    return any(path == r or path.startswith(r + os.sep) for r in roots)


def _real(p):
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
                raise PermissionError(path)
            return
        if _under(path, _S["guarded"]) and not _under(path, _S["read"]):
            _S["denied"].append("read:" + path)
            raise PermissionError(path)
        _S["opened"].add(path)
    elif event in ("os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        path = _real(args[0])
        if _under(path, _S["guarded"]) and not _under(path, _S["read"]):
            _S["denied"].append("list:" + path)
            raise PermissionError(path)
    elif event == "socket.connect":
        _S["denied"].append("network")
        raise PermissionError("network")
    elif event == "subprocess.Popen":
        exe = os.fsdecode(args[0]) if args and args[0] is not None else ""
        if os.path.basename(exe).startswith("python"):
            _S["denied"].append("subprocess")
            raise PermissionError("subprocess")
        _S["compilers"].add(os.path.basename(exe))


def install(read, write, guarded):
    _S.update(on=True, guarded=tuple(_real(p) for p in guarded), read=tuple(_real(p) for p in read), write=tuple(_real(p) for p in write), opened=set(), denied=[], compilers=set())
    if not _S.get("hooked"):
        sys.addaudithook(_hook)
        _S["hooked"] = True


def report():
    return {"opened": sorted(_S["opened"]), "denied": sorted(set(_S["denied"])), "compiler_subprocesses": sorted(_S["compilers"]),
            "scope": "python audit hook; write permission does not grant read"}
