"""Read-only capacity preflight for G0 AI review batches.

This module measures existing private queues. It does not export, import,
rewrite receipts, or estimate tokens with an unmatched tokenizer.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from gmem.experiment.review import (
    REVIEW_PROTOCOL_V2,
    bundle_for_manifest,
    is_supported_protocol,
    prompt_dir,
    prompt_hashes,
    sha_file,
)
from gmem.experiment.review_metadata import load_trusted_views, public_metadata_report, validate_batch_metadata

PREFLIGHT_BATCHES = (
    "fit-pilot-60-D",
    "fit-pilot-60-N",
    "fit-pilot-60-H",
    "inner-dev-D",
    "inner-dev-N",
    "inner-dev-H",
)
ZIP_EXPECT = {
    "gemini.zip": ("gemini_queue.jsonl", "manifest.json", "gemini_primary.md"),
    "grok.zip": ("grok_queue.jsonl", "manifest.json", "grok_secondary.md"),
}
QUEUE_FILES = {
    "gemini_web": "gemini_queue.jsonl",
    "grok_cursor_ask": "grok_queue.jsonl",
}
PROMPT_FILES = {
    "gemini_web": "gemini_primary.md",
    "grok_cursor_ask": "grok_secondary.md",
    "chatgpt_web": "chatgpt_adjudication.md",
}


def _percentile(values: list[int], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (len(ordered) - 1) * pct
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return ordered[low] * (1.0 - frac) + ordered[high] * frac


def _safe_zip_name(name: str) -> bool:
    path = Path(name)
    return bool(name) and not path.is_absolute() and ".." not in path.parts and not name.startswith(("/", "\\"))


def _load_jsonl_lines(text: str) -> list[tuple[str, dict]]:
    rows = []
    for line in text.splitlines():
        if line.strip():
            rows.append((line, json.loads(line)))
    return rows


def _queue_stats(path: Path) -> dict:
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    parsed = _load_jsonl_lines(text)
    line_bytes = [len(line.encode("utf-8")) for line, _row in parsed]
    line_chars = [len(line) for line, _row in parsed]
    visible_texts = [row.get("visible_text") or "" for _line, row in parsed]
    visible_hashes = [row.get("visible_hash") for _line, row in parsed]
    unique_texts = set(visible_texts)
    total_chars = sum(len(item) for item in visible_texts)
    unique_chars = sum(len(item) for item in unique_texts)
    n_rows = len(parsed)
    duplicate_rows = n_rows - len(unique_texts)
    return {
        "n_rows": n_rows,
        "utf8_bytes": len(raw),
        "chars": len(text),
        "max_line_bytes": max(line_bytes) if line_bytes else 0,
        "max_line_chars": max(line_chars) if line_chars else 0,
        "p95_line_bytes": _percentile(line_bytes, 0.95),
        "p99_line_bytes": _percentile(line_bytes, 0.99),
        "p95_line_chars": _percentile(line_chars, 0.95),
        "p99_line_chars": _percentile(line_chars, 0.99),
        "unique_visible_hash": len(set(visible_hashes)),
        "unique_visible_text": len(unique_texts),
        "duplicate_visible_text_rows": duplicate_rows,
        "visible_text_chars": total_chars,
        "visible_text_unique_chars": unique_chars,
        "duplicate_evidence_ratio": (duplicate_rows / n_rows) if n_rows else 0.0,
        "row_keys": [row.get("row_key") for _line, row in parsed],
        "measurement_kind": "EXACT_MEASUREMENT",
    }


def _inspect_zip(path: Path, expected_members: tuple[str, ...]) -> dict:
    report = {
        "path": str(path),
        "exists": path.is_file(),
        "zip_bytes": path.stat().st_size if path.is_file() else None,
        "members": {},
        "uncompressed_total_bytes": 0,
        "crc_ok": False,
        "duplicate_members": False,
        "unsafe_paths": [],
        "missing_members": list(expected_members),
        "extra_members": [],
        "ok": False,
        "reason": "missing_zip",
    }
    if not path.is_file():
        return report
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            report["duplicate_members"] = len(names) != len(set(names))
            report["unsafe_paths"] = [name for name in names if not _safe_zip_name(name)]
            bad = archive.testzip()
            report["crc_ok"] = bad is None
            report["crc_error_member"] = bad
            files = [name for name in names if not name.endswith("/")]
            report["missing_members"] = [name for name in expected_members if name not in files]
            report["extra_members"] = [name for name in files if name not in expected_members]
            members = {}
            total = 0
            payloads = {}
            for name in files:
                data = archive.read(name)
                members[name] = {"uncompressed_bytes": len(data)}
                total += len(data)
                payloads[name] = data
            report["members"] = members
            report["uncompressed_total_bytes"] = total
            report["payloads"] = payloads
    except zipfile.BadZipFile:
        report["reason"] = "bad_zip"
        return report
    if report["duplicate_members"] or report["unsafe_paths"] or not report["crc_ok"]:
        report["reason"] = "zip_integrity"
        return report
    if report["missing_members"] or report["extra_members"]:
        report["reason"] = "zip_members"
        return report
    report["ok"] = True
    report["reason"] = "ok"
    return report


def _public_queue_stats(stats: dict) -> dict:
    return {key: value for key, value in stats.items() if key != "row_keys"}


def preflight_batch(config: dict, private: Path, batch_id: str, views_bundle: dict | None = None) -> dict:
    outbox = private / "outbox" / batch_id
    inbox = private / "inbox" / batch_id
    result = {
        "batch_id": batch_id,
        "status": "BLOCKED",
        "integrity": "BLOCKED",
        "chatgpt_packet": "NOT_GENERATED",
        "token_status": "UNAVAILABLE",
        "token_measurement_kind": "MODEL_TOKEN_ESTIMATE",
        "token_note": "No tokenizer matching the Gemini/Grok/ChatGPT reviewer version is confirmed; character and byte counts are not tokens.",
        "reasons": [],
        "reviewers": {},
    }
    manifest_path = outbox / "manifest.json"
    queue_path = outbox / "queue.jsonl"
    if not manifest_path.is_file() or not queue_path.is_file():
        result["reasons"].append("missing_manifest_or_queue")
        return result
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        result["reasons"].append("manifest_unreadable")
        return result
    if not is_supported_protocol(manifest.get("review_protocol")) or manifest.get("batch_id") != batch_id:
        result["reasons"].append("manifest_identity")
    current_prompts = prompt_hashes(config, manifest.get("review_protocol") if is_supported_protocol(manifest.get("review_protocol")) else None)
    if manifest.get("prompt_sha256") != current_prompts:
        result["reasons"].append("prompt_sha")
    packet = inbox / "chatgpt_packet.jsonl"
    if packet.is_file():
        result["chatgpt_packet"] = "PRESENT"
    else:
        result["chatgpt_packet"] = "NOT_GENERATED"
        result["chatgpt_future"] = {
            "status": "PACKET_SIZE_PENDING_MODEL_IMPORT",
            "expected_adjudication_rows": manifest.get("n_double_review_rows"),
            "note": "Actual ChatGPT packet size is unknown until Gemini and Grok results are imported.",
        }
    local_files = {
        "queue.jsonl": queue_path,
        "gemini_queue.jsonl": outbox / "gemini_queue.jsonl",
        "grok_queue.jsonl": outbox / "grok_queue.jsonl",
        "manifest.json": manifest_path,
    }
    for name, path in local_files.items():
        if not path.is_file():
            result["reasons"].append(f"missing_{name}")
    if result["reasons"] and any(item.startswith("missing_") for item in result["reasons"]):
        return result

    queue_stats = _queue_stats(queue_path)
    gemini_stats = _queue_stats(outbox / "gemini_queue.jsonl")
    grok_stats = _queue_stats(outbox / "grok_queue.jsonl")
    expected_keys = list(manifest.get("ordered_row_keys") or [])
    bundle = bundle_for_manifest(manifest) if is_supported_protocol(manifest.get("review_protocol")) else None
    primary_stats = grok_stats if bundle and bundle["primary"] == "grok_cursor_ask" else gemini_stats
    secondary_stats = gemini_stats if bundle and bundle["secondary"] == "gemini_web" else grok_stats
    if queue_stats["n_rows"] != manifest.get("n_rows") or primary_stats["n_rows"] != manifest.get("n_rows"):
        result["reasons"].append("row_count")
    if queue_stats["row_keys"] != expected_keys or primary_stats["row_keys"] != expected_keys:
        result["reasons"].append("row_key_order_or_coverage")
    if len(set(queue_stats["row_keys"])) != len(queue_stats["row_keys"]):
        result["reasons"].append("duplicate_row_key")
    if sha_file(queue_path) != manifest.get("content_sha256"):
        result["reasons"].append("queue_sha")
    reviewer_sha = manifest.get("reviewer_queue_sha256") or {}
    if sha_file(outbox / "gemini_queue.jsonl") != reviewer_sha.get("gemini_web"):
        result["reasons"].append("gemini_queue_sha")
    if sha_file(outbox / "grok_queue.jsonl") != reviewer_sha.get("grok_cursor_ask"):
        result["reasons"].append("grok_queue_sha")
    if sha_file(queue_path) != reviewer_sha.get("chatgpt_web"):
        result["reasons"].append("chatgpt_queue_sha")

    metadata = validate_batch_metadata(outbox, batch_id=batch_id, views_bundle=views_bundle)
    result["metadata"] = public_metadata_report(metadata)
    if not metadata.get("ok"):
        result["reasons"].append("metadata_integrity")
        result["reasons"].extend(f"metadata:{reason}" for reason in metadata.get("reasons") or [])
    row_groups = {}
    row_groups_path = outbox / "row_groups.json"
    if row_groups_path.is_file():
        row_groups = json.loads(row_groups_path.read_text(encoding="utf-8")).get("row_groups") or {}
    locked = set(manifest.get("double_review_groups") or [])
    expected_double = [key for key in expected_keys if row_groups.get(key) in locked]
    if secondary_stats["row_keys"] != expected_double:
        result["reasons"].append("secondary_subset")
    if secondary_stats["n_rows"] != manifest.get("n_double_review_rows"):
        result["reasons"].append("secondary_row_count")

    prompt_root = prompt_dir(config)
    zip_expect = {
        "gemini.zip": (
            "gemini_queue.jsonl",
            "manifest.json",
            "gemini_primary.md" if manifest.get("review_protocol") == REVIEW_PROTOCOL_V2 else "gemini_secondary.md",
        ),
        "grok.zip": (
            "grok_queue.jsonl",
            "manifest.json",
            "grok_secondary.md" if manifest.get("review_protocol") == REVIEW_PROTOCOL_V2 else "grok_primary.md",
        ),
    }
    zip_reports = {}
    for zip_name, members in zip_expect.items():
        inspected = _inspect_zip(outbox / zip_name, members)
        payloads = inspected.pop("payloads", {})
        zip_reports[zip_name] = {key: value for key, value in inspected.items() if key != "path"}
        zip_reports[zip_name]["zip_bytes"] = inspected.get("zip_bytes")
        if not inspected.get("ok"):
            result["reasons"].append(f"{zip_name}:{inspected.get('reason')}")
            continue
        queue_member = members[0]
        prompt_member = members[2]
        local_queue = local_files[queue_member].read_bytes()
        local_manifest = manifest_path.read_bytes()
        local_prompt = (prompt_root / prompt_member).read_bytes()
        if payloads.get(queue_member) != local_queue:
            result["reasons"].append(f"{zip_name}:queue_mismatch")
        if payloads.get("manifest.json") != local_manifest:
            result["reasons"].append(f"{zip_name}:manifest_mismatch")
        if payloads.get(prompt_member) != local_prompt:
            result["reasons"].append(f"{zip_name}:prompt_mismatch")

    visible_chars = queue_stats["visible_text_chars"]
    result["reviewers"] = {
        "gemini_web": {
            "rows": gemini_stats["n_rows"],
            "zip_bytes": (zip_reports.get("gemini.zip") or {}).get("zip_bytes"),
            "queue_bytes": gemini_stats["utf8_bytes"],
            "queue_chars": gemini_stats["chars"],
            "queue": _public_queue_stats(gemini_stats),
            "zip": zip_reports.get("gemini.zip"),
            "manifest_bytes": manifest_path.stat().st_size,
            "prompt_bytes": (prompt_root / ("gemini_primary.md" if manifest.get("review_protocol") == REVIEW_PROTOCOL_V2 else "gemini_secondary.md")).stat().st_size,
            "token_status": "UNAVAILABLE",
        },
        "grok_cursor_ask": {
            "rows": grok_stats["n_rows"],
            "zip_bytes": (zip_reports.get("grok.zip") or {}).get("zip_bytes"),
            "queue_bytes": grok_stats["utf8_bytes"],
            "queue_chars": grok_stats["chars"],
            "queue": _public_queue_stats(grok_stats),
            "zip": zip_reports.get("grok.zip"),
            "manifest_bytes": manifest_path.stat().st_size,
            "prompt_bytes": (prompt_root / ("grok_secondary.md" if manifest.get("review_protocol") == REVIEW_PROTOCOL_V2 else "grok_primary.md")).stat().st_size,
            "token_status": "UNAVAILABLE",
        },
        "chatgpt_web": {
            "status": "NOT_GENERATED",
            "expected_rows": manifest.get("n_double_review_rows"),
            "visible_text_chars": visible_chars,
            "candidate_text_status": "PACKET_SIZE_PENDING_MODEL_IMPORT",
            "token_status": "UNAVAILABLE",
            "prompt_bytes": (prompt_root / "chatgpt_adjudication.md").stat().st_size,
        },
    }
    result["queue"] = _public_queue_stats(queue_stats)
    result["manifest_n_rows"] = manifest.get("n_rows")
    result["n_double_review_rows"] = manifest.get("n_double_review_rows")
    if result["reasons"]:
        result["status"] = "BLOCKED"
        result["integrity"] = "BLOCKED"
        return result
    result["integrity"] = "PASS"
    result["status"] = "CAPACITY_UNCERTIFIED"
    result["capacity_note"] = "File integrity passed, but web-model capacity is not certified without a matching tokenizer and confirmed upload limits."
    return result


def preflight_review_batches(config: dict, run_dir: Path, private: Path) -> dict:
    batches = {}
    blocked = False
    views_bundle = load_trusted_views(private, run_dir)
    for batch_id in PREFLIGHT_BATCHES:
        batches[batch_id] = preflight_batch(config, private, batch_id, views_bundle=views_bundle)
        if batches[batch_id]["status"] == "BLOCKED":
            blocked = True
    status = "BLOCKED" if blocked else "CAPACITY_UNCERTIFIED"
    return {
        "status": status,
        "run": Path(run_dir).name,
        "review_protocol": {
            "imported_v2": "gmem-ai-gemini-grok-chatgpt-v2",
            "remaining_v3": "gmem-ai-grok-gemini-chatgpt-v3",
        },
        "private_root": str(private),
        "token_status": "UNAVAILABLE",
        "token_measurement_kind": "MODEL_TOKEN_ESTIMATE",
        "exact_measurement_kind": "EXACT_MEASUREMENT",
        "chatgpt_packet": "NOT_GENERATED",
        "batches": batches,
        "signed_by_agent": False,
        "human_signed": False,
        "note": "CAPACITY_UNCERTIFIED does not mean the web review can be completed in one upload. G0 remains HOLD until real model results are imported.",
    }
