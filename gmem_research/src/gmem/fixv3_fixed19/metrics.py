"""Mechanical comparison after seal. Writes eval files once."""

from __future__ import annotations

import json
import unicodedata
from collections import Counter

from gmem.fixv3_fixed19.util import read_json, read_jsonl, require, sha_file, write_json, write_jsonl

SHORT = {"user", "user is", "user has"}
K = [4, 12, 13, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50]
SEQS = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]


def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def first_string(text):
    if not text.startswith('["'):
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
    if n in SHORT:
        return "SHORT"
    return "READABLE"


def classify(a, b):
    ra, rb = readable(a) == "READABLE", readable(b) == "READABLE"
    if ra and rb:
        return "SAME" if norm(first_string(a)) == norm(first_string(b)) else "CHANGE"
    if ra:
        return "LOSS"
    if rb:
        return "GAIN"
    return "UNKNOWN"


def route(S, C, L, same_min=9, change_max=4, change_min=10, max_loss=1):
    require(min(S, C, L) >= 0 and S + C + L == 14, "HOLD_SCORE", "K denominator")
    if L >= 2:
        return "READABILITY_LIMITED"
    if S >= same_min and C <= change_max:
        return "POSITION_DEPENDENCE"
    if C >= change_min:
        return "PERSISTENT_UNDER_FIXED_POSITIONS"
    return "MIXED_REPORT_ONLY"


def arm_text(rec, arm, slot):
    return rec["arms"][arm]["slots"][slot]["text"]


def compare(ctx) -> dict:
    freeze = ctx.freeze_sha()
    hist = {seq: read_json(ctx.t / "requests" / f"{seq:03d}.json") for seq in SEQS}
    live = {seq: read_json(ctx.request_file(seq)) for seq in SEQS}
    round_rows, slot_rows, source_rows = [], [], []
    for seq in SEQS:
        h, r = hist[seq], live[seq]
        for t in range(1, 65):
            round_rows.append({"seq": seq, "t": t, "request_id": r["request_id"], "freeze_sha256": freeze,
                               "fixed_positions": r["arms"]["Fixed-J0"]["rounds"][t - 1]["fixed_positions"],
                               "j0_commits": h["arms"]["J0"]["rounds"][t - 1]["commits"],
                               "t1_commits": h["arms"]["T1"]["rounds"][t - 1]["commits"],
                               "fj_commits": r["arms"]["Fixed-J0"]["rounds"][t - 1]["commits"],
                               "ft_commits": r["arms"]["Fixed-T1"]["rounds"][t - 1]["commits"],
                               "ft_chosen_ranks": r["arms"]["Fixed-T1"]["rounds"][t - 1]["chosen_ranks"],
                               "ft_off_top3": len(set(r["arms"]["Fixed-T1"]["rounds"][t - 1]["fixed_positions"]) - {q for q, _v in r["arms"]["Fixed-T1"]["rounds"][t - 1]["shadow_commits"]})})
        classes = {}
        for slot in (0, 1):
            texts = {"J0": arm_text(h, "J0", slot), "T1": arm_text(h, "T1", slot), "Fixed-J0": arm_text(r, "Fixed-J0", slot), "Fixed-T1": arm_text(r, "Fixed-T1", slot)}
            classes[slot] = {"natural": classify(texts["J0"], texts["T1"]), "fixed": classify(texts["Fixed-J0"], texts["Fixed-T1"]), "t1_vs_fixed": classify(texts["T1"], texts["Fixed-T1"])}
            slot_rows.append({"seq": seq, "slot": slot, "request_id": r["request_id"], "freeze_sha256": freeze, "texts": texts,
                              "readable": {k: readable(v) for k, v in texts.items()}, "classes": classes[slot],
                              "eos": {k: (h if k in ("J0", "T1") else r)["arms"][k]["slots"][slot]["eos_index"] for k in texts},
                              "body_changed_natural": texts["J0"] != texts["T1"], "body_changed_fixed": texts["Fixed-J0"] != texts["Fixed-T1"]})
        source_rows.append({"seq": seq, "request_id": r["request_id"], "freeze_sha256": freeze, "in_K": seq in K,
                            "slot0": classes[0], "slot1": classes[1],
                            "body_fixed_0": arm_text(r, "Fixed-J0", 0) != arm_text(r, "Fixed-T1", 0),
                            "body_fixed_1": arm_text(r, "Fixed-J0", 1) != arm_text(r, "Fixed-T1", 1)})
    require(len(round_rows) == 1216 and len(slot_rows) == 38 and len(source_rows) == 19, "HOLD_SCORE", "row counts")
    natural = {slot: Counter(next(s["classes"]["natural"] for s in slot_rows if s["seq"] == seq and s["slot"] == slot) for seq in SEQS) for slot in (0, 1)}
    # historical anchors
    require([natural[0][k] for k in ("SAME", "CHANGE", "LOSS", "GAIN", "UNKNOWN")] == [1, 13, 1, 2, 2], "HOLD_SCORE", f"hist slot0 {natural[0]}")
    require([natural[1][k] for k in ("SAME", "CHANGE", "LOSS", "GAIN", "UNKNOWN")] == [0, 14, 0, 1, 4], "HOLD_SCORE", f"hist slot1 {natural[1]}")
    k_classes = []
    for seq in K:
        cls = next(s["classes"]["fixed"] for s in slot_rows if s["seq"] == seq and s["slot"] == 1)
        require(cls in ("SAME", "CHANGE", "LOSS"), "HOLD_SCORE", f"K class {seq} {cls}")
        k_classes.append({"seq": seq, "class": cls})
    S = sum(x["class"] == "SAME" for x in k_classes)
    C = sum(x["class"] == "CHANGE" for x in k_classes)
    L = sum(x["class"] == "LOSS" for x in k_classes)
    verdict = route(S, C, L)
    metrics = {"freeze_sha256": freeze, "K": K, "S": S, "C": C, "L": L, "k_classes": k_classes, "verdict": verdict,
               "sensitivity": {"loose": route(S, C, L, 8, 5, 9), "strict": route(S, C, L, 10, 3, 11)},
               "natural_slot0": dict(natural[0]), "natural_slot1": dict(natural[1]),
               "fixed_slot0": dict(Counter(s["classes"]["fixed"] for s in slot_rows if s["slot"] == 0)),
               "fixed_slot1": dict(Counter(s["classes"]["fixed"] for s in slot_rows if s["slot"] == 1))}
    (ctx.d / "eval").mkdir(parents=True, exist_ok=True)
    write_jsonl(ctx.d / "eval/round_pairs.jsonl", round_rows)
    write_jsonl(ctx.d / "eval/slot_pairs.jsonl", slot_rows)
    write_jsonl(ctx.d / "eval/source_pairs.jsonl", source_rows)
    write_json(ctx.d / "eval/metrics.json", metrics)
    return metrics
