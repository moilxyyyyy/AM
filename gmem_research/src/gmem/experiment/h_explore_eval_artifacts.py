"""Post-seal EXP2 artifacts required by the H exploratory protocol."""

from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np

from gmem.experiment.h_explore_eval import EVAL_BANNER, population_flags
from gmem.experiment.h_explore_eval_generate import apply_plan
from gmem.state.multiset import official_state_f1
from gmem.state.schema_v3 import canon_for, plan_and_new
from gmem.state.score_v3 import score_v1, score_v3
from gmem.state.wire import project_arm

POPS = ("ALL-H", "INTACT-H", "PRIMARY-EXP-H", "REVIEWED-YES-FIT-H")
WRITE_METHODS = ("AF", "DF", "AA", "AD", "DA", "DD", "OA", "ODJ", "ODS", "EMPTY", "COPY", "DROP")
FULL_METHODS = ("AF", "DF")
PLAN_METHODS = ("P-A", "P-D")


def _mean(values):
    nums = [float(v) for v in values if v is not None]
    return float(np.mean(nums)) if nums else None


def _pct(values, q):
    nums = [float(v) for v in values if v is not None]
    return float(np.percentile(nums, q)) if nums else None


def _set_f1(pred, gold):
    left, right = set(pred), set(gold)
    if not left and not right:
        return None
    inter = len(left & right)
    if inter == 0:
        return 0.0
    prec = inter / len(left)
    rec = inter / len(right)
    return 2 * prec * rec / (prec + rec)


def project_old(old, schema):
    if schema == "value_only":
        return [[item[0]] for item in old]
    return [list(item) for item in old]


def score_rule_baselines(sources, gold, manifest, raw_rows) -> list[dict]:
    man = {row["uid"]: row for row in manifest}
    plans = {(row["uid"], row["schema"], row["method"]): row for row in raw_rows if row.get("method") == "P-A"}
    rows = []
    for source in sources:
        flags = population_flags(man[source["uid"]])
        for schema in ("value_only", "value_label_time_scope"):
            old = project_old(source["old_items"], schema)
            g = [project_arm(item, schema) for item in gold[source["uid"]]["items"]]
            scorer = score_v1 if schema == "value_only" else score_v3
            specs = [("EMPTY", [], True, None), ("COPY", old, True, None)]
            plan_row = plans.get((source["uid"], schema, "P-A"))
            if man[source["uid"]]["I_common"] != 1:
                specs.append(("DROP", None, False, "I_ZERO"))
            elif not plan_row or not plan_row.get("valid"):
                specs.append(("DROP", None, False, "plan_invalid"))
            else:
                pred, err = apply_plan(source["old_items"], {"drop": list(plan_row["parsed"]["drop"]), "n": 0}, [], schema)
                specs.append(("DROP", pred, err is None and pred is not None, err))
            for method, pred, valid, err in specs:
                metrics = scorer(old, g, pred or [], valid)
                rows.append(
                    {
                        "uid": source["uid"],
                        "group_key": source["group_key"],
                        "schema": schema,
                        "method": method,
                        "valid": valid,
                        "error_code": err,
                        "seconds": 0.0,
                        "forwards": 0,
                        "skip": man[source["uid"]]["I_common"] != 1 and method == "DROP",
                        **metrics,
                        **flags,
                        "changed": old != g,
                        "banner": EVAL_BANNER,
                    }
                )
    return rows


def plan_metric_rows(sources, gold, manifest, raw_rows) -> list[dict]:
    man = {row["uid"]: row for row in manifest}
    plans = {(row["uid"], row["schema"], row["method"]): row for row in raw_rows if row.get("method") in PLAN_METHODS}
    rows = []
    for source in sources:
        flags = population_flags(man[source["uid"]])
        for schema in ("value_only", "value_label_time_scope"):
            gold_plan, _new = plan_and_new(source["old_items"], gold[source["uid"]]["items"], schema)
            for method in PLAN_METHODS + ("COUNT2", "FIXED_DROP0_N2"):
                if method in PLAN_METHODS:
                    hit = plans.get((source["uid"], schema, method))
                    skip = man[source["uid"]]["I_common"] != 1
                    valid = bool(hit and hit.get("valid") and not skip)
                    pred = hit.get("parsed") if valid else None
                    err = None if valid else (hit.get("error_code") if hit else "missing")
                elif method == "COUNT2":
                    skip, valid, pred, err = False, True, {"drop": [], "n": 2}, None
                else:
                    skip, valid, pred, err = False, True, {"drop": [], "n": 2}, None
                drop_f1 = _set_f1(pred["drop"], gold_plan["drop"]) if valid else 0.0
                both_empty = bool(valid and not pred["drop"] and not gold_plan["drop"])
                rows.append(
                    {
                        "uid": source["uid"],
                        "group_key": source["group_key"],
                        "schema": schema,
                        "method": method,
                        "valid": valid,
                        "skip": skip,
                        "error_code": err,
                        "gold_n": gold_plan["n"],
                        "pred_n": None if not valid else pred["n"],
                        "n_acc": int(valid and pred["n"] == gold_plan["n"]),
                        "drop_em": int(valid and pred["drop"] == list(gold_plan["drop"])),
                        "plan_em": int(valid and pred["drop"] == list(gold_plan["drop"]) and pred["n"] == gold_plan["n"]),
                        "drop_f1": drop_f1,
                        "drop_both_empty": both_empty,
                        **flags,
                        "banner": EVAL_BANNER,
                    }
                )
    return rows


