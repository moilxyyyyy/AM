"""Fit-only capacity search on the real chat template and token budgets."""

from __future__ import annotations

import itertools
import json
from collections import Counter

from gmem.datasets.alps import writer_payload
from gmem.models.packing import pack_evidence, render_dialogue, reserved_output
from gmem.models.prompts import MODES
from gmem.state.canonical import canon
from gmem.state.multiset import make_delta

CONTEXT_CAP = 2048
SOURCE_RESERVE = 384
SEARCH = {
    "old_cap": (8, 12, 16),
    "insert_cap": (4, 6, 8),
    "slot_width": (64, 96, 128),
    "plan_width": (48, 80),
    "full_width": (384, 512, 768, 1024),
}
SLACK = 16


def serialize_item(item: dict, compact: bool = False) -> str:
    from gmem.state.canonical import to_learn_array

    values = list(to_learn_array(item))
    if compact:
        while values and values[-1] == "":
            values.pop()
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


def serialize_items(items: list[dict], compact: bool = False) -> str:
    rows = [json.loads(serialize_item(item, compact=compact)) for item in items]
    return json.dumps(rows, ensure_ascii=False, separators=(",", ":"))


def _canvas(config: dict) -> int:
    return max(reserved_output(config, mode) for mode in MODES)


def evidence_budget(tokens, page_text: str, config: dict) -> int:
    remainings = []
    for mode in MODES:
        base = tokens.chat_length(mode, page_text, "")
        remainings.append(CONTEXT_CAP - base - reserved_output(config, mode))
    return min(remainings)


def select_page(old: list[dict], config: dict, tokens, compact: bool) -> tuple[list[dict], int, int]:
    """Contiguous suffix that fits the slot and still leaves 384 evidence tokens."""
    suffix = []
    for item in reversed(old):
        if len(suffix) >= int(config["old_cap"]):
            break
        if tokens.length(serialize_item(item, compact=compact)) + 1 > int(config["slot_width"]):
            break
        suffix.append(item)
    suffix.reverse()
    while suffix:
        page_text = serialize_items(suffix, compact=compact)
        budget = evidence_budget(tokens, page_text, config)
        if budget >= SOURCE_RESERVE:
            return suffix, len(old) - len(suffix), budget
        suffix = suffix[1:]
    return [], len(old), evidence_budget(tokens, "", config)


def page_delta(old: list[dict], gold: list[dict], page_start: int):
    frozen = old[:page_start]
    page = old[page_start:]
    gold_counts = Counter(map(canon, gold))
    for item in frozen:
        key = canon(item)
        if gold_counts[key] <= 0:
            return None, [], False
        gold_counts[key] -= 1
    frozen_left = Counter(map(canon, frozen))
    remaining = []
    for item in gold:
        key = canon(item)
        if frozen_left[key]:
            frozen_left[key] -= 1
        else:
            remaining.append(item)
    delta, new = make_delta(page, remaining, canon)
    return delta, new, True


def assess_row(row: dict, config: dict, tokens, compact: bool = False, exact: bool = False) -> dict:
    old = [] if row["task"] == "T1" else list(row.get("memory") or [])
    gold = list(row.get("target") or [])
    page, page_start, budget = select_page(old, config, tokens, compact)
    reasons = []
    if budget < SOURCE_RESERVE:
        reasons.append("evidence_reserve")
    payload = writer_payload(row)
    rendered_turns = _rendered_turns(row["task"], payload)
    raw_text = "\n".join(turn["raw_text"] for turn in rendered_turns)
    rendered_text = "\n".join(turn["text"] for turn in rendered_turns)
    raw_tokens = tokens.length(raw_text) if raw_text else 0
    rendered_tokens = tokens.length(rendered_text) if rendered_text else 0
    short_evidence = raw_tokens < SOURCE_RESERVE
    pack_budget = budget if budget >= SOURCE_RESERVE else 0
    if pack_budget and rendered_tokens > budget:
        pack_budget = max(budget - SLACK, 0)
    packed = {
        "text": "",
        "parts": {},
        "raw_text": raw_text,
        "raw_tokens": raw_tokens,
        "rendered_tokens": rendered_tokens,
        "source_turn_ids": [turn["turn_id"] for turn in rendered_turns],
    }
    if exact and pack_budget:
        packed = pack_evidence(row["task"], payload, pack_budget, tokens.length)
    page_text = serialize_items(page, compact=compact)
    context = {}
    if exact and budget >= SOURCE_RESERVE:
        for mode in MODES:
            used = tokens.chat_length(mode, page_text, packed["text"]) + reserved_output(config, mode)
            context[mode] = used
            if used > CONTEXT_CAP:
                reasons.append("context_" + mode)
    delta = None
    new: list[dict] = []
    try:
        delta, new, frozen_ok = page_delta(old, gold, page_start)
    except Exception:
        frozen_ok = False
        reasons.append("delta")
    if not frozen_ok:
        reasons.append("frozen_unmatched")
    full_tokens = None
    plan_tokens = None
    if delta is not None:
        if delta["n"] > int(config["insert_cap"]):
            reasons.append("insert_cap")
        for item in new:
            if tokens.length(serialize_item(item, compact=False)) + 1 > int(config["slot_width"]):
                reasons.append("slot_width")
                break
        full_tokens = tokens.length(serialize_items(gold, compact=False)) + 1
        plan_tokens = tokens.length(json.dumps({"drop": delta["drop"], "n": delta["n"]}, separators=(",", ":"))) + 1
        if full_tokens > int(config["full_width"]):
            reasons.append("full_width")
        if plan_tokens > int(config["plan_width"]):
            reasons.append("plan_width")
    if short_evidence and rendered_tokens > budget:
        reasons.append("short_evidence_truncated")
    elif exact and short_evidence and rendered_tokens and not _kept_all(packed):
        reasons.append("short_evidence_truncated")
    return {
        "benchmark_id": row["benchmark_id"],
        "task": row["task"],
        "representable": not reasons,
        "reasons": sorted(set(reasons)),
        "page_start": page_start,
        "page_size": len(page),
        "frozen": page_start,
        "evidence_budget": budget,
        "short_evidence": short_evidence,
        "raw_tokens": packed["raw_tokens"],
        "packed_tokens": tokens.length(packed["text"]) if packed["text"] else 0,
        "full_tokens": full_tokens,
        "plan_tokens": plan_tokens,
        "n_new": None if delta is None else delta["n"],
        "context": context,
        "packed": packed,
        "source_turns": rendered_turns,
        "validation_gold_used": False,
    }


