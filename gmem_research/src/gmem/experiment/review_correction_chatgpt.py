"""Independent ChatGPT round=2 citation-correction merge and audit chain.

Gemini/Grok round=1 merge stays in review_correction.py. This module does not
import ChatGPT results, write inbox files, or change receipts, ledgers, or G0.
Original 39-row ChatGPT submissions and 15-row correction returns stay unchanged.
Merged candidate files are written only to a separate output directory.
"""

from __future__ import annotations

import json
import platform
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from gmem.config import package_root
from gmem.experiment.review import (
    DECISIONS,
    DEPENDENCIES,
    REASONS,
    is_supported_protocol,
    REVIEWERS,
    SCOPES,
    _index_submission,
    _keep_submitted_at,
    _validate_support_paths,
    sha_bytes,
    sha_file,
)
from gmem.manifests import atomic_write, code_hash, write_json

CHATGPT_REVIEWER = "chatgpt_web"
CHATGPT_ROLE = "adjudicator"
CHATGPT_MODEL_VERSION = "GPT-6"
CHATGPT_ROUND = 2
MECHANISM_VERSION = "chatgpt-round2-correction-merge-v2"
AUDIT_FILENAME = "merge_audit.json"
MANIFEST_FILENAME = "merge_manifest.json"
# Single audited alias: inner-dev-N original ChatGPT return line 9 copied a
# one-character typo. Correction returns and the official packet use the
# canonical key. No other original/packet key mismatch is allowed.
LOCKED_ROW_KEY_ALIAS_FROM = "974165a7ba7280bf5754a2a639c4082fc3014ee3595f62bb8866f281f4984772"
LOCKED_ROW_KEY_ALIAS_TO = "974165a7ba7280bf5754a2c639c4082fc3014ee3595f62bb8866f281f4984772"
LOCKED_ROW_KEY_ALIAS_REASON = (
    "Original ChatGPT return copied a one-character row_key typo "
    "(a2a instead of the official packet key a2c). The correction return restored "
    "the packet key. Original submission bytes stay unchanged; merge applies this "
    "single audited alias so the candidate matches the packet."
)


def candidate_filename(batch_id: str) -> str:
    if not isinstance(batch_id, str) or not batch_id.strip():
        raise ValueError("batch_id is required for the ChatGPT candidate filename")
    return f"chatgpt_{batch_id}_round2_candidate.jsonl"


CANDIDATE_FILENAME = candidate_filename("inner-dev-H")
CHANGE_FIELDS = ("decision", "reason", "scope", "dependency", "support_paths")
INBOX_CORRECTION_DIRNAME = "chatgpt_correction"
INBOX_ORIGINAL_FILENAME = "original_submission.jsonl"
INBOX_CORRECTION_RETURN_FILENAME = "correction_return.jsonl"
INBOX_PACKAGE_ZIP_FILENAME = "correction_package.zip"
INBOX_CORRECTION_PROMPT_MEMBER = "chatgpt_correction.md"
CHATGPT_CORRECTION_RECEIPT_FIELDS = (
    "chatgpt_correction_applied",
    "chatgpt_original_submission_sha256",
    "chatgpt_correction_return_sha256",
    "chatgpt_correction_prompt_sha256",
    "chatgpt_correction_package_sha256",
    "chatgpt_merged_submission_sha256",
    "chatgpt_merge_audit_sha256",
    "chatgpt_merge_manifest_sha256",
    "chatgpt_revised_row_keys",
)

CHATGPT_REQUIRED_FIELDS = (
    "row_key",
    "decision",
    "reason",
    "support_paths",
    "scope",
    "dependency",
    "reviewer",
    "reviewer_role",
    "model_version",
    "prompt_sha256",
    "queue_sha256",
    "packet_sha256",
    "round",
    "submitted_at",
    "adjudication_note",
)


def _index_unique(rows: list[dict], label: str) -> dict[str, dict]:
    indexed: dict[str, dict] = {}
    for row in rows:
        key = row.get("row_key")
        if not isinstance(key, str) or not key:
            raise ValueError(f"{label} row is missing row_key")
        if key in indexed:
            raise ValueError(f"{label} has duplicate row_key")
        indexed[key] = row
    return indexed


def _load_jsonl_lines(path: Path) -> list[tuple[str, dict]]:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    loaded: list[tuple[str, dict]] = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            raise ValueError(f"{path} has a blank line at {line_no}")
        loaded.append((line, json.loads(line)))
    return loaded


def _write_jsonl_lines(path: Path, lines: list[str]) -> str:
    atomic_write(path, "\n".join(lines) + "\n")
    return sha_file(path)


def _assert_not_same_file(src: Path, dst: Path) -> None:
    if Path(src).resolve() == Path(dst).resolve():
        raise ValueError("ChatGPT correction merge must not overwrite original review files")


def _assert_candidate_output_isolated(output_dir: Path, batch_id: str) -> None:
    parts = Path(output_dir).resolve().parts
    if "inner-dev-H" in parts and batch_id != "inner-dev-H":
        raise ValueError("ChatGPT correction merge must not write into inner-dev-H output directories")


def _formal_prompt_sha(manifest: dict) -> str:
    prompt_sha = (manifest.get("prompt_sha256") or {}).get(CHATGPT_REVIEWER)
    if not isinstance(prompt_sha, str) or not prompt_sha:
        raise ValueError("manifest is missing chatgpt_web prompt SHA")
    return prompt_sha


def _queue_sha(manifest: dict) -> str:
    queue_sha = (manifest.get("reviewer_queue_sha256") or {}).get(CHATGPT_REVIEWER)
    if not isinstance(queue_sha, str) or not queue_sha:
        raise ValueError("manifest is missing chatgpt_web queue SHA")
    return queue_sha


