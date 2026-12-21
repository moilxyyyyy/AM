"""Prompt v3.1 construction. JSON braces are concatenated, never formatted."""

from __future__ import annotations

import hashlib
import inspect
from pathlib import Path

from gmem.state.wire import dumps, escape_model_json

PROMPT_DIR = Path(__file__).resolve().parents[3] / "prompts" / "v3"
MODES = ("FULL", "PLAN", "FILL")


def read_prompt(name: str) -> str:
    path = PROMPT_DIR / name
    text = path.read_bytes().decode("utf-8")
    if text.endswith("\n"):
        raise ValueError(f"{name} must not end with LF")
    return text


def prompt_hashes() -> dict[str, str]:
    out = {}
    for name in ("common.txt", "full.txt", "plan.txt", "fill.txt"):
        out[name] = hashlib.sha256((PROMPT_DIR / name).read_bytes()).hexdigest()
    return out


def instruction_for(mode: str) -> str:
    return read_prompt({"FULL": "full.txt", "PLAN": "plan.txt", "FILL": "fill.txt"}[mode])


def payload_object(old, history, new, dialogue) -> dict:
    return {"O": old, "H": history, "N": new, "D": dialogue}


def messages(task: str, mode: str, payload_json: str) -> list[dict]:
    if task not in ("T1", "T2") or mode not in MODES:
        raise ValueError("task or mode is not registered")
    content = (
        read_prompt("common.txt")
        + "\n\nTASK="
        + task
        + " MODE="
        + mode
        + "\n"
        + instruction_for(mode)
        + "\nDATA\n"
        + payload_json
    )
    return [{"role": "user", "content": content}]


def suffix_parts(plan_json: str, k: int) -> list[str]:
    return ["PLAN\n", plan_json] + [f"\nSLOT {j}\n" for j in range(k)]


def plan_json(plan: dict) -> str:
    ordered = {"drop": list(plan["drop"]), "n": int(plan["n"])}
    return dumps(ordered)


def render_payload(old, history, new, dialogue, special_tokens=None) -> str:
    raw = dumps(payload_object(old, history, new, dialogue))
    return escape_model_json(raw, special_tokens)


def encode_text(tokenizer, text: str) -> list[int]:
    ids = tokenizer.encode(text, add_special_tokens=False)
    return list(ids)


def chat_ids(tokenizer, task: str, mode: str, payload_json: str) -> list[int]:
    rendered = messages(task, mode, payload_json)
    kwargs = {"tokenize": True, "add_generation_prompt": True}
    try:
        signature = inspect.signature(tokenizer.apply_chat_template)
        if "enable_thinking" in signature.parameters:
            kwargs["enable_thinking"] = False
    except (TypeError, ValueError):
        pass
    ids = tokenizer.apply_chat_template(rendered, **kwargs)
    if hasattr(ids, "tolist"):
        ids = ids.tolist()
    if isinstance(ids, dict) or hasattr(ids, "input_ids"):
        ids = ids["input_ids"]
        if hasattr(ids, "tolist"):
            ids = ids.tolist()
    if ids and isinstance(ids[0], list):
        ids = ids[0]
    return [int(token) for token in ids]


def special_token_strings(tokenizer) -> list[str]:
    tokens = []
    for token in getattr(tokenizer, "all_special_tokens", []) or []:
        if isinstance(token, str) and token:
            tokens.append(token)
    return tokens
