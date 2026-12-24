"""Non-privileged and privileged generation for H exploratory EXP2."""

from __future__ import annotations

import json
import time
from pathlib import Path

import torch

from gmem.experiment.h_explore_eval import WIDTH
from gmem.models.length_guard import view_payload
from gmem.models.prompt_v3 import chat_ids, encode_text, plan_json, special_token_strings
from gmem.models.sampler_v3 import run_infill
from gmem.models.views_v3 import build_h
from gmem.state.wire import dumps


def _payload(source, tokenizer):
    view = build_h(source)
    return view_payload(view, special_token_strings(tokenizer))


def _choose(row: torch.Tensor, banned: set[int], eos_id: int):
    scores = row.detach().float().clone()
    for token in banned:
        if token != eos_id and 0 <= token < scores.numel():
            scores[token] = float("-inf")
    log_probs = torch.log_softmax(scores, dim=-1)
    probs = log_probs.exp()
    finite = torch.isfinite(log_probs)
    entropy = float(-(probs[finite] * log_probs[finite]).sum().item())
    best = int(torch.argmax(scores).item())
    return entropy, best


def generate_ar(backend, prompt_ids: list[int], max_new: int) -> dict:
    ids = list(prompt_ids)
    started = time.perf_counter()
    eos_hit = False
    forwards = 0
    banned = set(backend.tokenizer.all_special_ids or [])
    for _ in range(max_new):
        tensor = torch.tensor(ids, dtype=torch.long, device=backend.device)
        logits = backend.raw_logits(tensor)
        forwards += 1
        _entropy, token = _choose(logits[-1], banned, backend.eos_id)
        ids.append(token)
        if token == backend.eos_id:
            eos_hit = True
            break
    new_ids = ids[len(prompt_ids) :]
    text = backend.tokenizer.decode([t for t in new_ids if t != backend.eos_id], skip_special_tokens=True)
    return {
        "token_ids": new_ids,
        "text": text,
        "eos": eos_hit,
        "forwards": forwards,
        "seconds": time.perf_counter() - started,
        "no_eos": not eos_hit,
    }


def _dlm_fill_ids(backend, source, plan: dict, n_slots: int) -> tuple[list[int], list[list[int]]]:
    payload = _payload(source, backend.tokenizer)
    ids = chat_ids(backend.tokenizer, "T2", "FILL", payload)
    ids = ids + encode_text(backend.tokenizer, "PLAN\n") + encode_text(backend.tokenizer, plan_json(plan))
    slots = []
    for index in range(n_slots):
        ids.extend(encode_text(backend.tokenizer, f"\nSLOT {index}\n"))
        start = len(ids)
        ids.extend([backend.mask_id] * WIDTH["FILL"])
        slots.append(list(range(start, start + WIDTH["FILL"])))
    return ids, slots


def generate_dlm_span(backend, prompt_ids: list[int], width: int, steps: int) -> dict:
    ids = list(prompt_ids) + [backend.mask_id] * width
    slots = [list(range(len(prompt_ids), len(prompt_ids) + width))]
    return _run_dlm(backend, ids, slots, steps, "joint")


def generate_dlm_fill(backend, source, plan: dict, steps: int, mode: str) -> dict:
    n_slots = int(plan["n"])
    if n_slots <= 0:
        return {"token_ids": [], "text": "", "slots": [], "eos": True, "forwards": 0, "seconds": 0.0, "no_eos": False}
    ids, slots = _dlm_fill_ids(backend, source, plan, n_slots)
    if len(ids) > 8192:
        return {"error_code": "input_overflow", "token_ids": [], "text": "", "slots": [], "forwards": 0, "seconds": 0.0}
    return _run_dlm(backend, ids, slots, steps, mode)


