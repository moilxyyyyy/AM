"""Independent canvas, prompt and tokenizer reconstruction.

Does not import gmem. Tokenizer files must already be hash-locked.
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path

from findings import digest_obj, dumps, sha256_file


PROMPT_HASHES = {
    "common.txt": "2da7e1d41bef1352b9099ae130fcdba001d9d207cd0008baeeb4f76f5a489f8a",
    "tri.txt": "2cc91acc898eb38b220677711f62b46682aae4cdbbfcc119074cf76c034f3d85",
    "val.txt": "debc681778c203ef9644a8ff2b58cdd1b1a2702427dc5ccf58870e555c99a478",
}
TOKENIZER_HASHES = {
    "tokenizer.json": "62dd8b84b725abc895c3c845fb2632e53d9ebaabfb49443f9c8a117dec8668c7",
    "tokenizer_config.json": "2cfba70a90cd68fbc9a6f6db9837cd4bd09d9dd2e370eb2235dc73d9a787ee79",
    "special_tokens_map.json": "9e66df9d6089b48c17db12b1db9d9ca85ebb893c263c16ab606389726623995d",
    "chat_template.jinja": "4c0696ce96da7decef9d0419c2affed0a1f9c81e5a04d57be3e11c35d760b0c3",
    "configuration_illada.py": "8ca8233bc3ce24e56a1d4d6831ad58985dfe76e93b6f81aa8244e8cf93959e22",
}
NOISE = {"serial_p": 0.25, "full_mask_p": 0.25, "mask_floor": 0.05, "tail_weight": 0.05, "tail_cap": 0.20}
MASK_ID = 5
EOS_ID = 2
FULL_WIDTH = 640
PLAN_WIDTH = 96
SLOT_WIDTH = 96
CAP = 8192


def escape_model_json(text: str, special_tokens=None) -> str:
    escaped = text.replace("<", "\\u003c").replace(">", "\\u003e")
    tokens = [token for token in (special_tokens or []) if token]
    for token in tokens:
        if token in escaped:
            escaped = escaped.replace(token, "\\u%04x" % ord(token[0]) + token[1:])
    for token in tokens:
        if token in escaped:
            raise ValueError(f"special token remains after escape: {token!r}")
    json.loads(escaped)
    return escaped


def public_dialogue(turns) -> list[list[str]]:
    out = []
    for turn in turns:
        if isinstance(turn, dict):
            out.append([turn["role"], turn["text"]])
        else:
            out.append([turn[0], turn[1]])
    return out


def read_prompt(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"{path.name} has BOM")
    text = raw.decode("utf-8")
    if text.endswith("\n"):
        raise ValueError(f"{path.name} must not end with LF")
    return text


def load_tokenizer(model_dir: Path):
    for name, expected in TOKENIZER_HASHES.items():
        path = model_dir / name
        if not path.is_file():
            raise FileNotFoundError(name)
        got = sha256_file(path)
        if got != expected:
            raise ValueError(f"tokenizer hash mismatch {name}")
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(str(model_dir), trust_remote_code=True, local_files_only=True)
    if tok.convert_tokens_to_ids("<[MASK]>") != MASK_ID or tok.eos_token_id != EOS_ID:
        raise ValueError("mask/eos id mismatch")
    return tok


def special_token_strings(tokenizer) -> list[str]:
    return [token for token in (getattr(tokenizer, "all_special_tokens", []) or []) if isinstance(token, str) and token]


def encode_text(tokenizer, text: str) -> list[int]:
    return [int(x) for x in tokenizer.encode(text, add_special_tokens=False)]


def chat_ids(tokenizer, content: str) -> list[int]:
    kwargs = {"tokenize": True, "add_generation_prompt": True}
    if "enable_thinking" in inspect.signature(tokenizer.apply_chat_template).parameters:
        kwargs["enable_thinking"] = False
    ids = tokenizer.apply_chat_template([{"role": "user", "content": content}], **kwargs)
    if hasattr(ids, "tolist"):
        ids = ids.tolist()
    if isinstance(ids, dict) or hasattr(ids, "input_ids"):
        ids = ids["input_ids"]
    if ids and isinstance(ids[0], list):
        ids = ids[0]
    return [int(token) for token in ids]


def payload_from_source(source: dict, specials) -> str:
    raw = dumps({"O": list(source["old_items"]), "H": public_dialogue(source["old_dialogue"]), "N": public_dialogue(source["new_dialogue"]), "D": []})
    return escape_model_json(raw, specials)


def payload_from_blind(record: dict, specials) -> str:
    raw = dumps({"O": record["O"], "H": record["H"], "N": record["N"], "D": []})
    return escape_model_json(raw, specials)


def plan_json(plan: dict) -> str:
    return dumps({"drop": list(plan["drop"]), "n": int(plan["n"])})


def fill_targets(content_ids: list[int], width: int) -> tuple[list[int], list[float]]:
    if EOS_ID in content_ids:
        raise ValueError("content already contains eos")
    body = list(content_ids) + [EOS_ID]
    if len(body) > width:
        raise ValueError("content plus eos exceeds slot width")
    tail = width - len(body)
    ids = body + [EOS_ID] * tail
    tail_w = 0.0 if tail <= 0 else min(0.05, 0.20 * len(body) / tail)
    weights = [1.0] * len(body) + [tail_w] * tail
    return ids, weights


def v3_message(prompt_dir: Path, mode: str, payload: str) -> str:
    common = read_prompt(prompt_dir / "common.txt")
    instr = read_prompt(prompt_dir / f"{mode.lower()}.txt")
    return common + "\n\nTASK=T2 MODE=" + mode + "\n" + instr + "\nDATA\n" + payload


def fill_message(prompt_dir: Path, arm: str, payload: str) -> str:
    common = read_prompt(prompt_dir / "common.txt")
    fmt = read_prompt(prompt_dir / ("tri.txt" if arm == "TRI" else "val.txt"))
    return common + "\n" + fmt + "\nDATA\n" + payload


def empty_fill_ids(tokenizer, payload: str, plan: dict, arm: str, prompt_dir: Path):
    ids = chat_ids(tokenizer, fill_message(prompt_dir, arm, payload))
    ids += encode_text(tokenizer, "PLAN\n") + encode_text(tokenizer, plan_json(plan))
    slots = []
    for index in range(int(plan["n"])):
        ids += encode_text(tokenizer, f"\nSLOT {index}\n")
        start = len(ids)
        ids += [MASK_ID] * SLOT_WIDTH
        slots.append(list(range(start, start + SLOT_WIDTH)))
    if len(ids) > CAP:
        raise ValueError(f"HOLD_LENGTH {len(ids)}")
    return ids, slots


def train_example(tokenizer, source: dict, row: dict, arm: str, mix_prompts: Path, v3_prompts: Path) -> dict:
    specials = special_token_strings(tokenizer)
    payload = payload_from_source(source, specials)
    mode = row["mode"]
    if mode == "FILL":
        ids, holes = empty_fill_ids(tokenizer, payload, row["plan"], arm, mix_prompts)
        truth = list(ids)
        weights = [0.0] * len(ids)
        writable = [False] * len(ids)
        for hole, item in zip(holes, row["target"]):
            if arm == "TRI":
                body = encode_text(tokenizer, escape_model_json(dumps(item), specials))
            else:
                body = encode_text(tokenizer, item[0])
            filled, slot_weights = fill_targets(body, SLOT_WIDTH)
            for offset, pos in enumerate(hole):
                truth[pos] = filled[offset]
                writable[pos] = True
                weights[pos] = slot_weights[offset]
        return {"ids": ids, "truth": truth, "weights": weights, "writable": writable, "holes": holes, "mode": "FILL"}
    content_msg = v3_message(v3_prompts, mode, payload)
    prompt = chat_ids(tokenizer, content_msg)
    ids = list(prompt)
    truth = list(prompt)
    weights = [0.0] * len(prompt)
    writable = [False] * len(prompt)
    holes = []
    text = escape_model_json(dumps(row["target"]), specials)
    content = encode_text(tokenizer, text)
    width = FULL_WIDTH if mode == "FULL" else PLAN_WIDTH
    filled, slot_weights = fill_targets(content, width)
    start = len(ids)
    ids.extend([MASK_ID] * width)
    truth.extend(filled)
    weights.extend(slot_weights)
    writable.extend([True] * width)
    holes.append(list(range(start, start + width)))
    if len(ids) > CAP:
        raise ValueError(f"HOLD_LENGTH {len(ids)}")
    return {"ids": ids, "truth": truth, "weights": weights, "writable": writable, "holes": holes, "mode": mode}


def apply_noise(example: dict, rng) -> dict:
    ids = list(example["ids"])
    truth = example["truth"]
    holes = example["holes"]
    active_holes = list(range(len(holes)))
    serial = False
    current = None
    if example["mode"] == "FILL" and len(holes) > 1 and rng.random() < 0.25:
        serial = True
        current = rng.randrange(len(holes))
        active_holes = [current]
        for index, hole in enumerate(holes):
            if index < current:
                for pos in hole:
                    ids[pos] = truth[pos]
            elif index > current:
                for pos in hole:
                    ids[pos] = MASK_ID
    participating = [pos for index in active_holes for pos in holes[index]]
    forced_full = False
    if rng.random() < 0.25:
        masked = set(participating)
    else:
        t = 0.05 + 0.95 * rng.random()
        masked = {pos for pos in participating if rng.random() < t}
    content_positions = [pos for pos in participating if example["weights"][pos] >= 1.0]
    if content_positions and not any(pos in masked for pos in content_positions):
        masked = set(participating)
        forced_full = True
    active = [False] * len(ids)
    for pos in participating:
        if pos in masked:
            ids[pos] = MASK_ID
            active[pos] = True
        else:
            ids[pos] = truth[pos]
    return {
        "ids": ids,
        "active": active,
        "serial": serial,
        "current_slot": current,
        "forced_full": forced_full,
        "n_active": sum(active),
    }


def prompt_audit(mix_prompts: Path) -> dict:
    out = {}
    for name, expected in PROMPT_HASHES.items():
        path = mix_prompts / name
        raw = path.read_bytes()
        out[name] = {
            "sha256": sha256_file(path),
            "expected": expected,
            "bom": raw.startswith(b"\xef\xbb\xbf"),
            "endswith_lf": raw.endswith(b"\n"),
            "ok": sha256_file(path) == expected and not raw.startswith(b"\xef\xbb\xbf") and not raw.endswith(b"\n"),
        }
    return out
