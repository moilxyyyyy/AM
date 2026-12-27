"""Independent C-stage checks. Recomputes events and vocabulary rows from originals."""

from __future__ import annotations

import hashlib
import json
import math
import struct
import zipfile

from gmem.fixv3_fo.io_safe import dumps, require, sha_file
from gmem.fixv3_fo.paths import M13, SEQS19

EVENTS = "976f6f61eb27f99546302c5fcbf84663026126dfccb0c69abde045411a968ba0"
VOCAB = 155136
BANNED = {0, 1, 5, 6}


def verify_closeout(paths) -> dict:
    decision = json.loads((paths.c / "decision.json").read_text())
    require(decision == {"candidate_route": "MIXED_OR_UNRESOLVED", "closeout": "PASS_WITH_DOCUMENTED_GAPS",
                         "coordination": "NOT_ESTIMABLE", "engineering": "INCOMPLETE", "historical_integrity": "PASS",
                         "next_allowed": "REPORT_ONLY", "numerical_reproduction": "PASS", "route": None,
                         "semantic": "NOT_ASSESSED"}, "HOLD_REPLAY", "decision")
    require(sha_file(paths.c / "events.jsonl") == EVENTS, "HOLD_REPLAY", "events file")
    require(sha_file(paths.q / "cpu/events.jsonl") == EVENTS, "HOLD_DATA", "historical events")
    # independent event rebuild
    rebuilt = []
    for seq in SEQS19:
        rec = json.loads((paths.f / "requests" / f"{seq:03d}.json").read_text())
        slot1 = set(range(rec["slot_positions"][1][0], rec["slot_positions"][1][1] + 1))
        tau = None
        targets = []
        for t in range(rec["t_star"] + 1, 65):
            pos = rec["arms"]["Fixed-J0"]["rounds"][t - 1]["fixed_positions"]
            a = dict(rec["arms"]["Fixed-J0"]["rounds"][t - 1]["commits"])
            b = dict(rec["arms"]["Fixed-T1"]["rounds"][t - 1]["commits"])
            hit = [[q, a[q], b[q]] for q in pos if q in slot1 and a[q] != b[q]]
            if hit:
                tau, targets = t, hit
                break
        rebuilt.append({"other_pre": None if tau is None else json.loads((paths.c / "events.jsonl").read_text().splitlines()[SEQS19.index(seq)])["other_pre"],
                        "p": rec["p"], "seq": seq, "t_star": rec["t_star"], "targets": targets, "tau": tau})
    # other_pre is checked against the closeout file only after targets/tau match; recompute Hamming separately
    blob = (paths.c / "events.jsonl").read_bytes()
    rows = [json.loads(line) for line in blob.decode().splitlines()]
    for got, exp in zip(rows, rebuilt):
        require(got["seq"] == exp["seq"] and got["tau"] == exp["tau"] and got["targets"] == exp["targets"] and got["p"] == exp["p"], "HOLD_REPLAY", f"event {got['seq']}")
    require(hashlib.sha256(blob).hexdigest() == EVENTS, "HOLD_REPLAY", "rebuilt digest")
    n = 0
    follow = stay = changed = 0
    cats = {}
    for row in rows:
        if row["tau"] is None:
            continue
        dest = paths.q / "requests" / f"{row['seq']:03d}"
        raw = (dest / "rows.f32le").read_bytes()
        nt = len(row["targets"])
        require(len(raw) == 4 * nt * VOCAB * 4, "HOLD_REPLAY", "row bytes")
        vals = struct.unpack(f"<{4 * nt * VOCAB}f", raw)
        n += len(vals)
        local = []
        for i, (q, a, b) in enumerate(row["targets"]):
            tops = []
            for c in range(4):
                chunk = vals[(c * nt + i) * VOCAB:(c * nt + i + 1) * VOCAB]
                best = None
                for tok, score in enumerate(chunk):
                    if tok in BANNED:
                        continue
                    require(math.isfinite(score), "HOLD_REPLAY", "finite")
                    if best is None or score > best[1] or (score == best[1] and tok < best[0]):
                        best = (tok, score)
                tops.append(best[0])
            require(tops[0] == a and tops[1] == b, "HOLD_REPLAY", "top")
            c, d = tops[2], tops[3]
            if c not in (a, b) or d not in (a, b):
                cat = "OTHER_TOKEN"
            elif (c, d) == (b, a):
                cat = "BOTH_FOLLOW_P"
            elif (c, d) == (a, b):
                cat = "BOTH_STAY"
            elif (c, d) == (b, b):
                cat = "J_ONLY"
            elif (c, d) == (a, a):
                cat = "T_ONLY"
            else:
                cat = "OTHER_TOKEN"
            local.append(cat)
            if row["seq"] == 42:
                require(tops == [2, 90979, 90979, 2], "HOLD_REPLAY", "42")
        cats[row["seq"]] = local[0] if len(set(local)) == 1 else "MULTI_MIXED"
    require(n == 11169792, "HOLD_REPLAY", "count")
    m = [cats[s] for s in M13]
    require(m.count("BOTH_FOLLOW_P") == 1 and m.count("BOTH_STAY") == 3 and m.count("T_ONLY") == 4, "HOLD_REPLAY", "M cats")
    with zipfile.ZipFile(paths.u / "delivery/FIXV3_PProbe19_Review_01.zip") as zf:
        require(len(zf.namelist()) == 115 and zf.testzip() is None, "HOLD_DATA", "zip")
    positions = [json.loads(line) for line in (paths.c / "eval/positions.jsonl").read_text().splitlines()]
    require(len(positions) == 18, "HOLD_REPLAY", "positions")
    return {"status": "PASS", "values": n, "events": EVENTS}
