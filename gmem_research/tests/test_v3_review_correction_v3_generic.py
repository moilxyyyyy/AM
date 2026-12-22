import json
from pathlib import Path

import pytest

from gmem.experiment.review import sha_file
from gmem.experiment.review_correction_v3_generic import (
    POLICY_SHA,
    build_round1_correction_package,
    diagnose_submission,
    merge_round1_correction_rows,
    validate_round1_correction_return,
    write_merge_candidate,
)

PROMPT_SHA = "a" * 64
QUEUE_SHA = "b" * 64


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8")


def _queue_row(key: str, text: str = "I like tea") -> dict:
    visible = f"N:000000 user: {text}"
    return {
        "row_key": key,
        "task": "T2",
        "view": "N",
        "action_id": "ADD:0",
        "item": ["tea", "Food", None],
        "visible_text": visible,
        "visible_hash": f"h-{key}",
        "round": 1,
    }


def _decision(key: str, submitted_at: str, end: int = 10) -> dict:
    return {
        "row_key": key,
        "decision": "YES",
        "reason": "direct",
        "support_paths": [[{"ref": "N:000000", "begin": 0, "end": end}]],
        "scope": "personal",
        "dependency": "unknown",
        "reviewer": "gemini_web",
        "reviewer_role": "secondary",
        "model_version": "Gemini",
        "prompt_sha256": PROMPT_SHA,
        "queue_sha256": QUEUE_SHA,
        "round": 1,
        "submitted_at": submitted_at,
    }


def _manifest() -> dict:
    return {
        "batch_id": "fit-pilot-60-N",
        "view": "N",
        "review_protocol": "gmem-ai-grok-gemini-chatgpt-v3",
        "prompt_sha256": {"gemini_web": PROMPT_SHA, "grok_cursor_ask": PROMPT_SHA},
        "reviewer_queue_sha256": {"gemini_web": QUEUE_SHA, "grok_cursor_ask": QUEUE_SHA},
    }


def test_diagnose_submission_flags_out_of_range_spans():
    queue = [_queue_row("k1"), _queue_row("k2")]
    rows = [_decision("k1", "t1", end=10), _decision("k2", "t2", end=99)]
    report = diagnose_submission(rows, queue, _manifest(), "gemini_web")
    assert report["ok"] is False
    assert report["failed_lines"] == [2]
    assert report["overflow_lines"] == [2]
    assert report["n_overflow_atoms"] == 1
    assert report["batch_error"] == "dialogue begin/end is out of range"


def test_package_reads_manifest_shas_and_keeps_original_bytes(tmp_path):
    original = tmp_path / "original.jsonl"
    queue = tmp_path / "gemini_queue.jsonl"
    manifest_path = tmp_path / "manifest.json"
    prompt = tmp_path / "gemini_secondary.md"
    policy = Path(__file__).resolve().parents[1] / "review_prompts" / "submitted_at_raw_policy.md"
    rows = [_decision("k1", "keep-me", end=10), _decision("k2", None, end=99)]
    _write_jsonl(original, rows)
    _write_jsonl(queue, [_queue_row("k1"), _queue_row("k2")])
    prompt.write_text("prompt\n", encoding="utf-8")
    manifest = _manifest()
    manifest["prompt_sha256"]["gemini_web"] = sha_file(prompt)
    manifest["reviewer_queue_sha256"]["gemini_web"] = sha_file(queue)
    for row in rows:
        row["prompt_sha256"] = manifest["prompt_sha256"]["gemini_web"]
        row["queue_sha256"] = manifest["reviewer_queue_sha256"]["gemini_web"]
    _write_jsonl(original, rows)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    before = original.read_bytes()
    package = build_round1_correction_package(
        original_submission=original,
        queue_path=queue,
        batch_manifest=manifest_path,
        original_prompt=prompt,
        policy_path=policy,
        output_dir=tmp_path / "gemini_secondary",
        reviewer="gemini_web",
        expected_original_sha=sha_file(original),
    )
    assert original.read_bytes() == before
    assert package["n_rows"] == 1
    assert package["row_keys"] == ["k2"]
    assert package["import_prompt_sha256_must_remain"] == sha_file(prompt)
    assert package["import_queue_sha256_must_remain"] == sha_file(queue)
    assert package["submitted_at_policy_sha256"] == POLICY_SHA
    assert "inner-dev-N" not in json.dumps(package)
    flagged = json.loads((tmp_path / "gemini_secondary" / "original_submission.jsonl").read_text().splitlines()[0])
    assert flagged["submitted_at"] is None
    zip_members = package["zip_members"]
    assert "submitted_at_raw_policy.md" in zip_members
    assert "gemini_secondary_correction.md" in zip_members