def resolve_chatgpt_original_row_key_aliases(
    original_keys: list[str],
    packet_keys: list[str],
) -> list[dict]:
    """Allow at most the single locked original->packet row_key alias."""
    if len(original_keys) != len(packet_keys):
        raise ValueError("original ChatGPT submission row count does not match the packet")
    mismatches = [
        (index, original_key, packet_key)
        for index, (original_key, packet_key) in enumerate(zip(original_keys, packet_keys), 1)
        if original_key != packet_key
    ]
    if not mismatches:
        return []
    if len(mismatches) != 1:
        raise ValueError("original ChatGPT submission order does not match the packet")
    index, original_key, packet_key = mismatches[0]
    if original_key != LOCKED_ROW_KEY_ALIAS_FROM or packet_key != LOCKED_ROW_KEY_ALIAS_TO:
        raise ValueError("original ChatGPT submission order does not match the packet")
    if original_keys.count(LOCKED_ROW_KEY_ALIAS_FROM) != 1:
        raise ValueError("locked row_key alias original key is not unique")
    if LOCKED_ROW_KEY_ALIAS_TO in original_keys:
        raise ValueError("locked row_key alias canonical key already exists in the original submission")
    if packet_keys.count(LOCKED_ROW_KEY_ALIAS_TO) != 1 or LOCKED_ROW_KEY_ALIAS_FROM in packet_keys:
        raise ValueError("locked row_key alias does not match the packet")
    return [
        {
            "original_line": index,
            "original_returned_row_key": original_key,
            "canonical_row_key": packet_key,
            "reason": LOCKED_ROW_KEY_ALIAS_REASON,
        }
    ]


def row_key_alias_map(alias_records: list[dict] | None) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for record in alias_records or []:
        mapping[record["original_returned_row_key"]] = record["canonical_row_key"]
    if len(mapping) > 1:
        raise ValueError("only one locked row_key alias is allowed")
    if mapping and mapping != {LOCKED_ROW_KEY_ALIAS_FROM: LOCKED_ROW_KEY_ALIAS_TO}:
        raise ValueError("row_key alias is not the locked original-to-packet mapping")
    return mapping


def canonical_row_key(key: str, alias_map: dict[str, str] | None = None) -> str:
    return (alias_map or {}).get(key, key)


def original_row_key_for_canonical(canonical_key: str, alias_map: dict[str, str] | None = None) -> str:
    reverse = {canonical: original for original, canonical in (alias_map or {}).items()}
    return reverse.get(canonical_key, canonical_key)


def original_row_for_canonical_key(
    original_by_key: dict[str, dict],
    canonical_key: str,
    alias_map: dict[str, str] | None = None,
) -> dict:
    original_key = original_row_key_for_canonical(canonical_key, alias_map)
    if original_key not in original_by_key:
        raise ValueError("correction row_key is not in the original ChatGPT submission")
    return original_by_key[original_key]


def _require_exact_fields(row: dict) -> None:
    keys = list(row.keys())
    missing = [field for field in CHATGPT_REQUIRED_FIELDS if field not in row]
    extra = [field for field in keys if field not in CHATGPT_REQUIRED_FIELDS]
    if missing:
        raise ValueError("ChatGPT correction row is missing fields: " + ",".join(missing))
    if extra:
        raise ValueError("ChatGPT correction row has extra fields: " + ",".join(extra))
    if len(keys) != len(CHATGPT_REQUIRED_FIELDS):
        raise ValueError("ChatGPT correction row must contain exactly 15 fields")


def validate_chatgpt_correction_row(
    row: dict,
    allowed_keys: set[str],
    manifest: dict,
    packet_by_key: dict[str, dict],
    packet_sha: str,
    original_row: dict | None = None,
    correction_prompt_sha: str | None = None,
) -> None:
    spec = REVIEWERS[CHATGPT_REVIEWER]
    _require_exact_fields(row)
    key = row.get("row_key")
    if key not in allowed_keys:
        raise ValueError("correction row_key is not in the locked correction set")
    if row.get("decision") not in DECISIONS:
        raise ValueError("decision is not an allowed label")
    if row.get("reason") not in REASONS[row["decision"]]:
        raise ValueError("reason is not allowed for this decision")
    if row.get("reviewer") != CHATGPT_REVIEWER:
        raise ValueError("reviewer ID does not match the required model role")
    if row.get("reviewer_role") != spec["role"] or row.get("reviewer_role") != CHATGPT_ROLE:
        raise ValueError("reviewer_role does not match the required model role")
    if row.get("round") != spec["round"] or row.get("round") != CHATGPT_ROUND:
        raise ValueError("round does not match the required model role")
    if row.get("model_version") != CHATGPT_MODEL_VERSION:
        raise ValueError("model_version must be exactly GPT-6")
    if row.get("scope") not in SCOPES:
        raise ValueError("scope is not an allowed label")
    if row.get("dependency") not in DEPENDENCIES:
        raise ValueError("dependency is not an allowed label")
    formal_prompt = _formal_prompt_sha(manifest)
    if correction_prompt_sha and row.get("prompt_sha256") == correction_prompt_sha:
        raise ValueError("correction prompt SHA must not replace the formal prompt SHA")
    if row.get("prompt_sha256") != formal_prompt:
        raise ValueError("prompt SHA mismatch")
    if row.get("queue_sha256") != _queue_sha(manifest):
        raise ValueError("queue SHA mismatch")
    if not packet_sha or row.get("packet_sha256") != packet_sha:
        raise ValueError("packet SHA mismatch")
    note = row.get("adjudication_note")
    if not isinstance(note, str) or not note.strip():
        raise ValueError("ChatGPT adjudication_note is required")
    if key not in packet_by_key:
        raise ValueError("correction row_key is not in the ChatGPT packet")
    _keep_submitted_at(row)
    if original_row is not None and row.get("submitted_at") != original_row.get("submitted_at"):
        raise ValueError("correction row must keep the original submitted_at value")
    _validate_support_paths(row, packet_by_key[key])


