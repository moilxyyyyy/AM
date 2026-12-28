"""Independent C-stage verifier. Run with python -I. Does not import gmem."""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path("/data/lxy/agent_memory")
BASE = "abfe4007eb05b4be814be7edc1dfa706500f7f30"
SHORT = {"user", "user is", "user has"}


class Fail(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Fail(msg)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(obj):
    return hashlib.sha256(dumps(obj).encode()).hexdigest()


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def first_value(text):
    if not isinstance(text, str) or not text.startswith('["'):
        return ""
    try:
        value, _ = json.JSONDecoder().raw_decode(text, 1)
    except ValueError:
        return ""
    if not isinstance(value, str):
        return ""
    value = norm(value)
    return value if any(c.isalnum() for c in value) and value not in SHORT else ""


def overlap(a, b):
    x = Counter(re.findall(r"[^\W_]+", a))
    y = Counter(re.findall(r"[^\W_]+", b))
    return 2 * sum((x & y).values()) / max(1, sum(x.values()) + sum(y.values()))


def source_L(texts, old, plan, gold):
    n = plan["n"]
    values = [first_value(t) for t in texts]
    keep = {norm(z[0]) for j, z in enumerate(old) if j not in plan["drop"]}
    clean = [v if v and v not in keep and v not in values[:j] else "" for j, v in enumerate(values)]
    ref = [norm(z[0]) for z in gold]
    best = None
    best_perm = None
    # recursive permutation, first lexicographic maximum
    def walk(prefix, used):
        nonlocal best, best_perm
        if len(prefix) == n:
            score = sum(overlap(clean[j], ref[prefix[j]]) for j in range(n)) / n
            key = tuple(prefix)
            if best is None or score > best + 0 or (score == best and key < best_perm):
                best, best_perm = score, key
            return
        for i in range(n):
            if i not in used:
                walk(prefix + [i], used | {i})
    walk([], set())
    return best, list(best_perm), values, clean


def escape(text, specials):
    escaped = text.replace("<", "\\u003c").replace(">", "\\u003e")
    for token in specials:
        if token and token in escaped:
            escaped = escaped.replace(token, "\\u%04x" % ord(token[0]) + token[1:])
    return escaped


def old_canvas(tok, record):
    common = (ROOT / "gmem_research/prompts/v3/common.txt").read_text()
    fill = (ROOT / "gmem_research/prompts/v3/fill.txt").read_text()
    specials = [t for t in (tok.all_special_tokens or []) if t]
    payload = escape(dumps({"O": record["O"], "H": record["H"], "N": record["N"], "D": []}), specials)
    content = common + "\n\nTASK=T2 MODE=FILL\n" + fill + "\nDATA\n" + payload
    kwargs = {"tokenize": True, "add_generation_prompt": True}
    ids = tok.apply_chat_template([{"role": "user", "content": content}], **kwargs)
    if hasattr(ids, "tolist"):
        ids = ids.tolist()
    if isinstance(ids, dict):
        ids = ids["input_ids"]
    if ids and isinstance(ids[0], list):
        ids = ids[0]
    ids = [int(x) for x in ids]
    plan = dumps({"drop": list(record["plan"]["drop"]), "n": int(record["plan"]["n"])})
    ids += tok.encode("PLAN\n", add_special_tokens=False)
    ids += tok.encode(plan, add_special_tokens=False)
    slots = []
    for j in range(record["plan"]["n"]):
        ids += tok.encode(f"\nSLOT {j}\n", add_special_tokens=False)
        start = len(ids)
        ids += [5] * 96
        slots.append(list(range(start, start + 96)))
    return ids, slots


def check_archive():
    zpath = ROOT / "gmem_research/runs/fixv3_fo_matched_01/delivery/FIXV3_PProbeCloseout_FO_Review_01.zip"
    need(sha_file(zpath) == "f774cc99684eddef9c195b48328fd056dd2fc660379b89f4cc33ef8ff0cf7197", "zip sha")
    man = (ROOT / "gmem_research/runs/fixv3_fo_matched_01/delivery/manifest.sha256").read_text().splitlines()
    need(len(man) == 311, "manifest count")
    same = diff = 0
    with zipfile.ZipFile(zpath) as zf:
        need(len(zf.namelist()) == len(set(zf.namelist())) == 313 and zf.testzip() is None, "zip members")
        need(all(".." not in n and not n.startswith("/") for n in zf.namelist()), "zip path")
        import subprocess
        for line in man:
            digest_hex, rel = line.split("  ", 1)
            data = zf.read(rel)
            need(hashlib.sha256(data).hexdigest() == digest_hex, rel)
            blob = subprocess.check_output(["git", "-C", str(ROOT), "cat-file", "-p", f"{BASE}:{rel}"])
            if blob == data:
                same += 1
            else:
                diff += 1
                need(rel == "gmem_research/runs/fixv3_fo_matched_01/status.json", "unexpected diff")
    need((same, diff) == (310, 1), f"archive {same} {diff}")
    proto = ROOT / "gmem_research/runs/fixv3_fo_matched_01/locks/protocol.json"
    need(sha_file(proto) == "f2882da560624f1762d29497735df99b02c1f34e91f6c3018f9c298cd6ab4e6a", "protocol")
    need(len(json.loads(proto.read_text())["files"]) == 24, "protocol files")
    return {"same": same, "diff": diff, "members": 313}


def check_train():
    root = ROOT / "experiment_artifacts/fixv3_fo_matched_01/train"
    out = {}
    for arm, n, active in (("MIX", 2778, 543375), ("FO", 924, 99520)):
        exp = [json.loads(l) for l in (root / arm / "exposures.jsonl").read_text().splitlines() if l]
        steps = [json.loads(l) for l in (root / arm / "steps.jsonl").read_text().splitlines() if l]
        need(len(exp) == n and len(steps) == 174, f"{arm} counts")
        need(sum(r["n_active"] for r in exp) == active, f"{arm} active")
        need(steps[-1]["lr"] == 0.0 and steps[-1]["before"] == steps[-1]["after"], f"{arm} last step")
        out[arm] = exp
    mix = {(r["e"], r["o"], r["i"]): r for r in out["MIX"] if r["mode"] == "FILL"}
    fo = {(r["e"], r["o"], r["i"]): r for r in out["FO"]}
    need(set(mix) == set(fo) and len(fo) == 924, "shared keys")
    for key, row in fo.items():
        other = mix[key]
        for field in ("drop_seed", "input_sha256", "active_sha256", "n_active", "denom", "weight", "rng_before"):
            need(row[field] == other[field], f"shared {field} {key}")
    step1 = [r for r in out["FO"] if r["step"] == 1]
    need(len(step1) == 5, "first fill")
    for row in step1:
        other = mix[(row["e"], row["o"], row["i"])]
        need(row["loss"] == other["loss"], "first fill loss")
    return {"MIX": 2778, "FO": 924, "shared": 924}


def check_endpoints():
    import torch
    from safetensors.torch import load_file
    expect = {
        "MIX": "9d5705ef06ac529316830706bd8a18236d32f2b4cb4d55348d2e2d83cdaee11c",
        "FO": "393924696918d24914ad89b789e97e2191e84a5a3d39885a8818f1089828b6c6",
    }
    got = {}
    for arm, want in expect.items():
        folder = ROOT / f".local_runs/fixv3_fo_matched_01/train/{arm}/adapter"
        need((folder / "adapter_model.safetensors").is_file(), f"missing {arm}")
        tensors = load_file(str(folder / "adapter_model.safetensors"))
        need(len(tensors) == 448, f"{arm} tensors")
        h = hashlib.sha256()
        for name, tensor in sorted(tensors.items()):
            need(torch.isfinite(tensor.float()).all().item(), f"{arm} finite")
            raw = tensor.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes() if tensor.dim() else tensor.detach().cpu().reshape(1).view(torch.uint8).numpy().tobytes()
            h.update(name.encode())
            h.update(raw)
        digest_hex = h.hexdigest()
        need(digest_hex == want, f"{arm} digest {digest_hex}")
        endpoint = json.loads((ROOT / f"experiment_artifacts/fixv3_fo_matched_01/train/{arm}/endpoint.json").read_text())
        need(endpoint["peft_digest"] == want, f"{arm} endpoint")
        got[arm] = {"peft_digest": digest_hex, "file_sha256": sha_file(folder / "adapter_model.safetensors"), "tensors": 448}
    need(got["MIX"]["peft_digest"] != got["FO"]["peft_digest"], "endpoints differ")
    return got


def replay_and_score(tok):
    inputs = [json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl").read_text().splitlines() if l]
    gold = {json.loads(l)["request_id"]: json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/score/gold.jsonl").read_text().splitlines() if l}
    summary = {}
    for arm in ("MIX", "FO"):
        R = U = C = S = dup = zero = sc = 0
        Ls = []
        ranks = writes = rounds = 0
        offset_1_7 = 0
        for seq, rec in enumerate(inputs, 1):
            raw = json.loads((ROOT / f"experiment_artifacts/fixv3_fo_matched_01/pred/{arm}/{seq:03d}/raw.json").read_text())
            trace = [json.loads(l) for l in (ROOT / f"experiment_artifacts/fixv3_fo_matched_01/pred/{arm}/{seq:03d}/trace.jsonl").read_text().splitlines() if l]
            ids, slots = old_canvas(tok, rec)
            need(digest(ids) == raw["input_sha256"], f"canvas {arm} {seq}")
            need([[s[0], s[-1]] for s in slots] == raw["slot_positions"], f"slots {arm} {seq}")
            x = list(ids)
            pool = [q for slot in slots for q in slot]
            need(len(trace) == 64 and raw["forwards"] == 64, f"rounds {arm} {seq}")
            for row in trace:
                need(row["x_sha256"] == digest(x), f"x {arm} {seq} {row['t']}")
                free = [q for q in pool if x[q] == 5]
                need(row["free"] == len(free), f"free {arm} {seq}")
                need(row["rank"] == sorted(row["rank"], key=lambda a: (float.fromhex(a[2]), a[0])), f"rank order {arm} {seq}")
                need({a[0] for a in row["rank"]} == set(free), f"rank set {arm} {seq}")
                k = row["k"]
                need(row["commits"] == [[q, i] for q, i, _h in row["rank"][:k]], f"commits {arm} {seq}")
                need(row["check_ids"] == [i for _q, i in row["commits"]], f"check {arm} {seq}")
                y = list(x)
                for q, v in row["commits"]:
                    need(y[q] == 5, f"overwrite {arm} {seq}")
                    y[q] = v
                need(row["z_sha256"] == digest(y), f"z {arm} {seq}")
                ranks += len(row["rank"])
                writes += len(row["commits"])
                rounds += 1
                x = y
            need(all(x[q] != 5 for q in pool), f"mask {arm} {seq}")
            texts = []
            parsed_ok = True
            strict_slots = True
            for slot, bounds in zip(raw["slots"], slots):
                token_ids = slot["token_ids"]
                need(token_ids == [x[q] for q in bounds], f"final {arm} {seq}")
                cut = token_ids.index(2) if 2 in token_ids else None
                text = tok.decode(token_ids if cut is None else token_ids[:cut], skip_special_tokens=True)
                texts.append(text)
                if cut is not None and 1 <= cut <= 7:
                    offset_1_7 += 1
                try:
                    obj = json.loads(text)
                except ValueError:
                    obj = None
                ok = isinstance(obj, list) and len(obj) == 3 and isinstance(obj[0], str) and isinstance(obj[1], str) and obj[0].strip() and obj[1].strip() and (obj[2] is None or isinstance(obj[2], str))
                if not ok:
                    parsed_ok = False
                if not (ok and cut is not None and 5 not in token_ids):
                    strict_slots = False
            published = [json.loads(l) for l in (ROOT / f"experiment_artifacts/fixv3_fo_matched_01/eval/{arm}/slots.jsonl").read_text().splitlines() if l]
            pub = [r for r in published if r["seq"] == seq]
            need([r["text"] for r in pub] == texts, f"decode {arm} {seq}")
            L, _perm, values, clean = source_L(texts, rec["O"], rec["plan"], gold[rec["request_id"]]["G"])
            Ls.append(L)
            R += sum(1 for v in values if v)
            U += sum(1 for v in clean if v)
            n = rec["plan"]["n"]
            cflag = int(all(clean) and sum(1 for v in clean if v) == n)
            sflag = int(parsed_ok and strict_slots and len(texts) == n)
            C += cflag
            S += sflag
            sc += int(sflag and cflag)
            nonempty = [v for v in values if v]
            dup += int(len(nonempty) != len(set(nonempty)))
            zero += int(sum(1 for v in values if v) == 0)
        need(rounds == 3648 and ranks == 368720 and writes == 11424, f"{arm} replay totals {rounds} {ranks} {writes}")
        summary[arm] = {"R": R, "U": U, "C": C, "S": S, "dup": dup, "zero": zero, "SC": sc, "L": sum(Ls) / 57, "offset_1_7": offset_1_7, "Ls": Ls}
    need(summary["MIX"]["R"] == 105 and summary["MIX"]["U"] == 86 and summary["MIX"]["C"] == 34 and summary["MIX"]["S"] == 14, f"MIX counts {summary['MIX']}")
    need(summary["MIX"]["dup"] == 14 and summary["MIX"]["zero"] == 7 and summary["MIX"]["SC"] == 5, "MIX extra")
    need(summary["FO"]["R"] == 88 and summary["FO"]["U"] == 82 and summary["FO"]["C"] == 35 and summary["FO"]["S"] == 8, f"FO counts {summary['FO']}")
    need(summary["FO"]["dup"] == 6 and summary["FO"]["zero"] == 15 and summary["FO"]["SC"] == 5, "FO extra")
    need(abs(summary["MIX"]["L"] - 0.23972935079163593) <= 1e-12, "MIX L")
    need(abs(summary["FO"]["L"] - 0.23333248433473305) <= 1e-12, "FO L")
    need(summary["MIX"]["offset_1_7"] == 12 and summary["FO"]["offset_1_7"] == 31, "offsets")
    import numpy as np
    idx = np.random.Generator(np.random.PCG64(2701)).integers(0, 57, size=(10000, 57), dtype=np.int64)
    need(hashlib.sha256(idx.astype("<i8").tobytes(order="C")).hexdigest() == "c091e077387b6efa103ce3e5dc1d31bb2769e8837cdfd4286519839bbef4fcb9", "bootstrap")
    delta = np.array(summary["FO"]["Ls"]) - np.array(summary["MIX"]["Ls"])
    means = delta[idx].mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975], method="linear")
    need(abs(float(lo) - (-0.05823496937122784)) <= 1e-12 and abs(float(hi) - 0.045936864466357384) <= 1e-12, f"interval {lo} {hi}")
    # duplicate pilot bytes
    rt = ROOT / "gmem_research/audits/fixv3_fo_matched_01/plan_guard_correction_01/runtime"
    for arm, name in (("MIX", "MIX-infer-pilot-5d9214"), ("FO", "FO-infer-pilot-b10c47")):
        for seq in ("001", "008", "038", "049"):
            for fn in ("raw.json", "trace.jsonl"):
                a = (ROOT / f"experiment_artifacts/fixv3_fo_matched_01/pred/{arm}/{seq}/{fn}").read_bytes()
                b = (rt / name / "out" / seq / fn).read_bytes()
                need(a == b, f"dup {arm} {seq} {fn}")
    for arm in ("MIX", "FO"):
        summary[arm].pop("Ls")
    summary["interval"] = [float(lo), float(hi)]
    return summary


def fixj_regression(tok):
    rows = [json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/pred/FIX-J.jsonl").read_text().splitlines() if l]
    inputs = {json.loads(l)["request_id"]: json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl").read_text().splitlines() if l}
    gold = {json.loads(l)["request_id"]: json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/score/gold.jsonl").read_text().splitlines() if l}
    R = U = C = S = 0
    Ls = []
    for row in rows:
        rec = inputs[row["request_id"]]
        texts = [s["text"] for s in row["slots"]]
        L, _p, values, clean = source_L(texts, rec["O"], rec["plan"], gold[row["request_id"]]["G"])
        Ls.append(L)
        R += sum(1 for v in values if v)
        U += sum(1 for v in clean if v)
        C += int(all(clean) and len(clean) == rec["plan"]["n"])
        S += int(bool(row.get("strict_valid")))
    need(R == 101 and U == 93 and C == 39 and S == 7, f"fixj {R} {U} {C} {S}")
    need(abs(sum(Ls) / len(Ls) - 0.24409367284135777) <= 1e-12, "fixj L")
    return {"R": R, "U": U, "C": C, "S": S, "L": sum(Ls) / len(Ls)}


def main():
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(ROOT / "models/iLLaDA-8B-Instruct"), trust_remote_code=True, local_files_only=True)
    report = {
        "archive": check_archive(),
        "train": check_train(),
        "endpoints": check_endpoints(),
        "score": replay_and_score(tok),
        "fixj": fixj_regression(tok),
    }
    print(json.dumps({"status": "PASS", "report": report}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Fail as exc:
        print(json.dumps({"status": "HOLD_C", "error": str(exc)}, ensure_ascii=False))
        sys.exit(20)
