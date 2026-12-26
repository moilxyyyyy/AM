import json
import os
import shutil
import zipfile
from pathlib import Path

import pytest

from gmem.experiment.evidence_v3 import locate_item
from gmem.experiment.private_root import PrivateRootError
from gmem.experiment.review import (
    REVIEW_PROTOCOL,
    _visible_blocks,
    actions_for,
    double_subset,
    export_view_batch,
    import_batch,
    parse_visible_text,
    prompt_hashes,
    verify_imported_batch,
    verify_receipt_sha256,
    view_batch_id,
)
from gmem.report.decision_v3 import THRESHOLDS

PACKAGE = Path(__file__).resolve().parents[1]


def test_same_turn_number_in_history_and_new_dialogue_stay_distinct():
    view = {
        "H": [{"ref": "H:000000", "role": "user", "text": "I like tea", "begin": 0, "end": 10}],
        "N": [{"ref": "N:000000", "role": "user", "text": "I switched to coffee", "begin": 0, "end": 20}],
        "D": [],
    }
    report = locate_item({"evidence": {"text": "switched to coffee", "role": "user"}}, view)
    assert report["L"] == "located"
    assert report["fragments"][0]["hits"][0]["ref"] == "N:000000"


def test_automatic_hit_is_not_a_yes_label():
    view = {
        "H": [],
        "N": [{"ref": "N:000000", "role": "user", "text": "I like tea", "begin": 0, "end": 10}],
        "D": [],
    }
    report = locate_item({"evidence": {"text": "I like tea"}}, view)
    assert report["L"] == "located"
    assert "YES" not in report.values()


def test_empty_state_adds_no_change_action():
    source = {"task": "T2", "old_items": []}
    actions = actions_for(source, [], "N")
    assert [row["action_id"] for row in actions] == ["NO_CHANGE"]


def test_double_review_subset_is_ceil_twenty_percent():
    groups = [f"g{i}" for i in range(10)]
    chosen = double_subset(groups)
    assert len(chosen) == 2
    assert chosen == double_subset(list(reversed(groups)))


def test_visible_blocks_index_old_items_and_keep_dialogue_refs():
    text = _visible_blocks(
        {
            "O": [["tea", "Food", None], ["coffee", "Food", "long_term"]],
            "H": [],
            "N": [{"ref": "N:000000", "role": "user", "text": "I like tea"}],
            "D": [],
        }
    )
    assert "O:000000" in text
    assert "O:000001" in text
    assert "N:000000 user: I like tea" in text
    assert not text.startswith("O [")
    blocks = parse_visible_text(text)
    assert blocks["O:000000"]["kind"] == "O"
    assert blocks["N:000000"]["text"] == "I like tea"


def test_export_without_private_root_fails_closed(tmp_path):
    config = {"paths": {}}
    with pytest.raises(PrivateRootError):
        export_view_batch(config, "demo", tmp_path, "fit-pilot-60", "N", [], "dev", ["g1"])


def _project_private(tmp_path: Path) -> Path:
    root = tmp_path / "experiment_artifacts"
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    return root


def _config(project: Path, package: Path | None = None) -> dict:
    return {
        "paths": {
            "project_root": str(project),
            "private_reviews_root": str(project / "experiment_artifacts"),
            "package_root": str(package or PACKAGE),
        },
        "review": {"protocol": REVIEW_PROTOCOL, "mode": "ai_gemini_grok_cursor_chatgpt_ensemble", "allow_model_api": False},
    }


def _n_text() -> str:
    return 'O:000000 ["tea","Food",null]\nN:000000 user: I like tea'


def _row(uid="u1", group="g1", view="N", action="ADD:0", text=None):
    return {
        "uid": uid,
        "group_key": group,
        "task": "T2" if view != "D" else "T1",
        "view": view,
        "visible_hash": f"h-{uid}-{view}",
        "action_id": action,
        "item": ["tea", "Food", None] if action != "NO_CHANGE" else None,
        "visible_text": text or (_n_text() if view == "N" else f"{view}:000000 user: I like tea"),
    }


