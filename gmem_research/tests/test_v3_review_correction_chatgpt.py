import json
import zipfile
from pathlib import Path

import pytest

from gmem.experiment.review import sha_file
from gmem.experiment.review_correction_chatgpt import (
    CANDIDATE_FILENAME,
    candidate_filename,
    inspect_chatgpt_correction_packages,
    merge_chatgpt_round2_batch,
    merge_chatgpt_round2_rows,
    validate_chatgpt_correction_batch,
    validate_chatgpt_correction_row,
    verify_chatgpt_correction_audit,
)

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "private_reviews" / "v3_pilot42_reaudit_grok01"
CHATGPT_CORR = PRIVATE / "corrections" / "inner-dev-H" / "chatgpt"
FORMAL_PROMPT_SHA = "cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992"
PACKET_SHA = "94447f9a9c16bdab491a5f308f5f08f6bd3c9ac189875969601e6d77e02bc102"
QUEUE_SHA = "1be5e9a454ac7bba89472f15a55717ca4799537452096c086bd95e56661a1fdc"


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8")


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _visible() -> str:
    return 'O:000000 ["tea","Food",null]\nN:000000 user: I like tea'


def _packet_row(key: str) -> dict:
    return {
        "row_key": key,
        "task": "T2",
        "view": "H",
        "action_id": "ADD:0",
        "item": ["tea", "Food", None],
        "visible_text": _visible(),
        "visible_hash": f"h-{key}",
        "candidate_A": {"decision": "YES"},
        "candidate_B": {"decision": "YES"},
    }


def _chatgpt_row(key: str, submitted_at: str, end: int = 1) -> dict:
    return {
        "row_key": key,
        "decision": "YES",
        "reason": "direct",
        "support_paths": [[{"ref": "N:000000", "begin": 0, "end": end}]],
        "scope": "personal",
        "dependency": "unknown",
        "reviewer": "chatgpt_web",
        "reviewer_role": "adjudicator",
        "model_version": "GPT-6",
        "prompt_sha256": FORMAL_PROMPT_SHA,
        "queue_sha256": QUEUE_SHA,
        "packet_sha256": PACKET_SHA,
        "round": 2,
        "submitted_at": submitted_at,
        "adjudication_note": "Independently rechecked the visible evidence and A/B paths.",
    }


