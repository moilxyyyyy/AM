"""Real fit-sample E1 checks. Raw traces stay in the private root."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from gmem.datasets.alps_v3 import load_inputs, load_split_lock
from gmem.models.length_guard import view_payload
from gmem.models.prompt_v3 import chat_ids, encode_text, plan_json, render_payload, special_token_strings
from gmem.models.views_v3 import build_d, build_n
from gmem.state.wire import dumps


def probe_order(group_key: str) -> str:
    return hashlib.sha256(("probe-fit|" + group_key).encode("utf-8")).hexdigest()


def select_fit_groups(config: dict, n: int = 8) -> list[dict]:
    package = Path(config["paths"]["package_root"])
    vendor = Path(config["paths"]["vendor"])
    lock_rows = load_split_lock(package / config["paths"]["split_lock"])
    rows = []
    for task in ("T1", "T2"):
        rows.extend(row for row in load_inputs(vendor, "dev", task, lock_rows) if row["placement"] == "fit")
    by_group = {}
    for row in rows:
        by_group.setdefault(row["group_key"], row)
    ordered = sorted(by_group.values(), key=lambda row: probe_order(row["group_key"]))
    # Cover short, medium, and long requests by keeping the hash order but
    # reporting measured lengths later. Selection itself does not look at labels.
    return ordered[:n]


def request_ids(tokenizer, source: dict) -> dict:
    view = build_d(source) if source["task"] == "T1" else build_n(source)
    payload = render_payload(
        view["O"],
        [[turn["role"], turn["text"]] for turn in view["H"]],
        [[turn["role"], turn["text"]] for turn in view["N"]],
        [[turn["role"], turn["text"]] for turn in view["D"]],
        special_token_strings(tokenizer),
    )
    ids = chat_ids(tokenizer, source["task"], "FILL", payload)
    plan = plan_json({"drop": [], "n": 2})
    prefix = encode_text(tokenizer, "PLAN\n") + encode_text(tokenizer, plan)
    return {
        "chat_ids": ids,
        "plan_ids": prefix,
        "token_count": len(ids) + len(prefix),
        "input_sha256": hashlib.sha256(dumps(ids + prefix).encode("utf-8")).hexdigest(),
        "view": view["kind"],
    }


def nearest_length_rows(measured: list[dict], targets=(1024, 2048, 4096, 8192)) -> list[dict]:
    chosen = []
    used = set()
    for target in targets:
        candidates = [row for row in measured if row["input_sha256"] not in used]
        if not candidates:
            break
        best = min(candidates, key=lambda row: (abs(row["token_count"] - target), row["token_count"]))
        used.add(best["input_sha256"])
        chosen.append({"target": target, "token_count": best["token_count"], "input_sha256": best["input_sha256"], "filled_with_eos_or_pad": False})
    longest = max(measured, key=lambda row: row["token_count"]) if measured else None
    return {"chosen": chosen, "longest": None if longest is None else {"token_count": longest["token_count"], "input_sha256": longest["input_sha256"]}}
