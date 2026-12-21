import json
import os
from pathlib import Path

import pytest

from gmem.experiment.evidence_v3 import locate_item
from gmem.experiment.private_root import PrivateRootError
from gmem.experiment.review import (
    actions_for,
    double_subset,
    export_batch,
    import_batch,
    row_key,
    signature,
)
from gmem.state.wire import dumps_sorted


def test_same_turn_number_in_history_and_new_dialogue_stay_distinct():
    view = {
        "H": [{"ref": "H:000000", "role": "user", "text": "I like tea", "begin": 0, "end": 10}],
        "N": [{"ref": "N:000000", "role": "user", "text": "I switched to coffee", "begin": 0, "end": 20}],
        "D": [],
    }
    report = locate_item({"evidence": {"text": "switched to coffee", "role": "user"}}, view)
    assert report["L"] == "located"
    assert report["fragments"][0]["hits"][0]["ref"] == "N:000000"


def test_automatic_hit_is_not_a_yes_label():
    view = {
        "H": [],
        "N": [{"ref": "N:000000", "role": "user", "text": "I like tea", "begin": 0, "end": 10}],
        "D": [],
    }
    report = locate_item({"evidence": {"text": "I like tea"}}, view)
    assert report["L"] == "located"
    assert "YES" not in report.values()


def test_empty_state_adds_no_change_action():
    source = {"task": "T2", "old_items": []}
    actions = actions_for(source, [], "N")
    assert [row["action_id"] for row in actions] == ["NO_CHANGE"]


def test_double_review_subset_is_ceil_twenty_percent():
    groups = [f"g{i}" for i in range(10)]
    chosen = double_subset(groups)
    assert len(chosen) == 2
    assert chosen == double_subset(list(reversed(groups)))


def test_export_without_private_root_fails_closed(tmp_path):
    config = {"paths": {}}
    with pytest.raises(PrivateRootError):
        export_batch(config, "demo", tmp_path, "fit-pilot-60", [], "dev")


def _project_private(tmp_path: Path) -> Path:
    root = tmp_path / "private_reviews"
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    return root


def _config(project: Path) -> dict:
    return {
        "paths": {
            "project_root": str(project),
            "private_reviews_root": str(project / "private_reviews"),
        }
    }


def _row():
    return {
        "uid": "u1",
        "group_key": "g1",
        "view": "N",
        "visible_hash": "h1",
        "action_id": "ADD:0",
        "item": ["tea", "Food", None],
        "visible_text": "I like tea",
    }


def _decision(key, reviewer, decision, round_id=1):
    row = {
        "row_key": key,
        "decision": decision,
        "reason": "direct",
        "support_paths": [[{"ref": "N:000000", "begin": 0, "end": 4}]],
        "scope": "personal",
        "dependency": "unknown",
        "reviewer": reviewer,
        "round": round_id,
        "submitted_at": "2026-12-21T00:00:00Z",
    }
    content = __import__("hashlib").sha256(dumps_sorted(row).encode("utf-8")).hexdigest()
    row["signature"] = signature(reviewer, row["submitted_at"], content)
    return row


def test_import_rejects_bad_signature_and_pending_is_not_no(tmp_path):
    _project_private(tmp_path)
    config = _config(tmp_path)
    run_dir = tmp_path / "run"
    receipt = export_batch(config, "reaudit", run_dir, "batch", [_row()], "dev")
    assert receipt["status"] == "PENDING"
    assert "uid" not in receipt
    key = row_key("u1", "h1", "evidence", "ADD:0", 1)
    inbox = tmp_path / "private_reviews" / "reaudit" / "inbox" / "batch"
    inbox.mkdir(parents=True)
    bad = _decision(key, "r1", "YES")
    bad["signature"] = "0" * 64
    (inbox / "decisions.jsonl").write_text(json.dumps(bad) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        import_batch(config, "reaudit", run_dir, "batch")
    with pytest.raises(PrivateRootError):
        import_batch(config, "reaudit", run_dir, "absent")


def test_double_review_requires_two_reviewers_per_locked_row(tmp_path):
    _project_private(tmp_path)
    config = _config(tmp_path)
    run_dir = tmp_path / "run"
    rows = []
    for index in range(5):
        row = _row()
        row["uid"] = f"u{index}"
        row["group_key"] = f"g{index}"
        row["visible_hash"] = f"h{index}"
        rows.append(row)
    export_batch(config, "reaudit", run_dir, "batch", rows, "dev")
    manifest = json.loads((tmp_path / "private_reviews" / "reaudit" / "outbox" / "batch" / "manifest.json").read_text())
    inbox = tmp_path / "private_reviews" / "reaudit" / "inbox" / "batch"
    inbox.mkdir(parents=True)
    lines = []
    for key in manifest["ordered_row_keys"]:
        lines.append(json.dumps(_decision(key, "r1", "YES")))
    (inbox / "decisions.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    receipt = import_batch(config, "reaudit", run_dir, "batch")
    assert receipt["status"] == "PENDING"
    assert receipt["signed_by_agent"] is False
