"""Independent CPU replay. Does not import engine, worker, or metrics."""

from __future__ import annotations

import json
from types import SimpleNamespace

from gmem.fixv3_fixed19.util import read_json, read_jsonl, require, sha_file

MASK, EOS = 5, 2


def load_schedule(ctx):
    rows = {}
    for line in (ctx.d / "schedule/positions.jsonl").read_text(encoding="utf-8").splitlines():
        obj = json.loads(line)
        require(set(obj) == {"seq", "positions"}, "HOLD_REPLAY", "schedule keys")
        rows[obj["seq"]] = obj["positions"]
    return rows


def canvas(tok, rec):
    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source, request_digest
    from gmem.experiment.h_explore_eval_generate import _dlm_fill_ids

    ids, slots = _dlm_fill_ids(SimpleNamespace(tokenizer=tok, mask_id=5), pseudo_source(rec), rec["plan"], 2)
    return ids, slots, digest, request_digest(rec)


def replay_arm(ids, slots, arm_rec, arm, p, t_star, positions, digest, tok):
    x = list(ids)
    pool = slots[0] + slots[1]
    rounds = arm_rec["rounds"]
    require(len(rounds) == 64 and arm_rec["forwards"] == 64, "HOLD_REPLAY", "rounds")
    edits = 0
    for t, r in enumerate(rounds, 1):
        free = [q for q in pool if x[q] == MASK]
        require(r["t"] == t and r["x_sha256"] == digest(x) and r["free_before"] == len(free) == 195 - 3 * t, "HOLD_REPLAY", f"x t={t}")
        require(r["fixed_positions"] == positions[t - 1] and r["k"] == 3, "HOLD_REPLAY", f"positions t={t}")
        require(len(r["rank"]) == len(free) and {row[0] for row in r["rank"]} == set(free), "HOLD_REPLAY", f"rank set t={t}")
        require(r["rank"] == sorted(r["rank"], key=lambda a: (float.fromhex(a[2]), a[0])), "HOLD_REPLAY", f"rank order t={t}")
        require(r["shadow_commits"] == [[q, v] for q, v, _h in r["rank"][:3]], "HOLD_REPLAY", f"shadow t={t}")
        by_pos = {q: (v, i) for i, (q, v, _h) in enumerate(r["rank"], 1)}
        require(r["commits"] == [[q, by_pos[q][0]] for q in r["fixed_positions"]], "HOLD_REPLAY", f"commits t={t}")
        require(r["check_ids"] == [v for _q, v in r["commits"]], "HOLD_REPLAY", f"check_ids t={t}")
        require(r["chosen_ranks"] == [by_pos[q][1] for q in r["fixed_positions"]], "HOLD_REPLAY", f"ranks t={t}")
        y = list(x)
        for q, v in r["commits"]:
            require(y[q] == MASK and v != MASK, "HOLD_REPLAY", f"commit t={t}")
            y[q] = v
        require(r["y_sha256"] == digest(y), "HOLD_REPLAY", f"y t={t}")
        z = list(y)
        if arm == "Fixed-T1" and t == t_star:
            require(r["edits"] == [[p, 220, 2]] and y[p] == 220, "HOLD_REPLAY", "edit")
            z[p] = 2
            edits += 1
        else:
            require(r["edits"] == [], "HOLD_REPLAY", f"unexpected edit t={t}")
        require(r["z_sha256"] == digest(z), "HOLD_REPLAY", f"z t={t}")
        x = z
    require(edits == (1 if arm == "Fixed-T1" else 0) and digest(x) == arm_rec["final_canvas_sha256"], "HOLD_REPLAY", "final")
    require(all(x[q] != MASK for q in pool), "HOLD_REPLAY", "mask remains")
    for k, s in enumerate(slots):
        token_ids = [x[q] for q in s]
        cut = token_ids.index(EOS) if EOS in token_ids else None
        text = tok.decode(token_ids if cut is None else token_ids[:cut], skip_special_tokens=True)
        slot = arm_rec["slots"][k]
        require(slot["token_ids"] == token_ids and slot["text"] == text and slot["eos_index"] == cut, "HOLD_REPLAY", f"slot {k}")
    return x


