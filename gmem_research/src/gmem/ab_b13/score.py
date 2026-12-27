"""Merging votes, per-request metrics and paired statistics (§6.3, §7). CPU only."""

from __future__ import annotations

import csv
import hashlib
import io
import random
from fractions import Fraction

from gmem.ab_b13 import review
from gmem.ab_b13.util import Wait, atomic_write, csha, read_json, read_jsonl, require, sha_file, write_json, write_jsonl
from gmem.experiment.h_explore_eval_generate import apply_plan
from gmem.state.score_v3 import score_v3

UNRES = ("UNRESOLVED", "UNCERTAIN", "UNKNOWN")


def clear(value) -> bool:
    return value not in UNRES


def majority(values):
    for v in values:
        if clear(v) and sum(x == v for x in values) >= 2:
            return v
    return "UNRESOLVED"


def mechanical_verdict(items: list, n_gold: int) -> dict:
    n = len(items)
    return {
        "mode": "MECHANICAL",
        "slots": [{"state": "NO_CONTENT", "kept": "NONE", "links": [["OTHER", "NA", "NA"] for _ in range(n_gold)], "why": None, "e": []} for _ in range(n)],
        "pairs": {(i, j): "NA" for i in range(n) for j in range(i + 1, n)},
    }


def merge_candidate(reviews: list[dict], items: list, n_gold: int) -> dict:
    """1 review = SINGLE, 2 agreeing = DOUBLE, 3 = TRIPLE with atom-wise majority."""
    n = len(items)
    first = reviews[0]
    mode = {1: "SINGLE", 2: "DOUBLE", 3: "TRIPLE"}[len(reviews)]
    slots, pairs = [], {}
    for i in range(n):
        votes = [r["slots"][i] for r in reviews]
        if len(reviews) == 3:
            state = majority([v["state"] for v in votes])
            kept = majority([v["kept"] for v in votes])
            links = []
            for g in range(n_gold):
                content = majority([v["links"][g][0] for v in votes])
                if content == "OTHER":
                    links.append(["OTHER", "NA", "NA"])
                    continue
                agreeing = [v["links"][g] for v in votes if v["links"][g][0] == content]
                meta = [majority([a[k] for a in agreeing]) for k in (1, 2)]
                links.append([content, *("UNKNOWN" if m == "UNRESOLVED" else m for m in meta)])
        else:
            state, kept = votes[0]["state"], votes[0]["kept"]
            links = [list(link) for link in votes[0]["links"]]
        source = next((v for v in votes if v["state"] == state), votes[0])
        slots.append({"state": state, "kept": kept, "links": links, "why": source["why"], "e": source["e"]})
    for i in range(n):
        for j in range(i + 1, n):
            kinds = [next(p[2] for p in r["pairs"] if p[0] == i and p[1] == j) for r in reviews]
            pairs[(i, j)] = majority(kinds) if len(reviews) == 3 else kinds[0]
    for i, slot in enumerate(slots):
        if slot["state"] == "NO_CONTENT" and (slot["kept"] != "NONE" or any(link[0] != "OTHER" for link in slot["links"])):
            slot["state"] = slot["kept"] = "UNRESOLVED"
    for (i, j), kind in pairs.items():
        empty = "NO_CONTENT" in (slots[i]["state"], slots[j]["state"])
        if empty != (kind == "NA") and kind != "UNRESOLVED":
            pairs[(i, j)] = "UNRESOLVED"
    return {"mode": mode, "slots": slots, "pairs": pairs}


def max_matching(edges: set, ok_edges: set, n_pred: int, n_gold: int) -> tuple[int, int, list]:
    """Largest one-to-one matching; ties by most label+scope OK edges, then smallest index pairs."""
    best = (0, 0, [])

    def better(a, b):
        return (a[0], a[1]) > (b[0], b[1]) or ((a[0], a[1]) == (b[0], b[1]) and a[2] < b[2])

    def walk(p, used, chosen):
        nonlocal best
        if p == n_pred:
            cand = (len(chosen), sum(e in ok_edges for e in chosen), sorted(chosen))
            if better(cand, best):
                best = cand
            return
        walk(p + 1, used, chosen)
        for g in range(n_gold):
            if g not in used and (p, g) in edges:
                walk(p + 1, used | {g}, chosen + [(p, g)])

    walk(0, frozenset(), [])
    return best


