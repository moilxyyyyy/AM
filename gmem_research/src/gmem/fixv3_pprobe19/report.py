"""Render the report-only probe summary from locked tables."""

from __future__ import annotations

from gmem.fixv3_pprobe19.canonical import read_json, write_json
from gmem.fixv3_pprobe19.paths import M


def route_of(sources):
    follow = sum(1 for s in sources if s["seq"] in M and s["category"] == "BOTH_FOLLOW_P" and not s["tie_source"])
    stay = sum(1 for s in sources if s["seq"] in M and s["category"] == "BOTH_STAY" and not s["tie_source"])
    if follow >= 9:
        return "CURRENT_P_SENSITIVE", follow, stay
    if stay >= 9:
        return "CONTEXT_PERSISTS_ON_SWAP", follow, stay
    return "MIXED_OR_UNRESOLVED", follow, stay


def write_report(paths, scored, sources, metrics):
    route, follow, stay = route_of(sources)
    text = (
        f"# FIXV3 P-Probe 19\n\n"
        f"CPU historical verdict check: {metrics['historical_verdict']}. "
        f"Events digest {metrics['events_sha256']}.\n\n"
        f"Main denominator M=13. follow={follow} stay={stay}. candidate_route={route}.\n\n"
        f"semantic=NOT_ASSESSED. coordination=NOT_ESTIMABLE. next_allowed=REPORT_ONLY.\n"
    )
    (paths.u / "REPORT.md").write_text(text, encoding="utf-8")
    cases = ["# Cases\n"]
    for s in sources:
        cases.append(f"- seq {s['seq']}: {s['category']} targets={s['targets']}\n")
    (paths.u / "CASES.md").write_text("".join(cases), encoding="utf-8")
    (paths.u / "OPEN_ISSUES.md").write_text(
        "Historical logits were not retained. UNAVAILABLE items are listed in D/cpu/gaps.json.\n", encoding="utf-8")
    decision = {"original_verify_pilot": "HOLD_REPLAY", "historical_correction": "PASS",
                "cpu_verdict": "PASS", "candidate_route": route, "denominator": 13,
                "semantic": "NOT_ASSESSED", "coordination": "NOT_ESTIMABLE", "next_allowed": "REPORT_ONLY",
                "follow": follow, "stay": stay}
    write_json(paths.u / "decision.json", decision)
    return decision
