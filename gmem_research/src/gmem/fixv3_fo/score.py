"""Mechanical scoring after both raw arms are sealed. Gold is read only here."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from fractions import Fraction
from itertools import permutations
from pathlib import Path

from gmem.fixv3_fo.io_safe import require, write_json, write_jsonl

SHORT = {"user", "user is", "user has"}


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def first(text):
    if not isinstance(text, str) or not text.startswith('["'):
        return ""
    try:
        value, _end = json.JSONDecoder().raw_decode(text, 1)
    except ValueError:
        return ""
    if not isinstance(value, str):
        return ""
    value = norm(value)
    return value if any(c.isalnum() for c in value) and value not in SHORT else ""


def overlap(a, b):
    x, y = (Counter(re.findall(r"[^\W_]+", s)) for s in (a, b))
    return 2 * sum((x & y).values()) / max(1, sum(x.values()) + sum(y.values()))


def per_source(texts, old, plan, gold):
    n = plan["n"]
    values = [first(t) for t in texts]
    keep = {norm(z[0]) for j, z in enumerate(old) if j not in plan["drop"]}
    clean = [v if v and v not in keep and v not in values[:j] else "" for j, v in enumerate(values)]
    ref = [norm(z[0]) for z in gold]
    pairs = [(sum(overlap(v, ref[p[j]]) for j, v in enumerate(clean)) / n, p) for p in permutations(range(n))]
    best = max(pairs, key=lambda pair: pair[0])
    # first lexicographic maximum
    tied = [p for score, p in pairs if score == best[0]]
    perm = min(tied)
    return best[0], perm, values, clean


def parse_slot(text):
    try:
        obj = json.loads(text)
    except ValueError:
        return None
    if isinstance(obj, list) and len(obj) == 3 and isinstance(obj[0], str) and isinstance(obj[1], str) and obj[0] and obj[1] and (obj[2] is None or isinstance(obj[2], str)):
        return obj
    return None


def score_arm(paths, arm, tok):
    from gmem.ab_b13.infer import decode_slot
    inputs = [json.loads(line) for line in (paths.b / "infer/inputs.jsonl").read_text().splitlines() if line]
    gold = {json.loads(line)["request_id"]: json.loads(line) for line in (paths.b / "score/gold.jsonl").read_text().splitlines() if line}
    slots, sources = [], []
    for seq, rec in enumerate(inputs, 1):
        raw = json.loads((paths.d / "pred" / arm / f"{seq:03d}" / "raw.json").read_text())
        texts = []
        parsed = []
        for slot in raw["slots"]:
            text, has_eos, cut = decode_slot(tok, slot["token_ids"], 2)
            texts.append(text)
            item = parse_slot(text)
            parsed.append(item)
            slots.append({"seq": seq, "request_id": rec["request_id"], "slot": slot["index"], "text": text,
                          "eos": has_eos, "cut": cut, "item_ok": item is not None, "arm": arm})
        g = gold[rec["request_id"]]
        L, perm, values, clean = per_source(texts, rec["O"], rec["plan"], g["G"])
        n = rec["plan"]["n"]
        legacy = all(x is not None for x in parsed) and len(parsed) == n
        strict = legacy and all(s["eos"] for s in slots if s["seq"] == seq) and all(x[0].strip() and x[1].strip() for x in parsed)
        C = int(sum(1 for v in clean if v) == n and all(clean))
        B = (sum(1 for item in parsed if item and item[0].strip()) / n) if legacy else 0.0
        sources.append({"seq": seq, "request_id": rec["request_id"], "L": L, "C": C, "S": int(strict), "B": B,
                        "perm": list(perm), "values": values, "clean": clean, "legacy": legacy, "arm": arm, "n": n})
    require(len(slots) == 119 and len(sources) == 57, "HOLD_SCORE", "counts")
    return slots, sources


def bootstrap_diff(a, b):
    import numpy as np
    idx = np.random.Generator(np.random.PCG64(2701)).integers(0, 57, size=(10000, 57), dtype=np.int64)
    digest = __import__("hashlib").sha256(idx.astype("<i8").tobytes(order="C")).hexdigest()
    require(digest == "c091e077387b6efa103ce3e5dc1d31bb2769e8837cdfd4286519839bbef4fcb9", "HOLD_SCORE", "bootstrap index")
    delta = np.array([x - y for x, y in zip(a, b)], dtype=np.float64)
    means = delta[idx].mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975], method="linear")
    return float(delta.mean()), float(lo), float(hi), digest


def run_score(paths, tok):
    require((paths.d / "raw_seal.json").is_file(), "HOLD_SCORE", "raw seal")
    out = {}
    for arm in ("MIX", "FO"):
        slots, sources = score_arm(paths, arm, tok)
        dest = paths.d / "eval" / arm
        dest.mkdir(parents=True, exist_ok=True)
        write_jsonl(dest / "slots.jsonl", slots)
        write_jsonl(dest / "sources.jsonl", sources)
        out[arm] = sources
    paired = []
    for mix, fo in zip(out["MIX"], out["FO"]):
        paired.append({"seq": mix["seq"], "request_id": mix["request_id"], "MIX": mix, "FO": fo,
                       "dL": fo["L"] - mix["L"], "dC": fo["C"] - mix["C"], "dS": fo["S"] - mix["S"]})
    write_jsonl(paths.d / "eval/paired.jsonl", paired)
    dL, lo, hi, digest = bootstrap_diff([r["L"] for r in out["FO"]], [r["L"] for r in out["MIX"]])
    dC = sum(r["C"] for r in out["FO"]) - sum(r["C"] for r in out["MIX"])
    dS = sum(r["S"] for r in out["FO"]) - sum(r["S"] for r in out["MIX"])
    b_fo = sum(r["B"] for r in out["FO"]) / 57
    metrics = {"dL": dL, "lo": lo, "hi": hi, "dC": dC, "dS": dS, "B_FO": b_fo, "bootstrap": digest,
               "L_MIX": sum(r["L"] for r in out["MIX"]) / 57, "L_FO": sum(r["L"] for r in out["FO"]) / 57,
               "C_MIX": sum(r["C"] for r in out["MIX"]), "C_FO": sum(r["C"] for r in out["FO"]),
               "S_MIX": sum(r["S"] for r in out["MIX"]), "S_FO": sum(r["S"] for r in out["FO"])}
    write_json(paths.d / "eval/metrics.json", metrics)
    write_json(paths.d / "eval/bootstrap.json", {"sha256": digest, "seed": 2701, "replicates": 10000})
    return metrics
