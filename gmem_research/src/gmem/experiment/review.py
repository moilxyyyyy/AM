"""Evidence review export and import. Raw packets stay in the project private_reviews root."""

from __future__ import annotations

import hashlib
import html
import json
import math
from pathlib import Path

from gmem.experiment.private_root import PrivateRootError, require_private_root
from gmem.manifests import atomic_write, write_json
from gmem.state.schema_v3 import plan_and_new
from gmem.state.wire import dumps, dumps_sorted

DECISIONS = {"YES", "NO", "UNCLEAR", "CONFLICT"}
NO_REASONS = {
    "missing_ref",
    "missing_change",
    "missing_scope",
    "missing_time",
    "other",
    "direct",
    "reannotation",
    "history_recovery",
}
FORBIDDEN_REVIEWERS = {"", "cursor", "model", "agent", "assistant", "gpt", "llm"}
RECEIPT_KEYS = {
    "batch_id",
    "kind",
    "split",
    "row_count",
    "decision_count",
    "YES",
    "NO",
    "UNCLEAR",
    "CONFLICT",
    "double_review_complete",
    "arbitration_pending",
    "content_sha256",
    "receipt_sha256",
    "status",
    "signed_by_agent",
}


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def group_order(group_key: str, prefix: str) -> str:
    return sha_text(prefix + group_key)


def row_key(uid: str, view_hash: str, kind: str, action_id: str, round_id: int) -> str:
    return sha_text(dumps([uid, view_hash, kind, action_id, round_id]))


def signature(reviewer: str, submitted_at: str, content_sha256: str) -> str:
    return sha_text(dumps([reviewer, submitted_at, content_sha256]))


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


def double_subset(group_keys: list[str]) -> list[str]:
    ordered = sorted(set(group_keys), key=lambda key: group_order(key, "double|"))
    take = math.ceil(0.2 * len(ordered)) if ordered else 0
    return ordered[:take]


def _roots(config: dict, run_name: str) -> Path:
    return require_private_root(config, run_name, create=True)


def export_batch(config: dict, run_name: str, run_dir: Path, batch_id: str, rows: list[dict], split: str) -> dict:
    private = _roots(config, run_name)
    outbox = private / "outbox" / batch_id
    outbox.mkdir(parents=True, exist_ok=True)
    jsonl_path = outbox / "queue.jsonl"
    lines = []
    html_rows = []
    ordered = []
    row_groups = {}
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
        row_groups[key] = row["group_key"]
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
        "reason, support_paths, scope, dependency, reviewer, round, submitted_at, and signature. "
        "A second reviewer is required for the locked double subset. "
        "This export is not a signed review.\n",
    )
    content_sha = sha_text(jsonl_path.read_text(encoding="utf-8"))
    groups = sorted({row["group_key"] for row in rows})
    manifest = {
        "batch_id": batch_id,
        "kind": "evidence",
        "split": split,
        "ordered_row_keys": ordered,
        "content_sha256": content_sha,
        "n_rows": len(ordered),
        "double_review_groups": double_subset(groups),
        "signed": False,
    }
    write_json(outbox / "manifest.json", manifest)
    # Private sidecar keeps the row_key to group map. The repository receipt does not.
    write_json(outbox / "row_groups.json", {"row_groups": row_groups})
    receipt =public_receipt(batch_id, "evidence", split, manifest, status="PENDING")
    write_receipt(run_dir, receipt)
    return receipt


def public_receipt(batch_id, kind, split, manifest, status, counts=None, double_complete=0, arbitration_pending=0) -> dict:
    counts = counts or {"YES": 0, "NO": 0, "UNCLEAR": 0, "CONFLICT": 0}
    receipt = {
        "batch_id": batch_id,
        "kind": kind,
        "split": split,
        "row_count": manifest.get("n_rows", 0),
        "decision_count": sum(counts.values()),
        "YES": counts.get("YES", 0),
        "NO": counts.get("NO", 0),
        "UNCLEAR": counts.get("UNCLEAR", 0),
        "CONFLICT": counts.get("CONFLICT", 0),
        "double_review_complete": double_complete,
        "arbitration_pending": arbitration_pending,
        "content_sha256": manifest.get("content_sha256"),
        "status": status,
        "signed_by_agent": False,
    }
    receipt["receipt_sha256"] = sha_text(dumps_sorted({k: receipt[k] for k in receipt if k != "receipt_sha256"}))
    extra = set(receipt) - RECEIPT_KEYS
    if extra:
        raise RuntimeError(f"receipt contains forbidden keys: {sorted(extra)}")
    return receipt


def write_receipt(run_dir: Path, receipt: dict) -> None:
    write_json(Path(run_dir) / "review_receipts" / f"{receipt['batch_id']}.json", receipt)


