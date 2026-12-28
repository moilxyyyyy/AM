"""Finding records and JSON helpers for the MIXVAL CPU auditor.

python -I -B findings.py is not a CLI; imported by driver.py.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any


RULE_FIELDS = (
    "rule_id",
    "stage",
    "severity",
    "relative_path",
    "arm",
    "seq",
    "slot",
    "t",
    "step",
    "line",
    "field",
    "expected",
    "observed",
    "evidence_sha256",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def dumps_sorted(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)


def digest_obj(obj: Any) -> str:
    return sha256_bytes(dumps(obj).encode("utf-8"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(dumps_sorted(row) + "\n" for row in rows), encoding="utf-8")


def read_json(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError(f"empty json: {path}")
    return json.loads(text)


def read_jsonl(path: Path) -> list[Any]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def try_json(path: Path):
    try:
        return read_json(path), None
    except Exception as exc:
        return None, repr(exc)


def try_jsonl(path: Path):
    try:
        return read_jsonl(path), None
    except Exception as exc:
        return None, repr(exc)


def finite_number(value: Any) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number)


def flip_hex(text: str) -> str:
    if not text:
        return "0"
    first = text[0]
    repl = "0" if first != "0" else "1"
    return repl + text[1:]


class Findings:
    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.reads: list[dict] = []

    def add(
        self,
        rule_id: str,
        stage: str,
        *,
        severity: str = "ERROR",
        relative_path: str | None = None,
        arm: str | None = None,
        seq: int | None = None,
        slot: int | None = None,
        t: int | None = None,
        step: int | None = None,
        line: int | None = None,
        field: str | None = None,
        expected: Any = None,
        observed: Any = None,
        evidence: Any = None,
    ) -> None:
        payload = {
            "rule_id": rule_id,
            "stage": stage,
            "severity": severity,
            "relative_path": relative_path,
            "arm": arm,
            "seq": seq,
            "slot": slot,
            "t": t,
            "step": step,
            "line": line,
            "field": field,
            "expected": expected,
            "observed": observed,
            "evidence_sha256": digest_obj(evidence if evidence is not None else {"expected": expected, "observed": observed}),
        }
        self.rows.append(payload)

    def note_read(self, path: str, kind: str, n: int | None = None, sha256: str | None = None) -> None:
        self.reads.append({"path": path, "kind": kind, "n": n, "sha256": sha256})

    def keys(self) -> set[tuple]:
        out = set()
        for row in self.rows:
            out.add(
                (
                    row["rule_id"],
                    row["relative_path"],
                    row["arm"],
                    row["seq"],
                    row["slot"],
                    row["t"],
                    row["step"],
                    row["line"],
                    row["field"],
                    digest_obj({"expected": row["expected"], "observed": row["observed"]}),
                )
            )
        return out
