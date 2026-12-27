"""Render the report-only summary from locked tables."""

from __future__ import annotations

from gmem.fixv3_fo.io_safe import read_json, write_json


def write_report(paths, metrics, route):
    text = (
        "# FIXV3 FO matched\n\n"
        f"C engineering=INCOMPLETE, candidate_route=MIXED_OR_UNRESOLVED, route=null.\n\n"
        f"L_MIX={metrics['L_MIX']} L_FO={metrics['L_FO']} dL={metrics['dL']} "
        f"interval=[{metrics['lo']}, {metrics['hi']}].\n"
        f"C MIX/FO={metrics['C_MIX']}/{metrics['C_FO']} S MIX/FO={metrics['S_MIX']}/{metrics['S_FO']}.\n"
        f"candidate_route={route}. semantic=NOT_ASSESSED. next_allowed=REPORT_ONLY.\n"
        "Lexical match is not factual accuracy. inner_dev is a development panel.\n"
    )
    (paths.o / "REPORT.md").write_text(text, encoding="utf-8")
    (paths.o / "CASES.md").write_text("Per-source paired mechanical scores are in D/eval/paired.jsonl.\n", encoding="utf-8")
    (paths.o / "OPEN_ISSUES.md").write_text("Historical P-Probe engineering remains INCOMPLETE. See C/gaps.json.\n", encoding="utf-8")
    write_json(paths.o / "decision.json", {
        "candidate_route": route, "metrics": metrics, "semantic": "NOT_ASSESSED",
        "coordination": "NOT_ESTIMABLE", "next_allowed": "REPORT_ONLY",
        "c_engineering": "INCOMPLETE", "c_route": None,
    })
    return route
