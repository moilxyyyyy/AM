"""Zero-shot MultiWOZ v3 probe. Reports key accuracy, not official JGA."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import torch

from gmem.experiment.multiwoz_v3 import fold, load_dialogues, select_valid
from gmem.models.adapters import Backend
from gmem.models.prompt_v3 import chat_ids, encode_text
from gmem.models.sampler_v3 import run_infill
from gmem.state.wire import dumps, escape_model_json

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "v3" / "multiwoz.txt"
WIDTH = 32
STEPS = 32


def transcript_prefix(dialogue: list[dict], turn_idx: int) -> list[list[str]]:
    turns = []
    for turn in dialogue:
        if turn["turn_idx"] > turn_idx:
            break
        system = turn.get("system_transcript") or ""
        user = turn.get("transcript") or ""
        if turn["turn_idx"] < turn_idx and system:
            turns.append(["system", system])
        elif turn["turn_idx"] == turn_idx and system:
            turns.append(["system", system])
        if user:
            turns.append(["user", user])
        if turn["turn_idx"] == turn_idx:
            break
    return turns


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


def parse_slot(backend: Backend, token_ids: list[int]) -> dict:
    if backend.eos_id not in token_ids:
        return {"ok": False, "reason": "no_eos", "value": None}
    cut = token_ids.index(backend.eos_id)
    text = backend.tokenizer.decode(token_ids[:cut], skip_special_tokens=False)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return {"ok": False, "reason": "json", "value": None, "text": text}
    if not isinstance(value, str):
        return {"ok": False, "reason": "type", "value": None, "text": text}
    return {"ok": True, "reason": "", "value": value, "text": text}


def generate_dlm(backend: Backend, prompt: list[int], n: int, mode: str):
    ids, slots = canvas(backend, prompt, n)
    choose = choose_factory(backend)

    def aligned(current):
        return backend.aligned_logits(torch.tensor(current, dtype=torch.long))

    out, trace = run_infill(ids, slots, backend.mask_id, STEPS, mode, aligned, choose)
    parsed = [parse_slot(backend, [out[i] for i in slot]) for slot in slots]
    return parsed, len(trace), len(ids)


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
        parsed.append(parse_slot(backend, produced))
    return parsed, forwards, len(ids)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", required=True, choices=["ar", "illada", "dream"])
    parser.add_argument("--device", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--cap", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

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
            if args.role == "ar":
                parsed, forwards, _ = generate_ar(backend, prompt, n)
                record["modes"] = {"ar": parsed}
            else:
                joint, jf, _ = generate_dlm(backend, prompt, n, "joint")
                serial, sf, _ = generate_dlm(backend, prompt, n, "serial")
                record["modes"] = {"joint": joint, "serial": serial}
                forwards = jf + sf
            record["forwards"] = forwards
            record["seconds"] = time.perf_counter() - started
            record["status"] = "done"
            gold = picked["gold"]
            scores = {}
            for mode, parsed in record["modes"].items():
                key_ok = []
                for key, slot in zip(picked["keys"], parsed):
                    hit = bool(slot["ok"] and fold(slot["value"]) == fold(gold[key]))
                    key_ok.append(hit)
                scores[mode] = {"key_acc": sum(key_ok) / len(key_ok), "all_keys": all(key_ok), "invalid": sum(not slot["ok"] for slot in parsed)}
            record["scores"] = scores
            # gold stays out of the model input; stored only in the scorer record
            record["gold"] = gold
            rows.append(record)
            print(json.dumps({"done": sum(1 for row in rows if row["status"] == "done"), "dialogue_id": record["dialogue_id"], "seconds": record.get("seconds")}), flush=True)
            if args.limit and sum(1 for row in rows if row["status"] == "done") >= args.limit:
                break
        if args.limit and sum(1 for row in rows if row["status"] == "done") >= args.limit:
            break
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"role": args.role, "cap": args.cap, "rows": rows}, ensure_ascii=False), encoding="utf-8")
    done = [row for row in rows if row["status"] == "done"]
    summary = {"role": args.role, "done": len(done), "excluded": len(rows) - len(done)}
    for mode in ({"ar"} if args.role == "ar" else {"joint", "serial"}):
        if not done:
            continue
        summary[mode] = {
            "all_keys": sum(row["scores"][mode]["all_keys"] for row in done) / len(done),
            "key_acc": sum(row["scores"][mode]["key_acc"] for row in done) / len(done),
        }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
