import json
import zipfile
from pathlib import Path

import pytest

from gmem.experiment.review import import_batch, sha_file, verify_imported_batch
from gmem.experiment.review_correction import (
    inspect_correction_packages,
    merge_correction_batch,
    merge_reviewer_rows,
)
from test_v3_review import _decision, _export_n, _fill_hashes, _row, _write_jsonl

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "experiment_artifacts" / "v3_pilot42_reaudit_grok01"
CORRECTIONS = PRIVATE / "corrections" / "inner-dev-H"


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _queue_map(path: Path) -> dict[str, dict]:
    return {row["row_key"]: row for row in _load(path)}


def _complete_originals(tmp_path, n_rows=5):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(n_rows)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    gemini_queue = _load(outbox / "gemini_queue.jsonl")
    grok_queue = _load(outbox / "grok_queue.jsonl")
    gemini_rows = []
    for item in gemini_queue:
        row = _fill_hashes(_decision(item["row_key"], "gemini_web"), manifest)
        if item["row_key"] == gemini_queue[0]["row_key"]:
            row["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 99}]]
        gemini_rows.append(row)
    grok_rows = []
    for item in grok_queue:
        row = _fill_hashes(_decision(item["row_key"], "grok_cursor_ask"), manifest)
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
        "inbox": inbox,
        "originals": originals,
        "gemini_rows": gemini_rows,
        "grok_rows": grok_rows,
        "gemini_queue": gemini_queue,
        "grok_queue": grok_queue,
    }


def _write_package(tmp_path, fixture, reviewer, keys):
    pkg = tmp_path / reviewer
    pkg.mkdir(exist_ok=True)
    prompt = pkg / "correction.md"
    prompt.write_text(f"{reviewer} correction prompt\n", encoding="utf-8")
    zip_path = pkg / "correction.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.write(prompt, prompt.name)
    original_name = "gemini.jsonl" if reviewer == "gemini_web" else "grok.jsonl"
    package_manifest = {
        "reviewer": reviewer,
        "n_rows": len(keys),
        "row_keys": keys,
        "correction_prompt_sha256": sha_file(prompt),
        "original_complete_submission_sha256": sha_file(fixture["originals"] / original_name),
        "manifest_sha256": sha_file(fixture["outbox"] / "manifest.json"),
        "import_round_must_remain": 1,
        "import_prompt_sha256_must_remain": fixture["manifest"]["prompt_sha256"][reviewer],
    }
    (pkg / "package_manifest.json").write_text(json.dumps(package_manifest), encoding="utf-8")
    return pkg, prompt, zip_path, package_manifest


