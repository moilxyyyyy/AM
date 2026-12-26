"""Project-local review root. Missing, escaped, or open permissions fail closed."""

from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

ARTIFACTS_DIR = "experiment_artifacts"
LEGACY_DIR = "private_reviews"

_RUN_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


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


def safe_private_run_name(run_name: str) -> str:
    if not isinstance(run_name, str) or not _RUN_NAME.fullmatch(run_name):
        raise PrivateRootError(f"unsafe run name: {run_name!r}")
    if ".." in run_name or "/" in run_name or "\\" in run_name:
        raise PrivateRootError(f"unsafe run name: {run_name!r}")
    return run_name


def map_legacy_path(path: Path, project: Path) -> Path:
    """Map ``<project>/private_reviews[/...]`` to the renamed tree, on directory boundaries only.

    The old directory is never read back: a legacy value is rewritten before use.
    """
    try:
        rel = Path(path).relative_to(Path(project) / LEGACY_DIR)
    except ValueError:
        return Path(path)
    return Path(project) / ARTIFACTS_DIR / rel


def _configured_paths(config: dict) -> tuple[Path, Path]:
    paths = config.get("paths") or {}
    project_raw = paths.get("project_root")
    new_raw = paths.get("experiment_artifacts_root")
    legacy_raw = paths.get("private_reviews_root")
    private_raw = new_raw or legacy_raw
    if not project_raw:
        raise PrivateRootError("paths.project_root is missing")
    if not private_raw:
        raise PrivateRootError("paths.private_reviews_root is missing")
    project = Path(project_raw)
    base = Path(private_raw)
    if not project.is_absolute():
        raise PrivateRootError("project_root must be an absolute path")
    if not base.is_absolute():
        raise PrivateRootError("private_reviews_root must be an absolute path")
    base = map_legacy_path(base, project)
    if new_raw and legacy_raw and map_legacy_path(Path(legacy_raw), project) != base:
        raise PrivateRootError("experiment_artifacts_root and private_reviews_root resolve to different roots")
    return project, base


def expected_private_parent(project_root: Path) -> Path:
    return Path(project_root) / ARTIFACTS_DIR


def operational_private_root(config: dict, run_name: str) -> Path:
    project, base = _configured_paths(config)
    run_name = safe_private_run_name(run_name)
    expected = expected_private_parent(project)
    # Compare unresolved configured paths first so a later resolve cannot hide a wrong root.
    if base != expected and base.resolve() != expected.resolve():
        raise PrivateRootError("private_reviews_root must be <project_root>/experiment_artifacts")
    if not _inside(base if not base.exists() else base.resolve(), project.resolve()):
        raise PrivateRootError("private_reviews_root is outside project_root")
    root = expected / run_name
    resolved_parent = expected.resolve() if expected.exists() else expected
    resolved_root = root.resolve() if root.exists() else (resolved_parent / run_name)
    if resolved_root.name != run_name:
        raise PrivateRootError("private root run directory name mismatch")
    if not _inside(resolved_root, project.resolve()):
        raise PrivateRootError("private root escaped project_root")
    if resolved_root.parent != resolved_parent.resolve() and resolved_root.parent != resolved_parent:
        # After resolving a symlink, the run directory must still sit under experiment_artifacts.
        if not _inside(resolved_root, resolved_parent if expected.exists() else expected):
            raise PrivateRootError("private root escaped the artifacts root")
    return root


def _repair_mode(path: Path) -> None:
    os.chmod(path, 0o700)


def assert_private_root(root: Path, *, create: bool = False, project_root: Path | None = None) -> Path:
    root = Path(root)
    if project_root is None:
        raise PrivateRootError("project_root is required to validate the private root")
    project = Path(project_root).resolve()
    expected_parent = expected_private_parent(project)
    if create:
        expected_parent.mkdir(parents=True, exist_ok=True)
        _repair_mode(expected_parent)
        root.mkdir(parents=True, exist_ok=True)
        _repair_mode(root)
    if not root.exists():
        raise PrivateRootError("private_reviews_root does not exist")
    resolved = root.resolve()
    resolved_parent = expected_parent.resolve() if expected_parent.exists() else expected_parent
    if not _inside(resolved, project):
        raise PrivateRootError("private_reviews_root is outside project_root")
    if resolved.parent != resolved_parent:
        raise PrivateRootError("private root escaped the artifacts root")
    if resolved.name != root.name:
        raise PrivateRootError("private root resolved name mismatch")
    if not resolved.is_dir():
        raise PrivateRootError("private_reviews_root does not exist")
    mode = stat.S_IMODE(resolved.stat().st_mode)
    if mode != 0o700:
        _repair_mode(resolved)
        mode = stat.S_IMODE(resolved.stat().st_mode)
    if mode != 0o700:
        raise PrivateRootError("private_reviews_root permissions must be 0700")
    parent_mode = stat.S_IMODE(resolved_parent.stat().st_mode) if resolved_parent.is_dir() else None
    if parent_mode is not None and parent_mode != 0o700:
        _repair_mode(resolved_parent)
        parent_mode = stat.S_IMODE(resolved_parent.stat().st_mode)
    if parent_mode is not None and parent_mode != 0o700:
        raise PrivateRootError("artifacts parent permissions must be 0700")
    if not os.access(resolved, os.R_OK | os.W_OK | os.X_OK):
        raise PrivateRootError("private_reviews_root is not readable and writable")
    return resolved


def require_private_root(config: dict, run_name: str, *, create: bool = False) -> Path:
    project, _base = _configured_paths(config)
    root = operational_private_root(config, run_name)
    return assert_private_root(root, create=create, project_root=project)
