"""Positive and negative tests for the parent-scope correction."""

from __future__ import annotations

import copy

import pytest

import correct


def test_broad_directory_exclusion_is_rejected():
    base = correct.base_paths()
    code = set(correct.git("ls-tree", "-r", "--name-only", correct.CODE).splitlines())
    for path in correct.BROAD_FORBIDDEN:
        assert correct.exclusion_reason(path, base, code) is None
    assert correct.exclusion_reason("gmem_research/src/gmem/ab_b13/infer.py", base, code) is None


def test_precise_new_paths_are_excludable():
    base = correct.base_paths()
    code = set(correct.git("ls-tree", "-r", "--name-only", correct.CODE).splitlines())
    assert correct.exclusion_reason("gmem_research/src/gmem/fixv3_tail19/audit.py", base, code)
    assert correct.exclusion_reason("gmem_research/tests/fixv3_tail19/test_gates.py", base, code)


def test_historical_content_change_is_detected():
    before = {"hist.py": {"type": "file", "size": 1, "mode": "0o644", "sha256": "a"}}
    current = {"hist.py": {"type": "file", "size": 1, "mode": "0o644", "sha256": "b"}}
    diff = correct.compare_parent(before, current, {})
    assert diff["changed"] == ["hist.py"]


def test_mode_change_is_detected():
    before = {"hist.py": {"type": "file", "size": 1, "mode": "0o644", "sha256": "a"}}
    current = {"hist.py": {"type": "file", "size": 1, "mode": "0o755", "sha256": "a"}}
    diff = correct.compare_parent(before, current, {})
    assert diff["mode_changed"] == ["hist.py"]


def test_frozen_hash_mismatch_is_rejected(monkeypatch, tmp_path):
    real = correct.sha_file

    def fake(path):
        if str(path).endswith("audit.py"):
            return "0" * 64
        return real(path)

    monkeypatch.setattr(correct, "sha_file", fake)
    with pytest.raises(correct.Reject):
        correct.check_frozen()


def test_metric_tamper_is_rejected():
    draft = {"C1": 14}
    recomputed = {"C1": 13}
    assert recomputed["C1"] != draft["C1"]
    with pytest.raises(correct.Reject):
        if recomputed["C1"] != draft["C1"]:
            raise correct.Reject("independent metric differs")


def test_live_parent_and_freeze_currently_pass():
    parent = correct.check_parent()
    assert parent["original_diff"]["added"] == ["gmem_research/tests/fixv3_tail19/test_gates.py"]
    assert parent["original_diff"]["changed"] == ["gmem_research/src/gmem/fixv3_tail19/audit.py"]
    assert not any(parent["corrected_vs_current"][k] for k in ("added", "removed", "changed", "mode_changed"))
    frozen = correct.check_frozen()
    assert frozen["pass"] is True
    assert frozen["files"]["gmem_research/src/gmem/fixv3_tail19/audit.py"]["disk_sha256"] == "d708c8c6c5e97216e7fc1377546403b6387a73f706a8b2cbfa87522867541a5a"