def _valid_correction(original_row, manifest):
    row = dict(original_row)
    row["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 1}]]
    return _fill_hashes(row, manifest)


def _prepare_merge_inputs(tmp_path, fixture):
    gemini_key = fixture["gemini_queue"][0]["row_key"]
    grok_keys = [row["row_key"] for row in fixture["grok_queue"]]
    gemini_pkg, gemini_prompt, gemini_zip, _ = _write_package(tmp_path, fixture, "gemini_web", [gemini_key])
    grok_pkg, grok_prompt, grok_zip, _ = _write_package(tmp_path, fixture, "grok_cursor_ask", grok_keys)
    gemini_corr = tmp_path / "gemini_correction.jsonl"
    grok_corr = tmp_path / "grok_correction.jsonl"
    _write_jsonl(gemini_corr, [_valid_correction(fixture["gemini_rows"][0], fixture["manifest"])])
    _write_jsonl(
        grok_corr,
        [_valid_correction(row, fixture["manifest"]) for row in fixture["grok_rows"]],
    )
    return {
        "gemini_key": gemini_key,
        "grok_keys": grok_keys,
        "gemini_pkg": gemini_pkg,
        "grok_pkg": grok_pkg,
        "gemini_prompt": gemini_prompt,
        "grok_prompt": grok_prompt,
        "gemini_zip": gemini_zip,
        "grok_zip": grok_zip,
        "gemini_corr": gemini_corr,
        "grok_corr": grok_corr,
    }


def _merge(tmp_path, fixture, prepared, output_dir=None):
    output_dir = output_dir or (tmp_path / "merged")
    return merge_correction_batch(
        original_gemini=fixture["originals"] / "gemini.jsonl",
        original_grok=fixture["originals"] / "grok.jsonl",
        gemini_correction=prepared["gemini_corr"],
        grok_correction=prepared["grok_corr"],
        gemini_package_manifest=prepared["gemini_pkg"] / "package_manifest.json",
        grok_package_manifest=prepared["grok_pkg"] / "package_manifest.json",
        gemini_correction_prompt=prepared["gemini_prompt"],
        grok_correction_prompt=prepared["grok_prompt"],
        gemini_package_zip=prepared["gemini_zip"],
        grok_package_zip=prepared["grok_zip"],
        batch_manifest=fixture["outbox"] / "manifest.json",
        gemini_queue=fixture["outbox"] / "gemini_queue.jsonl",
        grok_queue=fixture["outbox"] / "grok_queue.jsonl",
        output_dir=output_dir,
    )


def test_merge_replaces_only_locked_rows_and_keeps_originals(tmp_path):
    fixture = _complete_originals(tmp_path)
    prepared = _prepare_merge_inputs(tmp_path, fixture)
    original_gemini_sha = sha_file(fixture["originals"] / "gemini.jsonl")
    original_grok_sha = sha_file(fixture["originals"] / "grok.jsonl")
    queue_sha = sha_file(fixture["outbox"] / "gemini_queue.jsonl")
    manifest_sha = sha_file(fixture["outbox"] / "manifest.json")
    audit = _merge(tmp_path, fixture, prepared)
    merged_gemini = _load(tmp_path / "merged" / "gemini.jsonl")
    merged_grok = _load(tmp_path / "merged" / "grok.jsonl")
    assert sha_file(fixture["originals"] / "gemini.jsonl") == original_gemini_sha
    assert sha_file(fixture["originals"] / "grok.jsonl") == original_grok_sha
    assert sha_file(fixture["outbox"] / "gemini_queue.jsonl") == queue_sha
    assert sha_file(fixture["outbox"] / "manifest.json") == manifest_sha
    assert merged_gemini[0]["support_paths"][0][0]["end"] == 1
    assert merged_gemini[1:] == fixture["gemini_rows"][1:]
    assert all(row["support_paths"][0][0]["end"] == 1 for row in merged_grok)
    assert audit["original_submission_sha256"]["gemini.jsonl"] == original_gemini_sha
    assert audit["original_submission_sha256"]["grok.jsonl"] == original_grok_sha
    assert audit["correction_return_sha256"]["gemini_correction.jsonl"] == sha_file(prepared["gemini_corr"])
    assert audit["correction_prompt_sha256"]["gemini_web"] == sha_file(prepared["gemini_prompt"])
    assert audit["correction_package_sha256"]["gemini_correction.zip"] == sha_file(prepared["gemini_zip"])
    assert audit["merged_submission_sha256"]["gemini.jsonl"] != original_gemini_sha
    assert audit["revised_row_keys"]["gemini_web"] == [prepared["gemini_key"]]
    assert audit["round_retained"] == 1
    assert audit["model_identity_confirmation"]["grok_cursor_ask"] == "researcher_confirmed_real_grok_4_7_output"


def test_merge_rejects_missing_duplicate_extra_and_unlocked_rows(tmp_path):
    fixture = _complete_originals(tmp_path)
    prepared = _prepare_merge_inputs(tmp_path, fixture)
    manifest = fixture["manifest"]
    queue = _queue_map(fixture["outbox"] / "gemini_queue.jsonl")
    allowed = [prepared["gemini_key"]]
    valid = [_valid_correction(fixture["gemini_rows"][0], manifest)]
    with pytest.raises(ValueError, match="coverage mismatch"):
        merge_reviewer_rows(fixture["gemini_rows"], [], allowed, "gemini_web", manifest, queue)
    with pytest.raises(ValueError, match="duplicate"):
        merge_reviewer_rows(fixture["gemini_rows"], valid + valid, allowed, "gemini_web", manifest, queue)
    extra = dict(valid[0])
    extra["row_key"] = fixture["gemini_rows"][1]["row_key"]
    with pytest.raises(ValueError, match="coverage mismatch"):
        merge_reviewer_rows(fixture["gemini_rows"], valid + [extra], allowed, "gemini_web", manifest, queue)
    unlocked = [_valid_correction(fixture["gemini_rows"][1], manifest)]
    with pytest.raises(ValueError, match="coverage mismatch"):
        merge_reviewer_rows(fixture["gemini_rows"], unlocked, allowed, "gemini_web", manifest, queue)
    _write_jsonl(prepared["gemini_corr"], valid + valid)
    with pytest.raises(ValueError, match="duplicate"):
        _merge(tmp_path, fixture, prepared)


def test_revised_rows_revalidate_spans_fields_and_original_submitted_at(tmp_path):
    fixture = _complete_originals(tmp_path)
    prepared = _prepare_merge_inputs(tmp_path, fixture)
    bad_span = _valid_correction(fixture["gemini_rows"][0], fixture["manifest"])
    bad_span["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 99}]]
    _write_jsonl(prepared["gemini_corr"], [bad_span])
    with pytest.raises(ValueError, match="out of range"):
        _merge(tmp_path, fixture, prepared)
    missing = _valid_correction(fixture["gemini_rows"][0], fixture["manifest"])
    missing.pop("scope")
    _write_jsonl(prepared["gemini_corr"], [missing])
    with pytest.raises(ValueError, match="missing fields"):
        _merge(tmp_path, fixture, prepared)
    changed_time = _valid_correction(fixture["gemini_rows"][0], fixture["manifest"])
    changed_time["submitted_at"] = "2026-12-22T00:00:00Z"
    _write_jsonl(prepared["gemini_corr"], [changed_time])
    with pytest.raises(ValueError, match="submitted_at"):
        _merge(tmp_path, fixture, prepared)
    preserved = _valid_correction(fixture["gemini_rows"][0], fixture["manifest"])
    fixture["gemini_rows"][0]["submitted_at"] = ""
    preserved["submitted_at"] = ""
    _write_jsonl(fixture["originals"] / "gemini.jsonl", fixture["gemini_rows"])
    prepared = _prepare_merge_inputs(tmp_path, fixture)
    _write_jsonl(prepared["gemini_corr"], [preserved])
    audit = _merge(tmp_path, fixture, prepared, output_dir=tmp_path / "merged-empty-time")
    merged = _load(tmp_path / "merged-empty-time" / "gemini.jsonl")
    assert merged[0]["submitted_at"] == ""
    assert audit["submitted_at_policy"] == "preserve_original_values"
    grok_placeholder = "由操作者按真实提交时间填写的 ISO-8601 UTC"
    for row in fixture["grok_rows"]:
        row["submitted_at"] = grok_placeholder
    _write_jsonl(fixture["originals"] / "grok.jsonl", fixture["grok_rows"])
    prepared = _prepare_merge_inputs(tmp_path, fixture)
    grok_corr = [_valid_correction(row, fixture["manifest"]) for row in fixture["grok_rows"]]
    _write_jsonl(prepared["grok_corr"], grok_corr)
    audit = _merge(tmp_path, fixture, prepared, output_dir=tmp_path / "merged-grok-placeholder")
    merged_grok = _load(tmp_path / "merged-grok-placeholder" / "grok.jsonl")
    assert all(row["submitted_at"] == grok_placeholder for row in merged_grok)
    inbox = fixture["inbox"]
    inbox.mkdir(parents=True, exist_ok=True)
    merged_root = tmp_path / "merged-grok-placeholder"
    for name in ("gemini.jsonl", "grok.jsonl", "correction_audit.json"):
        (inbox / name).write_bytes((merged_root / name).read_bytes())
    (inbox / "originals").mkdir(exist_ok=True)
    (inbox / "corrections").mkdir(exist_ok=True)
    for name in ("gemini.jsonl", "grok.jsonl"):
        (inbox / "originals" / name).write_bytes((merged_root / "originals" / name).read_bytes())
    for name in ("gemini_correction.jsonl", "grok_correction.jsonl"):
        (inbox / "corrections" / name).write_bytes((merged_root / "corrections" / name).read_bytes())
    pending = import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert pending["status"] == "PENDING"
    packet = _load(inbox / "chatgpt_packet.jsonl")
    packet_sha = pending["chatgpt_packet_sha256"]
    _write_jsonl(
        inbox / "chatgpt.jsonl",
        [_fill_hashes(_decision(item["row_key"], "chatgpt_web", "UNCLEAR"), fixture["manifest"], packet_sha) for item in packet],
    )
    imported = import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert imported["status"] == "IMPORTED"
    verified = verify_imported_batch(
        fixture["config"],
        tmp_path / "experiment_artifacts" / "reaudit",
        fixture["run_dir"],
        "batch-N",
    )
    assert verified["ok"] is True
    kept_gemini = _load(inbox / "gemini.jsonl")
    kept_grok = _load(inbox / "grok.jsonl")
    assert kept_gemini[0]["submitted_at"] == ""
    assert all(row["submitted_at"] == grok_placeholder for row in kept_grok)


def test_merge_refuses_to_overwrite_original_files(tmp_path):
    fixture = _complete_originals(tmp_path)
    prepared = _prepare_merge_inputs(tmp_path, fixture)
    with pytest.raises(ValueError, match="must not overwrite|must be separate"):
        _merge(tmp_path, fixture, prepared, output_dir=fixture["originals"])


def test_corrected_import_receipt_records_original_and_correction_shas(tmp_path):
    fixture = _complete_originals(tmp_path)
    prepared = _prepare_merge_inputs(tmp_path, fixture)
    audit = _merge(tmp_path, fixture, prepared)
    inbox = fixture["inbox"]
    inbox.mkdir(parents=True, exist_ok=True)
    for name in ("gemini.jsonl", "grok.jsonl", "correction_audit.json"):
        (inbox / name).write_bytes((tmp_path / "merged" / name).read_bytes())
    (inbox / "originals").mkdir()
    (inbox / "corrections").mkdir()
    for name in ("gemini.jsonl", "grok.jsonl"):
        (inbox / "originals" / name).write_bytes((tmp_path / "merged" / "originals" / name).read_bytes())
    for name in ("gemini_correction.jsonl", "grok_correction.jsonl"):
        (inbox / "corrections" / name).write_bytes((tmp_path / "merged" / "corrections" / name).read_bytes())
    pending = import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert pending["status"] == "PENDING"
    assert pending["correction_applied"] is True
    assert pending["original_submission_sha256"] == audit["original_submission_sha256"]
    assert pending["correction_return_sha256"] == audit["correction_return_sha256"]
    assert pending["merged_submission_sha256"] == audit["merged_submission_sha256"]
    assert pending["submission_sha256"]["gemini.jsonl"] == audit["merged_submission_sha256"]["gemini.jsonl"]
    packet = _load(inbox / "chatgpt_packet.jsonl")
    packet_sha = pending["chatgpt_packet_sha256"]
    chatgpt_rows = [
        _fill_hashes(_decision(item["row_key"], "chatgpt_web", "UNCLEAR"), fixture["manifest"], packet_sha)
        for item in packet
    ]
    _write_jsonl(inbox / "chatgpt.jsonl", chatgpt_rows)
    imported = import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert imported["status"] == "IMPORTED"
    assert imported["correction_applied"] is True
    assert imported["original_submission_sha256"]["gemini.jsonl"] == sha_file(fixture["originals"] / "gemini.jsonl")
    assert imported["correction_prompt_sha256"]["grok_cursor_ask"] == sha_file(prepared["grok_prompt"])
    assert imported["correction_package_sha256"]["grok_correction.zip"] == sha_file(prepared["grok_zip"])
    verified = verify_imported_batch(
        fixture["config"],
        tmp_path / "experiment_artifacts" / "reaudit",
        fixture["run_dir"],
        "batch-N",
    )
    assert verified["ok"] is True
    ledger = json.loads((tmp_path / "experiment_artifacts" / "reaudit" / "imported" / "batch-N.json").read_text(encoding="utf-8"))
    assert ledger["correction_applied"] is True
    assert ledger["original_submission_sha256"] == imported["original_submission_sha256"]
    assert sha_file(fixture["originals"] / "gemini.jsonl") == audit["original_submission_sha256"]["gemini.jsonl"]


def test_inbox_corrections_without_audit_fail_closed(tmp_path):
    fixture = _complete_originals(tmp_path)
    inbox = fixture["inbox"]
    inbox.mkdir(parents=True, exist_ok=True)
    _write_jsonl(inbox / "gemini.jsonl", fixture["gemini_rows"])
    _write_jsonl(inbox / "grok.jsonl", fixture["grok_rows"])
    (inbox / "corrections").mkdir()
    with pytest.raises(ValueError, match="correction_audit"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


@pytest.mark.skipif(not CORRECTIONS.is_dir(), reason="inner-dev-H correction packages are absent")
def test_real_inner_dev_h_packages_lock_one_gemini_and_eight_grok_rows():
    report = inspect_correction_packages(
        original_gemini=ROOT / "gemini.jsonl",
        original_grok=ROOT / "grok.jsonl",
        gemini_package_manifest=CORRECTIONS / "gemini" / "package_manifest.json",
        grok_package_manifest=CORRECTIONS / "grok" / "package_manifest.json",
        gemini_correction_prompt=CORRECTIONS / "gemini" / "gemini_span_correction.md",
        grok_correction_prompt=CORRECTIONS / "grok" / "grok_span_correction.md",
        gemini_package_zip=CORRECTIONS / "gemini" / "gemini_correction.zip",
        grok_package_zip=CORRECTIONS / "grok" / "grok_correction.zip",
        batch_manifest=PRIVATE / "outbox" / "inner-dev-H" / "manifest.json",
        gemini_queue=PRIVATE / "outbox" / "inner-dev-H" / "gemini_queue.jsonl",
        grok_queue=PRIVATE / "outbox" / "inner-dev-H" / "grok_queue.jsonl",
    )
    assert report["ok"] is True, report["reasons"]
    assert report["gemini_n_rows"] == 1
    assert report["grok_n_rows"] == 8
    assert report["original_submission_sha256"]["gemini.jsonl"] == "57c1a138966a936b2f7a2d9ed15cba86f7a0f5c1deb7935decc72bbeeca1bfd9"
    assert report["original_submission_sha256"]["grok.jsonl"] == "ac695b3144f050f4880c586181c5ef7d8197578ce72bbfed41cd8dae30f4ccb6"
