"""Gate decisions. Missing evidence stays BLOCKED and is never filled in."""

from __future__ import annotations

from gmem.types import Status


G0_REQUIREMENTS = (
    "sources_pinned",
    "no_lfs_pointers",
    "no_hidden_or_private_gold",
    "schemas_valid",
    "splits_isolated",
    "capacity_frozen",
)


def _g0_check(name: str, item) -> bool:
    if not isinstance(item, dict) or item.get("ok") is not True:
        return False
    if name == "sources_pinned":
        sources = item.get("sources")
        return isinstance(sources, dict) and bool(sources) and all(isinstance(row, dict) and row.get("sha") for row in sources.values())
    if name == "no_lfs_pointers":
        return item.get("checked_files", 0) > 0 and item.get("pointers") == []
    if name == "no_hidden_or_private_gold":
        return item.get("forbidden_hits") == []
    if name == "schemas_valid":
        return isinstance(item.get("counts"), dict) and bool(item["counts"])
    if name == "splits_isolated":
        return item.get("known_conflicts") == 0 and item.get("placement_match") is True
    if name == "capacity_frozen":
        coverage = item.get("coverage") if isinstance(item.get("coverage"), dict) else {}
        return bool(item.get("config")) and item.get("chat_template") is True and coverage.get("T1", 0) >= 0.90 and coverage.get("T2", 0) >= 0.90
    return False


def _visibility_ready(evidence: dict) -> bool:
    visibility = evidence.get("evidence_visibility")
    if not isinstance(visibility, dict):
        return False
    required = {"fragments", "items", "packed_input_hash", "visibility_method", "fragment_visible_rate", "item_visible_rate"}
    return required <= set(visibility) and visibility.get("visibility_method") == "packed_input_turn_alignment" and bool(visibility.get("packed_input_hash"))


def evaluate_gate(gate: str, evidence: dict) -> dict:
    if gate == "G0":
        checks = evidence.get("checks") if isinstance(evidence.get("checks"), dict) else {}
        missing = [name for name in G0_REQUIREMENTS if not _g0_check(name, checks.get(name))]
        replay_ok = evidence.get("replay_checked") == 908 and evidence.get("replay_failures") == []
        visibility_ok = _visibility_ready(evidence)
        human_done = evidence.get("human_review") == "complete" and evidence.get("provisional") is not True
        passed = not missing and replay_ok and visibility_ok and human_done and evidence.get("validation_gold_used") is False
        if passed:
            status = Status.PASS
            reason = "E0 evidence meets every G0 check"
        elif evidence.get("human_review") != "complete" and not missing and replay_ok and visibility_ok:
            status = Status.HOLD
            reason = "PROVISIONAL: automatic evidence is present and human review is pending"
        else:
            status = Status.HOLD
            reason = "missing or failed checks: " + ",".join(missing or ["replay", "visibility", "human_review"])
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
