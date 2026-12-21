import os
import stat
import subprocess
from pathlib import Path

import pytest

from gmem.experiment.private_root import PrivateRootError, assert_private_root, git_worktree

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


def test_configured_private_root_is_outside_worktree():
    import yaml

    config = yaml.safe_load((ROOT / "configs" / "v3" / "base.yaml").read_text(encoding="utf-8"))
    root = Path(config["paths"]["private_reviews_root"]).resolve()
    worktree = git_worktree(ROOT)
    assert not root.is_relative_to(worktree)


def test_private_root_inside_worktree_is_rejected(tmp_path):
    inside = ROOT / "runs" / "not_private"
    inside.mkdir(parents=True, exist_ok=True)
    os.chmod(inside, 0o700)
    with pytest.raises(PrivateRootError):
        assert_private_root(inside, create=False)


def test_private_root_outside_worktree_requires_0700(tmp_path):
    import tempfile

    outside = Path(tempfile.mkdtemp(prefix="gmem_private_", dir="/tmp"))
    os.chmod(outside, 0o755)
    worktree = git_worktree(ROOT)
    if outside.resolve().is_relative_to(worktree):
        pytest.skip("temporary directory is inside the worktree")
    with pytest.raises(PrivateRootError):
        assert_private_root(outside, create=False)
    os.chmod(outside, 0o700)
    assert assert_private_root(outside, create=False) == outside.resolve()
    assert stat.S_IMODE(outside.stat().st_mode) == 0o700


def test_review_and_raw_row_paths_are_ignored():
    samples = [
        "runs/v3_pilot42_reaudit/reviews/outbox/fit-pilot-60/queue.jsonl",
        "runs/v3_pilot42_reaudit/reviews/inbox/fit-pilot-60/decisions.jsonl",
        "runs/v3_pilot42_reaudit/multiwoz_rows/ar.json",
        "runs/v3_pilot42_reaudit/raw_rows/sample.json",
    ]
    for sample in samples:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "check-ignore", "-v", sample],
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
    )
    hits = [path for path in listed if path.startswith(banned_prefixes) or path in banned_prefixes]
    assert hits == []
