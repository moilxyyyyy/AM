"""C-stage CPU closeout of the sealed P-Probe19 artifacts. No model load."""

from __future__ import annotations

import hashlib
import json
import math
import struct
import subprocess
import zipfile
from collections import Counter
from pathlib import Path

from gmem.fixv3_fo.io_safe import dumps, require, sha_file, write_json, write_jsonl
from gmem.fixv3_fo.paths import EVENT_SEQS, M13, SEQS19

EVENTS_SHA = "976f6f61eb27f99546302c5fcbf84663026126dfccb0c69abde045411a968ba0"
VOCAB = 155136
BANNED = {0, 1, 5, 6}
ORDER = ("J220", "T2", "J2", "T220")


def _events_from_fixed(paths):
    rows = []
    for seq in SEQS19:
        rec = json.loads((paths.f / "requests" / f"{seq:03d}.json").read_text())
        p, t_star = rec["p"], rec["t_star"]
        slot1 = set(range(rec["slot_positions"][1][0], rec["slot_positions"][1][1] + 1))
        written = {"Fixed-J0": {}, "Fixed-T1": {}}
        states = {"Fixed-J0": [], "Fixed-T1": []}
        for arm in written:
            for row in rec["arms"][arm]["rounds"]:
                states[arm].append(dict(written[arm]))
                for q, v in row["commits"]:
                    written[arm][q] = v
                for q, _a, b in row["edits"]:
                    written[arm][q] = b
        found = None
        for t in range(t_star + 1, 65):
            pos = rec["arms"]["Fixed-J0"]["rounds"][t - 1]["fixed_positions"]
            ids_j = dict(rec["arms"]["Fixed-J0"]["rounds"][t - 1]["commits"])
            ids_t = dict(rec["arms"]["Fixed-T1"]["rounds"][t - 1]["commits"])
            targets = [[q, ids_j[q], ids_t[q]] for q in pos if q in slot1 and ids_j[q] != ids_t[q]]
            if targets:
                left, right = states["Fixed-J0"][t - 1], states["Fixed-T1"][t - 1]
                keys = set(left) | set(right)
                diffs = [q for q in keys if left.get(q) != right.get(q)]
                found = {"other_pre": len(diffs) - 1, "p": p, "seq": seq, "t_star": t_star, "targets": targets, "tau": t}
                break
        rows.append(found or {"other_pre": None, "p": p, "seq": seq, "t_star": t_star, "targets": [], "tau": None})
    blob = b"".join(dumps(r) for r in rows)
    require(hashlib.sha256(blob).hexdigest() == EVENTS_SHA, "HOLD_REPLAY", "events")
    return rows, blob


def _legal_top(row):
    best = None
    ties = []
    for tok, score in enumerate(row):
        if tok in BANNED:
            continue
        require(math.isfinite(score), "HOLD_REPLAY", "nonfinite")
        if best is None or score > best[1] or (score == best[1] and tok < best[0]):
            best = (tok, score)
    for tok, score in enumerate(row):
        if tok not in BANNED and score == best[1]:
            ties.append(tok)
    return best[0], ties


def _classify(a, b, c, d):
    if c not in (a, b) or d not in (a, b):
        return "OTHER_TOKEN"
    if (c, d) == (b, a):
        return "BOTH_FOLLOW_P"
    if (c, d) == (a, b):
        return "BOTH_STAY"
    if (c, d) == (b, b):
        return "J_ONLY"
    if (c, d) == (a, a):
        return "T_ONLY"
    return "OTHER_TOKEN"


