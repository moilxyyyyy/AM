"""Mechanical scoring after raw seal. TRI uses the first JSON string; VAL uses plain text."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter

SHORT = {"user", "user is", "user has"}
VAL_BAD = re.compile(r"^(?:slot\s*\d+\b|plan\s*[:=]|value\s*[:=])", re.I)


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def readable(value):
    value = norm(value)
    return value if value and any(c.isalnum() for c in value) and value not in SHORT else ""


def tri_value(text):
    if not isinstance(text, str) or not text.startswith('["'):
        return ""
    try:
        value, _ = json.JSONDecoder().raw_decode(text, 1)
    except ValueError:
        return ""
    return readable(value) if isinstance(value, str) else ""


def val_value(text):
    if not isinstance(text, str):
        return "", "empty"
    stripped = text.strip()
    if not stripped:
        return "", "blank"
    if stripped[0] in "[{\"`" or "\n" in text or "\r" in text or VAL_BAD.search(stripped):
        return "", "format"
    return readable(text), None


def overlap(a, b):
    x, y = (Counter(re.findall(r"[^\W_]+", s)) for s in (a, b))
    return 2 * sum((x & y).values()) / max(1, sum(x.values()) + sum(y.values()))


def match_L(clean, gold, n):
    ref = [norm(z[0]) for z in gold]
    best, best_perm = None, None
    def walk(prefix, used):
        nonlocal best, best_perm
        if len(prefix) == n:
            score = sum(overlap(clean[j], ref[prefix[j]]) for j in range(n)) / n
            key = tuple(prefix)
            if best is None or score > best or (score == best and key < best_perm):
                best, best_perm = score, key
            return
        for i in range(n):
            if i not in used:
                walk(prefix + [i], used | {i})
    walk([], set())
    return best, list(best_perm)


def score_texts(arm, texts, cuts, old, plan, gold):
    values, reasons = [], []
    for text in texts:
        if arm == "TRI":
            values.append(tri_value(text))
            reasons.append(None)
        else:
            value, reason = val_value(text)
            values.append(value)
            reasons.append(reason)
    keep = {norm(z[0]) for j, z in enumerate(old) if j not in plan["drop"]}
    clean = [v if v and v not in keep and v not in values[:j] else "" for j, v in enumerate(values)]
    n = plan["n"]
    L, perm = match_L(clean, gold, n)
    R = sum(1 for v in values if v)
    U = sum(1 for v in clean if v)
    return {"values": values, "clean": clean, "reasons": reasons, "L": L, "perm": perm,
            "R": R, "U": U, "C": int(U == n), "Z": int(R == 0),
            "DUP": int(len([v for v in values if v]) != len(set(v for v in values if v))),
            "cuts": cuts}
