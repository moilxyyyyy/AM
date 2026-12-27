"""Corrected prefix boundary for FIXV3_FIXED_POS19_01.

Reuses the frozen per-arm replay. The only intentional logic change is the
edit-round z check: before t_star the two arms must share z; at t_star the
canvases are rebuilt and must differ at exactly p, 220 -> 2.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path("/data/lxy/agent_memory")


class Reject(Exception):
    pass


def require(cond, message):
    if not cond:
        raise Reject(message)


def rebuild_round(ids, slots, row, arm, p, t_star, digest):
    """Rebuild x/y/z token arrays for one recorded round, starting from canvas x."""
    return None  # filled by verify_pair using the running canvas


def canvases_for_arm(ids, slots, arm_rec, arm, p, t_star, digest):
    x = list(ids)
    pool = set(slots[0] + slots[1])
    built = []
    for t, r in enumerate(arm_rec["rounds"], 1):
        require(r["x_sha256"] == digest(x), f"{arm} x digest t={t}")
        y = list(x)
        for q, v in r["commits"]:
            require(y[q] == 5, f"{arm} commit on written position t={t}")
            y[q] = v
        require(r["y_sha256"] == digest(y), f"{arm} y digest t={t}")
        z = list(y)
        if arm == "Fixed-T1" and t == t_star:
            require(r["edits"] == [[p, 220, 2]] and y[p] == 220, f"{arm} edit log t={t}")
            z[p] = 2
        else:
            require(r["edits"] == [], f"{arm} unexpected edit t={t}")
        require(r["z_sha256"] == digest(z), f"{arm} z digest t={t}")
        built.append({"x": list(x), "y": y, "z": z})
        # committed positions stay written
        for q in pool:
            if x[q] != 5:
                require(z[q] == x[q] or (arm == "Fixed-T1" and t == t_star and q == p), f"{arm} rewritten t={t} q={q}")
        x = z
    return built


def check_prefix(j0_rounds, t1_rounds, j0_built, t1_built, p, t_star, digest):
    for t in range(1, 65):
        a, b = j0_rounds[t - 1], t1_rounds[t - 1]
        ja, jb = j0_built[t - 1], t1_built[t - 1]
        require(a["fixed_positions"] == b["fixed_positions"], f"fixed positions differ t={t}")
        mask_a = [i for i, v in enumerate(ja["x"]) if v == 5]
        mask_b = [i for i, v in enumerate(jb["x"]) if v == 5]
        require(mask_a == mask_b, f"MASK set differs t={t}")
        if t < t_star:
            require(a["x_sha256"] == b["x_sha256"] and a["rank"] == b["rank"] and a["commits"] == b["commits"] and a["y_sha256"] == b["y_sha256"], f"prefix fields t={t}")
            require(a["edits"] == [] and b["edits"] == [], f"early edit t={t}")
            require(ja["z"] == jb["z"] and a["z_sha256"] == b["z_sha256"], f"pre-edit z t={t}")
        elif t == t_star:
            require(a["x_sha256"] == b["x_sha256"] and a["rank"] == b["rank"] and a["commits"] == b["commits"] and a["y_sha256"] == b["y_sha256"], "edit round xy")
            require([p, 220] in a["commits"] and [p, 220] in b["commits"], "natural 220 missing")
            require(a["edits"] == [] and b["edits"] == [[p, 220, 2]], "edit log")
            require(ja["z"] == ja["y"] and a["z_sha256"] == a["y_sha256"], "Fixed-J0 z is not y")
            expect = list(jb["y"])
            require(expect[p] == 220, "Fixed-T1 y is not 220")
            expect[p] = 2
            require(jb["z"] == expect, "Fixed-T1 z is not the single edit")
            diff = [i for i, (u, v) in enumerate(zip(ja["z"], jb["z"])) if u != v]
            require(diff == [p] and ja["z"][p] == 220 and jb["z"][p] == 2, f"z hamming {diff}")
            require(a["z_sha256"] != b["z_sha256"], "edit round z hashes should differ")
            require(a["z_sha256"] == digest(ja["z"]) and b["z_sha256"] == digest(jb["z"]), "edit round z digest")
        else:
            require(a["edits"] == [] and b["edits"] == [], f"late edit t={t}")
    return True


def verify_pair(ctx_root, tok, seq):
    import sys
    sys.path.insert(0, str(ROOT / "gmem_research/src"))
    from gmem.ab.panel import digest
    from gmem.fixv3_fixed19.replay import canvas, load_schedule, replay_arm
    from gmem.fixv3_fixed19.util import Ctx, load_config, read_json, read_jsonl, sha_file

    cfg = load_config(ROOT / "gmem_research/configs/ab/fixv3_fixed19.yaml")
    ctx = Ctx(ROOT, cfg)
    schedule = load_schedule(ctx)
    inputs = {r["request_id"]: r for r in read_jsonl(ctx.b / "infer/inputs.jsonl")}
    rec = read_json(ctx.request_file(seq))
    hist = read_json(ctx.t / "requests" / f"{seq:03d}.json")
    src = inputs[rec["request_id"]]
    ids, slots, digest_fn, req_digest = canvas(tok, src)
    require(rec["input_sha256"] == digest_fn(ids) and rec["request_input_digest"] == req_digest, f"bind {seq}")
    require(rec["freeze_sha256"] == ctx.freeze_sha() and rec["schedule_sha256"] == sha_file(ctx.d / "schedule/positions.jsonl"), f"locks {seq}")
    positions = schedule[seq]
    for arm in ("Fixed-J0", "Fixed-T1"):
        replay_arm(ids, slots, rec["arms"][arm], arm, rec["p"], rec["t_star"], positions, digest_fn, tok)
    j0b = canvases_for_arm(ids, slots, rec["arms"]["Fixed-J0"], "Fixed-J0", rec["p"], rec["t_star"], digest_fn)
    t1b = canvases_for_arm(ids, slots, rec["arms"]["Fixed-T1"], "Fixed-T1", rec["p"], rec["t_star"], digest_fn)
    check_prefix(rec["arms"]["Fixed-J0"]["rounds"], rec["arms"]["Fixed-T1"]["rounds"], j0b, t1b, rec["p"], rec["t_star"], digest_fn)

    # Historical J0 reproduction and historical T1 prefix stay unchanged.
    j0 = rec["arms"]["Fixed-J0"]["rounds"]
    for t in range(64):
        h = hist["arms"]["J0"]["rounds"][t]
        require(j0[t]["commits"] == h["commits"] and j0[t]["x_sha256"] == h["x_sha256"] and j0[t]["y_sha256"] == h["y_sha256"] and j0[t]["z_sha256"] == h["z_sha256"], f"J0 parity seq {seq} t {t+1}")
        require(j0[t]["shadow_commits"] == j0[t]["commits"], f"J0 shadow seq {seq}")
    require([s["token_ids"] for s in rec["arms"]["Fixed-J0"]["slots"]] == [s["token_ids"] for s in hist["arms"]["J0"]["slots"]], f"J0 ids seq {seq}")
    t1 = rec["arms"]["Fixed-T1"]["rounds"]
    for t in range(rec["t_star"]):
        h = hist["arms"]["T1"]["rounds"][t]
        require(t1[t]["x_sha256"] == h["x_sha256"] and t1[t]["y_sha256"] == h["y_sha256"] and t1[t]["z_sha256"] == h["z_sha256"] and t1[t]["commits"] == h["commits"], f"hist T1 prefix seq {seq} t {t+1}")
    nxt = rec["t_star"]
    hist_next = hist["arms"]["T1"]["rounds"][nxt]
    require(t1[nxt]["x_sha256"] == hist_next["x_sha256"], f"t_star+1 x seq {seq}")
    mapping = {q: v for q, v, _h in hist_next["rank"]}
    require([mapping[q] for q in t1[nxt]["fixed_positions"]] == [v for _q, v in t1[nxt]["commits"]], f"t_star+1 ids seq {seq}")
    require(t1[nxt]["shadow_commits"] == hist_next["commits"], f"t_star+1 shadow seq {seq}")
    require(set(t1[nxt]["fixed_positions"]) != {q for q, _v in hist_next["commits"]}, f"t_star+1 sets seq {seq}")
    return {
        "seq": seq,
        "request_id": rec["request_id"],
        "t_star": rec["t_star"],
        "p": rec["p"],
        "edit_commits": t1[rec["t_star"] - 1]["commits"],
        "j0_z": j0[rec["t_star"] - 1]["z_sha256"],
        "t1_z": t1[rec["t_star"] - 1]["z_sha256"],
        "next_j0_commits": j0[nxt]["commits"],
        "next_t1_commits": t1[nxt]["commits"],
        "next_t1_shadow": t1[nxt]["shadow_commits"],
        "request_sha256": sha_file(ctx.request_file(seq)),
        "hist_request_id": hist["request_id"],
    }
