import json
import zipfile
from pathlib import Path

import pytest

from gmem.experiment.review import import_batch, preflight_grok_only_import, sha_file, verify_imported_batch
from gmem.experiment.review_correction_grok import (
    INBOX_CORRECTION_DIRNAME,
    INBOX_CORRECTION_RETURN_FILENAME,
    INBOX_ORIGINAL_FILENAME,
    INBOX_PACKAGE_ZIP_FILENAME,
    candidate_filename,
    merge_grok_only_correction_batch,
)
from test_v3_review import _config, _decision, _export_n, _fill_hashes, _row, _write_jsonl
from test_v3_review_correction import _complete_originals, _merge, _prepare_merge_inputs

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "experiment_artifacts" / "v3_pilot42_reaudit_grok01"
RUN_DIR = PACKAGE / "runs" / "v3_pilot42_reaudit_grok01"
PLACEHOLDER = "由操作者按真实提交时间填写的 ISO-8601 UTC"
FORMAL_PROMPT = PACKAGE / "review_prompts" / "grok_secondary.md"


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _grok_only_originals(tmp_path, n_rows=15):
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
        "inbox": tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N",
        "private": tmp_path / "experiment_artifacts" / "reaudit",
    }


def _write_package(tmp_path, fixture, keys):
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
    return pkg, prompt, zip_path


