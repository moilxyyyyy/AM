"""A0: one qualification function for both placements, and the shared training table."""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter

from gmem.datasets.alps_v3 import public_dialogue
from gmem.experiment.h_explore import build_training_rows, group_hash, roundtrip_targets
from gmem.models.length_guard import measure_view, target_representable, view_payload
from gmem.models.prompt_v3 import special_token_strings
from gmem.models.views_v3 import build_h
from gmem.state.schema_v3 import plan_and_new
from gmem.state.wire import dumps

SCHEMA = "value_label_time_scope"
ROW_PROTOCOL = "gmem-ab-maskfix-ai-v12"
ASSUMPTION = {"S_assumed": "YES_EXPLORATORY_ONLY", "S_cert": "NOT_REVIEWED"}
PARITY_FIELDS = ("uid", "group_key", "mode", "view_id", "view_hash", "schema", "plan", "target", "raw_weight", "weight")


class DataHold(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise DataHold(message)


def qualify(src: dict, gold_items: list, tok: dict, cap: int = 8192):
    require(src["split"] == "dev" and src["task"] == "T2", "only dev T2 sources qualify")
    require(src["placement"] in ("fit", "inner_dev"), f"unexpected placement {src['placement']}")
    require(set(tok) == {"ar", "illada"}, "exactly the ar and illada tokenizers are required")
    view = build_h(src)
    require(view["kind"] == "H" and view["complete"] and not view["omitted"], "H view is incomplete")
    require(
        (view["O"], view["H"], view["N"], view["D"]) == (src["old_items"], src["old_dialogue"], src["new_dialogue"], []),
        "H view differs from O + H0 + N0",
    )
    old = view["O"]
    plan, new = plan_and_new(old, gold_items, SCHEMA)
    lengths = measure_view(view, tok, cap)["models"]
    I, F, detail = {}, {}, {}
    for key in ("ar", "illada"):
        t = tok[key]
        I[key] = int(lengths[key]["fits"])
        rep = target_representable(t, "T2", old, gold_items, plan, new, SCHEMA)
        trip = roundtrip_targets(t, old, gold_items, SCHEMA)
        if any(str(part).startswith("roundtrip_error") for part in trip["reason"].split(",")):
            # A schema or codec exception is an implementation problem, not F=0.
            if "SchemaDrift" in trip["reason"]:
                raise DataHold(f"schema drift during round trip for {src['uid']}: {trip['reason']}")
        F[key] = int(rep["F"] == 1 and trip["ok"])
        detail[key] = {"lengths": lengths[key], "representable": rep, "roundtrip": trip}
    keep = all(I.values()) and all(F.values())
    return keep, I, F, detail, plan, new


def public_payload(src: dict) -> dict:
    return {
        "O": src["old_items"],
        "H": public_dialogue(src["old_dialogue"]),
        "N": public_dialogue(src["new_dialogue"]),
        "D": [],
    }


def payload_roundtrip(src: dict, tok: dict) -> None:
    view = build_h(src)
    expected = json.loads(dumps(public_payload(src)))
    for key, t in tok.items():
        decoded = json.loads(view_payload(view, special_token_strings(t)))
        require(decoded == expected, f"{key} payload does not restore O/H/N for {src['uid']}")


def digest(obj) -> str:
    return hashlib.sha256(dumps(obj).encode("utf-8")).hexdigest()


def qualification_table(sources: list[dict], gold: dict, tok: dict) -> list[dict]:
    """One record per source, before filtering, in the original input order."""
    out = []
    for src in sources:
        payload_roundtrip(src, tok)
        keep, I, F, detail, plan, _new = qualify(src, gold[src["uid"]]["items"], tok)
        view = build_h(src)
        reasons = []
        for key, name in (("ar", "ar"), ("illada", "illada")):
            if not I[key]:
                reasons.append(f"overflow_{name}")
            if detail[key]["representable"]["F"] != 1:
                reasons.append(f"unrepresentable_{name}:{detail[key]['representable']['reason']}")
            if not detail[key]["roundtrip"]["ok"]:
                reasons.append(f"roundtrip_{name}:{detail[key]['roundtrip']['reason']}")
        keep_without_roundtrip = all(I.values()) and all(detail[k]["representable"]["F"] == 1 for k in detail)
        record = {
            "uid": src["uid"],
            "group_key": src["group_key"],
            "placement": src["placement"],
            "I_AR": I["ar"],
            "I_iLLaDA": I["illada"],
            "F_ar_v3": F["ar"],
            "F_illada_v3": F["illada"],
            "I_common": int(all(I.values())),
            "F_common": int(all(F.values())),
            "keep": bool(keep),
            "reasons": reasons,
            "excluded_only_by_roundtrip": bool(keep_without_roundtrip and not keep),
            "n": int(plan["n"]),
            "n_drop": len(plan["drop"]),
            "L_max_ar": detail["ar"]["lengths"]["L_max"],
            "L_max_illada": detail["illada"]["lengths"]["L_max"],
            "view_hash": view["visible_hash"],
            "O_sha256": digest(src["old_items"]),
            "H_sha256": digest(public_dialogue(src["old_dialogue"])),
            "N_sha256": digest(public_dialogue(src["new_dialogue"])),
            "n_old_items": len(src["old_items"]),
            "H_turns": len(src["old_dialogue"]),
            "N_turns": len(src["new_dialogue"]),
            "H_roles": [turn["role"] for turn in src["old_dialogue"]],
            "N_roles": [turn["role"] for turn in src["new_dialogue"]],
        }
        # Assumption markers are attached only after eligibility has been decided.
        record.update(ASSUMPTION)
        out.append(record)
    return out


def shared_training_rows(fit_sources: list[dict], gold: dict, table: list[dict]) -> list[dict]:
    records = [{"uid": r["uid"], "visible_hash": r["view_hash"], "in_H_common": int(r["keep"])} for r in table]
    rows = build_training_rows(fit_sources, gold, records, SCHEMA)
    out = []
    for row in rows:
        clean = {k: v for k, v in row.items() if k not in ("protocol", "track_status", "S_cert", "S_assumed")}
        clean["protocol"] = ROW_PROTOCOL
        clean.update(ASSUMPTION)
        out.append(clean)
    return out


def row_projection(row: dict) -> dict:
    return {key: row[key] for key in PARITY_FIELDS}


def parity_problems(expected: list[dict], actual: list[dict]) -> list[str]:
    """Row-by-row comparison of two training tables. Weights must match exactly."""
    problems = []
    if len(expected) != len(actual):
        problems.append(f"row count {len(actual)} != {len(expected)}")
    for index, (left, right) in enumerate(zip(expected, actual)):
        for key in PARITY_FIELDS:
            if dumps(left[key]) != dumps(right[key]):
                problems.append(f"row {index} field {key} differs")
        if len(problems) > 50:
            break
    return problems


def check_group_weights(rows: list[dict]) -> None:
    by_group = Counter()
    for row in rows:
        by_group[row["group_key"]] += row["weight"]
    target = len(rows) / len(by_group)
    for group, total in by_group.items():
        require(abs(total - target) <= 1e-9, f"group weight {total} differs from R/G for {group}")


def epoch_orders(n_rows: int, seed: int = 42, epochs: int = 3) -> list[list[int]]:
    orders = []
    for epoch in range(epochs):
        order = list(range(n_rows))
        random.Random(seed + epoch).shuffle(order)
        orders.append(order)
    return orders


def schedule_digests(rows: list[dict], accum: int = 16) -> list[dict]:
    out = []
    for epoch, order in enumerate(epoch_orders(len(rows))):
        steps = []
        for cursor in range(0, len(order), accum):
            batch = order[cursor : cursor + accum]
            steps.append(
                {
                    "cursor": cursor,
                    "real_n": len(batch),
                    "rows_sha256": digest(batch),
                    "weights_sha256": digest([rows[i]["weight"] for i in batch]),
                }
            )
        out.append({"epoch": epoch, "order_sha256": digest(order), "n_steps": len(steps), "steps": steps})
    return out


def panel_counts(table: list[dict]) -> dict:
    out = {}
    for placement in ("fit", "inner_dev"):
        part = [r for r in table if r["placement"] == placement]
        kept = [r for r in part if r["keep"]]
        out[placement] = {
            "sources_before_filter": len(part),
            "kept": len(kept),
            "I_AR": sum(r["I_AR"] for r in part),
            "I_iLLaDA": sum(r["I_iLLaDA"] for r in part),
            "F_ar_v3": sum(r["F_ar_v3"] for r in part),
            "F_illada_v3": sum(r["F_illada_v3"] for r in part),
            "I_common": sum(r["I_common"] for r in part),
            "F_common": sum(r["F_common"] for r in part),
            "I_by_F_common": {f"I{i}_F{f}": sum(1 for r in part if r["I_common"] == i and r["F_common"] == f) for i in (0, 1) for f in (0, 1)},
            "excluded_only_by_roundtrip": sum(r["excluded_only_by_roundtrip"] for r in part),
            "n_distribution_kept": {str(k): v for k, v in sorted(Counter(r["n"] for r in kept).items())},
        }
    return out


def eval_sets(table: list[dict]) -> dict:
    kept = [r for r in table if r["placement"] == "inner_dev" and r["keep"]]
    plus = [r for r in kept if r["n"] > 0]
    two = [r for r in kept if r["n"] >= 2]
    return {
        "E": [r["uid"] for r in kept],
        "E_plus": [r["uid"] for r in plus],
        "E2": [r["uid"] for r in two],
        "items_total": sum(r["n"] for r in plus),
        "multi_slot_sources": len(two),
        "n_distribution": {str(k): v for k, v in sorted(Counter(r["n"] for r in kept).items())},
        "E_group_hashes": [group_hash(r["group_key"]) for r in kept],
    }
