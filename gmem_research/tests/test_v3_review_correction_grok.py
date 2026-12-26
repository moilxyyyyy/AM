import json
import zipfile
from pathlib import Path

import pytest

from gmem.experiment.review import _index_submission, sha_file
from gmem.experiment.review_correction import merge_correction_batch
from gmem.experiment.review_correction_grok import (
    inspect_grok_only_correction_package,
    merge_grok_only_correction_batch,
    merge_grok_only_rows,
    verify_grok_only_correction_audit,
)
from test_v3_review import _decision, _export_n, _fill_hashes, _row, _write_jsonl

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "experiment_artifacts" / "v3_pilot42_reaudit_grok01"
INNER_DEV_D = PRIVATE / "corrections" / "inner-dev-D"
FORMAL_PROMPT = PACKAGE / "review_prompts" / "grok_secondary.md"
PLACEHOLDER = "由操作者按真实提交时间填写的 ISO-8601 UTC"


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _queue_map(path: Path) -> dict[str, dict]:
    return {row["row_key"]: row for row in _load(path)}


def _complete_originals(tmp_path, n_rows=15):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(n_rows)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    gemini_queue = _load(outbox / "gemini_queue.jsonl")
    grok_queue = _load(outbox / "grok_queue.jsonl")
    gemini_rows = [_fill_hashes(_decision(item["row_key"], "gemini_web"), manifest) for item in gemini_queue]
    grok_rows = []
    for index, item in enumerate(grok_queue):
        row = _fill_hashes(_decision(item["row_key"], "grok_cursor_ask"), manifest)
        row["submitted_at"] = PLACEHOLDER
        if index < 2:
            row["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 99}]]
        grok_rows.append(row)
    originals = tmp_path / "originals"
    originals.mkdir()
    _write_jsonl(originals / "gemini.jsonl", gemini_rows)
    _write_jsonl(originals / "grok.jsonl", grok_rows)
    return {
        "config": config,
        "run_dir": run_dir,
        "manifest": manifest,
        "outbox": outbox,
        "originals": originals,
        "gemini_rows": gemini_rows,
        "grok_rows": grok_rows,
        "gemini_queue": gemini_queue,
        "grok_queue": grok_queue,
        "formal_prompt": FORMAL_PROMPT,
    }


def _write_grok_package(tmp_path, fixture, keys):
    pkg = tmp_path / "grok_pkg"
    pkg.mkdir(exist_ok=True)
    prompt = pkg / "grok_span_correction.md"
    prompt.write_text("grok correction prompt\n", encoding="utf-8")
    zip_path = pkg / "grok_correction.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.write(prompt, prompt.name)
    package_manifest = {
        "reviewer": "grok_cursor_ask",
        "n_rows": len(keys),
        "row_keys": keys,
        "correction_prompt_sha256": sha_file(prompt),
        "original_complete_submission_sha256": sha_file(fixture["originals"] / "grok.jsonl"),
        "original_prompt_sha256": fixture["manifest"]["prompt_sha256"]["grok_cursor_ask"],
        "original_queue_sha256": fixture["manifest"]["reviewer_queue_sha256"]["grok_cursor_ask"],
        "manifest_sha256": sha_file(fixture["outbox"] / "manifest.json"),
        "import_round_must_remain": 1,
        "import_prompt_sha256_must_remain": fixture["manifest"]["prompt_sha256"]["grok_cursor_ask"],
        "import_queue_sha256_must_remain": fixture["manifest"]["reviewer_queue_sha256"]["grok_cursor_ask"],
    }
    (pkg / "package_manifest.json").write_text(json.dumps(package_manifest), encoding="utf-8")
    return pkg, prompt, zip_path, package_manifest


def _valid_correction(original_row, manifest):
    row = dict(original_row)
    row["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 1}]]
    return _fill_hashes(row, manifest)


def _prepare(tmp_path, fixture):
    keys = [row["row_key"] for row in fixture["grok_rows"][:2]]
    pkg, prompt, zip_path, package_manifest = _write_grok_package(tmp_path, fixture, keys)
    correction = tmp_path / "grok_correction.jsonl"
    _write_jsonl(correction, [_valid_correction(row, fixture["manifest"]) for row in fixture["grok_rows"][:2]])
    return {
        "keys": keys,
        "pkg": pkg,
        "prompt": prompt,
        "zip": zip_path,
        "package_manifest": package_manifest,
        "correction": correction,
    }


def _merge(tmp_path, fixture, prepared, output_dir=None):
    output_dir = output_dir or (tmp_path / "merged_candidate")
    return merge_grok_only_correction_batch(
        original_gemini=fixture["originals"] / "gemini.jsonl",
        original_grok=fixture["originals"] / "grok.jsonl",
        grok_correction=prepared["correction"],
        grok_package_manifest=prepared["pkg"] / "package_manifest.json",
        grok_correction_prompt=prepared["prompt"],
        grok_package_zip=prepared["zip"],
        batch_manifest=fixture["outbox"] / "manifest.json",
        gemini_queue=fixture["outbox"] / "gemini_queue.jsonl",
        grok_queue=fixture["outbox"] / "grok_queue.jsonl",
        formal_prompt=fixture["formal_prompt"],
        output_dir=output_dir,
        expected_n_rows=2,
        expected_row_keys=prepared["keys"],
        expected_original_grok_sha256=sha_file(fixture["originals"] / "grok.jsonl"),
        expected_original_gemini_sha256=sha_file(fixture["originals"] / "gemini.jsonl"),
        expected_correction_return_sha256=sha_file(prepared["correction"]),
    )


def test_grok_only_merge_replaces_locked_rows_and_keeps_unrevised_bytes(tmp_path):
    fixture = _complete_originals(tmp_path)
    prepared = _prepare(tmp_path, fixture)
    original_gemini_sha = sha_file(fixture["originals"] / "gemini.jsonl")
    original_grok_sha = sha_file(fixture["originals"] / "grok.jsonl")
    original_lines = (fixture["originals"] / "grok.jsonl").read_text(encoding="utf-8").splitlines()
    audit = _merge(tmp_path, fixture, prepared)
    candidate_name = f"grok_{fixture['manifest']['batch_id']}_corrected_candidate.jsonl"
    candidate_path = tmp_path / "merged_candidate" / candidate_name
    merged_lines = candidate_path.read_text(encoding="utf-8").splitlines()
    merged_rows = _load(candidate_path)
    assert sha_file(fixture["originals"] / "gemini.jsonl") == original_gemini_sha
    assert sha_file(fixture["originals"] / "grok.jsonl") == original_grok_sha
    assert len(merged_rows) == len(fixture["grok_rows"])
    assert [row["row_key"] for row in merged_rows] == [row["row_key"] for row in fixture["grok_rows"]]
    assert merged_rows[0] == _load(prepared["correction"])[0]
    assert merged_rows[1] == _load(prepared["correction"])[1]
    assert merged_rows[2:] == fixture["grok_rows"][2:]
    assert merged_lines[2:] == original_lines[2:]
    assert all(row["submitted_at"] == PLACEHOLDER for row in merged_rows)
    assert all(row["round"] == 1 for row in merged_rows)
    assert audit["n_replaced_rows"] == 2
    assert audit["n_retained_rows"] == len(fixture["grok_rows"]) - 2
    assert audit["gemini_correction_applied"] is False
    assert audit["inbox_written"] is False
    assert audit["imported"] is False
    assert audit["correction_prompt_sha256"] == sha_file(prepared["prompt"])
    assert audit["formal_prompt_sha256"] == fixture["manifest"]["prompt_sha256"]["grok_cursor_ask"]
    grok_queue = _queue_map(fixture["outbox"] / "grok_queue.jsonl")
    gemini_queue = _queue_map(fixture["outbox"] / "gemini_queue.jsonl")
    _index_submission(merged_rows, {row["row_key"] for row in fixture["grok_rows"]}, "grok_cursor_ask", fixture["manifest"], grok_queue)
    verify_grok_only_correction_audit(
        tmp_path / "merged_candidate",
        fixture["manifest"],
        grok_queue,
        original_grok=fixture["originals"] / "grok.jsonl",
        correction_return=prepared["correction"],
        original_gemini=fixture["originals"] / "gemini.jsonl",
        gemini_queue_by_key=gemini_queue,
        correction_prompt_sha=sha_file(prepared["prompt"]),
    )


def test_grok_only_merge_rejects_non_span_field_changes_and_bad_coverage(tmp_path):
    fixture = _complete_originals(tmp_path)
    prepared = _prepare(tmp_path, fixture)
    manifest = fixture["manifest"]
    queue = _queue_map(fixture["outbox"] / "grok_queue.jsonl")
    original_lines = (fixture["originals"] / "grok.jsonl").read_text(encoding="utf-8").splitlines()
    valid = [_valid_correction(row, manifest) for row in fixture["grok_rows"][:2]]
    with pytest.raises(ValueError, match="coverage mismatch"):
        merge_grok_only_rows(fixture["grok_rows"], valid[:1], prepared["keys"], manifest, queue)
    changed = dict(valid[0])
    changed["decision"] = "NO"
    changed["reason"] = "other"
    with pytest.raises(ValueError, match="only support_paths"):
        merge_grok_only_rows(fixture["grok_rows"], [changed, valid[1]], prepared["keys"], manifest, queue)
    changed_time = dict(valid[0])
    changed_time["submitted_at"] = "2026-12-22T00:00:00Z"
    with pytest.raises(ValueError, match="submitted_at"):
        merge_grok_only_rows(fixture["grok_rows"], [changed_time, valid[1]], prepared["keys"], manifest, queue)
    _write_jsonl(prepared["correction"], valid + valid)
    with pytest.raises(ValueError, match="duplicate|inspection failed|order mismatch"):
        _merge(tmp_path, fixture, prepared)
    _write_jsonl(prepared["correction"], valid)
    extra_dir = tmp_path / "inbox" / "batch-N"
    with pytest.raises(ValueError, match="inbox"):
        _merge(tmp_path, fixture, prepared, output_dir=extra_dir)
    with pytest.raises(ValueError, match="must not overwrite|must be separate"):
        _merge(tmp_path, fixture, prepared, output_dir=fixture["originals"])
    assert original_lines == (fixture["originals"] / "grok.jsonl").read_text(encoding="utf-8").splitlines()


def test_dual_correction_merge_still_requires_gemini_package(tmp_path):
    fixture = _complete_originals(tmp_path)
    prepared = _prepare(tmp_path, fixture)
    with pytest.raises(TypeError):
        merge_correction_batch(
            original_gemini=fixture["originals"] / "gemini.jsonl",
            original_grok=fixture["originals"] / "grok.jsonl",
            grok_correction=prepared["correction"],
            grok_package_manifest=prepared["pkg"] / "package_manifest.json",
            grok_correction_prompt=prepared["prompt"],
            grok_package_zip=prepared["zip"],
            batch_manifest=fixture["outbox"] / "manifest.json",
            gemini_queue=fixture["outbox"] / "gemini_queue.jsonl",
            grok_queue=fixture["outbox"] / "grok_queue.jsonl",
            output_dir=tmp_path / "dual-missing-gemini",
        )


def test_inspect_rejects_unlocked_or_wrong_sha(tmp_path):
    fixture = _complete_originals(tmp_path)
    prepared = _prepare(tmp_path, fixture)
    wrong_prompt = tmp_path / "wrong_grok_secondary.md"
    wrong_prompt.write_text("not the formal grok prompt\n", encoding="utf-8")
    report = inspect_grok_only_correction_package(
        original_grok=fixture["originals"] / "grok.jsonl",
        original_gemini=fixture["originals"] / "gemini.jsonl",
        correction_return=prepared["correction"],
        package_manifest=prepared["pkg"] / "package_manifest.json",
        correction_prompt=prepared["prompt"],
        package_zip=prepared["zip"],
        batch_manifest=fixture["outbox"] / "manifest.json",
        grok_queue=fixture["outbox"] / "grok_queue.jsonl",
        gemini_queue=fixture["outbox"] / "gemini_queue.jsonl",
        formal_prompt=wrong_prompt,
        expected_n_rows=2,
        expected_row_keys=prepared["keys"],
    )
    assert report["ok"] is False
    assert any("formal Grok prompt SHA mismatch" in reason for reason in report["reasons"])
    report = inspect_grok_only_correction_package(
        original_grok=fixture["originals"] / "grok.jsonl",
        original_gemini=fixture["originals"] / "gemini.jsonl",
        correction_return=prepared["correction"],
        package_manifest=prepared["pkg"] / "package_manifest.json",
        correction_prompt=prepared["prompt"],
        package_zip=prepared["zip"],
        batch_manifest=fixture["outbox"] / "manifest.json",
        grok_queue=fixture["outbox"] / "grok_queue.jsonl",
        gemini_queue=fixture["outbox"] / "gemini_queue.jsonl",
        formal_prompt=fixture["formal_prompt"],
        expected_n_rows=2,
        expected_row_keys=list(reversed(prepared["keys"])),
    )
    assert report["ok"] is False
    assert any("row_key lock mismatch" in reason for reason in report["reasons"])


@pytest.mark.skipif(not INNER_DEV_D.is_dir(), reason="inner-dev-D correction package is absent")
def test_real_inner_dev_d_grok_package_locks_two_rows():
    report = inspect_grok_only_correction_package(
        original_grok=ROOT / "Save_temporarily" / "grok.jsonl",
        original_gemini=ROOT / "Save_temporarily" / "gemini.jsonl",
        correction_return=INNER_DEV_D / "grok" / "returned" / "grok_correction.jsonl",
        package_manifest=INNER_DEV_D / "grok" / "package_manifest.json",
        correction_prompt=INNER_DEV_D / "grok" / "grok_span_correction.md",
        package_zip=INNER_DEV_D / "grok" / "grok_correction.zip",
        batch_manifest=PRIVATE / "outbox" / "inner-dev-D" / "manifest.json",
        grok_queue=PRIVATE / "outbox" / "inner-dev-D" / "grok_queue.jsonl",
        gemini_queue=PRIVATE / "outbox" / "inner-dev-D" / "gemini_queue.jsonl",
        formal_prompt=ROOT / "gmem_research" / "review_prompts" / "grok_secondary.md",
        expected_n_rows=2,
        expected_row_keys=[
            "f06d2cf040926a7caf0c05b352caad1f7a9fffc18201b6dba42d5fc31e586587",
            "f83560366b26ff72d1c14a3d690a847a1d03ff736495840ef5023e0d949f111f",
        ],
        expected_original_grok_sha256="87717a6c76d33f26e71518800b5a9a29a897f9ab9ec355b127d2f128427164b2",
        expected_original_gemini_sha256="cf6299e8539f376eff0555708b5977dba78ccc325d0451d19a64465717a6bcd3",
        expected_correction_return_sha256="ceb518d07569703ea44d325b19a929ea293bad77b0290f156bd0e9d6d4d774cf",
    )
    assert report["ok"] is True, report["reasons"]
    assert report["n_rows"] == 2
    assert report["correction_prompt_sha256"] == "b1d327b1a717566e90fda8c1e344ce4438c79f6dfea992f12a81309a62d965ed"
