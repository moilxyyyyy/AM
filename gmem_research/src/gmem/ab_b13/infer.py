"""B2 generation (GPU, blind) and the CPU replay parser. Gold is never touched here."""

from __future__ import annotations

import time
from fractions import Fraction
from types import SimpleNamespace

from gmem.ab.panel import digest
from gmem.ab_b13 import canvases
from gmem.ab_b13.freeze import pseudo_source, request_digest
from gmem.ab_b13.util import append_jsonl, atomic_write, csha, jsonl_bytes, read_json, read_jsonl, require, sha_file, write_json, write_jsonl
from gmem.experiment.h_explore_eval_generate import _choose, _dlm_fill_ids, apply_plan, generate_ar, parse_item, parse_json_text
from gmem.models.sampler_v3 import run_infill, schedule

SCHEMA = "value_label_time_scope"
ARM_ENDPOINT = {"AR": "AR", "FIX-J": "FIX", "FIX-S": "FIX"}
MODE = {"FIX-J": "joint", "FIX-S": "serial"}
STEPS = 64
SLOT_WIDTH = 96
TRIGGER = Fraction(3, 10)


def arm_paths(ctx, arm: str) -> dict:
    return {"raw": ctx.data / "pred" / "raw" / f"{arm}.jsonl", "derived": ctx.data / "pred" / f"{arm}.jsonl", "attempts": ctx.data / "pred" / "attempts" / f"{arm}.jsonl"}


def load_inputs(ctx) -> list[dict]:
    return read_jsonl(ctx.data / "infer" / "inputs.jsonl")


def done_requests(ctx, arm: str) -> set:
    rows = read_jsonl(arm_paths(ctx, arm)["raw"])
    ids = [r["request_id"] for r in rows]
    require(len(ids) == len(set(ids)), "HOLD_DRIFT", f"{arm} has duplicate terminal rows")
    return set(ids)


def ar_generate(backend, record: dict) -> dict:
    """Historical _ar_fill with per-slot logging: greedy, stop at EOS or 96, abort after an invalid slot."""
    source = pseudo_source(record)
    plan = record["plan"]
    tok = backend.tokenizer
    ids = canvases.fill_prefix(tok, source, plan)
    slots, forwards, input_positions = [], 0, 0
    first_input = None
    aborted = False
    started = time.perf_counter()
    for index in range(plan["n"]):
        if aborted:
            slots.append({"index": index, "status": "NOT_ATTEMPTED_AFTER_INVALID", "token_ids": [], "prefix_sha256": None})
            continue
        ids = ids + canvases.slot_header(tok, index)
        if first_input is None:
            first_input = list(ids)
        require(len(ids) + SLOT_WIDTH <= 8192 + SLOT_WIDTH, "HOLD_IMPL", "input overflow")
        require(len(ids) <= 8192, "HOLD_IMPL", "input overflow")
        prefix_sha = digest(ids)
        gen = generate_ar(backend, ids, SLOT_WIDTH)
        forwards += gen["forwards"]
        input_positions += sum(len(ids) + k for k in range(gen["forwards"]))
        item, err = parse_item(parse_json_text(gen["text"])[0], SCHEMA)
        slots.append({"index": index, "status": "GENERATED", "token_ids": gen["token_ids"], "eos": gen["eos"], "text": gen["text"], "prefix_sha256": prefix_sha, "forwards": gen["forwards"], "seconds": gen["seconds"]})
        if err is not None:
            aborted = True
        ids = ids + gen["token_ids"]
    if first_input is None:
        first_input = list(ids)
    return {"input_sha256": digest(first_input), "slots": slots, "forwards": forwards, "input_positions": input_positions, "seconds": time.perf_counter() - started, "steps": None, "slot_positions": None}


