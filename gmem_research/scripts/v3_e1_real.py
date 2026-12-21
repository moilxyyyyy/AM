"""Real fit canvas, length, and position traces. Raw token traces stay private."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import torch
import yaml

from gmem.experiment.e1_real_v3 import (
    SLOT_COUNTS,
    W,
    fill_request_ids,
    fixed_plan,
    group_hash,
    load_fit_sources,
    main_view,
    measure_fit_requests,
    nearest_length_rows,
    select_fit_groups,
    select_position_rows,
    training_canvas_ids,
)
from gmem.experiment.private_root import require_private_root
from gmem.experiment.train_load_v3 import (
    build_supervision,
    disable_cache,
    enable_checkpointing,
    enable_sdpa,
    run_training_step,
    wrap_lora,
)
from gmem.models.adapters import Backend
from gmem.models.sampler_v3 import schedule
from gmem.state.wire import dumps

STEPS = 32


def ordinary(backend: Backend, token_id: int) -> bool:
    special = set(backend.tokenizer.all_special_ids or [])
    if backend.mask_id is not None:
        special.add(backend.mask_id)
    special.add(backend.eos_id)
    pad = backend.tokenizer.pad_token_id
    if isinstance(pad, int):
        special.add(pad)
    return token_id not in special


def placeholder_id(backend: Backend) -> int:
    for token in range(100, 500):
        if ordinary(backend, token):
            return token
    raise RuntimeError("no ordinary placeholder token")


def choose_row(backend: Backend, row: torch.Tensor):
    scores = row.detach().float().clone()
    banned = set(backend.tokenizer.all_special_ids or [])
    if backend.mask_id is not None:
        banned.add(backend.mask_id)
    for token in banned:
        if token != backend.eos_id and 0 <= token < scores.numel():
            scores[token] = float("-inf")
    log_probs = torch.log_softmax(scores, dim=-1)
    probs = log_probs.exp()
    finite = torch.isfinite(log_probs)
    entropy = float(-(probs[finite] * log_probs[finite]).sum().item())
    best = int(torch.argmax(scores).item())
    return entropy, best


def traced_infill(backend: Backend, ids: list[int], slots: list[list[int]], mode: str) -> dict:
    x = list(ids)
    trace = []
    forwards = 0
    started = time.perf_counter()
    slot_of = {pos: index for index, slot in enumerate(slots) for pos in slot}
    cross_steps = 0
    serial_future_ok = True
    for active, rounds in schedule(len(slots), len(slots[0]), STEPS, mode):
        for left in range(rounds, 0, -1):
            free = [i for j in active for i in slots[j] if x[i] == backend.mask_id]
            if not free:
                break
            logits = backend.aligned_logits(torch.tensor(x, dtype=torch.long))
            forwards += 1
            ranked = [(*choose_row(backend, logits[i]), i) for i in free]
            ranked.sort(key=lambda item: (item[0], item[2]))
            k = (len(free) + left - 1) // left
            changed = []
            for _entropy, token, pos in ranked[:k]:
                if x[pos] != backend.mask_id or token == backend.mask_id:
                    raise RuntimeError("illegal commit")
                x[pos] = token
                changed.append(pos)
            if mode == "serial":
                # Future means slots that have not been reached yet. Completed earlier slots stay filled.
                reached = max(active)
                future = [i for j, slot in enumerate(slots) if j > reached for i in slot]
                if any(x[i] != backend.mask_id for i in future):
                    serial_future_ok = False
            commit_slots = sorted({slot_of[pos] for pos in changed})
            content_commits = [pos for pos in changed if x[pos] != backend.eos_id]
            if len({slot_of[pos] for pos in content_commits}) >= 2:
                cross_steps += 1
            remaining = sum(1 for slot in slots for i in slot if x[i] == backend.mask_id)
            trace.append(
                {
                    "active_slots": list(active),
                    "remaining": remaining,
                    "committed_positions": changed,
                    "commit_slot_counts": {str(slot): sum(1 for pos in changed if slot_of[pos] == slot) for slot in commit_slots},
                    "content_positions": content_commits,
                    "eos_positions": [pos for pos in changed if x[pos] == backend.eos_id],
                }
            )
    leftover = any(x[i] == backend.mask_id for slot in slots for i in slot)
    fixed_ok = all(x[i] == ids[i] for i in range(len(ids)) if ids[i] != backend.mask_id)
    return {
        "ids": x,
        "trace": trace,
        "forwards": forwards,
        "seconds": time.perf_counter() - started,
        "leftover_mask": leftover,
        "fixed_ok": fixed_ok,
        "serial_future_mask_ok": serial_future_ok,
        "cross_slot_steps": cross_steps,
        "steps": len(trace),
    }


def right_context(backend: Backend, ids: list[int], slots: list[list[int]]) -> dict:
    if len(slots) < 2:
        return {"ok": False, "reason": "need_two_slots_for_right_visible_token"}
    left = slots[0][0]
    candidates = [i for i in range(slots[0][-1] + 1, len(ids)) if ordinary(backend, ids[i])]
    if not candidates:
        return {"ok": False, "reason": "no ordinary right-context token"}
    right = candidates[0]
    replacement = next(token for token in range(100, 500) if token != ids[right] and ordinary(backend, token))
    changed = list(ids)
    changed[right] = replacement
    if changed[right] in {backend.mask_id, backend.eos_id, backend.tokenizer.pad_token_id}:
        return {"ok": False, "reason": "replacement_was_special"}
    base = backend.aligned_logits(torch.tensor(ids, dtype=torch.long))[left].float()
    alt = backend.aligned_logits(torch.tensor(changed, dtype=torch.long))[left].float()
    delta = float((base - alt).abs().max().item())
    special = {backend.mask_id, backend.eos_id, backend.tokenizer.pad_token_id}
    return {
        "ok": True,
        "right_context_index": right,
        "right_context_max_abs": delta,
        "right_context_sensitive": delta > 1e-5,
        "changed_mask_eos_pad": any((ids[i] in special) != (changed[i] in special) for i in range(len(ids))),
        "same_length": len(changed) == len(ids),
        "same_mask_count": changed.count(backend.mask_id) == ids.count(backend.mask_id),
        "same_eos_count": changed.count(backend.eos_id) == ids.count(backend.eos_id),
        "perturbed": changed[right] != ids[right],
    }


def canvas_one(backend: Backend, source: dict, gold_row: dict, cap: int) -> dict:
    plan = fixed_plan(source, gold_row)
    rows = []
    raw = []
    ok = True
    for n_slots in SLOT_COUNTS:
        built = fill_request_ids(backend.tokenizer, source, plan, n_slots, backend.mask_id)
        if built["token_count"] > cap:
            rows.append({"n_slots": n_slots, "ok": False, "reason": "overflow", "token_count": built["token_count"]})
            ok = False
            continue
        init_mask = all(built["ids"][i] == backend.mask_id for slot in built["slots"] for i in slot)
        overlap = len({i for slot in built["slots"] for i in slot}) != sum(len(slot) for slot in built["slots"])
        joint = traced_infill(backend, built["ids"], built["slots"], "joint")
        serial = traced_infill(backend, built["ids"], built["slots"], "serial")
        n1_equal = True
        if n_slots == 1:
            n1_equal = joint["ids"] == serial["ids"]
        right = right_context(backend, built["ids"], built["slots"])
        item_ok = (
            init_mask
            and not overlap
            and joint["fixed_ok"]
            and serial["fixed_ok"]
            and not joint["leftover_mask"]
            and not serial["leftover_mask"]
            and serial["serial_future_mask_ok"]
            and n1_equal
            and (n_slots == 1 or (right.get("ok") and right.get("right_context_sensitive") and right.get("perturbed")))
        )
        ok = ok and item_ok
        rows.append(
            {
                "n_slots": n_slots,
                "ok": item_ok,
                "token_count": built["token_count"],
                "input_sha256": built["input_sha256"],
                "init_mask": init_mask,
                "overlap": overlap,
                "joint_forwards": joint["forwards"],
                "serial_forwards": serial["forwards"],
                "joint_seconds": joint["seconds"],
                "serial_seconds": serial["seconds"],
                "n1_joint_equals_serial": n1_equal,
                "serial_future_mask_ok": serial["serial_future_mask_ok"],
                "cross_slot_step_ratio": (joint["cross_slot_steps"] / joint["steps"]) if joint["steps"] else 0.0,
                "right_context": {k: right[k] for k in right if k != "reason" or not right.get("ok")},
            }
        )
        raw.append(
            {
                "n_slots": n_slots,
                "input_ids": built["ids"],
                "joint": joint,
                "serial": serial,
                "slots": built["slots"],
                "right_context": right,
            }
        )
    return {"ok": ok, "rows": rows, "raw": raw, "plan_n": plan["n"], "view": main_view(source)["kind"]}


def length_forward(backend: Backend, ids: list[int]) -> dict:
    if backend.tokenizer.eos_token_id in ids and len(set(ids)) <= 3:
        raise RuntimeError("length probe refused EOS/PAD filler")
    tensor = torch.tensor(ids, dtype=torch.long, device=backend.device)
    backend.model.eval()
    torch.cuda.reset_peak_memory_stats(backend.device)
    torch.cuda.synchronize(backend.device)
    started = time.perf_counter()
    oom = False
    finite = False
    try:
        logits = backend.raw_logits(tensor)
        finite = bool(torch.isfinite(logits.float()).all().item())
        del logits
    except torch.cuda.OutOfMemoryError:
        oom = True
        torch.cuda.empty_cache()
    torch.cuda.synchronize(backend.device)
    return {
        "token_count": len(ids),
        "input_sha256": hashlib.sha256(dumps(ids).encode("utf-8")).hexdigest(),
        "seconds": time.perf_counter() - started,
        "forwards": 0 if oom else 1,
        "peak_allocated_mb": torch.cuda.max_memory_allocated(backend.device) / 1024 / 1024,
        "peak_reserved_mb": torch.cuda.max_memory_reserved(backend.device) / 1024 / 1024,
        "finite": finite,
        "oom": oom,
        "filled_with_eos_or_pad": False,
    }


def prepare_training_model(backend: Backend):
    disable_cache(backend.model)
    wrapped = wrap_lora(backend.model)
    disable_cache(wrapped)
    ckpt = enable_checkpointing(wrapped)
    sdpa = enable_sdpa(wrapped)
    if not ckpt.get("enabled"):
        raise RuntimeError(f"gradient checkpointing could not be enabled: {ckpt}")
    backend.model = wrapped
    return {"checkpointing": ckpt, "sdpa": sdpa}


def length_backward(backend: Backend, ids: list[int], slots: list[list[int]]) -> dict:
    supervision = build_supervision(ids, slots, backend.eos_id, W)
    result = run_training_step(
        backend.model,
        ids,
        supervision,
        backend.role,
        chunked=True,
        selected_lm_head=True,
        backward=True,
    )
    grads = result.get("grads") or {}
    ok = (
        not result["oom"]
        and result.get("loss_finite")
        and result.get("backwards") == 1
        and grads.get("finite")
        and grads.get("nonzero")
    )
    result["backward_ok"] = bool(ok)
    result["technical_only"] = True
    result["gold_used"] = False
    return result


def resolve_run_dir(raw: str) -> Path:
    path = Path(raw)
    if path.is_absolute() or str(path).startswith("runs/"):
        return path
    return Path("runs") / raw


def write_trace(path: Path, payload: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", required=True, choices=["ar", "illada", "dream"])
    parser.add_argument("--device", required=True)
    parser.add_argument("--config", default="configs/v3/base.yaml")
    parser.add_argument("--run", required=True)
    parser.add_argument("--part", default="all", choices=["all", "lengths"])
    args = parser.parse_args()
    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    run_dir = resolve_run_dir(args.run)
    private = require_private_root(config, run_dir.name, create=True)
    model_key = {"ar": "qwen", "illada": "illada", "dream": "dream"}[args.role]
    backend = Backend(args.role, config["paths"][model_key], args.device).load()
    cap = 2048 if args.role == "dream" else 8192
    sources, gold = load_fit_sources(config)
    measured = measure_fit_requests(backend.tokenizer, sources, gold, backend.mask_id)
    if cap >= 8192:
        selectable = measured
    else:
        source_by_uid = {row["uid"]: row for row in sources}
        selectable = []
        for row in measured:
            source = source_by_uid[row["uid"]]
            plan = fixed_plan(source, gold[source["uid"]])
            six = fill_request_ids(backend.tokenizer, source, plan, 6, backend.mask_id)
            if six["token_count"] <= cap:
                selectable.append(row)
    selected = select_fit_groups(selectable, 8)
    by_uid = {row["uid"]: row for row in sources}

    canvas_public = []
    canvas_raw = []
    public_path = run_dir / "E1" / f"real_{args.role}.json"
    previous = json.loads(public_path.read_text(encoding="utf-8")) if public_path.is_file() else {}
    if args.part == "lengths":
        canvas_summary = previous.get("canvas", {"ok": True, "skipped": "lengths-only rerun", "real_fit": True})
    elif backend.mask_id is None:
        canvas_summary = {"ok": True, "skipped": "AR does not use MASK slots", "role": "ar", "real_fit": True}
    else:
        canvas_ok = True
        overflow = 0
        for chosen in selected:
            source = by_uid[chosen["uid"]]
            result = canvas_one(backend, source, gold[source["uid"]], cap)
            canvas_ok = canvas_ok and result["ok"]
            overflow += sum(1 for row in result["rows"] if row.get("reason") == "overflow")
            canvas_public.append(
                {
                    "group_hash": group_hash(source["group_key"]),
                    "task": source["task"],
                    "token_count": chosen["token_count"],
                    "ok": result["ok"],
                    "rows": result["rows"],
                }
            )
            canvas_raw.append({"uid": source["uid"], "group_key": source["group_key"], "result": result})
        canvas_summary = {
            "ok": canvas_ok,
            "real_fit": True,
            "technical_only": False,
            "n_groups": len(selected),
            "n_unique_groups": len({item["group_hash"] for item in canvas_public}),
            "overflow_rows": overflow,
            "slot_counts": list(SLOT_COUNTS),
            "width": W,
            "steps": STEPS,
            "groups": canvas_public,
        }

    fill_id = placeholder_id(backend)
    length_pick = nearest_length_rows(measured)
    prepared = []
    source_by_uid = by_uid
    for item in length_pick["chosen"]:
        source = source_by_uid[item["uid"]]
        plan = fixed_plan(source, gold[source["uid"]])
        n_slots = min(6, max(1, plan["n"]))
        built = fill_request_ids(backend.tokenizer, source, plan, n_slots, backend.mask_id)
        train_built = training_canvas_ids(backend.tokenizer, source, plan, n_slots, backend.mask_id, fill_id)
        two_slot = None
        if backend.mask_id is not None and built["token_count"] <= cap:
            two = fill_request_ids(backend.tokenizer, source, plan, 2, backend.mask_id)
            if two["token_count"] <= cap:
                traced_two = traced_infill(backend, two["ids"], two["slots"], "joint")
                two_slot = {"forwards": traced_two["forwards"], "seconds": traced_two["seconds"], "leftover_mask": traced_two["leftover_mask"]}
        prepared.append({"item": item, "source": source, "plan": plan, "built": built, "train_built": train_built, "two_slot": two_slot})

    train_meta = prepare_training_model(backend)
    length_rows = []
    length_raw = []
    fail_count = 0
    oom_count = 0
    for packed in prepared:
        item = packed["item"]
        built = packed["built"]
        train_built = packed["train_built"]
        two_slot = packed["two_slot"]
        source = packed["source"]
        if built["token_count"] > cap or item["target"] > cap:
            length_rows.append({"target": item["target"], "ok": item["target"] > cap, "reason": "exceeds_model_cap", "token_count": built["token_count"], "required_for_role": item["target"] <= cap})
            continue
        traced = length_forward(backend, built["ids"])
        backward_ids = train_built["ids"] if train_built["token_count"] <= cap else built["ids"]
        backward_slots = train_built["slots"] if train_built["token_count"] <= cap else []
        if not backward_slots:
            # Keep a single synthetic supervised span if the training canvas exceeds cap.
            backward_slots = [list(range(max(1, len(backward_ids) - W), len(backward_ids)))]
        backward = length_backward(backend, backward_ids, backward_slots)
        row_ok = traced["finite"] and not traced["oom"] and backward.get("backward_ok")
        if not row_ok:
            fail_count += 1
        if traced["oom"] or backward.get("oom"):
            oom_count += 1
        length_rows.append(
            {
                "target": item["target"],
                "token_count": traced["token_count"],
                "train_token_count": len(backward_ids),
                "input_sha256": traced["input_sha256"],
                "train_input_sha256": hashlib.sha256(dumps(backward_ids).encode("utf-8")).hexdigest(),
                "seconds": traced["seconds"] + backward.get("seconds", 0.0),
                "forwards": traced["forwards"],
                "backwards": backward.get("backwards", 0),
                "peak_allocated_mb": max(traced["peak_allocated_mb"], backward.get("peak_allocated_mb") or 0.0),
                "peak_reserved_mb": max(traced["peak_reserved_mb"], backward.get("peak_reserved_mb") or 0.0),
                "finite": traced["finite"],
                "oom": traced["oom"],
                "filled_with_eos_or_pad": False,
                "two_slot": two_slot,
                "ok": traced["finite"] and not traced["oom"],
                "backward_ok": bool(backward.get("backward_ok")),
                "backward_oom": bool(backward.get("oom")),
                "loss_finite": backward.get("loss_finite"),
                "grads": backward.get("grads"),
                "loss_impl": backward.get("loss_impl"),
                "technical_only_backward": True,
            }
        )
        length_raw.append({"uid": source["uid"], "ids": built["ids"], "train_ids": backward_ids, "trace": traced, "backward": {k: backward[k] for k in backward if k != "grads"}})

    positions = []
    fit_cap_uids = {row["uid"] for row in measured if row["token_count"] <= cap}
    backend.model.eval()
    for label, source in select_position_rows(sources, fit_cap_uids).items():
        plan = fixed_plan(source, gold[source["uid"]])
        built = fill_request_ids(backend.tokenizer, source, plan, min(6, max(1, plan["n"])), backend.mask_id)
        if built["token_count"] > cap:
            positions.append({"bin": label, "ok": False, "reason": "exceeds_model_cap", "token_count": built["token_count"]})
            continue
        traced = length_forward(backend, built["ids"])
        positions.append(
            {
                "bin": label,
                "token_count": traced["token_count"],
                "input_sha256": traced["input_sha256"],
                "finite": traced["finite"],
                "oom": traced["oom"],
                "gold_recovery_scored": False,
                "note": "G0 is not PASS; this is a technical position trace without label scoring",
                "ok": traced["finite"] and not traced["oom"],
            }
        )

    longest = length_pick["longest"]
    required_rows = [row for row in length_rows if row.get("required_for_role", True)]
    length_summary = {
        "ok": bool(required_rows) and all(row.get("ok") and row.get("backward_ok") for row in required_rows) and all(row.get("ok") for row in positions),
        "real_fit": True,
        "technical_only": False,
        "filled_with_eos_or_pad": False,
        "cap": cap,
        "longest_token_count": None if longest is None else longest["token_count"],
        "near_8k_natural_sample": bool(longest and longest["token_count"] >= 7000),
        "rows": length_rows,
        "positions": positions,
        "n_measured": len(measured),
        "fail_count": fail_count,
        "oom_count": oom_count,
        "training_runtime": train_meta,
    }

    private_e1 = private / "e1"
    private_e1.mkdir(parents=True, exist_ok=True)
    canvas_sha = previous.get("canvas_trace_sha256")
    if args.part != "lengths" and canvas_raw:
        canvas_sha = write_trace(private_e1 / f"canvas_trace_{args.role}.json", {"role": args.role, "canvas": canvas_raw})
    elif args.part != "lengths" and backend.mask_id is None:
        canvas_sha = write_trace(private_e1 / f"canvas_trace_{args.role}.json", {"role": args.role, "canvas": [], "skipped": "AR does not use MASK slots"})
    length_sha = write_trace(private_e1 / f"length_trace_{args.role}.json", {"role": args.role, "lengths": length_raw})
    canvas_summary["canvas_trace_sha256"] = canvas_sha
    length_summary["length_trace_sha256"] = length_sha
    public = {
        "role": args.role,
        "canvas": canvas_summary,
        "lengths": length_summary,
        "canvas_trace_sha256": canvas_sha,
        "length_trace_sha256": length_sha,
        "raw_trace_sha256": length_sha,
    }
    out = run_dir / "E1" / f"real_{args.role}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(public, indent=2), encoding="utf-8")
    print(json.dumps({"role": args.role, "canvas_ok": canvas_summary.get("ok"), "lengths_ok": length_summary.get("ok"), "longest": length_summary["longest_token_count"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