def request_metrics(row: dict, gold: dict, verdict: dict | None) -> dict:
    """Per request scores with conservative and optimistic bounds."""
    n = len(gold["G"])
    out = {"request_id": row["request_id"], "group_key": gold["group_key"], "n": n, "legacy_valid": row["legacy_valid"], "strict_valid": row["strict_valid"], "all_nonblank": row["all_nonblank"]}
    old = gold["O"]
    pred = None
    if row["legacy_valid"]:
        pred, _ = apply_plan(old, gold["plan"], row["parsed_items"], "value_label_time_scope")
    strict_strings = score_v3(old, gold["gold_items"], pred or [], bool(row["legacy_valid"]))
    out["string_new_f1"], out["string_delta_f1"] = strict_strings.get("new_f1"), strict_strings.get("delta_f1")
    zero = {"m_lo": 0, "m_hi": 0, "m3_lo": 0, "m3_hi": 0, "u_lo": False, "u_hi": False, "rdup_lo": False, "rdup_hi": False, "clean_lo": False, "clean_hi": False, "cleanv3_lo": False, "unresolved": False,
            "slot_counts": {}}
    if not row["legacy_valid"]:
        out.update(zero, invalid=True, review_mode="INVALID")
    else:
        require(verdict is not None, "HOLD_REVIEW", f"no verdict for {row['request_id']}")
        items = row["parsed_items"]
        ng = len(gold["G"])
        edges, ok_edges, poss, poss_ok = set(), set(), set(), set()
        counts = {"blank": 0, "unsupported": 0, "contradicted": 0, "supported_unmatched": 0}
        for p, (item, slot) in enumerate(zip(items, verdict["slots"])):
            nonblank = bool(item[0].strip())
            counts["blank"] += not nonblank
            counts["unsupported"] += slot["state"] == "UNSUPPORTED"
            counts["contradicted"] += slot["state"] == "CONTRADICTED"
            counts["supported_unmatched"] += slot["state"] == "SUPPORTED" and not any(link[0] == "MATCH" for link in slot["links"])
            for g in range(ng):
                content, label, scope = slot["links"][g]
                if nonblank and slot["state"] == "SUPPORTED" and slot["kept"] == "NONE" and content == "MATCH":
                    edges.add((p, g))
                    if label == scope == "OK":
                        ok_edges.add((p, g))
                if nonblank and slot["state"] in ("SUPPORTED", "UNRESOLVED", "UNCERTAIN") and slot["kept"] in ("NONE", "UNRESOLVED", "UNCERTAIN") and content in ("MATCH", "UNRESOLVED", "UNCERTAIN"):
                    poss.add((p, g))
                    if label in ("OK", "UNKNOWN") and scope in ("OK", "UNKNOWN"):
                        poss_ok.add((p, g))
        states = [s["state"] for s in verdict["slots"]]
        kepts = [s["kept"] for s in verdict["slots"]]
        kinds = list(verdict["pairs"].values())
        u_lo = any(s in ("PARTIAL", "UNSUPPORTED", "CONTRADICTED") for s in states) or "CONFLICT" in kepts or "CONFLICT" in kinds
        u_hi = u_lo or any(not clear(x) for x in states + kepts + kinds)
        rd_lo = "DUPLICATE" in kepts or "DUPLICATE" in kinds
        rd_hi = rd_lo or any(not clear(x) for x in kepts + kinds)
        unresolved = any(not clear(x) for x in states + kepts + kinds) or any(not clear(link[0]) for s in verdict["slots"] for link in s["links"])
        m_lo = max_matching(edges, ok_edges, len(items), ng)[0]
        m_hi = max_matching(poss, poss_ok, len(items), ng)[0]
        m3_lo = max_matching(ok_edges, ok_edges, len(items), ng)[0]
        m3_hi = max_matching(poss_ok, poss_ok, len(items), ng)[0]
        clean_lo = bool(row["all_nonblank"] and m_lo == n and not u_lo and not rd_lo and not unresolved)
        clean_hi = bool(row["all_nonblank"] and m_hi == n and not u_lo and not rd_lo)
        out.update({"m_lo": m_lo, "m_hi": m_hi, "m3_lo": m3_lo, "m3_hi": m3_hi, "u_lo": u_lo, "u_hi": u_hi, "rdup_lo": rd_lo, "rdup_hi": rd_hi,
                    "clean_lo": clean_lo, "clean_hi": clean_hi, "cleanv3_lo": bool(clean_lo and m3_lo == n), "unresolved": unresolved, "slot_counts": counts,
                    "invalid": False, "review_mode": verdict["mode"]})
    pred_n = n if not out["invalid"] else 0
    for bound in ("lo", "hi"):
        for suffix, key in (("", "m"), ("3", "m3")):
            m = out[f"{key}_{bound}"]
            out[f"f{suffix}_{bound}"] = (2 * m / (pred_n + n)) if pred_n else 0.0
        out[f"strict_f_{bound}"] = out[f"f_{bound}"] if row["strict_valid"] else 0.0
    return out


