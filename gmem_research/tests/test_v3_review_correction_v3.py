import json
from pathlib import Path

import pytest

from gmem.experiment.review_correction_v3 import (
    convert_span_atom,
    convert_support_paths,
    normalize_grok_rows,
    reverse_normalized_rows,
    reverse_support_paths,
)


def test_convert_o_and_n_atoms_and_reverse():
    assert convert_span_atom(["O:000000"]) == ({"ref": "O:000000"}, "O")
    assert convert_span_atom(["N:000010", 0, 196]) == ({"ref": "N:000010", "begin": 0, "end": 196}, "N")
    paths = [[["O:000000"], ["N:000010", 0, 196]]]
    converted, counts = convert_support_paths(paths)
    assert converted == [[{"ref": "O:000000"}, {"ref": "N:000010", "begin": 0, "end": 196}]]
    assert counts == {"O": 1, "N": 1, "atoms": 2}
    assert reverse_support_paths(converted) == paths


@pytest.mark.parametrize(
    "span",
    [
        ["O:000000", 0, 1],
        ["N:000010"],
        ["N:000010", 0],
        ["N:000010", 0, 1, 2],
        ["D:000010", 0, 1],
        ["N:000010", True, 3],
        ["N:000010", 0, False],
        ["N:10", 0, 1],
        "N:000010",
        {"ref": "N:000010", "begin": 0, "end": 1},
    ],
)
def test_unconvertible_spans_are_rejected(span):
    with pytest.raises(ValueError):
        convert_span_atom(span)


def test_normalize_and_reverse_roundtrip():
    original = [
        {
            "row_key": "a",
            "decision": "YES",
            "support_paths": [[["O:000001"], ["N:000008", 0, 10]]],
            "reviewer_role": "primary",
        },
        {
            "row_key": "b",
            "decision": "NO",
            "support_paths": [],
            "reviewer_role": "primary",
        },
    ]
    normalized, audit = normalize_grok_rows(original)
    assert audit["totals"] == {"O": 1, "N": 1, "atoms": 2, "rows": 1}
    restored = reverse_normalized_rows(normalized, original)
    assert restored == original
    assert normalized[0]["decision"] == "YES"
    assert normalized[1]["support_paths"] == []


def test_inner_dev_n_final_candidates_if_present():
    root = Path("/data/lxy/agent_memory")
    grok_cand = root / "Save_temporarily/inner-dev-N_v3_grok_primary_final_candidate.jsonl"
    gemini_cand = root / "Save_temporarily/inner-dev-N_v3_gemini_secondary_final_candidate.jsonl"
    if not grok_cand.is_file() or not gemini_cand.is_file():
        pytest.skip("final candidates are not present")

    from gmem.experiment.review import _index_submission, sha_file
    from gmem.experiment.review_correction_v3 import load_jsonl

    grok_original = root / "Save_temporarily/inner-dev-N_v3_grok_primary.jsonl"
    gemini_original = root / "Save_temporarily/inner-dev-N_v3_gemini_secondary.jsonl"
    grok_return = root / "experiment_artifacts/v3_pilot42_reaudit_grok01/corrections/inner-dev-N/grok_primary/returned/grok_primary_correction.jsonl"
    gemini_return = root / "experiment_artifacts/v3_pilot42_reaudit_grok01/corrections/inner-dev-N/gemini_secondary/returned/gemini_secondary_correction.jsonl"
    assert sha_file(grok_original) == "4cae25c93d531d9d0534212d6729d9ceba2f47d5d540f8ae3836877897bf77a9"
    assert sha_file(gemini_original) == "87ab1c2690c0f05dea2815f44a81dd9dbf02bd5a88343bca4ecf884667c11495"
    assert sha_file(grok_return) == "5c2dfe1123087814583ec0db17eede2528c67b033f669834f16895f3ababe041"
    assert sha_file(gemini_return) == "38730392efdc4b6cfe5d63f4185659a8f108391c91462c937663933673c3f7de"

    outbox = root / "experiment_artifacts/v3_pilot42_reaudit_grok01/outbox/inner-dev-N"
    manifest = json.loads((outbox / "manifest.json").read_text(encoding="utf-8"))
    queue = {row["row_key"]: row for row in load_jsonl(outbox / "queue.jsonl")}
    grok_norm = load_jsonl(root / "Save_temporarily/inner-dev-N_v3_grok_primary_normalized_candidate.jsonl")
    grok_rows = load_jsonl(grok_cand)
    gemini_rows = load_jsonl(gemini_cand)
    gemini_orig = load_jsonl(gemini_original)
    grok_keys = json.loads(
        (root / "experiment_artifacts/v3_pilot42_reaudit_grok01/corrections/inner-dev-N/grok_primary/package_manifest.json").read_text()
    )["row_keys"]
    gemini_keys = json.loads(
        (root / "experiment_artifacts/v3_pilot42_reaudit_grok01/corrections/inner-dev-N/gemini_secondary/package_manifest.json").read_text()
    )["row_keys"]

    assert len(grok_rows) == 321
    assert [row["row_key"] for row in grok_rows] == [row["row_key"] for row in grok_norm]
    unchanged = 0
    grok_ret = {row["row_key"]: row for row in load_jsonl(grok_return)}
    for original, candidate in zip(grok_norm, grok_rows):
        if original["row_key"] not in grok_ret:
            assert candidate == original
            unchanged += 1
        else:
            assert candidate["support_paths"] == grok_ret[original["row_key"]]["support_paths"]
            for field in ("decision", "reason", "scope", "dependency", "reviewer", "reviewer_role", "model_version", "prompt_sha256", "queue_sha256", "round", "submitted_at"):
                assert candidate[field] == original[field]
    assert unchanged == 304
    _index_submission(grok_rows, {row["row_key"] for row in grok_norm}, "grok_cursor_ask", manifest, queue)

    assert len(gemini_rows) == 55
    assert [row["row_key"] for row in gemini_rows] == [row["row_key"] for row in gemini_orig]
    original_lines = gemini_original.read_bytes().splitlines()
    candidate_lines = gemini_cand.read_bytes().splitlines()
    preserved = 0
    restore_key = "05c971c8fc0f55a334894d813184a212055e25ebefaaa0a5cce9f3e71d88ba4d"
    for raw, orig, cand_line, cand in zip(original_lines, gemini_orig, candidate_lines, gemini_rows):
        if orig["row_key"] not in set(gemini_keys):
            assert raw == cand_line
            preserved += 1
        if orig["row_key"] == restore_key:
            assert cand["support_paths"][0][0] == {"ref": "N:000012", "begin": 14, "end": 104}
            assert cand["support_paths"][0][1] == {"ref": "N:000014", "begin": 16, "end": 120}
    assert preserved == 28
    _index_submission(gemini_rows, {row["row_key"] for row in gemini_orig}, "gemini_web", manifest, queue)
