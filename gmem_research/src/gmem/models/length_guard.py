"""Fixed output reservations and the pair-wise fit test I(v)."""

from __future__ import annotations

from gmem.models.prompt_v3 import chat_ids, encode_text, plan_json, render_payload, special_token_strings
from gmem.datasets.alps_v3 import public_dialogue

K = 6
W = 96
P = 96
F = 640


def worst_lengths(tokenizer, task: str, payload_json: str) -> dict:
    b_full = len(chat_ids(tokenizer, task, "FULL", payload_json))
    b_plan = len(chat_ids(tokenizer, task, "PLAN", payload_json))
    b_fill = len(chat_ids(tokenizer, task, "FILL", payload_json))
    plan_mark = len(encode_text(tokenizer, "PLAN\n"))
    slots = sum(len(encode_text(tokenizer, f"\nSLOT {j}\n")) for j in range(K))
    lengths = {
        "b_FULL": b_full,
        "b_PLAN": b_plan,
        "b_FILL": b_fill,
        "L_FULL": b_full + F,
        "L_PLAN": b_plan + P,
        "L_FILL": b_fill + plan_mark + (P - 1) + slots + K * W,
    }
    lengths["L_max"] = max(lengths["L_FULL"], lengths["L_PLAN"], lengths["L_FILL"])
    return lengths


def view_payload(view: dict, special_tokens=None) -> str:
    return render_payload(
        view["O"],
        public_dialogue(view["H"]),
        public_dialogue(view["N"]),
        public_dialogue(view["D"]),
        special_tokens,
    )


def measure_view(view: dict, tokenizers: dict, cap: int) -> dict:
    per_model = {}
    fits = True
    for name, tokenizer in tokenizers.items():
        specials = special_token_strings(tokenizer)
        payload = view_payload(view, specials)
        lengths = worst_lengths(tokenizer, view["task"], payload)
        lengths["cap"] = cap
        lengths["fits"] = lengths["L_max"] <= cap
        lengths["overflow"] = max(0, lengths["L_max"] - cap)
        per_model[name] = lengths
        fits = fits and lengths["fits"]
    return {"I": int(fits), "models": per_model, "cap": cap}


def target_representable(tokenizer, task: str, old: list, gold: list, plan: dict, new: list, arm: str) -> dict:
    from gmem.state.schema_v3 import full_target
    from gmem.state.wire import dumps, escape_model_json, project_arm

    specials = special_token_strings(tokenizer)
    eos = tokenizer.eos_token_id
    if not isinstance(eos, int):
        return {"F": 0, "reason": "eos_not_unique"}
    full_items = [project_arm(item, arm) for item in full_target(old, plan, new)]
    full_text = escape_model_json(dumps(full_items), specials)
    plan_text = escape_model_json(plan_json(plan), specials)
    full_len = len(encode_text(tokenizer, full_text)) + 1
    plan_len = len(encode_text(tokenizer, plan_text)) + 1
    slot_lens = []
    for item in new:
        text = escape_model_json(dumps(project_arm(item, arm)), specials)
        slot_lens.append(len(encode_text(tokenizer, text)) + 1)
    reasons = []
    if full_len > F:
        reasons.append("full_width")
    if plan_len > P:
        reasons.append("plan_width")
    if plan["n"] > K or len(new) > K:
        reasons.append("insert_cap")
    if any(length > W for length in slot_lens):
        reasons.append("slot_width")
    return {
        "F": int(not reasons),
        "reason": ",".join(reasons),
        "full_len": full_len,
        "plan_len": plan_len,
        "slot_lens": slot_lens,
        "task": task,
    }