# -- bootstrap ---------------------------------------------------------------
def order_groups(groups) -> list:
    return sorted(groups, key=lambda g: (hashlib.sha256(g.encode()).digest(), g))


def bootstrap_table(n: int, seed: int = 2701, reps: int = 10000) -> list[list[int]]:
    rng = random.Random(seed)
    return [[rng.randrange(n) for _ in range(n)] for _ in range(reps)]


def interval(diffs: list[float], table: list[list[int]]) -> tuple[float, float]:
    n = len(diffs)
    means = sorted(sum(diffs[i] for i in idx) / n for idx in table)
    lo, hi = int(len(means) * 0.025) - 1, int(len(means) * 0.975) - 1
    return means[lo], means[hi]


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def arm_summary(rows: list[dict]) -> dict:
    valid = [r for r in rows if not r["invalid"]]
    return {
        "n": len(rows), "n_valid": len(valid), "n_invalid": len(rows) - len(valid),
        **{f"{k}_{b}": mean(r[f"{k}_{b}"] for r in rows) for k in ("f", "f3", "strict_f") for b in ("lo", "hi")},
        **{f"{k}_{b}": mean(float(r[f"{k}_{b}"]) for r in rows) for k in ("clean", "u", "rdup") for b in ("lo", "hi")},
        "cleanv3_lo": mean(float(r["cleanv3_lo"]) for r in rows),
        "valid_conditional_f_lo": mean(r["f_lo"] for r in valid),
        "total_hits_lo": sum(r["m_lo"] for r in rows), "total_targets": sum(r["n"] for r in rows),
        "any_hit_lo": sum(r["m_lo"] > 0 for r in rows), "all_hit_lo": sum(r["m_lo"] == r["n"] for r in rows),
        "strict_string_new_f1": mean(r["string_new_f1"] for r in rows if r["string_new_f1"] is not None),
        "strict_string_delta_f1": mean(r["string_delta_f1"] for r in rows if r["string_delta_f1"] is not None),
    }


def paired(left: dict, right: dict, groups: list[str], reps: int, seed: int) -> dict:
    """left/right: group_key -> request metrics. Differences are left - right."""
    ordered = order_groups(groups)
    require(all(g in left and g in right for g in ordered), "HOLD_INCOMPLETE", "unpaired request")
    table = bootstrap_table(len(ordered), seed, reps)
    out = {"n": len(ordered)}
    for metric in ("f", "f3", "strict_f", "clean", "u"):
        for case, lb, rb in (("conservative", "lo", "hi"), ("optimistic", "hi", "lo")):
            if metric == "u":
                lb, rb = rb, lb
            diffs = [float(left[g][f"{metric}_{lb}"]) - float(right[g][f"{metric}_{rb}"]) for g in ordered]
            entry = {"mean": mean(diffs)}
            if diffs:
                entry["ci_low"], entry["ci_high"] = interval(diffs, table)
            out.setdefault(metric, {})[case] = entry
    wins = sum(left[g]["m_lo"] > right[g]["m_lo"] for g in ordered)
    losses = sum(left[g]["m_lo"] < right[g]["m_lo"] for g in ordered)
    done = [(left[g]["m_lo"] == left[g]["n"], right[g]["m_lo"] == right[g]["n"]) for g in ordered]
    out.update({"win": wins, "tie": len(ordered) - wins - losses, "loss": losses,
                "both_complete": sum(a and b for a, b in done), "only_left_complete": sum(a and not b for a, b in done),
                "only_right_complete": sum(b and not a for a, b in done), "neither_complete": sum(not a and not b for a, b in done)})
    common = [g for g in ordered if not left[g]["invalid"] and not right[g]["invalid"]]
    out["common_valid"] = {"n": len(common), "f_lo_diff": mean(left[g]["f_lo"] - right[g]["f_lo"] for g in common)}
    return out


