"""Independent request replay, vocab-row checks and slot decode."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from canvas import empty_fill_ids, payload_from_blind, special_token_strings
from findings import Findings, digest_obj, read_json, read_jsonl, sha256_file

VOCAB = 155136
ROW_BYTES = 620544
BANNED = {0, 1, 5, 6}


def entropy_from_row(row: np.ndarray) -> tuple[int, float]:
    scores = row.astype(np.float64, copy=True)
    for token in BANNED:
        if 0 <= token < scores.size:
            scores[token] = -np.inf
    best = int(np.argmax(scores))
    # ties: smallest legal id
    max_score = scores[best]
    tied = np.flatnonzero(scores == max_score)
    best = int(tied.min())
    finite = np.isfinite(scores)
    shifted = scores[finite] - np.max(scores[finite])
    exp = np.exp(shifted)
    denom = exp.sum()
    probs = exp / denom
    log_z = np.max(scores[finite]) + math.log(denom)
    entropy = float(log_z - np.sum(probs * scores[finite]))
    # H = log(sum(exp(z-max))) - sum(p*(z-max)) wait spec:
    # H=log(sum(exp(z−max)))−sum(p*(z−max))
    entropy = float(math.log(denom) - np.sum(probs * shifted))
    return best, entropy


def check_trajectory(mirror, findings: Findings, tokenizer, inputs: list[dict], derived: dict, public: bool = False) -> dict:
    specials = special_token_strings(tokenizer)
    mix_prompts = mirror.mix_prompts
    requests = []
    rounds = []
    check_rows = []
    slots_out = []
    decoded = {arm: [] for arm in ("TRI", "VAL")}
    counts = {arm: {"requests": 0, "slots": 0, "rounds": 0, "rank": 0, "writes": 0, "cut0": 0, "cut_1_7": 0, "no_eos": 0, "q0_hit": 0, "q0_n": 0} for arm in ("TRI", "VAL")}
    first_commit_rounds = {arm: [] for arm in ("TRI", "VAL")}
    for arm in ("TRI", "VAL"):
        endpoint = read_json(mirror.train_path(arm, "endpoint.json")) if mirror.train_path(arm, "endpoint.json").is_file() else {}
        peft = endpoint.get("peft_digest")
        for seq, record in enumerate(inputs, start=1):
            folder = mirror.pred_dir(arm, seq)
            raw_path = folder / "raw.json"
            trace_path = folder / "trace.jsonl"
            receipt_path = folder / "receipt.json"
            if not receipt_path.is_file():
                findings.add("RECEIPT_MISSING", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/receipt.json", arm=arm, seq=seq, expected="receipt", observed=None)
            if not raw_path.is_file() or not trace_path.is_file():
                findings.add("EMPTY_EVIDENCE", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}", arm=arm, seq=seq, expected="raw+trace", observed={"raw": raw_path.is_file(), "trace": trace_path.is_file()})
                decoded[arm].append({"seq": seq, "request_id": record["request_id"], "texts": [], "cuts": [], "slots": []})
                continue
            raw, raw_err = __import__("findings").try_json(raw_path)
            receipt, rec_err = (__import__("findings").try_json(receipt_path) if receipt_path.is_file() else ({}, None))
            trace, tr_err = __import__("findings").try_jsonl(trace_path)
            if raw_err or rec_err or tr_err:
                findings.add("EMPTY_EVIDENCE", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}", arm=arm, seq=seq, expected="parsable raw/trace/receipt", observed={"raw": raw_err, "receipt": rec_err, "trace": tr_err})
                decoded[arm].append({"seq": seq, "request_id": record["request_id"], "texts": [], "cuts": [], "slots": []})
                continue
            if not isinstance(raw, dict) or not raw or "slots" not in raw:
                findings.add("EMPTY_EVIDENCE", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, expected="raw object", observed=raw if isinstance(raw, dict) else type(raw).__name__)
                decoded[arm].append({"seq": seq, "request_id": record["request_id"], "texts": [], "cuts": [], "slots": []})
                continue
            raw_sha = sha256_file(raw_path)
            trace_sha = sha256_file(trace_path)
            if receipt:
                if receipt.get("raw_sha256") != raw_sha:
                    findings.add("REQUEST_JOIN", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/receipt.json", arm=arm, seq=seq, field="raw_sha256", expected=raw_sha, observed=receipt.get("raw_sha256"))
                if receipt.get("trace_sha256") != trace_sha:
                    findings.add("REQUEST_JOIN", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/receipt.json", arm=arm, seq=seq, field="trace_sha256", expected=trace_sha, observed=receipt.get("trace_sha256"))
                if receipt.get("request_id") != record["request_id"] or raw.get("request_id") != record["request_id"]:
                    findings.add("INPUT_ORDER", "panel", relative_path="B/infer/inputs.jsonl", arm=arm, seq=seq, field="request_id", expected=raw.get("request_id"), observed=record["request_id"])
                    findings.add("REQUEST_JOIN", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, field="request_id", expected=record["request_id"], observed=raw.get("request_id"))
            payload = payload_from_blind(record, specials)
            ids, slots = empty_fill_ids(tokenizer, payload, record["plan"], arm, mix_prompts)
            input_sha = digest_obj(ids)
            if raw.get("input_sha256") != input_sha:
                findings.add("CANVAS_INPUT", "canvas", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, field="input_sha256", expected=input_sha, observed=raw.get("input_sha256"))
            if raw.get("length") != len(ids):
                findings.add("CANVAS_INPUT", "canvas", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, field="length", expected=len(ids), observed=raw.get("length"))
            expect_pos = [[slot[0], slot[-1]] for slot in slots]
            if raw.get("slot_positions") != expect_pos:
                findings.add("CANVAS_INPUT", "canvas", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, field="slot_positions", expected=expect_pos, observed=raw.get("slot_positions"))
            if raw.get("adapter_digest") != peft:
                findings.add("ARM_COLLISION", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, field="adapter_digest", expected=peft, observed=raw.get("adapter_digest"))
            if raw.get("plan") != record["plan"]:
                findings.add("REQUEST_JOIN", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, field="plan", expected=record["plan"], observed=raw.get("plan"))
            if len(trace) != 64:
                findings.add("ROUND_COUNT", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, expected=64, observed=len(trace))
            x = list(ids)
            pool = [pos for slot in slots for pos in slot]
            writes = 0
            first_rounds = [None] * len(slots)
            for step in trace:
                t = step.get("t")
                free = [pos for pos in pool if x[pos] == 5]
                k = (len(free) + 64 - int(t)) // (65 - int(t)) if isinstance(t, int) and 1 <= t <= 64 else None
                x_sha = digest_obj(x)
                if step.get("x_sha256") != x_sha:
                    findings.add("STATE_REBUILD", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="x_sha256", expected=x_sha, observed=step.get("x_sha256"))
                if step.get("forward_index") != t:
                    findings.add("ROUND_COUNT", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="forward_index", expected=t, observed=step.get("forward_index"))
                if step.get("free") != len(free):
                    findings.add("FREE_SET", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="free", expected=len(free), observed=step.get("free"))
                if step.get("k") != k:
                    findings.add("K_RULE", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="k", expected=k, observed=step.get("k"))
                if step.get("nonfinite_count") != 0:
                    findings.add("ROW_ENTROPY", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="nonfinite_count", expected=0, observed=step.get("nonfinite_count"))
                rank = step.get("rank") or []
                counts[arm]["rank"] += len(rank)
                positions = [item[0] for item in rank] if rank and isinstance(rank[0], list) else []
                if sorted(positions) != sorted(free) or len(rank) != len(free):
                    findings.add("FREE_SET", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="rank", expected=sorted(free), observed=sorted(positions))
                parsed = []
                order_ok = True
                prev = None
                for item in rank:
                    if not (isinstance(item, list) and len(item) == 3):
                        findings.add("RANK_ORDER", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="rank", expected="[q,id,entropy_hex]", observed=item)
                        continue
                    q, token, hex_ent = item
                    try:
                        entropy = float.fromhex(hex_ent)
                    except (TypeError, ValueError):
                        entropy = None
                    if not isinstance(token, int) or token < 0 or token >= VOCAB or token in BANNED:
                        findings.add("ILLEGAL_ID", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="id", expected="legal", observed=token)
                    if entropy is None or not math.isfinite(entropy):
                        findings.add("ROW_ENTROPY", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="entropy", expected="finite", observed=hex_ent)
                    key = (entropy if entropy is not None else 0.0, q)
                    if prev is not None and key < prev:
                        order_ok = False
                    prev = key
                    parsed.append((q, token, entropy))
                if not order_ok:
                    findings.add("RANK_ORDER", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="rank_order", expected="entropy,pos ascending", observed="unsorted")
                expect_commits = [[q, token] for q, token, _ent in parsed[: (k or 0)]]
                if step.get("commits") != expect_commits:
                    findings.add("COMMIT_SELECTION", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="commits", expected=expect_commits, observed=step.get("commits"))
                if step.get("check_ids") != [token for _q, token in (step.get("commits") or [])]:
                    findings.add("COMMIT_SELECTION", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="check_ids", expected=[token for _q, token in (step.get("commits") or [])], observed=step.get("check_ids"))
                before = [next((i for i, pos in enumerate(slot) if x[pos] == 2), None) for slot in slots]
                if step.get("eos_before") != before:
                    findings.add("EOS_STATE", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="eos_before", expected=before, observed=step.get("eos_before"))
                y = list(x)
                for pair in step.get("commits") or []:
                    if not (isinstance(pair, list) and len(pair) == 2):
                        continue
                    q, token = pair
                    if not isinstance(q, int) or q < 0 or q >= len(y) or y[q] != 5:
                        findings.add("COMMIT_SELECTION", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="commit_pos", expected="free mask", observed=pair)
                        continue
                    y[q] = token
                    writes += 1
                    for slot_index, slot in enumerate(slots):
                        if q in slot and first_rounds[slot_index] is None:
                            first_rounds[slot_index] = t
                after = [next((i for i, pos in enumerate(slot) if y[pos] == 2), None) for slot in slots]
                if step.get("eos_after") != after:
                    findings.add("EOS_STATE", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="eos_after", expected=after, observed=step.get("eos_after"))
                z_sha = digest_obj(y)
                if step.get("z_sha256") != z_sha:
                    findings.add("STATE_REBUILD", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="z_sha256", expected=z_sha, observed=step.get("z_sha256"))
                check = step.get("check_row") or {}
                q0 = (step.get("commits") or [[None]])[0][0] if step.get("commits") else None
                if check.get("q") != q0:
                    findings.add("CHECK_POSITION", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="check_row.q", expected=q0, observed=check.get("q"))
                row_path = mirror.row_path(arm, seq, t if isinstance(t, int) else 0)
                row_info = {"arm": arm, "seq": seq, "t": t, "q": q0, "available": row_path.is_file()}
                if public:
                    row_info["status"] = "PUBLIC_PARTIAL"
                elif not row_path.is_file():
                    findings.add("ROW_ARGMAX", "trajectory", relative_path=f"W0/rows/{arm}/{seq:03d}/t{int(t):02d}.f32" if isinstance(t, int) else "W0/rows", arm=arm, seq=seq, t=t, expected="f32", observed=None, severity="BLOCKED")
                    row_info["status"] = "UNAVAILABLE"
                else:
                    blob = row_path.read_bytes()
                    sha = sha256_file(row_path)
                    if len(blob) != ROW_BYTES:
                        findings.add("ROW_ARGMAX", "trajectory", relative_path=f"W0/rows/{arm}/{seq:03d}/t{int(t):02d}.f32", arm=arm, seq=seq, t=t, field="size", expected=ROW_BYTES, observed=len(blob))
                    if check.get("sha256") != sha:
                        findings.add("ROW_ARGMAX", "trajectory", relative_path=f"W0/rows/{arm}/{seq:03d}/t{int(t):02d}.f32", arm=arm, seq=seq, t=t, field="sha256", expected=sha, observed=check.get("sha256"))
                    vec = np.frombuffer(blob, dtype="<f4")
                    if vec.size != VOCAB or not np.isfinite(vec).all():
                        findings.add("ROW_ARGMAX", "trajectory", relative_path=f"W0/rows/{arm}/{seq:03d}/t{int(t):02d}.f32", arm=arm, seq=seq, t=t, field="finite", expected=VOCAB, observed=int(vec.size))
                    else:
                        best, entropy = entropy_from_row(vec)
                        rank0 = parsed[0] if parsed else None
                        counts[arm]["q0_n"] += 1
                        if rank0 and rank0[1] == best:
                            counts[arm]["q0_hit"] += 1
                        if rank0 and rank0[1] != best:
                            findings.add("ROW_ARGMAX", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="rank0.id", expected=best, observed=rank0[1])
                        if rank0 and rank0[2] is not None:
                            tol = 2e-5 + 2e-5 * abs(entropy)
                            diff = abs(rank0[2] - entropy)
                            row_info.update({"argmax": best, "entropy": entropy, "rank_entropy": rank0[2], "abs_diff": diff, "tol": tol})
                            if diff > tol:
                                findings.add("ROW_ENTROPY", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/trace.jsonl", arm=arm, seq=seq, t=t, field="rank0.entropy", expected=entropy, observed=rank0[2])
                    row_info["sha256"] = sha
                check_rows.append(row_info)
                rounds.append({"arm": arm, "seq": seq, "t": t, "x_sha256": x_sha, "z_sha256": z_sha, "k": k, "writes": len(step.get("commits") or [])})
                x = y
            counts[arm]["rounds"] += len(trace)
            counts[arm]["writes"] += writes
            raw_slots = raw.get("slots") or []
            texts, cuts, slot_ids = [], [], []
            if any(x[pos] == 5 for pos in pool):
                findings.add("FINAL_IDS", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, expected="no mask", observed="mask remains")
            for slot_index, slot in enumerate(slots):
                ids_slot = [x[pos] for pos in slot]
                recorded = raw_slots[slot_index]["token_ids"] if slot_index < len(raw_slots) and isinstance(raw_slots[slot_index], dict) else None
                if recorded != ids_slot:
                    findings.add("FINAL_IDS", "trajectory", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, slot=slot_index, field="token_ids", expected=digest_obj(ids_slot), observed=None if recorded is None else digest_obj(recorded))
                cut = ids_slot.index(2) if 2 in ids_slot else None
                text = tokenizer.decode(ids_slot if cut is None else ids_slot[:cut], skip_special_tokens=True)
                texts.append(text)
                cuts.append(cut)
                slot_ids.append(ids_slot)
                if cut is None:
                    counts[arm]["no_eos"] += 1
                elif cut == 0:
                    counts[arm]["cut0"] += 1
                elif 1 <= cut <= 7:
                    counts[arm]["cut_1_7"] += 1
                slots_out.append({
                    "arm": arm,
                    "seq": seq,
                    "slot": slot_index,
                    "cut": cut,
                    "text": text,
                    "token_sha256": digest_obj(ids_slot),
                    "all_eos": all(token == 2 for token in ids_slot),
                    "first_commit_round": first_rounds[slot_index],
                })
                if first_rounds[slot_index] is not None:
                    first_commit_rounds[arm].append(first_rounds[slot_index])
            decoded[arm].append({"seq": seq, "request_id": record["request_id"], "texts": texts, "cuts": cuts, "plan": record["plan"], "O": record["O"]})
            counts[arm]["requests"] += 1
            counts[arm]["slots"] += len(slots)
            requests.append({"arm": arm, "seq": seq, "request_id": record["request_id"], "input_sha256": input_sha, "length": len(ids), "n": record["plan"]["n"]})
    derived["requests"] = requests
    derived["rounds"] = rounds
    derived["check_rows"] = check_rows
    derived["slots"] = slots_out
    derived["decoded"] = decoded
    derived["trajectory_counts"] = counts
    derived["first_commit_median"] = {
        arm: (sorted(first_commit_rounds[arm])[len(first_commit_rounds[arm]) // 2] if first_commit_rounds[arm] else None)
        for arm in ("TRI", "VAL")
    }
    return {"counts": counts, "decoded": decoded}
