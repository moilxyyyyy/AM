"""Multi-slot DINGO decoding for H-FILL. Does not modify EXP2 code or artifacts."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent
DINGO_SRC = ROOT / "vendor" / "DINGO" / "src"
if str(DINGO_SRC) not in sys.path:
    sys.path.insert(0, str(DINGO_SRC))

from dfa import DFAMatrixStore
from models.constrained_decode import decode_block, reset_decode_validation, validate_decode_block

from gmem.experiment.h_explore_eval import WIDTH
from gmem.experiment.h_explore_eval_generate import _choose, parse_item
from gmem.models.length_guard import view_payload
from gmem.models.prompt_v3 import chat_ids, encode_text, plan_json, special_token_strings
from gmem.models.sampler_v3 import schedule
from gmem.models.views_v3 import build_h

BANNER = "EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — INNER_DEV_H — NOT_FOR_FORMAL_CLAIMS"


def load_schema_regex() -> dict:
    return json.loads((ROOT / "schema_regex.json").read_text(encoding="utf-8"))


def build_slot_store(tokenizer, schema: str) -> DFAMatrixStore:
    regex = load_schema_regex()[schema]
    return DFAMatrixStore(f"hfill_{schema}").build(regex, 0, tokenizer)


def fill_ids(backend, source, plan: dict) -> tuple[list[int], list[list[int]]]:
    view = build_h(source)
    payload = view_payload(view, special_token_strings(backend.tokenizer))
    ids = chat_ids(backend.tokenizer, "T2", "FILL", payload)
    ids = ids + encode_text(backend.tokenizer, "PLAN\n") + encode_text(backend.tokenizer, plan_json(plan))
    slots = []
    for index in range(int(plan["n"])):
        ids.extend(encode_text(backend.tokenizer, f"\nSLOT {index}\n"))
        start = len(ids)
        ids.extend([backend.mask_id] * WIDTH["FILL"])
        slots.append(list(range(start, start + WIDTH["FILL"])))
    return ids, slots


def _slot_record(backend, token_ids: list[int]) -> dict:
    content = []
    eos = False
    residual_mask = 0
    for token in token_ids:
        if token == backend.mask_id:
            residual_mask += 1
            continue
        if token == backend.eos_id:
            eos = True
            break
        content.append(token)
    text = backend.tokenizer.decode(content, skip_special_tokens=True)
    return {
        "token_ids": token_ids,
        "content_ids": content,
        "text": text,
        "eos": eos,
        "residual_mask": residual_mask,
        "json": _safe_json(text),
    }


def _safe_json(text: str):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def generate_dingo_fill(backend, source, plan: dict, steps: int, mode: str, store: DFAMatrixStore, schema: str) -> dict:
    started = time.perf_counter()
    n_slots = int(plan["n"])
    if n_slots <= 0:
        return {
            "token_ids": [],
            "slots": [],
            "text": "",
            "eos": True,
            "forwards": 0,
            "seconds": 0.0,
            "dfa_states": [],
            "noop": True,
            "error_code": None,
        }
    ids, slots = fill_ids(backend, source, plan)
    prefix = ids[:]
    if len(ids) > 8192:
        return {"error_code": "input_overflow", "token_ids": [], "slots": [], "forwards": 0, "seconds": 0.0}
    reset_decode_validation(store)
    x = ids[:]
    forwards = 0
    dfa_states = [None] * n_slots
    peak_alloc = 0
    peak_reserved = 0
    try:
        banned = set(backend.tokenizer.all_special_ids or [])
        banned.add(backend.mask_id)
        for active, rounds in schedule(n_slots, WIDTH["FILL"], steps, mode):
            for left in range(rounds, 0, -1):
                free = [i for j in active for i in slots[j] if x[i] == backend.mask_id]
                if not free:
                    break
                tensor = torch.tensor(x, dtype=torch.long, device=backend.device)
                logits = backend.aligned_logits(tensor)
                forwards += 1
                if torch.cuda.is_available():
                    peak_alloc = max(peak_alloc, int(torch.cuda.max_memory_allocated(backend.device) / 1024 / 1024))
                    peak_reserved = max(peak_reserved, int(torch.cuda.max_memory_reserved(backend.device) / 1024 / 1024))
                # Keep the original H-FILL MASK reveal schedule, then project each
                # active slot onto its DFA. DINGO cannot fill a still-masked position.
                ranked = [(*_choose(logits[i], banned, backend.eos_id), i) for i in free]
                ranked.sort(key=lambda a: (a[0], a[2]))
                k = (len(free) + left - 1) // left
                for _entropy, token, i in ranked[:k]:
                    if x[i] != backend.mask_id or token == backend.mask_id:
                        raise ValueError("illegal commit")
                    x[i] = token
                tensor = torch.tensor(x, dtype=torch.long, device=backend.device)
                logits = backend.aligned_logits(tensor)
                forwards += 1
                for slot_index in active:
                    positions = slots[slot_index]
                    slot_logits = logits[positions]
                    masked = torch.tensor([x[i] == backend.mask_id for i in positions], device=backend.device)
                    path, end_state = decode_block(
                        store,
                        slot_logits,
                        masked,
                        store.initial_state,
                        remaining_tokens=0,
                        require_complete=True,
                        greedy=False,
                        defer_validation=True,
                    )
                    for offset, pos in enumerate(positions):
                        x[pos] = int(path[offset].item())
                    dfa_states[slot_index] = int(end_state)
            validate_decode_block(store, backend.device)
    except ValueError as exc:
        slot_rows = []
        for positions in slots:
            slot_rows.append(_slot_record(backend, [x[i] for i in positions]))
        return {
            "error_code": "constraint_unsat",
            "reason": str(exc),
            "token_ids": [[x[i] for i in positions] for positions in slots],
            "slots": slot_rows,
            "text": json.dumps([row["text"] for row in slot_rows], ensure_ascii=False),
            "forwards": forwards,
            "seconds": time.perf_counter() - started,
            "dfa_states": dfa_states,
            "prefix_unchanged": x[: len(prefix) - sum(len(s) for s in slots)] == prefix[: len(prefix) - sum(len(s) for s in slots)],
            "peak_allocated_mb": peak_alloc,
            "peak_reserved_mb": peak_reserved,
        }

    slot_rows = []
    items = []
    err = None
    for positions in slots:
        row = _slot_record(backend, [x[i] for i in positions])
        parsed, item_err = parse_item(row["json"], schema)
        row["parsed"] = parsed
        row["parse_error"] = item_err
        if item_err and err is None:
            err = item_err
        if parsed is not None:
            items.append(parsed)
        slot_rows.append(row)
    # Confirm tokens outside slots were not modified.
    slot_pos = {i for slot in slots for i in slot}
    prefix_unchanged = all(x[i] == ids[i] for i in range(len(ids)) if i not in slot_pos)
    residual = sum(row["residual_mask"] for row in slot_rows)
    if residual and err is None:
        err = "residual_mask"
    return {
        "token_ids": [row["token_ids"] for row in slot_rows],
        "slots": slot_rows,
        "parsed": items if err is None else None,
        "text": json.dumps([row["text"] for row in slot_rows], ensure_ascii=False),
        "eos": all(row["eos"] for row in slot_rows),
        "residual_mask": residual,
        "forwards": forwards,
        "seconds": time.perf_counter() - started,
        "dfa_states": dfa_states,
        "prefix_unchanged": prefix_unchanged,
        "peak_allocated_mb": peak_alloc,
        "peak_reserved_mb": peak_reserved,
        "error_code": err,
        "noop": False,
    }