def _load_submission_rows(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _validate_row(row: dict, expected: set[str]) -> None:
    key = row.get("row_key")
    if key not in expected:
        raise ValueError("unknown row_key")
    if row.get("decision") not in DECISIONS:
        raise ValueError("decision is not an allowed label")
    reviewer = row.get("reviewer")
    if not isinstance(reviewer, str) or reviewer.strip().casefold() in FORBIDDEN_REVIEWERS:
        raise ValueError("reviewer identity is missing or not a human account")
    if not isinstance(row.get("round"), int):
        raise ValueError("round must be an integer")
    if not isinstance(row.get("submitted_at"), str) or not row["submitted_at"]:
        raise ValueError("submitted_at is missing")
    if not isinstance(row.get("support_paths"), list):
        raise ValueError("support_paths must be a list")
    if row.get("scope") in (None, ""):
        raise ValueError("scope is missing")
    if row.get("dependency") not in {"linked", "independent_same_subject", "unrelated", "unknown"}:
        raise ValueError("dependency is not an allowed label")
    if row.get("decision") == "NO" and row.get("reason") not in NO_REASONS:
        raise ValueError("NO decision is missing an allowed reason")
    content = sha_text(dumps_sorted({k: row[k] for k in row if k != "signature"}))
    expected_sig = signature(reviewer, row["submitted_at"], content)
    if row.get("signature") != expected_sig:
        raise ValueError("signature mismatch")
    if row.get("decision") == "YES" and not row.get("support_paths") and row.get("action_id") != "NO_CHANGE":
        raise ValueError("YES requires a support path")


def import_batch(config: dict, run_name: str, run_dir: Path, batch_id: str) -> dict:
    private = _roots(config, run_name)
    inbox = private / "inbox" / batch_id
    outbox = private / "outbox" / batch_id
    manifest_path = outbox / "manifest.json"
    if not manifest_path.is_file():
        raise PrivateRootError("outbox manifest is absent")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    queue = outbox / "queue.jsonl"
    if sha_text(queue.read_text(encoding="utf-8")) != manifest.get("content_sha256"):
        raise ValueError("outbox content hash mismatch")
    submission = inbox / "decisions.jsonl"
    if not submission.is_file():
        receipt =public_receipt(batch_id, manifest.get("kind", "evidence"), manifest.get("split", "dev"), manifest, "PENDING")
        write_receipt(run_dir, receipt)
        return receipt
    expected = set(manifest["ordered_row_keys"])
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    double_groups = set(manifest.get("double_review_groups") or [])
    grouped: dict[str, list[dict]] = {}
    seen_pairs = set()
    for row in _load_submission_rows(submission):
        _validate_row(row, expected)
        pair = (row["row_key"], row["reviewer"], row["round"])
        if pair in seen_pairs:
            raise ValueError("duplicate submission")
        seen_pairs.add(pair)
        grouped.setdefault(row["row_key"], []).append(row)
    missing = sorted(expected - set(grouped))
    counts = {"YES": 0, "NO": 0, "UNCLEAR": 0, "CONFLICT": 0}
    double_complete = 0
    arbitration_pending = 0
    accepted = {}
    pending = bool(missing)
    for key in manifest["ordered_row_keys"]:
        rows = grouped.get(key) or []
        primary = [row for row in rows if row.get("round") == 1]
        reviewers = {row["reviewer"] for row in primary}
        needs_double = row_groups.get(key) in double_groups
        if needs_double:
            if len(reviewers) < 2:
                pending = True
                continue
            decisions = {row["decision"] for row in primary}
            if len(decisions) > 1:
                arbiters = [row for row in rows if row.get("round") == 2]
                arb_reviewers = {row["reviewer"] for row in arbiters}
                if not arbiters or arb_reviewers & reviewers or len(arb_reviewers) != 1:
                    arbitration_pending += 1
                    pending = True
                    continue
                accepted[key] = arbiters[0]["decision"]
            else:
                accepted[key] = primary[0]["decision"]
            double_complete += 1
        else:
            if not primary:
                pending = True
                continue
            if len(reviewers) != 1 and len({row["decision"] for row in primary}) > 1:
                pending = True
                continue
            accepted[key] = primary[0]["decision"]
        counts[accepted[key]] += 1
    status = "PENDING" if pending or len(accepted) != len(expected) else "IMPORTED"
    # Automatic localization never upgrades a decision. Imported labels stay as submitted.
    private_ledger = private / "imported" / f"{batch_id}.json"
    write_json(
        private_ledger,
        {
            "batch_id": batch_id,
            "status": status,
            "accepted": accepted,
            "signed_by_agent": False,
        },
    )
    receipt =public_receipt(
        batch_id,
        manifest.get("kind", "evidence"),
        manifest.get("split", "dev"),
        manifest,
        status,
        counts=counts,
        double_complete=double_complete,
        arbitration_pending=arbitration_pending,
    )
    write_receipt(run_dir, receipt)
    return receipt