def dlm_generate(backend, record: dict, mode: str, steps: int = STEPS) -> dict:
    """run_infill on the historical FILL canvas, keeping the commit trace."""
    import torch

    source = pseudo_source(record)
    plan = record["plan"]
    ids, slots = _dlm_fill_ids(backend, source, plan, plan["n"])
    require(len(ids) <= 8192, "HOLD_IMPL", "input overflow")
    banned = set(backend.tokenizer.all_special_ids or [])
    banned.add(backend.mask_id)
    forwards = {"n": 0}
    started = time.perf_counter()

    def aligned(current):
        forwards["n"] += 1
        logits = backend.aligned_logits(torch.tensor(current, dtype=torch.long, device=backend.device))
        require(bool(torch.isfinite(logits[[i for s in slots for i in s]].float()).all()), "HOLD_IMPL", "non-finite logits")
        return logits

    try:
        out, trace = run_infill(ids, slots, backend.mask_id, steps, mode, aligned, lambda row: _choose(row, banned, backend.eos_id))
    except ValueError as exc:
        require(False, "HOLD_IMPL", f"decode_failed: {exc}")
    pool = {i for s in slots for i in s}
    require(all(out[i] == ids[i] for i in range(len(ids)) if i not in pool), "HOLD_IMPL", "fixed region changed")
    require(all(out[i] != backend.mask_id for i in pool), "HOLD_IMPL", "residual MASK")
    steps_log = [{"active": list(active), "commits": [[p, out[p]] for p in changed]} for active, changed in trace]
    return {
        "input_sha256": digest(ids), "slot_positions": [[s[0], s[-1]] for s in slots],
        "slots": [{"index": k, "status": "GENERATED", "token_ids": [out[i] for i in s]} for k, s in enumerate(slots)],
        "trace": steps_log, "forwards": forwards["n"], "input_positions": forwards["n"] * len(ids), "seconds": time.perf_counter() - started, "steps": steps,
    }


def replay_dlm(tokenizer, record: dict, raw: dict) -> None:
    """Replay the saved commit trace from the initial all-MASK canvas without the model."""
    stub = SimpleNamespace(tokenizer=tokenizer, mask_id=5)
    ids, slots = _dlm_fill_ids(stub, pseudo_source(record), record["plan"], record["plan"]["n"])
    require(digest(ids) == raw["input_sha256"], "HOLD_IMPL", "initial canvas differs")
    require([[s[0], s[-1]] for s in slots] == raw["slot_positions"], "HOLD_IMPL", "slot positions")
    n = len(slots)
    plan = schedule(n, SLOT_WIDTH, raw["steps"], raw["mode"])
    x = list(ids)
    k = 0
    for active, rounds in plan:
        for left in range(rounds, 0, -1):
            free = [p for j in active for p in slots[j] if x[p] == 5]
            if not free:
                break
            step = raw["trace"][k]
            require(step["active"] == list(active), "HOLD_IMPL", "active slots differ")
            expected_count = (len(free) + left - 1) // left
            positions = [p for p, _t in step["commits"]]
            require(len(positions) == expected_count == len(set(positions)) and set(positions) <= set(free), "HOLD_IMPL", "commit set")
            for p, token in step["commits"]:
                require(token != 5, "HOLD_IMPL", "MASK committed")
                x[p] = token
            k += 1
    require(k == len(raw["trace"]) == raw["forwards"], "HOLD_IMPL", "trace length")
    require([[x[p] for p in s] for s in slots] == [s["token_ids"] for s in raw["slots"]], "HOLD_IMPL", "final ids")


def decode_slot(tokenizer, token_ids: list[int], eos_id: int) -> tuple[str, bool, int | None]:
    eos_index = token_ids.index(eos_id) if eos_id in token_ids else None
    content = token_ids if eos_index is None else token_ids[:eos_index]
    return tokenizer.decode(content, skip_special_tokens=True), eos_index is not None, eos_index


