"""Mechanical comparison of sealed J0/T1 pairs. No model calls."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter

from gmem.fixv3_tail19.util import read_json, read_jsonl, require, write_json, write_jsonl, write_text

SHORT = {"user", "user is", "user has"}
SCHEMA = "value_label_time_scope"


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def first_string(text: str):
    if not text.startswith('["'):
        return None
    try:
        value, _end = json.JSONDecoder().raw_decode(text, 1)
    except ValueError:
        return None
    return value if isinstance(value, str) else None


def readable(text: str) -> str:
    value = first_string(text)
    if value is None:
        return "MISSING"
    n = norm(value)
    if not any(c.isalnum() for c in n):
        return "EMPTY"
    if n in SHORT:
        return "SHORT"
    return "READABLE"


def classify(a: str, b: str) -> str:
    ra, rb = readable(a) == "READABLE", readable(b) == "READABLE"
    if ra and rb:
        return "SAME" if norm(first_string(a)) == norm(first_string(b)) else "CHANGE"
    if ra and not rb:
        return "LOSS"
    if rb and not ra:
        return "GAIN"
    return "UNKNOWN"


def parse_item_text(text: str):
    from gmem.experiment.h_explore_eval_generate import parse_item, parse_json_text

    obj, err = parse_json_text(text)
    if err is not None:
        return None
    item, err = parse_item(obj, SCHEMA)
    return None if err else item


def decide(engineering_pass, C1, L1, C0, L0, R0, R1, B0, B1, high=5, low=1, min_r=12, body_low=3) -> str:
    if not engineering_pass:
        return "HOLD"
    if C1 >= high:
        return "CROSS_SLOT_VALUE_SENSITIVE"
    if L1 >= high or C0 >= high or L0 >= high:
        return "LOCAL_OR_READABILITY_SENSITIVE"
    if R0 >= min_r and R1 >= min_r and C0 + L0 <= low and C1 + L1 <= low and max(B0, B1) <= body_low:
        return "WEAK_VISIBLE_EFFECT"
    return "MIXED_OR_UNRESOLVED"


def body_changed(a_text, b_text) -> bool:
    return a_text != b_text


def hamming(a, b, skip=None) -> int:
    return sum(1 for i, (x, y) in enumerate(zip(a, b)) if i != skip and x != y)


def compare(ctx) -> dict:
    inputs = {r["request_id"]: r for r in read_jsonl(ctx.b / "infer" / "inputs.jsonl")}
    dgo = {r["request_id"]: r for r in read_jsonl(ctx.g / "pred" / "raw" / "FIX-J+DINGO.jsonl")}
    freeze = ctx.freeze_sha()
    seqs = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
    round_rows, slot_rows, source_rows = [], [], []
    for seq in seqs:
        rec = read_json(ctx.request_file(seq))
        src = inputs[rec["request_id"]]
        j0, t1 = rec["arms"]["J0"], rec["arms"]["T1"]
        t_star = rec["t_star"]
        first = {"order": None, "set": None, "id": None, "slot1": None}
        slot1 = set(range(rec["slot_positions"][1][0], rec["slot_positions"][1][1] + 1))
        diverged = [False, False]
        for t in range(1, 65):
            a, b = j0["rounds"][t - 1], t1["rounds"][t - 1]
            pa, pb = [q for q, _v in a["commits"]], [q for q, _v in b["commits"]]
            same_multi = sorted(a["commits"]) == sorted(b["commits"])
            order_only = a["commits"] != b["commits"] and same_multi
            set_diff = set(pa) != set(pb)
            id_diff = sum(1 for q, v in a["commits"] if dict(b["commits"]).get(q, v) != v and q in set(pb))
            slot1_diff = (set(pa) & slot1) != (set(pb) & slot1)
            if t > t_star:
                if first["order"] is None and order_only:
                    first["order"] = t
                if first["set"] is None and set_diff:
                    first["set"] = t
                if first["id"] is None and id_diff:
                    first["id"] = t
                if first["slot1"] is None and slot1_diff:
                    first["slot1"] = t
            round_rows.append({"freeze_sha256": freeze, "seq": seq, "request_id": rec["request_id"], "t": t,
                               "j0_commits": a["commits"], "t1_commits": b["commits"], "order_only": order_only, "set_diff": set_diff,
                               "common_id_diff": id_diff, "slot1_set_diff": slot1_diff,
                               "j0_slot_counts": [sum(1 for q, _v in a["commits"] if rec["slot_positions"][j][0] <= q <= rec["slot_positions"][j][1]) for j in (0, 1)],
                               "t1_slot_counts": [sum(1 for q, _v in b["commits"] if rec["slot_positions"][j][0] <= q <= rec["slot_positions"][j][1]) for j in (0, 1)]})
        classes = []
        bodies = []
        values = {"J0": [], "T1": [], "DGO": []}
        for slot in (0, 1):
            ja, ta = j0["slots"][slot], t1["slots"][slot]
            dg = dgo[rec["request_id"]]["slots"][slot]
            cls = classify(ja["text"], ta["text"])
            classes.append(cls)
            changed = body_changed(ja["text"], ta["text"])
            bodies.append(changed)
            skip = 95 if slot == 0 else None
            cut_j, cut_t = ja["eos_index"], ta["eos_index"]
            c_j = 96 if cut_j is None else cut_j
            c_t = 96 if cut_t is None else cut_t
            span = min(c_j, c_t)
            slot_rows.append({
                "freeze_sha256": freeze, "seq": seq, "request_id": rec["request_id"], "slot": slot,
                "j0_text": ja["text"], "t1_text": ta["text"], "dgo_text": dg["text"],
                "j0_readable": readable(ja["text"]), "t1_readable": readable(ta["text"]), "dgo_readable": readable(dg["text"]),
                "class": cls, "body_changed": changed, "norm_changed": norm(ja["text"]) != norm(ta["text"]),
                "j0_eos": cut_j, "t1_eos": cut_t, "eos_shift": None if cut_j is None or cut_t is None else cut_t - cut_j,
                "hamming": hamming(ja["token_ids"], ta["token_ids"], skip),
                "body_hamming": hamming(ja["token_ids"][:span], ta["token_ids"][:span], skip if slot == 0 and skip < span else None),
                "boundary_exposed": slot == 0 and cut_t == 95,
                "j0_item_ok": parse_item_text(ja["text"]) is not None, "t1_item_ok": parse_item_text(ta["text"]) is not None,
            })
            for name, text in (("J0", ja["text"]), ("T1", ta["text"]), ("DGO", dg["text"])):
                values[name].append(first_string(text) if readable(text) == "READABLE" else None)
        pure_swap = None
        counter_changed = None
        if all(v is not None for v in values["J0"] + values["T1"]):
            cj, ct = Counter(norm(v) for v in values["J0"]), Counter(norm(v) for v in values["T1"])
            ordered_diff = [norm(v) for v in values["J0"]] != [norm(v) for v in values["T1"]]
            pure_swap = bool(ordered_diff and cj == ct)
            counter_changed = cj != ct
        source_rows.append({
            "freeze_sha256": freeze, "seq": seq, "request_id": rec["request_id"], "t_star": t_star, "p": rec["p"],
            "class_0": classes[0], "class_1": classes[1], "body_changed_0": bodies[0], "body_changed_1": bodies[1],
            "pure_swap": pure_swap, "counter_changed": counter_changed, "first_divergence": first,
            "boundary_exposed": t1["slots"][0]["eos_index"] == 95,
            "plan_n": src["plan"]["n"],
        })
    require(len(round_rows) == 19 * 64 and len(slot_rows) == 38 and len(source_rows) == 19, "HOLD_SCORE", "row counts")

    def count(slot, label):
        return sum(1 for r in slot_rows if r["slot"] == slot and r["class"] == label)

    summary = {}
    for slot in (0, 1):
        summary[f"slot{slot}"] = {k: count(slot, k) for k in ("SAME", "CHANGE", "LOSS", "GAIN", "UNKNOWN")}
        require(sum(summary[f"slot{slot}"].values()) == 19, "HOLD_SCORE", "class sum")
    C0, C1 = summary["slot0"]["CHANGE"], summary["slot1"]["CHANGE"]
    L0 = summary["slot0"]["LOSS"] + summary["slot0"]["GAIN"]
    L1 = summary["slot1"]["LOSS"] + summary["slot1"]["GAIN"]
    R0 = summary["slot0"]["SAME"] + summary["slot0"]["CHANGE"]
    R1 = summary["slot1"]["SAME"] + summary["slot1"]["CHANGE"]
    B0 = sum(r["body_changed_0"] for r in source_rows)
    B1 = sum(r["body_changed_1"] for r in source_rows)
    verdict = decide(True, C1, L1, C0, L0, R0, R1, B0, B1)
    sensitivity = {str(h): decide(True, C1, L1, C0, L0, R0, R1, B0, B1, high=h) for h in (4, 5, 6)}
    pure = sum(1 for r in source_rows if r["class_1"] == "CHANGE" and r["pure_swap"])
    metrics = {
        "freeze_sha256": freeze, "classes": summary, "C0": C0, "C1": C1, "L0": L0, "L1": L1, "R0": R0, "R1": R1,
        "body_changed_0": B0, "body_changed_1": B1, "either_body": sum(r["body_changed_0"] or r["body_changed_1"] for r in source_rows),
        "both_body": sum(r["body_changed_0"] and r["body_changed_1"] for r in source_rows),
        "pure_swap_in_C1": pure, "C1_minus_pure_swap": C1 - pure, "verdict": verdict, "threshold_sensitivity": sensitivity,
        "readable_hist_expected": {"J0_slot0": 15, "J0_slot1": 14},
        "j0_readable": {"slot0": sum(r["j0_readable"] == "READABLE" for r in slot_rows if r["slot"] == 0),
                        "slot1": sum(r["j0_readable"] == "READABLE" for r in slot_rows if r["slot"] == 1)},
        "dgo_readable": {"slot0": sum(r["dgo_readable"] == "READABLE" for r in slot_rows if r["slot"] == 0),
                         "slot1": sum(r["dgo_readable"] == "READABLE" for r in slot_rows if r["slot"] == 1)},
    }
    require(metrics["j0_readable"] == {"slot0": 15, "slot1": 14}, "HOLD_SCORE", f"J0 readable {metrics['j0_readable']}")
    require(metrics["dgo_readable"] == {"slot0": 18, "slot1": 15}, "HOLD_SCORE", f"DGO readable {metrics['dgo_readable']}")
    (ctx.d / "eval").mkdir(parents=True, exist_ok=True)
    write_jsonl(ctx.d / "eval" / "round_pairs.jsonl", round_rows)
    write_jsonl(ctx.d / "eval" / "slot_pairs.jsonl", slot_rows)
    write_jsonl(ctx.d / "eval" / "source_pairs.jsonl", source_rows)
    write_json(ctx.d / "eval" / "metrics.json", metrics)
    return metrics


def write_cases(ctx) -> None:
    slots = read_jsonl(ctx.d / "eval" / "slot_pairs.jsonl")
    sources = read_jsonl(ctx.d / "eval" / "source_pairs.jsonl")
    by = {}
    for s in slots:
        by.setdefault(s["seq"], []).append(s)
    lines = ["# CASES", "", "Rule-generated paired texts. No factual labels.", ""]
    for src in sources:
        lines.append(f"## seq {src['seq']} `{src['request_id']}`")
        lines.append("")
        lines.append(f"t_star={src['t_star']} p={src['p']} class0={src['class_0']} class1={src['class_1']} pure_swap={src['pure_swap']} boundary_exposed={src['boundary_exposed']}")
        lines.append("")
        lines.append("| slot | arm | readable | eos | text |")
        lines.append("|---:|---|---|---:|---|")
        for s in by[src["seq"]]:
            for arm, text, rd, eos in (("J0", s["j0_text"], s["j0_readable"], s["j0_eos"]), ("T1", s["t1_text"], s["t1_readable"], s["t1_eos"]), ("DGO", s["dgo_text"], s["dgo_readable"], "")):
                safe = text.replace("|", "\\|").replace("\n", "\\n")
                lines.append(f"| {s['slot']} | {arm} | {rd} | {eos} | {safe} |")
        lines.append("")
        lines.append(f"input: experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl request_id={src['request_id']}")
        lines.append("")
    write_text(ctx.o / "CASES.md", "\n".join(lines) + "\n")