def validate_chatgpt_correction_batch(
    correction_rows: list[dict],
    allowed_keys: list[str],
    manifest: dict,
    packet_by_key: dict[str, dict],
    packet_sha: str,
    original_by_key: dict[str, dict],
    correction_prompt_sha: str | None = None,
    packet_keys: list[str] | None = None,
) -> dict[str, dict]:
    allowed = list(allowed_keys)
    if len(allowed) != len(set(allowed)):
        raise ValueError("locked correction set has duplicate row_key")
    indexed = _index_unique(correction_rows, "ChatGPT correction submission")
    if set(indexed) != set(allowed):
        missing = sorted(set(allowed) - set(indexed))
        extra = sorted(set(indexed) - set(allowed))
        raise ValueError(f"correction coverage mismatch missing={missing} extra={extra}")
    if [row["row_key"] for row in correction_rows] != allowed:
        raise ValueError("correction rows are not in the locked correction order")
    ordered_packet_keys = list(packet_keys) if packet_keys is not None else list(packet_by_key)
    alias_records = resolve_chatgpt_original_row_key_aliases(list(original_by_key), ordered_packet_keys)
    alias_map = row_key_alias_map(alias_records)
    for key in allowed:
        original_row = original_row_for_canonical_key(original_by_key, key, alias_map)
        validate_chatgpt_correction_row(
            indexed[key],
            set(allowed),
            manifest,
            packet_by_key,
            packet_sha,
            original_row=original_row,
            correction_prompt_sha=correction_prompt_sha,
        )
    return indexed


def merge_chatgpt_round2_rows(
    original_rows: list[dict],
    correction_rows: list[dict],
    allowed_keys: list[str],
    manifest: dict,
    packet_by_key: dict[str, dict],
    packet_sha: str,
    correction_prompt_sha: str | None = None,
    original_lines: list[str] | None = None,
    correction_lines: list[str] | None = None,
    packet_keys: list[str] | None = None,
) -> tuple[list[dict], list[str]]:
    original = _index_unique(original_rows, "original ChatGPT submission")
    ordered_packet_keys = list(packet_keys) if packet_keys is not None else list(packet_by_key)
    alias_records = resolve_chatgpt_original_row_key_aliases(
        [row["row_key"] for row in original_rows],
        ordered_packet_keys,
    )
    alias_map = row_key_alias_map(alias_records)
    corrections = validate_chatgpt_correction_batch(
        correction_rows,
        allowed_keys,
        manifest,
        packet_by_key,
        packet_sha,
        original,
        correction_prompt_sha=correction_prompt_sha,
        packet_keys=ordered_packet_keys,
    )
    if original_lines is not None and len(original_lines) != len(original_rows):
        raise ValueError("original ChatGPT line count does not match parsed rows")
    if correction_lines is not None and len(correction_lines) != len(correction_rows):
        raise ValueError("correction line count does not match parsed rows")
    correction_line_by_key = {}
    if correction_lines is not None:
        correction_line_by_key = {
            row["row_key"]: line for line, row in zip(correction_lines, correction_rows)
        }
    merged_rows: list[dict] = []
    merged_lines: list[str] = []
    allowed = set(allowed_keys)
    expected_merged_keys = [
        canonical_row_key(row["row_key"], alias_map) for row in original_rows
    ]
    if expected_merged_keys != ordered_packet_keys:
        raise ValueError("original ChatGPT submission order does not match the packet")
    for index, row in enumerate(original_rows):
        key = canonical_row_key(row["row_key"], alias_map)
        if key in corrections:
            revised = corrections[key]
            merged_rows.append(revised)
            if correction_lines is not None:
                merged_lines.append(correction_line_by_key[key])
            else:
                merged_lines.append(json.dumps(revised, ensure_ascii=False, separators=(",", ":")))
        else:
            merged_rows.append(row)
            if original_lines is not None:
                merged_lines.append(original_lines[index])
            else:
                merged_lines.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
    if [row["row_key"] for row in merged_rows] != expected_merged_keys:
        raise ValueError("merged submission changed original row order")
    if [row["row_key"] for row in merged_rows] != ordered_packet_keys:
        raise ValueError("merged submission row_key order does not match the packet")
    if len(merged_rows) != len(original_rows):
        raise ValueError("merged submission changed original row count")
    for index, (original_row, merged_row, merged_line) in enumerate(zip(original_rows, merged_rows, merged_lines)):
        key = canonical_row_key(original_row["row_key"], alias_map)
        if key not in allowed:
            if merged_row != original_row:
                raise ValueError("unrevised row differs from the original submission")
            if original_lines is not None and merged_line != original_lines[index]:
                raise ValueError("unrevised row is not byte-identical to the original submission")
        elif merged_row != corrections[key]:
            raise ValueError("revised row does not match the ChatGPT correction return")
    return merged_rows, merged_lines


