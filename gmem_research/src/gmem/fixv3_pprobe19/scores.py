"""Score saved vocabulary rows. Positive direction prefers token b."""

from __future__ import annotations

import math
import struct

from gmem.fixv3_pprobe19.canonical import require

ORDER = ("J220", "T2", "J2", "T220")


def load_rows(blob: bytes, n_targets: int, vocab: int):
    need = 4 * n_targets * vocab * 4
    require(len(blob) == need, "HOLD_SCORE", f"row bytes {len(blob)} != {need}")
    vals = struct.unpack(f"<{4 * n_targets * vocab}f", blob)
    rows = []
    width = n_targets * vocab
    for c in range(4):
        chunk = vals[c * width:(c + 1) * width]
        rows.append([list(chunk[i * vocab:(i + 1) * vocab]) for i in range(n_targets)])
    return rows


def legal_top(row, banned):
    best = None
    ties = 0
    for tok, score in enumerate(row):
        if tok in banned and tok != 2:
            continue
        require(math.isfinite(score), "HOLD_SCORE", "nonfinite")
        if best is None or score > best[1] or (score == best[1] and tok < best[0]):
            if best is not None and score == best[1]:
                ties += 1
            else:
                ties = 1
            best = (tok, score)
        elif score == best[1]:
            ties += 1
    return best[0], best[1], ties


def classify(a, b, c, d):
    if c not in (a, b) or d not in (a, b):
        return "OTHER_TOKEN"
    if c == b and d == a:
        return "BOTH_FOLLOW_P"
    if c == a and d == b:
        return "BOTH_STAY"
    if c == b and d == b:
        return "J_ONLY"
    if c == a and d == a:
        return "T_ONLY"
    return "OTHER_TOKEN"


def score_target(rows4, banned, a, b):
    tops = [legal_top(row, banned) for row in rows4]
    require(tops[0][0] == a and tops[1][0] == b and a != b, "HOLD_SCORE", "baseline top1")
    c, d = tops[2][0], tops[3][0]
    m = [row[b] - row[a] for row in rows4]
    p_j = m[2] - m[0]
    p_t = m[1] - m[3]
    bg_u = m[3] - m[0]
    bg_e = m[1] - m[2]
    interaction = p_t - p_j
    observed = m[1] - m[0]
    require(abs(interaction - (bg_e - bg_u)) <= 1e-10 + 1e-12 * abs(interaction), "HOLD_SCORE", "identity")
    require(abs(observed - (p_j + bg_e)) <= 1e-10 + 1e-12 * abs(observed), "HOLD_SCORE", "observed")
    return {"a": a, "b": b, "c": c, "d": d, "tops": [t[0] for t in tops], "ties": [t[2] for t in tops],
            "m": m, "p_J": p_j, "p_T": p_t, "bg_u": bg_u, "bg_e": bg_e, "interaction": interaction,
            "observed": observed, "category": classify(a, b, c, d),
            "changed_J": c != a, "changed_T": d != b, "cross_J": c == b, "cross_T": d == a,
            "tie_any": any(t[2] > 1 for t in tops)}