def _decision(key, reviewer, decision="YES", reason="direct", **overrides):
    spec = {
        "gemini_web": ("primary", 1),
        "grok_cursor_ask": ("secondary", 1),
        "chatgpt_web": ("adjudicator", 2),
    }[reviewer]
    row = {
        "row_key": key,
        "decision": decision,
        "reason": reason if decision == "YES" else overrides.pop("reason", reason),
        "support_paths": [[{"ref": "N:000000", "begin": 0, "end": 1}]],
        "scope": "personal",
        "dependency": "unknown",
        "reviewer": reviewer,
        "reviewer_role": spec[0],
        "model_version": "Grok 4.7" if reviewer == "grok_cursor_ask" else "web-ui-label",
        "round": spec[1],
        "submitted_at": "2026-12-21T00:00:00Z",
    }
    if decision == "NO":
        row["reason"] = "missing_ref"
        row["support_paths"] = []
    if decision == "UNCLEAR":
        row["reason"] = "ambiguous"
        row["support_paths"] = []
    if decision == "CONFLICT":
        row["reason"] = "explicit_contradiction"
        row["support_paths"] = []
    row.update(overrides)
    return row


def _fill_hashes(row, manifest, packet_sha=None):
    reviewer = row["reviewer"]
    row["prompt_sha256"] = manifest["prompt_sha256"][reviewer]
    row["queue_sha256"] = manifest["reviewer_queue_sha256"][reviewer]
    if reviewer == "chatgpt_web":
        row["packet_sha256"] = packet_sha
        row.setdefault("adjudication_note", "Independently rechecked the visible evidence and A/B paths.")
    return row


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def _export_n(tmp_path, rows, groups=None):
    _project_private(tmp_path)
    config = _config(tmp_path)
    run_dir = tmp_path / "run"
    logical = groups or sorted({row["group_key"] for row in rows})
    receipt = export_view_batch(config, "reaudit", run_dir, "batch", "N", rows, "dev", logical)
    outbox = tmp_path / "experiment_artifacts" / "reaudit" / "outbox" / "batch-N"
    manifest = json.loads((outbox / "manifest.json").read_text(encoding="utf-8"))
    return config, run_dir, receipt, manifest, outbox