def inspect_chatgpt_correction_packages(
    *,
    original_chatgpt: Path,
    correction_return: Path | None,
    package_manifest: Path,
    correction_prompt: Path,
    package_zip: Path,
    batch_manifest: Path,
    packet: Path,
    packet_meta: Path,
    formal_prompt: Path,
    correction_queue: Path,
    original_subset: Path,
    expected_n_rows: int = 15,
) -> dict:
    """Read-only check that the ChatGPT correction package still matches locked inputs."""
    manifest = json.loads(Path(batch_manifest).read_text(encoding="utf-8"))
    package = json.loads(Path(package_manifest).read_text(encoding="utf-8"))
    packet_meta_payload = json.loads(Path(packet_meta).read_text(encoding="utf-8"))
    report = {
        "ok": True,
        "reasons": [],
        "n_rows": package.get("n_rows"),
        "row_keys": list(package.get("row_keys") or []),
        "original_submission_sha256": sha_file(original_chatgpt),
        "correction_prompt_sha256": sha_file(correction_prompt),
        "correction_package_sha256": sha_file(package_zip),
        "original_prompt_sha256": sha_file(formal_prompt),
        "original_queue_sha256": _queue_sha(manifest),
        "packet_sha256": sha_file(packet),
        "returns_present": bool(correction_return and Path(correction_return).is_file()),
    }
    checks = [
        (package.get("reviewer") == CHATGPT_REVIEWER, "ChatGPT correction package reviewer mismatch"),
        (package.get("reviewer_role") == CHATGPT_ROLE, "ChatGPT correction package reviewer_role mismatch"),
        (int(package.get("n_rows") or 0) == len(package.get("row_keys") or []), "ChatGPT correction package row count mismatch"),
        (
            package.get("n_rows") == expected_n_rows and len(package.get("row_keys") or []) == expected_n_rows,
            f"ChatGPT correction package must lock exactly {expected_n_rows} rows",
        ),
        (sha_file(original_chatgpt) == package.get("original_complete_submission_sha256"), "original ChatGPT submission SHA mismatch"),
        (sha_file(correction_prompt) == package.get("correction_prompt_sha256"), "ChatGPT correction prompt SHA mismatch"),
        (sha_file(formal_prompt) == package.get("original_prompt_sha256") == _formal_prompt_sha(manifest), "formal ChatGPT prompt SHA mismatch"),
        (sha_file(packet) == package.get("original_packet_sha256") == packet_meta_payload.get("chatgpt_packet_sha256"), "ChatGPT packet SHA mismatch"),
        (sha_file(batch_manifest) == package.get("manifest_sha256"), "batch manifest SHA mismatch"),
        (sha_file(correction_queue) == package.get("correction_queue_sha256"), "correction queue SHA mismatch"),
        (sha_file(original_subset) == package.get("original_subset_sha256"), "original ChatGPT subset SHA mismatch"),
        (package.get("import_round_must_remain") == CHATGPT_ROUND, "ChatGPT correction package must retain round=2"),
        (package.get("import_model_version_must_remain") == CHATGPT_MODEL_VERSION, "ChatGPT correction package must retain GPT-6"),
        (
            package.get("import_prompt_sha256_must_remain") == _formal_prompt_sha(manifest),
            "ChatGPT package formal prompt SHA mismatch",
        ),
        (
            package.get("import_queue_sha256_must_remain") == _queue_sha(manifest),
            "ChatGPT package queue SHA mismatch",
        ),
        (
            package.get("import_packet_sha256_must_remain") == sha_file(packet),
            "ChatGPT package packet SHA mismatch",
        ),
        (
            package.get("correction_prompt_sha256") != package.get("original_prompt_sha256"),
            "correction prompt SHA must stay distinct from the formal prompt SHA",
        ),
    ]
    original_rows = [row for _line, row in _load_jsonl_lines(original_chatgpt)]
    original_keys = [row["row_key"] for row in original_rows]
    packet_rows = [row for _line, row in _load_jsonl_lines(packet)]
    packet_keys = [row["row_key"] for row in packet_rows]
    locked = list(package.get("row_keys") or [])
    alias_records: list[dict] = []
    alias_error = None
    try:
        alias_records = resolve_chatgpt_original_row_key_aliases(original_keys, packet_keys)
    except ValueError as exc:
        alias_error = str(exc)
    alias_map = row_key_alias_map(alias_records) if alias_error is None else {}
    mapped_original_keys = [canonical_row_key(key, alias_map) for key in original_keys]
    report["row_key_aliases"] = alias_records
    checks.extend(
        [
            (len(original_keys) == len(set(original_keys)), "original ChatGPT submission has duplicate row_key"),
            (
                alias_error is None and mapped_original_keys == packet_keys,
                alias_error or "original ChatGPT submission order does not match the packet",
            ),
            (all(key in set(packet_keys) for key in locked), "locked correction row_key is missing from the packet"),
            (
                alias_error is None and all(key in set(mapped_original_keys) for key in locked),
                "locked correction row_key is missing from the original submission",
            ),
            ([key for key in packet_keys if key in set(locked)] == locked, "locked correction row_key order mismatch"),
        ]
    )
    if report["returns_present"]:
        correction_rows = [row for _line, row in _load_jsonl_lines(correction_return)]
        checks.append(
            ([row["row_key"] for row in correction_rows] == locked, "correction return row_key order mismatch")
        )
        report["correction_return_sha256"] = sha_file(correction_return)
    for ok, reason in checks:
        if not ok:
            report["ok"] = False
            report["reasons"].append(reason)
    return report


def _record_mapping(original_row: dict, revised_row: dict) -> dict:
    changes = {}
    tracked_fields = CHANGE_FIELDS + (("row_key",) if original_row.get("row_key") != revised_row.get("row_key") else ())
    for field in tracked_fields:
        if original_row.get(field) != revised_row.get(field):
            changes[field] = {"original": original_row.get(field), "revised": revised_row.get(field)}
    mapping = {
        "row_key": revised_row["row_key"],
        "original_returned_row_key": original_row["row_key"],
        "original_decision": original_row.get("decision"),
        "revised_decision": revised_row.get("decision"),
        "original_reason": original_row.get("reason"),
        "revised_reason": revised_row.get("reason"),
        "original_scope": original_row.get("scope"),
        "revised_scope": revised_row.get("scope"),
        "original_dependency": original_row.get("dependency"),
        "revised_dependency": revised_row.get("dependency"),
        "changed_fields": changes,
        "submitted_at": revised_row.get("submitted_at"),
        "round": revised_row.get("round"),
    }
    if original_row.get("row_key") != revised_row.get("row_key"):
        mapping["row_key_alias_applied"] = True
        mapping["row_key_alias_reason"] = LOCKED_ROW_KEY_ALIAS_REASON
    return mapping


