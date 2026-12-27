"""Build CPU supplement tables and check the frozen historical anchors."""

from __future__ import annotations

import json
import unicodedata
from collections import Counter

from gmem.fixv3_pprobe19.canonical import require, write_json, write_jsonl
from gmem.fixv3_pprobe19.cpu_replay import canvas, decode_slot, replay_rounds
from gmem.fixv3_pprobe19.paths import K, SEQS
from gmem.fixv3_pprobe19.select_events import check_events, events_bytes

SHORT = {"user", "user is", "user has"}
ARMS = ("J0", "T1", "Fixed-J0", "Fixed-T1")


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


def load_records(paths):
    tail = {seq: json.loads((paths.t / "requests" / f"{seq:03d}.json").read_text()) for seq in SEQS}
    fixed = {seq: json.loads((paths.f / "requests" / f"{seq:03d}.json").read_text()) for seq in SEQS}
    inputs = {}
    for line in (paths.b / "infer/inputs.jsonl").read_text(encoding="utf-8").splitlines():
        if line:
            rec = json.loads(line)
            inputs[rec["request_id"]] = rec
    return tail, fixed, inputs


def arm_view(tail, fixed, seq):
    return {
        "J0": tail[seq]["arms"]["J0"],
        "T1": tail[seq]["arms"]["T1"],
        "Fixed-J0": fixed[seq]["arms"]["Fixed-J0"],
        "Fixed-T1": fixed[seq]["arms"]["Fixed-T1"],
    }