# -- reliability -------------------------------------------------------------
def kappa(pairs: list[tuple]) -> float | None:
    if not pairs:
        return None
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    cats = {x for pair in pairs for x in pair}
    pe = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in cats)
    return None if pe == 1 else (po - pe) / (1 - pe)


def reliability(units: list[dict]) -> dict:
    """``units``: reviewed dedup candidates with r1, r2 (or None), r3 (or None), merged, group, flags."""
    states, matches, labels, kepts, pair_kinds = [], [], [], [], []
    double_groups = set()
    for u in units:
        if u["r2"] is None:
            continue
        double_groups.add(u["group"])
        for i, item in enumerate(u["items"]):
            if not item[0].strip():
                continue
            a, b = u["r1"]["slots"][i], u["r2"]["slots"][i]
            states.append((a["state"], b["state"]))
            kepts.append((a["kept"], b["kept"]))
            for la, lb in zip(a["links"], b["links"]):
                matches.append((la[0] == "MATCH", lb[0] == "MATCH"))
                labels.append(((la[1], la[2]), (lb[1], lb[2])))
        pair_kinds += [(x[2], y[2]) for x, y in zip(u["r1"]["pairs"], u["r2"]["pairs"])]
    a_both = sum(x and y for x, y in matches)
    b_only = sum(x and not y for x, y in matches)
    c_only = sum(y and not x for x, y in matches)
    union = a_both + b_only + c_only
    pos = 2 * a_both / (2 * a_both + b_only + c_only) if union else None
    core_total = core_bad = 0
    for u in units:
        for i, item in enumerate(u["items"]):
            if not item[0].strip():
                continue
            slot = u["merged"]["slots"][i]
            core_total += 1
            bad = not clear(slot["state"]) or not clear(slot["kept"]) or any(not clear(link[0]) for link in slot["links"])
            bad = bad or any(not clear(k) for (p, q), k in u["merged"]["pairs"].items() if i in (p, q))
            core_bad += bad
    opposed = {}
    for u in units:
        if u.get("challenge") and u["r3"] is not None:
            for i, item in enumerate(u["items"]):
                if not item[0].strip():
                    continue
                base, third = u["r1"]["slots"][i], u["r3"]["slots"][i]
                differs = base["state"] != third["state"] or any((x[0] == "MATCH") != (y[0] == "MATCH") for x, y in zip(base["links"], third["links"]))
                opposed[u["group"]] = opposed.get(u["group"], False) or differs
            opposed.setdefault(u["group"], False)
    agreement = sum(x == y for x, y in states) / len(states) if states else None
    unresolved_rate = core_bad / core_total if core_total else None
    n_sources = len(double_groups)
    reasons = []
    if n_sources >= 12 and agreement is not None and agreement < 0.80:
        reasons.append("state_agreement<0.80")
    if union >= 10 and pos is not None and pos < 0.70:
        reasons.append("positive_agreement<0.70")
    if len(opposed) >= 2 and all(opposed.values()):
        reasons.append("both_challenges_opposed")
    if unresolved_rate is not None and unresolved_rate > 0.10:
        reasons.append("core_unresolved>0.10")
    low = []
    if n_sources < 12:
        low.append("double_sources<12")
    if union < 10:
        low.append("positive_union<10")
    status = "HOLD_REVIEW" if reasons else "LOW_INFORMATION" if low else "OK"
    return {
        "status": status, "reasons": reasons + low, "double_sources": n_sources, "state_agreement": agreement, "state_n": len(states),
        "match_table": {"both": a_both, "r1_only": b_only, "r2_only": c_only, "neither": len(matches) - union},
        "positive_agreement": pos, "kappa_state": kappa(states), "kappa_match": kappa(matches),
        "label_scope_agreement": mean(x == y for x, y in labels), "kept_agreement": mean(x == y for x, y in kepts), "pair_agreement": mean(x == y for x, y in pair_kinds),
        "core_slots": core_total, "core_unresolved_rate": unresolved_rate, "challenge_opposed": opposed,
    }


