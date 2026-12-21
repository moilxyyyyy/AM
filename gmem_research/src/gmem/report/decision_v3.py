"""G0 and G1 decisions recomputed from v3 artifacts. Old gates are not reused."""

from __future__ import annotations

import json
from pathlib import Path

from gmem.manifests import write_json
from gmem.types import Status


def _read(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def decide_g0(run_dir: Path) -> dict:
    audit = _read(run_dir / "E0" / "audit.json")
    missing = []
    if audit is None:
        missing.append("E0/audit.json")
    measured = {}
    reasons = []
    status = Status.HOLD
    reason_code = "audit_missing"
    if audit is not None:
        measured = {
            "split_ok": audit.get("split_ok"),
            "replay_failures": audit.get("replay_failures"),
            "schema_drift": audit.get("schema_drift"),
            "legacy": audit.get("legacy_dev_fragment_check"),
            "fit_unrepresentable": audit.get("fit_unrepresentable"),
            "review": audit.get("review_status"),
            "I_status": audit.get("I_status"),
        }
        if not audit.get("split_ok"):
            reasons.append("split")
        if audit.get("replay_failures"):
            reasons.append("replay")
        if audit.get("schema_drift"):
            reasons.append("schema_drift")
        if audit.get("reverse_mismatch"):
            reasons.append("reverse_check")
        unfit = audit.get("fit_unrepresentable") or {}
        for task, rate in unfit.items():
            if rate is None:
                reasons.append(f"F_missing_{task}")
            elif rate > 0.10:
                reasons.append(f"F_{task}")
        if audit.get("I_status") != "DONE":
            reasons.append("I")
        review = audit.get("review_status") or {}
        if review.get("status") != "COMPLETE":
            reasons.append("S")
        # Human YES counts cannot be invented. Pending review stays HOLD.
        certified = audit.get("certified") or {}
        thresholds = {
            "T2_N": 120,
            "T2_N_multi": 60,
            "D": 80,
            "NH_pair": 40,
            "inner_T2_N_multi": 20,
        }
        for key, need in thresholds.items():
            if certified.get(key, 0) < need:
                reasons.append(key)
        if reasons:
            status = Status.HOLD
            reason_code = "pending:" + ",".join(reasons)
        else:
            status = Status.PASS
            reason_code = "g0_requirements_met"
    decision = {
        "gate": "G0",
        "status": status.value,
        "reason_code": reason_code,
        "measured": measured,
        "thresholds": {
            "fit_unrepresentable_max": 0.10,
            "T2_N": 120,
            "T2_N_multi": 60,
            "D": 80,
            "NH_pair": 40,
            "inner_T2_N_multi": 20,
        },
        "denominators": (audit or {}).get("denominators"),
        "missing": missing,
        "input_sha256": (audit or {}).get("input_sha256"),
        "artifacts": ["E0/audit.json", "reviews/outbox"],
        "resume_command": "python -m gmem review --kind evidence --split dev --action import --config configs/v3/base.yaml --run v3_pilot42",
        "protocol": "gmem-3.0",
        "note": "Pending human review is not a NO. This process does not sign reviews.",
    }
    write_json(run_dir / "decisions" / "G0.json", decision)
    write_json(run_dir / "locks" / "G0.json", decision)
    return decision


def decide_g1(run_dir: Path) -> dict:
    probe = _read(run_dir / "E1" / "summary.json")
    missing = [] if probe else ["E1/summary.json"]
    status = Status.HOLD
    reason = "e1_missing"
    if probe:
        if probe.get("primary_status") == "PASS" and probe.get("smoke_status") == "PASS":
            status = Status.PASS
            reason = "g1_requirements_met"
        elif probe.get("illada_status") == "BLOCKED":
            status = Status.BLOCKED
            reason = "illada_unavailable"
        else:
            status = Status.HOLD
            reason = probe.get("reason_code") or "g1_incomplete"
    decision = {
        "gate": "G1",
        "status": status.value,
        "reason_code": reason,
        "measured": probe or {},
        "thresholds": {"primary_pair": ["ar", "illada"]},
        "denominators": (probe or {}).get("denominators"),
        "missing": missing,
        "input_sha256": (probe or {}).get("input_sha256"),
        "artifacts": ["E1/summary.json"],
        "resume_command": "python -m gmem probe --stage E1 --models ar,illada,dream --config configs/v3/base.yaml --run v3_pilot42 --resume",
        "protocol": "gmem-3.0",
    }
    write_json(run_dir / "decisions" / "G1.json", decision)
    write_json(run_dir / "locks" / "G1.json", decision)
    return decision
