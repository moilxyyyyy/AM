"""FILL canvas builder. Empty canvas does not read the training target."""

from __future__ import annotations

from pathlib import Path

PROMPT = Path("/data/lxy/agent_memory/gmem_research/prompts/mixval")


def read_prompt(name: str) -> str:
    text = (PROMPT / name).read_bytes().decode("utf-8")
    if text.endswith("\n"):
        raise ValueError(name)
    return text


def payload_of(record_or_source, specials):
    from gmem.models.views_v3 import build_h
    from gmem.models.length_guard import view_payload
    if "old_items" in record_or_source:
        source = record_or_source
    else:
        from gmem.ab_b13.freeze import pseudo_source
        source = pseudo_source(record_or_source)
    return view_payload(build_h(source), specials)


def empty_fill(tok, source, plan, arm: str):
    from gmem.models.prompt_v3 import encode_text, plan_json, special_token_strings
    fmt = read_prompt("tri.txt" if arm == "TRI" else "val.txt")
    content = read_prompt("common.txt") + "\n" + fmt + "\nDATA\n" + payload_of(source, special_token_strings(tok))
    kwargs = {"tokenize": True, "add_generation_prompt": True}
    import inspect
    if "enable_thinking" in inspect.signature(tok.apply_chat_template).parameters:
        kwargs["enable_thinking"] = False
    ids = tok.apply_chat_template([{"role": "user", "content": content}], **kwargs)
    if hasattr(ids, "tolist"):
        ids = ids.tolist()
    if isinstance(ids, dict):
        ids = ids["input_ids"]
    if ids and isinstance(ids[0], list):
        ids = ids[0]
    ids = [int(x) for x in ids]
    ids += encode_text(tok, "PLAN\n") + encode_text(tok, plan_json(plan))
    slots = []
    for j in range(plan["n"]):
        ids += encode_text(tok, f"\nSLOT {j}\n")
        start = len(ids)
        ids += [5] * 96
        slots.append(list(range(start, start + 96)))
    if len(ids) > 8192:
        raise ValueError(f"HOLD_LENGTH {len(ids)}")
    return ids, slots


def fill_example(tok, source, row, arm: str):
    from gmem.models.prompt_v3 import encode_text, special_token_strings
    from gmem.state.wire import dumps, escape_model_json
    ids, slots = empty_fill(tok, source, row["plan"], arm)
    truth = list(ids)
    weights = [0.0] * len(ids)
    writable = [False] * len(ids)
    specials = special_token_strings(tok)
    for hole, item in zip(slots, row["target"]):
        if arm == "TRI":
            body = encode_text(tok, escape_model_json(dumps(item), specials))
        else:
            body = encode_text(tok, item[0])
        if not body or len(body) > 95 or 5 in body or 2 in body:
            raise ValueError("HOLD_DATA target")
        b = len(body) + 1
        r = 96 - b
        filled = body + [2] + [2] * r
        tail_w = min(0.05, 0.20 * b / r) if r > 0 else 0.0
        for k, pos in enumerate(hole):
            truth[pos] = filled[k]
            writable[pos] = True
            weights[pos] = 1.0 if k < b else tail_w
    return {"ids": ids, "truth": truth, "weights": weights, "writable": writable, "holes": slots, "mode": "FILL"}