def _prepare_merge(tmp_path, fixture):
    keys = [row["row_key"] for row in fixture["grok_rows"][:2]]
    pkg, prompt, zip_path = _write_package(tmp_path, fixture, keys)
    correction = tmp_path / "grok_correction.jsonl"
    revised = []
    for row in fixture["grok_rows"][:2]:
        item = dict(row)
        item["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 1}]]
        revised.append(_fill_hashes(item, fixture["manifest"]))
    _write_jsonl(correction, revised)
    output_dir = tmp_path / "merged_candidate"
    audit = merge_grok_only_correction_batch(
        original_gemini=fixture["originals"] / "gemini.jsonl",
        original_grok=fixture["originals"] / "grok.jsonl",
        grok_correction=correction,
        grok_package_manifest=pkg / "package_manifest.json",
        grok_correction_prompt=prompt,
        grok_package_zip=zip_path,
        batch_manifest=fixture["outbox"] / "manifest.json",
        gemini_queue=fixture["outbox"] / "gemini_queue.jsonl",
        grok_queue=fixture["outbox"] / "grok_queue.jsonl",
        formal_prompt=FORMAL_PROMPT,
        output_dir=output_dir,
        expected_n_rows=2,
        expected_row_keys=keys,
    )
    return {
        "keys": keys,
        "pkg": pkg,
        "prompt": prompt,
        "zip": zip_path,
        "correction": correction,
        "output_dir": output_dir,
        "audit": audit,
        "candidate": output_dir / candidate_filename(fixture["manifest"]["batch_id"]),
    }


def _stage_inbox(fixture, prepared):
    inbox = fixture["inbox"]
    inbox.mkdir(parents=True, exist_ok=True)
    (inbox / "gemini.jsonl").write_bytes((fixture["originals"] / "gemini.jsonl").read_bytes())
    (inbox / "grok.jsonl").write_bytes(prepared["candidate"].read_bytes())
    corr = inbox / INBOX_CORRECTION_DIRNAME
    corr.mkdir()
    (corr / "merge_audit.json").write_bytes((prepared["output_dir"] / "merge_audit.json").read_bytes())
    (corr / "merge_manifest.json").write_bytes((prepared["output_dir"] / "merge_manifest.json").read_bytes())
    (corr / INBOX_ORIGINAL_FILENAME).write_bytes((fixture["originals"] / "grok.jsonl").read_bytes())
    (corr / INBOX_CORRECTION_RETURN_FILENAME).write_bytes(prepared["correction"].read_bytes())
    (corr / INBOX_PACKAGE_ZIP_FILENAME).write_bytes(prepared["zip"].read_bytes())
    return corr


def _ready(tmp_path):
    fixture = _grok_only_originals(tmp_path)
    prepared = _prepare_merge(tmp_path, fixture)
    corr = _stage_inbox(fixture, prepared)
    fixture.update(prepared)
    fixture["corr"] = corr
    return fixture


def _import_chatgpt(fixture):
    pending = import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    packet = _load(fixture["inbox"] / "chatgpt_packet.jsonl")
    packet_sha = pending["chatgpt_packet_sha256"]
    _write_jsonl(
        fixture["inbox"] / "chatgpt.jsonl",
        [_fill_hashes(_decision(item["row_key"], "chatgpt_web", "UNCLEAR"), fixture["manifest"], packet_sha) for item in packet],
    )
    return import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_grok_only_audit_imports_without_gemini_correction_package(tmp_path):
    fixture = _ready(tmp_path)
    original_gemini_sha = sha_file(fixture["originals"] / "gemini.jsonl")
    original_grok_sha = sha_file(fixture["originals"] / "grok.jsonl")
    original_lines = (fixture["originals"] / "grok.jsonl").read_text(encoding="utf-8").splitlines()
    imported = _import_chatgpt(fixture)
    merged_lines = (fixture["inbox"] / "grok.jsonl").read_text(encoding="utf-8").splitlines()
    merged_rows = _load(fixture["inbox"] / "grok.jsonl")
    correction_rows = _load(fixture["correction"])
    assert imported["status"] == "IMPORTED"
    assert imported["grok_only_correction_applied"] is True
    assert "correction_applied" not in imported
    assert imported["grok_only_original_submission_sha256"]["gemini.jsonl"] == original_gemini_sha
    assert imported["grok_only_original_submission_sha256"]["grok.jsonl"] == original_grok_sha
    assert imported["grok_only_correction_return_sha256"] == sha_file(fixture["correction"])
    assert imported["grok_only_merged_submission_sha256"] == sha_file(fixture["inbox"] / "grok.jsonl")
    assert imported["submission_sha256"]["grok.jsonl"] == imported["grok_only_merged_submission_sha256"]
    assert imported["submission_sha256"]["gemini.jsonl"] == original_gemini_sha
    assert imported["grok_only_revised_row_keys"] == fixture["keys"]
    assert imported["prompt_sha256"]["grok_cursor_ask"] == fixture["manifest"]["prompt_sha256"]["grok_cursor_ask"]
    assert imported["grok_only_correction_prompt_sha256"] != imported["prompt_sha256"]["grok_cursor_ask"]
    assert merged_rows[0] == correction_rows[0]
    assert merged_rows[1] == correction_rows[1]
    assert merged_lines[2:] == original_lines[2:]
    assert all(row["submitted_at"] == PLACEHOLDER for row in merged_rows)
    assert all(row["round"] == 1 for row in merged_rows)
    ledger = json.loads((fixture["private"] / "imported" / "batch-N.json").read_text(encoding="utf-8"))
    for field in (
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
    ):
        assert ledger[field] == imported[field]
    verified = verify_imported_batch(fixture["config"], fixture["private"], fixture["run_dir"], "batch-N")
    assert verified["ok"] is True
    assert sha_file(fixture["originals"] / "gemini.jsonl") == original_gemini_sha
    assert sha_file(fixture["originals"] / "grok.jsonl") == original_grok_sha
    assert not (fixture["inbox"] / "correction_audit.json").exists()
    assert not (fixture["inbox"] / "corrections").exists()


def test_grok_only_import_rejects_sha_audit_manifest_and_span_failures(tmp_path):
    fixture = _ready(tmp_path)
    original = fixture["corr"] / INBOX_ORIGINAL_FILENAME
    original.write_bytes(original.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="original Grok submission SHA mismatch|blank line"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    fixture = _ready(tmp_path / "corr")
    (fixture["corr"] / INBOX_CORRECTION_RETURN_FILENAME).write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="correction return SHA mismatch|missing"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    fixture = _ready(tmp_path / "cand")
    (fixture["inbox"] / "grok.jsonl").write_bytes((fixture["originals"] / "grok.jsonl").read_bytes())
    with pytest.raises(ValueError, match="merged Grok candidate SHA mismatch|out of range|not the audited"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    fixture = _ready(tmp_path / "audit")
    (fixture["corr"] / "merge_audit.json").unlink()
    with pytest.raises(ValueError, match="missing"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    fixture = _ready(tmp_path / "manifest")
    payload = json.loads((fixture["corr"] / "merge_manifest.json").read_text(encoding="utf-8"))
    payload["output_sha256"]["merge_audit.json"] = "0" * 64
    (fixture["corr"] / "merge_manifest.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="merge manifest audit SHA mismatch"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    fixture = _ready(tmp_path / "span")
    rows = _load(fixture["correction"])
    rows[0]["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 99}]]
    _write_jsonl(fixture["correction"], rows)
    (fixture["corr"] / INBOX_CORRECTION_RETURN_FILENAME).write_bytes(fixture["correction"].read_bytes())
    with pytest.raises(ValueError, match="correction return SHA mismatch|out of range"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_dual_correction_and_plain_import_remain_unchanged(tmp_path):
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
    packet = _load(inbox / "chatgpt_packet.jsonl")
    _write_jsonl(
        inbox / "chatgpt.jsonl",
        [_fill_hashes(_decision(item["row_key"], "chatgpt_web", "UNCLEAR"), fixture["manifest"], pending["chatgpt_packet_sha256"]) for item in packet],
    )
    imported = import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert imported["status"] == "IMPORTED"
    assert imported["correction_applied"] is True
    assert "grok_only_correction_applied" not in imported
    verified = verify_imported_batch(
        fixture["config"],
        tmp_path / "experiment_artifacts" / "reaudit",
        fixture["run_dir"],
        "batch-N",
    )
    assert verified["ok"] is True
    assert audit["correction_applied"] is True

    plain = tmp_path / "plain"
    rows = [_row(uid=f"p{i}", group=f"p{i}") for i in range(5)]
    config, run_dir, _receipt, manifest, outbox = _export_n(plain, rows)
    inbox = plain / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    gemini_queue = _load(outbox / "gemini_queue.jsonl")
    grok_queue = _load(outbox / "grok_queue.jsonl")
    _write_jsonl(inbox / "gemini.jsonl", [_fill_hashes(_decision(item["row_key"], "gemini_web"), manifest) for item in gemini_queue])
    _write_jsonl(inbox / "grok.jsonl", [_fill_hashes(_decision(item["row_key"], "grok_cursor_ask"), manifest) for item in grok_queue])
    pending = import_batch(config, "reaudit", run_dir, "batch-N")
    packet = _load(inbox / "chatgpt_packet.jsonl")
    _write_jsonl(
        inbox / "chatgpt.jsonl",
        [_fill_hashes(_decision(item["row_key"], "chatgpt_web", "UNCLEAR"), manifest, pending["chatgpt_packet_sha256"]) for item in packet],
    )
    imported = import_batch(config, "reaudit", run_dir, "batch-N")
    assert imported["status"] == "IMPORTED"
    assert "correction_applied" not in imported
    assert "grok_only_correction_applied" not in imported
    verified = verify_imported_batch(config, plain / "experiment_artifacts" / "reaudit", run_dir, "batch-N")
    assert verified["ok"] is True


def test_grok_only_cannot_be_combined_with_dual_correction(tmp_path):
    fixture = _ready(tmp_path)
    (fixture["inbox"] / "correction_audit.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="must not be combined"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_preflight_grok_only_import_is_read_only(tmp_path):
    fixture = _grok_only_originals(tmp_path)
    prepared = _prepare_merge(tmp_path, fixture)
    inbox = fixture["inbox"]
    receipt = fixture["run_dir"] / "review_receipts" / "batch-N.json"
    before_receipt = receipt.read_bytes() if receipt.is_file() else None
    report = preflight_grok_only_import(
        fixture["config"],
        "reaudit",
        fixture["run_dir"],
        "batch-N",
        original_gemini=fixture["originals"] / "gemini.jsonl",
        original_grok=fixture["originals"] / "grok.jsonl",
        correction_return=prepared["correction"],
        candidate_path=prepared["candidate"],
        merge_audit_root=prepared["output_dir"],
        correction_zip=prepared["zip"],
        correction_prompt=prepared["prompt"],
        package_manifest=prepared["pkg"] / "package_manifest.json",
    )
    assert report["ok"] is True
    assert report["n_gemini"] == len(fixture["gemini_rows"])
    assert report["n_grok"] == len(fixture["grok_rows"])
    assert report["n_revised"] == 2
    assert report["n_retained"] == len(fixture["grok_rows"]) - 2
    assert report["n_chatgpt"] == 0
    assert report["duplicate_row_key"] == 0
    assert report["missing_row_key"] == 0
    assert report["submitted_at_preserved"] is True
    assert report["chatgpt_packet_present"] is False
    assert not (inbox / "gemini.jsonl").exists()
    assert not (inbox / "chatgpt_packet.jsonl").exists()
    if before_receipt is None:
        assert not receipt.exists()
    else:
        assert receipt.read_bytes() == before_receipt
    assert not (fixture["private"] / "imported" / "batch-N.json").exists()


@pytest.mark.skipif(
    (not (PRIVATE / "corrections" / "inner-dev-D" / "grok" / "merged_candidate").is_dir())
    or json.loads((RUN_DIR / "review_receipts" / "inner-dev-D.json").read_text(encoding="utf-8")).get("status") == "IMPORTED",
    reason="inner-dev-D candidate is absent or the batch is already imported",
)
def test_real_inner_dev_d_grok_only_preflight_is_read_only():
    config = _config(ROOT, PACKAGE)
    corr = PRIVATE / "corrections" / "inner-dev-D" / "grok"
    protected = {
        ROOT / "Save_temporarily" / "gemini.jsonl": "cf6299e8539f376eff0555708b5977dba78ccc325d0451d19a64465717a6bcd3",
        ROOT / "Save_temporarily" / "grok.jsonl": "87717a6c76d33f26e71518800b5a9a29a897f9ab9ec355b127d2f128427164b2",
        corr / "returned" / "grok_correction.jsonl": "ceb518d07569703ea44d325b19a929ea293bad77b0290f156bd0e9d6d4d774cf",
        corr / "merged_candidate" / "grok_inner-dev-D_corrected_candidate.jsonl": "2b50d9a9c36ec6e298b55de3f4573926c8c69c87c2cde5d50f79b327845b3bd0",
        corr / "merged_candidate" / "merge_audit.json": "84ae73b4030f8f4ca1edab531d8cdcbe0e8ad208aa5ac345b432d3deaccd7506",
        corr / "merged_candidate" / "merge_manifest.json": "e9727bcb0bddf16ca7d99d06604434201222a604dd1b32cd9c24b667f74163fb",
        RUN_DIR / "review_receipts" / "inner-dev-D.json": "5c3c43afd8f910d832fec67187719b246b09428d5ecc89f55e775e15b6ff193a",
        RUN_DIR / "decisions" / "G0.json": "04f72bc448e697ce056cd4fcbdfb0b94cab51e8eb7154aa5cb932911d5782e9f",
        PRIVATE / "imported" / "inner-dev-H.json": "5c715007c9667f8ee8091bcdb1053e70edc13c07142f4a6a66753c9c1e919e2e",
    }
    before = {path: path.read_bytes() for path in protected}
    report = preflight_grok_only_import(
        config,
        "v3_pilot42_reaudit_grok01",
        RUN_DIR,
        "inner-dev-D",
        original_gemini=ROOT / "Save_temporarily" / "gemini.jsonl",
        original_grok=ROOT / "Save_temporarily" / "grok.jsonl",
        correction_return=corr / "returned" / "grok_correction.jsonl",
        candidate_path=corr / "merged_candidate" / "grok_inner-dev-D_corrected_candidate.jsonl",
        merge_audit_root=corr / "merged_candidate",
        correction_zip=corr / "grok_correction.zip",
        correction_prompt=corr / "grok_span_correction.md",
        package_manifest=corr / "package_manifest.json",
    )
    assert report["ok"] is True
    assert report["n_gemini"] == 156
    assert report["n_grok"] == 19
    assert report["n_revised"] == 2
    assert report["n_retained"] == 17
    assert report["n_chatgpt"] == 0
    assert report["duplicate_row_key"] == 0
    assert report["missing_row_key"] == 0
    assert report["submitted_at_preserved"] is True
    assert report["chatgpt_packet_present"] is False
    assert report["correction_prompt_sha256"] == "b1d327b1a717566e90fda8c1e344ce4438c79f6dfea992f12a81309a62d965ed"
    assert report["formal_prompt_sha256"]["grok_cursor_ask"] == "bc63077108f79767e605d222432de7f9e36fff4f09235b7dad5f52551c7501ab"
    checked_h = verify_imported_batch(config, PRIVATE, RUN_DIR, "inner-dev-H")
    assert checked_h["ok"] is True
    for path, digest in protected.items():
        assert sha_file(path) == digest
        assert path.read_bytes() == before[path]
    assert list((PRIVATE / "inbox" / "inner-dev-D").iterdir()) == []
    receipt = json.loads((RUN_DIR / "review_receipts" / "inner-dev-D.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "PENDING"
