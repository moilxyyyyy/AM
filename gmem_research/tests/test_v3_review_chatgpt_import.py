import json
import shutil
import zipfile
from pathlib import Path

import pytest

from gmem.experiment.review import (
    import_batch,
    preflight_chatgpt_round2_import,
    sha_file,
    verify_imported_batch,
)
from gmem.experiment.review_correction_chatgpt import (
    CANDIDATE_FILENAME,
    INBOX_CORRECTION_DIRNAME,
    INBOX_CORRECTION_RETURN_FILENAME,
    INBOX_ORIGINAL_FILENAME,
    INBOX_PACKAGE_ZIP_FILENAME,
    merge_chatgpt_round2_batch,
)
from test_v3_review import _config, _decision, _export_n, _fill_hashes, _project_private, _row, _write_jsonl

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "private_reviews" / "v3_pilot42_reaudit_grok01"
RUN_DIR = PACKAGE / "runs" / "v3_pilot42_reaudit_grok01"
CHATGPT_CORR = PRIVATE / "corrections" / "inner-dev-H" / "chatgpt"
CANDIDATE = CHATGPT_CORR / "merged_candidate" / CANDIDATE_FILENAME


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _chatgpt_row(key, manifest, packet_sha, submitted_at="2026-12-22T02:42:12Z", end=1, **overrides):
    row = {
        "row_key": key,
        "decision": "YES",
        "reason": "direct",
        "support_paths": [[{"ref": "N:000000", "begin": 0, "end": end}]],
        "scope": "personal",
        "dependency": "unknown",
        "reviewer": "chatgpt_web",
        "reviewer_role": "adjudicator",
        "model_version": "GPT-6",
        "prompt_sha256": manifest["prompt_sha256"]["chatgpt_web"],
        "queue_sha256": manifest["reviewer_queue_sha256"]["chatgpt_web"],
        "packet_sha256": packet_sha,
        "round": 2,
        "submitted_at": submitted_at,
        "adjudication_note": "Independently rechecked the visible evidence and A/B paths.",
    }
    row.update(overrides)
    return row


def _write_gemini_grok(inbox: Path, manifest: dict, outbox: Path) -> list[str]:
    _write_jsonl(
        inbox / "gemini.jsonl",
        [_fill_hashes(_decision(key, "gemini_web"), manifest) for key in manifest["ordered_row_keys"]],
    )
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    grok_keys = [key for key in manifest["ordered_row_keys"] if row_groups[key] in set(manifest["double_review_groups"])]
    _write_jsonl(
        inbox / "grok.jsonl",
        [_fill_hashes(_decision(key, "grok_cursor_ask"), manifest) for key in grok_keys],
    )
    return grok_keys


def _prepare_packet(tmp_path, n_groups=10):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(n_groups)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    inbox = tmp_path / "private_reviews" / "reaudit" / "inbox" / "batch-N"
    grok_keys = _write_gemini_grok(inbox, manifest, outbox)
    pending = import_batch(config, "reaudit", run_dir, "batch-N")
    packet = _load(inbox / "chatgpt_packet.jsonl")
    return {
        "config": config,
        "run_dir": run_dir,
        "manifest": manifest,
        "outbox": outbox,
        "inbox": inbox,
        "pending": pending,
        "packet": packet,
        "packet_sha": pending["chatgpt_packet_sha256"],
        "grok_keys": grok_keys,
        "private": tmp_path / "private_reviews" / "reaudit",
    }