def _fixture(tmp_path: Path, n_original: int = 3, n_correction: int = 1) -> dict:
    keys = [f"k{i}" for i in range(n_original)]
    packet_rows = [_packet_row(key) for key in keys]
    original_rows = [_chatgpt_row(key, f"2026-12-22T02:4{i}:00Z") for i, key in enumerate(keys)]
    correction_keys = keys[:n_correction]
    correction_rows = [_chatgpt_row(key, original_rows[i]["submitted_at"], end=2) for i, key in enumerate(correction_keys)]
    packet = tmp_path / "chatgpt_packet.jsonl"
    original = tmp_path / "original.jsonl"
    correction = tmp_path / "chatgpt_correction.jsonl"
    _write_jsonl(packet, packet_rows)
    _write_jsonl(original, original_rows)
    _write_jsonl(correction, correction_rows)
    packet_sha = sha_file(packet)
    for row in original_rows + correction_rows:
        row["packet_sha256"] = packet_sha
    _write_jsonl(original, original_rows)
    _write_jsonl(correction, correction_rows)
    manifest = {
        "review_protocol": "gmem-ai-gemini-grok-chatgpt-v2",
        "batch_id": "inner-dev-H",
        "prompt_sha256": {"chatgpt_web": FORMAL_PROMPT_SHA},
        "reviewer_queue_sha256": {"chatgpt_web": QUEUE_SHA},
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    formal_prompt = tmp_path / "chatgpt_adjudication.md"
    formal_prompt.write_text("formal prompt\n", encoding="utf-8")
    # Tests pin the formal SHA expected by rows; rewrite rows if the dummy prompt hash differs.
    formal_sha = sha_file(formal_prompt)
    for row in original_rows + correction_rows:
        row["prompt_sha256"] = formal_sha
    _write_jsonl(original, original_rows)
    _write_jsonl(correction, correction_rows)
    manifest["prompt_sha256"]["chatgpt_web"] = formal_sha
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    correction_prompt = tmp_path / "chatgpt_correction.md"
    correction_prompt.write_text("correction prompt\n", encoding="utf-8")
    correction_queue = tmp_path / "correction_queue.jsonl"
    original_subset = tmp_path / "original_submission.jsonl"
    _write_jsonl(correction_queue, [{"row_key": key} for key in correction_keys])
    _write_jsonl(original_subset, original_rows[:n_correction])
    packet_meta = tmp_path / "chatgpt_packet_meta.json"
    packet_meta.write_text(json.dumps({"chatgpt_packet_sha256": packet_sha, "n_rows": n_original}), encoding="utf-8")
    zip_path = tmp_path / "chatgpt_correction.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.write(correction_prompt, correction_prompt.name)
    package = {
        "reviewer": "chatgpt_web",
        "reviewer_role": "adjudicator",
        "n_rows": n_correction,
        "row_keys": correction_keys,
        "correction_prompt_sha256": sha_file(correction_prompt),
        "original_prompt_sha256": formal_sha,
        "original_complete_submission_sha256": sha_file(original),
        "original_packet_sha256": packet_sha,
        "manifest_sha256": sha_file(manifest_path),
        "correction_queue_sha256": sha_file(correction_queue),
        "original_subset_sha256": sha_file(original_subset),
        "import_round_must_remain": 2,
        "import_model_version_must_remain": "GPT-6",
        "import_prompt_sha256_must_remain": formal_sha,
        "import_queue_sha256_must_remain": QUEUE_SHA,
        "import_packet_sha256_must_remain": packet_sha,
    }
    package_manifest = tmp_path / "package_manifest.json"
    package_manifest.write_text(json.dumps(package), encoding="utf-8")
    return {
        "keys": keys,
        "correction_keys": correction_keys,
        "packet_rows": packet_rows,
        "packet_by_key": {row["row_key"]: row for row in packet_rows},
        "original_rows": original_rows,
        "correction_rows": correction_rows,
        "manifest": manifest,
        "packet_sha": packet_sha,
        "paths": {
            "original_chatgpt": original,
            "correction_return": correction,
            "package_manifest": package_manifest,
            "correction_prompt": correction_prompt,
            "package_zip": zip_path,
            "batch_manifest": manifest_path,
            "packet": packet,
            "packet_meta": packet_meta,
            "formal_prompt": formal_prompt,
            "correction_queue": correction_queue,
            "original_subset": original_subset,
        },
        "formal_sha": formal_sha,
        "correction_prompt_sha": sha_file(correction_prompt),
    }


def _merge_rows(fixture, correction_rows=None):
    return merge_chatgpt_round2_rows(
        fixture["original_rows"],
        correction_rows if correction_rows is not None else fixture["correction_rows"],
        fixture["correction_keys"],
        fixture["manifest"],
        fixture["packet_by_key"],
        fixture["packet_sha"],
        correction_prompt_sha=fixture["correction_prompt_sha"],
    )


def test_valid_chatgpt_correction_rows_pass(tmp_path):
    fixture = _fixture(tmp_path)
    validate_chatgpt_correction_row(
        fixture["correction_rows"][0],
        set(fixture["correction_keys"]),
        fixture["manifest"],
        fixture["packet_by_key"],
        fixture["packet_sha"],
        original_row=fixture["original_rows"][0],
        correction_prompt_sha=fixture["correction_prompt_sha"],
    )
    indexed = validate_chatgpt_correction_batch(
        fixture["correction_rows"],
        fixture["correction_keys"],
        fixture["manifest"],
        fixture["packet_by_key"],
        fixture["packet_sha"],
        {row["row_key"]: row for row in fixture["original_rows"]},
        correction_prompt_sha=fixture["correction_prompt_sha"],
    )
    assert list(indexed) == fixture["correction_keys"]


def test_missing_packet_sha256_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row.pop("packet_sha256")
    with pytest.raises(ValueError, match="missing fields"):
        validate_chatgpt_correction_row(
            row,
            set(fixture["correction_keys"]),
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
        )


def test_missing_adjudication_note_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row.pop("adjudication_note")
    with pytest.raises(ValueError, match="missing fields"):
        validate_chatgpt_correction_row(
            row,
            set(fixture["correction_keys"]),
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
        )


def test_round_not_two_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row["round"] = 1
    with pytest.raises(ValueError, match="round"):
        validate_chatgpt_correction_row(
            row,
            set(fixture["correction_keys"]),
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
        )


def test_wrong_reviewer_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row["reviewer"] = "gemini_web"
    with pytest.raises(ValueError, match="reviewer"):
        validate_chatgpt_correction_row(
            row,
            set(fixture["correction_keys"]),
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
        )


def test_formal_prompt_sha_mismatch_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row["prompt_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="prompt SHA"):
        validate_chatgpt_correction_row(
            row,
            set(fixture["correction_keys"]),
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
        )
    row["prompt_sha256"] = fixture["correction_prompt_sha"]
    with pytest.raises(ValueError, match="correction prompt SHA"):
        validate_chatgpt_correction_row(
            row,
            set(fixture["correction_keys"]),
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
            correction_prompt_sha=fixture["correction_prompt_sha"],
        )


def test_queue_sha_mismatch_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row["queue_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="queue SHA"):
        validate_chatgpt_correction_row(
            row,
            set(fixture["correction_keys"]),
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
        )


def test_packet_sha_mismatch_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row["packet_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="packet SHA"):
        validate_chatgpt_correction_row(
            row,
            set(fixture["correction_keys"]),
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
        )


def test_rewritten_submitted_at_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row["submitted_at"] = "2026-12-22T00:00:00Z"
    with pytest.raises(ValueError, match="submitted_at"):
        _merge_rows(fixture, [row])


def test_duplicate_row_key_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    with pytest.raises(ValueError, match="duplicate"):
        _merge_rows(fixture, fixture["correction_rows"] + fixture["correction_rows"])


def test_missing_row_key_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    with pytest.raises(ValueError, match="coverage mismatch"):
        _merge_rows(fixture, [])


def test_illegal_support_paths_are_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row["support_paths"] = [[{"ref": "N:999999", "begin": 0, "end": 1}]]
    with pytest.raises(ValueError, match="not visible"):
        _merge_rows(fixture, [row])


def test_out_of_range_citation_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    row = dict(fixture["correction_rows"][0])
    row["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 99}]]
    with pytest.raises(ValueError, match="out of range"):
        _merge_rows(fixture, [row])


def test_merge_replaces_locked_rows_and_keeps_unrevised_bytes(tmp_path):
    fixture = _fixture(tmp_path)
    merged_rows, merged_lines = _merge_rows(fixture)
    original_lines = fixture["paths"]["original_chatgpt"].read_text(encoding="utf-8").splitlines()
    correction_line = fixture["paths"]["correction_return"].read_text(encoding="utf-8").splitlines()[0]
    assert [row["row_key"] for row in merged_rows] == fixture["keys"]
    assert merged_lines[0] == correction_line
    assert merged_lines[1:] == original_lines[1:]
    assert merged_rows[1:] == fixture["original_rows"][1:]
    assert merged_rows[0]["support_paths"][0][0]["end"] == 2


def test_tampering_unrevised_rows_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    output_dir = tmp_path / "merged_candidate"
    merge_chatgpt_round2_batch(**fixture["paths"], output_dir=output_dir, expected_n_rows=1)
    candidate = output_dir / CANDIDATE_FILENAME
    rows = _load(candidate)
    rows[1]["decision"] = "UNCLEAR"
    rows[1]["reason"] = "ambiguous"
    _write_jsonl(candidate, rows)
    with pytest.raises(ValueError, match="does not match original plus correction|byte-identical|SHA mismatch"):
        verify_chatgpt_correction_audit(
            output_dir,
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
            original_chatgpt=fixture["paths"]["original_chatgpt"],
            correction_return=fixture["paths"]["correction_return"],
            correction_prompt_sha=fixture["correction_prompt_sha"],
        )


def test_changed_candidate_order_is_rejected(tmp_path):
    fixture = _fixture(tmp_path)
    output_dir = tmp_path / "merged_candidate"
    merge_chatgpt_round2_batch(**fixture["paths"], output_dir=output_dir, expected_n_rows=1)
    candidate = output_dir / CANDIDATE_FILENAME
    rows = _load(candidate)
    rows[0], rows[1] = rows[1], rows[0]
    _write_jsonl(candidate, rows)
    with pytest.raises(ValueError, match="does not match original plus correction|order|SHA mismatch"):
        verify_chatgpt_correction_audit(
            output_dir,
            fixture["manifest"],
            fixture["packet_by_key"],
            fixture["packet_sha"],
            original_chatgpt=fixture["paths"]["original_chatgpt"],
            correction_return=fixture["paths"]["correction_return"],
            correction_prompt_sha=fixture["correction_prompt_sha"],
        )


def test_merge_audit_traces_original_and_correction_rows(tmp_path):
    fixture = _fixture(tmp_path)
    output_dir = tmp_path / "merged_candidate"
    original_sha = sha_file(fixture["paths"]["original_chatgpt"])
    correction_sha = sha_file(fixture["paths"]["correction_return"])
    audit = merge_chatgpt_round2_batch(**fixture["paths"], output_dir=output_dir, expected_n_rows=1)
    verified = verify_chatgpt_correction_audit(
        output_dir,
        fixture["manifest"],
        fixture["packet_by_key"],
        fixture["packet_sha"],
        original_chatgpt=fixture["paths"]["original_chatgpt"],
        correction_return=fixture["paths"]["correction_return"],
        correction_prompt_sha=fixture["correction_prompt_sha"],
    )
    candidate = _load(output_dir / CANDIDATE_FILENAME)
    assert sha_file(fixture["paths"]["original_chatgpt"]) == original_sha
    assert sha_file(fixture["paths"]["correction_return"]) == correction_sha
    assert audit["round_retained"] == 2
    assert audit["revised_row_keys"] == fixture["correction_keys"]
    assert audit["retained_row_keys"] == fixture["keys"][1:]
    assert audit["replaced_row_mapping"][0]["changed_fields"]["support_paths"]["revised"][0][0]["end"] == 2
    assert verified["merged_candidate_sha256"] == sha_file(output_dir / CANDIDATE_FILENAME)
    assert candidate[0]["row_key"] == fixture["keys"][0]
    assert candidate[1:] == fixture["original_rows"][1:]
    report = inspect_chatgpt_correction_packages(**fixture["paths"], expected_n_rows=1)
    assert report["ok"] is True, report["reasons"]


@pytest.mark.skipif(not CHATGPT_CORR.is_dir(), reason="inner-dev-H ChatGPT correction package is absent")
def test_real_inner_dev_h_chatgpt_package_locks_fifteen_rows():
    report = inspect_chatgpt_correction_packages(
        original_chatgpt=ROOT / "chatgpt_inner-dev-H_returned.jsonl",
        correction_return=CHATGPT_CORR / "returned" / "chatgpt_correction.jsonl",
        package_manifest=CHATGPT_CORR / "package_manifest.json",
        correction_prompt=CHATGPT_CORR / "chatgpt_correction.md",
        package_zip=CHATGPT_CORR / "chatgpt_correction.zip",
        batch_manifest=PRIVATE / "outbox" / "inner-dev-H" / "manifest.json",
        packet=PRIVATE / "inbox" / "inner-dev-H" / "chatgpt_packet.jsonl",
        packet_meta=PRIVATE / "inbox" / "inner-dev-H" / "chatgpt_packet_meta.json",
        formal_prompt=PACKAGE / "review_prompts" / "chatgpt_adjudication.md",
        correction_queue=CHATGPT_CORR / "correction_queue.jsonl",
        original_subset=CHATGPT_CORR / "original_submission.jsonl",
    )
    assert report["ok"] is True, report["reasons"]
    assert report["n_rows"] == 15
    assert report["original_submission_sha256"] == "e6046b98d35539e0bc2ee07f47b431b4670557ac9301e35f88f137ee39528d4a"
    assert report["correction_return_sha256"] == "98b8cb6365ff116987d1ed6803937bd49686a58c48c370adc339b83a0f324db4"
    assert report["packet_sha256"] == PACKET_SHA
    assert report["original_prompt_sha256"] == FORMAL_PROMPT_SHA


def test_candidate_filename_is_batch_specific():
    assert candidate_filename("inner-dev-H") == "chatgpt_inner-dev-H_round2_candidate.jsonl"
    assert candidate_filename("inner-dev-D") == "chatgpt_inner-dev-D_round2_candidate.jsonl"
    assert CANDIDATE_FILENAME == candidate_filename("inner-dev-H")
    with pytest.raises(ValueError, match="batch_id"):
        candidate_filename("")


def test_merge_writes_batch_specific_candidate_filename(tmp_path):
    fixture = _fixture(tmp_path)
    fixture["manifest"]["batch_id"] = "inner-dev-D"
    fixture["paths"]["batch_manifest"].write_text(json.dumps(fixture["manifest"]), encoding="utf-8")
    package = json.loads(fixture["paths"]["package_manifest"].read_text(encoding="utf-8"))
    package["manifest_sha256"] = sha_file(fixture["paths"]["batch_manifest"])
    fixture["paths"]["package_manifest"].write_text(json.dumps(package), encoding="utf-8")
    output_dir = tmp_path / "merged_candidate"
    merge_chatgpt_round2_batch(**fixture["paths"], output_dir=output_dir, expected_n_rows=1)
    d_name = candidate_filename("inner-dev-D")
    assert (output_dir / d_name).is_file()
    assert not (output_dir / CANDIDATE_FILENAME).exists()
    verified = verify_chatgpt_correction_audit(
        output_dir,
        fixture["manifest"],
        fixture["packet_by_key"],
        fixture["packet_sha"],
        original_chatgpt=fixture["paths"]["original_chatgpt"],
        correction_return=fixture["paths"]["correction_return"],
        correction_prompt_sha=fixture["correction_prompt_sha"],
    )
    assert verified["merged_candidate_sha256"] == sha_file(output_dir / d_name)


def test_non_h_merge_refuses_inner_dev_h_output_dir(tmp_path):
    fixture = _fixture(tmp_path)
    fixture["manifest"]["batch_id"] = "inner-dev-D"
    fixture["paths"]["batch_manifest"].write_text(json.dumps(fixture["manifest"]), encoding="utf-8")
    package = json.loads(fixture["paths"]["package_manifest"].read_text(encoding="utf-8"))
    package["manifest_sha256"] = sha_file(fixture["paths"]["batch_manifest"])
    fixture["paths"]["package_manifest"].write_text(json.dumps(package), encoding="utf-8")
    output_dir = tmp_path / "corrections" / "inner-dev-H" / "chatgpt" / "merged_candidate"
    with pytest.raises(ValueError, match="inner-dev-H"):
        merge_chatgpt_round2_batch(**fixture["paths"], output_dir=output_dir, expected_n_rows=1)
    assert not output_dir.exists()


@pytest.mark.skipif(not CHATGPT_CORR.is_dir(), reason="inner-dev-H ChatGPT correction package is absent")
def test_inner_dev_d_style_merge_does_not_touch_inner_dev_h_candidate(tmp_path):
    h_dir = CHATGPT_CORR / "merged_candidate"
    h_files = {
        "candidate": h_dir / CANDIDATE_FILENAME,
        "audit": h_dir / "merge_audit.json",
        "manifest": h_dir / "merge_manifest.json",
    }
    before = {name: sha_file(path) for name, path in h_files.items() if path.is_file()}
    fixture = _fixture(tmp_path)
    fixture["manifest"]["batch_id"] = "inner-dev-D"
    fixture["paths"]["batch_manifest"].write_text(json.dumps(fixture["manifest"]), encoding="utf-8")
    package = json.loads(fixture["paths"]["package_manifest"].read_text(encoding="utf-8"))
    package["manifest_sha256"] = sha_file(fixture["paths"]["batch_manifest"])
    fixture["paths"]["package_manifest"].write_text(json.dumps(package), encoding="utf-8")
    output_dir = tmp_path / "corrections" / "inner-dev-D" / "chatgpt" / "merged_candidate"
    merge_chatgpt_round2_batch(**fixture["paths"], output_dir=output_dir, expected_n_rows=1)
    after = {name: sha_file(path) for name, path in h_files.items() if path.is_file()}
    assert after == before
    assert (output_dir / candidate_filename("inner-dev-D")).is_file()
    assert not (output_dir / CANDIDATE_FILENAME).exists()
