import hashlib
import json
import os
from pathlib import Path

import pytest

from gmem.experiment.review import (
    double_subset,
    export_view_batch,
    import_batch,
    row_key,
    sha_file,
    verify_imported_batch,
)
from gmem.experiment.review_metadata import (
    load_trusted_views,
    reconstruct_logical_groups,
    validate_batch_metadata,
)
from gmem.experiment.review_preflight import preflight_review_batches
from gmem.report.decision_v3 import decide_g0

PACKAGE = Path(__file__).resolve().parents[1]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _config(project: Path) -> dict:
    return {
        "paths": {
            "project_root": str(project),
            "private_reviews_root": str(project / "experiment_artifacts"),
            "package_root": str(PACKAGE),
        }
    }


def _project_private(tmp_path: Path) -> Path:
    root = tmp_path / "experiment_artifacts"
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    return root


def _row(uid="u1", group="g1", view="N", action="ADD:0", text=None):
    return {
        "uid": uid,
        "group_key": group,
        "task": "T2" if view != "D" else "T1",
        "view": view,
        "visible_hash": f"h-{uid}-{view}",
        "action_id": action,
        "item": ["tea", "Food", None],
        "visible_text": text or 'O:000000 ["tea","Food",null]\nN:000000 user: I like tea',
    }


def _decision(key, reviewer, decision="YES", manifest=None):
    roles = (manifest or {}).get("reviewer_roles") or {
        "gemini_web": "primary",
        "grok_cursor_ask": "secondary",
        "chatgpt_web": "adjudicator",
    }
    spec = (roles[reviewer], 2 if reviewer == "chatgpt_web" else 1)
    row = {
        "row_key": key,
        "decision": decision,
        "reason": "direct" if decision == "YES" else "missing_ref",
        "support_paths": [[{"ref": "N:000000", "begin": 0, "end": 1}]] if decision == "YES" else [],
        "scope": "personal",
        "dependency": "unknown",
        "reviewer": reviewer,
        "reviewer_role": spec[0],
        "model_version": "Grok 4.7" if reviewer == "grok_cursor_ask" else "web-ui-label",
        "round": spec[1],
        "submitted_at": "2026-12-21T00:00:00Z",
    }
    return row


def _fill_hashes(row, manifest, packet_sha=None):
    reviewer = row["reviewer"]
    row["prompt_sha256"] = manifest["prompt_sha256"][reviewer]
    row["queue_sha256"] = manifest["reviewer_queue_sha256"][reviewer]
    if reviewer == "chatgpt_web":
        row["packet_sha256"] = packet_sha
        row["adjudication_note"] = "Independently rechecked the visible evidence and A/B paths."
    return row


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def _export_n(tmp_path, rows, groups=None, logical="batch"):
    _project_private(tmp_path)
    config = _config(tmp_path)
    run_dir = tmp_path / "reaudit"
    logical_groups = groups or sorted({row["group_key"] for row in rows})
    receipt = export_view_batch(config, "reaudit", run_dir, logical, "N", rows, "dev", logical_groups)
    outbox = tmp_path / "experiment_artifacts" / "reaudit" / "outbox" / f"{logical}-N"
    manifest = json.loads((outbox / "manifest.json").read_text(encoding="utf-8"))
    return config, run_dir, receipt, manifest, outbox


def _write_views(tmp_path, rows, placement="fit"):
    private = tmp_path / "experiment_artifacts" / "reaudit"
    views = []
    seen = set()
    for row in rows:
        key = (row["uid"], row["view"])
        if key in seen:
            continue
        seen.add(key)
        views.append(
            {
                "uid": row["uid"],
                "group_key": row["group_key"],
                "placement": placement,
                "task": row["task"],
                "kind": row["view"],
                "visible_hash": row["visible_hash"],
                "I": 1,
                "F": 1,
                "n": 2,
            }
        )
    path = private / "e0" / "views.jsonl"
    _write_jsonl(path, views)
    return path, views