def merge_chatgpt_round2_batch(
    *,
    original_chatgpt: Path,
    correction_return: Path,
    package_manifest: Path,
    correction_prompt: Path,
    package_zip: Path,
    batch_manifest: Path,
    packet: Path,
    packet_meta: Path,
    formal_prompt: Path,
    correction_queue: Path,
    original_subset: Path,
    output_dir: Path,
    expected_n_rows: int = 15,
) -> dict:
    originals = [
        original_chatgpt,
        correction_return,
        package_manifest,
        correction_prompt,
        package_zip,
        batch_manifest,
        packet,
        packet_meta,
        formal_prompt,
        correction_queue,
        original_subset,
    ]
    output_dir = Path(output_dir)
    manifest = json.loads(Path(batch_manifest).read_text(encoding="utf-8"))
    batch_id = str(manifest.get("batch_id") or "")
    candidate_name = candidate_filename(batch_id)
    candidate_path = output_dir / candidate_name
    for src in originals:
        _assert_not_same_file(src, candidate_path)
        _assert_not_same_file(src, output_dir / AUDIT_FILENAME)
        _assert_not_same_file(src, output_dir / MANIFEST_FILENAME)
    if output_dir.resolve() in {Path(path).resolve().parent for path in originals}:
        raise ValueError("ChatGPT correction merge output directory must be separate from original files")
    if "inbox" in output_dir.resolve().parts:
        raise ValueError("ChatGPT correction merge must not write into the formal inbox")
    _assert_candidate_output_isolated(output_dir, batch_id)

    inspection = inspect_chatgpt_correction_packages(
        original_chatgpt=original_chatgpt,
        correction_return=correction_return,
        package_manifest=package_manifest,
        correction_prompt=correction_prompt,
        package_zip=package_zip,
        batch_manifest=batch_manifest,
        packet=packet,
        packet_meta=packet_meta,
        formal_prompt=formal_prompt,
        correction_queue=correction_queue,
        original_subset=original_subset,
        expected_n_rows=expected_n_rows,
    )
    if not inspection["ok"]:
        raise ValueError("ChatGPT correction package inspection failed: " + "; ".join(inspection["reasons"]))

    if not is_supported_protocol(manifest.get("review_protocol")):
        raise ValueError("old or unknown review protocol cannot be corrected")
    package = json.loads(Path(package_manifest).read_text(encoding="utf-8"))
    packet_sha = sha_file(packet)
    original_loaded = _load_jsonl_lines(original_chatgpt)
    correction_loaded = _load_jsonl_lines(correction_return)
    packet_loaded = _load_jsonl_lines(packet)
    packet_keys = [row["row_key"] for _line, row in packet_loaded]
    packet_by_key = {row["row_key"]: row for _line, row in packet_loaded}
    original_rows = [row for _line, row in original_loaded]
    original_lines = [line for line, _row in original_loaded]
    correction_rows = [row for _line, row in correction_loaded]
    correction_lines = [line for line, _row in correction_loaded]
    allowed_keys = list(package["row_keys"])
    alias_records = resolve_chatgpt_original_row_key_aliases(
        [row["row_key"] for row in original_rows],
        packet_keys,
    )
    alias_map = row_key_alias_map(alias_records)
    merged_rows, merged_lines = merge_chatgpt_round2_rows(
        original_rows,
        correction_rows,
        allowed_keys,
        manifest,
        packet_by_key,
        packet_sha,
        correction_prompt_sha=sha_file(correction_prompt),
        original_lines=original_lines,
        correction_lines=correction_lines,
        packet_keys=packet_keys,
    )
    expected_keys = set(packet_by_key)
    _index_submission(merged_rows, expected_keys, CHATGPT_REVIEWER, manifest, packet_by_key, packet_sha)
    if [row["row_key"] for row in merged_rows] != packet_keys:
        raise ValueError("merged submission row_key order does not match the packet")

    output_dir.mkdir(parents=True, exist_ok=True)
    merged_sha = _write_jsonl_lines(candidate_path, merged_lines)
    original_by_canonical = {
        canonical_row_key(row["row_key"], alias_map): row for row in original_rows
    }
    revised_keys = list(allowed_keys)
    retained_keys = [
        canonical_row_key(row["row_key"], alias_map)
        for row in original_rows
        if canonical_row_key(row["row_key"], alias_map) not in set(revised_keys)
    ]
    replaced = [
        _record_mapping(
            original_by_canonical[key],
            next(row for row in merged_rows if row["row_key"] == key),
        )
        for key in revised_keys
    ]
    merged_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    audit = {
        "review_protocol": manifest.get("review_protocol"),
        "mechanism_version": MECHANISM_VERSION,
        "batch_id": manifest.get("batch_id"),
        "reviewer": CHATGPT_REVIEWER,
        "correction_applied": True,
        "round_retained": 2,
        "round_retained_note": "Audit round is ChatGPT round=2. Unrevised original rows keep their original round metadata.",
        "submitted_at_policy": "preserve_original_values",
        "formal_prompt_sha256": sha_file(formal_prompt),
        "correction_prompt_sha256": sha_file(correction_prompt),
        "original_queue_sha256": _queue_sha(manifest),
        "packet_sha256": packet_sha,
        "original_submission_sha256": sha_file(original_chatgpt),
        "correction_return_sha256": sha_file(correction_return),
        "correction_package_sha256": sha_file(package_zip),
        "correction_queue_sha256": sha_file(correction_queue),
        "original_subset_sha256": sha_file(original_subset),
        "merged_candidate_sha256": merged_sha,
        "n_original_rows": len(original_rows),
        "n_correction_rows": len(correction_rows),
        "n_replaced_rows": len(revised_keys),
        "n_retained_rows": len(retained_keys),
        "n_merged_rows": len(merged_rows),
        "revised_row_keys": revised_keys,
        "retained_row_keys": retained_keys,
        "row_key_aliases": alias_records,
        "n_row_key_aliases": len(alias_records),
        "replaced_row_mapping": replaced,
        "merged_at": merged_at,
        "validation": {
            "ok": True,
            "candidate_rows_revalidated": len(merged_rows),
            "duplicate_row_key": 0,
            "missing_row_key": 0,
            "order_changed": 0,
        },
        "source_paths": {
            "original_chatgpt": str(Path(original_chatgpt).resolve()),
            "correction_return": str(Path(correction_return).resolve()),
            "packet": str(Path(packet).resolve()),
            "batch_manifest": str(Path(batch_manifest).resolve()),
            "formal_prompt": str(Path(formal_prompt).resolve()),
            "correction_prompt": str(Path(correction_prompt).resolve()),
            "package_zip": str(Path(package_zip).resolve()),
        },
        "signed_by_agent": False,
        "human_signed": False,
        "inbox_written": False,
        "imported": False,
        "note": "Candidate file is a revised ChatGPT submission for later authorized import. It is not an unrevised original model output.",
    }
    write_json(output_dir / AUDIT_FILENAME, audit)
    merge_manifest = {
        "mechanism_version": MECHANISM_VERSION,
        "review_protocol": manifest.get("review_protocol"),
        "batch_id": manifest.get("batch_id"),
        "inputs": {
            "original_chatgpt": str(Path(original_chatgpt).resolve()),
            "correction_return": str(Path(correction_return).resolve()),
            "package_manifest": str(Path(package_manifest).resolve()),
            "correction_prompt": str(Path(correction_prompt).resolve()),
            "package_zip": str(Path(package_zip).resolve()),
            "batch_manifest": str(Path(batch_manifest).resolve()),
            "packet": str(Path(packet).resolve()),
            "packet_meta": str(Path(packet_meta).resolve()),
            "formal_prompt": str(Path(formal_prompt).resolve()),
            "correction_queue": str(Path(correction_queue).resolve()),
            "original_subset": str(Path(original_subset).resolve()),
        },
        "input_sha256": {
            "original_chatgpt": sha_file(original_chatgpt),
            "correction_return": sha_file(correction_return),
            "package_manifest": sha_file(package_manifest),
            "correction_prompt": sha_file(correction_prompt),
            "package_zip": sha_file(package_zip),
            "batch_manifest": sha_file(batch_manifest),
            "packet": sha_file(packet),
            "packet_meta": sha_file(packet_meta),
            "formal_prompt": sha_file(formal_prompt),
            "correction_queue": sha_file(correction_queue),
            "original_subset": sha_file(original_subset),
        },
        "output_sha256": {
            candidate_name: merged_sha,
            AUDIT_FILENAME: sha_file(output_dir / AUDIT_FILENAME),
        },
        "code_hash": code_hash(package_root()),
        "python": sys.version,
        "platform": platform.platform(),
        "merged_at": merged_at,
        "round_retained": 2,
        "row_key_aliases": alias_records,
        "inbox_written": False,
        "imported": False,
    }
    write_json(output_dir / MANIFEST_FILENAME, merge_manifest)
    verify_chatgpt_correction_audit(
        output_dir,
        manifest,
        packet_by_key,
        packet_sha,
        original_chatgpt=original_chatgpt,
        correction_return=correction_return,
        correction_prompt_sha=sha_file(correction_prompt),
    )
    return audit


