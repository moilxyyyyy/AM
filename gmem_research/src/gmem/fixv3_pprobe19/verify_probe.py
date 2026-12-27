"""Independent checks of published probe outputs. Does not import live or worker."""

from __future__ import annotations

import json
import struct

from gmem.fixv3_pprobe19.canonical import read_json, read_jsonl, require, sha_file
from gmem.fixv3_pprobe19.paths import EVENT_SEQS, M, PILOT
from gmem.fixv3_pprobe19.scores import ORDER, load_rows, score_target


def verify_one(paths, seq, events):
    dest = paths.request_dir(seq)
    event = read_json(dest / "event.json")
    trace = read_jsonl(dest / "trace.jsonl")
    ev = events[seq]
    require(event["tau"] == ev["tau"] and event["p"] == ev["p"] and event["t_star"] == ev["t_star"], "HOLD_PARITY", f"event keys {seq}")
    require(event["targets"] == ev["targets"], "HOLD_PARITY", f"targets {seq}")
    require(len(trace) == 2 * ev["tau"], "HOLD_PARITY", f"trace length {seq}")
    require(event["forwards"] == 2 * ev["tau"] + 2, "HOLD_PARITY", f"forwards {seq}")
    require(sha_file(dest / "trace.jsonl") == event["trace_sha256"] and sha_file(dest / "rows.f32le") == event["rows_sha256"], "HOLD_PARITY", "file digest")
    fixed = json.loads((paths.f / "requests" / f"{seq:03d}.json").read_text())
    for i, row in enumerate(trace):
        arm = "Fixed-J0" if row["branch_arm"] == "J" else "Fixed-T1"
        t = row["t"]
        hist = fixed["arms"][arm]["rounds"][t - 1]
        require(row["x_sha256"] == hist["x_sha256"] and row["fixed_positions"] == hist["fixed_positions"], "HOLD_PARITY", f"prefix x {seq} {t}")
        require(row["proposed_commits"] == hist["commits"], "HOLD_PARITY", f"proposed {seq} {t}")
        if t < ev["tau"]:
            require(row["applied_commits"] == hist["commits"] and row["z_sha256"] == hist["z_sha256"] and row["edits"] == hist["edits"], "HOLD_PARITY", f"commit {seq} {t}")
        else:
            require(row["applied_commits"] == [] and row["edits"] == [] and row["z_sha256"] is None, "HOLD_PARITY", f"event write {seq}")
    blob = (dest / "rows.f32le").read_bytes()
    rows = load_rows(blob, len(ev["targets"]), event["vocab"])
    banned = set(event["banned"])
    scored = []
    for i, (q, a, b) in enumerate(ev["targets"]):
        scored.append(score_target([rows[c][i] for c in range(4)], banned, a, b))
    if seq == 42:
        require([s["tops"] for s in scored] == [[2, 90979, 90979, 2]], "HOLD_CONTROL", "42 tops")
        require(event["input_digests"]["J2"] == event["input_digests"]["T2"] and event["input_digests"]["T220"] == event["input_digests"]["J220"], "HOLD_CONTROL", "42 swap inputs")
        vocab = event["vocab"]
        raw = struct.unpack(f"<{4 * vocab}f", blob)
        require(raw[2 * vocab:3 * vocab] == raw[vocab:2 * vocab] and raw[3 * vocab:] == raw[:vocab], "HOLD_CONTROL", "42 row bytes")
    return {"seq": seq, "targets": scored, "forwards": event["forwards"]}


def verify_phase(paths, seqs):
    events = {json.loads(line)["seq"]: json.loads(line) for line in (paths.d / "cpu/events.jsonl").read_text().splitlines()}
    return [verify_one(paths, seq, events) for seq in seqs]