def _score_requests(paths, events):
    conditions, positions, sources = [], [], []
    n_values = 0
    for seq in SEQS19:
        ev = next(r for r in events if r["seq"] == seq)
        if ev["tau"] is None:
            sources.append({"seq": seq, "category": "NO_EVENT", "has_change": None, "tie_source": None, "targets": []})
            continue
        dest = paths.q / "requests" / f"{seq:03d}"
        event = json.loads((dest / "event.json").read_text())
        require(event["targets"] == ev["targets"] and event["tau"] == ev["tau"], "HOLD_REPLAY", f"event {seq}")
        blob = (dest / "rows.f32le").read_bytes()
        n_t = len(ev["targets"])
        require(len(blob) == 4 * n_t * VOCAB * 4, "HOLD_REPLAY", f"bytes {seq}")
        vals = struct.unpack(f"<{4 * n_t * VOCAB}f", blob)
        n_values += len(vals)
        cats = []
        tie_source = False
        change = False
        scored = []
        for i, (q, a, b) in enumerate(ev["targets"]):
            rows4 = []
            tops = []
            for c in range(4):
                start = (c * n_t + i) * VOCAB
                row = vals[start:start + VOCAB]
                rows4.append(row)
                top, ties = _legal_top(row)
                tops.append(top)
                if len(ties) > 1:
                    tie_source = True
                conditions.append({"seq": seq, "q": q, "condition": ORDER[c], "top1": top, "tie_ids": ties, "a": a, "b": b})
            require(tops[0] == a and tops[1] == b and a != b, "HOLD_REPLAY", f"baseline {seq} {q}")
            m = [rows4[k][b] - rows4[k][a] for k in range(4)]
            cat = _classify(a, b, tops[2], tops[3])
            cats.append(cat)
            change = change or tops[2] != a or tops[3] != b
            item = {"seq": seq, "q": q, "a": a, "b": b, "c": tops[2], "d": tops[3], "tops": tops, "m": m,
                    "p_J": m[2] - m[0], "p_T": m[1] - m[3], "category": cat, "tie_any": any(len(_legal_top(r)[1]) > 1 for r in rows4)}
            positions.append(item)
            scored.append(item)
        if seq == 42:
            require(tops == [2, 90979, 90979, 2], "HOLD_REPLAY", "42 tops")
            require(event["input_digests"]["J2"] == event["input_digests"]["T2"], "HOLD_REPLAY", "42 inputs")
        category = cats[0] if len(set(cats)) == 1 else "MULTI_MIXED"
        sources.append({"seq": seq, "category": category, "has_change": change, "tie_source": tie_source, "targets": scored, "in_M": seq in M13})
    require(n_values == 11169792, "HOLD_REPLAY", f"values {n_values}")
    require(len(conditions) == 72 and len(positions) == 18 and len(sources) == 19, "HOLD_REPLAY", "row counts")
    m_sources = [s for s in sources if s["seq"] in M13]
    counts = Counter(s["category"] for s in m_sources)
    require(counts["BOTH_FOLLOW_P"] == 1 and counts["BOTH_STAY"] == 3 and counts["J_ONLY"] == 1, "HOLD_REPLAY", f"M {counts}")
    require(counts["T_ONLY"] == 4 and counts["OTHER_TOKEN"] == 1 and counts["MULTI_MIXED"] == 3, "HOLD_REPLAY", f"M2 {counts}")
    require(sum(1 for s in m_sources if s["has_change"]) == 10, "HOLD_REPLAY", "change")
    untied = [s for s in m_sources if not s["tie_source"]]
    require(len(untied) == 10, "HOLD_REPLAY", "untied")
    return conditions, positions, sources


def _archive(paths):
    zpath = paths.u / "delivery/FIXV3_PProbe19_Review_01.zip"
    manifest = (paths.u / "delivery/manifest.sha256").read_text().splitlines()
    require(len(manifest) == 114, "HOLD_DATA", "manifest lines")
    same = diff = missing = 0
    rows = ["path\tzip_sha256\tgit\tstatus\n"]
    with zipfile.ZipFile(zpath) as zf:
        names = zf.namelist()
        require(len(names) == len(set(names)) == 115 and zf.testzip() is None, "HOLD_DATA", "zip members")
        require(all(".." not in n and not n.startswith("/") for n in names), "HOLD_DATA", "zip path")
        for line in manifest:
            digest, rel = line.split("  ", 1)
            data = zf.read(rel)
            require(hashlib.sha256(data).hexdigest() == digest, "HOLD_DATA", rel)
            proc = subprocess.run(["git", "-C", str(paths.root), "cat-file", "-p", f"{paths.root and 'edd3aa7e658960f3ad2254708387782b0ffbd847'}:{rel}"], capture_output=True)
            if proc.returncode != 0:
                missing += 1
                status = "NOT_IN_GIT"
            elif proc.stdout == data:
                same += 1
                status = "SAME"
            else:
                diff += 1
                status = "DIFF"
            rows.append(f"{rel}\t{digest}\t{status}\t{status}\n")
    require((same, diff, missing) == (103, 1, 10), "HOLD_DATA", f"archive {same, diff, missing}")
    return "".join(rows), {"same": same, "diff": diff, "missing": missing, "members": 115}


