"""E0 audit for protocol gmem-3.0. Validation references are never opened."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from gmem.datasets.alps_v3 import file_sha256, load_gold, load_inputs, load_split_lock
from gmem.experiment.evidence_v3 import legacy_fragment_check, locate_item, mark_omitted
from gmem.manifests import write_json
from gmem.models.length_guard import measure_view, target_representable
from gmem.models.prompt_v3 import prompt_hashes
from gmem.models.views_v3 import build_b2, build_cr, build_d, build_h, build_n
from gmem.state.schema_v3 import SchemaDrift, canon_v3, plan_and_new, replay_ok
from gmem.state.wire import dumps

EXPECTED = {
    "dev_n": {"0": 2, "1": 18, "2": 402, "3": 28, "4": 3, "8": 1},
    "fit_n": {"0": 2, "1": 17, "2": 342, "3": 21, "4": 2, "8": 1},
    "dev_add": 926,
    "dev_retire": 388,
    "dev_add_only": 164,
    "dev_mixed": 288,
    "dev_noop": 2,
    "legacy": {"n_all": 666, "union_only": 31, "still_missing": 17, "no_fragment": 212},
}


def _sha_bytes(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_tokenizers(config: dict) -> tuple[dict, list[str]]:
    missing = []
    tokenizers = {}
    try:
        from transformers import AutoTokenizer
    except ImportError:
        return {}, ["transformers"]
    for name in ("qwen", "illada"):
        path = Path(config["paths"][name])
        if not (path / "config.json").is_file() and not (path / "tokenizer_config.json").is_file():
            missing.append(name)
            continue
        kwargs = {"local_files_only": True, "trust_remote_code": name == "illada"}
        tokenizers[name] = AutoTokenizer.from_pretrained(str(path), **kwargs)
        if getattr(tokenizers[name], "truncation", False):
            tokenizers[name].truncation = False
    return tokenizers, missing


def _dialogue_sig(turns: list[dict]) -> str:
    return dumps([[turn["role"], turn["text"]] for turn in turns])


def _pair_dev(t1_rows, t2_rows, gold_t1, gold_t2):
    t1 = {row["benchmark_id"]: row for row in t1_rows}
    t2 = {row["benchmark_id"]: row for row in t2_rows}
    ids = [row["benchmark_id"] for row in t2_rows]
    same_ids = set(t1) == set(t2) and len(ids) == len(set(ids))
    dialogue_mismatch = 0
    memory_mismatch = 0
    for benchmark_id in ids:
        left = t1.get(benchmark_id)
        right = t2.get(benchmark_id)
        if left is None or right is None:
            dialogue_mismatch += 1
            continue
        if _dialogue_sig(left["dialogue"]) != _dialogue_sig(right["old_dialogue"]):
            dialogue_mismatch += 1
        if Counter(map(canon_v3, gold_t1[left["uid"]]["items"])) != Counter(map(canon_v3, right["old_items"])):
            memory_mismatch += 1
    return {
        "same_source_ids": same_ids and len(ids) == 454,
        "n_ids": len(ids),
        "dialogue_mismatch": dialogue_mismatch,
        "memory_mismatch": memory_mismatch,
    }


def _delta_stats(t2_rows, gold_t2) -> dict:
    hist = Counter()
    added = retired = add_only = mixed = noop = 0
    multi_ge2 = 0
    for row in t2_rows:
        gold = gold_t2[row["uid"]]["items"]
        plan, new = plan_and_new(row["old_items"], gold, "value_label_time_scope")
        hist[str(plan["n"])] += 1
        added += plan["n"]
        retired += len(plan["drop"])
        if plan["n"] == 0 and not plan["drop"]:
            noop += 1
        elif plan["n"] and plan["drop"]:
            mixed += 1
        elif plan["n"] and not plan["drop"]:
            add_only += 1
        if plan["n"] >= 2:
            multi_ge2 += 1
    return {
        "n_hist": dict(hist),
        "added": added,
        "retired": retired,
        "add_only": add_only,
        "mixed": mixed,
        "noop": noop,
        "multi_ge2": multi_ge2,
        "rows": len(t2_rows),
    }


def _hist_match(actual: dict, expected: dict) -> bool:
    keys = set(actual) | set(expected)
    return all(int(actual.get(key, 0)) == int(expected.get(key, 0)) for key in keys)


def _six_field_diagnostic(vendor: Path) -> dict:
    """Historical six-field counts, recorded only to explain the listed reverse check."""
    from collections import defaultdict, deque

    from gmem.datasets.alps import load_joined
    from gmem.state.canonical import canon as canon6

    rows = load_joined(vendor, "dev", "task2")
    hist = Counter()
    added = retired = 0
    for row in rows:
        free = defaultdict(deque)
        for index, item in enumerate(row["memory"]):
            free[canon6(item)].append(index)
        new_n = 0
        for item in row["target"]:
            queue = free[canon6(item)]
            if queue:
                queue.popleft()
            else:
                new_n += 1
        drop = sum(len(queue) for queue in free.values())
        hist[str(new_n)] += 1
        added += new_n
        retired += drop
    return {"n_hist": dict(hist), "added": added, "retired": retired, "rows": len(rows)}


def run_audit(config: dict, run_dir: Path, split: str = "dev") -> dict:
    package = Path(config["paths"]["package_root"])
    vendor = Path(config["paths"]["vendor"])
    lock_path = package / config["paths"]["split_lock"]
    lock_rows = load_split_lock(lock_path)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "source").mkdir(parents=True, exist_ok=True)
    (run_dir / "E0").mkdir(parents=True, exist_ok=True)

    inputs = {}
    gold = {}
    schema_drift = []
    for data_split, task in (
        ("examples", "T1"),
        ("examples", "T2"),
        ("dev", "T1"),
        ("dev", "T2"),
        ("validation", "T1"),
        ("validation", "T2"),
    ):
        try:
            inputs[(data_split, task)] = load_inputs(vendor, data_split, task, lock_rows)
        except SchemaDrift as exc:
            schema_drift.append({"split": data_split, "task": task, "error": str(exc)})
            inputs[(data_split, task)] = []
        if data_split != "validation":
            gold[(data_split, task)] = load_gold(vendor, data_split, task, inputs[(data_split, task)])

    counts = Counter((row["split"], row["task"], row["placement"]) for row in lock_rows)
    split_ok = (
        counts[("dev", "T1", "fit")] == 385
        and counts[("dev", "T2", "fit")] == 385
        and counts[("dev", "T1", "inner_dev")] == 69
        and counts[("dev", "T2", "inner_dev")] == 69
        and counts[("validation", "T1", "validation")] == 454
        and counts[("validation", "T2", "validation")] == 454
        and len(inputs[("dev", "T1")]) == 454
        and len(inputs[("dev", "T2")]) == 454
        and len(inputs[("validation", "T1")]) == 454
        and len(inputs[("validation", "T2")]) == 454
    )

    # isolation on inputs only
    def fingerprints(rows):
        sessions = set()
        texts = set()
        for row in rows:
            if row["session_id"]:
                sessions.add(row["session_id"])
            if row["canonical_id"]:
                sessions.add("c:" + row["canonical_id"])
            turns = row["dialogue"] or (row["old_dialogue"] + row["new_dialogue"])
            texts.add(_dialogue_sig(turns))
        return sessions, texts

    fit_rows = [row for row in inputs[("dev", "T2")] if row["placement"] == "fit"]
    inner_rows = [row for row in inputs[("dev", "T2")] if row["placement"] == "inner_dev"]
    val_rows = inputs[("validation", "T2")]
    fit_s, fit_t = fingerprints(fit_rows)
    inner_s, inner_t = fingerprints(inner_rows)
    val_s, val_t = fingerprints(val_rows)
    leak = {
        "fit_inner_session": len(fit_s & inner_s),
        "fit_val_session": len(fit_s & val_s),
        "inner_val_session": len(inner_s & val_s),
        "fit_inner_text": len(fit_t & inner_t),
        "fit_val_text": len(fit_t & val_t),
        "inner_val_text": len(inner_t & val_t),
    }
    leak_ok = all(value == 0 for value in leak.values())

    reverse = _pair_dev(inputs[("dev", "T1")], inputs[("dev", "T2")], gold[("dev", "T1")], gold[("dev", "T2")])
    fit_t1 = [row for row in inputs[("dev", "T1")] if row["placement"] == "fit"]
    fit_t2 = [row for row in inputs[("dev", "T2")] if row["placement"] == "fit"]
    inner_t1 = [row for row in inputs[("dev", "T1")] if row["placement"] == "inner_dev"]
    fit_gold_t1 = {row["uid"]: gold[("dev", "T1")][row["uid"]] for row in fit_t1}
    fit_gold_t2 = {row["uid"]: gold[("dev", "T2")][row["uid"]] for row in fit_t2}
    fit_pair = _pair_dev(fit_t1, fit_t2, fit_gold_t1, fit_gold_t2)
    fit_pair["same_source_ids"] = fit_pair["n_ids"] == 385 and fit_pair["dialogue_mismatch"] == 0
    dev_stats = _delta_stats(inputs[("dev", "T2")], gold[("dev", "T2")])
    fit_stats = _delta_stats(fit_t2, gold[("dev", "T2")])
    six_field_diagnostic = _six_field_diagnostic(vendor)
    reverse_mismatch = not (
        reverse["same_source_ids"]
        and reverse["dialogue_mismatch"] == 0
        and reverse["memory_mismatch"] == 0
        and _hist_match(dev_stats["n_hist"], EXPECTED["dev_n"])
        and _hist_match(fit_stats["n_hist"], EXPECTED["fit_n"])
        and dev_stats["added"] == EXPECTED["dev_add"]
        and dev_stats["retired"] == EXPECTED["dev_retire"]
        and dev_stats["add_only"] == EXPECTED["dev_add_only"]
        and dev_stats["mixed"] == EXPECTED["dev_mixed"]
        and dev_stats["noop"] == EXPECTED["dev_noop"]
    )

    replay_failures = []
    label_null = []
    for data_split, task in (("dev", "T1"), ("dev", "T2"), ("examples", "T1"), ("examples", "T2")):
        for row in inputs[(data_split, task)]:
            items = gold[(data_split, task)][row["uid"]]["items"]
            old = row["old_items"] if task == "T2" else []
            if not replay_ok(old, items, "value_label_time_scope"):
                replay_failures.append(row["uid"])
            v1_old = [[item[0]] for item in old]
            v1_gold = [[item[0]] for item in items]
            if not replay_ok(v1_old, v1_gold, "value_only"):
                replay_failures.append(row["uid"] + ":v1")
            for flag, item in zip(gold[(data_split, task)][row["uid"]]["flags"], items):
                if flag.get("label_null_review"):
                    label_null.append({"uid": row["uid"], "item": item})

    legacy = Counter()
    legacy_fit = Counter()
    new_item_rows = []
    for row in inputs[("dev", "T2")]:
        gold_row = gold[("dev", "T2")][row["uid"]]
        plan, new = plan_and_new(row["old_items"], gold_row["items"], "value_label_time_scope")
        # map sorted new items back to raw items by original encounter is unnecessary:
        # legacy check is on differential new items. Use raw gold items whose canon is in new.
        new_keys = Counter(canon_v3(item) for item in new)
        raw_new = []
        consumed = Counter()
        raw_by_canon = {}
        for raw, item in zip(gold_row["raw_items"], gold_row["items"]):
            raw_by_canon.setdefault(canon_v3(item), []).append(raw)
        # differential new items are gold items not matched to old; recover by replaying FIFO on raw order
        from collections import defaultdict, deque

        free = defaultdict(deque)
        for index, item in enumerate(row["old_items"]):
            free[canon_v3(item)].append(index)
        for raw, item in zip(gold_row["raw_items"], gold_row["items"]):
            key = canon_v3(item)
            if free[key]:
                free[key].popleft()
            else:
                raw_new.append(raw)
        for raw in raw_new:
            label = legacy_fragment_check([raw], row["new_dialogue"], row["old_dialogue"])
            legacy[label] += 1
            if row["placement"] == "fit":
                legacy_fit[label] += 1
            new_item_rows.append(label)

    legacy_report = {
        "n_all": legacy["n_all"],
        "union_only": legacy["union_only"],
        "still_missing": legacy["still_missing"],
        "no_fragment": legacy["no_fragment"],
        "fit": dict(legacy_fit),
        "expected": EXPECTED["legacy"],
        "matches_expected": (
            legacy["n_all"] == 666
            and legacy["union_only"] == 31
            and legacy["still_missing"] == 17
            and legacy["no_fragment"] == 212
        ),
    }

    tokenizers, missing_tok = _load_tokenizers(config)
    public_tok = None
    if "qwen" in tokenizers:
        public_tok = tokenizers["qwen"]
    views = []
    evidence_rows = []
    fit_fail = {"T1": 0, "T2": 0}
    fit_total = {"T1": 0, "T2": 0}
    i_counts = Counter()

    audit_sources = []
    for task in ("T1", "T2"):
        for row in inputs[("dev", task)]:
            if row["placement"] in {"fit", "inner_dev"}:
                audit_sources.append(row)

    for row_index, row in enumerate(audit_sources):
        if row_index % 10 == 0:
            print(f"audit views {row_index}/{len(audit_sources)} {row['task']} {row['benchmark_id']}", flush=True)
        built = [build_d(row)] if row["task"] == "T1" else [build_n(row), build_h(row)]
        if row["task"] == "T2" and public_tok is not None:
            view_c, view_r = build_cr(row, public_tok, config.get("max_history_extra", 1024))
            built.extend([view_c, view_r])
        if public_tok is not None:
            built.append(build_b2(row, public_tok, config.get("short_cap", 2048)))
        gold_row = gold[("dev", row["task"])][row["uid"]]
        old = row["old_items"] if row["task"] == "T2" else []
        plan, new = plan_and_new(old, gold_row["items"], "value_label_time_scope")
        for view in built:
            record = {
                "uid": row["uid"],
                "group_key": row["group_key"],
                "placement": row["placement"],
                "task": row["task"],
                "kind": view["kind"],
                "visible_hash": view["visible_hash"],
                "complete": view["complete"],
                "n": plan["n"],
            }
            if len(tokenizers) == 2:
                cap = 2048 if view["kind"] == "B2" else config.get("context_cap", 8192)
                measured = measure_view(view, tokenizers, cap)
                record["I"] = measured["I"]
                record["lengths"] = measured["models"]
                i_counts[(row["placement"], row["task"], view["kind"], measured["I"])] += 1
            else:
                record["I"] = None
            if row["placement"] == "fit" and view["kind"] in {"D", "N", "H"} and len(tokenizers) == 2:
                reps = [
                    target_representable(tok, row["task"], old, gold_row["items"], plan, new, "value_label_time_scope")
                    for tok in tokenizers.values()
                ]
                record["F"] = int(all(item["F"] == 1 for item in reps))
                record["F_detail"] = reps
            views.append(record)
            if view["kind"] in {"D", "N", "H"}:
                raw_items = gold_row["raw_items"]
                source_turns = row["dialogue"] or (row["old_dialogue"] + row["new_dialogue"])
                for raw in raw_items:
                    located = locate_item(raw, view)
                    located = mark_omitted(located, source_turns, view)
                    evidence_rows.append(
                        {
                            "uid": row["uid"],
                            "kind": view["kind"],
                            "L": located["L"],
                            "n_fragments": len(located["fragments"]),
                        }
                    )

    # F is a property of the target, counted once per fit task row, not per view.
    if len(tokenizers) == 2:
        for task, rows in (("T1", fit_t1), ("T2", fit_t2)):
            for row in rows:
                gold_row = gold[("dev", task)][row["uid"]]
                old = row["old_items"] if task == "T2" else []
                plan, new = plan_and_new(old, gold_row["items"], "value_label_time_scope")
                reps = [
                    target_representable(tok, task, old, gold_row["items"], plan, new, "value_label_time_scope")
                    for tok in tokenizers.values()
                ]
                fit_total[task] += 1
                if not all(item["F"] == 1 for item in reps):
                    fit_fail[task] += 1
    fit_unrepresentable = {
        task: (None if fit_total[task] == 0 else fit_fail[task] / fit_total[task]) for task in ("T1", "T2")
    }

    panel_groups = sorted(
        {row["group_id"] for row in lock_rows if row["placement"] == "validation"},
        key=lambda key: hashlib.sha256(("v3-panel|" + key).encode("utf-8")).hexdigest(),
    )[: int(config.get("validation_panel_groups", 128))]

    views_path = run_dir / "E0" / "views.jsonl"
    with views_path.open("w", encoding="utf-8") as handle:
        for record in views:
            handle.write(dumps(record) + "\n")
    evidence_path = run_dir / "E0" / "evidence_L.jsonl"
    with evidence_path.open("w", encoding="utf-8") as handle:
        for record in evidence_rows:
            handle.write(dumps(record) + "\n")

    audit = {
        "protocol": "gmem-3.0",
        "split": split,
        "split_lock_sha256": _sha_bytes(lock_path),
        "split_ok": split_ok and leak_ok,
        "counts": {f"{a}|{b}|{c}": n for (a, b, c), n in sorted(counts.items())},
        "leak": leak,
        "reverse": reverse,
        "fit_pair": {k: fit_pair[k] for k in ("n_ids", "dialogue_mismatch", "memory_mismatch")},
        "dev_stats": dev_stats,
        "fit_stats": fit_stats,
        "reverse_mismatch": reverse_mismatch,
        "reverse_note": (
            "Listed reverse-check counts match the historical six-field key. "
            "The v3 three-field key is the research key; a difference is reported and the listed expectations are not rewritten."
        ),
        "six_field_diagnostic": six_field_diagnostic,
        "replay_failures": replay_failures,
        "schema_drift": schema_drift,
        "label_null_review": label_null,
        "legacy_dev_fragment_check": legacy_report,
        "prompt_hashes": prompt_hashes(),
        "tokenizer_missing": missing_tok,
        "I_status": "DONE" if len(tokenizers) == 2 else "BLOCKED",
        "I_counts": {f"{a}|{b}|{c}|{d}": n for (a, b, c, d), n in sorted(i_counts.items())},
        "fit_unrepresentable": fit_unrepresentable,
        "fit_unrepresentable_counts": {"fail": fit_fail, "total": fit_total},
        "review_status": {"status": "PENDING", "reason": "human review has not been imported"},
        "certified": {"T2_N": 0, "T2_N_multi": 0, "D": 0, "NH_pair": 0, "inner_T2_N_multi": 0},
        "validation_panel_groups": panel_groups,
        "validation_reference_opened": False,
        "old_g0_source": "runs/pilot42_e0fix G0=HOLD is a source record only",
        "denominators": {"dev_t2": 454, "fit_t1": 385, "fit_t2": 385, "inner_dev": 69},
        "input_sha256": {
            "split_lock": _sha_bytes(lock_path),
            "dev_t1_input": file_sha256(vendor / "alps-v4/benchmark_data/dev/task1/model_input.jsonl"),
            "dev_t2_input": file_sha256(vendor / "alps-v4/benchmark_data/dev/task2/model_input.jsonl"),
        },
        "n_views": len(views),
        "n_evidence_rows": len(evidence_rows),
    }
    write_json(run_dir / "E0" / "audit.json", audit)
    write_json(run_dir / "locks" / "validation_panel.json", {"groups": panel_groups, "rule": "sha256(v3-panel|group_key)", "reference_opened": False})
    write_json(
        run_dir / "source" / "resolved_note.json",
        {"protocol": "gmem-3.0", "split_lock": str(lock_path), "prompt_hashes": audit["prompt_hashes"]},
    )
    return audit
