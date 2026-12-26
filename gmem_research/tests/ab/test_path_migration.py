"""§1.1 path compatibility. Synthetic trees only; no historical artifact is read."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

from gmem.experiment.private_root import (
    PrivateRootError,
    _configured_paths,
    map_legacy_path,
    operational_private_root,
    require_private_root,
)

ROOT = Path(__file__).resolve().parents[2]


def _config(project: Path, **paths) -> dict:
    return {"paths": {"project_root": str(project), **{k: str(v) for k, v in paths.items()}}}


def test_new_key_legacy_key_and_both_resolve_to_new_root(tmp_path):
    new = tmp_path / "experiment_artifacts"
    old = tmp_path / "private_reviews"
    for paths in (
        {"experiment_artifacts_root": new},
        {"private_reviews_root": old},
        {"private_reviews_root": new},
        {"experiment_artifacts_root": new, "private_reviews_root": old},
    ):
        assert _configured_paths(_config(tmp_path, **paths))[1] == new


def test_conflicting_keys_are_rejected(tmp_path):
    with pytest.raises(PrivateRootError, match="different roots"):
        _configured_paths(_config(tmp_path, experiment_artifacts_root=tmp_path / "experiment_artifacts", private_reviews_root=tmp_path / "elsewhere"))


def test_mapping_respects_directory_boundaries(tmp_path):
    assert map_legacy_path(tmp_path / "private_reviews" / "r" / "a.json", tmp_path) == tmp_path / "experiment_artifacts" / "r" / "a.json"
    sibling = tmp_path / "private_reviews_old" / "a"
    assert map_legacy_path(sibling, tmp_path) == sibling
    outside = Path("/somewhere/private_reviews/a")
    assert map_legacy_path(outside, tmp_path) == outside


def test_absolute_path_outside_project_is_rejected(tmp_path):
    with pytest.raises(PrivateRootError):
        operational_private_root(_config(tmp_path, experiment_artifacts_root=tmp_path.parent / "experiment_artifacts"), "run_a")


def test_legacy_config_never_creates_the_old_directory_and_repeats_are_stable(tmp_path):
    config = _config(tmp_path, private_reviews_root=tmp_path / "private_reviews")
    first = require_private_root(config, "run_a", create=True)
    second = require_private_root(config, "run_a", create=True)
    assert first == second == (tmp_path / "experiment_artifacts" / "run_a").resolve()
    assert not (tmp_path / "private_reviews").exists()


@pytest.mark.parametrize("name", ["base.yaml", "h_exploratory.yaml"])
def test_active_configs_point_both_keys_at_new_root(name):
    paths = yaml.safe_load((ROOT / "configs" / "v3" / name).read_text(encoding="utf-8"))["paths"]
    assert paths["experiment_artifacts_root"] == paths["private_reviews_root"]
    assert Path(paths["experiment_artifacts_root"]).name == "experiment_artifacts"


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], text=True)


def test_rename_keeps_ignored_and_untracked_files_and_history_bytes(tmp_path):
    repo = tmp_path / "repo"
    (repo / "private_reviews" / "run").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / ".gitignore").write_text("*.log\n")
    payload = b'{"a":1}\r\nno-final-newline'
    (repo / "private_reviews" / "run" / "tracked.jsonl").write_bytes(payload)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    base = _git(repo, "rev-parse", "HEAD").strip()
    (repo / "private_reviews" / "run" / "untracked.txt").write_text("u")
    (repo / "private_reviews" / "run" / "ignored.log").write_text("i")
    _git(repo, "mv", "--", "private_reviews", "experiment_artifacts")
    moved = repo / "experiment_artifacts" / "run"
    assert sorted(p.name for p in moved.iterdir()) == ["ignored.log", "tracked.jsonl", "untracked.txt"]
    assert not (repo / "private_reviews").exists()
    historic = subprocess.check_output(["git", "-C", str(repo), "show", f"{base}:private_reviews/run/tracked.jsonl"])
    assert historic == (moved / "tracked.jsonl").read_bytes() == payload


def test_snapshot_refuses_when_both_trees_exist(tmp_path):
    repo = tmp_path / "repo"
    (repo / "private_reviews").mkdir(parents=True)
    (repo / "experiment_artifacts").mkdir()
    _git(repo, "init", "-q")
    (repo / "private_reviews" / "same.txt").write_text("a")
    (repo / "experiment_artifacts" / "same.txt").write_text("b")
    result = subprocess.run(
        ["python3", str(ROOT / "scripts" / "ab_path_inventory.py"), "snapshot", str(tmp_path / "s.json")],
        cwd=repo, capture_output=True, text=True,
    )
    assert result.returncode != 0 and "already exists" in result.stderr
    assert (repo / "private_reviews" / "same.txt").read_text() == "a"
    assert (repo / "experiment_artifacts" / "same.txt").read_text() == "b"