def verify_chatgpt_correction_audit(
    root: Path,
    manifest: dict,
    packet_by_key: dict[str, dict],
    packet_sha: str,
    *,
    original_chatgpt: Path,
    correction_return: Path,
    correction_prompt_sha: str | None = None,
    merged_path: Path | None = None,
) -> dict:
    root = Path(root)
    audit_path = root / AUDIT_FILENAME
    candidate_name = candidate_filename(str(manifest.get("batch_id") or ""))
    candidate_path = Path(merged_path) if merged_path is not None else root / candidate_name
    manifest_path = root / MANIFEST_FILENAME
    if not audit_path.is_file():
        raise ValueError("merge_audit.json is missing")
    if not candidate_path.is_file():
        raise ValueError("ChatGPT candidate file is missing")
    if not manifest_path.is_file():
        raise ValueError("merge_manifest.json is missing")
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    recorded_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not is_supported_protocol(audit.get("review_protocol")):
        raise ValueError("ChatGPT correction audit protocol mismatch")
    if audit.get("correction_applied") is not True:
        raise ValueError("ChatGPT correction audit does not record a revision")
    if audit.get("round_retained") != 2:
        raise ValueError("ChatGPT correction audit must retain round=2")
    if sha_file(original_chatgpt) != audit.get("original_submission_sha256"):
        raise ValueError("original ChatGPT submission SHA mismatch")
    if sha_file(correction_return) != audit.get("correction_return_sha256"):
        raise ValueError("ChatGPT correction return SHA mismatch")
    if sha_file(candidate_path) != audit.get("merged_candidate_sha256"):
        raise ValueError("merged ChatGPT candidate SHA mismatch")
    if recorded_manifest.get("output_sha256", {}).get(candidate_name) != audit.get("merged_candidate_sha256"):
        raise ValueError("merge manifest candidate SHA mismatch")
    if recorded_manifest.get("output_sha256", {}).get(AUDIT_FILENAME) != sha_file(audit_path):
        raise ValueError("merge manifest audit SHA mismatch")
    if audit.get("formal_prompt_sha256") != _formal_prompt_sha(manifest):
        raise ValueError("ChatGPT correction audit formal prompt SHA mismatch")
    if correction_prompt_sha and audit.get("correction_prompt_sha256") != correction_prompt_sha:
        raise ValueError("ChatGPT correction audit correction prompt SHA mismatch")
    if audit.get("correction_prompt_sha256") == audit.get("formal_prompt_sha256"):
        raise ValueError("correction prompt SHA must not be recorded as the formal prompt SHA")
    if audit.get("packet_sha256") != packet_sha:
        raise ValueError("ChatGPT correction audit packet SHA mismatch")
    if audit.get("original_queue_sha256") != _queue_sha(manifest):
        raise ValueError("ChatGPT correction audit queue SHA mismatch")

    original_loaded = _load_jsonl_lines(original_chatgpt)
    correction_loaded = _load_jsonl_lines(correction_return)
    candidate_loaded = _load_jsonl_lines(candidate_path)
    original_rows = [row for _line, row in original_loaded]
    original_lines = [line for line, _row in original_loaded]
    correction_rows = [row for _line, row in correction_loaded]
    correction_lines = [line for line, _row in correction_loaded]
    candidate_rows = [row for _line, row in candidate_loaded]
    candidate_lines = [line for line, _row in candidate_loaded]
    revised_keys = list(audit.get("revised_row_keys") or [])
    retained_keys = list(audit.get("retained_row_keys") or [])
    packet_keys = list(packet_by_key)
    alias_records = resolve_chatgpt_original_row_key_aliases(
        [row["row_key"] for row in original_rows],
        packet_keys,
    )
    alias_map = row_key_alias_map(alias_records)
    recorded_aliases = audit.get("row_key_aliases")
    if recorded_aliases is None:
        recorded_aliases = []
    if recorded_aliases != alias_records:
        raise ValueError("ChatGPT correction audit row_key alias mismatch")
    if recorded_manifest.get("row_key_aliases") not in (None, alias_records) and recorded_manifest.get("row_key_aliases") != alias_records:
        raise ValueError("merge manifest row_key alias mismatch")
    if alias_records and recorded_manifest.get("row_key_aliases") != alias_records:
        raise ValueError("merge manifest row_key alias mismatch")
    if len(revised_keys) != len(set(revised_keys)):
        raise ValueError("ChatGPT correction audit has duplicate revised row_key")
    if len(retained_keys) != len(set(retained_keys)):
        raise ValueError("ChatGPT correction audit has duplicate retained row_key")
    if set(revised_keys) & set(retained_keys):
        raise ValueError("ChatGPT revised and retained row_key sets overlap")
    expected_keys = set(packet_keys)
    mapped_original_keys = [canonical_row_key(row["row_key"], alias_map) for row in original_rows]
    if mapped_original_keys != packet_keys:
        raise ValueError("original ChatGPT submission order does not match the packet")
    if set(revised_keys) | set(retained_keys) != expected_keys:
        raise ValueError("ChatGPT revised and retained row_key sets are incomplete")
    if audit.get("n_replaced_rows") != len(revised_keys) or audit.get("n_correction_rows") != len(correction_rows):
        raise ValueError("ChatGPT correction audit revised row count mismatch")
    if audit.get("n_retained_rows") != len(retained_keys):
        raise ValueError("ChatGPT correction audit retained row count mismatch")
    if [row["row_key"] for row in correction_rows] != revised_keys:
        raise ValueError("ChatGPT correction return row_key order mismatch")
    merged_rows, merged_lines = merge_chatgpt_round2_rows(
        original_rows,
        correction_rows,
        revised_keys,
        manifest,
        packet_by_key,
        packet_sha,
        correction_prompt_sha=correction_prompt_sha,
        original_lines=original_lines,
        correction_lines=correction_lines,
        packet_keys=packet_keys,
    )
    if candidate_rows != merged_rows or candidate_lines != merged_lines:
        raise ValueError("merged ChatGPT candidate does not match original plus correction")
    if [row["row_key"] for row in candidate_rows] != packet_keys:
        raise ValueError("merged submission row_key order does not match the packet")
    retained = set(retained_keys)
    original_by_canonical = {
        canonical_row_key(row["row_key"], alias_map): row for row in original_rows
    }
    original_line_by_canonical = {
        canonical_row_key(row["row_key"], alias_map): line for line, row in original_loaded
    }
    correction_line_by_key = {row["row_key"]: line for line, row in correction_loaded}
    for line, row in candidate_loaded:
        key = row["row_key"]
        if row.get("round") != CHATGPT_ROUND:
            raise ValueError("ChatGPT merged row must retain round=2")
        if row.get("model_version") != CHATGPT_MODEL_VERSION:
            raise ValueError("ChatGPT merged row model_version must be exactly GPT-6")
        note = row.get("adjudication_note")
        if not isinstance(note, str) or not note.strip():
            raise ValueError("ChatGPT adjudication_note is required")
        _keep_submitted_at(row)
        if row.get("submitted_at") != original_by_canonical[key].get("submitted_at"):
            raise ValueError("ChatGPT merged row must keep the original submitted_at value")
        if key in retained and line != original_line_by_canonical[key]:
            raise ValueError("unrevised row is not byte-identical to the original submission")
        if key in set(revised_keys) and line != correction_line_by_key[key]:
            raise ValueError("revised row is not byte-identical to the ChatGPT correction return")
    _index_submission(candidate_rows, expected_keys, CHATGPT_REVIEWER, manifest, packet_by_key, packet_sha)
    if audit.get("merged_candidate_sha256") == audit.get("original_submission_sha256"):
        raise ValueError("merged candidate must not be recorded as the unrevised original")
    if audit.get("n_merged_rows") != len(candidate_rows):
        raise ValueError("ChatGPT correction audit merged row count mismatch")
    if audit.get("n_original_rows") != len(original_rows):
        raise ValueError("ChatGPT correction audit original row count mismatch")
    return audit


