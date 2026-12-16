"""Gate decisions. Missing evidence stays BLOCKED and is never filled in."""

from __future__ import annotations

from gmem.types import Status


def evaluate_gate(gate: str, evidence: dict) -> dict:
    if gate == "G0":
        coverage_ok = evidence.get("t1_coverage", 0) >= 0.90 and evidence.get("t2_coverage", 0) >= 0.90
        passed = bool(evidence.get("replay_ok")) and evidence.get("known_conflicts", 1) == 0 and coverage_ok
        passed = passed and bool(evidence.get("visibility_counted"))
        status = Status.PASS if passed else Status.HOLD
        reason = "thresholds met" if passed else "capacity, replay, conflict, or visibility evidence is short"
    elif gate == "G1":
        passed = bool(evidence.get("smoke_ok")) and bool(evidence.get("audit_ok"))
        status = Status.PASS if passed else Status.STOP
        reason = "smoke and canvas audit passed" if passed else "pipeline self-check failed"
    elif gate == "G2":
        new_f1 = evidence.get("odj_new_f1")
        delta = evidence.get("preselected_diff_delta_f1")
        gap = evidence.get("diff_minus_ar")
        multi = evidence.get("odj_minus_ods_multi")
        signal = new_f1 is not None and new_f1 > 0 and (
            (delta is not None and gap is not None and delta >= 0.10 and gap >= -0.10)
            or (multi is not None and multi >= 0.03)
        )
        status = Status.PASS if signal else Status.STOP
        reason = "inner-dev signal meets G2" if signal else "no inner-dev signal; validation stays sealed"
    else:
        status = Status.PENDING
        reason = f"{gate} is reserved until its inputs exist"
        passed = False
    return {
        "gate": gate,
        "status": status.value,
        "passed": passed if gate in {"G0", "G1", "G2"} else False,
        "reason": reason,
        "raw": evidence,
    }