def build_units(ctx) -> tuple[list[dict], dict]:
    """Dedup candidates with their votes and merged verdicts."""
    pool = review.candidate_pool(ctx)
    if pool["cases"]:
        cal = ctx.data / "review" / "CAL" / "result.json"
        if not (cal.is_file() and read_json(cal)["status"] == "CAL_PASS"):
            raise Wait("WAIT_CAL_RETURNS", "calibration not complete")
        st = review.load_state(ctx, "B")
        if "arbiter" not in st["rounds"] or not review.round_complete(st, ("primary", "secondary", "arbiter")):
            raise Wait("WAIT_B_R3" if "arbiter" in st["rounds"] else "WAIT_B_R12", "review not complete")
        votes = review.votes_by_role(st)
        arbitration = read_json(ctx.data / "review" / "B" / "arbitration.json")
    else:
        votes, arbitration = {r: {} for r in review.ROLES}, {"all": [], "challenge": [], "disagreement": []}
    units = []
    for case in pool["cases"]:
        g = case["group_key"]
        for cand in case["candidates"]:
            r1 = votes["primary"].get((g, cand["hash"]))
            r2 = votes["secondary"].get((g, cand["hash"])) if g in pool["double"] else None
            r3 = votes["arbiter"].get((g, cand["hash"])) if g in arbitration["all"] else None
            require(r1 is not None and (g not in pool["double"] or r2 is not None) and (g not in arbitration["all"] or r3 is not None), "HOLD_REVIEW", "missing vote")
            reviews = [r for r in (r1, r2, r3) if r is not None]
            units.append({"group": g, "hash": cand["hash"], "items": cand["items"], "arms": cand["arms"], "r1": r1, "r2": r2, "r3": r3,
                          "merged": merge_candidate(reviews, cand["items"], len(case["G"])), "challenge": g in arbitration["challenge"], "n_gold": len(case["G"])})
    return units, pool


def score(ctx) -> dict:
    units, pool = build_units(ctx)
    seal = read_json(ctx.data / "pred" / "seal.json")
    gold = {r["request_id"]: r for r in read_jsonl(ctx.data / "score" / "gold.jsonl")}
    verdicts = {(u["group"], u["hash"]): u["merged"] for u in units}
    for m in pool["mechanical"]:
        verdicts[(m["group_key"], m["hash"])] = mechanical_verdict(m["items"], len(gold[m["request_id"]]["G"]))
    metrics: dict = {}
    derived: dict = {}
    for arm in seal["arms"]:
        rows = read_jsonl(ctx.data / "pred" / f"{arm}.jsonl")
        derived[arm] = {r["request_id"]: r for r in rows}
        metrics[arm] = [{"arm": arm, **request_metrics(row, gold[row["request_id"]], verdicts.get((gold[row["request_id"]]["group_key"], csha(row["parsed_items"]))) if row["legacy_valid"] else None)} for row in rows]
    by_group = {arm: {m["group_key"]: m for m in rows} for arm, rows in metrics.items()}
    all_groups = [g["group_key"] for g in gold.values()]
    e2 = [g["group_key"] for g in gold.values() if len(g["G"]) >= 2]
    reps, seed = ctx.cfg["bootstrap"]["replicates"], ctx.cfg["bootstrap"]["seed"]
    strata = {"E+": all_groups, "E2": e2, "n=1": [g["group_key"] for g in gold.values() if len(g["G"]) == 1], "n=2": [g["group_key"] for g in gold.values() if len(g["G"]) == 2], "n>=3": [g["group_key"] for g in gold.values() if len(g["G"]) >= 3]}
    summary = {arm: {name: arm_summary([by_group[arm][g] for g in groups]) for name, groups in strata.items()} for arm in metrics}
    comparisons = {"FIX-J_vs_AR": paired(by_group["FIX-J"], by_group["AR"], all_groups, reps, seed) | {"population": "E+", "status": "COMPLETE"}}
    if "FIX-S" in metrics:
        comparisons["FIX-J_vs_FIX-S"] = paired(by_group["FIX-J"], by_group["FIX-S"], e2, reps, seed) | {"population": "E2", "status": "COMPLETE"}
    else:
        comparisons["FIX-J_vs_FIX-S"] = {"population": "E2", "status": "NOT_ESTIMABLE", "n": 0, "reason": "SKIP_UPPER_BOUND"}

    rel = {"global": reliability(units)} if units else {"global": {"status": "NO_REVIEWABLE", "reasons": ["no reviewable output"]}}
    for arm in metrics:
        mine = [u for u in units if arm in u["arms"]]
        rel[arm] = reliability(mine) if mine else {"status": "NO_REVIEWABLE", "reasons": ["no reviewable output"]}
    sensitivity = judge_sensitivity(units, pool, derived, gold, list(seal["arms"]), e2)
    table = bootstrap_table(len(all_groups), seed, reps)
    j_rows = [by_group["FIX-J"][g] for g in order_groups(all_groups)]
    j_ci = {f"{key}_{case}": interval([r[f"{key}_{bound}"] for r in j_rows], table) for key in ("f", "strict_f") for case, bound in (("conservative", "lo"), ("optimistic", "hi"))}
    result = {"arms": summary, "j_ci": j_ci, "comparisons": comparisons, "reliability": rel, "sensitivity": sensitivity,
              "review_modes": {arm: {k: sum(m["review_mode"] == k for m in rows) for k in ("SINGLE", "DOUBLE", "TRIPLE", "MECHANICAL", "INVALID")} for arm, rows in metrics.items()}}
    write_jsonl(ctx.data / "score" / "requests.jsonl", [m for rows in metrics.values() for m in rows])
    write_jsonl(ctx.data / "score" / "merged.jsonl", [{"group": u["group"], "hash": u["hash"], "arms": u["arms"], "mode": u["merged"]["mode"], "slots": u["merged"]["slots"], "pairs": [[i, j, k] for (i, j), k in u["merged"]["pairs"].items()]} for u in units])
    write_json(ctx.out / "eval" / "metrics.json", result)
    write_table(ctx.out / "eval" / "arm_summary.csv", [{"arm": a, "population": p, **s} for a, pops in summary.items() for p, s in pops.items()])
    return result