def run_closeout(paths) -> dict:
    require(paths.c.exists() is False or not (paths.c / "decision.json").exists(), "HOLD_IMPL", "closeout exists")
    paths.c.mkdir(parents=True, exist_ok=True)
    events, blob = _events_from_fixed(paths)
    (paths.c / "events.jsonl").write_bytes(blob)
    conditions, positions, sources = _score_requests(paths, events)
    (paths.c / "eval").mkdir(exist_ok=True)
    write_jsonl(paths.c / "eval/conditions.jsonl", conditions)
    write_jsonl(paths.c / "eval/positions.jsonl", positions)
    write_jsonl(paths.c / "eval/sources.jsonl", sources)
    write_json(paths.c / "eval/metrics.json", {"conditions": 72, "positions": 18, "sources": 19, "M": 13, "follow": 1, "stay": 3, "changed": 10})
    archive_tsv, archive = _archive(paths)
    (paths.c / "archive_diff.tsv").write_text(archive_tsv, encoding="utf-8")
    # delivery inventory from d14d3fd to BASE
    names = subprocess.check_output(["git", "-C", str(paths.root), "diff", "--name-status", "--no-renames", "d14d3fdfa0d505917a0ac535e8cc175c24f7d7f4", "edd3aa7e658960f3ad2254708387782b0ffbd847"], text=True).splitlines()
    require(len(names) == 135 and all(x.startswith("A\t") for x in names), "HOLD_DATA", "delivery delta")
    (paths.c / "inventory.tsv").write_text("status\tpath\n" + "\n".join(names) + "\n", encoding="utf-8")
    gaps = {
        "verify_probe_reuses_scores": {"status": "ORIGINAL", "impact": "old verifier was not independent"},
        "cmd_final_trusts_decision": {"status": "ORIGINAL"},
        "finite_hardcoded": {"status": "ORIGINAL"},
        "check_ids_same_source": {"status": "ORIGINAL"},
        "cpu_seal_incomplete": {"status": "ORIGINAL"},
        "tests_not_T01_T11": {"status": "ORIGINAL", "old_tests": 4, "correction_tests": 4},
        "pilot_entry_points_denied": {"status": "ORIGINAL"},
        "correction_widened_whitelist": {"status": "ORIGINAL"},
        "historical_logits": {"status": "UNAVAILABLE"},
        "external_time": {"status": "UNAVAILABLE"},
        "meter_incomplete": {"status": "UNAVAILABLE"},
        "hold_status_digest": {"status": "DIGEST_ONLY", "sha256": "4e907b4575d254d73f0d9e0cf1cc5ac2918b7292c21927b4d7f4a5a547a3c01d"},
        "zip_status_sha256": "89284e44a0b98942fd599dfe5832b60f842a5557c4b620a7fadfab5f3650c470",
        "git_status_sha256": "de243ce460fa77e82fa01bec89d5f3103f34931bf3e6047bcf989e5122cf6c9e",
        "archive": archive,
        "z_uncovered_files": 27,
    }
    write_json(paths.c / "gaps.json", gaps)
    decision = {"closeout": "PASS_WITH_DOCUMENTED_GAPS", "numerical_reproduction": "PASS", "historical_integrity": "PASS",
                "engineering": "INCOMPLETE", "candidate_route": "MIXED_OR_UNRESOLVED", "route": None,
                "semantic": "NOT_ASSESSED", "coordination": "NOT_ESTIMABLE", "next_allowed": "REPORT_ONLY"}
    write_json(paths.c / "decision.json", decision)
    (paths.c / "CLOSEOUT.md").write_text(
        "# P-Probe19 CPU closeout\n\nNumerical reproduction PASS. Historical engineering remains INCOMPLETE. "
        "candidate_route=MIXED_OR_UNRESOLVED. route=null. No model was loaded.\n", encoding="utf-8")
    return decision
