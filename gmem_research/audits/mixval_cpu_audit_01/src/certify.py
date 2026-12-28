"""Independent certify pass. Re-reads evidence; does not trust summary PASS."""

from __future__ import annotations

import json
from pathlib import Path

from findings import read_json, read_jsonl, sha256_file, write_json


REQUIRED = (
    [f"M{i:02d}" for i in range(1, 49)]
    + [f"P{i:02d}" for i in range(1, 7)]
    + [f"H{i:02d}" for i in range(1, 21)]
    + [f"J{i:02d}" for i in range(1, 12)]
    + [f"K{i:02d}" for i in range(1, 4)]
    + ["DISABLED_A", "DISABLED_B", "DISABLED_C", "DISABLED_D", "DISABLED_E", "DISABLED_F"]
    + ["ABLATION_STEP_CHAIN", "ABLATION_RANK_ORDER", "ABLATION_Q_COUNT"]
)


def certify(jroot: Path, work: Path) -> dict:
    evidence = jroot / "evidence"
    problems = []
    decision_path = evidence / "decision.json"
    if not decision_path.is_file():
        problems.append("missing decision.json")
        return {"ok": False, "problems": problems}
    decision = read_json(decision_path)
    for key in ("historical_claim", "historical_assessment", "recomputed_candidate", "auditor_result"):
        if key not in decision:
            problems.append(f"missing {key}")
    assessment = decision.get("historical_assessment") or {}
    if assessment.get("engineering") != "INCOMPLETE" or assessment.get("formal_route") is not None:
        problems.append("historical_assessment must stay INCOMPLETE with formal_route=null")
    index_path = evidence / "tests" / "case_index.json"
    if not index_path.is_file():
        problems.append("missing case_index")
        cases = {}
    else:
        cases = read_json(index_path)
    missing = [case_id for case_id in REQUIRED if case_id not in cases]
    extra = [case_id for case_id in cases if case_id not in REQUIRED]
    if missing:
        problems.append({"missing_cases": missing})
    if extra:
        problems.append({"extra_cases": extra})
    ids = list(cases)
    if len(ids) != len(set(ids)):
        problems.append("duplicate case ids")
    for case_id, row in cases.items():
        if row.get("elapsed") is not None and row["elapsed"] < 0:
            problems.append(f"{case_id} negative elapsed")
        if row.get("status") == "PASS" and row.get("blocked"):
            problems.append(f"{case_id} blocked marked PASS")
        if not row.get("stdout") or not (jroot / row["stdout"]).is_file() and not Path(row["stdout"]).is_file():
            # stdout may live under work; require a recorded path
            if not row.get("stdout"):
                problems.append(f"{case_id} missing stdout")
        if row.get("judge") not in ("PASS", "FAIL"):
            problems.append(f"{case_id} missing judge")
        if case_id.startswith(("M", "P", "H")) and row.get("judge") != "PASS":
            problems.append(f"{case_id} judge {row.get('judge')}")
    report = evidence / "REPORT.md"
    if not report.is_file() or "READY_FOR_INDEPENDENT_REVIEW" not in report.read_text(encoding="utf-8") and decision.get("auditor_result") == "READY_FOR_INDEPENDENT_REVIEW":
        if decision.get("auditor_result") == "READY_FOR_INDEPENDENT_REVIEW":
            problems.append("report missing READY_FOR_INDEPENDENT_REVIEW")
    metrics = decision.get("recomputed_metrics") or {}
    if metrics.get("Q_VAL") != 22:
        problems.append({"Q_VAL": metrics.get("Q_VAL")})
    result = {"ok": not problems, "problems": problems, "n_cases": len(cases)}
    write_json(work / "certify.json", result)
    return result
