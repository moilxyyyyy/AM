"""Extract absolute commit positions from sealed Tail19 J0 rounds. No token ids are exported."""

from __future__ import annotations

import csv
import json

from gmem.fixv3_fixed19.util import read_json, read_jsonl, require, sha_file, write_bytes, write_json, write_jsonl

SCHEDULE_SHA = "7cdfbbe292ec659186213bde15c6f3febbab5dcfcb54e10dfd95576a724644b4"
PANEL = {
    2: (2980, 5), 3: (2459, 5), 4: (3639, 3), 12: (5149, 3), 13: (1889, 3), 16: (4399, 4), 17: (2460, 5),
    19: (2907, 4), 20: (4191, 4), 21: (5648, 3), 25: (5664, 3), 28: (3964, 4), 41: (1970, 3), 42: (3250, 4),
    43: (2540, 2), 45: (2342, 4), 46: (3789, 5), 50: (2847, 4), 53: (1943, 3),
}
SEQ2_HEAD = [[2885, 2986, 3081], [3080, 3077, 2968], [3078, 2971, 3079], [2969, 2970, 3076], [2980, 3075, 2972], [2976, 3074, 2978]]


def position_line(rec) -> bytes:
    rows = rec["arms"]["J0"]["rounds"]
    positions = [[pair[0] for pair in row["commits"]] for row in rows]
    obj = {"seq": rec["seq"], "positions": positions}
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def validate_positions(seq, positions, slot_positions, p, t_star):
    require(isinstance(positions, list) and len(positions) == 64, "HOLD_SCHEDULE", f"rounds seq {seq}")
    pool = []
    for a, b in slot_positions:
        pool.extend(range(a, b + 1))
    flat = []
    slot2 = {0: 0, 1: 0, 2: 0, 3: 0}
    s1 = set(range(slot_positions[1][0], slot_positions[1][1] + 1))
    hits = []
    for t, trip in enumerate(positions, 1):
        require(isinstance(trip, list) and len(trip) == 3, "HOLD_SCHEDULE", f"triple seq {seq} t {t}")
        for q in trip:
            require(type(q) is int and not isinstance(q, bool), "HOLD_SCHEDULE", f"type seq {seq}")
            flat.append(q)
        require(len(set(trip)) == 3, "HOLD_SCHEDULE", f"duplicate in round seq {seq} t {t}")
        slot2[sum(q in s1 for q in trip)] += 1
        if p in trip:
            hits.append(t)
    require(len(flat) == 192 and len(set(flat)) == 192 and set(flat) == set(pool), "HOLD_SCHEDULE", f"coverage seq {seq}")
    require(hits == [t_star], "HOLD_SCHEDULE", f"p rounds seq {seq}: {hits}")
    require(p == slot_positions[0][0] + 95, "HOLD_SCHEDULE", f"p offset seq {seq}")
    return slot2


def extract(ctx) -> dict:
    rows = list(csv.DictReader((ctx.t / "panel/selected.csv").open(encoding="utf-8")))
    require([int(r["seq"]) for r in rows] == list(PANEL), "HOLD_SCHEDULE", "panel order")
    inputs = {r["request_id"]: r for r in read_jsonl(ctx.b / "infer/inputs.jsonl")}
    jraw = {r["request_id"]: r for r in read_jsonl(ctx.b / "pred/raw/FIX-J.jsonl")}
    blob = b""
    panel_rows = []
    hist = {0: 0, 1: 0, 2: 0, 3: 0}
    for row in rows:
        seq, rid = int(row["seq"]), row["request_id"]
        p, t_star = PANEL[seq]
        require(int(row["p"]) == p and int(row["t_star"]) == t_star and rid in inputs, "HOLD_SCHEDULE", f"panel row {seq}")
        rec = read_json(ctx.t / "requests" / f"{seq:03d}.json")
        require(rec["request_id"] == rid and rec["seq"] == seq and rec["p"] == p and rec["t_star"] == t_star, "HOLD_SCHEDULE", f"request identity {seq}")
        line = position_line(rec)
        positions = json.loads(line)["positions"]
        counts = validate_positions(seq, positions, rec["slot_positions"], p, t_star)
        for k, v in counts.items():
            hist[k] += v
        jpos = [[pair[0] for pair in step["commits"]] for step in jraw[rid]["trace"]]
        require(jpos == positions, "HOLD_SCHEDULE", f"B13 J positions differ seq {seq}")
        if seq == 2:
            require(positions[:6] == SEQ2_HEAD, "HOLD_SCHEDULE", "seq 2 head")
        blob += line
        panel_rows.append({"seq": seq, "request_id": rid, "p": p, "t_star": t_star})
    require(hist == {0: 155, 1: 391, 2: 577, 3: 93}, "HOLD_SCHEDULE", f"slot2 histogram {hist}")
    digest = __import__("hashlib").sha256(blob).hexdigest()
    require(digest == SCHEDULE_SHA, "HOLD_SCHEDULE", f"schedule digest {digest}")
    path = ctx.d / "schedule/positions.jsonl"
    if path.is_file():
        require(path.read_bytes() == blob, "HOLD_SCHEDULE", "existing schedule differs")
    else:
        write_bytes(path, blob)
    write_jsonl(ctx.d / "schedule/panel.jsonl", panel_rows)
    out = {"sha256": digest, "rows": 19, "rounds": 1216, "positions": 3648, "slot2_histogram": {str(k): hist[k] for k in hist}}
    write_json(ctx.o / "schedule_check.json", out)
    return out