def _stage_corrected_chatgpt(tmp_path, fixture, n_correction=1):
    packet = fixture["packet"]
    keys = [row["row_key"] for row in packet]
    original_rows = [
        _chatgpt_row(key, fixture["manifest"], fixture["packet_sha"], submitted_at=f"2026-12-22T02:4{i}:12Z")
        for i, key in enumerate(keys)
    ]
    correction_keys = keys[:n_correction]
    correction_rows = [
        _chatgpt_row(
            key,
            fixture["manifest"],
            fixture["packet_sha"],
            submitted_at=original_rows[i]["submitted_at"],
            end=2,
        )
        for i, key in enumerate(correction_keys)
    ]
    work = tmp_path / "chatgpt_round2"
    work.mkdir()
    original = work / "original.jsonl"
    correction = work / "chatgpt_correction.jsonl"
    _write_jsonl(original, original_rows)
    _write_jsonl(correction, correction_rows)
    formal_prompt = PACKAGE / "review_prompts" / "chatgpt_adjudication.md"
    correction_prompt = work / "chatgpt_correction.md"
    correction_prompt.write_text("chatgpt correction prompt\n", encoding="utf-8")
    correction_queue = work / "correction_queue.jsonl"
    original_subset = work / "original_submission.jsonl"
    _write_jsonl(correction_queue, [{"row_key": key} for key in correction_keys])
    _write_jsonl(original_subset, original_rows[:n_correction])
    zip_path = work / "chatgpt_correction.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.write(correction_prompt, correction_prompt.name)
        archive.write(correction_queue, correction_queue.name)
        archive.write(original_subset, original_subset.name)
    package = {
        "reviewer": "chatgpt_web",
        "reviewer_role": "adjudicator",
        "n_rows": n_correction,
        "row_keys": correction_keys,
        "correction_prompt_sha256": sha_file(correction_prompt),
        "original_prompt_sha256": sha_file(formal_prompt),
        "original_complete_submission_sha256": sha_file(original),
        "original_packet_sha256": fixture["packet_sha"],
        "manifest_sha256": sha_file(fixture["outbox"] / "manifest.json"),
        "correction_queue_sha256": sha_file(correction_queue),
        "original_subset_sha256": sha_file(original_subset),
        "import_round_must_remain": 2,
        "import_model_version_must_remain": "GPT-6",
        "import_prompt_sha256_must_remain": fixture["manifest"]["prompt_sha256"]["chatgpt_web"],
        "import_queue_sha256_must_remain": fixture["manifest"]["reviewer_queue_sha256"]["chatgpt_web"],
        "import_packet_sha256_must_remain": fixture["packet_sha"],
    }
    package_manifest = work / "package_manifest.json"
    package_manifest.write_text(json.dumps(package), encoding="utf-8")
    output_dir = work / "merged_candidate"
    audit = merge_chatgpt_round2_batch(
        original_chatgpt=original,
        correction_return=correction,
        package_manifest=package_manifest,
        correction_prompt=correction_prompt,
        package_zip=zip_path,
        batch_manifest=fixture["outbox"] / "manifest.json",
        packet=fixture["inbox"] / "chatgpt_packet.jsonl",
        packet_meta=fixture["inbox"] / "chatgpt_packet_meta.json",
        formal_prompt=formal_prompt,
        correction_queue=correction_queue,
        original_subset=original_subset,
        output_dir=output_dir,
        expected_n_rows=n_correction,
    )
    inbox = fixture["inbox"]
    corr = inbox / INBOX_CORRECTION_DIRNAME
    corr.mkdir()
    (inbox / "chatgpt.jsonl").write_bytes((output_dir / CANDIDATE_FILENAME).read_bytes())
    (corr / "merge_audit.json").write_bytes((output_dir / "merge_audit.json").read_bytes())
    (corr / "merge_manifest.json").write_bytes((output_dir / "merge_manifest.json").read_bytes())
    (corr / INBOX_ORIGINAL_FILENAME).write_bytes(original.read_bytes())
    (corr / INBOX_CORRECTION_RETURN_FILENAME).write_bytes(correction.read_bytes())
    (corr / INBOX_PACKAGE_ZIP_FILENAME).write_bytes(zip_path.read_bytes())
    fixture.update(
        {
            "audit": audit,
            "original_rows": original_rows,
            "correction_rows": correction_rows,
            "correction_keys": correction_keys,
            "keys": keys,
            "corr": corr,
            "candidate": output_dir / CANDIDATE_FILENAME,
            "original": original,
            "correction_return": correction,
            "correction_prompt": correction_prompt,
            "package_zip": zip_path,
            "merge_root": output_dir,
        }
    )
    return fixture


def _corrected_ready(tmp_path, n_groups=10, n_correction=1):
    fixture = _prepare_packet(tmp_path, n_groups=n_groups)
    return _stage_corrected_chatgpt(tmp_path, fixture, n_correction=n_correction)