def chatgpt_correction_dir(inbox: Path) -> Path:
    return Path(inbox) / INBOX_CORRECTION_DIRNAME


def chatgpt_correction_present(inbox: Path) -> bool:
    return chatgpt_correction_dir(inbox).exists()


def _zip_member_sha(zip_path: Path, member: str) -> str:
    with zipfile.ZipFile(zip_path) as archive:
        try:
            payload = archive.read(member)
        except KeyError as exc:
            raise ValueError(f"ChatGPT correction package is missing {member}") from exc
    return sha_bytes(payload)


def _require_chatgpt_correction_materials(inbox: Path) -> dict[str, Path]:
    inbox = Path(inbox)
    root = chatgpt_correction_dir(inbox)
    paths = {
        "audit": root / AUDIT_FILENAME,
        "manifest": root / MANIFEST_FILENAME,
        "original": root / INBOX_ORIGINAL_FILENAME,
        "correction_return": root / INBOX_CORRECTION_RETURN_FILENAME,
        "package_zip": root / INBOX_PACKAGE_ZIP_FILENAME,
    }
    missing = [name for name, path in paths.items() if not path.is_file()]
    if missing:
        raise ValueError("ChatGPT correction audit materials are missing: " + ",".join(missing))
    return paths


def verify_inbox_chatgpt_correction_materials(inbox: Path, manifest: dict, packet_sha: str) -> dict:
    """Verify staged ChatGPT correction copies without requiring chatgpt.jsonl."""
    paths = _require_chatgpt_correction_materials(inbox)
    audit = json.loads(paths["audit"].read_text(encoding="utf-8"))
    recorded_manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    if sha_file(paths["original"]) != audit.get("original_submission_sha256"):
        raise ValueError("original ChatGPT submission SHA mismatch")
    if sha_file(paths["correction_return"]) != audit.get("correction_return_sha256"):
        raise ValueError("ChatGPT correction return SHA mismatch")
    if sha_file(paths["package_zip"]) != audit.get("correction_package_sha256"):
        raise ValueError("ChatGPT correction package SHA mismatch")
    prompt_sha = _zip_member_sha(paths["package_zip"], INBOX_CORRECTION_PROMPT_MEMBER)
    if prompt_sha != audit.get("correction_prompt_sha256"):
        raise ValueError("ChatGPT correction audit correction prompt SHA mismatch")
    if audit.get("formal_prompt_sha256") != _formal_prompt_sha(manifest):
        raise ValueError("ChatGPT correction audit formal prompt SHA mismatch")
    if audit.get("packet_sha256") != packet_sha:
        raise ValueError("ChatGPT correction audit packet SHA mismatch")
    if recorded_manifest.get("output_sha256", {}).get(AUDIT_FILENAME) != sha_file(paths["audit"]):
        raise ValueError("merge manifest audit SHA mismatch")
    if recorded_manifest.get("input_sha256", {}).get("package_zip") != sha_file(paths["package_zip"]):
        raise ValueError("merge manifest package ZIP SHA mismatch")
    if recorded_manifest.get("input_sha256", {}).get("correction_prompt") != prompt_sha:
        raise ValueError("merge manifest correction prompt SHA mismatch")
    return audit