def derive(tokenizer, record: dict, raw: dict) -> dict:
    """CPU parser: trace -> slots -> legacy/strict validity. One json.loads per slot, no repair."""
    eos_id = tokenizer.eos_token_id
    n = record["plan"]["n"]
    slots, items, errors, statuses = [], [], [], []
    for entry in raw["slots"]:
        statuses.append(entry["status"])
        if entry["status"] != "GENERATED":
            slots.append({"token_ids": [], "text": None, "eos": False, "eos_index": None})
            errors.append(entry["status"])
            continue
        text, eos, index = decode_slot(tokenizer, entry["token_ids"], eos_id)
        if "text" in entry:
            require(text == entry["text"], "HOLD_IMPL", "decode differs from generation")
        slots.append({"token_ids": entry["token_ids"], "text": text, "eos": eos, "eos_index": index})
        obj, err = parse_json_text(text)
        item = None
        if err is None:
            item, err = parse_item(obj, SCHEMA)
        if err is None:
            items.append(item)
        else:
            errors.append(err)
    error = errors[0] if errors else None
    legacy = not errors and len(items) == n
    if legacy:
        pred, apply_err = apply_plan(record["O"], record["plan"], items, SCHEMA)
        legacy = apply_err is None and pred is not None
        error = apply_err
    all_nonblank = legacy and all(x[0].strip() and x[1].strip() for x in items)
    masks = any(t == 5 for s in slots for t in s["token_ids"]) if raw["steps"] is not None else False
    strict = legacy and all_nonblank and all(s["eos"] for s in slots) and not masks
    nonblank_value = sum(1 for x in items if x[0].strip()) if legacy else 0
    return {
        "slots": slots, "slot_status": statuses, "parsed_items": items if legacy else None, "legacy_valid": bool(legacy),
        "all_nonblank": bool(all_nonblank), "strict_valid": bool(strict), "nonblank_value_slots": nonblank_value, "error_code": error,
    }


def derived_row(ctx, tokenizer, record: dict, raw: dict) -> dict:
    checked = derive(tokenizer, record, raw)
    return {
        "request_id": record["request_id"], "arm": raw["arm"], "run_id": raw["run_id"], "endpoints_lock_sha256": raw["endpoints_lock_sha256"],
        "request_input_digest": request_digest(record), "attempt": raw["attempt"], "checkpoint_sha256": raw["checkpoint_sha256"],
        "input_sha256": raw["input_sha256"], "plan": record["plan"], "mode": raw["mode"], "steps": raw["steps"], "slot_positions": raw["slot_positions"],
        "forwards": raw["forwards"], "trace_sha256": csha(raw.get("trace") if raw.get("trace") is not None else [s["token_ids"] for s in raw["slots"]]),
        "seconds": raw["seconds"], "gpu_wall_seconds": raw["gpu_wall_seconds"], "peak_mb": raw["peak_mb"], **checked,
    }


def structural_bound(ctx, tokenizer) -> dict:
    """B_J on the complete AR and FIX-J runs, with exact rationals."""
    inputs = load_inputs(ctx)
    per_arm, parsed = {}, {}
    for arm in ("AR", "FIX-J"):
        raws = {r["request_id"]: r for r in read_jsonl(arm_paths(ctx, arm)["raw"])}
        require(set(raws) == {r["request_id"] for r in inputs} and len(raws) == 57, "HOLD_INCOMPLETE", f"{arm} {len(raws)}/57")
        rows = []
        for record in inputs:
            raw = raws[record["request_id"]]
            if raw["mode"] is not None and raw.get("trace") is not None:
                replay_dlm(tokenizer["illada"], record, raw)
            rows.append(derived_row(ctx, tokenizer["illada" if arm != "AR" else "ar"], record, raw))
        parsed[arm] = rows
        per_arm[arm] = {"n": len(rows), "legacy_valid": sum(r["legacy_valid"] for r in rows), "strict_valid": sum(r["strict_valid"] for r in rows)}
    terms = []
    total = Fraction(0)
    for record, row in zip(inputs, parsed["FIX-J"]):
        n = record["plan"]["n"]
        num = row["nonblank_value_slots"] if row["legacy_valid"] else 0
        total += Fraction(num, n)
        terms.append({"request_id": record["request_id"], "nonblank_value_slots": num, "n": n})
    b_j = total / len(inputs)
    return {
        "B_J": {"num": b_j.numerator, "den": b_j.denominator, "value": float(b_j)}, "threshold": "3/10", "trigger_serial": b_j >= TRIGGER,
        "terms": terms, "arms": per_arm, "endpoints_lock_sha256": sha_file(ctx.lock("endpoints")),
        "raw_sha256": {a: sha_file(arm_paths(ctx, a)["raw"]) for a in ("AR", "FIX-J")},
        "reason": "B_J >= 3/10" if b_j >= TRIGGER else "SKIP_UPPER_BOUND",
    }


def required_arms(ctx) -> list[str]:
    structural = read_json(ctx.out / "structural.json")
    return ["AR", "FIX-J"] + (["FIX-S"] if structural["trigger_serial"] else [])


