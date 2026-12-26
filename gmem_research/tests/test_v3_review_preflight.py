import hashlib
import json
import os
import zipfile
from pathlib import Path

from gmem.experiment.review import double_subset, export_view_batch
from gmem.experiment.review_preflight import PREFLIGHT_BATCHES, preflight_review_batches

PACKAGE = Path(__file__).resolve().parents[1]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _config(project: Path) -> dict:
    return {
        "paths": {
            "project_root": str(project),
            "private_reviews_root": str(project / "experiment_artifacts"),
            "package_root": str(PACKAGE),
        }
    }


def _row(uid, group, view, text):
    return {
        "uid": uid,
        "group_key": group,
        "task": "T1" if view == "D" else "T2",
        "view": view,
        "visible_hash": f"h-{uid}-{view}",
        "action_id": "ADD:0",
        "item": ["tea", "Food", None],
        "visible_text": text,
    }


def _export_six(tmp_path: Path, texts=None):
    root = tmp_path / "experiment_artifacts"
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    config = _config(tmp_path)
    run_dir = tmp_path / "run"
    groups = [f"g{i}" for i in range(5)]
    locked = double_subset(groups)
    texts = texts or {}
    for logical, views in (("fit-pilot-60", ("D", "N", "H")), ("inner-dev", ("D", "N", "H"))):
        for view in views:
            rows = []
            for index, group in enumerate(groups):
                default = {
                    "D": f"D:000000 user: I like tea {index}",
                    "N": f'O:000000 ["tea","Food",null]\nN:000000 user: I like tea {index}',
                    "H": f'O:000000 ["tea","Food",null]\nH:000000 user: old tea\nN:000000 user: I like tea {index}',
                }[view]
                rows.append(_row(f"{logical}-{view}-{index}", group, view, texts.get((logical, view, index), default)))
            export_view_batch(config, "reaudit", run_dir, logical, view, rows, "dev", groups, locked)
    private = tmp_path / "experiment_artifacts" / "reaudit"
    return config, run_dir, private


def _snapshot(private: Path, run_dir: Path) -> dict[str, str]:
    files = {}
    for path in sorted(private.rglob("*")):
        if path.is_file():
            files[str(path)] = _sha(path)
    receipts = run_dir / "review_receipts"
    if receipts.is_dir():
        for path in sorted(receipts.glob("*.json")):
            files[str(path)] = _sha(path)
    g0 = run_dir / "decisions" / "G0.json"
    if g0.is_file():
        files[str(g0)] = _sha(g0)
    return files


def test_six_batches_preflight_reports_exact_stats(tmp_path):
    config, run_dir, private = _export_six(tmp_path)
    report = preflight_review_batches(config, run_dir, private)
    assert set(report["batches"]) == set(PREFLIGHT_BATCHES)
    assert report["status"] == "CAPACITY_UNCERTIFIED"
    assert report["token_status"] == "UNAVAILABLE"
    for batch_id, batch in report["batches"].items():
        assert batch["integrity"] == "PASS"
        assert batch["status"] == "CAPACITY_UNCERTIFIED"
        assert batch["chatgpt_packet"] == "NOT_GENERATED"
        if batch_id in {"inner-dev-H", "inner-dev-D"}:
            assert batch["reviewers"]["gemini_web"]["rows"] == 5
            assert batch["reviewers"]["grok_cursor_ask"]["rows"] == batch["n_double_review_rows"]
        else:
            assert batch["reviewers"]["grok_cursor_ask"]["rows"] == 5
            assert batch["reviewers"]["gemini_web"]["rows"] == batch["n_double_review_rows"]
        assert batch["reviewers"]["chatgpt_web"]["status"] == "NOT_GENERATED"
        dumped = json.dumps(batch)
        assert "I like tea" not in dumped
        assert "N:000000 user" not in dumped
        assert batch["queue"]["n_rows"] == batch["manifest_n_rows"]


