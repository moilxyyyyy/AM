"""Real fit-sample E1 checks. Raw traces stay in the private root."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from gmem.datasets.alps_v3 import load_gold, load_inputs, load_split_lock
from gmem.models.length_guard import view_payload
from gmem.models.prompt_v3 import chat_ids, encode_text, plan_json, render_payload, special_token_strings
from gmem.models.views_v3 import build_d, build_h, build_n
from gmem.state.schema_v3 import plan_and_new
from gmem.state.wire import dumps

W = 96
SLOT_COUNTS = (1, 2, 3, 6)


def probe_order(group_key: str) -> str:
    return hashlib.sha256(("probe-fit|" + group_key).encode("utf-8")).hexdigest()


def group_hash(group_key: str) -> str:
    return hashlib.sha256(("probe-group|" + group_key).encode("utf-8")).hexdigest()


def load_fit_sources(config: dict) -> tuple[list[dict], dict]:
    package = Path(config["paths"]["package_root"])
    vendor = Path(config["paths"]["vendor"])
    lock_rows = load_split_lock(package / config["paths"]["split_lock"])
    sources = []
    gold = {}
    for task in ("T1", "T2"):
        rows = load_inputs(vendor, "dev", task, lock_rows)
        loaded = load_gold(vendor, "dev", task, rows)
        for row in rows:
            if row["placement"] != "fit":
                continue
            sources.append(row)
            gold[row["uid"]] = loaded[row["uid"]]
    return sources, gold


def main_view(source: dict) -> dict:
    return build_d(source) if source["task"] == "T1" else build_n(source)


def fixed_plan(source: dict, gold_row: dict) -> dict:
    old = source["old_items"] if source["task"] == "T2" else []
    plan, _new = plan_and_new(old, gold_row["items"], "value_label_time_scope")
    return {"drop": list(plan["drop"]), "n": int(plan["n"])}


def fill_request_ids(tokenizer, source: dict, plan: dict, n_slots: int, mask_id: int | None) -> dict:
    view = main_view(source)
    payload = view_payload(view, special_token_strings(tokenizer))
    ids = chat_ids(tokenizer, source["task"], "FILL", payload)
    prefix = list(ids)
    ids = ids + encode_text(tokenizer, "PLAN\n") + encode_text(tokenizer, plan_json(plan))
    slots = []
    headers = []
    for index in range(n_slots):
        header = encode_text(tokenizer, f"\nSLOT {index}\n")
        headers.append(header)
        ids.extend(header)
        start = len(ids)
        fill = [mask_id] * W if mask_id is not None else []
        ids.extend(fill)
        if mask_id is not None:
            slots.append(list(range(start, start + W)))
    return {
        "ids": ids,
        "prompt_ids": prefix,
        "slots": slots,
        "headers": headers,
        "token_count": len(ids),
        "input_sha256": hashlib.sha256(dumps(ids).encode("utf-8")).hexdigest(),
        "view": view["kind"],
        "filled_with_eos_or_pad": False,
    }


def training_canvas_ids(tokenizer, source: dict, plan: dict, n_slots: int, mask_id: int | None, placeholder_id: int) -> dict:
    """FILL canvas with real slot headers and W=96. AR uses a non-special placeholder, not EOS/PAD."""
    built = fill_request_ids(tokenizer, source, plan, n_slots, mask_id)
    if mask_id is not None:
        return built
    ids = list(built["ids"])
    slots = []
    for index in range(n_slots):
        header = encode_text(tokenizer, f"\nSLOT {index}\n")
        ids.extend(header)
        start = len(ids)
        ids.extend([placeholder_id] * W)
        slots.append(list(range(start, start + W)))
    return {
        "ids": ids,
        "prompt_ids": built["prompt_ids"],
        "slots": slots,
        "headers": built["headers"],
        "token_count": len(ids),
        "input_sha256": hashlib.sha256(dumps(ids).encode("utf-8")).hexdigest(),
        "view": built["view"],
        "filled_with_eos_or_pad": False,
    }


def measure_fit_requests(tokenizer, sources: list[dict], gold: dict, mask_id: int | None) -> list[dict]:
    measured = []
    for source in sources:
        plan = fixed_plan(source, gold[source["uid"]])
        n_slots = min(6, max(1, plan["n"]))
        built = fill_request_ids(tokenizer, source, plan, n_slots, mask_id)
        h_count = None
        if source["task"] == "T2":
            view = build_h(source)
            payload = view_payload(view, special_token_strings(tokenizer))
            h_ids = chat_ids(tokenizer, source["task"], "FILL", payload)
            h_count = len(h_ids)
        measured.append(
            {
                "uid": source["uid"],
                "group_key": source["group_key"],
                "task": source["task"],
                "plan_n": plan["n"],
                "token_count": built["token_count"],
                "h_prompt_tokens": h_count,
                "input_sha256": built["input_sha256"],
                "view": built["view"],
            }
        )
    return measured


def select_fit_groups(measured: list[dict], n: int = 8) -> list[dict]:
    by_group = {}
    for row in measured:
        current = by_group.get(row["group_key"])
        if current is None or row["token_count"] > current["token_count"]:
            by_group[row["group_key"]] = row
    ordered = sorted(by_group.values(), key=lambda row: probe_order(row["group_key"]))
    if len(ordered) < n:
        raise RuntimeError("fit split does not contain enough source groups")
    lengths = sorted(row["token_count"] for row in ordered)
    low = lengths[len(lengths) // 3]
    high = lengths[(2 * len(lengths)) // 3]
    bands = {"short": [], "medium": [], "long": []}
    for row in ordered:
        if row["token_count"] <= low:
            bands["short"].append(row)
        elif row["token_count"] <= high:
            bands["medium"].append(row)
        else:
            bands["long"].append(row)
    chosen = []
    seen = set()
    for band in ("short", "medium", "long"):
        for row in bands[band]:
            if row["group_key"] not in seen:
                chosen.append(row)
                seen.add(row["group_key"])
                break
    for row in ordered:
        if len(chosen) >= n:
            break
        if row["group_key"] not in seen:
            chosen.append(row)
            seen.add(row["group_key"])
    return chosen[:n]


def nearest_length_rows(measured: list[dict], targets=(1024, 2048, 4096, 8192)) -> dict:
    chosen = []
    used = set()
    for target in targets:
        candidates = [row for row in measured if row["input_sha256"] not in used]
        if not candidates:
            break
        best = min(candidates, key=lambda row: (abs(row["token_count"] - target), row["token_count"]))
        used.add(best["input_sha256"])
        chosen.append(
            {
                "target": target,
                "token_count": best["token_count"],
                "input_sha256": best["input_sha256"],
                "uid": best["uid"],
                "group_key": best["group_key"],
                "filled_with_eos_or_pad": False,
            }
        )
    longest = max(measured, key=lambda row: row["token_count"]) if measured else None
    return {
        "chosen": chosen,
        "longest": None
        if longest is None
        else {"token_count": longest["token_count"], "input_sha256": longest["input_sha256"], "uid": longest["uid"]},
    }


def evidence_position_bin(source: dict) -> str:
    turns = source["dialogue"] or (source["old_dialogue"] + source["new_dialogue"])
    nonempty = [i for i, turn in enumerate(turns) if (turn.get("text") or "").strip()]
    if not nonempty:
        return "empty"
    # Use the longest visible turn as the technical evidence locus.
    index = max(nonempty, key=lambda i: len(turns[i].get("text") or ""))
    frac = index / max(1, len(turns) - 1) if len(turns) > 1 else 0.0
    if frac <= 0.33:
        return "head"
    if frac <= 0.66:
        return "middle"
    return "tail"


def select_position_rows(sources: list[dict], allowed_uids: set[str] | None = None) -> dict:
    chosen = {}
    for source in sources:
        if allowed_uids is not None and source["uid"] not in allowed_uids:
            continue
        label = evidence_position_bin(source)
        if label in {"head", "middle", "tail"} and label not in chosen:
            chosen[label] = source
        if len(chosen) == 3:
            break
    return chosen
