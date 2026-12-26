"""Zero-shot MultiWOZ v3 probe. Reports key accuracy, not official JGA."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import torch

from gmem.experiment.multiwoz_prefix import transcript_prefix
from gmem.experiment.multiwoz_v3 import fold, load_dialogues, select_valid
from gmem.models.adapters import Backend
from gmem.models.prompt_v3 import chat_ids, encode_text
from gmem.models.sampler_v3 import run_infill
from gmem.state.wire import dumps, escape_model_json

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "v3" / "multiwoz.txt"
WIDTH = 32
STEPS = 32


def build_example(dialogues: dict, picked: dict) -> dict:
    row = dialogues[picked["dialogue_id"]]
    payload = {
        "previous": picked["previous"],
        "turns": transcript_prefix(row["dialogue"], picked["turn_idx"]),
        "keys": picked["keys"],
    }
    return payload


def prompt_ids(backend: Backend, payload: dict) -> list[int]:
    text = PROMPT.read_text(encoding="utf-8")
    if text.endswith("\n"):
        text = text[:-1]
    body = escape_model_json(dumps(payload), backend.tokenizer.all_special_tokens)
    content = text + "\n" + body
    return chat_ids_from_text(backend, content)


def chat_ids_from_text(backend: Backend, content: str) -> list[int]:
    kwargs = {"tokenize": True, "add_generation_prompt": True}
    ids = backend.tokenizer.apply_chat_template([{"role": "user", "content": content}], **kwargs)
    if hasattr(ids, "tolist"):
        ids = ids.tolist()
    if isinstance(ids, dict) or hasattr(ids, "input_ids"):
        ids = ids["input_ids"]
    if ids and isinstance(ids[0], list):
        ids = ids[0]
    return [int(token) for token in ids]


def canvas(backend: Backend, prompt: list[int], n: int):
    ids = list(prompt)
    slots = []
    for j in range(n):
        header = encode_text(backend.tokenizer, f"\nSLOT {j}\n")
        ids.extend(header)
        start = len(ids)
        ids.extend([backend.mask_id] * WIDTH)
        slots.append(list(range(start, start + WIDTH)))
    return ids, slots


def banned(backend: Backend) -> set[int]:
    ids = set(backend.tokenizer.all_special_ids or [])
    if backend.mask_id is not None:
        ids.add(backend.mask_id)
    return ids


def choose_factory(backend: Backend):
    bad = banned(backend)

    def choose_row(row):
        scores = row.detach().float().clone()
        for token in bad:
            if token != backend.eos_id and 0 <= token < scores.numel():
                scores[token] = float("-inf")
        log_probs = torch.log_softmax(scores, dim=-1)
        probs = log_probs.exp()
        finite = torch.isfinite(log_probs)
        entropy = float(-(probs[finite] * log_probs[finite]).sum().item())
        best = int(torch.argmax(scores).item())
        return entropy, best

    return choose_row


def parse_slot(backend: Backend, token_ids: list[int], gold: str | None = None) -> dict:
    raw_ids = [int(token) for token in token_ids]
    full_text = backend.tokenizer.decode(raw_ids, skip_special_tokens=False)
    eos_present = backend.eos_id in raw_ids
    cut = raw_ids.index(backend.eos_id) if eos_present else None
    before_ids = raw_ids if cut is None else raw_ids[:cut]
    after_ids = [] if cut is None else raw_ids[cut + 1 :]
    before_text = backend.tokenizer.decode(before_ids, skip_special_tokens=False)
    after_text = backend.tokenizer.decode(after_ids, skip_special_tokens=False) if after_ids else ""
    parsed = None
    parse_ok = False
    try:
        parsed = json.loads(before_text)
        parse_ok = True
    except json.JSONDecodeError:
        parsed = None
    type_ok = isinstance(parsed, str)
    value = parsed if type_ok else None
    if not eos_present:
        reason = "no_eos"
        ok = False
    elif not parse_ok:
        reason = "json"
        ok = False
    elif not type_ok:
        reason = "type"
        ok = False
    else:
        reason = ""
        ok = True
    gold_match = bool(ok and gold is not None and fold(value) == fold(gold))
    return {
        "ok": ok,
        "reason": reason,
        "value": value if ok else None,
        "raw_token_ids": raw_ids,
        "full_text": full_text,
        "eos_present": eos_present,
        "eos_index": cut,
        "text_before_eos": before_text,
        "residual_token_ids": after_ids,
        "residual_text": after_text,
        "json_parse_ok": parse_ok,
        "type_ok": type_ok,
        "normalized_value": None if value is None else fold(value),
        "gold_match": gold_match,
    }


def generate_dlm(backend: Backend, prompt: list[int], n: int, mode: str):
    ids, slots = canvas(backend, prompt, n)
    choose = choose_factory(backend)

    def aligned(current):
        return backend.aligned_logits(torch.tensor(current, dtype=torch.long))

    out, trace = run_infill(ids, slots, backend.mask_id, STEPS, mode, aligned, choose)
    raw_slots = [[out[i] for i in slot] for slot in slots]
    return raw_slots, len(trace), len(ids), out


def generate_ar(backend: Backend, prompt: list[int], n: int):
    ids = list(prompt)
    parsed = []
    forwards = 0
    bad = banned(backend)
    for j in range(n):
        ids.extend(encode_text(backend.tokenizer, f"\nSLOT {j}\n"))
        produced = []
        for _ in range(WIDTH):
            raw = backend.raw_logits(torch.tensor(ids, dtype=torch.long))
            forwards += 1
            scores = raw[-1].float().clone()
            for token in bad:
                if token != backend.eos_id and 0 <= token < scores.numel():
                    scores[token] = float("-inf")
            token = int(torch.argmax(scores).item())
            produced.append(token)
            ids.append(token)
            if token == backend.eos_id:
                break
        parsed.append(produced)
    return parsed, forwards, len(ids)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", required=True, choices=["ar", "illada", "dream"])
    parser.add_argument("--device", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--cap", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--raw-out", required=True)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    raw_path = Path(args.raw_out).resolve()
    private_root = Path("/data/lxy/agent_memory/experiment_artifacts").resolve()
    try:
        raw_path.relative_to(private_root)
    except ValueError as exc:
        raise SystemExit("raw MultiWOZ rows must be written under the project experiment_artifacts root") from exc

    dialogues = {str(row["dialogue_idx"]): row for row in load_dialogues(Path("data/multiwoz24/processed/dev_dials.json"))}
    selected = select_valid(list(dialogues.values()))
    backend = Backend(args.role, args.model, args.device).load()
    rows = []
    for stratum, items in selected["strata"].items():
        for picked in items:
            payload = build_example(dialogues, picked)
            prompt = prompt_ids(backend, payload)
            n = picked["n"]
            # worst canvas length
            canvas_len = len(prompt) + sum(len(encode_text(backend.tokenizer, f"\nSLOT {j}\n")) + WIDTH for j in range(n))
            record = {
                "stratum": stratum,
                "dialogue_id": picked["dialogue_id"],
                "turn_idx": picked["turn_idx"],
                "n": n,
                "keys": picked["keys"],
                "prompt_tokens": len(prompt),
                "canvas_tokens": canvas_len,
                "cap": args.cap,
            }
            if n > 32 or canvas_len > args.cap:
                record["status"] = "excluded_length_or_capacity"
                rows.append(record)
                continue
            started = time.perf_counter()
            gold = picked["gold"]
            if args.role == "ar":
                raw_slots, forwards, _ = generate_ar(backend, prompt, n)
                raw_modes = {"ar": raw_slots}
            else:
                joint, jf, _, _ = generate_dlm(backend, prompt, n, "joint")
                serial, sf, _, _ = generate_dlm(backend, prompt, n, "serial")
                raw_modes = {"joint": joint, "serial": serial}
                forwards = jf + sf
            parsed_modes = {}
            scores = {}
            for mode, raw_slots in raw_modes.items():
                parsed = [parse_slot(backend, slot, gold[key]) for key, slot in zip(picked["keys"], raw_slots)]
                parsed_modes[mode] = parsed
                key_ok = [bool(slot["gold_match"]) for slot in parsed]
                scores[mode] = {"key_acc": sum(key_ok) / len(key_ok), "all_keys": all(key_ok), "invalid": sum(not slot["ok"] for slot in parsed)}
            record["modes"] = parsed_modes
            record["forwards"] = forwards
            record["seconds"] = time.perf_counter() - started
            record["status"] = "done"
            record["scores"] = scores
            record["gold"] = gold
            rows.append(record)
            print(json.dumps({"done": sum(1 for row in rows if row["status"] == "done"), "seconds": record.get("seconds")}), flush=True)
            if args.limit and sum(1 for row in rows if row["status"] == "done") >= args.limit:
                break
        if args.limit and sum(1 for row in rows if row["status"] == "done") >= args.limit:
            break
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps({"role": args.role, "cap": args.cap, "rows": rows}, ensure_ascii=False), encoding="utf-8")
    done = [row for row in rows if row["status"] == "done"]
    summary = {
        "role": args.role,
        "done": len(done),
        "excluded": len(rows) - len(done),
        "reason_counts": {},
        "raw_rows_sha256": __import__("hashlib").sha256(raw_path.read_bytes()).hexdigest(),
        "raw_row_count": len(rows),
        "prefix_isolation": "target system response and future turns are excluded by transcript_prefix",
    }
    for mode in ({"ar"} if args.role == "ar" else {"joint", "serial"}):
        if not done:
            continue
        reasons = {}
        slots = 0
        for row in done:
            for slot in row["modes"][mode]:
                slots += 1
                reasons[slot["reason"] or "valid"] = reasons.get(slot["reason"] or "valid", 0) + 1
        summary[mode] = {
            "all_keys": sum(row["scores"][mode]["all_keys"] for row in done) / len(done),
            "key_acc": sum(row["scores"][mode]["key_acc"] for row in done) / len(done),
            "slots": slots,
            "reasons": reasons,
        }
        summary["reason_counts"][mode] = reasons
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