def test_chatgpt_round2_correction_audit_imports_and_verifies(tmp_path):
    fixture = _corrected_ready(tmp_path)
    imported = import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert imported["status"] == "IMPORTED"
    assert imported["chatgpt_correction_applied"] is True
    assert imported["chatgpt_original_submission_sha256"] == fixture["audit"]["original_submission_sha256"]
    assert imported["chatgpt_correction_return_sha256"] == fixture["audit"]["correction_return_sha256"]
    assert imported["chatgpt_merged_submission_sha256"] == sha_file(fixture["inbox"] / "chatgpt.jsonl")
    assert imported["submission_sha256"]["chatgpt.jsonl"] == imported["chatgpt_merged_submission_sha256"]
    assert imported["prompt_sha256"]["chatgpt_web"] == fixture["manifest"]["prompt_sha256"]["chatgpt_web"]
    assert imported["chatgpt_correction_prompt_sha256"] != imported["prompt_sha256"]["chatgpt_web"]
    assert imported["chatgpt_revised_row_keys"] == fixture["correction_keys"]
    ledger = json.loads((fixture["private"] / "imported" / "batch-N.json").read_text(encoding="utf-8"))
    assert ledger["chatgpt_correction_applied"] is True
    assert ledger["chatgpt_merge_audit_sha256"] == imported["chatgpt_merge_audit_sha256"]
    checked = verify_imported_batch(fixture["config"], fixture["private"], fixture["run_dir"], "batch-N")
    assert checked["ok"] is True
    assert imported["reviewer_counts"]["chatgpt_web"] == len(fixture["keys"])


