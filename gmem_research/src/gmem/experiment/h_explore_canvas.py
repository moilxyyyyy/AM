"""Training canvases for the H exploratory track. Gold stays out of the prompt."""

from __future__ import annotations

from gmem.experiment.h_explore import PROTOCOL, S_ASSUMED, S_CERT, ExploreError, prompt_contains_forbidden
from gmem.models.collator_v3 import fill_targets
from gmem.models.length_guard import view_payload
from gmem.models.prompt_v3 import chat_ids, encode_text, messages, plan_json, special_token_strings
from gmem.models.views_v3 import build_h
from gmem.state.wire import dumps, escape_model_json

FULL_WIDTH = 640
PLAN_WIDTH = 96
SLOT_WIDTH = 96


def _payload(source: dict, tokenizer) -> str:
    view = build_h(source)
    payload = view_payload(view, special_token_strings(tokenizer))
    rendered = messages("T2", "FULL", payload)[0]["content"]
    hits = prompt_contains_forbidden(payload)
    if hits:
        raise ExploreError(f"training payload contains forbidden markers: {hits}")
    if S_ASSUMED in rendered or S_CERT in rendered or PROTOCOL in rendered:
        raise ExploreError("S status leaked into the training prompt")
    if source.get("uid") and source["uid"] in payload:
        raise ExploreError("uid leaked into the training payload")
    if source.get("group_key") and source["group_key"] in payload:
        raise ExploreError("group_key leaked into the training payload")
    return payload


def _target_text(tokenizer, obj) -> str:
    return escape_model_json(dumps(obj), special_token_strings(tokenizer))


def build_example(tokenizer, source: dict, row: dict, role: str, eos_id: int, mask_id: int | None) -> dict:
    if row.get("view_id") != "H" or row.get("task") != "T2":
        raise ExploreError("exploratory canvas accepts only T2-H rows")
    payload = _payload(source, tokenizer)
    mode = row["mode"]
    prompt = chat_ids(tokenizer, "T2", mode, payload)
    ids = list(prompt)
    truth = list(prompt)
    weights = [0.0] * len(prompt)
    writable = [False] * len(prompt)
    holes = []

    def add_fixed(tokens: list[int]) -> None:
        ids.extend(tokens)
        truth.extend(tokens)
        weights.extend([0.0] * len(tokens))
        writable.extend([False] * len(tokens))

    def add_ar_span(content: list[int]) -> None:
        if eos_id in content:
            raise ExploreError("target content contains eos")
        span = list(content) + [eos_id]
        start = len(ids)
        ids.extend(span)
        truth.extend(span)
        weights.extend([1.0] * len(span))
        writable.extend([True] * len(span))
        holes.append(list(range(start, start + len(span))))

    def add_dlm_hole(content: list[int], width: int) -> None:
        filled, slot_weights = fill_targets(content, eos_id, width)
        start = len(ids)
        if mask_id is None:
            raise ExploreError("DLM canvas requires a mask id")
        ids.extend([mask_id] * width)
        truth.extend(filled)
        weights.extend(slot_weights)
        writable.extend([True] * width)
        holes.append(list(range(start, start + width)))

    if mode == "FULL":
        text = _target_text(tokenizer, row["target"])
        content = encode_text(tokenizer, text)
        if role == "ar":
            add_ar_span(content)
        else:
            add_dlm_hole(content, FULL_WIDTH)
    elif mode == "PLAN":
        text = _target_text(tokenizer, row["target"])
        content = encode_text(tokenizer, text)
        if role == "ar":
            add_ar_span(content)
        else:
            add_dlm_hole(content, PLAN_WIDTH)
    elif mode == "FILL":
        add_fixed(encode_text(tokenizer, "PLAN\n"))
        add_fixed(encode_text(tokenizer, plan_json(row["plan"])))
        for index, item in enumerate(row["target"]):
            add_fixed(encode_text(tokenizer, f"\nSLOT {index}\n"))
            content = encode_text(tokenizer, _target_text(tokenizer, item))
            if role == "ar":
                add_ar_span(content)
            else:
                add_dlm_hole(content, SLOT_WIDTH)
    else:
        raise ExploreError(f"unknown mode {mode}")

    if len(ids) != len(truth) or len(ids) != len(weights):
        raise ExploreError("canvas length mismatch")
    if any(writable[i] and weights[i] <= 0 for i in range(len(ids))):
        raise ExploreError("writable position missing positive weight")
    return {
        "ids": ids,
        "truth": truth,
        "weights": weights,
        "writable": writable,
        "holes": holes,
        "prompt_len": len(prompt),
        "token_count": len(ids),
        "mode": mode,
        "role": role,
        "filled_with_eos_or_pad_as_length": False,
    }
