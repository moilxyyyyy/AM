"""Process-local read/write audit for the probe worker."""

from __future__ import annotations

import builtins
import io
import os
import sys
from pathlib import Path

_installed = False
_reads = []
_writes = []
_denied = []


def _under(path, roots):
    try:
        real = os.path.realpath(path)
    except OSError:
        return False
    return any(real == r or real.startswith(r + os.sep) for r in roots)


def install(read, write, guarded):
    global _installed
    if _installed:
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
            if reading and not _under(text, read_r) and not _under(text, write_r):
                _denied.append(text)
                raise PermissionError(f"read denied: {text}")
            if writing and not _under(text, write_r):
                _denied.append(text)
                raise PermissionError(f"write denied: {text}")
        if reading:
            _reads.append(text)
        if writing:
            _writes.append(text)

    def guarded_open(file, mode="r", *args, **kwargs):
        check(file, mode)
        return real_open(file, mode, *args, **kwargs)

    builtins.open = guarded_open
    io.open = guarded_open
    _installed = True


def snapshot():
    return {"reads": sorted(set(_reads)), "writes": sorted(set(_writes)), "denied": sorted(set(_denied))}