def test_gemini_covers_all_rows_and_grok_covers_locked_groups(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _config_obj, _run, receipt, manifest, outbox = _export_n(tmp_path, rows)
    gemini = [json.loads(line) for line in (outbox / "gemini_queue.jsonl").read_text(encoding="utf-8").splitlines() if line]
    grok = [json.loads(line) for line in (outbox / "grok_queue.jsonl").read_text(encoding="utf-8").splitlines() if line]
    assert receipt["review_protocol"] == REVIEW_PROTOCOL
    assert len(gemini) == 5
    assert {row["row_key"] for row in gemini} == set(manifest["ordered_row_keys"])
    locked = set(manifest["double_review_groups"])
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    assert {row["row_key"] for row in grok} == {key for key, group in row_groups.items() if group in locked}
    assert all("group_key" not in row and "uid" not in row for row in gemini)
    assert receipt["signed_by_agent"] is False
    assert receipt["human_signed"] is False


def test_view_isolation_and_shared_double_lock(tmp_path):
    _project_private(tmp_path)
    config = _config(tmp_path)
    run_dir = tmp_path / "run"
    groups = [f"g{i}" for i in range(10)]
    locked = double_subset(groups)
    receipts = {}
    for view in ("D", "N", "H"):
        rows = []
        for index, group in enumerate(groups):
            text = {
                "D": "D:000000 user: I like tea",
                "N": _n_text(),
                "H": 'O:000000 ["tea","Food",null]\nH:000000 user: old tea\nN:000000 user: I like tea',
            }[view]
            rows.append(_row(uid=f"{view}{index}", group=group, view=view, text=text))
        receipts[view] = export_view_batch(config, "reaudit", run_dir, "fit-pilot-60", view, rows, "dev", groups, locked)
    private = tmp_path / "experiment_artifacts" / "reaudit" / "outbox"
    manifests = {
        view: json.loads((private / view_batch_id("fit-pilot-60", view) / "manifest.json").read_text(encoding="utf-8"))
        for view in ("D", "N", "H")
    }
    assert manifests["D"]["double_review_groups"] == manifests["N"]["double_review_groups"] == manifests["H"]["double_review_groups"] == locked
    n_queue = (private / "fit-pilot-60-N" / "queue.jsonl").read_text(encoding="utf-8")
    assert "H:000000" not in n_queue
    assert "D:000000" not in n_queue
    d_queue = (private / "fit-pilot-60-D" / "queue.jsonl").read_text(encoding="utf-8")
    assert "N:000000" not in d_queue
    assert "H:000000" not in d_queue
    for view in ("D", "N", "H"):
        batch = private / view_batch_id("fit-pilot-60", view)
        with zipfile.ZipFile(batch / "gemini.zip") as archive:
            assert sorted(archive.namelist()) == ["gemini_queue.jsonl", "gemini_secondary.md", "manifest.json"]
        with zipfile.ZipFile(batch / "grok.zip") as archive:
            assert sorted(archive.namelist()) == ["grok_primary.md", "grok_queue.jsonl", "manifest.json"]
        assert not (batch / "chatgpt.zip").exists()
        assert not (tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / view_batch_id("fit-pilot-60", view) / "chatgpt_packet.jsonl").exists()
    assert receipts["N"]["n_double_review_groups"] == 2


def test_missing_model_results_stay_pending_and_unclear_is_not_no(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    pending = import_batch(config, "reaudit", run_dir, "batch-N")
    assert pending["status"] == "PENDING"
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    gemini_rows = []
    for key in manifest["ordered_row_keys"]:
        decision = "UNCLEAR" if key == manifest["ordered_row_keys"][0] else "YES"
        gemini_rows.append(_fill_hashes(_decision(key, "gemini_web", decision), manifest))
    _write_jsonl(inbox / "gemini.jsonl", gemini_rows)
    still = import_batch(config, "reaudit", run_dir, "batch-N")
    assert still["status"] == "PENDING"
    assert not (inbox / "chatgpt_packet.jsonl").exists() or still["reviewer_counts"]["chatgpt_web"] == 0
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    grok_keys = [key for key in manifest["ordered_row_keys"] if row_groups[key] in set(manifest["double_review_groups"])]
    _write_jsonl(inbox / "grok.jsonl", [_fill_hashes(_decision(key, "grok_cursor_ask", "CONFLICT"), manifest) for key in grok_keys])
    after_two = import_batch(config, "reaudit", run_dir, "batch-N")
    assert after_two["status"] == "PENDING"
    assert (inbox / "chatgpt_packet.jsonl").is_file()
    packet = [json.loads(line) for line in (inbox / "chatgpt_packet.jsonl").read_text(encoding="utf-8").splitlines() if line]
    assert packet
    blob = json.dumps(packet)
    assert "gemini_web" not in blob and "grok_cursor_ask" not in blob
    packet_again = [json.loads(line) for line in (inbox / "chatgpt_packet.jsonl").read_text(encoding="utf-8").splitlines() if line]
    assert packet_again == packet
    packet_sha = after_two["chatgpt_packet_sha256"]
    chatgpt_rows = []
    for item in packet:
        chatgpt_rows.append(_fill_hashes(_decision(item["row_key"], "chatgpt_web", "UNCLEAR"), manifest, packet_sha))
    _write_jsonl(inbox / "chatgpt.jsonl", chatgpt_rows)
    imported = import_batch(config, "reaudit", run_dir, "batch-N")
    assert imported["status"] == "IMPORTED"
    ledger = json.loads((tmp_path / "experiment_artifacts" / "reaudit" / "imported" / "batch-N.json").read_text(encoding="utf-8"))
    assert "NO" not in ledger["accepted"].values()
    assert set(ledger["accepted"].values()) <= {"UNCLEAR", "YES", "CONFLICT"}
    assert imported["human_signed"] is False


def test_chatgpt_required_for_agreeing_and_disagreeing_rows(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(10)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    _write_jsonl(inbox / "gemini.jsonl", [_fill_hashes(_decision(key, "gemini_web", "YES"), manifest) for key in manifest["ordered_row_keys"]])
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    grok_keys = [key for key in manifest["ordered_row_keys"] if row_groups[key] in set(manifest["double_review_groups"])]
    grok_rows = []
    for index, key in enumerate(grok_keys):
        decision = "YES" if index == 0 else "NO"
        grok_rows.append(_fill_hashes(_decision(key, "grok_cursor_ask", decision), manifest))
    _write_jsonl(inbox / "grok.jsonl", grok_rows)
    pending = import_batch(config, "reaudit", run_dir, "batch-N")
    assert pending["status"] == "PENDING"
    packet = [json.loads(line) for line in (inbox / "chatgpt_packet.jsonl").read_text(encoding="utf-8").splitlines() if line]
    assert len(packet) == len(grok_keys)
    packet_sha = pending["chatgpt_packet_sha256"]
    incomplete = [_fill_hashes(_decision(packet[0]["row_key"], "chatgpt_web", "YES"), manifest, packet_sha)]
    _write_jsonl(inbox / "chatgpt.jsonl", incomplete)
    with pytest.raises(ValueError, match="missing row_key"):
        import_batch(config, "reaudit", run_dir, "batch-N")


@pytest.mark.parametrize(
    "mutator,match",
    [
        (lambda row: row.update(reviewer="other_web"), "reviewer ID"),
        (lambda row: row.update(reviewer_role="secondary"), "reviewer_role"),
        (lambda row: row.update(round=2), "round"),
        (lambda row: row.update(model_version="OPERATOR_FILL_FROM_WEB_UI"), "model_version"),
        (lambda row: row.pop("submitted_at"), "submitted_at is missing"),
        (lambda row: row.update(prompt_sha256="0" * 64), "prompt SHA"),
        (lambda row: row.update(queue_sha256="0" * 64), "queue SHA"),
    ],
)
def test_import_rejects_identity_placeholder_and_hash_errors(tmp_path, mutator, match):
    config, run_dir, _receipt, manifest, _outbox = _export_n(tmp_path, [_row()])
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    row = _fill_hashes(_decision(manifest["ordered_row_keys"][0], "gemini_web"), manifest)
    mutator(row)
    _write_jsonl(inbox / "gemini.jsonl", [row])
    with pytest.raises(ValueError, match=match):
        import_batch(config, "reaudit", run_dir, "batch-N")


def _write_reviewer_submissions(inbox, manifest, outbox, gemini_time, grok_time):
    gemini_rows = []
    for key in manifest["ordered_row_keys"]:
        row = _fill_hashes(_decision(key, "gemini_web"), manifest)
        row["submitted_at"] = gemini_time
        gemini_rows.append(row)
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    grok_keys = [key for key in manifest["ordered_row_keys"] if row_groups[key] in set(manifest["double_review_groups"])]
    grok_rows = []
    for key in grok_keys:
        row = _fill_hashes(_decision(key, "grok_cursor_ask"), manifest)
        row["submitted_at"] = grok_time
        grok_rows.append(row)
    _write_jsonl(inbox / "gemini.jsonl", gemini_rows)
    _write_jsonl(inbox / "grok.jsonl", grok_rows)
    return gemini_rows, grok_rows


@pytest.mark.parametrize(
    "gemini_time,grok_time",
    [
        ("", "模型生成的占位文字：时间不可用"),
        (None, None),
        ("2026-12-21T00:00:00Z", "2026-12-21T00:00:00Z"),
    ],
)
def test_import_keeps_original_submitted_at_values(tmp_path, gemini_time, grok_time):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    gemini_rows, grok_rows = _write_reviewer_submissions(inbox, manifest, outbox, gemini_time, grok_time)
    pending = import_batch(config, "reaudit", run_dir, "batch-N")
    assert pending["status"] == "PENDING"
    kept_gemini = [json.loads(line) for line in (inbox / "gemini.jsonl").read_text(encoding="utf-8").splitlines() if line]
    kept_grok = [json.loads(line) for line in (inbox / "grok.jsonl").read_text(encoding="utf-8").splitlines() if line]
    assert [row["submitted_at"] for row in kept_gemini] == [gemini_time] * len(gemini_rows)
    assert [row["submitted_at"] for row in kept_grok] == [grok_time] * len(grok_rows)
    packet = [json.loads(line) for line in (inbox / "chatgpt_packet.jsonl").read_text(encoding="utf-8").splitlines() if line]
    packet_sha = pending["chatgpt_packet_sha256"]
    chatgpt_rows = [
        _fill_hashes(_decision(item["row_key"], "chatgpt_web", "UNCLEAR"), manifest, packet_sha)
        for item in packet
    ]
    _write_jsonl(inbox / "chatgpt.jsonl", chatgpt_rows)
    imported = import_batch(config, "reaudit", run_dir, "batch-N")
    assert imported["status"] == "IMPORTED"
    verified = verify_imported_batch(config, tmp_path / "experiment_artifacts" / "reaudit", run_dir, "batch-N")
    assert verified["ok"] is True
    kept_gemini = [json.loads(line) for line in (inbox / "gemini.jsonl").read_text(encoding="utf-8").splitlines() if line]
    kept_grok = [json.loads(line) for line in (inbox / "grok.jsonl").read_text(encoding="utf-8").splitlines() if line]
    assert all(row["submitted_at"] == gemini_time for row in kept_gemini)
    assert all(row["submitted_at"] == grok_time for row in kept_grok)


def test_import_rejects_missing_duplicate_extra_and_bad_support(tmp_path):
    rows = [_row(uid="u1", group="g1"), _row(uid="u2", group="g2")]
    config, run_dir, _receipt, manifest, _outbox = _export_n(tmp_path, rows, groups=["g1", "g2"])
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    keys = manifest["ordered_row_keys"]
    good = [_fill_hashes(_decision(key, "gemini_web"), manifest) for key in keys]
    _write_jsonl(inbox / "gemini.jsonl", good[:1])
    with pytest.raises(ValueError, match="missing row_key"):
        import_batch(config, "reaudit", run_dir, "batch-N")
    _write_jsonl(inbox / "gemini.jsonl", good + [good[0]])
    with pytest.raises(ValueError, match="duplicate row_key"):
        import_batch(config, "reaudit", run_dir, "batch-N")
    extra = _fill_hashes(_decision("0" * 64, "gemini_web"), manifest)
    extra["row_key"] = "0" * 64
    _write_jsonl(inbox / "gemini.jsonl", good + [extra])
    with pytest.raises(ValueError, match="unknown or extra row_key"):
        import_batch(config, "reaudit", run_dir, "batch-N")
    bad_ref = _fill_hashes(_decision(keys[0], "gemini_web"), manifest)
    bad_ref["support_paths"] = [[{"ref": "H:000000", "begin": 0, "end": 1}]]
    _write_jsonl(inbox / "gemini.jsonl", [bad_ref, good[1]])
    with pytest.raises(ValueError, match="not visible|another view"):
        import_batch(config, "reaudit", run_dir, "batch-N")
    bad_span = _fill_hashes(_decision(keys[0], "gemini_web"), manifest)
    bad_span["support_paths"] = [[{"ref": "N:000000", "begin": 0, "end": 999}]]
    _write_jsonl(inbox / "gemini.jsonl", [bad_span, good[1]])
    with pytest.raises(ValueError, match="out of range"):
        import_batch(config, "reaudit", run_dir, "batch-N")


def test_prompt_change_after_export_rejects_import(tmp_path):
    package = tmp_path / "pkg"
    shutil.copytree(PACKAGE / "review_prompts", package / "review_prompts")
    _project_private(tmp_path)
    config = _config(tmp_path, package)
    run_dir = tmp_path / "run"
    export_view_batch(config, "reaudit", run_dir, "batch", "N", [_row()], "dev", ["g1"])
    prompt = package / "review_prompts" / "gemini_primary.md"
    prompt.write_bytes(prompt.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="prompt files changed"):
        import_batch(config, "reaudit", run_dir, "batch-N")


def test_packet_sha_mismatch_is_rejected(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    _write_jsonl(inbox / "gemini.jsonl", [_fill_hashes(_decision(key, "gemini_web"), manifest) for key in manifest["ordered_row_keys"]])
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    grok_keys = [key for key in manifest["ordered_row_keys"] if row_groups[key] in set(manifest["double_review_groups"])]
    _write_jsonl(inbox / "grok.jsonl", [_fill_hashes(_decision(key, "grok_cursor_ask"), manifest) for key in grok_keys])
    pending = import_batch(config, "reaudit", run_dir, "batch-N")
    packet = [json.loads(line) for line in (inbox / "chatgpt_packet.jsonl").read_text(encoding="utf-8").splitlines() if line]
    bad = [_fill_hashes(_decision(item["row_key"], "chatgpt_web"), manifest, "0" * 64) for item in packet]
    _write_jsonl(inbox / "chatgpt.jsonl", bad)
    with pytest.raises(ValueError, match="packet SHA"):
        import_batch(config, "reaudit", run_dir, "batch-N")
    assert pending["status"] == "PENDING"


def test_g0_thresholds_unchanged():
    assert THRESHOLDS == {
        "fit_unrepresentable_max": 0.10,
        "T2_N": 120,
        "T2_N_multi": 60,
        "D": 80,
        "NH_pair": 40,
        "inner_T2_N_multi": 20,
    }


def test_absent_batch_fails_closed(tmp_path):
    _project_private(tmp_path)
    config = _config(tmp_path)
    with pytest.raises(PrivateRootError):
        import_batch(config, "reaudit", tmp_path / "run", "absent")


def test_prompt_hashes_use_raw_file_bytes():
    hashes = prompt_hashes(_config(Path("/tmp")))
    assert set(hashes) == {"gemini_web", "grok_cursor_ask", "chatgpt_web"}
    assert all(len(value) == 64 for value in hashes.values())


def _complete_import(tmp_path, n_groups=5):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(n_groups)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    _write_jsonl(inbox / "gemini.jsonl", [_fill_hashes(_decision(key, "gemini_web"), manifest) for key in manifest["ordered_row_keys"]])
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    grok_keys = [key for key in manifest["ordered_row_keys"] if row_groups[key] in set(manifest["double_review_groups"])]
    _write_jsonl(inbox / "grok.jsonl", [_fill_hashes(_decision(key, "grok_cursor_ask"), manifest) for key in grok_keys])
    pending = import_batch(config, "reaudit", run_dir, "batch-N")
    packet = [json.loads(line) for line in (inbox / "chatgpt_packet.jsonl").read_text(encoding="utf-8").splitlines() if line]
    packet_sha = pending["chatgpt_packet_sha256"]
    _write_jsonl(inbox / "chatgpt.jsonl", [_fill_hashes(_decision(item["row_key"], "chatgpt_web"), manifest, packet_sha) for item in packet])
    imported = import_batch(config, "reaudit", run_dir, "batch-N")
    private = tmp_path / "experiment_artifacts" / "reaudit"
    return config, run_dir, private, imported


def test_complete_import_and_receipt_hash_pass(tmp_path):
    config, run_dir, private, imported = _complete_import(tmp_path)
    assert imported["status"] == "IMPORTED"
    verify_receipt_sha256(imported)
    checked = verify_imported_batch(config, private, run_dir, "batch-N")
    assert checked["ok"] is True
    receipt = json.loads((run_dir / "review_receipts" / "batch-N.json").read_text(encoding="utf-8"))
    verify_receipt_sha256(receipt)


def test_receipt_field_or_missing_hash_is_rejected(tmp_path):
    config, run_dir, private, _imported = _complete_import(tmp_path)
    path = run_dir / "review_receipts" / "batch-N.json"
    receipt = json.loads(path.read_text(encoding="utf-8"))
    receipt["YES"] = 99
    path.write_text(json.dumps(receipt), encoding="utf-8")
    assert verify_imported_batch(config, private, run_dir, "batch-N")["ok"] is False
    receipt = json.loads(path.read_text(encoding="utf-8"))
    receipt.pop("receipt_sha256", None)
    path.write_text(json.dumps(receipt), encoding="utf-8")
    checked = verify_imported_batch(config, private, run_dir, "batch-N")
    assert checked["ok"] is False
    assert "receipt_sha256" in checked["reason"]


@pytest.mark.parametrize("name", ["gemini.jsonl", "grok.jsonl", "chatgpt.jsonl"])
def test_modified_submission_jsonl_is_rejected(tmp_path, name):
    config, run_dir, private, _imported = _complete_import(tmp_path)
    path = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N" / name
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    checked = verify_imported_batch(config, private, run_dir, "batch-N")
    assert checked["ok"] is False


def test_receipt_ledger_sha_mismatch_is_rejected(tmp_path):
    config, run_dir, private, _imported = _complete_import(tmp_path)
    ledger_path = private / "imported" / "batch-N.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    ledger["submission_sha256"]["gemini.jsonl"] = "0" * 64
    ledger_path.write_text(json.dumps(ledger), encoding="utf-8")
    checked = verify_imported_batch(config, private, run_dir, "batch-N")
    assert checked["ok"] is False


def test_modified_packet_or_metadata_is_rejected(tmp_path):
    config, run_dir, private, _imported = _complete_import(tmp_path)
    packet = private / "inbox" / "batch-N" / "chatgpt_packet.jsonl"
    packet.write_text(packet.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert verify_imported_batch(config, private, run_dir, "batch-N")["ok"] is False
    config, run_dir, private, _imported = _complete_import(tmp_path / "meta")
    meta = private / "inbox" / "batch-N" / "chatgpt_packet_meta.json"
    payload = json.loads(meta.read_text(encoding="utf-8"))
    payload["chatgpt_packet_sha256"] = "0" * 64
    meta.write_text(json.dumps(payload), encoding="utf-8")
    checked = verify_imported_batch(config, private, run_dir, "batch-N")
    assert checked["ok"] is False
    assert "packet_meta" in checked["reason"]


@pytest.mark.parametrize(
    "span,match",
    [
        ({"ref": "N:000000", "begin": 0, "end": 1}, None),
        ({"ref": "N:000000", "begin": 0, "end": 0}, "out of range"),
        ({"ref": "N:000000", "begin": -1, "end": 1}, "out of range"),
        ({"ref": "N:000000", "begin": 2, "end": 1}, "out of range"),
        ({"ref": "N:000000", "begin": 0, "end": 999}, "out of range"),
        ({"ref": "O:000000", "begin": 0, "end": 1}, "begin/end"),
    ],
)
def test_support_span_bounds(tmp_path, span, match):
    config, run_dir, _receipt, manifest, _outbox = _export_n(tmp_path, [_row()])
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    row = _fill_hashes(_decision(manifest["ordered_row_keys"][0], "gemini_web"), manifest)
    row["support_paths"] = [[span]]
    _write_jsonl(inbox / "gemini.jsonl", [row])
    if match is None:
        receipt = import_batch(config, "reaudit", run_dir, "batch-N")
        assert receipt["status"] == "PENDING"
    else:
        with pytest.raises(ValueError, match=match):
            import_batch(config, "reaudit", run_dir, "batch-N")


def test_export_uses_grok_files_and_execution_metadata(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _config_obj, _run, receipt, manifest, outbox = _export_n(tmp_path, rows)
    assert (outbox / "grok_queue.jsonl").is_file()
    assert (outbox / "grok.zip").is_file()
    assert not (outbox / "deepseek_queue.jsonl").exists()
    assert not (outbox / "deepseek.zip").exists()
    assert "deepseek_web" not in (manifest.get("prompt_sha256") or {})
    assert "deepseek_web" not in (manifest.get("reviewer_queue_sha256") or {})
    assert manifest["reviewer_execution"]["grok_cursor_ask"] == {
        "platform": "Cursor",
        "interface": "Ask",
        "model_expected": "Grok 4.7",
        "context_window": "500K Long Context",
        "submission_mode": "manual_attachment",
    }
    assert receipt["review_protocol"] == REVIEW_PROTOCOL
    assert "gemini_grok_kappa_name" in receipt
    assert "gemini_deepseek_agree" not in receipt


@pytest.mark.parametrize(
    "mutator,match",
    [
        (lambda row: row.update(reviewer="deepseek_web"), "reviewer ID"),
        (lambda row: row.update(reviewer_role="primary"), "reviewer_role"),
        (lambda row: row.update(round=2), "round"),
        (lambda row: row.update(model_version="Grok 4.6"), "model_version"),
    ],
)
def test_import_rejects_wrong_grok_identity(tmp_path, mutator, match):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    _write_jsonl(inbox / "gemini.jsonl", [_fill_hashes(_decision(key, "gemini_web"), manifest) for key in manifest["ordered_row_keys"]])
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    grok_keys = [key for key in manifest["ordered_row_keys"] if row_groups[key] in set(manifest["double_review_groups"])]
    grok_rows = [_fill_hashes(_decision(key, "grok_cursor_ask"), manifest) for key in grok_keys]
    mutator(grok_rows[0])
    _write_jsonl(inbox / "grok.jsonl", grok_rows)
    with pytest.raises(ValueError, match=match):
        import_batch(config, "reaudit", run_dir, "batch-N")


def test_old_deepseek_protocol_cannot_be_imported(tmp_path):
    rows = [_row()]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    manifest["review_protocol"] = "gmem-ai-web-ensemble-v1"
    (outbox / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="old or unknown review protocol"):
        import_batch(config, "reaudit", run_dir, "batch-N")


def test_gemini_grok_kappa_and_clustered_agreement(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(10)]
    config, run_dir, _receipt, manifest, outbox = _export_n(tmp_path, rows)
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "batch-N"
    _write_jsonl(inbox / "gemini.jsonl", [_fill_hashes(_decision(key, "gemini_web", "YES"), manifest) for key in manifest["ordered_row_keys"]])
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    grok_keys = [key for key in manifest["ordered_row_keys"] if row_groups[key] in set(manifest["double_review_groups"])]
    grok_rows = []
    for index, key in enumerate(grok_keys):
        grok_rows.append(_fill_hashes(_decision(key, "grok_cursor_ask", "YES" if index == 0 else "NO"), manifest))
    _write_jsonl(inbox / "grok.jsonl", grok_rows)
    pending = import_batch(config, "reaudit", run_dir, "batch-N")
    packet = [json.loads(line) for line in (inbox / "chatgpt_packet.jsonl").read_text(encoding="utf-8").splitlines() if line]
    packet_sha = pending["chatgpt_packet_sha256"]
    _write_jsonl(inbox / "chatgpt.jsonl", [_fill_hashes(_decision(item["row_key"], "chatgpt_web", "YES"), manifest, packet_sha) for item in packet])
    imported = import_batch(config, "reaudit", run_dir, "batch-N")
    assert imported["status"] == "IMPORTED"
    assert imported["gemini_grok_agree"] == 1
    assert imported["gemini_grok_disagree"] == len(grok_keys) - 1
    assert imported["gemini_grok_kappa_name"] == "Gemini-Grok model-to-model agreement kappa"
    assert imported["gemini_grok_clustered"]["n_groups"] >= 1
    assert "gemini_deepseek_kappa" not in imported


def test_v3_grok_primary_and_gemini_secondary(tmp_path):
    rows = [_row(uid=f"u{i}", group=f"g{i}") for i in range(5)]
    _project_private(tmp_path)
    config = _config(tmp_path)
    run_dir = tmp_path / "run"
    receipt = export_view_batch(config, "reaudit", run_dir, "inner-dev", "N", rows, "dev", [f"g{i}" for i in range(5)])
    outbox = tmp_path / "experiment_artifacts" / "reaudit" / "outbox" / "inner-dev-N"
    manifest = json.loads((outbox / "manifest.json").read_text(encoding="utf-8"))
    grok = [json.loads(line) for line in (outbox / "grok_queue.jsonl").read_text(encoding="utf-8").splitlines() if line]
    gemini = [json.loads(line) for line in (outbox / "gemini_queue.jsonl").read_text(encoding="utf-8").splitlines() if line]
    assert receipt["review_protocol"] == "gmem-ai-grok-gemini-chatgpt-v3"
    assert manifest["reviewer_roles"]["grok_cursor_ask"] == "primary"
    assert manifest["reviewer_roles"]["gemini_web"] == "secondary"
    assert [row["row_key"] for row in grok] == manifest["ordered_row_keys"]
    assert len(gemini) == manifest["n_double_review_rows"]
    inbox = tmp_path / "experiment_artifacts" / "reaudit" / "inbox" / "inner-dev-N"
    grok_rows = []
    for key in manifest["ordered_row_keys"]:
        row = _decision(key, "grok_cursor_ask")
        row["reviewer_role"] = "primary"
        grok_rows.append(_fill_hashes(row, manifest))
    gemini_rows = []
    for item in gemini:
        row = _decision(item["row_key"], "gemini_web")
        row["reviewer_role"] = "secondary"
        gemini_rows.append(_fill_hashes(row, manifest))
    _write_jsonl(inbox / "grok.jsonl", grok_rows)
    _write_jsonl(inbox / "gemini.jsonl", gemini_rows)
    pending = import_batch(config, "reaudit", run_dir, "inner-dev-N")
    assert pending["status"] == "PENDING"
    packet = [json.loads(line) for line in (inbox / "chatgpt_packet.jsonl").read_text(encoding="utf-8").splitlines() if line]
    chatgpt_rows = [_fill_hashes(_decision(item["row_key"], "chatgpt_web"), manifest, pending["chatgpt_packet_sha256"]) for item in packet]
    _write_jsonl(inbox / "chatgpt.jsonl", chatgpt_rows)
    imported = import_batch(config, "reaudit", run_dir, "inner-dev-N")
    assert imported["status"] == "IMPORTED"
    assert imported["gemini_grok_kappa_name"] == "Grok-Gemini model-to-model agreement kappa"
    ledger = json.loads((tmp_path / "experiment_artifacts" / "reaudit" / "imported" / "inner-dev-N.json").read_text(encoding="utf-8"))
    non_double = [key for key in manifest["ordered_row_keys"] if key not in {row["row_key"] for row in gemini}]
    assert all(ledger["accepted"][key] == "YES" for key in non_double)