def verify_pair(ctx, tok, seq, schedule, inputs, hist_j0, hist_t1) -> dict:
    rec = read_json(ctx.request_file(seq))
    src = inputs[rec["request_id"]]
    ids, slots, digest, req_digest = canvas(tok, src)
    require(rec["input_sha256"] == digest(ids) and rec["request_input_digest"] == req_digest and rec["freeze_sha256"] == ctx.freeze_sha(), "HOLD_REPLAY", f"bind {seq}")
    require(rec["schedule_sha256"] == sha_file(ctx.d / "schedule/positions.jsonl"), "HOLD_REPLAY", "schedule bind")
    positions = schedule[seq]
    finals = {}
    for arm in ("Fixed-J0", "Fixed-T1"):
        finals[arm] = replay_arm(ids, slots, rec["arms"][arm], arm, rec["p"], rec["t_star"], positions, digest, tok)
    j0, t1 = rec["arms"]["Fixed-J0"]["rounds"], rec["arms"]["Fixed-T1"]["rounds"]
    hist = hist_j0[rec["request_id"]]
    for t in range(64):
        require(j0[t]["commits"] == hist["arms"]["J0"]["rounds"][t]["commits"], "HOLD_PARITY", f"J0 commits seq {seq} t {t+1}")
        require(j0[t]["x_sha256"] == hist["arms"]["J0"]["rounds"][t]["x_sha256"] and j0[t]["y_sha256"] == hist["arms"]["J0"]["rounds"][t]["y_sha256"] and j0[t]["z_sha256"] == hist["arms"]["J0"]["rounds"][t]["z_sha256"], "HOLD_PARITY", f"J0 canvas seq {seq} t {t+1}")
        require(j0[t]["shadow_commits"] == j0[t]["commits"], "HOLD_PARITY", f"J0 shadow seq {seq} t {t+1}")
    require([s["token_ids"] for s in rec["arms"]["Fixed-J0"]["slots"]] == [s["token_ids"] for s in hist["arms"]["J0"]["slots"]], "HOLD_PARITY", f"J0 ids seq {seq}")
    require([s["text"] for s in rec["arms"]["Fixed-J0"]["slots"]] == [s["text"] for s in hist["arms"]["J0"]["slots"]], "HOLD_PARITY", f"J0 text seq {seq}")
    t_star = rec["t_star"]
    for t in range(t_star):
        require(j0[t]["x_sha256"] == t1[t]["x_sha256"] and j0[t]["rank"] == t1[t]["rank"] and j0[t]["commits"] == t1[t]["commits"] and j0[t]["y_sha256"] == t1[t]["y_sha256"] and j0[t]["z_sha256"] == t1[t]["z_sha256"], "HOLD_REPLAY", f"prefix seq {seq} t {t+1}")
        ht = hist_t1[rec["request_id"]]["arms"]["T1"]["rounds"][t]
        require(t1[t]["x_sha256"] == ht["x_sha256"] and t1[t]["y_sha256"] == ht["y_sha256"] and t1[t]["z_sha256"] == ht["z_sha256"] and t1[t]["commits"] == ht["commits"], "HOLD_PREFIX", f"hist T1 prefix seq {seq} t {t+1}")
    require(j0[t_star - 1]["y_sha256"] == t1[t_star - 1]["y_sha256"] and j0[t_star - 1]["commits"] == t1[t_star - 1]["commits"], "HOLD_REPLAY", f"edit round y seq {seq}")
    # z differs only at p
    # reconstructed above; check final hamming identity later in metrics
    nxt = t_star  # 0-based index of t_star+1
    hist_next = hist_t1[rec["request_id"]]["arms"]["T1"]["rounds"][nxt]
    require(t1[nxt]["x_sha256"] == hist_next["x_sha256"], "HOLD_PREFIX", f"t_star+1 x seq {seq}")
    mapping = {q: v for q, v, _h in hist_next["rank"]}
    got_ids = [mapping[q] for q in t1[nxt]["fixed_positions"]]
    require(got_ids == [v for _q, v in t1[nxt]["commits"]], "HOLD_PREFIX", f"t_star+1 ids seq {seq}")
    require(t1[nxt]["shadow_commits"] == hist_next["commits"], "HOLD_PREFIX", f"t_star+1 shadow seq {seq}")
    require(set(t1[nxt]["fixed_positions"]) != set(q for q, _v in hist_next["commits"]), "HOLD_PREFIX", f"t_star+1 position sets seq {seq}")
    shadow_pos = {q for q, _v in t1[nxt]["shadow_commits"]}
    off = [q for q in t1[nxt]["fixed_positions"] if q not in shadow_pos]
    deepest = max(t1[nxt]["chosen_ranks"])
    j0_ids = {q: v for q, v in j0[nxt]["commits"]}
    diffs = []
    slot0 = set(range(rec["slot_positions"][0][0], rec["slot_positions"][0][1] + 1))
    slot1 = set(range(rec["slot_positions"][1][0], rec["slot_positions"][1][1] + 1))
    for q, v in t1[nxt]["commits"]:
        if q in j0_ids and j0_ids[q] != v:
            diffs.append({"q": q, "j0": j0_ids[q], "fixed_t1": v, "slot": 0 if q in slot0 else 1, "offset": q - rec["slot_positions"][0][0] if q in slot0 else q - rec["slot_positions"][1][0]})
    return {"seq": seq, "request_id": rec["request_id"], "t_star": t_star, "off_top3": len(off), "deepest_rank": deepest,
            "id_diffs_vs_j0": diffs, "slot1_id_diffs": sum(1 for d in diffs if d["slot"] == 1), "request_sha256": sha_file(ctx.request_file(seq))}


def verify_scope(ctx, tok, seqs) -> dict:
    schedule = load_schedule(ctx)
    inputs = {r["request_id"]: r for r in read_jsonl(ctx.b / "infer/inputs.jsonl")}
    hist_j0, hist_t1 = {}, {}
    for seq in seqs:
        hist = read_json(ctx.t / "requests" / f"{seq:03d}.json")
        hist_j0[hist["request_id"]] = hist
        hist_t1[hist["request_id"]] = hist
    rows = [verify_pair(ctx, tok, seq, schedule, inputs, hist_j0, hist_t1) for seq in seqs]
    return {"seqs": seqs, "rows": rows, "pairs": len(rows)}