def seal(ctx, tokenizer) -> dict:
    """Write the only prediction seal and the candidate de-duplication map."""
    inputs = load_inputs(ctx)
    endpoints = read_json(ctx.lock("endpoints"))
    run_id = read_json(ctx.out / "run.json")["run_id"]
    lock_sha = sha_file(ctx.lock("endpoints"))
    arms = required_arms(ctx)
    require(not (ctx.data / "pred" / "raw" / "FIX-S.jsonl").is_file() or "FIX-S" in arms, "HOLD_IMPL", "FIX-S output exists without a trigger")
    out = {"run_id": run_id, "endpoints_lock_sha256": lock_sha, "arms": {}, "requests": 0, "slots": 0}
    derived = {}
    for arm in arms:
        paths = arm_paths(ctx, arm)
        raws = read_jsonl(paths["raw"])
        by_id = {r["request_id"]: r for r in raws}
        require(len(raws) == 57 == len(by_id) and [r["request_id"] for r in raws] == [r["request_id"] for r in inputs], "HOLD_INCOMPLETE", f"{arm}: {len(raws)} rows or order differs")
        endpoint = endpoints["endpoints"][ARM_ENDPOINT[arm]]
        rows = []
        for record in inputs:
            raw = by_id[record["request_id"]]
            require(raw["arm"] == arm and raw["run_id"] == run_id and raw["endpoints_lock_sha256"] == lock_sha, "HOLD_IMPL", f"{arm} provenance")
            require(raw["checkpoint_sha256"] == endpoint["adapter_model_sha256"] and raw["request_input_digest"] == request_digest(record), "HOLD_IMPL", f"{arm} endpoint or input")
            require(raw["mode"] == MODE.get(arm) and raw["steps"] == (STEPS if arm != "AR" else None), "HOLD_IMPL", f"{arm} mode/steps")
            if arm != "AR":
                replay_dlm(tokenizer["illada"], record, raw)
            rows.append(derived_row(ctx, tokenizer["ar" if arm == "AR" else "illada"], record, raw))
        write_jsonl(paths["derived"], rows)
        derived[arm] = rows
        out["arms"][arm] = {
            "n": len(rows), "raw_sha256": sha_file(paths["raw"]), "derived_sha256": sha_file(paths["derived"]),
            "legacy_valid": sum(r["legacy_valid"] for r in rows), "strict_valid": sum(r["strict_valid"] for r in rows),
            "checkpoint_sha256": endpoint["adapter_model_sha256"],
        }
        out["requests"] += len(rows)
        out["slots"] += sum(r["plan"]["n"] for r in rows)
    if "FIX-S" in arms:
        single = [r["request_id"] for r in inputs if r["plan"]["n"] == 1]
        j = {r["request_id"]: r for r in read_jsonl(arm_paths(ctx, "FIX-J")["raw"])}
        s = {r["request_id"]: r for r in read_jsonl(arm_paths(ctx, "FIX-S")["raw"])}
        for rid in single:
            require([x["token_ids"] for x in j[rid]["slots"]] == [x["token_ids"] for x in s[rid]["slots"]] and j[rid]["trace"] == s[rid]["trace"], "HOLD_IMPL", "single-slot joint/serial differ")
        out["single_slot_joint_serial_identical"] = len(single)
        require(all(j[r["request_id"]]["input_sha256"] == s[r["request_id"]]["input_sha256"] for r in inputs), "HOLD_IMPL", "J/S initial canvas")
    require(out["requests"] == (171 if "FIX-S" in arms else 114), "HOLD_INCOMPLETE", f"requests {out['requests']}")
    dedup = []
    for i, record in enumerate(inputs):
        groups: dict = {}
        for arm in arms:
            row = derived[arm][i]
            if row["legacy_valid"]:
                groups.setdefault(csha(row["parsed_items"]), []).append(arm)
        dedup.append({"request_id": record["request_id"], "candidates": [{"items_sha256": k, "arms": v} for k, v in sorted(groups.items())]})
    write_json(ctx.data / "maps" / "dedup.json", dedup)
    out["dedup_sha256"] = sha_file(ctx.data / "maps" / "dedup.json")
    existing = ctx.data / "pred" / "seal.json"
    if existing.is_file():
        require(read_json(existing) == out, "HOLD_DRIFT", "a different seal already exists")
    else:
        write_json(existing, out)
    return out


