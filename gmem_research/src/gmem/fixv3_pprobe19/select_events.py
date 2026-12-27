"""Select first slot-1 write differences from sealed Fixed19 requests."""

from __future__ import annotations

from gmem.fixv3_pprobe19.canonical import dumps, require, sha_bytes
from gmem.fixv3_pprobe19.paths import SEQS

EVENTS_SHA = "976f6f61eb27f99546302c5fcbf84663026126dfccb0c69abde045411a968ba0"


def written_before(rec, arm):
    written = {}
    states = []
    for row in rec["arms"][arm]["rounds"]:
        states.append(dict(written))
        for q, v in row["commits"]:
            written[q] = v
        for q, _old, new in row["edits"]:
            written[q] = new
    return states


def event_of(rec) -> dict:
    p, t_star = rec["p"], rec["t_star"]
    slot1 = set(range(rec["slot_positions"][1][0], rec["slot_positions"][1][1] + 1))
    slot0 = set(range(rec["slot_positions"][0][0], rec["slot_positions"][0][1] + 1))
    jx = written_before(rec, "Fixed-J0")
    tx = written_before(rec, "Fixed-T1")
    for t in range(t_star + 1, 65):
        pos = rec["arms"]["Fixed-J0"]["rounds"][t - 1]["fixed_positions"]
        require(pos == rec["arms"]["Fixed-T1"]["rounds"][t - 1]["fixed_positions"], "HOLD_CPU", "position table")
        ids_j = {q: v for q, v in rec["arms"]["Fixed-J0"]["rounds"][t - 1]["commits"]}
        ids_t = {q: v for q, v in rec["arms"]["Fixed-T1"]["rounds"][t - 1]["commits"]}
        targets = [[q, ids_j[q], ids_t[q]] for q in pos if q in slot1 and ids_j[q] != ids_t[q]]
        if not targets:
            continue
        left, right = jx[t - 1], tx[t - 1]
        keys = set(left) | set(right)
        diffs = [q for q in keys if left.get(q) != right.get(q)]
        require(all(q in slot0 for q in diffs), "HOLD_CPU", f"diff outside slot 0 seq {rec['seq']}")
        require(left.get(p) == 220 and right.get(p) == 2, "HOLD_CPU", f"p values seq {rec['seq']}")
        return {"seq": rec["seq"], "p": p, "t_star": t_star, "tau": t, "other_pre": len(diffs) - 1, "targets": targets}
    return {"seq": rec["seq"], "p": p, "t_star": t_star, "tau": None, "other_pre": None, "targets": []}


def events_bytes(records) -> bytes:
    rows = [event_of(records[seq]) for seq in SEQS]
    return b"".join(dumps(r) for r in rows)


def check_events(blob: bytes):
    require(sha_bytes(blob) == EVENTS_SHA, "HOLD_CPU", "events digest")
