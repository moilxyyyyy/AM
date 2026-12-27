"""Build the locked MIX/FO schedules and anonymous panel indexes."""

from __future__ import annotations

import hashlib
import json
import random

from gmem.fixv3_fo.io_safe import array_line, require, sha_bytes, write_json, write_jsonl

MIX_SHA = "87ef75443b28cce3d1818ce93d463bf45454eb092e0bf678a99925f41a90be55"
FO_SHA = "7fae67bb4f91d33a1e1a901ace473d9888d40a24f5906d409da93c9c98e5d6d3"


def schedules(rows):
    mix, fo = [], []
    for e in range(3):
        order = list(range(926))
        random.Random(42 + e).shuffle(order)
        for o, i in enumerate(order):
            r = rows[i]
            step = e * 58 + o // 16 + 1
            denom = min(16, 926 - 16 * (o // 16))
            raw = hashlib.sha256(f"fo1|42|{e}|{i}".encode()).digest()
            drop_seed = int.from_bytes(raw[:8], "big") % (2**63)
            entry = [step, e, o, i, denom, r["mode"], r["uid"], drop_seed]
            mix.append(entry)
            if r["mode"] == "FILL":
                fo.append(entry)
    return mix, fo


def schedule_bytes(plan) -> bytes:
    return b"".join(array_line(v) for v in plan)


def build_panel(paths) -> dict:
    rows = [json.loads(line) for line in (paths.b / "freeze/train.jsonl").read_text().splitlines() if line]
    require(len(rows) == 926, "HOLD_DATA", "train rows")
    mix, fo = schedules(rows)
    require(sha_bytes(schedule_bytes(mix)) == MIX_SHA and sha_bytes(schedule_bytes(fo)) == FO_SHA, "HOLD_DATA", "schedule digest")
    require(fo[0] == [1, 0, 3, 685, 16, "FILL", fo[0][6], 3127323236355398212], "HOLD_DATA", "first FO row")
    paths.d.mkdir(parents=True, exist_ok=True)
    (paths.d / "panel").mkdir(exist_ok=True)
    if not (paths.d / "panel/MIX.jsonl").exists():
        write_jsonl(paths.d / "panel/MIX.jsonl", mix, arrays=True)
        write_jsonl(paths.d / "panel/FO.jsonl", fo, arrays=True)
        train_index = []
        for i, row in enumerate(rows):
            train_index.append({
                "i": i, "uid": row["uid"], "group_key_sha256": hashlib.sha256(row["group_key"].encode()).hexdigest(),
                "mode": row["mode"], "view_hash": row["view_hash"], "weight": row["weight"],
                "n": row["plan"]["n"], "target_sha256": hashlib.sha256(json.dumps(row["target"], ensure_ascii=False, separators=(",", ":")).encode()).hexdigest(),
            })
        write_jsonl(paths.d / "panel/train_index.jsonl", train_index)
        inputs = [json.loads(line) for line in (paths.b / "infer/inputs.jsonl").read_text().splitlines() if line]
        require(len(inputs) == 57, "HOLD_DATA", "eval rows")
        eval_index = [{"seq": n, "request_id": rec["request_id"], "plan": rec["plan"]} for n, rec in enumerate(inputs, 1)]
        write_jsonl(paths.d / "panel/eval_index.jsonl", eval_index)
        write_json(paths.d / "panel/counts.json", {
            "train_rows": 926, "fill_rows": 308, "mix_exposures": 2778, "fo_exposures": 924,
            "eval_sources": 57, "mix_sha256": MIX_SHA, "fo_sha256": FO_SHA,
        })
    # W projections: FO gets FILL rows only
    paths.w.mkdir(parents=True, exist_ok=True)
    fit = {json.loads(line)["uid"]: json.loads(line) for line in (paths.b / "freeze/fit_inputs.jsonl").read_text().splitlines() if line}
    (paths.w / "proj").mkdir(exist_ok=True)
    mix_path = paths.w / "proj/MIX_rows.jsonl"
    fo_path = paths.w / "proj/FO_rows.jsonl"
    if not mix_path.exists():
        mix_path.write_bytes(b"".join(json.dumps({"i": i, "row": rows[i], "source": fit[rows[i]["uid"]]}, ensure_ascii=False, separators=(",", ":")).encode() + b"\n" for i in range(926)))
        fo_rows = [(i, rows[i]) for i in range(926) if rows[i]["mode"] == "FILL"]
        require(len(fo_rows) == 308, "HOLD_DATA", "fill rows")
        fo_path.write_bytes(b"".join(json.dumps({"i": i, "row": row, "source": fit[row["uid"]]}, ensure_ascii=False, separators=(",", ":")).encode() + b"\n" for i, row in fo_rows))
    return {"mix": MIX_SHA, "fo": FO_SHA}
