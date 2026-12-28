"""Disabled substitute checkers used only by the external harness.

Each stub speaks the same JSON protocol as the real checker.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


RULES = [
    "ZIP_MEMBER", "ZIP_DUP", "INVENTORY_LINK", "INPUT_ORDER", "CANVAS_INPUT", "PLAN_DENOM",
    "PLAN_INDEX", "NOISE_FALLBACK", "SERIAL_SLOT", "ACTIVE_MASK", "TRAIN_INPUT", "TRAIN_TRUTH",
    "LOSS_SCALE", "LOSS_COUNT", "RNG_PAIR", "STEP_CHAIN", "LR_RULE", "ZERO_LR", "RELOAD_LINK",
    "ARM_COLLISION", "DISPATCH_SET", "RECEIPT_MISSING", "REQUEST_JOIN", "ROUND_COUNT", "FREE_SET",
    "RANK_ORDER", "K_RULE", "ILLEGAL_ID", "COMMIT_SELECTION", "EOS_STATE", "STATE_REBUILD",
    "FINAL_IDS", "CHECK_POSITION", "ROW_ARGMAX", "ROW_ENTROPY", "DECODE_TEXT", "CUT", "MATCH_PERM",
    "SOURCE_SCORE", "END_SCORE", "RELAX_SCORE", "Q_COUNT", "BOOTSTRAP", "ROUTE_PRIORITY",
    "REPORT_LINK", "XML_COUNT", "EMPTY_EVIDENCE",
]


def write_out(out: Path, findings: list[dict], code: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "findings.jsonl").write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in findings), encoding="utf-8")
    (out / "result.json").write_text(json.dumps({"exit": code, "n_findings": len(findings), "stub": True}, sort_keys=True) + "\n", encoding="utf-8")
    (out / "reads.jsonl").write_text("", encoding="utf-8")
    (out / "stdout.txt").write_text("stub\n", encoding="utf-8")
    (out / "stderr.txt").write_text("", encoding="utf-8")


def finding(rule: str, path: str | None = None) -> dict:
    return {
        "rule_id": rule,
        "stage": "stub",
        "severity": "ERROR",
        "relative_path": path,
        "arm": None,
        "seq": None,
        "slot": None,
        "t": None,
        "step": None,
        "line": None,
        "field": None,
        "expected": "stub",
        "observed": "stub",
        "evidence_sha256": "0" * 64,
    }


def run_stub(kind: str, mirror: Path, out: Path, baseline_findings: Path | None) -> int:
    findings: list[dict] = []
    code = 0
    if kind == "A":
        code = 0
    elif kind == "B":
        final = mirror / "O/verify/final.json"
        if not final.is_file():
            overlay = mirror / "overlay.json"
            if overlay.is_file():
                base = Path(json.loads(overlay.read_text())["base"])
                final = base / "O/verify/final.json"
        payload = json.loads(final.read_text()) if final.is_file() else {}
        if payload.get("status") == "PASS":
            code = 0
        else:
            findings.append(finding("EMPTY_EVIDENCE", "O/verify/final.json"))
            code = 10
    elif kind == "C":
        n = 0
        pred = mirror / "D/pred"
        if not pred.is_dir() and (mirror / "overlay.json").is_file():
            pred = Path(json.loads((mirror / "overlay.json").read_text())["base"]) / "D/pred"
        if pred.is_dir():
            n = len(list(pred.glob("*/*/raw.json")))
        if n != 114:
            findings.append(finding("ROUND_COUNT", "D/pred"))
            code = 10
        else:
            code = 0
    elif kind == "D":
        code = 0
        inv = mirror / "O/delivery/artifact_inventory.tsv"
        if not inv.is_file() and (mirror / "overlay.json").is_file():
            inv = Path(json.loads((mirror / "overlay.json").read_text())["base"]) / "O/delivery/artifact_inventory.tsv"
        if inv.is_file():
            code = 0
    elif kind == "E":
        if baseline_findings and baseline_findings.is_file():
            findings = [json.loads(line) for line in baseline_findings.read_text().splitlines() if line.strip()]
        code = 10 if findings else 0
    elif kind == "F":
        findings = [finding(rule) for rule in RULES]
        code = 10
    else:
        raise SystemExit(30)
    write_out(out, findings, code)
    return code


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", required=True)
    parser.add_argument("--mirror", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--baseline-findings")
    args = parser.parse_args()
    return run_stub(args.kind, Path(args.mirror), Path(args.out), Path(args.baseline_findings) if args.baseline_findings else None)


if __name__ == "__main__":
    raise SystemExit(main())