def _rendered_turns(task: str, payload: dict) -> list[dict]:
    if task == "T1":
        return render_dialogue(payload.get("dialogue"))
    return render_dialogue(payload.get("old_dialogue")) + render_dialogue(payload.get("new_dialogue"))


def _kept_all(packed: dict) -> bool:
    parts = packed.get("parts") or {}
    packs = [parts[key] for key in ("dialogue", "old", "new") if key in parts]
    visible = []
    for pack in packs:
        if pack.get("omissions"):
            return False
        visible.extend(pack.get("turn_ids") or [])
    source = [str(turn_id) for turn_id in packed.get("source_turn_ids") or []]
    return visible == source


def _rates(rows: list[dict]) -> dict[str, float]:
    covered = {"T1": [0, 0], "T2": [0, 0]}
    for row in rows:
        covered[row["task"]][1] += 1
        if row["representable"]:
            covered[row["task"]][0] += 1
    return {task: (hits / total if total else 0.0) for task, (hits, total) in covered.items()}


def _search_once(fit_rows: list[dict], tokens, compact: bool) -> dict:
    legal = 0
    ranked = []
    for values in itertools.product(
        SEARCH["old_cap"],
        SEARCH["insert_cap"],
        SEARCH["slot_width"],
        SEARCH["plan_width"],
        SEARCH["full_width"],
    ):
        config = {
            "old_cap": values[0],
            "insert_cap": values[1],
            "slot_width": values[2],
            "plan_width": values[3],
            "full_width": values[4],
        }
        if evidence_budget(tokens, "", config) < SOURCE_RESERVE:
            continue
        legal += 1
        if legal == 1 or legal % 36 == 0:
            print(f"capacity search legal={legal} compact={compact}", flush=True)
        assessed = [assess_row(row, config, tokens, compact=compact, exact=False) for row in fit_rows]
        rates = _rates(assessed)
        if rates.get("T1", 0) < 0.90 or rates.get("T2", 0) < 0.90:
            continue
        canvas = _canvas(config)
        rank = (canvas, -min(rates.values()), tuple(sorted(config.items())))
        ranked.append((rank, config, rates, canvas))
    ranked.sort(key=lambda item: item[0])
    return {"legal_configs": legal, "ranked": ranked, "compact": compact}


def choose_capacity(fit_rows: list[dict], tokens) -> dict:
    """Search the frozen grid. One old-page compression retry is allowed."""
    for row in fit_rows:
        if row.get("split") == "validation" or row.get("provenance") == "alps-v4-input-only":
            raise RuntimeError("validation row entered capacity selection")
    attempts = []
    chosen = None
    for compact in (False, True):
        found = _search_once(fit_rows, tokens, compact=compact)
        attempts.append({"compact": compact, "legal_configs": found["legal_configs"], "passing": len(found["ranked"])})
        for _rank, config, _approx, canvas in found["ranked"]:
            detailed = [assess_row(row, config, tokens, compact=compact, exact=True) for row in fit_rows]
            rates = _rates_of(detailed)
            if rates.get("T1", 0) < 0.90 or rates.get("T2", 0) < 0.90:
                continue
            chosen = {
                "config": config,
                "coverage": rates,
                "canvas": canvas,
                "compact": compact,
                "rows": detailed,
            }
            break
        if chosen is not None:
            break
    return {"best": chosen, "attempts": attempts, "chat_calls": tokens.chat_calls}


def _rates_of(rows: list[dict]) -> dict[str, float]:
    return _rates(rows)
