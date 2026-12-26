"""A1: full three-epoch replay of the shared table through old, fixed and oracle paths."""

from __future__ import annotations

import copy
import csv
import io
from collections import Counter, defaultdict

from gmem.ab.noise import apply_dlm_noise_fixed, validate_canvas
from gmem.ab.oracle import FUTURE, judge
from gmem.ab.panel import digest, epoch_orders
from gmem.ab.source import special_ids
from gmem.experiment.h_explore_canvas import build_example
from gmem.experiment.h_explore_loss import apply_dlm_noise, example_loss, row_rng

GROUP_FIELDS = ("epoch", "mode", "n_slots", "serial")
SUM_FIELDS = (
    "restored_content", "restored_first_eos", "restored_tail", "n_P", "n_M", "unmasked_content",
    "unmasked_first_eos", "unmasked_tail", "active_diff", "unexpected_diff", "missing_diff", "future_leaks",
)


def slot_parts(example: dict, hole: list[int], eos_id: int) -> tuple[list[int], int, list[int]]:
    first = next(i for i, pos in enumerate(hole) if example["truth"][pos] == eos_id)
    return hole[:first], hole[first], hole[first + 1 :]


def exposure_record(example: dict, mask_id: int, eos_id: int, cfg: dict, make_rng) -> tuple[dict, dict]:
    """Run old, fixed and oracle on one exposure and classify every position."""
    before = digest(example)
    frozen = copy.deepcopy(example)
    rng_old, rng_new, rng_oracle = make_rng(), make_rng(), make_rng()
    if not (rng_old.getstate() == rng_new.getstate() == rng_oracle.getstate()):
        raise RuntimeError("RNG start states differ")
    old = apply_dlm_noise(example, mask_id, rng_old, cfg)
    new = apply_dlm_noise_fixed(example, mask_id, rng_new, cfg)
    want = judge(example, rng_oracle, mask_id, cfg)
    rng_equal = rng_old.getstate() == rng_new.getstate() == rng_oracle.getstate()

    pool, masked = want["pool"], want["masked"]
    diff = {p for p, (a, b) in enumerate(zip(old["ids"], new["ids"])) if a != b}
    expected_diff = set() if new["serial"] else set(pool - masked)
    content, first_eos, tail = set(), set(), set()
    slot_content_restored = 0
    for hole in example["holes"]:
        c, e, t = slot_parts(example, hole, eos_id)
        content.update(c)
        first_eos.add(e)
        tail.update(t)
        slot_content_restored += bool(diff & set(c))
    future = [p for p, role in enumerate(want["roles"]) if role == FUTURE]
    record = {
        "n_slots": len(example["holes"]),
        "serial": new["serial"],
        "current_slot": new["current_slot"],
        "forced_full": new["forced_full"],
        "realized_full": masked == pool,
        "is_partial": masked != pool,
        "n_P": len(pool),
        "n_M": len(masked),
        "unmasked_content": len((pool - masked) & content),
        "unmasked_first_eos": len((pool - masked) & first_eos),
        "unmasked_tail": len((pool - masked) & tail),
        "visible_content_old": sum(1 for p in pool & content if old["ids"][p] == example["truth"][p]),
        "visible_content_fixed": sum(1 for p in pool & content if new["ids"][p] == example["truth"][p]),
        "visible_tail_old": sum(1 for p in pool & (first_eos | tail) if old["ids"][p] == example["truth"][p]),
        "visible_tail_fixed": sum(1 for p in pool & (first_eos | tail) if new["ids"][p] == example["truth"][p]),
        "future_leaks": sum(1 for p in future if new["ids"][p] != mask_id),
        "n_active": new["n_active"],
        "n_diff": len(diff),
        "restored_content": len(diff & content),
        "restored_first_eos": len(diff & first_eos),
        "restored_tail": len(diff & tail),
        "slots_with_restored_content": slot_content_restored,
        "unexpected_diff": len(diff - expected_diff),
        "missing_diff": len(expected_diff - diff),
        "active_diff": sum(a != b for a, b in zip(old["active"], new["active"])),
        "fixed_equals_expected": new["ids"] == want["ids"] and new["active"] == want["active"] and new["current_slot"] == want["current"] and new["forced_full"] == want["forced_full"],
        "old_matches_fixed_metadata": all(old[k] == new[k] for k in ("serial", "current_slot", "forced_full", "n_active")),
        "rng_end_equal": rng_equal,
        "example_unmodified": before == digest(example) and frozen == example,
        "old_ids_sha256": digest(old["ids"]),
        "fixed_ids_sha256": digest(new["ids"]),
        "expected_ids_sha256": digest(want["ids"]),
        "truth_sha256": digest(example["truth"]),
        "active_sha256": digest([int(x) for x in new["active"]]),
    }
    return record, {"old": old, "new": new, "want": want}