def _write_audit(run_dir: Path, views_path: Path) -> None:
    audit = {
        "split_ok": True,
        "replay_failures": [],
        "schema_drift": [],
        "reverse_mismatch": False,
        "oracle": {"ok": True},
        "fit_unrepresentable": {"T1": 0.05, "T2": 0.01},
        "fit_unrepresentable_counts": {"total": {"T1": 385, "T2": 385}},
        "I_status": "DONE",
        "label_null_review": {"count": 1, "sha256": "abc", "status": "PENDING"},
        "row_artifact_sha256": {"views_sha256": sha_file(views_path)},
    }
    path = run_dir / "E0" / "audit.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(audit), encoding="utf-8")


def _complete_import(config, run_dir, manifest, outbox, decisions=None):
    inbox = outbox.parent.parent / "inbox" / manifest["batch_id"]
    decisions = decisions or {}
    queue = {
        json.loads(line)["row_key"]: json.loads(line)
        for line in (outbox / "queue.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    }
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    double_keys = [key for key in manifest["ordered_row_keys"] if row_groups[key] in set(manifest["double_review_groups"])]
    gemini_keys = manifest["ordered_row_keys"] if manifest["reviewer_roles"]["gemini_web"] == "primary" else double_keys
    grok_keys = manifest["ordered_row_keys"] if manifest["reviewer_roles"]["grok_cursor_ask"] == "primary" else double_keys
    gemini_rows = []
    for key in gemini_keys:
        row = _decision(key, "gemini_web", decisions.get(key, "YES"), manifest)
        if row["decision"] == "YES" and str(queue[key].get("action_id", "")).startswith("KEEP:"):
            row["support_paths"] = [[{"ref": "O:000000"}]]
        gemini_rows.append(_fill_hashes(row, manifest))
    _write_jsonl(inbox / "gemini.jsonl", gemini_rows)
    grok_rows = []
    for key in grok_keys:
        row = _decision(key, "grok_cursor_ask", decisions.get(key, "YES"), manifest)
        if row["decision"] == "YES" and str(queue[key].get("action_id", "")).startswith("KEEP:"):
            row["support_paths"] = [[{"ref": "O:000000"}]]
        grok_rows.append(_fill_hashes(row, manifest))
    _write_jsonl(inbox / "grok.jsonl", grok_rows)
    pending = import_batch(config, "reaudit", run_dir, manifest["batch_id"])
    packet = [json.loads(line) for line in (inbox / "chatgpt_packet.jsonl").read_text(encoding="utf-8").splitlines() if line]
    packet_sha = pending["chatgpt_packet_sha256"]
    chatgpt_rows = []
    for item in packet:
        row = _decision(item["row_key"], "chatgpt_web", decisions.get(item["row_key"], "YES"), manifest)
        if row["decision"] == "YES" and str(queue[item["row_key"]].get("action_id", "")).startswith("KEEP:"):
            row["support_paths"] = [[{"ref": "O:000000"}]]
        chatgpt_rows.append(_fill_hashes(row, manifest, packet_sha))
    _write_jsonl(inbox / "chatgpt.jsonl", chatgpt_rows)
    return import_batch(config, "reaudit", run_dir, manifest["batch_id"])


def test_normal_row_groups_and_row_index_pass(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _config_obj, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    views_path, _views = _write_views(tmp_path, rows)
    _write_audit(run_dir, views_path)
    report = validate_batch_metadata(
        outbox,
        batch_id=manifest["batch_id"],
        views_bundle=load_trusted_views(tmp_path / "experiment_artifacts" / "reaudit", run_dir),
        logical_groups=sorted({row["group_key"] for row in rows}),
    )
    assert report["ok"] is True
    assert report["e0_crosscheck"] == "PASS"
    assert report["lock_recompute"] == "PASS"
    assert report["row_groups_sha256"] == "PASS"
    assert report["row_index_sha256"] == "PASS"
    dumped = json.dumps(report)
    assert "u0" not in dumped
    assert "g0" not in dumped


def test_row_groups_missing_or_extra_row_key_rejected(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    path = outbox / "row_groups.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    removed = manifest["ordered_row_keys"][0]
    payload["row_groups"].pop(removed)
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is False
    assert "row_groups_missing_row_key" in report["reasons"]

    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path / "extra", rows)
    path = outbox / "row_groups.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["row_groups"]["extra-key"] = "g-extra"
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is False
    assert "row_groups_extra_row_key" in report["reasons"]


def test_row_groups_index_group_mismatch_rejected(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    path = outbox / "row_index.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    key = manifest["ordered_row_keys"][0]
    payload["rows"][key]["group_key"] = "g-other"
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is False
    assert "row_groups_index_mismatch" in report["reasons"]


def test_row_index_missing_or_extra_row_key_rejected(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    path = outbox / "row_index.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["rows"].pop(manifest["ordered_row_keys"][0])
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is False
    assert "row_index_missing_row_key" in report["reasons"]

    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path / "extra", rows)
    path = outbox / "row_index.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["rows"]["extra-key"] = {
        "uid": "u-extra",
        "group_key": "g-extra",
        "view": "N",
        "task": "T2",
        "action_id": "ADD:0",
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is False
    assert "row_index_extra_row_key" in report["reasons"]


def test_row_index_queue_fields_mismatch_rejected(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    path = outbox / "row_index.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    key = manifest["ordered_row_keys"][0]
    payload["rows"][key]["action_id"] = "KEEP:0"
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is False
    assert "row_index_queue_mismatch" in report["reasons"]


def test_row_index_e0_uid_or_group_mismatch_rejected(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _config_obj, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    views_path, _views = _write_views(tmp_path, rows)
    _write_audit(run_dir, views_path)
    path = outbox / "row_index.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    key = manifest["ordered_row_keys"][0]
    payload["rows"][key]["uid"] = "u-other"
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(
        outbox,
        batch_id=manifest["batch_id"],
        views_bundle=load_trusted_views(tmp_path / "experiment_artifacts" / "reaudit", run_dir),
        logical_groups=sorted({row["group_key"] for row in rows}),
    )
    assert report["ok"] is False
    assert report["e0_crosscheck"] == "FAIL"


def test_grok_order_and_object_changes_rejected(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(10)]
    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    path = outbox / "grok_queue.jsonl"
    grok = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    assert len(grok) >= 2
    path.write_text("".join(json.dumps(row) + "\n" for row in reversed(grok)), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is False
    assert "grok_subset_order" in report["reasons"] or "grok_subset_objects" in report["reasons"]

    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path / "mut", rows)
    path = outbox / "grok_queue.jsonl"
    grok = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    grok[0]["action_id"] = "KEEP:9"
    path.write_text("".join(json.dumps(row) + "\n" for row in grok), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is False
    assert "grok_subset_objects" in report["reasons"]

    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path / "omit", rows)
    path = outbox / "grok_queue.jsonl"
    grok = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    path.write_text("".join(json.dumps(row) + "\n" for row in grok[:-1]), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is False
    assert "grok_subset_objects" in report["reasons"] or "grok_row_count" in report["reasons"]


def test_double_review_groups_count_or_members_rejected(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(10)]
    groups = [f"g{i}" for i in range(10)]
    _config_obj, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows, groups=groups)
    views_path, views = _write_views(tmp_path, rows)
    _write_audit(run_dir, views_path)
    path = outbox / "manifest.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["double_review_groups"] = payload["double_review_groups"][:1]
    payload["n_double_review_groups"] = 1
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(
        outbox,
        batch_id=manifest["batch_id"],
        views_bundle=load_trusted_views(tmp_path / "experiment_artifacts" / "reaudit", run_dir),
        logical_groups=groups,
    )
    assert report["ok"] is False
    assert "double_review_group_count" in report["reasons"] or "double_review_ceil_rule" in report["reasons"] or "double_review_groups_mismatch" in report["reasons"]

    _config_obj, run_dir, _receipt, manifest, outbox = _export_n(tmp_path / "members", rows, groups=groups)
    views_path, views = _write_views(tmp_path / "members", rows)
    _write_audit(run_dir, views_path)
    path = outbox / "manifest.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    locked = list(payload["double_review_groups"])
    replacement = next(group for group in groups if group not in locked)
    payload["double_review_groups"] = [replacement] + locked[1:]
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(
        outbox,
        batch_id=manifest["batch_id"],
        views_bundle=load_trusted_views(tmp_path / "members" / "experiment_artifacts" / "reaudit", run_dir),
        logical_groups=groups,
    )
    assert report["ok"] is False
    assert "double_review_groups_mismatch" in report["reasons"]
    assert reconstruct_logical_groups(
        [{"group_key": f"g{i}", "placement": "inner_dev"} for i in range(3)],
        "inner-dev",
    ) == ["g0", "g1", "g2"]


def test_metadata_failure_blocks_import_and_verify(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    path = outbox / "row_index.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["rows"].pop(manifest["ordered_row_keys"][0])
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="metadata integrity failed"):
        import_batch(config, "reaudit", run_dir, manifest["batch_id"])
    private = tmp_path / "experiment_artifacts" / "reaudit"
    checked = verify_imported_batch(config, private, run_dir, manifest["batch_id"])
    assert checked["ok"] is False


def test_historical_manifest_without_metadata_sha_is_unverifiable_not_pass(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _config_obj, _run, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    path = outbox / "manifest.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload.pop("row_groups_sha256")
    payload.pop("row_index_sha256")
    path.write_text(json.dumps(payload), encoding="utf-8")
    report = validate_batch_metadata(outbox, batch_id=manifest["batch_id"])
    assert report["ok"] is True
    assert report["row_groups_sha256"] == "UNVERIFIABLE"
    assert report["row_index_sha256"] == "UNVERIFIABLE"
    assert report["status"] == "PASS_WITH_LIMITATION"
    assert report["e0_crosscheck"] == "UNVERIFIABLE"
    assert "queue_cannot_verify_uid_or_group_key" in report["limitations"]


def test_tampered_row_index_cannot_increase_g0_certified(tmp_path):
    rows = [
        _row(uid="u1", group="g1", action="KEEP:0"),
        _row(uid="u1", group="g1", action="ADD:0"),
    ]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows, groups=["g1"], logical="fit-pilot-60")
    views_path, _views = _write_views(tmp_path, rows, placement="fit")
    _write_audit(run_dir, views_path)
    decisions = {manifest["ordered_row_keys"][0]: "YES", manifest["ordered_row_keys"][1]: "NO"}
    imported = _complete_import(config, run_dir, manifest, outbox, decisions=decisions)
    assert imported["status"] == "IMPORTED"
    before = decide_g0(run_dir, config)
    assert before["status"] == "HOLD"
    assert before["measured"]["review_complete"] is True
    assert before["measured"]["certified"]["T2_N"] == 0

    path = outbox / "row_index.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["rows"].pop(manifest["ordered_row_keys"][1])
    path.write_text(json.dumps(payload), encoding="utf-8")
    after = decide_g0(run_dir, config)
    assert after["status"] == "HOLD"
    assert after["measured"]["certified"]["T2_N"] == 0
    assert after["measured"]["review_complete"] is False
    assert after["measured"]["certified"]["T2_N"] <= before["measured"]["certified"]["T2_N"]


def test_historical_six_batches_pass_verifiable_checks(tmp_path):
    _project_private(tmp_path)
    config = _config(tmp_path)
    run_dir = tmp_path / "reaudit"
    groups = [f"g{i}" for i in range(5)]
    locked = double_subset(groups)
    exported_rows = []
    for logical, views in (("fit-pilot-60", ("D", "N", "H")), ("inner-dev", ("D", "N", "H"))):
        placement = "fit" if logical == "fit-pilot-60" else "inner_dev"
        for view in views:
            rows = []
            for index, group in enumerate(groups):
                text = {
                    "D": "D:000000 user: I like tea",
                    "N": 'O:000000 ["tea","Food",null]\nN:000000 user: I like tea',
                    "H": 'O:000000 ["tea","Food",null]\nH:000000 user: old tea\nN:000000 user: I like tea',
                }[view]
                row = _row(uid=f"{logical}-{view}-{index}", group=group, view=view, text=text)
                row["visible_hash"] = f"h-{logical}-{view}-{index}"
                rows.append(row)
                exported_rows.append((row, placement))
            export_view_batch(config, "reaudit", run_dir, logical, view, rows, "dev", groups, locked)
            outbox = tmp_path / "experiment_artifacts" / "reaudit" / "outbox" / f"{logical}-{view}"
            manifest_path = outbox / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest.pop("row_groups_sha256", None)
            manifest.pop("row_index_sha256", None)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    views = []
    seen = set()
    for row, placement in exported_rows:
        key = (row["uid"], row["view"])
        if key in seen:
            continue
        seen.add(key)
        views.append(
            {
                "uid": row["uid"],
                "group_key": row["group_key"],
                "placement": placement,
                "task": row["task"],
                "kind": row["view"],
                "visible_hash": row["visible_hash"],
                "I": 1,
                "F": 1,
                "n": 2,
            }
        )
    # Historical lock reconstruction for these fixtures uses the exported logical groups,
    # not the real 60/69 split. Validate structure plus trusted logical_groups.
    private = tmp_path / "experiment_artifacts" / "reaudit"
    views_path = private / "e0" / "views.jsonl"
    _write_jsonl(views_path, views)
    _write_audit(run_dir, views_path)
    bundle = load_trusted_views(private, run_dir)
    assert bundle["status"] == "PASS"
    for logical in ("fit-pilot-60", "inner-dev"):
        for view in ("D", "N", "H"):
            batch_id = f"{logical}-{view}"
            report = validate_batch_metadata(
                private / "outbox" / batch_id,
                batch_id=batch_id,
                views_bundle=bundle,
                logical_groups=groups,
            )
            assert report["ok"] is True
            assert report["e0_crosscheck"] == "PASS"
            assert report["lock_recompute"] == "PASS"
            assert report["row_groups_sha256"] == "UNVERIFIABLE"
            assert report["status"] == "PASS_WITH_LIMITATION"
            dumped = json.dumps(report)
            assert "I like tea" not in dumped
            assert f"{logical}-D-0" not in dumped


def test_preflight_readonly_and_reports_metadata_limitations(tmp_path):
    _project_private(tmp_path)
    config = _config(tmp_path)
    run_dir = tmp_path / "reaudit"
    groups = [f"g{i}" for i in range(5)]
    locked = double_subset(groups)
    for logical, views in (("fit-pilot-60", ("D", "N", "H")), ("inner-dev", ("D", "N", "H"))):
        for view in views:
            rows = []
            for index, group in enumerate(groups):
                text = {
                    "D": "D:000000 user: I like tea",
                    "N": 'O:000000 ["tea","Food",null]\nN:000000 user: I like tea',
                    "H": 'O:000000 ["tea","Food",null]\nH:000000 user: old tea\nN:000000 user: I like tea',
                }[view]
                rows.append(_row(uid=f"{logical}-{view}-{index}", group=group, view=view, text=text))
            export_view_batch(config, "reaudit", run_dir, logical, view, rows, "dev", groups, locked)
    private = tmp_path / "experiment_artifacts" / "reaudit"
    before = {str(path): _sha(path) for path in sorted(private.rglob("*")) if path.is_file()}
    report = preflight_review_batches(config, run_dir, private)
    after = {str(path): _sha(path) for path in sorted(private.rglob("*")) if path.is_file()}
    assert before == after
    assert report["status"] == "CAPACITY_UNCERTIFIED"
    for batch in report["batches"].values():
        assert batch["integrity"] == "PASS"
        assert batch["metadata"]["ok"] is True
        assert batch["metadata"]["e0_crosscheck"] == "UNVERIFIABLE"
        assert "u0" not in json.dumps(batch["metadata"])
        assert "I like tea" not in json.dumps(batch)


def test_row_key_helper_matches_export_identity():
    assert len(row_key("u1", "h1", "evidence", "ADD:0", 1)) == 64
