"""Replay sealed natural and fixed arms from blind inputs. CPU only."""

from __future__ import annotations

from types import SimpleNamespace

from gmem.fixv3_pprobe19.canonical import require

MASK, EOS = 5, 2


def canvas(tok, rec):
    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source, request_digest
    from gmem.experiment.h_explore_eval_generate import _dlm_fill_ids

    ids, slots = _dlm_fill_ids(SimpleNamespace(tokenizer=tok, mask_id=5), pseudo_source(rec), rec["plan"], 2)
    return ids, slots, digest, request_digest(rec)


def replay_rounds(ids, slots, rounds, arm, p, t_star, digest, fixed: bool):
    x = list(ids)
    pool = slots[0] + slots[1]
    require(len(rounds) == 64, "HOLD_CPU", "round count")
    edits = 0
    ranks = 0
    writes = 0
    for t, r in enumerate(rounds, 1):
        free = [q for q in pool if x[q] == MASK]
        require(r["t"] == t and r["x_sha256"] == digest(x) and r["free_before"] == len(free) == 195 - 3 * t, "HOLD_CPU", f"{arm} x t={t}")
        require(len(r["rank"]) == len(free) and {row[0] for row in r["rank"]} == set(free), "HOLD_CPU", f"{arm} rank set")
        require(r["rank"] == sorted(r["rank"], key=lambda a: (float.fromhex(a[2]), a[0])), "HOLD_CPU", f"{arm} rank order")
        ranks += len(r["rank"])
        if fixed:
            require(r["commits"] == [[q, next(v for qq, v, _h in r["rank"] if qq == q)] for q in r["fixed_positions"]], "HOLD_CPU", f"{arm} fixed commits")
            require(r["shadow_commits"] == [[q, v] for q, v, _h in r["rank"][:3]], "HOLD_CPU", f"{arm} shadow")
            require(r["check_ids"] == [v for _q, v in r["commits"]], "HOLD_CPU", f"{arm} check_ids")
        else:
            require(r["commits"] == [[q, v] for q, v, _h in r["rank"][:3]], "HOLD_CPU", f"{arm} natural commits")
        y = list(x)
        for q, v in r["commits"]:
            require(y[q] == MASK, "HOLD_CPU", "commit mask")
            y[q] = v
            writes += 1
        require(r["y_sha256"] == digest(y), "HOLD_CPU", f"{arm} y")
        z = list(y)
        if arm in ("T1", "Fixed-T1") and t == t_star:
            require(r["edits"] == [[p, 220, 2]] and y[p] == 220, "HOLD_CPU", "edit")
            z[p] = 2
            edits += 1
        else:
            require(r["edits"] == [], "HOLD_CPU", "unexpected edit")
        require(r["z_sha256"] == digest(z), "HOLD_CPU", f"{arm} z")
        x = z
    require(all(x[q] != MASK for q in pool), "HOLD_CPU", "mask remains")
    return {"final": x, "edits": edits, "ranks": ranks, "writes": writes}


def decode_slot(tok, token_ids):
    cut = token_ids.index(EOS) if EOS in token_ids else None
    text = tok.decode(token_ids if cut is None else token_ids[:cut], skip_special_tokens=True)
    return text, cut
