"""Independent inner-dev-N v3 format normalization and targeted correction packages.

This module does not write inbox files, import a batch, generate a ChatGPT
packet, or change receipts, ledgers, or G0. Original submissions stay unchanged.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

from gmem.experiment.review import (
    REVIEW_PROTOCOL_V3,
    _validate_decision_row,
    parse_visible_text,
    sha_bytes,
    sha_file,
)
from gmem.manifests import atomic_write, write_json
from gmem.state.wire import dumps, dumps_sorted

O_REF = re.compile(r"^O:\d{6}$")
N_REF = re.compile(r"^N:\d{6}$")
GROK_ORIGINAL_SHA = "4cae25c93d531d9d0534212d6729d9ceba2f47d5d540f8ae3836877897bf77a9"
GEMINI_ORIGINAL_SHA = "87ab1c2690c0f05dea2815f44a81dd9dbf02bd5a88343bca4ecf884667c11495"
GROK_PROMPT_SHA = "98954393ded65f37b39603965623bc3b50680486aee811fbedd1a9bfbf90c62b"
GEMINI_PROMPT_SHA = "15e2da05898b0396aec2c64eae8b9cc3e022ad4a4cb97f417283da2f5d0ffe82"
GROK_QUEUE_SHA = "bcdcf5046e51dec22a4d0a00cf27705598253201b7160da1e94d8852d4d65a76"
GEMINI_QUEUE_SHA = "da90830e88de04b8f51e1d59a206b768a2c7630b8bbb4fcc73c6695afd23ce1d"


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> str:
    text = "".join(dumps(row) + "\n" for row in rows)
    atomic_write(path, text)
    return sha_file(path)


def _is_int(value) -> bool:
    return type(value) is int


def convert_span_atom(span):
    if isinstance(span, dict):
        raise ValueError("refusing to convert an already-object span during Grok normalization")
    if not isinstance(span, list):
        raise ValueError("support span is not a convertible array")
    if len(span) == 1 and isinstance(span[0], str) and O_REF.match(span[0]):
        return {"ref": span[0]}, "O"
    if (
        len(span) == 3
        and isinstance(span[0], str)
        and N_REF.match(span[0])
        and _is_int(span[1])
        and _is_int(span[2])
    ):
        return {"ref": span[0], "begin": span[1], "end": span[2]}, "N"
    raise ValueError(f"unconvertible support span: {span!r}")


def reverse_span_atom(span):
    if not isinstance(span, dict) or not isinstance(span.get("ref"), str):
        raise ValueError("normalized span is missing ref")
    ref = span["ref"]
    extra = set(span) - {"ref", "begin", "end"}
    if extra:
        raise ValueError("normalized span has extra fields")
    if O_REF.match(ref):
        if "begin" in span or "end" in span:
            raise ValueError("normalized O span must not include begin/end")
        return [ref]
    if N_REF.match(ref):
        if not _is_int(span.get("begin")) or not _is_int(span.get("end")):
            raise ValueError("normalized N span requires integer begin/end")
        return [ref, span["begin"], span["end"]]
    raise ValueError(f"normalized span ref is not reversible: {ref}")


def convert_support_paths(paths):
    if not isinstance(paths, list):
        raise ValueError("support_paths must be a list")
    converted = []
    counts = {"O": 0, "N": 0, "atoms": 0}
    for path in paths:
        if not isinstance(path, list) or not path:
            raise ValueError("support path must be a non-empty AND list")
        new_path = []
        for span in path:
            atom, kind = convert_span_atom(span)
            new_path.append(atom)
            counts[kind] += 1
            counts["atoms"] += 1
        converted.append(new_path)
    return converted, counts


def reverse_support_paths(paths):
    if not isinstance(paths, list):
        raise ValueError("support_paths must be a list")
    reversed_paths = []
    for path in paths:
        if not isinstance(path, list) or not path:
            raise ValueError("support path must be a non-empty AND list")
        reversed_paths.append([reverse_span_atom(span) for span in path])
    return reversed_paths


def normalize_grok_rows(rows: list[dict]) -> tuple[list[dict], dict]:
    normalized = []
    changes = []
    totals = {"O": 0, "N": 0, "atoms": 0, "rows": 0}
    for index, row in enumerate(rows, 1):
        new_row = dict(row)
        paths = row.get("support_paths")
        needs = False
        if isinstance(paths, list):
            for path in paths:
                if isinstance(path, list) and any(isinstance(span, list) for span in path):
                    needs = True
                    break
        if needs:
            converted, counts = convert_support_paths(paths)
            new_row["support_paths"] = converted
            totals["O"] += counts["O"]
            totals["N"] += counts["N"]
            totals["atoms"] += counts["atoms"]
            totals["rows"] += 1
            changes.append(
                {
                    "line": index,
                    "row_key": row.get("row_key"),
                    "before": paths,
                    "after": converted,
                    "O": counts["O"],
                    "N": counts["N"],
                }
            )
        elif paths not in (None, []):
            # Already-official rows stay unchanged; empty paths stay empty.
            for path in paths:
                if not isinstance(path, list):
                    raise ValueError("support path must be a list")
                for span in path:
                    if not isinstance(span, dict):
                        raise ValueError("non-empty unconverted span remains")
        normalized.append(new_row)
    return normalized, {"totals": totals, "changes": changes}


def reverse_normalized_rows(rows: list[dict], original_rows: list[dict]) -> list[dict]:
    if len(rows) != len(original_rows):
        raise ValueError("normalized row count does not match original")
    restored = []
    for row, original in zip(rows, original_rows):
        new_row = dict(row)
        if original.get("support_paths") == []:
            if row.get("support_paths") != []:
                raise ValueError("empty support_paths changed during normalization")
        elif any(isinstance(span, list) for path in (original.get("support_paths") or []) for span in path):
            new_row["support_paths"] = reverse_support_paths(row.get("support_paths"))
        restored.append(new_row)
    return restored


def diagnose_row(row: dict, queue_row: dict, manifest: dict, expected: set[str], reviewer: str) -> dict:
    try:
        _validate_decision_row(row, expected, reviewer, manifest, {queue_row["row_key"]: queue_row})
        return {"ok": True, "error": None, "illegal_spans": []}
    except Exception as exc:
        blocks = parse_visible_text(queue_row.get("visible_text") or "")
        illegal = []
        for path_index, path in enumerate(row.get("support_paths") or []):
            if not isinstance(path, list):
                continue
            for span_index, span in enumerate(path):
                if not isinstance(span, dict) or not isinstance(span.get("ref"), str):
                    illegal.append(
                        {
                            "path_index": path_index,
                            "span_index": span_index,
                            "issue": "span_not_object",
                            "submitted_span": span,
                        }
                    )
                    continue
                ref = span["ref"]
                block = blocks.get(ref)
                if block is None:
                    illegal.append(
                        {
                            "path_index": path_index,
                            "span_index": span_index,
                            "issue": "ref_not_visible",
                            "ref": ref,
                            "submitted_span": span,
                        }
                    )
                    continue
                if block["kind"] == "O":
                    if "begin" in span or "end" in span:
                        illegal.append(
                            {
                                "path_index": path_index,
                                "span_index": span_index,
                                "issue": "O_ref_has_begin_end",
                                "ref": ref,
                                "submitted_span": span,
                            }
                        )
                    continue
                begin, end = span.get("begin"), span.get("end")
                text = block["text"]
                if type(begin) is not int or type(end) is not int or begin < 0 or end <= begin or end > len(text):
                    illegal.append(
                        {
                            "path_index": path_index,
                            "span_index": span_index,
                            "issue": "dialogue_begin_end_out_of_range",
                            "ref": ref,
                            "role": block.get("role"),
                            "submitted_span": span,
                            "parsed_text_len": len(text),
                            "legal_range": {"begin_min": 0, "end_max": len(text)},
                            "span_rule": "0-based, end-exclusive, Python Unicode code points, measured on parsed dialogue body after role prefix",
                        }
                    )
        return {"ok": False, "error": str(exc), "illegal_spans": illegal}


def write_zip(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)
    temporary.replace(path)


def inspect_zip(path: Path, expected_members: list[str], disk_files: dict[str, Path]) -> dict:
    report = {"path": str(path), "sha256": sha_file(path), "crc_ok": False, "members": [], "byte_equal": {}}
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        report["crc_ok"] = bad is None
        report["crc_error_member"] = bad
        names = archive.namelist()
        report["members"] = names
        if sorted(names) != sorted(expected_members):
            report["member_mismatch"] = {"actual": names, "expected": expected_members}
        for name in names:
            payload = archive.read(name)
            report["byte_equal"][name] = payload == disk_files[name].read_bytes()
    report["ok"] = report["crc_ok"] and "member_mismatch" not in report and all(report["byte_equal"].values())
    return report
