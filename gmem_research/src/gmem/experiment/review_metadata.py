"""Read-only integrity checks for G0 review batch metadata.

Historical manifests do not record row_groups/row_index SHA256 values.
Those missing hashes stay UNVERIFIABLE and are never treated as PASS.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from gmem.experiment.review import (
    REVIEW_PROTOCOL_V2,
    VIEWS,
    bundle_for_manifest,
    double_subset,
    group_order,
    is_supported_protocol,
    row_key,
    sha_file,
)

INDEX_FIELDS = ("uid", "group_key", "view", "task", "action_id")
VIEW_TASK = {"D": "T1", "N": "T2", "H": "T2"}
LOGICAL_BATCHES = ("fit-pilot-60", "inner-dev")


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _nonempty_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def load_trusted_views(private: Path, run_dir: Path | None) -> dict:
    views_path = Path(private) / "e0" / "views.jsonl"
    result = {"status": "UNVERIFIABLE", "views": None, "reason": "e0_views_missing", "sha256": None}
    if not views_path.is_file():
        return result
    actual = sha_file(views_path)
    result["sha256"] = actual
    expected = None
    if run_dir is not None:
        audit_path = Path(run_dir) / "E0" / "audit.json"
        if audit_path.is_file():
            audit = _load_json(audit_path)
            expected = (audit.get("row_artifact_sha256") or {}).get("views_sha256")
    if expected:
        if actual != expected:
            result.update({"status": "FAIL", "reason": "e0_views_hash_mismatch"})
            return result
        result.update({"status": "PASS", "views": _load_jsonl(views_path), "reason": "ok"})
        return result
    result.update({"status": "UNVERIFIABLE", "views": _load_jsonl(views_path), "reason": "e0_views_sha_unrecorded"})
    return result


def reconstruct_logical_groups(views: list[dict], logical_batch_id: str) -> list[str] | None:
    if logical_batch_id == "fit-pilot-60":
        fit = sorted(
            {row["group_key"] for row in views if row.get("placement") == "fit" and _nonempty_str(row.get("group_key"))},
            key=lambda key: group_order(key, "fit-review|"),
        )
        return fit[:60]
    if logical_batch_id == "inner-dev":
        return sorted(
            {row["group_key"] for row in views if row.get("placement") == "inner_dev" and _nonempty_str(row.get("group_key"))}
        )
    return None


def _file_sha_status(path: Path, recorded) -> str:
    if recorded in (None, ""):
        return "UNVERIFIABLE"
    if not isinstance(recorded, str) or len(recorded) != 64:
        return "FAIL"
    if not path.is_file():
        return "FAIL"
    return "PASS" if sha_file(path) == recorded else "FAIL"


def validate_batch_metadata(
    outbox: Path,
    *,
    batch_id: str | None = None,
    views_bundle: dict | None = None,
    logical_groups: list[str] | None = None,
) -> dict:
    outbox = Path(outbox)
    report = {
        "ok": False,
        "status": "FAIL",
        "batch_id": batch_id or outbox.name,
        "reasons": [],
        "limitations": [],
        "row_groups": {},
        "row_index": {},
        "e0_crosscheck": "UNVERIFIABLE",
        "queue_verifiable_fields": ["task", "view", "action_id"],
        "e0_required_fields": ["uid", "group_key", "task", "view"],
        "unverifiable_without_e0": ["uid", "group_key"],
        "grok_subset": {},
        "lock_recompute": "UNVERIFIABLE",
        "row_groups_sha256": "UNVERIFIABLE",
        "row_index_sha256": "UNVERIFIABLE",
        "n_rows": None,
        "n_source_groups": None,
        "n_logical_groups": None,
        "n_double_review_groups": None,
        "n_double_review_rows": None,
    }
    manifest_path = outbox / "manifest.json"
    queue_path = outbox / "queue.jsonl"
    gemini_path = outbox / "gemini_queue.jsonl"
    grok_path = outbox / "grok_queue.jsonl"
    groups_path = outbox / "row_groups.json"
    index_path = outbox / "row_index.json"
    missing = [path.name for path in (manifest_path, queue_path, gemini_path, grok_path, groups_path, index_path) if not path.is_file()]
    if missing:
        report["reasons"].append("missing_metadata_files")
        report["missing_files"] = missing
        return report
    try:
        manifest = _load_json(manifest_path)
        groups_payload = _load_json(groups_path)
        index_payload = _load_json(index_path)
        queue_rows = _load_jsonl(queue_path)
        gemini_rows = _load_jsonl(gemini_path)
        grok_rows = _load_jsonl(grok_path)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        report["reasons"].append("metadata_unreadable")
        return report

    if batch_id and manifest.get("batch_id") != batch_id:
        report["reasons"].append("manifest_batch_id")
    if not is_supported_protocol(manifest.get("review_protocol")):
        report["reasons"].append("old_protocol")
    expected = list(manifest.get("ordered_row_keys") or [])
    if not expected or len(expected) != len(set(expected)):
        report["reasons"].append("ordered_row_keys")
    if manifest.get("n_rows") != len(expected) or manifest.get("n_action_rows") not in (None, len(expected)):
        report["reasons"].append("manifest_row_count")
    view = manifest.get("view")
    if view not in VIEWS:
        report["reasons"].append("manifest_view")

    queue_keys = [row.get("row_key") for row in queue_rows]
    gemini_keys = [row.get("row_key") for row in gemini_rows]
    grok_keys = [row.get("row_key") for row in grok_rows]
    if queue_keys != expected:
        report["reasons"].append("queue_row_key_order")
    if manifest.get("review_protocol") == REVIEW_PROTOCOL_V2:
        if gemini_keys != expected:
            report["reasons"].append("queue_row_key_order")
        if queue_rows != gemini_rows:
            report["reasons"].append("gemini_queue_mismatch")
    else:
        if grok_keys != expected:
            report["reasons"].append("queue_row_key_order")
        if queue_rows != grok_rows:
            report["reasons"].append("grok_queue_mismatch")
    queue_by_key = {row.get("row_key"): row for row in queue_rows}

    row_groups = groups_payload.get("row_groups") if isinstance(groups_payload, dict) else None
    if not isinstance(row_groups, dict):
        report["reasons"].append("row_groups_schema")
        row_groups = {}
    group_keys = set(row_groups)
    expected_set = set(expected)
    if group_keys != expected_set:
        if expected_set - group_keys:
            report["reasons"].append("row_groups_missing_row_key")
        if group_keys - expected_set:
            report["reasons"].append("row_groups_extra_row_key")
    if any(not _nonempty_str(value) for value in row_groups.values()):
        report["reasons"].append("row_groups_invalid_group_key")
    unique_groups = {value for value in row_groups.values() if _nonempty_str(value)}
    report["row_groups"] = {
        "n_keys": len(row_groups),
        "n_unique_groups": len(unique_groups),
        "missing_keys": len(expected_set - group_keys),
        "extra_keys": len(group_keys - expected_set),
    }
    source_count = manifest.get("n_source_groups", manifest.get("n_groups"))
    if source_count is None:
        report["limitations"].append("manifest_missing_source_group_count")
        report["reasons"].append("manifest_missing_source_group_count")
    elif len(unique_groups) != source_count or (
        manifest.get("n_groups") is not None and len(unique_groups) != manifest.get("n_groups")
    ):
        report["reasons"].append("row_groups_count_mismatch")
    report["n_source_groups"] = source_count
    report["n_logical_groups"] = manifest.get("n_logical_groups")
    report["n_rows"] = manifest.get("n_rows")

    index_rows = index_payload.get("rows") if isinstance(index_payload, dict) else None
    if not isinstance(index_rows, dict):
        report["reasons"].append("row_index_schema")
        index_rows = {}
    index_keys = set(index_rows)
    if index_keys != expected_set:
        if expected_set - index_keys:
            report["reasons"].append("row_index_missing_row_key")
        if index_keys - expected_set:
            report["reasons"].append("row_index_extra_row_key")
    report["row_index"] = {
        "n_keys": len(index_rows),
        "missing_keys": len(expected_set - index_keys),
        "extra_keys": len(index_keys - expected_set),
    }

    views_bundle = views_bundle or {"status": "UNVERIFIABLE", "views": None, "reason": "e0_views_missing"}
    views = views_bundle.get("views") if views_bundle.get("status") == "PASS" else None
    view_index = {}
    if views_bundle.get("status") == "FAIL":
        report["reasons"].append(views_bundle.get("reason") or "e0_views_hash_mismatch")
        report["e0_crosscheck"] = "FAIL"
    elif views is None:
        report["e0_crosscheck"] = "UNVERIFIABLE"
        report["limitations"].append(views_bundle.get("reason") or "e0_views_unavailable")
        report["limitations"].append("queue_cannot_verify_uid_or_group_key")
    else:
        for item in views:
            if item.get("kind") in VIEWS and _nonempty_str(item.get("uid")):
                view_index[(item["uid"], item["kind"])] = item
        report["e0_crosscheck"] = "PASS"

    for key in expected:
        meta = index_rows.get(key)
        queue_row = queue_by_key.get(key) or {}
        if not isinstance(meta, dict):
            report["reasons"].append("row_index_record_schema")
            continue
        if any(field not in meta for field in INDEX_FIELDS):
            report["reasons"].append("row_index_missing_field")
            continue
        if any(not _nonempty_str(meta.get(field)) for field in INDEX_FIELDS):
            report["reasons"].append("row_index_invalid_field")
            continue
        if row_groups.get(key) != meta.get("group_key"):
            report["reasons"].append("row_groups_index_mismatch")
        if meta.get("view") != view:
            report["reasons"].append("row_index_view_mismatch")
        if queue_row.get("task") != meta.get("task") or queue_row.get("view") != meta.get("view") or queue_row.get("action_id") != meta.get("action_id"):
            report["reasons"].append("row_index_queue_mismatch")
        expected_task = VIEW_TASK.get(meta.get("view"))
        if expected_task is None or meta.get("task") != expected_task:
            report["reasons"].append("row_index_task_view_protocol")
        if views is not None:
            source = view_index.get((meta.get("uid"), meta.get("view")))
            if source is None:
                report["reasons"].append("e0_view_missing")
                report["e0_crosscheck"] = "FAIL"
                continue
            if (
                source.get("group_key") != meta.get("group_key")
                or source.get("task") != meta.get("task")
                or source.get("kind") != meta.get("view")
            ):
                report["reasons"].append("e0_view_mismatch")
                report["e0_crosscheck"] = "FAIL"
            if source.get("I") != 1:
                report["reasons"].append("e0_view_not_reviewable")
                report["e0_crosscheck"] = "FAIL"
            if queue_row.get("visible_hash") != source.get("visible_hash"):
                report["reasons"].append("e0_visible_hash_mismatch")
                report["e0_crosscheck"] = "FAIL"
            recomputed = row_key(meta["uid"], source.get("visible_hash"), "evidence", meta["action_id"], 1)
            if recomputed != key:
                report["reasons"].append("e0_row_key_mismatch")
                report["e0_crosscheck"] = "FAIL"
            logical_id = manifest.get("logical_batch_id")
            if logical_id == "fit-pilot-60" and source.get("placement") != "fit":
                report["reasons"].append("e0_placement_mismatch")
                report["e0_crosscheck"] = "FAIL"
            if logical_id == "inner-dev" and source.get("placement") != "inner_dev":
                report["reasons"].append("e0_placement_mismatch")
                report["e0_crosscheck"] = "FAIL"

    locked = manifest.get("double_review_groups")
    if not isinstance(locked, list) or any(not _nonempty_str(item) for item in locked) or len(locked) != len(set(locked)):
        report["reasons"].append("double_review_groups_invalid")
        locked = []
    if manifest.get("n_double_review_groups") != len(locked):
        report["reasons"].append("double_review_group_count")
    n_logical = manifest.get("n_logical_groups")
    if not isinstance(n_logical, int) or n_logical < 0:
        report["reasons"].append("n_logical_groups_missing")
    elif len(locked) != (math.ceil(0.2 * n_logical) if n_logical else 0):
        report["reasons"].append("double_review_ceil_rule")

    trusted_groups = list(logical_groups) if logical_groups is not None else None
    if trusted_groups is None and views is not None:
        trusted_groups = reconstruct_logical_groups(views, manifest.get("logical_batch_id"))
        if trusted_groups is None:
            report["limitations"].append("logical_groups_unreconstructable")
    if trusted_groups is not None:
        expected_lock = double_subset(trusted_groups)
        report["lock_recompute"] = "PASS"
        if list(locked) != expected_lock:
            report["reasons"].append("double_review_groups_mismatch")
            report["lock_recompute"] = "FAIL"
        if n_logical != len(set(trusted_groups)):
            report["reasons"].append("n_logical_groups_mismatch")
            report["lock_recompute"] = "FAIL"
        if unique_groups - set(trusted_groups):
            report["reasons"].append("view_groups_outside_logical_batch")
            report["lock_recompute"] = "FAIL"
    else:
        report["lock_recompute"] = "UNVERIFIABLE"
        report["limitations"].append("logical_lock_membership_unverifiable")

    expected_double = [row for row in queue_rows if row_groups.get(row.get("row_key")) in set(locked)]
    bundle = bundle_for_manifest(manifest) if is_supported_protocol(manifest.get("review_protocol")) else None
    if bundle and bundle["secondary"] == "gemini_web":
        secondary_rows = gemini_rows
        secondary_path = gemini_path
        secondary_sha_key = "gemini_web"
        prefix = "gemini"
    else:
        secondary_rows = grok_rows
        secondary_path = grok_path
        secondary_sha_key = "grok_cursor_ask"
        prefix = "grok"
    secondary_order_ok = [row.get("row_key") for row in secondary_rows] == [row.get("row_key") for row in expected_double]
    secondary_objects_ok = secondary_rows == expected_double
    secondary_sha_ok = sha_file(secondary_path) == (manifest.get("reviewer_queue_sha256") or {}).get(secondary_sha_key)
    report["grok_subset"] = {
        "n_rows": len(secondary_rows),
        "expected_rows": len(expected_double),
        "order_ok": secondary_order_ok,
        "objects_ok": secondary_objects_ok,
        "sha_ok": secondary_sha_ok,
        "n_double_review_groups": len(locked),
    }
    report["n_double_review_groups"] = len(locked)
    report["n_double_review_rows"] = manifest.get("n_double_review_rows")
    if not secondary_sha_ok:
        report["reasons"].append(f"{prefix}_queue_sha")
    if not secondary_order_ok:
        report["reasons"].append(f"{prefix}_subset_order")
    if not secondary_objects_ok:
        report["reasons"].append(f"{prefix}_subset_objects")
    if len(secondary_rows) != manifest.get("n_double_review_rows"):
        report["reasons"].append(f"{prefix}_row_count")
    if bundle and bundle["primary"] == "grok_cursor_ask":
        if sha_file(grok_path) != (manifest.get("reviewer_queue_sha256") or {}).get("grok_cursor_ask"):
            report["reasons"].append("grok_queue_sha")
    elif sha_file(gemini_path) != (manifest.get("reviewer_queue_sha256") or {}).get("gemini_web"):
        report["reasons"].append("gemini_queue_sha")

    report["row_groups_sha256"] = _file_sha_status(groups_path, manifest.get("row_groups_sha256"))
    report["row_index_sha256"] = _file_sha_status(index_path, manifest.get("row_index_sha256"))
    if report["row_groups_sha256"] == "FAIL":
        report["reasons"].append("row_groups_sha256")
    elif report["row_groups_sha256"] == "UNVERIFIABLE":
        report["limitations"].append("row_groups_sha256_unrecorded")
    if report["row_index_sha256"] == "FAIL":
        report["reasons"].append("row_index_sha256")
    elif report["row_index_sha256"] == "UNVERIFIABLE":
        report["limitations"].append("row_index_sha256_unrecorded")

    report["reasons"] = list(dict.fromkeys(report["reasons"]))
    report["limitations"] = list(dict.fromkeys(report["limitations"]))
    report["ok"] = not report["reasons"]
    if not report["ok"]:
        report["status"] = "FAIL"
    elif report["limitations"] or report["e0_crosscheck"] != "PASS" or report["lock_recompute"] != "PASS":
        report["status"] = "PASS_WITH_LIMITATION"
    else:
        report["status"] = "PASS"
    return report


def metadata_allows_g0_index(report: dict) -> bool:
    return (
        bool(report.get("ok"))
        and report.get("e0_crosscheck") == "PASS"
        and report.get("lock_recompute") == "PASS"
        and report.get("row_groups_sha256") != "FAIL"
        and report.get("row_index_sha256") != "FAIL"
    )


def public_metadata_report(report: dict) -> dict:
    return dict(report)
