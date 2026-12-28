"""Independent MIXVAL scoring, bootstrap and route.

Gold is joined by request_id. Does not import historical scorers.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter

import numpy as np

SHORT = {"user", "user is", "user has"}
VAL_BAD = re.compile(r"^(?:slot\s*\d+\b|plan\s*[:=]|value\s*[:=])", re.I)
BOOT_SHA = "c091e077387b6efa103ce3e5dc1d31bb2769e8837cdfd4286519839bbef4fcb9"


def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def readable(value: str) -> str:
    value = norm(value)
    return value if value and any(ch.isalnum() for ch in value) and value not in SHORT else ""


def tri_value(text: str) -> str:
    if not isinstance(text, str) or not text.startswith('["'):
        return ""
    try:
        value, _end = json.JSONDecoder().raw_decode(text, 1)
    except ValueError:
        return ""
    return readable(value) if isinstance(value, str) else ""


def val_value(text: str) -> tuple[str, str | None]:
    if not isinstance(text, str):
        return "", "empty"
    stripped = text.strip()
    if not stripped:
        return "", "blank"
    if stripped[0] in "[{\"`" or "\n" in text or "\r" in text or VAL_BAD.search(stripped):
        return "", "format"
    got = readable(text)
    return (got, None) if got else ("", "short")


def relax_value(text: str) -> str:
    if not isinstance(text, str):
        return ""
    body = text.lstrip()
    if body.startswith('["'):
        try:
            value, _end = json.JSONDecoder().raw_decode(body, 1)
            if isinstance(value, str):
                return readable(value)
        except ValueError:
            rest = body[2:]
            cut = rest.find('"')
            frag = rest if cut < 0 else rest[:cut]
            return readable(frag)
        return ""
    return readable(text)


def overlap(a: str, b: str) -> float:
    left, right = (Counter(re.findall(r"[^\W_]+", s)) for s in (a, b))
    return 2 * sum((left & right).values()) / max(1, sum(left.values()) + sum(right.values()))


def match_L(clean: list[str], gold: list, n: int):
    ref = [norm(item[0]) for item in gold]
    best = None
    best_perm = None

    def walk(prefix, used):
        nonlocal best, best_perm
        if len(prefix) == n:
            score = sum(overlap(clean[j], ref[prefix[j]]) for j in range(n)) / n
            key = tuple(prefix)
            if best is None or score > best or (score == best and key < best_perm):
                best, best_perm = score, key
            return
        for index in range(n):
            if index not in used:
                walk(prefix + [index], used | {index})

    walk([], set())
    return best, list(best_perm)


def s_native(arm: str, texts: list[str], cuts: list) -> int:
    if any(cut is None for cut in cuts):
        return 0
    for text in texts:
        if arm == "TRI":
            try:
                parsed = json.loads(text)
            except (TypeError, ValueError, json.JSONDecodeError):
                return 0
            if not (isinstance(parsed, list) and len(parsed) == 3):
                return 0
            if not (isinstance(parsed[0], str) and parsed[0].strip() and isinstance(parsed[1], str) and parsed[1].strip()):
                return 0
            if not (parsed[2] is None or isinstance(parsed[2], str)):
                return 0
            if not tri_value(text):
                return 0
        else:
            value, _reason = val_value(text)
            if not value:
                return 0
    return 1


def score_one(arm: str, texts: list[str], cuts: list, old, plan, gold) -> dict:
    values, reasons = [], []
    for text in texts:
        if arm == "TRI":
            values.append(tri_value(text))
            reasons.append(None)
        else:
            value, reason = val_value(text)
            values.append(value)
            reasons.append(reason)
    keep = {norm(item[0]) for index, item in enumerate(old) if index not in plan["drop"]}
    clean = [value if value and value not in keep and value not in values[:index] else "" for index, value in enumerate(values)]
    n = int(plan["n"])
    score, perm = match_L(clean, gold, n)
    end_values = ["" if cuts[index] is None else values[index] for index in range(n)]
    end_clean = [value if value and value not in keep and value not in end_values[:index] else "" for index, value in enumerate(end_values)]
    l_end, perm_end = match_L(end_clean, gold, n)
    relax_values = [relax_value(text) for text in texts]
    relax_clean = [value if value and value not in keep and value not in relax_values[:index] else "" for index, value in enumerate(relax_values)]
    l_relax, perm_relax = match_L(relax_clean, gold, n)
    readable_n = sum(1 for value in values if value)
    clean_n = sum(1 for value in clean if value)
    native = s_native(arm, texts, cuts)
    complete = int(clean_n == n)
    return {
        "values": values,
        "clean": clean,
        "reasons": reasons,
        "L": score,
        "perm": perm,
        "L_end": l_end,
        "perm_end": perm_end,
        "L_relax": l_relax,
        "perm_relax": perm_relax,
        "R": readable_n,
        "U": clean_n,
        "C": complete,
        "Z": int(readable_n == 0),
        "DUP": int(len([value for value in values if value]) != len(set(value for value in values if value))),
        "S_native": native,
        "Q": complete * native,
        "cuts": cuts,
        "texts": texts,
        "end_values": end_values,
        "relax_values": relax_values,
    }


def bootstrap_indices():
    idx = np.random.Generator(np.random.PCG64(2701)).integers(0, 57, size=(10000, 57), dtype=np.int64)
    blob = np.ascontiguousarray(idx, dtype="<i8").tobytes()
    import hashlib

    sha = hashlib.sha256(blob).hexdigest()
    return idx, sha


def interval(delta: list[float], idx) -> tuple[float, float, float]:
    arr = np.asarray(delta, dtype=np.float64)
    means = arr[idx].mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975], method="linear")
    return float(arr.mean()), float(lo), float(hi)


def near_zero(value: float) -> bool:
    return abs(value) <= 1e-12


def candidate_route(metrics: dict) -> str:
    d_l = 0.0 if near_zero(metrics["dL"]) else metrics["dL"]
    hi = 0.0 if near_zero(metrics["hi"]) else metrics["hi"]
    lo = 0.0 if near_zero(metrics["lo"]) else metrics["lo"]
    d_l_relax = 0.0 if near_zero(metrics["dL_relax"]) else metrics["dL_relax"]
    d_l_end = 0.0 if near_zero(metrics["dL_end"]) else metrics["dL_end"]
    if d_l <= -0.03 and hi < 0:
        return "STOP_LEXICAL_REGRESSION"
    if metrics["dC"] < -2 or metrics["dZ"] > 2 or metrics["dDUP"] > 2:
        return "STOP_VALUE_GUARD"
    if d_l >= 0.03 and lo > 0:
        if d_l_relax <= 0 or d_l_end <= 0:
            return "EXTRACTION_SENSITIVE_REPORT_ONLY"
        if 10 * metrics["Q_VAL"] < 3 * 57:
            return "VALUE_SIGNAL_LOW_DELIVERY"
        return "VALUE_SIGNAL_REPLICATION_ONLY"
    if metrics["dC"] >= 6 or metrics["dZ"] <= -6:
        return "READABILITY_ONLY"
    return "INCONCLUSIVE_STOP"


def gold_examples() -> list[dict]:
    gold = [["red tea"], ["blue cup"]]
    plan = {"drop": [], "n": 2}
    old = []
    # reversed order still L=1 perm [1,0]
    texts = ['["blue cup","x","y"]', '["red tea","x","y"]']
    cuts = [1, 1]
    a = score_one("TRI", texts, cuts, old, plan, gold)
    dup = score_one("TRI", ['["red tea","x","y"]', '["red tea","x","y"]'], cuts, old, plan, gold)
    users = score_one("VAL", ["user", "user"], cuts, old, plan, gold)
    no_eos = score_one("TRI", texts, [None, None], old, plan, gold)
    unclosed = relax_value('["red tea')
    tail = tri_value('["red tea", broken')
    return [
        {"name": "swap", "L": a["L"], "perm": a["perm"], "ok": a["L"] == 1.0 and a["perm"] == [1, 0]},
        {"name": "dup", "R": dup["R"], "U": dup["U"], "C": dup["C"], "L": dup["L"], "ok": dup["R"] == 2 and dup["U"] == 1 and dup["C"] == 0 and abs(dup["L"] - 0.5) <= 1e-12},
        {"name": "users", "Z": users["Z"], "ok": users["Z"] == 1},
        {"name": "l_end_no_eos", "L_end": no_eos["L_end"], "ok": no_eos["L_end"] == 0.0},
        {"name": "relax_unclosed", "value": unclosed, "ok": unclosed == "red tea"},
        {"name": "tri_tail_ok", "value": tail, "ok": tail == "red tea"},
    ]


def route_examples() -> list[dict]:
    base = {"dL": 0.0, "lo": -0.01, "hi": 0.01, "dC": 0, "dZ": 0, "dDUP": 0, "dL_relax": 0.0, "dL_end": 0.0, "Q_VAL": 20}
    cases = []
    m = dict(base, dL=-0.03, hi=-1e-6)
    cases.append(("dl_stop", candidate_route(m), "STOP_LEXICAL_REGRESSION"))
    m = dict(base, dC=-3)
    cases.append(("guard_dc", candidate_route(m), "STOP_VALUE_GUARD"))
    m = dict(base, dC=-2)
    cases.append(("guard_dc_keep", candidate_route(m), "INCONCLUSIVE_STOP"))
    m = dict(base, dL=0.03, lo=1e-6, dL_relax=-0.01, Q_VAL=20)
    cases.append(("extract", candidate_route(m), "EXTRACTION_SENSITIVE_REPORT_ONLY"))
    m = dict(base, dL=0.03, lo=1e-6, dL_relax=0.01, dL_end=0.01, Q_VAL=17)
    cases.append(("low_q", candidate_route(m), "VALUE_SIGNAL_LOW_DELIVERY"))
    m = dict(base, dL=0.03, lo=1e-6, dL_relax=0.01, dL_end=0.01, Q_VAL=18)
    cases.append(("repl", candidate_route(m), "VALUE_SIGNAL_REPLICATION_ONLY"))
    m = dict(base, dC=6)
    cases.append(("read", candidate_route(m), "READABILITY_ONLY"))
    m = dict(base, dC=5)
    cases.append(("read_keep", candidate_route(m), "INCONCLUSIVE_STOP"))
    m = dict(base, dL=-0.03, hi=0.0)
    cases.append(("hi_zero", candidate_route(m), "INCONCLUSIVE_STOP"))
    m = dict(base, dL=0.03, lo=0.0, dL_relax=0.01, dL_end=0.01, Q_VAL=20)
    cases.append(("lo_zero", candidate_route(m), "INCONCLUSIVE_STOP"))
    return [{"name": name, "got": got, "expected": expected, "ok": got == expected} for name, got, expected in cases]
