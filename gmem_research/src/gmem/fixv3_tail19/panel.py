"""Rebuild the 19-source panel from all 57 sealed groups. The CSV is a check, not the selector."""

from __future__ import annotations

import csv
import io

from gmem.fixv3_tail19.util import read_json, read_jsonl, require, sha_file, write_jsonl, write_text

CSV_SHA = "efdea017ab0648add173e5253f7d46ce5a165926a442d4c0d9b99f27d13abc50"
HEADER = "seq,request_id,p,t_star,j_cut0,t_second"


def _j_cut0(token_ids):
    return token_ids.index(2) if 2 in token_ids else 96


def screen(ctx) -> dict:
    inputs = read_jsonl(ctx.b / "infer" / "inputs.jsonl")
    j_rows = {r["request_id"]: r for r in read_jsonl(ctx.b / "pred" / "raw" / "FIX-J.jsonl")}
    require(len(inputs) == 57 and len(j_rows) == 57, "HOLD_PANEL", "parent counts")
    all_rows, selected = [], []
    for seq, rec in enumerate(inputs, 1):
        rid = rec["request_id"]
        dgo = read_json(ctx.g / "requests" / f"{seq:03d}.json")
        raw, rounds = dgo["raw"], dgo["rounds"]
        j = j_rows[rid]
        require(raw["request_id"] == rid and raw["seq"] == seq and raw["plan"] == rec["plan"] and j["plan"] == rec["plan"], "HOLD_PANEL", f"identity seq {seq}")
        require(raw["input_sha256"] == j["input_sha256"] and raw["slot_positions"] == j["slot_positions"], "HOLD_PANEL", f"canvas seq {seq}")
        p = raw["slot_positions"][0][1]
        first = next((r for r in rounds if r["edits"]), None)
        hit = bool(first and first["edits"] == [[p, 220, 2]])
        reason = "selected" if hit else ("no_edit" if first is None else "first_edit_differs")
        j_cut0 = _j_cut0(j["slots"][0]["token_ids"])
        row = {"seq": seq, "request_id": rid, "p": p, "n": rec["plan"]["n"], "hit": hit, "reason": reason,
               "t_star": None if first is None else first["t"], "first_edits": None if first is None else first["edits"], "j_cut0": j_cut0}
        if hit:
            t_star = first["t"]
            later = next((r for r in rounds if r["t"] > t_star and r["edits"]), None)
            require(later is not None, "HOLD_PANEL", f"no later edit seq {seq}")
            jr = next(r for r in rounds if r["t"] == t_star)
            # Historical J commits live in the B13 trace; DINGO commits are in the request rounds.
            j_commits = j["trace"][t_star - 1]["commits"]
            free_ok = True  # checked below from the reconstructed prefix of commits
            row.update({"t_second": later["t"], "j_commits_at_star": j_commits, "dgo_commits_at_star": jr["commits"]})
            selected.append({**row, "t_star": t_star, "t_second": later["t"], "j_cut0": j_cut0, "p": p})
            row["t_second"] = later["t"]
        all_rows.append(row)
    require(len(selected) == 19, "HOLD_PANEL", f"selected {len(selected)}")
    require(all(r["n"] == 2 for r in selected), "HOLD_PANEL", "n")
    # Strong assertions against the sealed traces.
    t_counts = {2: 0, 3: 0, 4: 0, 5: 0}
    second_diff = 0
    t_second_sum = 0
    for s in selected:
        seq, t_star, p = s["seq"], s["t_star"], s["p"]
        t_counts[t_star] = t_counts.get(t_star, 0) + 1
        require(s["j_cut0"] < 95, "HOLD_PANEL", f"j_cut0 seq {seq}")
        require(p == read_json(ctx.g / "requests" / f"{seq:03d}.json")["raw"]["slot_positions"][0][0] + 95, "HOLD_PANEL", f"p offset seq {seq}")
        dgo = read_json(ctx.g / "requests" / f"{seq:03d}.json")
        j = j_rows[s["request_id"]]
        # p still free at t_star: it was not committed in earlier rounds of either arm.
        earlier_j = {q for r in j["trace"][: t_star - 1] for q, _v in r["commits"]}
        earlier_d = {q for r in dgo["rounds"][: t_star - 1] for q, _v in r["commits"]}
        require(p not in earlier_j and p not in earlier_d, "HOLD_PANEL", f"p already committed seq {seq}")
        require([p, 220] in j["trace"][t_star - 1]["commits"] and [p, 220] in dgo["rounds"][t_star - 1]["commits"], "HOLD_PANEL", f"commit 220 seq {seq}")
        for t in range(t_star):
            require(j["trace"][t]["commits"] == dgo["rounds"][t]["commits"], "HOLD_PANEL", f"prefix commits seq {seq} t {t+1}")
        nxt_j = {q for q, _v in j["trace"][t_star]["commits"]}
        nxt_d = {q for q, _v in dgo["rounds"][t_star]["commits"]}
        require(nxt_j != nxt_d, "HOLD_PANEL", f"next commit set seq {seq}")
        slot1 = set(range(dgo["raw"]["slot_positions"][1][0], dgo["raw"]["slot_positions"][1][1] + 1))
        if (nxt_j & slot1) != (nxt_d & slot1):
            second_diff += 1
        t_second_sum += s["t_second"]
        require(43 <= s["t_second"] <= 63, "HOLD_PANEL", f"t_second seq {seq}")
    require(t_counts == {2: 1, 3: 7, 4: 7, 5: 4}, "HOLD_PANEL", f"t_star counts {t_counts}")
    require(second_diff == 5 and t_second_sum == 958, "HOLD_PANEL", f"second slot diffs {second_diff} t_second sum {t_second_sum}")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(HEADER.split(","))
    for s in selected:
        w.writerow([s["seq"], s["request_id"], s["p"], s["t_star"], s["j_cut0"], s["t_second"]])
    text = buf.getvalue()
    locked = (ctx.pkg / "configs" / "ab" / "tail19.csv").read_bytes()
    require(sha_file(ctx.pkg / "configs" / "ab" / "tail19.csv") == CSV_SHA and text.encode("utf-8") == locked, "HOLD_PANEL", "selected csv differs from the locked table")
    ctx.d.mkdir(parents=True, exist_ok=True)
    (ctx.d / "panel").mkdir(parents=True, exist_ok=True)
    write_jsonl(ctx.d / "panel" / "all57.jsonl", all_rows)
    write_text(ctx.d / "panel" / "selected.csv", text)
    return {"selected": 19, "slots": 38, "t_star": t_counts, "second_slot_set_differs": second_diff, "t_second_sum": t_second_sum, "csv_sha256": CSV_SHA}
