"""Independent CPU replay. Does not import the new engine or worker."""

from __future__ import annotations

from types import SimpleNamespace

from gmem.fixv3_tail19.util import read_json, read_jsonl, require, sha_file

MASK, EOS = 5, 2


def canvas(tok, rec):
    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source, request_digest
    from gmem.experiment.h_explore_eval_generate import _dlm_fill_ids

    ids, slots = _dlm_fill_ids(SimpleNamespace(tokenizer=tok, mask_id=5), pseudo_source(rec), rec["plan"], rec["plan"]["n"])
    return ids, slots, digest(ids), request_digest(rec)


def decode_text(tok, token_ids):
    cut = token_ids.index(EOS) if EOS in token_ids else None
    content = token_ids if cut is None else token_ids[:cut]
    return tok.decode(content, skip_special_tokens=True), cut


def replay_arm(ids, slots, arm_rec, arm, p, t_star, digest, tok) -> dict:
    rounds = arm_rec["rounds"]
    require(len(rounds) == 64 and arm_rec["forwards"] == 64, "HOLD_REPLAY", "round count")
    x = list(ids)
    edits = 0
    rank_n = 0
    for t, r in enumerate(rounds, 1):
        free = [q for s in slots for q in s if x[q] == MASK]
        require(r["t"] == t and r["x_sha256"] == digest(x) and r["free_before"] == len(free) == 192 - 3 * (t - 1), "HOLD_REPLAY", f"x t={t}")
        require(r["k"] == 3 and r["left"] == 65 - t and r["forward_index"] == t and r["finite"] is True, "HOLD_REPLAY", f"header t={t}")
        require(len(r["rank"]) == len(free) and {row[0] for row in r["rank"]} == set(free), "HOLD_REPLAY", f"rank set t={t}")
        rank_n += len(r["rank"])
        for q, v, h in r["rank"]:
            ent = float.fromhex(h)
            require(ent >= -1e-6 and v != MASK, "HOLD_REPLAY", f"rank value t={t}")
        ordered = sorted(r["rank"], key=lambda a: (float.fromhex(a[2]), a[0]))
        require(ordered == r["rank"], "HOLD_REPLAY", f"rank order t={t}")
        require(r["commits"] == [[q, v] for q, v, _h in r["rank"][:3]], "HOLD_REPLAY", f"commits t={t}")
        y = list(x)
        for q, v in r["commits"]:
            require(y[q] == MASK, "HOLD_REPLAY", f"commit mask t={t}")
            y[q] = v
        require(r["y_sha256"] == digest(y), "HOLD_REPLAY", f"y t={t}")
        z = list(y)
        if t == t_star and arm == "T1":
            require(r["edits"] == [[p, 220, 2]] and y[p] == 220, "HOLD_REPLAY", "T1 edit")
            z[p] = 2
            edits += 1
        else:
            require(r["edits"] == [], "HOLD_REPLAY", f"unexpected edit t={t}")
        require(r["z_sha256"] == digest(z), "HOLD_REPLAY", f"z t={t}")
        x = z
    require(rank_n == 6240 and edits == (1 if arm == "T1" else 0), "HOLD_REPLAY", "rank or edit total")
    require(arm_rec["final_canvas_sha256"] == digest(x), "HOLD_REPLAY", "final canvas")
    require(all(x[q] != MASK for s in slots for q in s), "HOLD_REPLAY", "residual mask")
    for k, s in enumerate(slots):
        token_ids = [x[q] for q in s]
        text, cut = decode_text(tok, token_ids)
        slot = arm_rec["slots"][k]
        require(slot["token_ids"] == token_ids and slot["text"] == text and slot["eos_index"] == cut, "HOLD_REPLAY", f"slot {k}")
    return {"rounds": 64, "rank": rank_n, "edits": edits}


