"""Path guard for training and inference workers."""

from __future__ import annotations

import builtins
import io
import os

_denied = []
_reads = []
_writes = []
_on = False


def _under(path, roots):
    real = os.path.realpath(path)
    return any(real == r or real.startswith(r + os.sep) for r in roots)


def install(read, write, guarded):
    global _on
    if _on:
        return
    read_r = [os.path.realpath(p) for p in read]
    write_r = [os.path.realpath(p) for p in write]
    guard_r = [os.path.realpath(p) for p in guarded]
    real_open = builtins.open

    def check(path, mode):
        if not isinstance(path, (str, bytes, os.PathLike)):
            return
        text = os.fsdecode(path)
        writing = any(c in mode for c in "wax+")
        reading = ("r" in mode) or ("+" in mode) or mode == ""
        if _under(text, guard_r):
            if reading and not (_under(text, read_r) or _under(text, write_r)):
                _denied.append(text)
                raise PermissionError(text)
            if writing and not _under(text, write_r):
                _denied.append(text)
                raise PermissionError(text)
        if reading:
            _reads.append(text)
        if writing:
            _writes.append(text)

    def wrapped(file, mode="r", *args, **kwargs):
        check(file, mode)
        return real_open(file, mode, *args, **kwargs)

    builtins.open = wrapped
    io.open = wrapped
    _on = True


def snapshot():
    return {"denied": sorted(set(_denied)), "reads": sorted(set(_reads)), "writes": sorted(set(_writes))}