def verify_inbox_chatgpt_correction(
    inbox: Path,
    manifest: dict,
    packet_by_key: dict[str, dict],
    packet_sha: str,
) -> dict:
    """Re-verify the ChatGPT Round 2 chain from inbox copies only."""
    inbox = Path(inbox)
    paths = _require_chatgpt_correction_materials(inbox)
    chatgpt_path = inbox / "chatgpt.jsonl"
    if not chatgpt_path.is_file():
        raise ValueError("chatgpt.jsonl is missing")
    materials = verify_inbox_chatgpt_correction_materials(inbox, manifest, packet_sha)
    prompt_sha = materials.get("correction_prompt_sha256")
    audit = verify_chatgpt_correction_audit(
        chatgpt_correction_dir(inbox),
        manifest,
        packet_by_key,
        packet_sha,
        original_chatgpt=paths["original"],
        correction_return=paths["correction_return"],
        correction_prompt_sha=prompt_sha,
        merged_path=chatgpt_path,
    )
    if sha_file(chatgpt_path) != audit.get("merged_candidate_sha256"):
        raise ValueError("inbox chatgpt.jsonl is not the audited merged submission")
    if sha_file(paths["package_zip"]) != audit.get("correction_package_sha256"):
        raise ValueError("ChatGPT correction package SHA mismatch")
    return audit


def inbox_chatgpt_correction_extra(
    inbox: Path,
    manifest: dict,
    packet_by_key: dict[str, dict],
    packet_sha: str,
    *,
    chatgpt_imported: bool,
) -> dict:
    """Return ChatGPT correction receipt fields only after ChatGPT is imported."""
    if not chatgpt_correction_present(inbox):
        return {}
    if not chatgpt_imported:
        verify_inbox_chatgpt_correction_materials(inbox, manifest, packet_sha)
        return {}
    audit = verify_inbox_chatgpt_correction(inbox, manifest, packet_by_key, packet_sha)
    root = chatgpt_correction_dir(inbox)
    return {
        "chatgpt_correction_applied": True,
        "chatgpt_original_submission_sha256": audit["original_submission_sha256"],
        "chatgpt_correction_return_sha256": audit["correction_return_sha256"],
        "chatgpt_correction_prompt_sha256": audit["correction_prompt_sha256"],
        "chatgpt_correction_package_sha256": audit["correction_package_sha256"],
        "chatgpt_merged_submission_sha256": audit["merged_candidate_sha256"],
        "chatgpt_merge_audit_sha256": sha_file(root / AUDIT_FILENAME),
        "chatgpt_merge_manifest_sha256": sha_file(root / MANIFEST_FILENAME),
        "chatgpt_revised_row_keys": list(audit["revised_row_keys"]),
        "chatgpt_retained_row_keys": list(audit["retained_row_keys"]),
    }