def check_request(ctx, tok, seq, inputs_by_id) -> dict:
    from gmem.ab.panel import digest

    path = ctx.request_file(seq)
    rec = read_json(path)
    src = inputs_by_id[rec["request_id"]]
    ids, slots, input_sha, req_digest = canvas(tok, src)
    require(rec["seq"] == seq and rec["input_sha256"] == input_sha and rec["request_input_digest"] == req_digest, "HOLD_REPLAY", f"input seq {seq}")
    require(rec["slot_positions"] == [[s[0], s[-1]] for s in slots] and rec["p"] == slots[0][95] and rec["length"] == len(ids), "HOLD_REPLAY", f"positions seq {seq}")
    require(rec["freeze_sha256"] == ctx.freeze_sha() and set(rec["arms"]) == {"J0", "T1"}, "HOLD_REPLAY", f"arms seq {seq}")
    out = {}
    for arm in ("J0", "T1"):
        out[arm] = replay_arm(ids, slots, rec["arms"][arm], arm, rec["p"], rec["t_star"], digest, tok)
    j0, t1 = rec["arms"]["J0"]["rounds"], rec["arms"]["T1"]["rounds"]
    t_star = rec["t_star"]
    for t in range(t_star - 1):
        require(j0[t]["x_sha256"] == t1[t]["x_sha256"] and j0[t]["y_sha256"] == t1[t]["y_sha256"] and j0[t]["z_sha256"] == t1[t]["z_sha256"], "HOLD_PARITY", f"pre-edit state seq {seq}")
        require(j0[t]["rank"] == t1[t]["rank"] and j0[t]["commits"] == t1[t]["commits"], "HOLD_PARITY", f"pre-edit rank seq {seq}")
    require(j0[t_star - 1]["x_sha256"] == t1[t_star - 1]["x_sha256"] and j0[t_star - 1]["y_sha256"] == t1[t_star - 1]["y_sha256"], "HOLD_PARITY", f"edit round xy seq {seq}")
    require(j0[t_star - 1]["rank"] == t1[t_star - 1]["rank"] and j0[t_star - 1]["commits"] == t1[t_star - 1]["commits"], "HOLD_PARITY", f"edit round rank seq {seq}")
    require(j0[t_star - 1]["edits"] == [] and t1[t_star - 1]["edits"] == [[rec["p"], 220, 2]], "HOLD_PARITY", f"edit record seq {seq}")
    return {"seq": seq, "request_id": rec["request_id"], "replay": out, "sha256": sha_file(path)}


def parity_j(ctx, seq, j_by_id) -> dict:
    rec = read_json(ctx.request_file(seq))
    hist = j_by_id[rec["request_id"]]
    j0 = rec["arms"]["J0"]
    require(j0["final_canvas_sha256"] and rec["input_sha256"] == hist["input_sha256"] and rec["slot_positions"] == hist["slot_positions"], "HOLD_PARITY", f"J canvas seq {seq}")
    for t, (live, old) in enumerate(zip(j0["rounds"], hist["trace"]), 1):
        require(live["active"] == old["active"] and live["commits"] == old["commits"], "HOLD_PARITY", f"J commits seq {seq} t {t}", {"seq": seq, "t": t, "live": live["commits"], "hist": old["commits"]})
    require([s["token_ids"] for s in j0["slots"]] == [s["token_ids"] for s in hist["slots"]], "HOLD_PARITY", f"J final ids seq {seq}")
    return {"seq": seq, "match": True, "rounds": 64}


def prefix_dingo(ctx, seq) -> dict:
    rec = read_json(ctx.request_file(seq))
    hist = read_json(ctx.g / "requests" / f"{seq:03d}.json")
    t_second = None
    # t_second comes from the sealed panel row, not from the worker ticket.
    import csv
    for row in csv.DictReader((ctx.d / "panel" / "selected.csv").open(encoding="utf-8")):
        if int(row["seq"]) == seq:
            t_second = int(row["t_second"])
    require(t_second is not None, "HOLD_PREFIX", "t_second")
    t1 = rec["arms"]["T1"]["rounds"]
    xy = zprev = 0
    entropy = []
    for t in range(1, t_second + 1):
        a, b = t1[t - 1], hist["rounds"][t - 1]
        require(a["x_sha256"] == b["x_sha256"] and a["y_sha256"] == b["y_sha256"] and a["commits"] == b["commits"], "HOLD_PREFIX", f"xy seq {seq} t {t}")
        xy += 1
        if t < t_second:
            require(a["z_sha256"] == b["z_sha256"], "HOLD_PREFIX", f"z seq {seq} t {t}")
            zprev += 1
        else:
            require(a["z_sha256"] == a["y_sha256"] and b["z_sha256"] != b["y_sha256"], "HOLD_PREFIX", f"t_second z seq {seq}")
            require(b["edits"], "HOLD_PREFIX", "historical edit at t_second")
    # next-round commit position sets differ between historical J and DINGO, already a panel assertion; recheck live T1 vs J0 at t_star+1.
    t_star = rec["t_star"]
    live_j = {q for q, _v in rec["arms"]["J0"]["rounds"][t_star]["commits"]}
    live_t = {q for q, _v in rec["arms"]["T1"]["rounds"][t_star]["commits"]}
    return {"seq": seq, "t_second": t_second, "xy": xy, "z_before": zprev, "next_commit_sets_differ": live_j != live_t, "entropy_notes": entropy}


def verify_scope(ctx, tok, seqs) -> dict:
    inputs = {r["request_id"]: r for r in read_jsonl(ctx.b / "infer" / "inputs.jsonl")}
    j_by_id = {r["request_id"]: r for r in read_jsonl(ctx.b / "pred" / "raw" / "FIX-J.jsonl")}
    rows = []
    for seq in seqs:
        require(ctx.request_file(seq).is_file(), "HOLD_REPLAY", f"missing seq {seq}")
        row = check_request(ctx, tok, seq, inputs)
        row["parity"] = parity_j(ctx, seq, j_by_id)
        row["prefix"] = prefix_dingo(ctx, seq)
        rows.append(row)
    return {"seqs": seqs, "rows": rows, "pairs": len(rows)}
