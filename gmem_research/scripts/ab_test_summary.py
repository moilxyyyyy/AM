"""Summarise the two junit files of scope a0-a1 into tests/summary.json."""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def summarize(path: Path) -> dict:
    cases = ET.parse(path).getroot().iter("testcase")
    out = {"passed": 0, "failed": 0, "skipped": 0, "failed_tests": [], "skipped_tests": []}
    for case in cases:
        name = f"{case.get('classname')}::{case.get('name')}"
        problem = case.find("failure")
        if problem is None:
            problem = case.find("error")
        if problem is not None:
            out["failed"] += 1
            text = (problem.get("message") or "") + (problem.text or "")
            out["failed_tests"].append({"test": name, "blocked_by_guard": "GUARD historical artifact open blocked" in text})
        elif case.find("skipped") is not None:
            out["skipped"] += 1
            out["skipped_tests"].append({"test": name, "reason": case.find("skipped").get("message")})
        else:
            out["passed"] += 1
    return out


if __name__ == "__main__":
    out = Path(sys.argv[1])
    payload = {"ab": summarize(out / "junit_ab.xml"), "all": summarize(out / "junit_all.xml")}
    (out / "summary.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: {x: v[x] for x in ("passed", "failed", "skipped")} for k, v in payload.items()}))
    print([(f["test"], f["blocked_by_guard"]) for f in payload["all"]["failed_tests"]])
    print(payload["all"]["skipped_tests"])
