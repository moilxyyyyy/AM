"""Canvases shared by freeze checks, training and probes."""

from __future__ import annotations

from gmem.ab.panel import digest
from gmem.ab_b13.util import require
from gmem.experiment.h_explore_canvas import build_example
from gmem.models.length_guard import view_payload
from gmem.models.prompt_v3 import chat_ids, encode_text, plan_json, special_token_strings
from gmem.models.views_v3 import build_h
from gmem.state.wire import dumps, escape_model_json


def special_ids(tokenizer, role: str) -> tuple[int, int | None]:
    eos = tokenizer.eos_token_id
    require(isinstance(eos, int), "HOLD_ENV", f"{role} eos id")
    if role != "illada":
        return eos, None
    mask = tokenizer.convert_tokens_to_ids("<[MASK]>")
    require(mask == 5 and "<[MASK]>" in tokenizer.decode([5]) and mask != eos, "HOLD_ENV", "iLLaDA mask id")
    return eos, 5


def fill_prefix(tokenizer, source: dict, plan: dict) -> list[int]:
    """chat_ids(T2, FILL) + "PLAN\\n" + plan, exactly as the historical inference code."""
    view = build_h(source)
    ids = chat_ids(tokenizer, "T2", "FILL", view_payload(view, special_token_strings(tokenizer)))
    return ids + encode_text(tokenizer, "PLAN\n") + encode_text(tokenizer, plan_json(plan))


def slot_header(tokenizer, index: int) -> list[int]:
    return encode_text(tokenizer, f"\nSLOT {index}\n")


def teacher_forced_ar(tokenizer, source: dict, row: dict, eos_id: int) -> list[int]:
    """Independent reconstruction of the AR training canvas (not via build_example)."""
    specials = special_token_strings(tokenizer)
    payload = view_payload(build_h(source), specials)
    ids = chat_ids(tokenizer, "T2", row["mode"], payload)

    def content(obj):
        return encode_text(tokenizer, escape_model_json(dumps(obj), specials))

    if row["mode"] in ("FULL", "PLAN"):
        return ids + content(row["target"]) + [eos_id]
    ids = ids + encode_text(tokenizer, "PLAN\n") + encode_text(tokenizer, plan_json(row["plan"]))
    for index, item in enumerate(row["target"]):
        ids += slot_header(tokenizer, index) + content(item) + [eos_id]
    return ids


def example_for(tokenizer, source: dict, row: dict, role: str) -> dict:
    eos, mask = special_ids(tokenizer, role)
    example = build_example(tokenizer, source, row, role, eos, mask)
    require(example["token_count"] <= 8192, "HOLD_DATA", "canvas overflow")
    return example


def probe_uids(rows: list[dict], orders: list[list[int]]) -> list[str]:
    """§8.2 item 3: three fit double-slot FILL sources outside the first 64 exposures' groups."""
    import hashlib

    used = {rows[i]["group_key"] for i in orders[0][:64]}
    candidates = [r["uid"] for r in rows if r["mode"] == "FILL" and r["plan"]["n"] == 2 and r["group_key"] not in used]
    return sorted(candidates, key=lambda u: (hashlib.sha256(f"ab-probe|{u}".encode()).digest(), u))[:3]


def probe_inputs(example: dict, mask_id: int) -> dict:
    """Full mask, and every other participating position masked (starting at index 0)."""
    positions = sorted(p for hole in example["holes"] for p in hole)
    out = {}
    for name, masked in (("full", set(positions)), ("partial", set(positions[0::2]))):
        ids = list(example["ids"])
        for p in positions:
            ids[p] = mask_id if p in masked else example["truth"][p]
        out[name] = {"ids": ids, "masked": sorted(masked), "input_sha256": digest(ids), "labels_sha256": digest([example["truth"][p] for p in sorted(masked)])}
    return out


def pick_three(values: list[int]) -> list[int]:
    if not values:
        return []
    return sorted({values[0], values[len(values) // 2], values[-1]})
