import json
from pathlib import Path

from gmem.report.decision_v3 import decide_g0, decide_g1


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_summary_pass_string_cannot_pass_g1(tmp_path):
    run_dir = tmp_path / "v3_pilot42_reaudit"
    _write(run_dir / "E1" / "summary.json", {"primary_status": "PASS", "smoke_status": "PASS"})
    _write(run_dir / "decisions" / "G0.json", {"status": "HOLD"})
    decision = decide_g1(run_dir, {"paths": {}})
    assert decision["status"] != "PASS"
    assert decision["measured"]["summary_ignored_for_pass"] is True


def test_old_pilot_gate_is_not_reused(tmp_path):
    old = tmp_path / "v3_pilot42"
    _write(old / "decisions" / "G0.json", {"status": "PASS", "reason_code": "copied"})
    new = tmp_path / "v3_pilot42_reaudit"
    decision = decide_g0(new, {"paths": {"private_reviews_root": str(tmp_path / "missing")}})
    assert decision["status"] != "PASS"
    assert "v3_pilot42_reaudit" in decision["resume_command"]
    assert "--run v3_pilot42_reaudit" in decision["resume_command"]
    assert decision["resume_command"].endswith("v3_pilot42") is False


def test_old_protocol_receipt_cannot_pass_g0(tmp_path):
    run_dir = tmp_path / "v3_pilot42_reaudit_ai01"
    project = tmp_path / "project"
    private = project / "experiment_artifacts"
    private.mkdir(parents=True)
    (private / "v3_pilot42_reaudit_ai01").mkdir()
    os_chmod = __import__("os").chmod
    os_chmod(private, 0o700)
    os_chmod(private / "v3_pilot42_reaudit_ai01", 0o700)
    _write(
        run_dir / "E0" / "audit.json",
        {
            "split_ok": True,
            "replay_failures": [],
            "schema_drift": [],
            "reverse_mismatch": False,
            "oracle": {"ok": True},
            "fit_unrepresentable": {"T1": 0.05, "T2": 0.01},
            "fit_unrepresentable_counts": {"total": {"T1": 385, "T2": 385}},
            "I_status": "DONE",
            "review_status": {"status": "PENDING"},
            "label_null_review": {"count": 1, "sha256": "abc", "status": "PENDING"},
            "certified": {"T2_N": 120, "T2_N_multi": 60, "D": 80, "NH_pair": 40, "inner_T2_N_multi": 20},
            "row_artifact_sha256": {},
        },
    )
    _write(
        run_dir / "review_receipts" / "fit-pilot-60.json",
        {
            "batch_id": "fit-pilot-60",
            "status": "IMPORTED",
            "signed_by_agent": False,
        },
    )
    views = private / "v3_pilot42_reaudit_ai01" / "e0"
    views.mkdir(parents=True)
    (views / "views.jsonl").write_text("{}\n", encoding="utf-8")
    decision = decide_g0(
        run_dir,
        {
            "paths": {
                "project_root": str(project),
                "private_reviews_root": str(private),
                "package_root": str(tmp_path),
            }
        },
    )
    assert decision["status"] != "PASS"
    assert "S" in decision["reason_code"]


def test_label_null_stays_pending_in_g0_measurement(tmp_path):
    run_dir = tmp_path / "v3_pilot42_reaudit_ai01"
    _write(
        run_dir / "E0" / "audit.json",
        {
            "split_ok": True,
            "replay_failures": [],
            "schema_drift": [],
            "reverse_mismatch": False,
            "oracle": {"ok": True},
            "fit_unrepresentable": {"T1": 0.05, "T2": 0.01},
            "fit_unrepresentable_counts": {"total": {"T1": 385, "T2": 385}},
            "I_status": "DONE",
            "label_null_review": {"count": 3, "sha256": "abc", "status": "PENDING"},
        },
    )
    decision = decide_g0(run_dir, {"paths": {}})
    assert decision["status"] != "PASS"


def test_missing_private_root_blocks_g0(tmp_path):
    run_dir = tmp_path / "v3_pilot42_reaudit"
    _write(
        run_dir / "E0" / "audit.json",
        {
            "split_ok": True,
            "replay_failures": [],
            "schema_drift": [],
            "reverse_mismatch": False,
            "oracle": {"ok": True},
            "fit_unrepresentable": {"T1": 0.05, "T2": 0.01},
            "fit_unrepresentable_counts": {"total": {"T1": 385, "T2": 385}},
            "I_status": "DONE",
            "review_status": {"status": "COMPLETE"},
            "certified": {"T2_N": 120, "T2_N_multi": 60, "D": 80, "NH_pair": 40, "inner_T2_N_multi": 20},
        },
    )
    decision = decide_g0(run_dir, {"paths": {}})
    assert decision["status"] == "BLOCKED"
    assert "S" in decision["reason_code"]