def summarize_plans(plan_rows: list[dict]) -> list[dict]:
    out = []
    for schema in ("value_only", "value_label_time_scope"):
        for method in PLAN_METHODS + ("COUNT2", "FIXED_DROP0_N2"):
            for pop in POPS:
                sel = [row for row in plan_rows if row["schema"] == schema and row["method"] == method and row.get(pop)]
                if not sel:
                    continue
                operated = [row for row in sel if not row.get("drop_both_empty")]
                recalls = []
                by_n = defaultdict(list)
                for row in sel:
                    by_n[row["gold_n"]].append(row["n_acc"])
                for vals in by_n.values():
                    recalls.append(sum(vals) / len(vals))
                out.append(
                    {
                        "schema": schema,
                        "method": method,
                        "population": pop,
                        "n_rows": len(sel),
                        "n_groups": len({row["group_key"] for row in sel}),
                        "valid_rate": sum(1 for row in sel if row["valid"]) / len(sel),
                        "n_acc": sum(row["n_acc"] for row in sel) / len(sel),
                        "n_macro_recall": float(np.mean(recalls)) if recalls else None,
                        "drop_em": sum(row["drop_em"] for row in sel) / len(sel),
                        "plan_em": sum(row["plan_em"] for row in sel) / len(sel),
                        "drop_f1_operated": _mean([row["drop_f1"] for row in operated]),
                        "drop_both_empty": sum(1 for row in sel if row.get("drop_both_empty")),
                        "banner": EVAL_BANNER,
                    }
                )
    return out


def summarize_writes(scored: list[dict], methods=WRITE_METHODS) -> list[dict]:
    out = []
    for schema in ("value_only", "value_label_time_scope"):
        for method in methods:
            for pop in POPS:
                sel = [row for row in scored if row.get("schema") == schema and row.get("method") == method and row.get(pop)]
                if not sel:
                    continue
                changed = [row for row in sel if row.get("changed")]
                out.append(
                    {
                        "schema": schema,
                        "method": method,
                        "population": pop,
                        "n_rows": len(sel),
                        "n_groups": len({row["group_key"] for row in sel}),
                        "n_changed": len(changed),
                        "valid_rate": sum(1 for row in sel if row.get("valid")) / len(sel),
                        "delta_f1": _mean([row.get("delta_f1") for row in changed]),
                        "new_f1": _mean([row.get("new_f1") for row in sel if row.get("n_add")]),
                        "changed_em": _mean([row.get("changed_em") for row in changed]),
                        "system_em": _mean([row.get("system_em") for row in sel]),
                        "banner": EVAL_BANNER,
                    }
                )
    return out


def full_metric_rows(sources, gold, manifest, raw_rows) -> list[dict]:
    man = {row["uid"]: row for row in manifest}
    source_by = {row["uid"]: row for row in sources}
    rows = []
    for row in raw_rows:
        if row.get("method") not in FULL_METHODS:
            continue
        source = source_by[row["uid"]]
        schema = row["schema"]
        old = project_old(source["old_items"], schema)
        g = [project_arm(item, schema) for item in gold[row["uid"]]["items"]]
        flags = population_flags(man[row["uid"]])
        valid = bool(row.get("valid")) and not row.get("skip")
        pred = row.get("parsed") if valid else []
        scorer = score_v1 if schema == "value_only" else score_v3
        metrics = scorer(old, g, pred or [], valid)
        rows.append(
            {
                "uid": row["uid"],
                "group_key": row["group_key"],
                "schema": schema,
                "method": row["method"],
                "valid": valid,
                "skip": row.get("skip"),
                "error_code": row.get("error_code"),
                "state_f1": 0.0 if not valid else official_state_f1(pred or [], g, canon_for(schema)),
                **metrics,
                **flags,
                "banner": EVAL_BANNER,
            }
        )
    return rows


def cost_rows(scored: list[dict]) -> list[dict]:
    out = []
    methods = sorted({row.get("method") for row in scored if row.get("method")})
    for schema in ("value_only", "value_label_time_scope"):
        for method in methods:
            sel = [row for row in scored if row.get("schema") == schema and row.get("method") == method]
            if not sel:
                continue
            runnable = [row for row in sel if not row.get("skip")]
            success = [row for row in runnable if row.get("valid")]
            seconds = [row.get("seconds") for row in runnable]
            out.append(
                {
                    "schema": schema,
                    "method": method,
                    "n_rows": len(sel),
                    "n_runnable": len(runnable),
                    "n_valid": len(success),
                    "gpu_seconds_sum": float(np.sum([s or 0.0 for s in seconds])) if seconds else 0.0,
                    "seconds_p50": _pct(seconds, 50),
                    "seconds_p95": _pct(seconds, 95),
                    "forwards_sum": float(np.sum([row.get("forwards") or 0 for row in runnable])),
                    "cost_per_success": (float(np.sum([s or 0.0 for s in seconds])) / len(success)) if success else None,
                    "peak_allocated_mb": "未记录",
                    "peak_reserved_mb": "未记录",
                    "exclusive_gpu": False,
                    "note": "dual-GPU eval; per-call seconds kept, exclusive-GPU timing not claimed",
                    "banner": EVAL_BANNER,
                }
            )
    return out


def extra_population_counts(manifest: list[dict]) -> list[dict]:
    rows = []
    for status in ("NO", "UNCLEAR", "CONFLICT"):
        sel = [row for row in manifest if row.get("review_status_v2") == status]
        rows.append(
            {
                "population": f"REVIEWED-{status}-v2",
                "n_groups": len({row["group_key"] for row in sel}),
                "n_rows": len(sel),
                "banner": EVAL_BANNER,
            }
        )
    failed = [row for row in manifest if row.get("I_common") != 1]
    rows.append(
        {
            "population": "FAILED/UNKNOWN",
            "n_groups": len({row["group_key"] for row in failed}),
            "n_rows": len(failed),
            "banner": EVAL_BANNER,
            "reason": "I_common=0",
        }
    )
    return rows