def test_original_submission_sha_mismatch_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    path = fixture["corr"] / INBOX_ORIGINAL_FILENAME
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="original ChatGPT submission SHA mismatch"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_correction_return_sha_mismatch_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    path = fixture["corr"] / INBOX_CORRECTION_RETURN_FILENAME
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="correction return SHA mismatch"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_candidate_sha_mismatch_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    path = fixture["inbox"] / "chatgpt.jsonl"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="merged ChatGPT candidate SHA mismatch|not the audited merged"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_correction_prompt_sha_mismatch_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    audit_path = fixture["corr"] / "merge_audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    audit["correction_prompt_sha256"] = "0" * 64
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    with pytest.raises(ValueError, match="correction prompt SHA mismatch|merge manifest audit SHA mismatch"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_correction_zip_sha_mismatch_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    path = fixture["corr"] / INBOX_PACKAGE_ZIP_FILENAME
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="correction package SHA mismatch"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_tampered_merge_audit_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    path = fixture["corr"] / "merge_audit.json"
    audit = json.loads(path.read_text(encoding="utf-8"))
    audit["n_retained_rows"] = 99
    path.write_text(json.dumps(audit), encoding="utf-8")
    with pytest.raises(ValueError, match="retained row count mismatch|merge manifest audit SHA mismatch"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_tampered_merge_manifest_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    path = fixture["corr"] / "merge_manifest.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["output_sha256"][CANDIDATE_FILENAME] = "0" * 64
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="merge manifest candidate SHA mismatch"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_missing_revised_row_key_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    path = fixture["corr"] / "merge_audit.json"
    audit = json.loads(path.read_text(encoding="utf-8"))
    audit["revised_row_keys"] = []
    path.write_text(json.dumps(audit), encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete|revised row count mismatch|merge manifest audit SHA mismatch"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_retained_row_rewrite_fails(tmp_path):
    fixture = _corrected_ready(tmp_path, n_groups=10, n_correction=1)
    assert len(fixture["keys"]) >= 2
    assert fixture["audit"]["n_retained_rows"] >= 1
    rows = _load(fixture["inbox"] / "chatgpt.jsonl")
    rows[-1]["adjudication_note"] = "rewritten retained row"
    _write_jsonl(fixture["inbox"] / "chatgpt.jsonl", rows)
    with pytest.raises(ValueError, match="merged ChatGPT candidate SHA mismatch|unrevised row|does not match"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_receipt_ledger_chatgpt_sha_mismatch_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    ledger_path = fixture["private"] / "imported" / "batch-N.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    ledger["chatgpt_merged_submission_sha256"] = "0" * 64
    ledger_path.write_text(json.dumps(ledger), encoding="utf-8")
    checked = verify_imported_batch(fixture["config"], fixture["private"], fixture["run_dir"], "batch-N")
    assert checked["ok"] is False
    assert "chatgpt_merged_submission_sha256" in checked["reason"]


def test_modified_chatgpt_packet_fails_closed(tmp_path):
    fixture = _prepare_packet(tmp_path)
    packet = fixture["inbox"] / "chatgpt_packet.jsonl"
    original = packet.read_bytes()
    packet.write_bytes(original + b"\n")
    with pytest.raises(ValueError, match="existing ChatGPT packet does not match"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert packet.read_bytes() == original + b"\n"


def test_chatgpt_support_paths_use_packet_evidence(tmp_path):
    fixture = _prepare_packet(tmp_path)
    rows = [
        _chatgpt_row(item["row_key"], fixture["manifest"], fixture["packet_sha"], end=1)
        for item in fixture["packet"]
    ]
    rows[0]["support_paths"] = [[{"ref": "H:000000", "begin": 0, "end": 1}]]
    _write_jsonl(fixture["inbox"] / "chatgpt.jsonl", rows)
    with pytest.raises(ValueError, match="not visible|another view"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_chatgpt_model_version_mismatch_fails(tmp_path):
    fixture = _corrected_ready(tmp_path)
    rows = _load(fixture["inbox"] / "chatgpt.jsonl")
    rows[0]["model_version"] = "web-ui-label"
    _write_jsonl(fixture["inbox"] / "chatgpt.jsonl", rows)
    with pytest.raises(ValueError, match="GPT-6|merged ChatGPT candidate SHA mismatch|does not match"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")


def test_existing_correct_packet_is_not_rewritten(tmp_path):
    fixture = _prepare_packet(tmp_path)
    packet = fixture["inbox"] / "chatgpt_packet.jsonl"
    meta = fixture["inbox"] / "chatgpt_packet_meta.json"
    zip_path = fixture["outbox"] / "chatgpt.zip"
    before = {
        "packet": packet.read_bytes(),
        "meta": meta.read_bytes(),
        "zip": zip_path.read_bytes(),
        "packet_mtime": packet.stat().st_mtime_ns,
        "meta_mtime": meta.stat().st_mtime_ns,
        "zip_mtime": zip_path.stat().st_mtime_ns,
    }
    pending = import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert pending["status"] == "PENDING"
    assert packet.read_bytes() == before["packet"]
    assert meta.read_bytes() == before["meta"]
    assert zip_path.read_bytes() == before["zip"]
    assert packet.stat().st_mtime_ns == before["packet_mtime"]
    assert meta.stat().st_mtime_ns == before["meta_mtime"]
    assert zip_path.stat().st_mtime_ns == before["zip_mtime"]


def test_existing_incorrect_packet_fails_closed_without_overwrite(tmp_path):
    fixture = _prepare_packet(tmp_path)
    packet = fixture["inbox"] / "chatgpt_packet.jsonl"
    tampered = packet.read_text(encoding="utf-8").replace("I like tea", "I like coffee", 1)
    packet.write_text(tampered, encoding="utf-8")
    with pytest.raises(ValueError, match="existing ChatGPT packet does not match"):
        import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert packet.read_text(encoding="utf-8") == tampered


def test_gemini_grok_correction_audit_unaffected(tmp_path):
    from test_v3_review_correction import _complete_originals, _merge, _prepare_merge_inputs

    fixture = _complete_originals(tmp_path)
    prepared = _prepare_merge_inputs(tmp_path, fixture)
    _merge(tmp_path, fixture, prepared)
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
    assert "chatgpt_correction_applied" not in pending
    packet = _load(inbox / "chatgpt_packet.jsonl")
    _write_jsonl(
        inbox / "chatgpt.jsonl",
        [_fill_hashes(_decision(item["row_key"], "chatgpt_web", "UNCLEAR"), fixture["manifest"], pending["chatgpt_packet_sha256"]) for item in packet],
    )
    imported = import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    assert imported["status"] == "IMPORTED"
    assert imported["correction_applied"] is True
    assert imported.get("chatgpt_correction_applied") is not True
    checked = verify_imported_batch(
        fixture["config"],
        tmp_path / "private_reviews" / "reaudit",
        fixture["run_dir"],
        "batch-N",
    )
    assert checked["ok"] is True


def test_historical_pending_receipt_stays_compatible(tmp_path):
    fixture = _prepare_packet(tmp_path)
    receipt_path = fixture["run_dir"] / "review_receipts" / "batch-N.json"
    ledger_path = fixture["private"] / "imported" / "batch-N.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    assert receipt["status"] == "PENDING"
    assert "chatgpt_correction_applied" not in receipt
    assert "chatgpt_correction_applied" not in ledger
    checked = verify_imported_batch(fixture["config"], fixture["private"], fixture["run_dir"], "batch-N")
    assert checked["ok"] is False
    assert checked["reason"] == "pending"


def test_verify_imported_batch_requires_chatgpt_audit_chain(tmp_path):
    fixture = _corrected_ready(tmp_path)
    import_batch(fixture["config"], "reaudit", fixture["run_dir"], "batch-N")
    shutil.rmtree(fixture["corr"])
    checked = verify_imported_batch(fixture["config"], fixture["private"], fixture["run_dir"], "batch-N")
    assert checked["ok"] is False
    assert "ChatGPT correction" in checked["reason"] or "presence mismatch" in checked["reason"]


def test_single_batch_import_does_not_touch_other_batches(tmp_path):
    _project_private(tmp_path)
    config = _config(tmp_path)
    run_dir = tmp_path / "run"
    from gmem.experiment.review import export_view_batch

    rows_a = [_row(uid=f"a{i}", group=f"ga{i}") for i in range(5)]
    rows_b = [_row(uid=f"b{i}", group=f"gb{i}") for i in range(5)]
    export_view_batch(config, "reaudit", run_dir, "batch", "N", rows_a, "dev", [f"ga{i}" for i in range(5)])
    export_view_batch(config, "reaudit", run_dir, "other", "N", rows_b, "dev", [f"gb{i}" for i in range(5)])
    private = tmp_path / "private_reviews" / "reaudit"
    inbox_a = private / "inbox" / "batch-N"
    outbox_a = private / "outbox" / "batch-N"
    manifest_a = json.loads((outbox_a / "manifest.json").read_text(encoding="utf-8"))
    _write_gemini_grok(inbox_a, manifest_a, outbox_a)
    snapshot = {}
    for path in [
        private / "inbox" / "other-N",
        private / "outbox" / "other-N",
        run_dir / "review_receipts" / "other-N.json",
        private / "imported" / "other-N.json",
    ]:
        if path.is_file():
            snapshot[str(path)] = path.read_bytes()
        elif path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file():
                    snapshot[str(child)] = child.read_bytes()
    import_batch(config, "reaudit", run_dir, "batch-N")
    for name, payload in snapshot.items():
        assert Path(name).read_bytes() == payload


def test_pending_chatgpt_correction_materials_do_not_fake_completed_trace(tmp_path):
    fixture = _prepare_packet(tmp_path)
    staged = _stage_corrected_chatgpt(tmp_path, fixture)
    (staged["inbox"] / "chatgpt.jsonl").unlink()
    pending = import_batch(staged["config"], "reaudit", staged["run_dir"], "batch-N")
    assert pending["status"] == "PENDING"
    assert pending["reviewer_counts"]["chatgpt_web"] == 0
    assert "chatgpt_correction_applied" not in pending
    ledger = json.loads((staged["private"] / "imported" / "batch-N.json").read_text(encoding="utf-8"))
    assert ledger["status"] == "PENDING"
    assert "chatgpt_correction_applied" not in ledger


@pytest.mark.skipif(not CANDIDATE.is_file(), reason="inner-dev-H ChatGPT candidate is absent")
def test_real_inner_dev_h_chatgpt_round2_preflight_is_read_only():
    config = {
        "paths": {
            "project_root": str(ROOT),
            "private_reviews_root": str(ROOT / "private_reviews"),
            "package_root": str(PACKAGE),
        },
        "review": {"protocol": "gmem-ai-gemini-grok-chatgpt-v2", "mode": "ai_gemini_grok_cursor_chatgpt_ensemble", "allow_model_api": False},
    }
    protected = {
        ROOT / "chatgpt_inner-dev-H_returned.jsonl": "e6046b98d35539e0bc2ee07f47b431b4670557ac9301e35f88f137ee39528d4a",
        CHATGPT_CORR / "returned" / "chatgpt_correction.jsonl": "98b8cb6365ff116987d1ed6803937bd49686a58c48c370adc339b83a0f324db4",
        CANDIDATE: "7a260ccf9363745c60ffd29ff7a80b6e6fee05723b6e3d6b0e9f176a480fde0c",
        PACKAGE / "review_prompts" / "chatgpt_adjudication.md": "cedd185b4a6116776d5a74c42c61dc248826b3f25a258e33fd6146b478e96992",
        CHATGPT_CORR / "chatgpt_correction.md": "ccf6d153ae911853cc1339f2afba005a1ae2ccc6fb2c7f8bdd0ff94a48de8d72",
        PRIVATE / "inbox" / "inner-dev-H" / "chatgpt_packet.jsonl": "94447f9a9c16bdab491a5f308f5f08f6bd3c9ac189875969601e6d77e02bc102",
        CHATGPT_CORR / "chatgpt_correction.zip": "fa33dcf5e4ff659ab009e3a69788fd277e45b81488f5f7e5897beceaf17170e6",
        CHATGPT_CORR / "merged_candidate" / "merge_audit.json": "b78885d722eff20629c7a08f2693594086f6dd5e31c4b45aaec9f76c3f4bbde2",
        CHATGPT_CORR / "merged_candidate" / "merge_manifest.json": "61a9c55ba56d7e064762f9bd54f5bd628460bec6d8c7f99d219ddf59629c0ccb",
        RUN_DIR / "review_receipts" / "inner-dev-H.json": "ea6f1138fa05cf07e5721397efef52fe6efbe37cc1ddd0d67bf086600ca80197",
        PRIVATE / "imported" / "inner-dev-H.json": "be3777ae5195ce575f63af7fe4d4f03b6c80e183cce2b8eb982c5ad323f6c1a6",
        RUN_DIR / "decisions" / "G0.json": "04f72bc448e697ce056cd4fcbdfb0b94cab51e8eb7154aa5cb932911d5782e9f",
    }
    before = {path: path.read_bytes() for path in protected}
    report = preflight_chatgpt_round2_import(
        config,
        "v3_pilot42_reaudit_grok01",
        RUN_DIR,
        "inner-dev-H",
        candidate_path=CANDIDATE,
        original_chatgpt=ROOT / "chatgpt_inner-dev-H_returned.jsonl",
        correction_return=CHATGPT_CORR / "returned" / "chatgpt_correction.jsonl",
        merge_audit_root=CHATGPT_CORR / "merged_candidate",
        correction_zip=CHATGPT_CORR / "chatgpt_correction.zip",
        correction_prompt=CHATGPT_CORR / "chatgpt_correction.md",
    )
    assert report["ok"] is True
    assert report["n_gemini"] == 266
    assert report["n_grok"] == 39
    assert report["n_chatgpt"] == 39
    assert report["n_revised"] == 15
    assert report["n_retained"] == 24
    assert report["duplicate_row_key"] == 0
    assert report["missing_row_key"] == 0
    assert report["chatgpt_jsonl_present"] is False
    checked = verify_imported_batch(config, PRIVATE, RUN_DIR, "inner-dev-H")
    assert checked["ok"] is False
    assert checked["reason"] == "pending"
    for path, digest in protected.items():
        assert sha_file(path) == digest
        assert path.read_bytes() == before[path]
    receipt = json.loads((RUN_DIR / "review_receipts" / "inner-dev-H.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "PENDING"
    assert receipt["reviewer_counts"]["chatgpt_web"] == 0
    g0 = json.loads((RUN_DIR / "decisions" / "G0.json").read_text(encoding="utf-8"))
    assert g0["status"] == "HOLD"
    assert g0["measured"]["review_complete"] is False
    assert not (PRIVATE / "inbox" / "inner-dev-H" / "chatgpt.jsonl").exists()