def build(paths, tok) -> dict:
    tail, fixed, inputs = load_records(paths)
    events = events_bytes(fixed)
    check_events(events)
    round_rows, slot_rows, source_rows = [], [], []
    totals = {"rounds": 0, "ranks": 0, "writes": 0, "positions": 0, "edits": {"Fixed-J0": 0, "Fixed-T1": 0}}
    natural_write_diff = {0: 0, 1: 0}
    for seq in SEQS:
        src = inputs[fixed[seq]["request_id"]]
        ids, slots, digest, req_digest = canvas(tok, src)
        require(fixed[seq]["input_sha256"] == digest(ids) and fixed[seq]["request_input_digest"] == req_digest, "HOLD_CPU", f"canvas {seq}")
        views = arm_view(tail, fixed, seq)
        finals = {}
        for arm in ARMS:
            fixed_arm = arm.startswith("Fixed")
            got = replay_rounds(ids, slots, views[arm]["rounds"], arm, fixed[seq]["p"], fixed[seq]["t_star"], digest, fixed_arm)
            finals[arm] = got
            if fixed_arm:
                totals["rounds"] += 64
                totals["ranks"] += got["ranks"]
                totals["writes"] += got["writes"]
                totals["positions"] += sum(fixed[seq]["length"] for _ in range(64))
                totals["edits"][arm] += got["edits"]
            for k, s in enumerate(slots):
                token_ids = [got["final"][q] for q in s]
                text, cut = decode_slot(tok, token_ids)
                slot = views[arm]["slots"][k]
                require(slot["token_ids"] == token_ids and slot["text"] == text, "HOLD_CPU", f"decode {seq} {arm}")
        # prefix boundary
        j0, t1 = views["Fixed-J0"]["rounds"], views["Fixed-T1"]["rounds"]
        t_star = fixed[seq]["t_star"]
        for t in range(t_star - 1):
            require(j0[t]["z_sha256"] == t1[t]["z_sha256"] and j0[t]["commits"] == t1[t]["commits"], "HOLD_CPU", f"prefix {seq}")
        require(j0[t_star - 1]["y_sha256"] == t1[t_star - 1]["y_sha256"] and j0[t_star - 1]["z_sha256"] != t1[t_star - 1]["z_sha256"], "HOLD_CPU", f"edit z {seq}")
        for t in range(64):
            for slot, bounds in enumerate(fixed[seq]["slot_positions"]):
                lo, hi = bounds
                jc = [(q, v) for q, v in views["J0"]["rounds"][t]["commits"] if lo <= q <= hi]
                tc = [(q, v) for q, v in views["T1"]["rounds"][t]["commits"] if lo <= q <= hi]
                if set(jc) != set(tc):
                    natural_write_diff[slot] += sum(1 for q, v in jc if dict(tc).get(q, v) != v) 
            round_rows.append({"seq": seq, "t": t + 1, "p": fixed[seq]["p"], "t_star": t_star,
                               "J0": views["J0"]["rounds"][t]["commits"], "T1": views["T1"]["rounds"][t]["commits"],
                               "Fixed-J0": j0[t]["commits"], "Fixed-T1": t1[t]["commits"]})
        texts = {}
        for arm in ARMS:
            texts[arm] = [views[arm]["slots"][s]["text"] for s in (0, 1)]
        for slot in (0, 1):
            slot_rows.append({"seq": seq, "slot": slot, "texts": {arm: texts[arm][slot] for arm in ARMS},
                              "natural": classify(texts["J0"][slot], texts["T1"][slot]),
                              "fixed": classify(texts["Fixed-J0"][slot], texts["Fixed-T1"][slot]),
                              "t1_vs_fixed": classify(texts["T1"][slot], texts["Fixed-T1"][slot]),
                              "readable": {arm: readable(texts[arm][slot]) for arm in ARMS}})
        source_rows.append({"seq": seq, "request_id": fixed[seq]["request_id"],
                            "natural": [classify(texts["J0"][s], texts["T1"][s]) for s in (0, 1)],
                            "fixed": [classify(texts["Fixed-J0"][s], texts["Fixed-T1"][s]) for s in (0, 1)],
                            "body_natural": [texts["J0"][s] != texts["T1"][s] for s in (0, 1)],
                            "body_fixed": [texts["Fixed-J0"][s] != texts["Fixed-T1"][s] for s in (0, 1)],
                            "in_K": seq in K})
    require(len(round_rows) == 1216 and len(slot_rows) == 38 and len(source_rows) == 19, "HOLD_CPU", "row counts")
    require(totals["rounds"] == 2432 and totals["ranks"] == 237120 and totals["writes"] == 7296, "HOLD_CPU", f"totals {totals}")
    require(totals["edits"] == {"Fixed-J0": 0, "Fixed-T1": 19}, "HOLD_CPU", "edits")
    require(sum(fixed[s]["t_star"] for s in SEQS) == 71, "HOLD_CPU", "t_star sum")

    def counts(pair, slot):
        c = Counter(r[pair] for r in slot_rows if r["slot"] == slot)
        return [c[k] for k in ("SAME", "CHANGE", "LOSS", "GAIN", "UNKNOWN")]

    anchors = {
        "natural": [counts("natural", 0), counts("natural", 1)],
        "fixed": [counts("fixed", 0), counts("fixed", 1)],
        "t1_vs_fixed": [counts("t1_vs_fixed", 0), counts("t1_vs_fixed", 1)],
    }
    require(anchors["natural"] == [[1, 13, 1, 2, 2], [0, 14, 0, 1, 4]], "HOLD_CPU", f"natural {anchors['natural']}")
    require(anchors["fixed"] == [[4, 11, 0, 1, 3], [2, 12, 0, 2, 3]], "HOLD_CPU", f"fixed {anchors['fixed']}")
    require(anchors["t1_vs_fixed"] == [[2, 13, 1, 1, 2], [1, 14, 0, 1, 3]], "HOLD_CPU", f"t1 {anchors['t1_vs_fixed']}")
    readable_n = [sum(r["readable"][arm] == "READABLE" for r in slot_rows) for arm in ARMS]
    require(readable_n == [29, 31, 29, 32], "HOLD_CPU", f"readable {readable_n}")
    k_from_natural = [r["seq"] for r in slot_rows if r["slot"] == 1 and r["natural"] == "CHANGE"]
    require(k_from_natural == K, "HOLD_CPU", f"K {k_from_natural}")
    k_fixed = [next(r["fixed"] for r in slot_rows if r["seq"] == seq and r["slot"] == 1) for seq in K]
    S, C, L = k_fixed.count("SAME"), k_fixed.count("CHANGE"), k_fixed.count("LOSS")
    require((S, C, L) == (2, 12, 0), "HOLD_CPU", f"SCL {S, C, L}")
    body = {
        "natural": [sum(r["body_natural"][0] for r in source_rows), sum(r["body_natural"][1] for r in source_rows)],
        "fixed": [sum(r["body_fixed"][0] for r in source_rows), sum(r["body_fixed"][1] for r in source_rows)],
    }
    require(body["natural"] == [17, 16] and body["fixed"] == [14, 14], "HOLD_CPU", f"body {body}")

    paths.d.mkdir(parents=True, exist_ok=True)
    (paths.d / "cpu").mkdir(parents=True, exist_ok=True)
    write_jsonl(paths.d / "cpu/round_pairs.jsonl", round_rows)
    write_jsonl(paths.d / "cpu/slot_pairs.jsonl", slot_rows)
    write_jsonl(paths.d / "cpu/source_pairs.jsonl", source_rows)
    (paths.d / "cpu/events.jsonl").write_bytes(events)
    metrics = {"anchors": anchors, "readable": readable_n, "K": K, "S": S, "C": C, "L": L, "body": body,
               "totals": totals, "events_sha256": __import__("hashlib").sha256(events).hexdigest(),
               "historical_verdict": "PERSISTENT_UNDER_FIXED_POSITIONS"}
    write_json(paths.d / "cpu/metrics.json", metrics)
    # blind dispatch panel: only identity and stop round
    import json as _json
    events_rows = [_json.loads(line) for line in events.decode().splitlines()]
    panel = []
    for ev in events_rows:
        if ev["tau"] is None:
            continue
        rid = fixed[ev["seq"]]["request_id"]
        panel.append({"seq": ev["seq"], "request_id": rid, "p": ev["p"], "t_star": ev["t_star"], "stop_t": ev["tau"]})
    require(len(panel) == 14, "HOLD_CPU", "event count")
    (paths.d / "dispatch").mkdir(parents=True, exist_ok=True)
    write_jsonl(paths.d / "dispatch/panel.jsonl", panel)
    return metrics