def judge_sensitivity(units, pool, derived, gold, arms, e2_groups) -> dict:
    """R1-only and R2-only scores on the locked double subset, per bound."""
    double = set(pool["double"])
    per_judge = {}
    for judge in ("r1", "r2"):
        verdicts = {(u["group"], u["hash"]): merge_candidate([u[judge]], u["items"], u["n_gold"]) for u in units if u["group"] in double and u[judge] is not None}
        for m in pool["mechanical"]:
            verdicts[(m["group_key"], m["hash"])] = mechanical_verdict(m["items"], len(gold[m["request_id"]]["G"]))
        scores = {}
        for arm in arms:
            rows = {}
            for rid, row in derived[arm].items():
                g = gold[rid]["group_key"]
                if g not in double:
                    continue
                verdict = verdicts.get((g, csha(row["parsed_items"]))) if row["legacy_valid"] else None
                rows[g] = request_metrics(row, gold[rid], verdict)
            scores[arm] = rows
        per_judge[judge] = scores
    out = {}
    for name, other, groups in (("FIX-J_vs_AR", "AR", sorted(double)), ("FIX-J_vs_FIX-S", "FIX-S", sorted(double & set(e2_groups)))):
        if other not in arms:
            out[name] = {"status": "NOT_ESTIMABLE"}
            continue
        entry = {"n": len(groups)}
        flagged = False
        for bound in ("lo", "hi"):
            d = {j: mean(per_judge[j]["FIX-J"][g][f"f_{bound}"] - per_judge[j][other][g][f"f_{bound}"] for g in groups) for j in ("r1", "r2")}
            gap = abs(d["r1"] - d["r2"])
            opposite = d["r1"] * d["r2"] < 0
            flagged = flagged or (opposite and gap >= 0.10) or gap >= 0.20
            entry[bound] = {**d, "gap": gap, "opposite_sign": opposite}
        entry["status"] = "HOLD_JUDGE_SENSITIVITY" if flagged else "OK"
        out[name] = entry
    return out


def write_table(path, rows: list[dict]) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    atomic_write(path, buffer.getvalue().encode("utf-8"))
