"""Read-only final verification. Does not import metrics, engine, or worker, and does not rewrite results."""

from __future__ import annotations

import json
import unicodedata

from gmem.fixv3_fixed19.replay import verify_scope
from gmem.fixv3_fixed19.util import read_json, require, sha_file

K = [4, 12, 13, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50]
SEQS = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
SHORT = {"user", "user is", "user has"}


def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def first_string(text):
    if not isinstance(text, str) or not text.startswith('["'):
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(text, 1)
    except ValueError:
        return None
    return value if isinstance(value, str) else None


def readable(text):
    value = first_string(text)
    if value is None:
        return "MISSING"
    n = norm(value)
    if not any(c.isalnum() for c in n):
        return "EMPTY"
    return "SHORT" if n in SHORT else "READABLE"


def classify(a, b):
    ra, rb = readable(a) == "READABLE", readable(b) == "READABLE"
    if ra and rb:
        return "SAME" if norm(first_string(a)) == norm(first_string(b)) else "CHANGE"
    if ra:
        return "LOSS"
    if rb:
        return "GAIN"
    return "UNKNOWN"


def route(S, C, L):
    require(S + C + L == 14, "HOLD_SCORE", "denominator")
    if L >= 2:
        return "READABILITY_LIMITED"
    if S >= 9 and C <= 4:
        return "POSITION_DEPENDENCE"
    if C >= 10:
        return "PERSISTENT_UNDER_FIXED_POSITIONS"
    return "MIXED_REPORT_ONLY"


def recompute(ctx, tok) -> dict:
    before = {rel: sha_file(ctx.root / rel) for rel in (
        "experiment_artifacts/fixv3_fixed_pos19_01/eval/metrics.json",
        "experiment_artifacts/fixv3_fixed_pos19_01/eval/round_pairs.jsonl",
        "experiment_artifacts/fixv3_fixed_pos19_01/eval/slot_pairs.jsonl",
        "experiment_artifacts/fixv3_fixed_pos19_01/eval/source_pairs.jsonl",
        "experiment_artifacts/fixv3_fixed_pos19_01/pred/seal.json",
        "gmem_research/runs/fixv3_fixed_pos19_01/REPORT.md",
        "gmem_research/runs/fixv3_fixed_pos19_01/decision.json",
    )}
    locks = read_json(ctx.o / "locks/eval.json")
    for rel, digest in locks["files"].items():
        require(sha_file(ctx.root / rel) == digest, "HOLD_SCORE", f"eval lock {rel}")
    replay = verify_scope(ctx, tok, SEQS)
    classes = []
    for seq in K:
        rec = read_json(ctx.request_file(seq))
        a = rec["arms"]["Fixed-J0"]["slots"][1]["text"]
        b = rec["arms"]["Fixed-T1"]["slots"][1]["text"]
        classes.append(classify(a, b))
    S, C, L = classes.count("SAME"), classes.count("CHANGE"), classes.count("LOSS")
    require(S + C + L == 14 and "GAIN" not in classes and "UNKNOWN" not in classes, "HOLD_SCORE", f"K classes {classes}")
    verdict = route(S, C, L)
    saved = read_json(ctx.d / "eval/metrics.json")
    require(saved["S"] == S and saved["C"] == C and saved["L"] == L and saved["verdict"] == verdict, "HOLD_SCORE", "metrics mismatch")
    after = {rel: sha_file(ctx.root / rel) for rel in before}
    require(before == after, "HOLD_SCORE", "final verification changed a locked file")
    return {"replay_pairs": replay["pairs"], "S": S, "C": C, "L": L, "verdict": verdict, "locked_sha_unchanged": True}
