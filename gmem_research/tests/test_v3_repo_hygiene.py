import os
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

from gmem.experiment.private_root import (
    PrivateRootError,
    assert_private_root,
    operational_private_root,
    require_private_root,
)

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


def _config(project: Path) -> dict:
    return {
        "paths": {
            "project_root": str(project),
            "private_reviews_root": str(project / "private_reviews"),
        }
    }


def test_configured_private_root_is_inside_project():
    config = yaml.safe_load((ROOT / "configs" / "v3" / "base.yaml").read_text(encoding="utf-8"))
    root = Path(config["paths"]["private_reviews_root"]).resolve()
    project = Path(config["paths"]["project_root"]).resolve()
    assert root == project / "private_reviews"
    assert root.is_relative_to(project)


def test_project_private_root_is_allowed(tmp_path):
    config = _config(tmp_path)
    root = require_private_root(config, "run_a", create=True)
    assert root == (tmp_path / "private_reviews" / "run_a").resolve()
    assert stat.S_IMODE(root.stat().st_mode) == 0o700
    assert stat.S_IMODE((tmp_path / "private_reviews").stat().st_mode) == 0o700


def test_private_root_outside_project_is_rejected(tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    os.chmod(outside, 0o700)
    config = {
        "paths": {
            "project_root": str(tmp_path / "project"),
            "private_reviews_root": str(outside),
        }
    }
    (tmp_path / "project").mkdir()
    with pytest.raises(PrivateRootError):
        operational_private_root(config, "run_a")


def test_symlink_escape_is_rejected(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "escape"
    outside.mkdir()
    os.chmod(outside, 0o700)
    parent = project / "private_reviews"
    parent.mkdir()
    os.chmod(parent, 0o700)
    link = parent / "run_a"
    link.symlink_to(outside)
    with pytest.raises(PrivateRootError):
        require_private_root(_config(project), "run_a", create=False)


def test_permissions_are_repaired_on_create(tmp_path):
    parent = tmp_path / "private_reviews"
    parent.mkdir()
    os.chmod(parent, 0o755)
    run = parent / "run_a"
    run.mkdir()
    os.chmod(run, 0o755)
    root = require_private_root(_config(tmp_path), "run_a", create=True)
    assert stat.S_IMODE(root.stat().st_mode) == 0o700


def test_run_name_is_appended_and_isolated(tmp_path):
    config = _config(tmp_path)
    first = operational_private_root(config, "run_a")
    second = operational_private_root(config, "run_b")
    assert first != second
    assert first.name == "run_a"
    assert second.name == "run_b"
    require_private_root(config, "run_a", create=True)
    require_private_root(config, "run_b", create=True)
    assert (tmp_path / "private_reviews" / "run_a").is_dir()
    assert (tmp_path / "private_reviews" / "run_b").is_dir()


def test_unsafe_run_name_is_rejected(tmp_path):
    with pytest.raises(PrivateRootError):
        operational_private_root(_config(tmp_path), "../escape")
    with pytest.raises(PrivateRootError):
        operational_private_root(_config(tmp_path), "run/a")


def test_assert_private_root_requires_project_root(tmp_path):
    root = tmp_path / "private_reviews" / "run_a"
    root.mkdir(parents=True)
    os.chmod(root, 0o700)
    with pytest.raises(PrivateRootError):
        assert_private_root(root, create=False)


def test_review_and_raw_row_paths_are_ignored():
    samples = [
        "runs/v3_pilot42_reaudit/reviews/outbox/fit-pilot-60/queue.jsonl",
        "runs/v3_pilot42_reaudit/reviews/inbox/fit-pilot-60/decisions.jsonl",
        "runs/v3_pilot42_reaudit/multiwoz_rows/ar.json",
        "runs/v3_pilot42_reaudit/raw_rows/sample.json",
        "private_reviews/v3_pilot42_reaudit_private01/e1/canvas_trace_illada.json",
    ]
    for sample in samples:
        cwd = ROOT if sample.startswith("runs/") else REPO
        result = subprocess.run(
            ["git", "-C", str(cwd), "check-ignore", "-v", sample],
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, sample


def test_git_index_has_no_raw_review_or_row_outputs():
    listed = subprocess.run(
        ["git", "-C", str(REPO), "ls-files"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    banned_prefixes = (
        "gmem_research/runs/v3_pilot42/reviews/outbox/",
        "gmem_research/runs/v3_pilot42/reviews/inbox/",
        "gmem_research/runs/v3_pilot42/E1/multiwoz_ar.json",
        "gmem_research/runs/v3_pilot42/E1/multiwoz_illada.json",
        "gmem_research/runs/v3_pilot42/E1/multiwoz_dream.json",
        "gmem_research/runs/v3_pilot42/E0/audit.json",
        "gmem_research/runs/v3_pilot42/E0/views.jsonl",
        "gmem_research/runs/v3_pilot42/E0/evidence_L.jsonl",
        "gmem_research/runs/v3_pilot42/locks/validation_panel.json",
        "gmem_research/runs/e1_pilot42/E1/examples_gold.jsonl",
        "gmem_research/runs/e1_pilot42/E1/examples.jsonl",
        "gmem_research/runs/e1_pilot42/E1/width.json",
        "private_reviews/",
    )
    hits = [path for path in listed if path.startswith(banned_prefixes) or path in banned_prefixes]
    assert hits == []
