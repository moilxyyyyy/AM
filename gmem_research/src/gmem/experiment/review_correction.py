"""Span-correction merge and audit chain for G0 evidence review.

Original submissions, queues, and manifests stay unchanged. Merged files are
written only to a separate output directory. Correction revisions keep
reviewer round=1, but the audit record is independent of the original
submission.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from gmem.experiment.review import (
    DECISIONS,
    DEPENDENCIES,
    REASONS,
    REVIEW_PROTOCOL,
    REVIEWERS,
    SCOPES,
    _load_jsonl,
    _model_version_ok,
    _validate_support_paths,
    sha_file,
)
from gmem.manifests import atomic_write, write_json
from gmem.state.wire import dumps

REQUIRED_FIELDS = (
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
    "round",
    "submitted_at",
)
IDENTITY_CONFIRMATION = {
    "gemini_web": "researcher_confirmed_real_gemini_output",
    "grok_cursor_ask": "researcher_confirmed_real_grok_4_7_output",
}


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


def _require_complete_fields(row: dict) -> None:
    missing = [field for field in REQUIRED_FIELDS if field not in row]
    if missing:
        raise ValueError("correction row is missing fields: " + ",".join(missing))


def validate_correction_row(
    row: dict,
    allowed_keys: set[str],
    reviewer: str,
    manifest: dict,
    queue_by_key: dict[str, dict],
) -> None:
    spec = REVIEWERS[reviewer]
    _require_complete_fields(row)
    key = row.get("row_key")
    if key not in allowed_keys:
        raise ValueError("correction row_key is not in the locked correction set")
    if row.get("decision") not in DECISIONS:
        raise ValueError("decision is not an allowed label")
    if row.get("reason") not in REASONS[row["decision"]]:
        raise ValueError("reason is not allowed for this decision")
    if row.get("reviewer") != reviewer:
        raise ValueError("reviewer ID does not match the required model role")
    if row.get("reviewer_role") != spec["role"]:
        raise ValueError("reviewer_role does not match the required model role")
    if row.get("round") != spec["round"]:
        raise ValueError("round does not match the required model role")
    _model_version_ok(row.get("model_version"), reviewer)
    if row.get("scope") not in SCOPES:
        raise ValueError("scope is not an allowed label")
    if row.get("dependency") not in DEPENDENCIES:
        raise ValueError("dependency is not an allowed label")
    if row.get("prompt_sha256") != (manifest.get("prompt_sha256") or {}).get(reviewer):
        raise ValueError("prompt SHA mismatch")
    if row.get("queue_sha256") != (manifest.get("reviewer_queue_sha256") or {}).get(reviewer):
        raise ValueError("queue SHA mismatch")
    if key not in queue_by_key:
        raise ValueError("correction row_key is not in the original queue")
    if "submitted_at" not in row:
        raise ValueError("correction row is missing submitted_at")
    _validate_support_paths(row, queue_by_key[key])


def _write_jsonl(path: Path, rows: list[dict]) -> str:
    text = "".join(dumps(row) + "\n" for row in rows)
    atomic_write(path, text)
    return sha_file(path)


def _copy_file(src: Path, dst: Path) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return sha_file(dst)


def _assert_not_same_file(src: Path, dst: Path) -> None:
    if src.resolve() == dst.resolve():
        raise ValueError("correction merge must not overwrite original review files")


def merge_reviewer_rows(
    original_rows: list[dict],
    correction_rows: list[dict],
    allowed_keys: list[str],
    reviewer: str,
    manifest: dict,
    queue_by_key: dict[str, dict],
) -> list[dict]:
    original = _index_unique(original_rows, "original submission")
    corrections = _index_unique(correction_rows, "correction submission")
    allowed = list(allowed_keys)
    if len(allowed) != len(set(allowed)):
        raise ValueError("locked correction set has duplicate row_key")
    if set(corrections) != set(allowed):
        missing = sorted(set(allowed) - set(corrections))
        extra = sorted(set(corrections) - set(allowed))
        raise ValueError(f"correction coverage mismatch missing={missing} extra={extra}")
    if [row["row_key"] for row in correction_rows] != allowed:
        raise ValueError("correction rows are not in the locked correction order")
    merged = []
    for row in original_rows:
        key = row["row_key"]
        if key in corrections:
            revised = corrections[key]
            validate_correction_row(revised, set(allowed), reviewer, manifest, queue_by_key)
            if revised.get("submitted_at") != row.get("submitted_at"):
                raise ValueError("correction row must keep the original submitted_at value")
            merged.append(revised)
        else:
            merged.append(row)
    if [row["row_key"] for row in merged] != [row["row_key"] for row in original_rows]:
        raise ValueError("merged submission changed original row order")
    if len(merged) != len(original_rows):
        raise ValueError("merged submission changed original row count")
    for original_row, merged_row in zip(original_rows, merged):
        if original_row["row_key"] not in set(allowed) and merged_row != original_row:
            raise ValueError("unrevised row differs from the original submission")
    return merged


def merge_correction_batch(
    *,
    original_gemini: Path,
    original_grok: Path,
    gemini_correction: Path,
    grok_correction: Path,
    gemini_package_manifest: Path,
    grok_package_manifest: Path,
    gemini_correction_prompt: Path,
    grok_correction_prompt: Path,
    gemini_package_zip: Path,
    grok_package_zip: Path,
    batch_manifest: Path,
    gemini_queue: Path,
    grok_queue: Path,
    output_dir: Path,
) -> dict:
    originals = [original_gemini, original_grok, gemini_queue, grok_queue, batch_manifest]
    output_dir = Path(output_dir)
    for src in originals:
        _assert_not_same_file(src, output_dir / src.name)
    if output_dir.resolve() in {path.resolve().parent for path in originals}:
        raise ValueError("correction merge output directory must be separate from original files")

    manifest = json.loads(Path(batch_manifest).read_text(encoding="utf-8"))
    if manifest.get("review_protocol") != REVIEW_PROTOCOL:
        raise ValueError("old or unknown review protocol cannot be corrected")
    gemini_pkg = json.loads(Path(gemini_package_manifest).read_text(encoding="utf-8"))
    grok_pkg = json.loads(Path(grok_package_manifest).read_text(encoding="utf-8"))
    if gemini_pkg.get("reviewer") != "gemini_web" or grok_pkg.get("reviewer") != "grok_cursor_ask":
        raise ValueError("correction package reviewer mismatch")
    if int(gemini_pkg.get("n_rows") or 0) != len(gemini_pkg.get("row_keys") or []):
        raise ValueError("gemini correction package row count mismatch")
    if int(grok_pkg.get("n_rows") or 0) != len(grok_pkg.get("row_keys") or []):
        raise ValueError("grok correction package row count mismatch")
    if sha_file(gemini_correction_prompt) != gemini_pkg.get("correction_prompt_sha256"):
        raise ValueError("gemini correction prompt SHA mismatch")
    if sha_file(grok_correction_prompt) != grok_pkg.get("correction_prompt_sha256"):
        raise ValueError("grok correction prompt SHA mismatch")
    if sha_file(original_gemini) != gemini_pkg.get("original_complete_submission_sha256"):
        raise ValueError("original gemini submission SHA mismatch")
    if sha_file(original_grok) != grok_pkg.get("original_complete_submission_sha256"):
        raise ValueError("original grok submission SHA mismatch")
    if sha_file(gemini_queue) != manifest["reviewer_queue_sha256"]["gemini_web"]:
        raise ValueError("gemini queue SHA mismatch")
    if sha_file(grok_queue) != manifest["reviewer_queue_sha256"]["grok_cursor_ask"]:
        raise ValueError("grok queue SHA mismatch")

    gemini_queue_by_key = {row["row_key"]: row for row in _load_jsonl(gemini_queue)}
    grok_queue_by_key = {row["row_key"]: row for row in _load_jsonl(grok_queue)}
    gemini_original_rows = _load_jsonl(original_gemini)
    grok_original_rows = _load_jsonl(original_grok)
    gemini_merged = merge_reviewer_rows(
        gemini_original_rows,
        _load_jsonl(gemini_correction),
        list(gemini_pkg["row_keys"]),
        "gemini_web",
        manifest,
        gemini_queue_by_key,
    )
    grok_merged = merge_reviewer_rows(
        grok_original_rows,
        _load_jsonl(grok_correction),
        list(grok_pkg["row_keys"]),
        "grok_cursor_ask",
        manifest,
        grok_queue_by_key,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    originals_dir = output_dir / "originals"
    corrections_dir = output_dir / "corrections"
    copied = {
        "originals/gemini.jsonl": _copy_file(original_gemini, originals_dir / "gemini.jsonl"),
        "originals/grok.jsonl": _copy_file(original_grok, originals_dir / "grok.jsonl"),
        "corrections/gemini_correction.jsonl": _copy_file(gemini_correction, corrections_dir / "gemini_correction.jsonl"),
        "corrections/grok_correction.jsonl": _copy_file(grok_correction, corrections_dir / "grok_correction.jsonl"),
    }
    merged_sha = {
        "gemini.jsonl": _write_jsonl(output_dir / "gemini.jsonl", gemini_merged),
        "grok.jsonl": _write_jsonl(output_dir / "grok.jsonl", grok_merged),
    }
    audit = {
        "review_protocol": REVIEW_PROTOCOL,
        "batch_id": manifest.get("batch_id"),
        "correction_applied": True,
        "round_retained": 1,
        "model_identity_confirmation": dict(IDENTITY_CONFIRMATION),
        "submitted_at_policy": "preserve_original_values",
        "original_prompt_sha256": dict(manifest.get("prompt_sha256") or {}),
        "original_queue_sha256": dict(manifest.get("reviewer_queue_sha256") or {}),
        "original_submission_sha256": {
            "gemini.jsonl": sha_file(original_gemini),
            "grok.jsonl": sha_file(original_grok),
        },
        "correction_prompt_sha256": {
            "gemini_web": sha_file(gemini_correction_prompt),
            "grok_cursor_ask": sha_file(grok_correction_prompt),
        },
        "correction_package_sha256": {
            "gemini_correction.zip": sha_file(gemini_package_zip),
            "grok_correction.zip": sha_file(grok_package_zip),
        },
        "correction_return_sha256": {
            "gemini_correction.jsonl": sha_file(gemini_correction),
            "grok_correction.jsonl": sha_file(grok_correction),
        },
        "merged_submission_sha256": merged_sha,
        "revised_row_keys": {
            "gemini_web": list(gemini_pkg["row_keys"]),
            "grok_cursor_ask": list(grok_pkg["row_keys"]),
        },
        "copied_sha256": copied,
        "signed_by_agent": False,
        "human_signed": False,
        "note": "Merged files are revised submissions. They are not unrevised original model outputs.",
    }
    write_json(output_dir / "correction_audit.json", audit)
    verify_correction_audit(output_dir, manifest, gemini_queue_by_key, grok_queue_by_key)
    return audit


def verify_correction_audit(
    root: Path,
    manifest: dict,
    gemini_queue_by_key: dict[str, dict] | None = None,
    grok_queue_by_key: dict[str, dict] | None = None,
) -> dict:
    root = Path(root)
    audit_path = root / "correction_audit.json"
    if not audit_path.is_file():
        raise ValueError("correction_audit.json is missing")
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    if audit.get("review_protocol") != REVIEW_PROTOCOL:
        raise ValueError("correction audit protocol mismatch")
    if audit.get("correction_applied") is not True:
        raise ValueError("correction audit does not record a revision")
    if audit.get("round_retained") != 1:
        raise ValueError("correction audit must retain round=1")
    required_files = {
        "originals/gemini.jsonl": root / "originals" / "gemini.jsonl",
        "originals/grok.jsonl": root / "originals" / "grok.jsonl",
        "corrections/gemini_correction.jsonl": root / "corrections" / "gemini_correction.jsonl",
        "corrections/grok_correction.jsonl": root / "corrections" / "grok_correction.jsonl",
        "gemini.jsonl": root / "gemini.jsonl",
        "grok.jsonl": root / "grok.jsonl",
    }
    for label, path in required_files.items():
        if not path.is_file():
            raise ValueError(f"correction audit file missing: {label}")
    if sha_file(required_files["originals/gemini.jsonl"]) != audit["original_submission_sha256"]["gemini.jsonl"]:
        raise ValueError("original gemini submission SHA mismatch")
    if sha_file(required_files["originals/grok.jsonl"]) != audit["original_submission_sha256"]["grok.jsonl"]:
        raise ValueError("original grok submission SHA mismatch")
    if sha_file(required_files["corrections/gemini_correction.jsonl"]) != audit["correction_return_sha256"]["gemini_correction.jsonl"]:
        raise ValueError("gemini correction return SHA mismatch")
    if sha_file(required_files["corrections/grok_correction.jsonl"]) != audit["correction_return_sha256"]["grok_correction.jsonl"]:
        raise ValueError("grok correction return SHA mismatch")
    if sha_file(required_files["gemini.jsonl"]) != audit["merged_submission_sha256"]["gemini.jsonl"]:
        raise ValueError("merged gemini submission SHA mismatch")
    if sha_file(required_files["grok.jsonl"]) != audit["merged_submission_sha256"]["grok.jsonl"]:
        raise ValueError("merged grok submission SHA mismatch")
    if audit.get("original_prompt_sha256") != (manifest.get("prompt_sha256") or {}):
        raise ValueError("correction audit original prompt SHA mismatch")
    if audit.get("original_queue_sha256") != (manifest.get("reviewer_queue_sha256") or {}):
        raise ValueError("correction audit original queue SHA mismatch")

    if not gemini_queue_by_key or not grok_queue_by_key:
        raise ValueError("correction audit verification requires the original reviewer queues")
    gemini_merged = merge_reviewer_rows(
        _load_jsonl(required_files["originals/gemini.jsonl"]),
        _load_jsonl(required_files["corrections/gemini_correction.jsonl"]),
        list(audit["revised_row_keys"]["gemini_web"]),
        "gemini_web",
        manifest,
        gemini_queue_by_key,
    )
    grok_merged = merge_reviewer_rows(
        _load_jsonl(required_files["originals/grok.jsonl"]),
        _load_jsonl(required_files["corrections/grok_correction.jsonl"]),
        list(audit["revised_row_keys"]["grok_cursor_ask"]),
        "grok_cursor_ask",
        manifest,
        grok_queue_by_key,
    )
    if gemini_merged != _load_jsonl(required_files["gemini.jsonl"]):
        raise ValueError("merged gemini rows do not match original plus correction")
    if grok_merged != _load_jsonl(required_files["grok.jsonl"]):
        raise ValueError("merged grok rows do not match original plus correction")
    if audit.get("merged_submission_sha256") == audit.get("original_submission_sha256"):
        raise ValueError("merged submission must not be recorded as the unrevised original")
    return audit


def inbox_correction_extra(inbox: Path, manifest: dict, gemini_queue: Path, grok_queue: Path) -> dict:
    inbox = Path(inbox)
    audit_path = inbox / "correction_audit.json"
    corrections_dir = inbox / "corrections"
    if not audit_path.is_file() and not corrections_dir.exists():
        return {}
    if not audit_path.is_file():
        raise ValueError("corrected inbox is missing correction_audit.json")
    gemini_queue_by_key = {row["row_key"]: row for row in _load_jsonl(gemini_queue)}
    grok_queue_by_key = {row["row_key"]: row for row in _load_jsonl(grok_queue)}
    audit = verify_correction_audit(inbox, manifest, gemini_queue_by_key, grok_queue_by_key)
    if sha_file(inbox / "gemini.jsonl") != audit["merged_submission_sha256"]["gemini.jsonl"]:
        raise ValueError("inbox gemini.jsonl is not the audited merged submission")
    if (inbox / "grok.jsonl").is_file() and sha_file(inbox / "grok.jsonl") != audit["merged_submission_sha256"]["grok.jsonl"]:
        raise ValueError("inbox grok.jsonl is not the audited merged submission")
    return {
        "correction_applied": True,
        "correction_audit": audit,
        "original_submission_sha256": audit["original_submission_sha256"],
        "correction_return_sha256": audit["correction_return_sha256"],
        "correction_prompt_sha256": audit["correction_prompt_sha256"],
        "correction_package_sha256": audit["correction_package_sha256"],
        "merged_submission_sha256": audit["merged_submission_sha256"],
        "revised_row_keys": audit["revised_row_keys"],
    }


def inspect_correction_packages(
    *,
    original_gemini: Path,
    original_grok: Path,
    gemini_package_manifest: Path,
    grok_package_manifest: Path,
    gemini_correction_prompt: Path,
    grok_correction_prompt: Path,
    gemini_package_zip: Path,
    grok_package_zip: Path,
    batch_manifest: Path,
    gemini_queue: Path,
    grok_queue: Path,
) -> dict:
    """Read-only check that correction packages still match originals and locked keys."""
    manifest = json.loads(Path(batch_manifest).read_text(encoding="utf-8"))
    gemini_pkg = json.loads(Path(gemini_package_manifest).read_text(encoding="utf-8"))
    grok_pkg = json.loads(Path(grok_package_manifest).read_text(encoding="utf-8"))
    report = {
        "ok": True,
        "reasons": [],
        "gemini_n_rows": gemini_pkg.get("n_rows"),
        "grok_n_rows": grok_pkg.get("n_rows"),
        "gemini_row_keys": list(gemini_pkg.get("row_keys") or []),
        "grok_row_keys": list(grok_pkg.get("row_keys") or []),
        "original_submission_sha256": {
            "gemini.jsonl": sha_file(original_gemini),
            "grok.jsonl": sha_file(original_grok),
        },
        "correction_prompt_sha256": {
            "gemini_web": sha_file(gemini_correction_prompt),
            "grok_cursor_ask": sha_file(grok_correction_prompt),
        },
        "correction_package_sha256": {
            "gemini_correction.zip": sha_file(gemini_package_zip),
            "grok_correction.zip": sha_file(grok_package_zip),
        },
        "original_prompt_sha256": dict(manifest.get("prompt_sha256") or {}),
        "original_queue_sha256": dict(manifest.get("reviewer_queue_sha256") or {}),
        "returns_present": False,
    }
    checks = [
        (sha_file(original_gemini) == gemini_pkg.get("original_complete_submission_sha256"), "gemini original submission SHA mismatch"),
        (sha_file(original_grok) == grok_pkg.get("original_complete_submission_sha256"), "grok original submission SHA mismatch"),
        (sha_file(gemini_correction_prompt) == gemini_pkg.get("correction_prompt_sha256"), "gemini correction prompt SHA mismatch"),
        (sha_file(grok_correction_prompt) == grok_pkg.get("correction_prompt_sha256"), "grok correction prompt SHA mismatch"),
        (sha_file(gemini_queue) == manifest["reviewer_queue_sha256"]["gemini_web"], "gemini queue SHA mismatch"),
        (sha_file(grok_queue) == manifest["reviewer_queue_sha256"]["grok_cursor_ask"], "grok queue SHA mismatch"),
        (sha_file(batch_manifest) == gemini_pkg.get("manifest_sha256") == grok_pkg.get("manifest_sha256"), "batch manifest SHA mismatch"),
        (gemini_pkg.get("n_rows") == 1 and len(gemini_pkg.get("row_keys") or []) == 1, "gemini correction package must lock exactly 1 row"),
        (grok_pkg.get("n_rows") == 8 and len(grok_pkg.get("row_keys") or []) == 8, "grok correction package must lock exactly 8 rows"),
        (gemini_pkg.get("import_round_must_remain") == 1 and grok_pkg.get("import_round_must_remain") == 1, "correction packages must retain round=1"),
        (
            gemini_pkg.get("import_prompt_sha256_must_remain") == manifest["prompt_sha256"]["gemini_web"],
            "gemini package original prompt SHA mismatch",
        ),
        (
            grok_pkg.get("import_prompt_sha256_must_remain") == manifest["prompt_sha256"]["grok_cursor_ask"],
            "grok package original prompt SHA mismatch",
        ),
    ]
    for ok, reason in checks:
        if not ok:
            report["ok"] = False
            report["reasons"].append(reason)
    return report
