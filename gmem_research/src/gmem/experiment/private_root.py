"""Repository-external review root. Missing, in-tree, or open permissions fail closed."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path


class PrivateRootError(RuntimeError):
    pass


def git_worktree(start: Path) -> Path:
    probe = start if start.is_dir() else start.parent
    result = subprocess.run(
        ["git", "-C", str(probe), "rev-parse", "--show-toplevel"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise PrivateRootError("git worktree could not be resolved")
    return Path(result.stdout.strip()).resolve()


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def operational_private_root(config: dict, run_name: str) -> Path:
    paths = config.get("paths") or {}
    raw = paths.get("private_reviews_root")
    if not raw:
        raise PrivateRootError("paths.private_reviews_root is missing")
    base = Path(raw)
    if not base.is_absolute():
        raise PrivateRootError("private_reviews_root must be an absolute path")
    # v3.2 section 12.1 stores each run under the configured parent.
    root = base if base.name == run_name else base / run_name
    return root


def assert_private_root(root: Path, *, create: bool = False) -> Path:
    root = Path(root)
    package = Path(__file__).resolve().parents[3]
    worktree = git_worktree(package)
    resolved = root if root.exists() else root.parent
    if _inside(root, worktree) or _inside(resolved, worktree):
        raise PrivateRootError("private_reviews_root is inside the git worktree")
    if create:
        root.mkdir(parents=True, exist_ok=True)
        os.chmod(root, 0o700)
    if not root.is_dir():
        raise PrivateRootError("private_reviews_root does not exist")
    mode = stat.S_IMODE(root.stat().st_mode)
    if mode & 0o077:
        raise PrivateRootError("private_reviews_root permissions must be 0700")
    if not os.access(root, os.R_OK | os.W_OK | os.X_OK):
        raise PrivateRootError("private_reviews_root is not readable and writable")
    return root.resolve()


def require_private_root(config: dict, run_name: str, *, create: bool = False) -> Path:
    return assert_private_root(operational_private_root(config, run_name), create=create)