def _run_dlm(backend, ids, slots, steps, mode) -> dict:
    started = time.perf_counter()
    forwards = {"n": 0}
    banned = set(backend.tokenizer.all_special_ids or [])
    if backend.mask_id is not None:
        banned.add(backend.mask_id)

    def aligned(current):
        forwards["n"] += 1
        tensor = torch.tensor(current, dtype=torch.long, device=backend.device)
        return backend.aligned_logits(tensor)

    def choose(row):
        return _choose(row, banned, backend.eos_id)

    try:
        out, trace = run_infill(ids, slots, backend.mask_id, steps, mode, aligned, choose)
    except ValueError as exc:
        return {
            "error_code": "decode_failed",
            "reason": str(exc),
            "token_ids": [],
            "text": "",
            "slots": [],
            "forwards": forwards["n"],
            "seconds": time.perf_counter() - started,
        }
    slot_text = []
    slot_ids = []
    for slot in slots:
        piece = [out[i] for i in slot]
        slot_ids.append(piece)
        content = []
        eos = False
        for token in piece:
            if token == backend.eos_id:
                eos = True
                break
            content.append(token)
        slot_text.append(
            {
                "text": backend.tokenizer.decode(content, skip_special_tokens=True),
                "eos": eos,
                "token_ids": piece,
            }
        )
    return {
        "token_ids": slot_ids,
        "slots": slot_text,
        "text": slot_text[0]["text"] if len(slot_text) == 1 else dumps([item["text"] for item in slot_text]),
        "eos": all(item["eos"] for item in slot_text) if slot_text else True,
        "no_eos": any(not item["eos"] for item in slot_text),
        "forwards": forwards["n"],
        "seconds": time.perf_counter() - started,
        "trace_steps": len(trace),
    }


def parse_json_text(text: str):
    try:
        return json.loads(text), None
    except json.JSONDecodeError as exc:
        return None, f"json_invalid:{exc.msg}"


def parse_plan(text: str):
    obj, err = parse_json_text(text)
    if err:
        return None, err
    if not isinstance(obj, dict) or set(obj) != {"drop", "n"}:
        return None, "plan_schema"
    if not isinstance(obj["drop"], list) or not isinstance(obj["n"], int):
        return None, "plan_type"
    if obj["n"] < 0 or obj["n"] > 6:
        return None, "plan_n_range"
    if any((not isinstance(i, int)) or i < 0 for i in obj["drop"]):
        return None, "plan_drop"
    if obj["drop"] != sorted(set(obj["drop"])):
        return None, "plan_drop_order"
    return {"drop": list(obj["drop"]), "n": int(obj["n"])}, None


def parse_items(text: str, schema: str):
    obj, err = parse_json_text(text)
    if err:
        return None, err
    if not isinstance(obj, list):
        return None, "full_not_list"
    items = []
    for item in obj:
        parsed, item_err = parse_item(item, schema)
        if item_err:
            return None, item_err
        items.append(parsed)
    return items, None


def parse_item(item, schema: str):
    if schema == "value_only":
        if isinstance(item, list) and len(item) == 1 and isinstance(item[0], str) and item[0]:
            return [item[0]], None
        return None, "item_schema"
    if isinstance(item, list) and len(item) == 3 and isinstance(item[0], str) and isinstance(item[1], str) and item[0] and item[1]:
        scope = item[2]
        if scope is None or isinstance(scope, str):
            return [item[0], item[1], scope], None
    return None, "item_schema"


def apply_plan(old: list, plan: dict, new_items: list, schema: str) -> tuple[list | None, str | None]:
    if any(i >= len(old) for i in plan["drop"]):
        return None, "plan_drop_oob"
    if len(new_items) != plan["n"]:
        return None, "fill_count_mismatch"
    kept = [item if schema == "value_label_time_scope" else [item[0]] for idx, item in enumerate(old) if idx not in set(plan["drop"])]
    # old items are stored as V3 triples; project when scoring later.
    kept_v3 = [item for idx, item in enumerate(old) if idx not in set(plan["drop"])]
    if schema == "value_only":
        pred = [[item[0]] for item in kept_v3] + new_items
    else:
        pred = kept_v3 + new_items
    return pred, None