def witness_category(record: dict, mode: str) -> str:
    if record["serial"]:
        return "FILL_serial"
    if mode != "FILL":
        return mode
    return "FILL_joint_multi" if record["n_slots"] > 1 else "FILL_single"


def witness_payload(example: dict, record: dict, runs: dict, meta: dict) -> dict:
    old, new, want = runs["old"], runs["new"], runs["want"]
    positions = [p for p, (a, b) in enumerate(zip(old["ids"], new["ids"])) if a != b]
    if record["serial"]:
        positions = sorted(p for hole in example["holes"] for p in hole)
    offset = {p: (k, i) for k, hole in enumerate(example["holes"]) for i, p in enumerate(hole)}
    return {
        **meta,
        "holes": [[hole[0], hole[-1]] for hole in example["holes"]],
        "positions": [
            {
                "abs": p, "slot": offset[p][0], "offset": offset[p][1], "role": want["roles"][p],
                "truth": example["truth"][p], "expected": want["ids"][p], "old": old["ids"][p], "fixed": new["ids"][p],
                "active": bool(new["active"][p]),
            }
            for p in positions
        ],
    }


def spy_check(example: dict, noisy: dict) -> dict:
    """Run the historical ``example_loss`` with a tiny CPU model and capture its input."""
    import torch

    vocab = max(max(example["truth"]), max(noisy["ids"])) + 1

    class Out:
        def __init__(self, hidden):
            self.hidden_states = (hidden,)
            self.logits = None

    class Spy(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.head = torch.nn.Linear(2, vocab, bias=False)
            self.seen = None

        def get_output_embeddings(self):
            return self.head

        def forward(self, input_ids, output_hidden_states=True, use_cache=False):
            self.seen = input_ids[0].tolist()
            return Out(torch.zeros(1, input_ids.shape[1], 2))

    model = Spy()
    with torch.no_grad():
        _loss, meta = example_loss(model, example, "illada", noisy)
    return {"input_matches_noisy_ids": model.seen == noisy["ids"], "n_loss_positions": meta["n_loss_positions"], "input_sha256": digest(model.seen)}


def audit_mask(rows: list[dict], sources: dict, tokenizer, cfg: dict) -> dict:
    eos_id, mask_id = special_ids(tokenizer, "illada")
    canvases: dict[int, dict] = {}
    records, witnesses, spies, tokens = [], {}, {}, []
    for epoch, order in enumerate(epoch_orders(len(rows))):
        cumulative = 0
        for place, index in enumerate(order):
            row = rows[index]
            if index not in canvases:
                canvases[index] = build_example(tokenizer, sources[row["uid"]], row, "illada", eos_id, mask_id)
                validate_canvas(canvases[index], mask_id, eos_id, cfg)
            example = canvases[index]
            record, runs = exposure_record(example, mask_id, eos_id, cfg, lambda: row_rng(42, epoch, row["uid"], "H", row["mode"], 0))
            record = {"row_id": f"r{index:04d}-{row['mode']}", "uid": row["uid"], "epoch": epoch, "row_index": index, "order_in_epoch": place, "mode": row["mode"], **record}
            records.append(record)
            cumulative += record["n_active"]
            if place % 16 == 15 or place == len(order) - 1:
                tokens.append({"epoch": epoch, "cursor": place - place % 16, "effective_tokens": cumulative})
            category = witness_category(record, row["mode"])
            if category not in witnesses and (record["n_diff"] or record["serial"]):
                meta = {k: record[k] for k in ("row_id", "uid", "epoch", "row_index", "mode", "n_slots", "serial", "current_slot")}
                witnesses[category] = witness_payload(example, record, runs, meta)
                spies[category] = spy_check(example, runs["new"])
    return {"records": records, "witnesses": witnesses, "spies": spies, "tokens": tokens}


def aggregate(records: list[dict], keys: tuple[str, ...]) -> list[dict]:
    groups = defaultdict(list)
    for record in records:
        groups[tuple(record[k] for k in keys)].append(record)
    out = []
    for key in sorted(groups, key=lambda k: tuple(str(x) for x in k)):
        part = groups[key]
        row = dict(zip(keys, key))
        row["exposures"] = len(part)
        row["affected"] = sum(1 for r in part if r["n_diff"])
        row["affected_ratio"] = row["affected"] / len(part)
        row["content_restored_exposures"] = sum(1 for r in part if r["restored_content"])
        row["only_eos_restored_exposures"] = sum(1 for r in part if r["n_diff"] and not r["restored_content"])
        row["ge2_slots_content_restored"] = sum(1 for r in part if r["slots_with_restored_content"] >= 2)
        row["forced_full"] = sum(r["forced_full"] for r in part)
        row["realized_full"] = sum(r["realized_full"] for r in part)
        row["partial"] = sum(r["is_partial"] for r in part)
        for name in SUM_FIELDS:
            row[name] = sum(r[name] for r in part)
        row["rng_diff_exposures"] = sum(1 for r in part if not r["rng_end_equal"])
        row["fixed_mismatch_exposures"] = sum(1 for r in part if not r["fixed_equals_expected"])
        out.append(row)
    return out


def to_csv(rows: list[dict]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def summarize(result: dict, metrics: list[dict]) -> dict:
    records = result["records"]
    total = aggregate([{**r, "all": "ALL"} for r in records], ("all",))[0]
    by_mode = aggregate(records, ("mode",))
    logged = {(m["epoch"], m["cursor"]): m["effective_tokens"] for m in metrics}
    token_mismatch = [t for t in result["tokens"] if logged.get((t["epoch"], t["cursor"])) != t["effective_tokens"]]
    invariants = {
        "exposures": len(records),
        "fixed_equals_oracle": sum(r["fixed_equals_expected"] for r in records),
        "unexpected_diff_positions": total["unexpected_diff"],
        "missing_diff_positions": total["missing_diff"],
        "future_leaks": total["future_leaks"],
        "active_diff_positions": total["active_diff"],
        "rng_diff_exposures": total["rng_diff_exposures"],
        "metadata_mismatch_exposures": sum(1 for r in records if not r["old_matches_fixed_metadata"]),
        "example_modified_exposures": sum(1 for r in records if not r["example_unmodified"]),
    }
    witnesses_by_mode = {m["mode"]: m["affected"] for m in by_mode}
    ok = (
        invariants["fixed_equals_oracle"] == len(records)
        and not any(v for k, v in invariants.items() if k not in ("exposures", "fixed_equals_oracle"))
        and all(s["input_matches_noisy_ids"] for s in result["spies"].values())
    )
    reproduced = all(witnesses_by_mode.get(mode, 0) > 0 for mode in ("FULL", "PLAN", "FILL"))
    status = "A1_PASS" if ok and reproduced else ("STOP_NO_REPRO" if ok else "HOLD_MASK")
    chain_ok = not token_mismatch and len(result["tokens"]) == len(logged) == 174
    return {
        "status": status,
        "evidence_level": ("RUN_CONSISTENT" if chain_ok else "SOURCE_REPRODUCED") if status == "A1_PASS" else "NOT_ESTABLISHED",
        "input_confirmed": False,
        "invariants": invariants,
        "total": total,
        "by_mode": by_mode,
        "by_mode_serial": aggregate(records, ("mode", "serial")),
        "token_chain": {"steps": len(result["tokens"]), "logged_steps": len(logged), "mismatches": len(token_mismatch)},
        "witness_categories": sorted(result["witnesses"]),
        "spy": result["spies"],
    }