def verify_pred(ctx, tokenizer) -> dict:
    seal_obj = read_json(ctx.data / "pred" / "seal.json")
    again = {}
    inputs = load_inputs(ctx)
    for arm, info in seal_obj["arms"].items():
        paths = arm_paths(ctx, arm)
        require(sha_file(paths["raw"]) == info["raw_sha256"] and sha_file(paths["derived"]) == info["derived_sha256"], "HOLD_DRIFT", arm)
        raws = {r["request_id"]: r for r in read_jsonl(paths["raw"])}
        rows = [derived_row(ctx, tokenizer["ar" if arm == "AR" else "illada"], record, raws[record["request_id"]]) for record in inputs]
        require(jsonl_bytes(rows) == paths["derived"].read_bytes(), "HOLD_DRIFT", f"{arm} derived rows not reproducible")
        again[arm] = len(rows)
    require(sha_file(ctx.data / "maps" / "dedup.json") == seal_obj["dedup_sha256"], "HOLD_DRIFT", "dedup map")
    return {"status": "PRED_OK", "arms": again, "requests": seal_obj["requests"], "slots": seal_obj["slots"]}


def run_infer(ctx, arm: str, meta: dict, backend_cls) -> dict:
    """GPU worker: load the sealed endpoint and write terminal rows for missing requests only."""
    import torch
    from peft import PeftModel
    from peft.utils import get_peft_model_state_dict

    from gmem.ab_b13.train import state_digest

    endpoints = read_json(ctx.lock("endpoints"))
    name = ARM_ENDPOINT[arm]
    endpoint = endpoints["endpoints"][name]
    adapter_dir = ctx.root / endpoint["adapter_dir"]
    require(sha_file(adapter_dir / "adapter_model.safetensors") == endpoint["adapter_model_sha256"], "HOLD_IMPL", "wrong adapter file")
    if arm == "FIX-S":
        require(read_json(ctx.out / "structural.json")["trigger_serial"], "HOLD_IMPL", "FIX-S without trigger")
    inputs = load_inputs(ctx)
    done = done_requests(ctx, arm)
    pending = [r for r in inputs if r["request_id"] not in done]
    if not pending:
        return {"arm": arm, "completed": len(done), "generated": 0}
    role = "ar" if arm == "AR" else "illada"
    backend = backend_cls(role, str(ctx.model_dir(role)), ctx.cfg["device"]).load()
    backend.model.config.use_cache = False
    model = PeftModel.from_pretrained(backend.model, adapter_dir)
    model.eval()
    backend.model = model
    loaded_digest = state_digest(get_peft_model_state_dict(model).items())
    require(loaded_digest == endpoint["tensors_digest"] and model.active_adapter == "default", "HOLD_IMPL", "active adapter differs from the endpoint")
    run_id = read_json(ctx.out / "run.json")["run_id"]
    lock_sha = sha_file(ctx.lock("endpoints"))
    paths = arm_paths(ctx, arm)
    started = time.monotonic()
    cuda = torch.cuda.is_available()
    generated = 0
    with torch.inference_mode():
        for record in pending:
            if cuda:
                torch.cuda.reset_peak_memory_stats()
            result = ar_generate(backend, record) if arm == "AR" else dlm_generate(backend, record, MODE[arm])
            row = {
                "request_id": record["request_id"], "arm": arm, "run_id": run_id, "endpoints_lock_sha256": lock_sha,
                "request_input_digest": request_digest(record), "attempt": meta["attempt_id"], "checkpoint_sha256": endpoint["adapter_model_sha256"],
                "adapter_tensors_digest": loaded_digest, "plan": record["plan"], "mode": MODE.get(arm), **result,
                "gpu_wall_seconds": round(meta.get("wall_before", 0.0) + time.monotonic() - started, 3),
                "peak_mb": torch.cuda.max_memory_allocated() / 2**20 if cuda else None,
            }
            append_jsonl(paths["raw"], row)
            generated += 1
            # No generated text in logs: predictions stay sealed until review is finished.
            print(f"{arm} {generated}/{len(pending)} sec={result['seconds']:.1f} forwards={result['forwards']}", flush=True)
    return {"arm": arm, "completed": len(done_requests(ctx, arm)), "generated": generated, "adapter_tensors_digest": loaded_digest}
