"""CLOSE, slot diagnostics, text-delivery metrics, pairing, bootstrap and the §8 decision."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from fractions import Fraction

SCHEMA = "value_label_time_scope"
SHORT = {"user", "user is", "user has"}
E17_TEXTS = ('["', '["User', '["User is', '["User has')


def parse(text: str):
    from gmem.experiment.h_explore_eval_generate import parse_item, parse_json_text

    obj, err = parse_json_text(text)
    if err is not None:
        return None, err
    return parse_item(obj, SCHEMA)


def close_slot(text: str) -> dict:
    item, err = parse(text)
    if item is not None:
        used, action = text, "unchanged"
    elif parse(text + '"]')[0] is not None:
        used, action = text + '"]', "append_quote_bracket"
    else:
        used, action = text, "unrepaired"
    used_item, used_err = parse(used)
    return {"original": text, "used": used, "action": action, "original_error": err, "used_error": used_err, "item": used_item}


def first_string(text: str):
    if not text.startswith('["'):
        return None
    try:
        value, _end = json.JSONDecoder().raw_decode(text, 1)
    except ValueError:
        return None
    return value if isinstance(value, str) else None


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def eligible(s: str) -> bool:
    return any(c.isalnum() for c in norm(s))


def slot_diag(text, item, eos, eos_index, masks, pattern) -> dict:
    obj, json_err = None, None
    try:
        obj = json.loads(text)
        json_ok = True
    except json.JSONDecodeError as exc:
        json_ok, json_err = False, {"msg": exc.msg, "pos": exc.pos}
    fields = obj if isinstance(obj, list) else None

    def field(i):
        return fields[i] if fields is not None and len(fields) > i else None

    value, label, scope = field(0), field(1), field(2)
    item_ok = item is not None
    return {
        "text": text, "json_ok": json_ok, "json_error": json_err, "item_ok": item_ok, "item": item,
        "type_error": json_ok and not item_ok, "eos": bool(eos), "eos_index": eos_index, "mask_count": masks,
        "first_token_eos": eos_index == 0, "empty_body": text == "",
        "value_empty": isinstance(value, str) and value == "", "value_blank": isinstance(value, str) and value != "" and not value.strip(),
        "label_empty": isinstance(label, str) and label == "", "label_blank": isinstance(label, str) and label != "" and not label.strip(),
        "scope": scope if item_ok else None, "scope_observed": item_ok,
        "regex_ok": re.fullmatch(pattern, text) is not None,
        "slot_strict": bool(item_ok and item[0].strip() and item[1].strip() and eos and masks == 0),
        "first_string": first_string(text),
    }


def group_eval(slots: list[dict], n: int, O: list, drop: list, strict: bool) -> dict:
    """Text-delivery metrics of one source. ``strict`` decides whether M is populated."""
    K = {norm(O[i][0]) for i in range(len(O)) if i not in set(drop)}
    L = {norm(O[i][0]) for i in drop}
    values = [s["item"][0] for s in slots] if strict else []
    M = [norm(v) for v in values if eligible(v)]
    Mc = [v for v in M if v not in SHORT]
    V, Vc = set(M), set(Mc)
    U, Uc = V - K, Vc - K
    return {
        "strict": bool(strict), "M": M, "distinct_values": len(V), "U_set": sorted(U), "U": len(U), "F": bool(strict and len(U) == n),
        "U_clean_set": sorted(Uc), "U_clean": len(Uc), "F_clean": bool(strict and len(Uc) == n),
        "dup": len(M) - len(V), "keep": len(V & K), "drop_copy": len(V & L),
        "short": sum(1 for s in slots if s["item_ok"] and (not eligible(s["item"][0]) or norm(s["item"][0]) in SHORT)),
        "short_no_alnum": sum(1 for s in slots if s["item_ok"] and not eligible(s["item"][0])),
        "short_phrase": sum(1 for s in slots if s["item_ok"] and norm(s["item"][0]) in SHORT),
    }


def unordered(slots: list[dict]) -> Counter:
    return Counter(norm(s["first_string"]) for s in slots if s["first_string"] is not None and s["first_string"].strip())


def _grams(s: str) -> set:
    return {s[i:i + 3] for i in range(len(s) - 2)}


def dice(a: str, b: str) -> Fraction:
    A, B = _grams(a), _grams(b)
    return Fraction(0) if not A or not B else Fraction(2 * len(A & B), len(A) + len(B))


def best_assignment(values: list[str], refs: list[str]) -> tuple[Fraction, tuple]:
    import itertools

    best = None
    for perm in itertools.permutations(range(len(refs))):
        total = sum((dice(norm(v), norm(refs[j])) for v, j in zip(values, perm)), Fraction(0))
        if best is None or total > best[0] or (total == best[0] and perm < best[1]):
            best = (total, perm)
    return best if best is not None else (Fraction(0), ())


def method_groups(rows, per_request_slots, strict_flags, gold) -> list[dict]:
    out = []
    for seq, (rec, slots, strict) in enumerate(zip(rows, per_request_slots, strict_flags), 1):
        g = group_eval(slots, rec["plan"]["n"], rec["O"], rec["plan"]["drop"], strict)
        refs = [x[0] for x in gold[rec["request_id"]]["G"]] if gold else None
        if refs is not None and strict:
            total, perm = best_assignment([s["item"][0] for s in slots], refs)
            g.update(ref_intersection=len(set(norm(s["item"][0]) for s in slots) & {norm(r) for r in refs}), dice_sum=total, dice_perm=list(perm))
        elif refs is not None:
            g.update(ref_intersection=0, dice_sum=Fraction(0), dice_perm=[])
        g["seq"] = seq
        out.append(g)
    return out


def summarize(groups: list[dict], slots_flat: list[dict], legacy: list[bool], ns: list[int]) -> dict:
    return {
        "item_ok_slots": sum(s["item_ok"] for s in slots_flat), "legacy_groups": sum(legacy), "S": sum(g["strict"] for g in groups),
        "strict_group_slots": None, "V": sum(g["distinct_values"] for g in groups), "U": sum(g["U"] for g in groups), "F": sum(g["F"] for g in groups),
        "U_clean": sum(g["U_clean"] for g in groups), "F_clean": sum(g["F_clean"] for g in groups),
        "dup_total": sum(g["dup"] for g in groups), "dup_groups": sum(g["dup"] > 0 for g in groups),
        "keep_total": sum(g["keep"] for g in groups), "keep_groups": sum(g["keep"] > 0 for g in groups),
        "drop_copy_total": sum(g["drop_copy"] for g in groups), "drop_copy_groups": sum(g["drop_copy"] > 0 for g in groups),
        "short": sum(g["short"] for g in groups), "short_no_alnum": sum(g["short_no_alnum"] for g in groups), "short_phrase": sum(g["short_phrase"] for g in groups),
        "ref_intersection": sum(g.get("ref_intersection", 0) for g in groups),
        "dice_best_sum_over_119": str(sum((g.get("dice_sum", Fraction(0)) for g in groups), Fraction(0)) / 119),
        "dice_group_mean": str(sum((g.get("dice_sum", Fraction(0)) / n for g, n in zip(groups, ns)), Fraction(0)) / len(groups)),
    }


def anchors_of(summary: dict) -> list:
    return [summary[k] for k in ("item_ok_slots", "legacy_groups", "S", "strict_group_slots", "V", "U", "F", "ref_intersection")]


def b_metric(rows, legacy, nonblank) -> Fraction:
    return sum((Fraction(int(l) * nb, r["plan"]["n"]) for r, l, nb in zip(rows, legacy, nonblank)), Fraction(0)) / len(rows)


def strata_of(j_slots: list[dict]) -> tuple[list[str], dict]:
    labels = []
    for s in j_slots:
        t = s["text"]
        if s["item_ok"]:
            labels.append("A")
        elif parse(t + '"]')[0] is not None:
            labels.append("B" if t.endswith('","long_term') or t.endswith('","unknown') else "C")
        elif t.startswith('["') and first_string(t) is not None:
            labels.append("D")
        else:
            labels.append("E")
    counts = Counter(labels)
    e17 = sum(1 for s, lab in zip(j_slots, labels) if lab == "E" and s["text"] in E17_TEXTS)
    return labels, {**{k: counts.get(k, 0) for k in "ABCDE"}, "E17": e17}


def baseline_table(rows, derived, gold, schema) -> dict:
    """J, AR, CLOSE and CLOSE_REGEX on the sealed B13 outputs (CPU parent process only)."""
    import json as _json
    from pathlib import Path

    pattern = _json.loads((Path(__file__).resolve().parents[3] / "runs/v3_h_exploratory_01/dingo_hfill_v1/schema_regex.json").read_text(encoding="utf-8"))[schema]
    j_slots, ar_slots, close_slots, regex_slots = [], [], [], []
    close_rows = []
    for rec, j, a in zip(rows, derived["FIX-J"], derived["AR"]):
        js, as_ = [], []
        for k, s in enumerate(j["slots"]):
            js.append(slot_diag(s["text"], parse(s["text"])[0], s["eos"], s["eos_index"], sum(t == 5 for t in s["token_ids"]), pattern))
        for s in a["slots"]:
            as_.append(slot_diag(s["text"], parse(s["text"])[0], s["eos"], s["eos_index"], 0, pattern))
        cs, rs = [], []
        for s in js:
            c = close_slot(s["text"])
            d = slot_diag(c["used"], c["item"], s["eos"], s["eos_index"], s["mask_count"], pattern)
            cs.append(d)
            rs.append({**d, "item_ok": d["item_ok"] and d["regex_ok"], "slot_strict": d["slot_strict"] and d["regex_ok"]})
            close_rows.append({"request_id": rec["request_id"], **{k: c[k] for k in ("original", "used", "action", "original_error", "used_error")}})
        j_slots.append(js)
        ar_slots.append(as_)
        close_slots.append(cs)
        regex_slots.append(rs)

    def strict_of(groups, key="slot_strict"):
        return [all(s[key] for s in g) for g in groups]

    def legacy_of(groups):
        return [all(s["item_ok"] for s in g) for g in groups]

    table = {"anchors": {}, "groups": {}}
    for name, slots in (("FIX-J", j_slots), ("CLOSE", close_slots), ("CLOSE_REGEX", regex_slots), ("AR", ar_slots)):
        st = strict_of(slots)
        groups = method_groups(rows, slots, st, gold)
        flat = [s for g in slots for s in g]
        summary = summarize(groups, flat, legacy_of(slots), [r["plan"]["n"] for r in rows])
        summary["strict_group_slots"] = sum(rec["plan"]["n"] for rec, x in zip(rows, st) if x)
        table["anchors"][name] = anchors_of(summary)
        table["groups"][name] = groups
        table.setdefault("summary", {})[name] = summary
    labels, counts = strata_of([s for g in j_slots for s in g])
    table["strata"] = counts
    table["strata_labels"] = labels
    flat_j = [s for g in j_slots for s in g]
    table["j_failures"] = {"unclosed_string": sum(1 for s in flat_j if not s["item_ok"] and not s["json_ok"] and "Unterminated string" in (s["json_error"] or {}).get("msg", "")),
                           "extra_content": sum(1 for s in flat_j if not s["item_ok"] and not s["json_ok"] and "Extra data" in (s["json_error"] or {}).get("msg", ""))}
    table["close_added_item_ok"] = sum(s["item_ok"] for g in close_slots for s in g) - sum(s["item_ok"] for s in flat_j)
    table["close_empty_scope_regex_fail"] = sum(1 for g in close_slots for s in g if s["item_ok"] and s["scope"] == "" and not s["regex_ok"])
    table["j_first_string_slots"] = sum(s["first_string"] is not None for s in flat_j)
    table["j_starts_with_bracket_quote"] = sum(s["text"].startswith('["') for s in flat_j)
    e_other = [(i // 2, i % 2) for i, (s, lab) in enumerate(zip(flat_j, labels)) if lab == "E" and s["text"] not in E17_TEXTS]
    table["e_other_slot"] = list(e_other[0]) if len(e_other) == 1 else e_other
    table["b_j"] = b_metric(rows, [d["legacy_valid"] for d in derived["FIX-J"]], [d["nonblank_value_slots"] for d in derived["FIX-J"]])
    table["close_clean"] = {"U_clean": table["summary"]["CLOSE"]["U_clean"], "F_clean": table["summary"]["CLOSE"]["F_clean"]}
    table["close_rows"] = close_rows
    table["slots"] = {"FIX-J": j_slots, "CLOSE": close_slots, "AR": ar_slots}
    return table


def paired(rows, groups: dict) -> list[dict]:
    out = []
    for i, rec in enumerate(rows):
        row = {"seq": i + 1, "request_id": rec["request_id"], "n": rec["plan"]["n"]}
        for m in ("FIX-J", "CLOSE", "CLOSE_REGEX", "FIX-J+DINGO", "AR"):
            g = groups[m][i]
            row[m] = {k: g[k] for k in ("strict", "U", "F", "U_clean", "F_clean", "distinct_values")}
        for ref in ("CLOSE", "FIX-J", "AR"):
            a, b = groups["FIX-J+DINGO"][i], groups[ref][i]
            row[f"DGO-{ref}"] = {k: int(a[k]) - int(b[k]) for k in ("strict", "F", "F_clean")} | {k: a[k] - b[k] for k in ("U", "U_clean")}
        out.append(row)
    return out


def bootstrap(rows, groups, seed=2701, reps=10000) -> dict:
    import numpy as np

    idx = np.random.Generator(np.random.PCG64(seed)).integers(0, 57, size=(reps, 57))
    n = np.array([r["plan"]["n"] for r in rows], dtype=float)

    def series(m, key):
        return np.array([float(g[key]) for g in groups[m]])

    out = {"seed": seed, "replicates": reps, "index_sha256": __import__("hashlib").sha256(idx.astype("<i8").tobytes()).hexdigest(), "pairs": {}}
    for ref in ("CLOSE", "FIX-J", "AR"):
        res = {}
        for key in ("strict", "F", "F_clean", "U", "U_clean"):
            a, b = series("FIX-J+DINGO", key), series(ref, key)
            if key in ("U", "U_clean"):
                da = a[idx].sum(1) / n[idx].sum(1)
                db = b[idx].sum(1) / n[idx].sum(1)
                point = a.sum() / n.sum() - b.sum() / n.sum()
            else:
                da, db = a[idx].mean(1), b[idx].mean(1)
                point = a.mean() - b.mean()
            lo, hi = np.quantile(da - db, [0.025, 0.975], method="linear")
            res[key] = {"diff": float(point), "ci_low": float(lo), "ci_high": float(hi), "crosses_zero": bool(lo <= 0 <= hi)}
        out["pairs"][f"FIX-J+DINGO-{ref}"] = res
    return out


def decide(S: int, U_clean: int, F_clean: int, ci_u_low: float, ci_f_low: float) -> str:
    if S <= 44 and U_clean <= 85 and F_clean <= 37:
        return "STOP_NO_INCREMENT"
    if S > 44 and U_clean <= 85 and F_clean <= 37:
        return "STOP_STRUCTURE_ONLY"
    if S >= 44 and U_clean > 85 and F_clean > 37 and ci_u_low > 0 and ci_f_low > 0:
        return "CANDIDATE_FOR_SEPARATE_REVIEW"
    return "INCONCLUSIVE_REPORT_ONLY"
