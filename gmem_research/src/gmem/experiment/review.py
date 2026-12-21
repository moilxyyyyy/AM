"""Evidence review export and import. This module never signs a decision."""

from __future__ import annotations

import hashlib
import html
import json
import math
from pathlib import Path

from gmem.manifests import atomic_write, write_json
from gmem.state.schema_v3 import plan_and_new
from gmem.state.wire import dumps, dumps_sorted

DECISIONS = {"YES", "NO", "UNCLEAR", "CONFLICT"}
NO_REASONS = {"missing_ref", "missing_change", "missing_scope", "missing_time", "other", "direct", "reannotation", "history_recovery"}


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def group_order(group_key: str, prefix: str) -> str:
    return sha_text(prefix + group_key)


def row_key(uid: str, view_hash: str, kind: str, action_id: str, round_id: int) -> str:
    return sha_text(dumps([uid, view_hash, kind, action_id, round_id]))


def actions_for(source: dict, gold_items: list, view_kind: str) -> list[dict]:
    old = source["old_items"] if source["task"] == "T2" else []
    plan, new = plan_and_new(old, gold_items, "value_label_time_scope")
    actions = []
    dropped = set(plan["drop"])
    for index, item in enumerate(old):
        if index in dropped:
            actions.append({"action_id": f"REMOVE:{index}", "item": item, "old_index": index})
        else:
            actions.append({"action_id": f"KEEP:{index}", "item": item, "old_index": index})
    for index, item in enumerate(new):
        actions.append({"action_id": f"ADD:{index}", "item": item, "old_index": None})
    if not old and not gold_items:
        actions.append({"action_id": "NO_CHANGE", "item": None, "old_index": None})
    for action in actions:
        action["view"] = view_kind
    return actions


def _visible_blocks(view: dict) -> str:
    parts = []
    if view["O"]:
        parts.append("O " + dumps(view["O"]))
    for section in ("H", "N", "D"):
        for turn in view[section]:
            parts.append(f"{turn['ref']} {turn['role']}: {turn['text']}")
    return "\n".join(parts) if parts else "(empty view)"


def export_batch(run_dir: Path, batch_id: str, rows: list[dict], split: str) -> dict:
    outbox = run_dir / "reviews" / "outbox" / batch_id
    outbox.mkdir(parents=True, exist_ok=True)
    jsonl_path = outbox / "queue.jsonl"
    lines = []
    html_rows = []
    ordered = []
    for row in rows:
        key = row_key(row["uid"], row["visible_hash"], "evidence", row["action_id"], 1)
        payload = {
            "row_key": key,
            "uid": row["uid"],
            "group_key": row["group_key"],
            "view": row["view"],
            "visible_hash": row["visible_hash"],
            "action_id": row["action_id"],
            "item": row["item"],
            "visible_text": row["visible_text"],
            "round": 1,
        }
        lines.append(dumps(payload))
        ordered.append(key)
        item_text = "" if row["item"] is None else dumps(row["item"])
        html_rows.append(
            "<article><h2>"
            + html.escape(row["action_id"])
            + "</h2><pre>"
            + html.escape(row["visible_text"])
            + "</pre><p>待核查："
            + html.escape(item_text)
            + "</p><p>row_key "
            + html.escape(key)
            + "</p></article>"
        )
    atomic_write(jsonl_path, "\n".join(lines) + ("\n" if lines else ""))
    page = (
        "<!doctype html><html><head><meta charset='utf-8'><title>evidence review</title></head><body>"
        "<p>只根据本页可见原文判断。不要参考模型输出。判定写入 inbox，不要在本页自动提交。</p>"
        + "\n".join(html_rows)
        + "</body></html>\n"
    )
    atomic_write(outbox / "queue.html", page)
    atomic_write(
        outbox / "README.txt",
        "Return one JSON object per row_key with decision YES/NO/UNCLEAR/CONFLICT, "
        "reason, support_paths, scope, dependency, reviewer, and round. "
        "A second reviewer is required for the locked double subset. "
        "This export is not a signed review.\n",
    )
    manifest = {
        "batch_id": batch_id,
        "kind": "evidence",
        "split": split,
        "ordered_row_keys": ordered,
        "content_sha256": sha_text(jsonl_path.read_text(encoding="utf-8")),
        "n_rows": len(ordered),
        "signed": False,
    }
    write_json(outbox / "manifest.json", manifest)
    return manifest


def double_subset(group_keys: list[str]) -> list[str]:
    ordered = sorted(set(group_keys), key=lambda key: group_order(key, "double|"))
    take = math.ceil(0.2 * len(ordered)) if ordered else 0
    return ordered[:take]


def import_batch(run_dir: Path, batch_id: str) -> dict:
    inbox = run_dir / "reviews" / "inbox" / batch_id
    outbox = run_dir / "reviews" / "outbox" / batch_id
    manifest = json.loads((outbox / "manifest.json").read_text(encoding="utf-8"))
    submission = inbox / "decisions.jsonl"
    if not submission.is_file():
        return {"status": "PENDING", "reason": "inbox submission is absent", "batch_id": batch_id}
    expected = set(manifest["ordered_row_keys"])
    seen = {}
    reviewers = set()
    with submission.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            key = row.get("row_key")
            if key not in expected:
                raise ValueError(f"unknown row_key {key}")
            if row.get("decision") not in DECISIONS:
                raise ValueError("decision is not an allowed label")
            if row.get("reviewer") in (None, "", "cursor", "model"):
                raise ValueError("reviewer identity is missing or not a human account")
            reviewers.add(row["reviewer"])
            seen.setdefault(key, []).append(row)
    missing = sorted(expected - set(seen))
    receipt_rows = []
    for key in sorted(seen):
        receipt_rows.append(seen[key][0])
    content = sha_text("\n".join(dumps_sorted(row) for row in receipt_rows))
    result = {
        "batch_id": batch_id,
        "status": "PENDING" if missing else "IMPORTED",
        "missing": missing,
        "reviewers": sorted(reviewers),
        "content_sha256": content,
        "n_imported": len(seen),
        "signed_by_agent": False,
    }
    write_json(run_dir / "reviews" / "imported" / f"{batch_id}.json", result)
    return result


def signature(reviewer: str, submitted_at: str, content_sha256: str) -> str:
    return sha_text(dumps([reviewer, submitted_at, content_sha256]))
