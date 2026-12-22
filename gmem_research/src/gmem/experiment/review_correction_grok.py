"""Independent Grok-only round=1 citation-correction merge and audit chain.

Gemini/Grok dual-correction merge stays in review_correction.py. This module
does not fabricate a Gemini correction package, write inbox files, import a
batch, or change receipts, ledgers, or G0. Original Gemini and Grok
submissions stay unchanged. Merged Grok candidate files are written only to a
separate output directory. Inbox verification reads staged copies only.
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
    REVIEW_PROTOCOL_V2,
    _index_submission,
    sha_bytes,
    sha_file,
)
from gmem.experiment.review_correction import (
    REQUIRED_FIELDS,
    merge_reviewer_rows,
)
from gmem.manifests import atomic_write, code_hash, write_json

GROK_REVIEWER = "grok_cursor_ask"
GROK_ROLE = "secondary"
GROK_MODEL_VERSION = "Grok 4.7"
GROK_ROUND = 1
MECHANISM_VERSION = "grok-only-round1-correction-merge-v1"
AUDIT_FILENAME = "merge_audit.json"
MANIFEST_FILENAME = "merge_manifest.json"
PLACEHOLDER_SUBMITTED_AT = "由操作者按真实提交时间填写的 ISO-8601 UTC"
INBOX_CORRECTION_DIRNAME = "grok_correction"
INBOX_ORIGINAL_FILENAME = "original_submission.jsonl"
INBOX_CORRECTION_RETURN_FILENAME = "correction_return.jsonl"
INBOX_PACKAGE_ZIP_FILENAME = "correction_package.zip"
INBOX_CORRECTION_PROMPT_MEMBER = "grok_span_correction.md"
GROK_ONLY_CORRECTION_RECEIPT_FIELDS = (
    "grok_only_correction_applied",
    "grok_only_original_submission_sha256",
    "grok_only_correction_return_sha256",
    "grok_only_correction_prompt_sha256",
    "grok_only_correction_package_sha256",
    "grok_only_merged_submission_sha256",
    "grok_only_merge_audit_sha256",
    "grok_only_merge_manifest_sha256",
    "grok_only_revised_row_keys",
    "grok_only_retained_row_keys",
)


def candidate_filename(batch_id: str) -> str:
    if not isinstance(batch_id, str) or not batch_id.strip():
        raise ValueError("batch_id is required for the Grok candidate filename")
    return f"grok_{batch_id}_corrected_candidate.jsonl"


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
        raise ValueError("Grok-only correction merge must not overwrite original review files")


def _non_span_fields_equal(original_row: dict, revised_row: dict) -> bool:
    for field in REQUIRED_FIELDS:
        if field == "support_paths":
            continue
        if original_row.get(field) != revised_row.get(field):
            return False
    extra_original = set(original_row) - set(REQUIRED_FIELDS)
    extra_revised = set(revised_row) - set(REQUIRED_FIELDS)
    if extra_original != extra_revised:
        return False
    return all(original_row.get(field) == revised_row.get(field) for field in extra_original)


def inspect_grok_only_correction_package(
    *,
    original_grok: Path,
    original_gemini: Path,
    correction_return: Path | None,
    package_manifest: Path,
    correction_prompt: Path,
    package_zip: Path,
    batch_manifest: Path,
    grok_queue: Path,
    gemini_queue: Path,
    formal_prompt: Path,
    expected_n_rows: int | None = None,
    expected_row_keys: list[str] | None = None,
    expected_original_grok_sha256: str | None = None,
    expected_original_gemini_sha256: str | None = None,
    expected_correction_return_sha256: str | None = None,
) -> dict:
    """Read-only check that the Grok-only correction package still matches locked inputs."""
    manifest = json.loads(Path(batch_manifest).read_text(encoding="utf-8"))
    package = json.loads(Path(package_manifest).read_text(encoding="utf-8"))
    locked = list(package.get("row_keys") or [])
    report = {
        "ok": True,
        "reasons": [],
        "n_rows": package.get("n_rows"),
        "row_keys": locked,
        "original_submission_sha256": {
            "gemini.jsonl": sha_file(original_gemini),
            "grok.jsonl": sha_file(original_grok),
        },
        "correction_prompt_sha256": sha_file(correction_prompt),
        "correction_package_sha256": sha_file(package_zip),
        "original_prompt_sha256": sha_file(formal_prompt),
        "original_queue_sha256": sha_file(grok_queue),
        "returns_present": bool(correction_return and Path(correction_return).is_file()),
    }
    checks = [
        (manifest.get("review_protocol") == REVIEW_PROTOCOL_V2, "old or unknown review protocol cannot be corrected"),
        (package.get("reviewer") == GROK_REVIEWER, "Grok correction package reviewer mismatch"),
        (int(package.get("n_rows") or 0) == len(locked), "Grok correction package row count mismatch"),
        (sha_file(original_grok) == package.get("original_complete_submission_sha256"), "original Grok submission SHA mismatch"),
        (sha_file(correction_prompt) == package.get("correction_prompt_sha256"), "Grok correction prompt SHA mismatch"),
        (sha_file(formal_prompt) == package.get("original_prompt_sha256") == (manifest.get("prompt_sha256") or {}).get(GROK_REVIEWER), "formal Grok prompt SHA mismatch"),
        (sha_file(grok_queue) == package.get("original_queue_sha256") == (manifest.get("reviewer_queue_sha256") or {}).get(GROK_REVIEWER), "Grok queue SHA mismatch"),
        (sha_file(gemini_queue) == (manifest.get("reviewer_queue_sha256") or {}).get("gemini_web"), "Gemini queue SHA mismatch"),
        (sha_file(batch_manifest) == package.get("manifest_sha256"), "batch manifest SHA mismatch"),
        (package.get("import_round_must_remain") == GROK_ROUND, "Grok correction package must retain round=1"),
        (
            package.get("import_prompt_sha256_must_remain") == (manifest.get("prompt_sha256") or {}).get(GROK_REVIEWER),
            "Grok package formal prompt SHA mismatch",
        ),
        (
            package.get("import_queue_sha256_must_remain") == (manifest.get("reviewer_queue_sha256") or {}).get(GROK_REVIEWER),
            "Grok package queue SHA mismatch",
        ),
        (
            package.get("correction_prompt_sha256") != package.get("original_prompt_sha256"),
            "correction prompt SHA must stay distinct from the formal prompt SHA",
        ),
    ]
    if expected_n_rows is not None:
        checks.append(
            (
                package.get("n_rows") == expected_n_rows and len(locked) == expected_n_rows,
                f"Grok correction package must lock exactly {expected_n_rows} rows",
            )
        )
    if expected_row_keys is not None:
        checks.append((locked == list(expected_row_keys), "Grok correction package row_key lock mismatch"))
    if expected_original_grok_sha256 is not None:
        checks.append((sha_file(original_grok) == expected_original_grok_sha256, "locked original Grok SHA mismatch"))
    if expected_original_gemini_sha256 is not None:
        checks.append((sha_file(original_gemini) == expected_original_gemini_sha256, "locked original Gemini SHA mismatch"))
    original_rows = [row for _line, row in _load_jsonl_lines(original_grok)]
    original_keys = [row["row_key"] for row in original_rows]
    queue_rows = [row for _line, row in _load_jsonl_lines(grok_queue)]
    queue_keys = [row["row_key"] for row in queue_rows]
    checks.extend(
        [
            (len(original_keys) == len(set(original_keys)), "original Grok submission has duplicate row_key"),
            (original_keys == queue_keys, "original Grok submission order does not match the Grok queue"),
            (all(key in set(original_keys) for key in locked), "locked correction row_key is missing from the original submission"),
            ([key for key in original_keys if key in set(locked)] == locked, "locked correction row_key order mismatch"),
        ]
    )
    if report["returns_present"]:
        correction_rows = [row for _line, row in _load_jsonl_lines(correction_return)]
        checks.append(([row["row_key"] for row in correction_rows] == locked, "correction return row_key order mismatch"))
        report["correction_return_sha256"] = sha_file(correction_return)
        if expected_correction_return_sha256 is not None:
            checks.append(
                (
                    sha_file(correction_return) == expected_correction_return_sha256,
                    "locked Grok correction return SHA mismatch",
                )
            )
    for ok, reason in checks:
        if not ok:
            report["ok"] = False
            report["reasons"].append(reason)
    return report


def merge_grok_only_rows(
    original_rows: list[dict],
    correction_rows: list[dict],
    allowed_keys: list[str],
    manifest: dict,
    queue_by_key: dict[str, dict],
    original_lines: list[str] | None = None,
    correction_lines: list[str] | None = None,
) -> tuple[list[dict], list[str]]:
    merged_rows = merge_reviewer_rows(
        original_rows,
        correction_rows,
        allowed_keys,
        GROK_REVIEWER,
        manifest,
        queue_by_key,
    )
    if original_lines is not None and len(original_lines) != len(original_rows):
        raise ValueError("original Grok line count does not match parsed rows")
    if correction_lines is not None and len(correction_lines) != len(correction_rows):
        raise ValueError("correction line count does not match parsed rows")
    original_by_key = _index_unique(original_rows, "original Grok submission")
    corrections = _index_unique(correction_rows, "Grok correction submission")
    allowed = set(allowed_keys)
    correction_line_by_key = {}
    if correction_lines is not None:
        correction_line_by_key = {row["row_key"]: line for line, row in zip(correction_lines, correction_rows)}
    merged_lines: list[str] = []
    for index, (original_row, merged_row) in enumerate(zip(original_rows, merged_rows)):
        key = original_row["row_key"]
        if key in allowed:
            revised = corrections[key]
            if merged_row != revised:
                raise ValueError("revised row does not match the Grok correction return")
            if not _non_span_fields_equal(original_row, revised):
                raise ValueError("Grok-only correction may change only support_paths")
            if revised.get("support_paths") == original_row.get("support_paths"):
                raise ValueError("Grok-only correction must replace the illegal support_paths")
            if revised.get("submitted_at") != original_row.get("submitted_at"):
                raise ValueError("correction row must keep the original submitted_at value")
            if revised.get("round") != GROK_ROUND:
                raise ValueError("Grok correction row must retain round=1")
            if revised.get("reviewer") != GROK_REVIEWER or revised.get("reviewer_role") != GROK_ROLE:
                raise ValueError("Grok correction row identity mismatch")
            if revised.get("model_version") != GROK_MODEL_VERSION:
                raise ValueError("model_version must be exactly Grok 4.7")
            if correction_lines is not None:
                merged_lines.append(correction_line_by_key[key])
            else:
                merged_lines.append(json.dumps(revised, ensure_ascii=False, separators=(",", ":")))
        else:
            if merged_row != original_row:
                raise ValueError("unrevised row differs from the original submission")
            if original_lines is not None:
                if json.loads(original_lines[index]) != original_row:
                    raise ValueError("original Grok line does not match the parsed original row")
                merged_lines.append(original_lines[index])
            else:
                merged_lines.append(json.dumps(original_row, ensure_ascii=False, separators=(",", ":")))
    if [row["row_key"] for row in merged_rows] != [row["row_key"] for row in original_rows]:
        raise ValueError("merged submission changed original row order")
    if len(merged_rows) != len(original_rows):
        raise ValueError("merged submission changed original row count")
    for index, (original_row, merged_row, merged_line) in enumerate(zip(original_rows, merged_rows, merged_lines)):
        key = original_row["row_key"]
        if key not in allowed:
            if merged_row != original_row:
                raise ValueError("unrevised row differs from the original submission")
            if original_lines is not None and merged_line != original_lines[index]:
                raise ValueError("unrevised row is not byte-identical to the original submission")
        elif merged_row != corrections[key]:
            raise ValueError("revised row does not match the Grok correction return")
        if merged_row.get("submitted_at") != original_row.get("submitted_at"):
            raise ValueError("merged row must keep the original submitted_at value")
        if merged_row.get("round") != original_row.get("round"):
            raise ValueError("merged row must keep the original round value")
    return merged_rows, merged_lines


def merge_grok_only_correction_batch(
    *,
    original_gemini: Path,
    original_grok: Path,
    grok_correction: Path,
    grok_package_manifest: Path,
    grok_correction_prompt: Path,
    grok_package_zip: Path,
    batch_manifest: Path,
    gemini_queue: Path,
    grok_queue: Path,
    formal_prompt: Path,
    output_dir: Path,
    expected_n_rows: int | None = None,
    expected_row_keys: list[str] | None = None,
    expected_original_grok_sha256: str | None = None,
    expected_original_gemini_sha256: str | None = None,
    expected_correction_return_sha256: str | None = None,
) -> dict:
    originals = [
        original_gemini,
        original_grok,
        grok_correction,
        grok_package_manifest,
        grok_correction_prompt,
        grok_package_zip,
        batch_manifest,
        gemini_queue,
        grok_queue,
        formal_prompt,
    ]
    output_dir = Path(output_dir)
    manifest = json.loads(Path(batch_manifest).read_text(encoding="utf-8"))
    candidate_name = candidate_filename(str(manifest.get("batch_id") or ""))
    candidate_path = output_dir / candidate_name
    for src in originals:
        _assert_not_same_file(src, candidate_path)
        _assert_not_same_file(src, output_dir / AUDIT_FILENAME)
        _assert_not_same_file(src, output_dir / MANIFEST_FILENAME)
    if output_dir.resolve() in {Path(path).resolve().parent for path in originals}:
        raise ValueError("Grok-only correction merge output directory must be separate from original files")
    if "inbox" in output_dir.resolve().parts:
        raise ValueError("Grok-only correction merge must not write into the formal inbox")
    if candidate_path.exists() or (output_dir / AUDIT_FILENAME).exists() or (output_dir / MANIFEST_FILENAME).exists():
        raise ValueError("Grok-only correction merge refuses to overwrite an existing candidate")

    inspection = inspect_grok_only_correction_package(
        original_grok=original_grok,
        original_gemini=original_gemini,
        correction_return=grok_correction,
        package_manifest=grok_package_manifest,
        correction_prompt=grok_correction_prompt,
        package_zip=grok_package_zip,
        batch_manifest=batch_manifest,
        grok_queue=grok_queue,
        gemini_queue=gemini_queue,
        formal_prompt=formal_prompt,
        expected_n_rows=expected_n_rows,
        expected_row_keys=expected_row_keys,
        expected_original_grok_sha256=expected_original_grok_sha256,
        expected_original_gemini_sha256=expected_original_gemini_sha256,
        expected_correction_return_sha256=expected_correction_return_sha256,
    )
    if not inspection["ok"]:
        raise ValueError("Grok-only correction package inspection failed: " + "; ".join(inspection["reasons"]))
    if manifest.get("review_protocol") != REVIEW_PROTOCOL_V2:
        raise ValueError("old or unknown review protocol cannot be corrected")

    gemini_queue_by_key = {row["row_key"]: row for _line, row in _load_jsonl_lines(gemini_queue)}
    grok_queue_by_key = {row["row_key"]: row for _line, row in _load_jsonl_lines(grok_queue)}
    gemini_rows = [row for _line, row in _load_jsonl_lines(original_gemini)]
    original_loaded = _load_jsonl_lines(original_grok)
    correction_loaded = _load_jsonl_lines(grok_correction)
    original_rows = [row for _line, row in original_loaded]
    original_lines = [line for line, _row in original_loaded]
    correction_rows = [row for _line, row in correction_loaded]
    correction_lines = [line for line, _row in correction_loaded]
    package = json.loads(Path(grok_package_manifest).read_text(encoding="utf-8"))
    allowed_keys = list(package["row_keys"])
    if expected_row_keys is not None and allowed_keys != list(expected_row_keys):
        raise ValueError("Grok correction package row_key lock mismatch")

    gemini_expected = {row["row_key"] for _line, row in _load_jsonl_lines(gemini_queue)}
    _index_submission(gemini_rows, gemini_expected, "gemini_web", manifest, gemini_queue_by_key)

    merged_rows, merged_lines = merge_grok_only_rows(
        original_rows,
        correction_rows,
        allowed_keys,
        manifest,
        grok_queue_by_key,
        original_lines=original_lines,
        correction_lines=correction_lines,
    )
    grok_expected = {row["row_key"] for row in original_rows}
    _index_submission(merged_rows, grok_expected, GROK_REVIEWER, manifest, grok_queue_by_key)

    output_dir.mkdir(parents=True, exist_ok=True)
    merged_sha = _write_jsonl_lines(candidate_path, merged_lines)
    original_by_key = {row["row_key"]: row for row in original_rows}
    revised_keys = list(allowed_keys)
    retained_keys = [row["row_key"] for row in original_rows if row["row_key"] not in set(revised_keys)]
    replaced = []
    for key in revised_keys:
        original_row = original_by_key[key]
        revised_row = next(row for row in merged_rows if row["row_key"] == key)
        replaced.append(
            {
                "row_key": key,
                "changed_fields": {
                    "support_paths": {
                        "original": original_row.get("support_paths"),
                        "revised": revised_row.get("support_paths"),
                    }
                },
                "original_decision": original_row.get("decision"),
                "revised_decision": revised_row.get("decision"),
                "original_reason": original_row.get("reason"),
                "revised_reason": revised_row.get("reason"),
                "original_scope": original_row.get("scope"),
                "revised_scope": revised_row.get("scope"),
                "original_dependency": original_row.get("dependency"),
                "revised_dependency": revised_row.get("dependency"),
                "submitted_at": revised_row.get("submitted_at"),
                "round": revised_row.get("round"),
            }
        )
    submitted_at_values = [row.get("submitted_at") for row in merged_rows]
    merged_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    audit = {
        "review_protocol": REVIEW_PROTOCOL_V2,
        "mechanism_version": MECHANISM_VERSION,
        "batch_id": manifest.get("batch_id"),
        "reviewer": GROK_REVIEWER,
        "gemini_correction_applied": False,
        "correction_applied": True,
        "round_retained": GROK_ROUND,
        "round_retained_note": "All merged Grok rows keep original round=1.",
        "submitted_at_policy": "preserve_original_values",
        "submitted_at_placeholder_retained": all(
            original_row.get("submitted_at") == merged_row.get("submitted_at")
            for original_row, merged_row in zip(original_rows, merged_rows)
        ),
        "submitted_at_values": submitted_at_values,
        "formal_prompt_sha256": sha_file(formal_prompt),
        "correction_prompt_sha256": sha_file(grok_correction_prompt),
        "original_queue_sha256": sha_file(grok_queue),
        "original_submission_sha256": {
            "gemini.jsonl": sha_file(original_gemini),
            "grok.jsonl": sha_file(original_grok),
        },
        "correction_return_sha256": sha_file(grok_correction),
        "correction_package_sha256": sha_file(grok_package_zip),
        "merged_candidate_sha256": merged_sha,
        "n_original_rows": len(original_rows),
        "n_correction_rows": len(correction_rows),
        "n_replaced_rows": len(revised_keys),
        "n_retained_rows": len(retained_keys),
        "n_merged_rows": len(merged_rows),
        "revised_row_keys": revised_keys,
        "retained_row_keys": retained_keys,
        "replaced_row_mapping": replaced,
        "merged_at": merged_at,
        "validation": {
            "ok": True,
            "candidate_rows_revalidated": len(merged_rows),
            "gemini_rows_revalidated": len(gemini_rows),
            "duplicate_row_key": 0,
            "missing_row_key": 0,
            "order_changed": 0,
            "unrevised_rows_byte_identical": True,
            "revised_rows_match_correction_return": True,
            "only_support_paths_changed": True,
            "submitted_at_preserved": True,
            "round_preserved": True,
        },
        "source_paths": {
            "original_gemini": str(Path(original_gemini).resolve()),
            "original_grok": str(Path(original_grok).resolve()),
            "correction_return": str(Path(grok_correction).resolve()),
            "batch_manifest": str(Path(batch_manifest).resolve()),
            "formal_prompt": str(Path(formal_prompt).resolve()),
            "correction_prompt": str(Path(grok_correction_prompt).resolve()),
            "package_zip": str(Path(grok_package_zip).resolve()),
            "grok_queue": str(Path(grok_queue).resolve()),
            "gemini_queue": str(Path(gemini_queue).resolve()),
        },
        "signed_by_agent": False,
        "human_signed": False,
        "inbox_written": False,
        "imported": False,
        "note": "Candidate file is a revised Grok submission for later authorized import. It is not an unrevised original model output. Gemini remains the original 156-row submission.",
    }
    write_json(output_dir / AUDIT_FILENAME, audit)
    merge_manifest = {
        "mechanism_version": MECHANISM_VERSION,
        "review_protocol": REVIEW_PROTOCOL_V2,
        "batch_id": manifest.get("batch_id"),
        "inputs": {
            "original_gemini": str(Path(original_gemini).resolve()),
            "original_grok": str(Path(original_grok).resolve()),
            "correction_return": str(Path(grok_correction).resolve()),
            "package_manifest": str(Path(grok_package_manifest).resolve()),
            "correction_prompt": str(Path(grok_correction_prompt).resolve()),
            "package_zip": str(Path(grok_package_zip).resolve()),
            "batch_manifest": str(Path(batch_manifest).resolve()),
            "formal_prompt": str(Path(formal_prompt).resolve()),
            "grok_queue": str(Path(grok_queue).resolve()),
            "gemini_queue": str(Path(gemini_queue).resolve()),
        },
        "input_sha256": {
            "original_gemini": sha_file(original_gemini),
            "original_grok": sha_file(original_grok),
            "correction_return": sha_file(grok_correction),
            "package_manifest": sha_file(grok_package_manifest),
            "correction_prompt": sha_file(grok_correction_prompt),
            "package_zip": sha_file(grok_package_zip),
            "batch_manifest": sha_file(batch_manifest),
            "formal_prompt": sha_file(formal_prompt),
            "grok_queue": sha_file(grok_queue),
            "gemini_queue": sha_file(gemini_queue),
        },
        "output_sha256": {
            candidate_name: merged_sha,
            AUDIT_FILENAME: sha_file(output_dir / AUDIT_FILENAME),
        },
        "code_hash": code_hash(package_root()),
        "python": sys.version,
        "platform": platform.platform(),
        "merged_at": merged_at,
        "round_retained": GROK_ROUND,
        "inbox_written": False,
        "imported": False,
        "gemini_correction_applied": False,
    }
    write_json(output_dir / MANIFEST_FILENAME, merge_manifest)
    verify_grok_only_correction_audit(
        output_dir,
        manifest,
        grok_queue_by_key,
        original_grok=original_grok,
        correction_return=grok_correction,
        original_gemini=original_gemini,
        gemini_queue_by_key=gemini_queue_by_key,
        correction_prompt_sha=sha_file(grok_correction_prompt),
    )
    return audit


def verify_grok_only_correction_audit(
    root: Path,
    manifest: dict,
    grok_queue_by_key: dict[str, dict],
    *,
    original_grok: Path,
    correction_return: Path,
    original_gemini: Path,
    gemini_queue_by_key: dict[str, dict],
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
        raise ValueError("Grok candidate file is missing")
    if not manifest_path.is_file():
        raise ValueError("merge_manifest.json is missing")
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    recorded_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if audit.get("review_protocol") != REVIEW_PROTOCOL_V2:
        raise ValueError("Grok correction audit protocol mismatch")
    if audit.get("mechanism_version") != MECHANISM_VERSION:
        raise ValueError("Grok correction audit mechanism mismatch")
    if audit.get("correction_applied") is not True:
        raise ValueError("Grok correction audit does not record a revision")
    if audit.get("gemini_correction_applied") is not False:
        raise ValueError("Grok-only merge must not record a Gemini correction")
    if audit.get("round_retained") != GROK_ROUND:
        raise ValueError("Grok correction audit must retain round=1")
    if sha_file(original_grok) != audit.get("original_submission_sha256", {}).get("grok.jsonl"):
        raise ValueError("original Grok submission SHA mismatch")
    if sha_file(original_gemini) != audit.get("original_submission_sha256", {}).get("gemini.jsonl"):
        raise ValueError("original Gemini submission SHA mismatch")
    if sha_file(correction_return) != audit.get("correction_return_sha256"):
        raise ValueError("Grok correction return SHA mismatch")
    if sha_file(candidate_path) != audit.get("merged_candidate_sha256"):
        raise ValueError("merged Grok candidate SHA mismatch")
    if recorded_manifest.get("output_sha256", {}).get(candidate_name) != audit.get("merged_candidate_sha256"):
        raise ValueError("merge manifest candidate SHA mismatch")
    if recorded_manifest.get("output_sha256", {}).get(AUDIT_FILENAME) != sha_file(audit_path):
        raise ValueError("merge manifest audit SHA mismatch")
    if audit.get("formal_prompt_sha256") != (manifest.get("prompt_sha256") or {}).get(GROK_REVIEWER):
        raise ValueError("Grok correction audit formal prompt SHA mismatch")
    if correction_prompt_sha and audit.get("correction_prompt_sha256") != correction_prompt_sha:
        raise ValueError("Grok correction audit correction prompt SHA mismatch")
    if audit.get("correction_prompt_sha256") == audit.get("formal_prompt_sha256"):
        raise ValueError("correction prompt SHA must not be recorded as the formal prompt SHA")
    if audit.get("original_queue_sha256") != (manifest.get("reviewer_queue_sha256") or {}).get(GROK_REVIEWER):
        raise ValueError("Grok correction audit queue SHA mismatch")
    if audit.get("inbox_written") is not False or audit.get("imported") is not False:
        raise ValueError("Grok-only candidate merge must remain unimported")

    original_loaded = _load_jsonl_lines(original_grok)
    correction_loaded = _load_jsonl_lines(correction_return)
    candidate_loaded = _load_jsonl_lines(candidate_path)
    gemini_rows = [row for _line, row in _load_jsonl_lines(original_gemini)]
    original_rows = [row for _line, row in original_loaded]
    original_lines = [line for line, _row in original_loaded]
    correction_rows = [row for _line, row in correction_loaded]
    correction_lines = [line for line, _row in correction_loaded]
    candidate_rows = [row for _line, row in candidate_loaded]
    candidate_lines = [line for line, _row in candidate_loaded]
    revised_keys = list(audit.get("revised_row_keys") or [])
    retained_keys = list(audit.get("retained_row_keys") or [])
    if len(revised_keys) != len(set(revised_keys)):
        raise ValueError("Grok correction audit has duplicate revised row_key")
    if len(retained_keys) != len(set(retained_keys)):
        raise ValueError("Grok correction audit has duplicate retained row_key")
    if set(revised_keys) & set(retained_keys):
        raise ValueError("Grok revised and retained row_key sets overlap")
    expected_keys = {row["row_key"] for row in original_rows}
    if set(revised_keys) | set(retained_keys) != expected_keys:
        raise ValueError("Grok revised and retained row_key sets are incomplete")
    if audit.get("n_replaced_rows") != len(revised_keys) or audit.get("n_correction_rows") != len(correction_rows):
        raise ValueError("Grok correction audit revised row count mismatch")
    if audit.get("n_retained_rows") != len(retained_keys):
        raise ValueError("Grok correction audit retained row count mismatch")
    if audit.get("n_merged_rows") != len(candidate_rows) or audit.get("n_original_rows") != len(original_rows):
        raise ValueError("Grok correction audit merged row count mismatch")
    if [row["row_key"] for row in correction_rows] != revised_keys:
        raise ValueError("Grok correction return row_key order mismatch")
    merged_rows, merged_lines = merge_grok_only_rows(
        original_rows,
        correction_rows,
        revised_keys,
        manifest,
        grok_queue_by_key,
        original_lines=original_lines,
        correction_lines=correction_lines,
    )
    if candidate_rows != merged_rows or candidate_lines != merged_lines:
        raise ValueError("merged Grok candidate does not match original plus correction")
    if [row["row_key"] for row in candidate_rows] != [row["row_key"] for row in original_rows]:
        raise ValueError("merged submission changed original row order")
    retained = set(retained_keys)
    original_by_key = {row["row_key"]: row for row in original_rows}
    original_line_by_key = {row["row_key"]: line for line, row in original_loaded}
    correction_by_key = {row["row_key"]: row for row in correction_rows}
    for line, row in candidate_loaded:
        key = row["row_key"]
        if row.get("round") != GROK_ROUND:
            raise ValueError("Grok merged row must retain round=1")
        if row.get("submitted_at") != original_by_key[key].get("submitted_at"):
            raise ValueError("Grok merged row must keep the original submitted_at value")
        if key in retained:
            if row != original_by_key[key] or line != original_line_by_key[key]:
                raise ValueError("unrevised Grok row is not byte-identical to the original submission")
        else:
            if row != correction_by_key[key]:
                raise ValueError("revised Grok row does not match the correction return")
            if not _non_span_fields_equal(original_by_key[key], row):
                raise ValueError("Grok-only correction may change only support_paths")
    _index_submission(candidate_rows, expected_keys, GROK_REVIEWER, manifest, grok_queue_by_key)
    _index_submission(
        gemini_rows,
        set(gemini_queue_by_key),
        "gemini_web",
        manifest,
        gemini_queue_by_key,
    )
    if audit.get("merged_candidate_sha256") == audit.get("original_submission_sha256", {}).get("grok.jsonl"):
        raise ValueError("merged submission must not be recorded as the unrevised original")
    return audit


def grok_only_correction_dir(inbox: Path) -> Path:
    return Path(inbox) / INBOX_CORRECTION_DIRNAME


def grok_only_correction_present(inbox: Path) -> bool:
    return grok_only_correction_dir(inbox).exists()


def dual_correction_present(inbox: Path) -> bool:
    inbox = Path(inbox)
    return (inbox / "correction_audit.json").is_file() or (inbox / "corrections").exists()


def _zip_member_sha(zip_path: Path, member: str) -> str:
    with zipfile.ZipFile(zip_path) as archive:
        try:
            payload = archive.read(member)
        except KeyError as exc:
            raise ValueError(f"Grok correction package is missing {member}") from exc
    return sha_bytes(payload)


def _require_grok_only_correction_materials(inbox: Path) -> dict[str, Path]:
    inbox = Path(inbox)
    root = grok_only_correction_dir(inbox)
    paths = {
        "audit": root / AUDIT_FILENAME,
        "manifest": root / MANIFEST_FILENAME,
        "original": root / INBOX_ORIGINAL_FILENAME,
        "correction_return": root / INBOX_CORRECTION_RETURN_FILENAME,
        "package_zip": root / INBOX_PACKAGE_ZIP_FILENAME,
    }
    missing = [name for name, path in paths.items() if not path.is_file()]
    if missing:
        raise ValueError("Grok-only correction audit materials are missing: " + ",".join(missing))
    return paths


def verify_inbox_grok_only_correction_materials(inbox: Path, manifest: dict) -> dict:
    """Verify staged Grok-only correction copies without requiring chatgpt.jsonl."""
    if dual_correction_present(inbox):
        raise ValueError("Grok-only correction must not be combined with Gemini/Grok dual correction")
    paths = _require_grok_only_correction_materials(inbox)
    audit = json.loads(paths["audit"].read_text(encoding="utf-8"))
    recorded_manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    if sha_file(paths["original"]) != audit.get("original_submission_sha256", {}).get("grok.jsonl"):
        raise ValueError("original Grok submission SHA mismatch")
    if sha_file(paths["correction_return"]) != audit.get("correction_return_sha256"):
        raise ValueError("Grok correction return SHA mismatch")
    if sha_file(paths["package_zip"]) != audit.get("correction_package_sha256"):
        raise ValueError("Grok correction package SHA mismatch")
    prompt_sha = _zip_member_sha(paths["package_zip"], INBOX_CORRECTION_PROMPT_MEMBER)
    if prompt_sha != audit.get("correction_prompt_sha256"):
        raise ValueError("Grok correction audit correction prompt SHA mismatch")
    if audit.get("formal_prompt_sha256") != (manifest.get("prompt_sha256") or {}).get(GROK_REVIEWER):
        raise ValueError("Grok correction audit formal prompt SHA mismatch")
    if audit.get("correction_prompt_sha256") == audit.get("formal_prompt_sha256"):
        raise ValueError("correction prompt SHA must not be recorded as the formal prompt SHA")
    if recorded_manifest.get("output_sha256", {}).get(AUDIT_FILENAME) != sha_file(paths["audit"]):
        raise ValueError("merge manifest audit SHA mismatch")
    if recorded_manifest.get("input_sha256", {}).get("package_zip") != sha_file(paths["package_zip"]):
        raise ValueError("merge manifest package ZIP SHA mismatch")
    if recorded_manifest.get("input_sha256", {}).get("correction_prompt") != prompt_sha:
        raise ValueError("merge manifest correction prompt SHA mismatch")
    return audit


def verify_inbox_grok_only_correction(
    inbox: Path,
    manifest: dict,
    grok_queue_by_key: dict[str, dict],
    gemini_queue_by_key: dict[str, dict],
) -> dict:
    """Re-verify the Grok-only Round 1 chain from inbox copies only."""
    inbox = Path(inbox)
    paths = _require_grok_only_correction_materials(inbox)
    gemini_path = inbox / "gemini.jsonl"
    grok_path = inbox / "grok.jsonl"
    if not gemini_path.is_file():
        raise ValueError("gemini.jsonl is missing")
    if not grok_path.is_file():
        raise ValueError("grok.jsonl is missing")
    materials = verify_inbox_grok_only_correction_materials(inbox, manifest)
    prompt_sha = materials.get("correction_prompt_sha256")
    audit = verify_grok_only_correction_audit(
        grok_only_correction_dir(inbox),
        manifest,
        grok_queue_by_key,
        original_grok=paths["original"],
        correction_return=paths["correction_return"],
        original_gemini=gemini_path,
        gemini_queue_by_key=gemini_queue_by_key,
        correction_prompt_sha=prompt_sha,
        merged_path=grok_path,
    )
    if sha_file(grok_path) != audit.get("merged_candidate_sha256"):
        raise ValueError("inbox grok.jsonl is not the audited merged submission")
    if sha_file(gemini_path) != audit.get("original_submission_sha256", {}).get("gemini.jsonl"):
        raise ValueError("inbox gemini.jsonl is not the original Gemini submission")
    if sha_file(paths["package_zip"]) != audit.get("correction_package_sha256"):
        raise ValueError("Grok correction package SHA mismatch")
    return audit


def inbox_grok_only_correction_extra(
    inbox: Path,
    manifest: dict,
    grok_queue: Path,
    gemini_queue: Path,
) -> dict:
    """Return Grok-only correction receipt fields when staged materials are present."""
    inbox = Path(inbox)
    if not grok_only_correction_present(inbox):
        if dual_correction_present(inbox):
            return {}
        return {}
    if dual_correction_present(inbox):
        raise ValueError("Grok-only correction must not be identified as Gemini/Grok dual correction")
    grok_queue_by_key = {row["row_key"]: row for row in _load_jsonl_dicts(grok_queue)}
    gemini_queue_by_key = {row["row_key"]: row for row in _load_jsonl_dicts(gemini_queue)}
    audit = verify_inbox_grok_only_correction(inbox, manifest, grok_queue_by_key, gemini_queue_by_key)
    root = grok_only_correction_dir(inbox)
    return {
        "grok_only_correction_applied": True,
        "grok_only_original_submission_sha256": dict(audit["original_submission_sha256"]),
        "grok_only_correction_return_sha256": audit["correction_return_sha256"],
        "grok_only_correction_prompt_sha256": audit["correction_prompt_sha256"],
        "grok_only_correction_package_sha256": audit["correction_package_sha256"],
        "grok_only_merged_submission_sha256": audit["merged_candidate_sha256"],
        "grok_only_merge_audit_sha256": sha_file(root / AUDIT_FILENAME),
        "grok_only_merge_manifest_sha256": sha_file(root / MANIFEST_FILENAME),
        "grok_only_revised_row_keys": list(audit["revised_row_keys"]),
        "grok_only_retained_row_keys": list(audit["retained_row_keys"]),
    }


def _load_jsonl_dicts(path: Path) -> list[dict]:
    return [row for _line, row in _load_jsonl_lines(path)]