def test_correction_return_must_keep_locked_fields_and_order(tmp_path):
    original = _decision("k1", "raw-time", end=10)
    revised = dict(original)
    revised["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 8}]]
    queue = {"k1": _queue_row("k1")}
    validate_round1_correction_return([revised], ["k1"], {"k1": original}, queue, _manifest(), "gemini_web")
    bad = dict(revised)
    bad["submitted_at"] = "rewritten"
    with pytest.raises(ValueError, match="submitted_at"):
        validate_round1_correction_return([bad], ["k1"], {"k1": original}, queue, _manifest(), "gemini_web")
    with pytest.raises(ValueError, match="order"):
        validate_round1_correction_return([revised], ["other"], {"k1": original}, queue, _manifest(), "gemini_web")


def test_merge_keeps_unrevised_bytes_and_records_decision_change():
    original_rows = [_decision("k1", "t1", end=10), _decision("k2", "t2", end=99)]
    original_lines = [json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in original_rows]
    revised = dict(original_rows[1])
    revised["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 8}]]
    revised["decision"] = "UNCLEAR"
    revised["reason"] = "insufficient_context"
    queue = {"k1": _queue_row("k1"), "k2": _queue_row("k2")}
    merged_rows, merged_lines, diffs = merge_round1_correction_rows(
        original_rows,
        [revised],
        ["k2"],
        queue,
        _manifest(),
        "gemini_web",
        original_lines=original_lines,
        correction_lines=[json.dumps(revised, ensure_ascii=False, separators=(",", ":"))],
    )
    assert merged_lines[0] == original_lines[0]
    assert merged_rows[1]["decision"] == "UNCLEAR"
    assert diffs[0]["decision_changed"] is True
    assert diffs[0]["submitted_at"] == "t2"


def test_merge_rejects_out_of_range_correction():
    original_rows = [_decision("k1", "t1", end=99)]
    revised = dict(original_rows[0])
    queue = {"k1": _queue_row("k1")}
    with pytest.raises(ValueError, match="out of range"):
        merge_round1_correction_rows(original_rows, [revised], ["k1"], queue, _manifest(), "gemini_web")


def test_write_merge_candidate_does_not_touch_original(tmp_path):
    original = tmp_path / "original.jsonl"
    correction = tmp_path / "correction.jsonl"
    queue = tmp_path / "queue.jsonl"
    manifest_path = tmp_path / "manifest.json"
    original_rows = [_decision("k1", "t1", end=10), _decision("k2", "t2", end=99)]
    revised = dict(original_rows[1])
    revised["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 8}]]
    _write_jsonl(original, original_rows)
    _write_jsonl(correction, [revised])
    _write_jsonl(queue, [_queue_row("k1"), _queue_row("k2")])
    manifest_path.write_text(json.dumps(_manifest()), encoding="utf-8")
    before = original.read_bytes()
    audit = write_merge_candidate(
        original_submission=original,
        correction_return=correction,
        allowed_keys=["k2"],
        queue_path=queue,
        batch_manifest=manifest_path,
        output_dir=tmp_path / "candidate",
        reviewer="gemini_web",
    )
    assert original.read_bytes() == before
    assert audit["inbox_written"] is False
    assert (tmp_path / "candidate" / "gemini_web_fit-pilot-60-N_round1_candidate.jsonl").is_file()