def test_missing_zip_crc_and_queue_mismatch_are_blocked(tmp_path):
    config, run_dir, private = _export_six(tmp_path)
    zip_path = private / "outbox" / "fit-pilot-60-N" / "gemini.zip"
    zip_path.unlink()
    report = preflight_review_batches(config, run_dir, private)
    assert report["status"] == "BLOCKED"
    assert report["batches"]["fit-pilot-60-N"]["status"] == "BLOCKED"

    config, run_dir, private = _export_six(tmp_path / "crc")
    zip_path = private / "outbox" / "fit-pilot-60-D" / "gemini.zip"
    data = bytearray(zip_path.read_bytes())
    data[-10] ^= 0xFF
    zip_path.write_bytes(data)
    report = preflight_review_batches(config, run_dir, private)
    assert report["batches"]["fit-pilot-60-D"]["status"] == "BLOCKED"

    config, run_dir, private = _export_six(tmp_path / "mismatch")
    zip_path = private / "outbox" / "inner-dev-H" / "grok.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("grok_queue.jsonl", "{}\n")
        archive.writestr("manifest.json", (private / "outbox" / "inner-dev-H" / "manifest.json").read_bytes())
        archive.writestr("grok_secondary.md", (PACKAGE / "review_prompts" / "grok_secondary.md").read_bytes())
    report = preflight_review_batches(config, run_dir, private)
    assert report["batches"]["inner-dev-H"]["status"] == "BLOCKED"


def test_manifest_sha_duplicate_row_key_and_count_are_blocked(tmp_path):
    config, run_dir, private = _export_six(tmp_path)
    manifest_path = private / "outbox" / "fit-pilot-60-N" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["content_sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    report = preflight_review_batches(config, run_dir, private)
    assert report["batches"]["fit-pilot-60-N"]["status"] == "BLOCKED"

    config, run_dir, private = _export_six(tmp_path / "dup")
    queue = private / "outbox" / "inner-dev-D" / "queue.jsonl"
    lines = [line for line in queue.read_text(encoding="utf-8").splitlines() if line]
    queue.write_text("\n".join(lines + [lines[0]]) + "\n", encoding="utf-8")
    report = preflight_review_batches(config, run_dir, private)
    assert report["batches"]["inner-dev-D"]["status"] == "BLOCKED"

    config, run_dir, private = _export_six(tmp_path / "count")
    manifest_path = private / "outbox" / "inner-dev-N" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["n_rows"] = 99
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    report = preflight_review_batches(config, run_dir, private)
    assert report["batches"]["inner-dev-N"]["status"] == "BLOCKED"


def test_duplicate_visible_text_and_chinese_unicode_counts(tmp_path):
    texts = {
        ("fit-pilot-60", "N", 0): "N:000000 user: 我喜欢茶",
        ("fit-pilot-60", "N", 1): "N:000000 user: 我喜欢茶",
    }
    config, run_dir, private = _export_six(tmp_path, texts=texts)
    report = preflight_review_batches(config, run_dir, private)
    queue = report["batches"]["fit-pilot-60-N"]["queue"]
    assert queue["unique_visible_text"] == 4
    assert queue["duplicate_visible_text_rows"] == 1
    assert "我喜欢茶" not in json.dumps(report)
    raw = (private / "outbox" / "fit-pilot-60-N" / "grok_queue.jsonl").read_text(encoding="utf-8")
    assert queue["chars"] == len(raw)
    assert queue["utf8_bytes"] == len(raw.encode("utf-8"))
    assert queue["utf8_bytes"] > queue["chars"]
    assert report["batches"]["fit-pilot-60-N"]["token_status"] == "UNAVAILABLE"
    assert "token_count" not in report["batches"]["fit-pilot-60-N"]["queue"]


def test_preflight_does_not_mutate_inputs_or_create_packets(tmp_path):
    config, run_dir, private = _export_six(tmp_path)
    before = _snapshot(private, run_dir)
    report = preflight_review_batches(config, run_dir, private)
    after = _snapshot(private, run_dir)
    assert before == after
    assert report["chatgpt_packet"] == "NOT_GENERATED"
    for batch_id in PREFLIGHT_BATCHES:
        assert not (private / "inbox" / batch_id / "chatgpt_packet.jsonl").exists()
        assert not (run_dir / "decisions" / "G0.json").exists()
