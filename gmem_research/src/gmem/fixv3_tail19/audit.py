"""CPU errata of the sealed B13 and DINGO history. No model is loaded and gold is only hashed."""

from __future__ import annotations

import json
import os
import re
import stat
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from gmem.fixv3_tail19 import BASE_COMMIT
from gmem.fixv3_tail19.util import csha, git, read_json, read_jsonl, require, sha_file, write_json, write_jsonl, write_text

LOCKED = {
    "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl": "7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0",
    "experiment_artifacts/ab_maskfix_b13/pred/raw/FIX-J.jsonl": "19424a3c1a10042bbb4ac25f273a12ce199ff8ab0c307af8a30433851083881f",
    "experiment_artifacts/ab_maskfix_b13/pred/FIX-J.jsonl": "8cb0e809d23c7f0f74e521c7bc4d3245d1ff3036b3487623ef20d6720bd38302",
    "experiment_artifacts/ab_maskfix_b13/pred/seal.json": "11b1d5c0dc03ab4c1455f4284be9b1abeb3fc912ec1ce3a18fca46c7e236adc8",
    "gmem_research/runs/ab_maskfix_b13/locks/endpoints.json": "2186d859c816714f7518e722a576db209a5fe06b95c9772cea4f3d2462695d9b",
    "gmem_research/runs/fixv3_dingo_joint_01/locks/protocol.json": "90f960b490163d133b98f6dba5ad0c9789f7ec843379a8a4ce0894738a79cb7b",
    "experiment_artifacts/fixv3_dingo_joint_01/pred/seal.json": "d3ae7c2dca15a6e4d4a6448659270e71e99d0d3e78c68156f33bddd50cf2ffe7",
    "experiment_artifacts/fixv3_dingo_joint_01/pred/raw/FIX-J+DINGO.jsonl": "1eb9a0abbc3f777d6aa07ac6f4451017d06a811ffb1e0c148e8901b606754485",
    "experiment_artifacts/fixv3_dingo_joint_01/trace/rounds.jsonl": "22ecd65dabe9fd8e06dabc5272312621a4fc95d271b4af859153edc6e2243066",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_model.safetensors": "ca9ba3692a67067714b1fa6f4bb00196ebc8a1e05b7ead865ea923093732aa5b",
}
FIX_TENSORS = "b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57"
ZIP_SHA = "daa7ff4625831de9622b5860457c4bdd116b7bef67d1fde18d244a0314d71d36"
MASK = 5
SCHEMA = "value_label_time_scope"
SHORT = {"user", "user is", "user has"}
E17 = ('["', '["User', '["User is', '["User has')
TABLE = {
    "FIX-J": (30, 7, 7, 14, 13, 13, 6, 13, 6),
    "CLOSE": (98, 44, 44, 92, 89, 85, 37, 85, 37),
    "CLOSE_REGEX": (89, 39, 39, 81, 78, 75, 33, 75, 33),
    "FIX-J+DINGO": (119, 57, 48, 102, 98, 96, 42, 96, 42),
    "AR": (119, 57, 57, 119, 117, 115, 53, 115, 53),
}
OLD_TABLE = {**TABLE, "CLOSE_REGEX": (98, 39, 39, 81, 78, 75, 33, 75, 33)}


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def eligible(s: str) -> bool:
    return any(c.isalnum() for c in norm(s))


def parse_slot(text: str):
    from gmem.experiment.h_explore_eval_generate import parse_item, parse_json_text

    obj, err = parse_json_text(text)
    if err is not None:
        return None, err
    return parse_item(obj, SCHEMA)


def close_text(text: str) -> str:
    if parse_slot(text)[0] is not None:
        return text
    if parse_slot(text + '"]')[0] is not None:
        return text + '"]'
    return text


def check(name, old, recomputed, expected, evidence, impact, ok=None) -> dict:
    passed = (recomputed == expected) if ok is None else bool(ok)
    return {"name": name, "old": old, "recomputed": recomputed, "expected": expected, "evidence_path": evidence, "pass": passed, "impact": impact}


def snapshot(ctx) -> dict:
    roots = [ctx.b, ctx.l, ctx.g, ctx.h, ctx.pkg / "src", ctx.pkg / "configs", ctx.pkg / "tests",
             ctx.root / "CURSOR_TASK_DLM_Memory_FIXV3_DINGO_v1.0.md", ctx.root / "CURSOR_TASK_DLM_Memory_AB_MaskFix_AIReview_v1.3.md"]
    files = {}
    for base in roots:
        if base.is_file():
            paths = [base]
        elif base.is_dir():
            paths = []
            for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
                dirnames[:] = [d for d in dirnames if d != "__pycache__"]
                paths.extend(Path(dirpath) / n for n in sorted(dirnames + filenames))
        else:
            continue
        for p in paths:
            if "__pycache__" in p.parts or not p.exists() and not p.is_symlink():
                continue
            st = os.lstat(p)
            rel = p.relative_to(ctx.root).as_posix()
            if stat.S_ISLNK(st.st_mode):
                target = os.readlink(p)
                real = Path(os.path.realpath(p))
                require(real == ctx.root or ctx.root in real.parents, "HOLD_PARENT", f"link leaves repository: {rel}")
                files[rel] = {"type": "link", "target": target, "mode": oct(st.st_mode & 0o7777)}
            elif stat.S_ISREG(st.st_mode):
                files[rel] = {"type": "file", "size": st.st_size, "mode": oct(st.st_mode & 0o7777), "sha256": sha_file(p)}
    return files


def check_base(ctx) -> dict:
    require(git(ctx.root, "branch", "--show-current").strip() == "h-explore-s-assumed-v1", "HOLD_BASE", "branch")
    head = git(ctx.root, "rev-parse", "HEAD").strip()
    require(git(ctx.root, "merge-base", BASE_COMMIT, head).strip() == BASE_COMMIT, "HOLD_BASE", "BASE is not an ancestor")
    remote = git(ctx.root, "remote", "get-url", "--push", "--all", "github").strip().splitlines()
    require(remote == ["git@github.com:moilxyyyyy/AM.git"], "HOLD_BASE", f"github remote {remote}")
    return {"head": head, "base": BASE_COMMIT}


def check_parents(ctx) -> dict:
    out = {}
    for rel, want in LOCKED.items():
        got = sha_file(ctx.root / rel)
        out[rel] = got
        require(got == want, "HOLD_PARENT", f"locked file differs: {rel}")
    gold = ctx.b / "score" / "gold.jsonl"
    out["gold_sha256"] = sha_file(gold)  # bytes only; the file is not parsed
    parent = read_json(ctx.h / "locks" / "parent.json")["locked"]
    for rel, digest in parent.items():
        require(sha_file(ctx.root / rel) == digest, "HOLD_PARENT", f"DINGO parent lock {rel}")
    freeze = read_json(ctx.l / "freeze.json")
    for name, digest in freeze["lock_sha256"].items():
        require(sha_file(ctx.l / "locks" / f"{name}.json") == digest, "HOLD_PARENT", f"B13 lock {name}")
    proto = read_json(ctx.h / "locks" / "protocol.json")
    for name, digest in proto["locks"].items():
        require(sha_file(ctx.h / "locks" / name) == digest, "HOLD_PARENT", f"DINGO lock {name}")
    seal_b = read_json(ctx.b / "pred" / "seal.json")
    for arm in ("FIX-J", "AR"):
        require(sha_file(ctx.b / "pred" / "raw" / f"{arm}.jsonl") == seal_b["arms"][arm]["raw_sha256"], "HOLD_PARENT", f"B13 raw {arm}")
        require(sha_file(ctx.b / "pred" / f"{arm}.jsonl") == seal_b["arms"][arm]["derived_sha256"], "HOLD_PARENT", f"B13 derived {arm}")
    seal_g = read_json(ctx.g / "pred" / "seal.json")
    require(sha_file(ctx.g / "pred" / "raw" / "FIX-J+DINGO.jsonl") == seal_g["raw_sha256"], "HOLD_PARENT", "DINGO raw")
    require(sha_file(ctx.g / "pred" / "FIX-J+DINGO.jsonl") == seal_g["derived_sha256"], "HOLD_PARENT", "DINGO derived")
    require(sha_file(ctx.g / "trace" / "rounds.jsonl") == seal_g["rounds_sha256"], "HOLD_PARENT", "DINGO rounds")
    raw_lock = read_json(ctx.h / "locks" / "raw.json")["requests"]
    require(len(raw_lock) == 57, "HOLD_PARENT", "raw lock count")
    for seq, digest in raw_lock.items():
        require(sha_file(ctx.g / "requests" / f"{seq}.json") == digest, "HOLD_PARENT", f"request {seq}")
    locked_models = read_json(ctx.l / "env" / "model_fingerprints.json")["files"]["illada"]
    observed = {p.name: {"size": p.stat().st_size, "sha256": sha_file(p)} for p in sorted(ctx.model.iterdir()) if p.is_file()}
    require(observed == locked_models, "HOLD_ENV", "iLLaDA model directory differs from the B13 fingerprint")
    ep = read_json(ctx.l / "locks" / "endpoints.json")["endpoints"]["FIX"]
    ok = read_json(ctx.b / "train" / "FIX" / "ADAPTER_OK.json")
    require(ep["adapter_model_sha256"] == ok["adapter_model_sha256"] == LOCKED["experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_model.safetensors"], "HOLD_PARENT", "FIX endpoint")
    require(ep["tensors_digest"] == FIX_TENSORS, "HOLD_PARENT", "FIX tensor digest")
    folder = ctx.b / "train" / "FIX"
    require(sha_file(folder / "summary.json") == ok["summary_sha256"] and sha_file(folder / "provenance.json") == ok["provenance_sha256"], "HOLD_PARENT", "ADAPTER_OK references")
    checks = read_json(folder / "summary.json")["checks"]
    require(checks["steps_174"] is True and checks["reload"] is True, "HOLD_PARENT", "FIX summary checks")
    for name, digest in read_json(folder / "provenance.json")["adapter_files"].items():
        require(sha_file(folder / "adapter" / name) == digest, "HOLD_PARENT", f"adapter file {name}")
    status, decision = read_json(ctx.l / "status.json"), read_json(ctx.l / "decision.json")
    require(status["execution"] == "WAIT_CHANNEL" and decision["execution"] == "WAIT_REVIEW", "HOLD_PARENT", "B13 state changed")
    hstatus = read_json(ctx.h / "status.json")
    require(hstatus.get("freeze_sha256") == "90f960b490163d133b98f6dba5ad0c9789f7ec843379a8a4ce0894738a79cb7b", "HOLD_PARENT", "DINGO freeze")
    return out


def tokenizers(ctx):
    from transformers import AutoTokenizer

    illada = AutoTokenizer.from_pretrained(str(ctx.model), local_files_only=True, trust_remote_code=True)
    qwen = AutoTokenizer.from_pretrained(str(ctx.qwen), local_files_only=True)
    require(illada.eos_token_id == 2, "HOLD_ENV", "iLLaDA EOS")
    return illada, qwen


def decode_ids(tok, token_ids, eos_id):
    eos_index = token_ids.index(eos_id) if eos_id in token_ids else None
    content = token_ids if eos_index is None else token_ids[:eos_index]
    return tok.decode(content, skip_special_tokens=True), eos_index is not None, eos_index


def slot_rows(method, texts, eos_flags, eos_index, masks, pattern):
    rows = []
    for text, eos, cut, mask in zip(texts, eos_flags, eos_index, masks):
        used = close_text(text) if method in ("CLOSE", "CLOSE_REGEX") else text
        item, err = parse_slot(used)
        item_ok = item is not None
        regex_ok = re.fullmatch(pattern, used) is not None
        if method == "CLOSE_REGEX":
            item_ok = item_ok and regex_ok
        strict = bool(item_ok and item[0].strip() and item[1].strip() and eos and mask == 0)
        rows.append({"text": text, "used": used, "item": item if item_ok else None, "item_ok": item_ok, "error": err, "eos": eos, "eos_index": cut,
                     "mask_count": mask, "regex_ok": regex_ok, "slot_strict": strict, "scope": None if not item_ok else item[2]})
    return rows


def group_metrics(slots, rec, strict):
    from gmem.experiment.h_explore_eval_generate import apply_plan

    items = [s["item"] for s in slots]
    legacy = all(s["item"] is not None for s in slots)
    if legacy:
        pred, err = apply_plan(rec["O"], rec["plan"], items, SCHEMA)
        legacy = err is None and pred is not None
    K = {norm(rec["O"][i][0]) for i in range(len(rec["O"])) if i not in set(rec["plan"]["drop"])}
    values = [s["item"][0] for s in slots] if strict else []
    M = [norm(v) for v in values if eligible(v)]
    Mc = [v for v in M if v not in SHORT]
    V, Vc = set(M), set(Mc)
    U, Uc = V - K, Vc - K
    return {"legacy": bool(legacy), "strict": bool(strict), "V": len(V), "U": len(U), "F": bool(strict and len(U) == rec["plan"]["n"]),
            "U_clean": len(Uc), "F_clean": bool(strict and len(Uc) == rec["plan"]["n"])}


def summarize(groups, slots):
    return (sum(s["item_ok"] for g in slots for s in g), sum(g["legacy"] for g in groups), sum(g["strict"] for g in groups),
            sum(rec_n for rec_n, g in zip([2] * len(groups), groups) if g["strict"]) and None)


def method_table(groups, slot_groups, ns):
    strict_slots = sum(n for n, g in zip(ns, groups) if g["strict"])
    return [sum(s["item_ok"] for g in slot_groups for s in g), sum(g["legacy"] for g in groups), sum(g["strict"] for g in groups), strict_slots,
            sum(g["V"] for g in groups), sum(g["U"] for g in groups), sum(g["F"] for g in groups), sum(g["U_clean"] for g in groups), sum(g["F_clean"] for g in groups)]


def bootstrap(rows, groups, seed=2701, reps=10000):
    import numpy as np

    idx = np.random.Generator(np.random.PCG64(seed)).integers(0, 57, size=(reps, 57))
    n = np.array([r["plan"]["n"] for r in rows], dtype=float)

    def series(m, key):
        return np.array([float(g[key]) for g in groups[m]])

    out = {"seed": seed, "replicates": reps, "index_sha256": __import__("hashlib").sha256(idx.astype("<i8").tobytes()).hexdigest(), "pairs": {}}
    for ref in ("CLOSE", "FIX-J", "AR"):
        res = {}
        for key in ("strict", "F", "F_clean", "U", "U_clean"):
            a, b = series("FIX-J+DINGO", key), series(ref, key)
            if key in ("U", "U_clean"):
                da, db = a[idx].sum(1) / n[idx].sum(1), b[idx].sum(1) / n[idx].sum(1)
                point = a.sum() / n.sum() - b.sum() / n.sum()
            else:
                da, db = a[idx].mean(1), b[idx].mean(1)
                point = a.mean() - b.mean()
            lo, hi = np.quantile(da - db, [0.025, 0.975], method="linear")
            res[key] = {"diff": float(point), "ci_low": float(lo), "ci_high": float(hi), "crosses_zero": bool(lo <= 0 <= hi)}
        out["pairs"][f"FIX-J+DINGO-{ref}"] = res
    return out


def decide(S, U_clean, F_clean, ci_u_low, ci_f_low) -> str:
    if S <= 44 and U_clean <= 85 and F_clean <= 37:
        return "STOP_NO_INCREMENT"
    if S > 44 and U_clean <= 85 and F_clean <= 37:
        return "STOP_STRUCTURE_ONLY"
    if S >= 44 and U_clean > 85 and F_clean > 37 and ci_u_low > 0 and ci_f_low > 0:
        return "CANDIDATE_FOR_SEPARATE_REVIEW"
    return "INCONCLUSIVE_REPORT_ONLY"


def meter_summary(events):
    spans = {}
    for e in events:
        s = spans.setdefault(e["session_id"], {"uuid": e["uuid"], "start": e["monotonic_ns"], "end": e["monotonic_ns"], "released": False})
        s["end"] = max(s["end"], e["monotonic_ns"])
        s["released"] = s["released"] or e["event"] == "RELEASE"

    def union(intervals):
        total, end = 0, None
        for a, b in sorted(intervals):
            if end is None or a > end:
                total += b - a
                end = b
            elif b > end:
                total += b - end
                end = b
        return total / 1e9

    per = {}
    for s in spans.values():
        per.setdefault(s["uuid"], []).append((s["start"], s["end"]))
    return {"gpu_wall_seconds": round(sum(union(v) for v in per.values()), 3), "gpu_elapsed_seconds": round(union([(s["start"], s["end"]) for s in spans.values()]), 3),
            "by_device": {k: round(union(v), 3) for k, v in per.items()}, "meter_incomplete": any(not s["released"] for s in spans.values()), "sessions": len(spans),
            "unreleased": sorted(k for k, s in spans.items() if not s["released"])}


def exposure(ctx) -> dict:
    masks = read_jsonl(ctx.root / "experiment_artifacts/ab_maskfix_12/audit/masks.jsonl")
    fix = read_jsonl(ctx.b / "train/FIX/exposures.jsonl")
    ar = read_jsonl(ctx.b / "train/AR/exposures.jsonl")
    require(len(masks) == len(fix) == len(ar) == 2778, "HOLD_CPU", "exposure row counts")

    def key(r):
        return (r["epoch"], r["order_in_epoch"], r["row_index"], r["uid"], r["mode"])

    mmap = {}
    for m in masks:
        require(key(m) not in mmap, "HOLD_CPU", "duplicate mask key")
        mmap[key(m)] = m
    joined = []
    for f, a in zip(fix, ar):
        require(key(f) == key(a) and key(f) in mmap, "HOLD_CPU", "exposure association")
        require(f["weight"] == a["weight"] and f["step"] == a["step"] and f["real_n"] == a["real_n"], "HOLD_CPU", "shared weight/step/real_n")
        m = mmap[key(f)]
        require(f["n_active"] == m["n_active"], "HOLD_CPU", "FIX n_active")
        joined.append((f, m))
    modes = Counter(f["mode"] for f, _m in joined)
    require(modes == {"FULL": 927, "PLAN": 927, "FILL": 924}, "HOLD_CPU", f"mode counts {modes}")
    coef = {}
    for mode in ("FULL", "PLAN", "FILL"):
        coef[mode] = sum(f["weight"] / f["real_n"] for f, _m in joined if f["mode"] == mode)
    fill = [(f, m) for f, m in joined if f["mode"] == "FILL"]
    serial = sum(1 for _f, m in fill if m["serial"])
    nonserial = sum(1 for _f, m in fill if not m["serial"])
    full_ns = [(f, m) for f, m in fill if (not m["serial"]) and m["realized_full"]]
    by_slots = Counter(m["n_slots"] for _f, m in full_ns)
    uids = {f["uid"] for f, _m in full_ns}
    fill_uids = {f["uid"] for f, _m in fill}
    dual = {f["uid"] for f, m in full_ns if m["n_slots"] == 2}
    serial_full0 = sum(1 for _f, m in fill if m["serial"] and m["current_slot"] == 0 and m["realized_full"])
    strata = Counter((m["n_slots"], bool(m["serial"]), bool(m["realized_full"]), f["epoch"]) for f, m in fill)
    return {
        "pairs": 2778, "mode_counts": dict(modes), "coefficients": {k: coef[k] for k in coef}, "coefficient_sum": sum(coef.values()),
        "fill_serial": serial, "fill_nonserial": nonserial, "nonserial_realized_full": len(full_ns),
        "nonserial_realized_full_by_slots": {str(k): by_slots[k] for k in (1, 2, 3)}, "nonserial_realized_full_uids": len(uids),
        "fill_uids": len(fill_uids), "fill_uids_without_nonserial_realized_full": len(fill_uids - uids),
        "dual_slot_events": by_slots[2], "dual_slot_uids": len(dual), "serial_slot0_realized_full": serial_full0,
        "strata": [{"n_slots": a, "serial": b, "realized_full": c, "epoch": d, "count": n} for (a, b, c, d), n in sorted(strata.items())],
        "note": "coefficients are cumulative loss weights, not gradient contributions",
    }


def archive(ctx) -> dict:
    zpath = ctx.h / "delivery" / "FIXV3_DINGO_Review_01.zip"
    require(sha_file(zpath) == ZIP_SHA, "HOLD_CPU", "DINGO zip digest")
    manifest = {}
    for line in (ctx.h / "delivery" / "manifest.sha256").read_text(encoding="utf-8").splitlines():
        digest, rel = line.split("  ", 1)
        manifest[rel] = digest
    require(len(manifest) == 427, "HOLD_CPU", f"manifest entries {len(manifest)}")
    zf = zipfile.ZipFile(zpath)
    names = zf.namelist()
    require(len(names) == len(set(names)), "HOLD_CPU", "duplicate zip members")
    matched, diffs = 0, []
    for rel, digest in manifest.items():
        data = zf.read(rel)
        require(__import__("hashlib").sha256(data).hexdigest() == digest, "HOLD_CPU", f"zip member {rel}")
        disk = ctx.root / rel
        if disk.is_file() and sha_file(disk) == digest:
            matched += 1
        else:
            diffs.append(rel)
    commands = (ctx.h / "commands.jsonl").read_bytes().decode("utf-8").splitlines(keepends=True)
    require(commands and '"deliver"' in commands[-1], "HOLD_CPU", "last command is not deliver")
    restored_commands = "".join(commands[:-1]).encode("utf-8")
    status = read_json(ctx.h / "status.json")
    restored = dict(status)
    require(restored["completed"][-1] == "deliver", "HOLD_CPU", "status completed tail")
    restored["completed"] = restored["completed"][:-1]
    restored["stage"] = "final"
    restored["execution"] = "RUNNING"
    restored_status = (json.dumps(restored, ensure_ascii=False, indent=1, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    cmd_rel = "gmem_research/runs/fixv3_dingo_joint_01/commands.jsonl"
    st_rel = "gmem_research/runs/fixv3_dingo_joint_01/status.json"
    require(set(diffs) == {cmd_rel, st_rel}, "HOLD_CPU", f"archive diffs {diffs}")
    require(__import__("hashlib").sha256(restored_commands).hexdigest() == manifest[cmd_rel], "HOLD_CPU", "restored commands")
    require(__import__("hashlib").sha256(restored_status).hexdigest() == manifest[st_rel], "HOLD_CPU", "restored status")
    same = 0
    for seq in range(1, 58):
        cur = read_json(ctx.g / "requests" / f"{seq:03d}.json")
        old = read_json(ctx.g / "superseded" / "freeze_c9c426fa" / "requests" / f"{seq:03d}.json")
        require(cur["rounds"] == old["rounds"] and [s["token_ids"] for s in cur["raw"]["slots"]] == [s["token_ids"] for s in old["raw"]["slots"]], "HOLD_CPU", f"superseded mismatch seq {seq}")
        same += 1
    return {"zip_sha256": ZIP_SHA, "manifest_entries": 427, "disk_matches": matched, "restored_matches": 2, "superseded_requests_equal": same,
            "diff_paths": sorted(diffs)}


def trajectory(ctx, inputs, illada) -> dict:
    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source
    from gmem.experiment.h_explore_eval_generate import _dlm_fill_ids

    stub = SimpleNamespace(tokenizer=illada, mask_id=5)
    rounds_n = edits_n = reveals = forwards = 0
    edited = set()
    buckets = {"lt": 0, "eq": 0, "gt": 0}
    positions = 0
    trace_rows = []
    for seq, rec in enumerate(inputs, 1):
        req = read_json(ctx.g / "requests" / f"{seq:03d}.json")
        raw, rounds = req["raw"], req["rounds"]
        ids, slots = _dlm_fill_ids(stub, pseudo_source(rec), rec["plan"], rec["plan"]["n"])
        require(digest(ids) == raw["input_sha256"] and [[s[0], s[-1]] for s in slots] == raw["slot_positions"], "HOLD_CPU", f"canvas seq {seq}")
        x = list(ids)
        positions += sum(len(s) for s in slots)
        for r in rounds:
            rounds_n += 1
            forwards += 2
            free = [p for s in slots for p in s if x[p] == MASK]
            require(r["x_sha256"] == digest(x) and r["free_before"] == len(free), "HOLD_CPU", f"x seq {seq} t {r['t']}")
            require([row[0] for row in r["rank"]] and set(row[0] for row in r["rank"]) == set(free) and len(r["rank"]) == len(free), "HOLD_CPU", f"rank set seq {seq}")
            order = sorted(r["rank"], key=lambda a: (float.fromhex(a[2]), a[0]))
            require(order == r["rank"], "HOLD_CPU", f"rank order seq {seq} t {r['t']}")
            require(r["commits"] == [[p, v] for p, v, _h in r["rank"][: r["k"]]], "HOLD_CPU", f"commits seq {seq}")
            y = list(x)
            for p, v in r["commits"]:
                require(y[p] == MASK, "HOLD_CPU", "commit on filled position")
                y[p] = v
                reveals += 1
            require(r["y_sha256"] == digest(y), "HOLD_CPU", f"y seq {seq}")
            z = list(y)
            for p, old, new in r["edits"]:
                require(z[p] == old, "HOLD_CPU", f"edit precondition seq {seq}")
                z[p] = new
                edits_n += 1
                edited.add((seq, p))
            require(r["z_sha256"] == digest(z), "HOLD_CPU", f"z seq {seq}")
            x = z
        require([[x[p] for p in s] for s in slots] == [s["token_ids"] for s in raw["slots"]], "HOLD_CPU", f"final ids seq {seq}")
        for j, s in enumerate(slots):
            final = raw["slots"][j]["token_ids"]
            cut = final.index(2) if 2 in final else 96
            for r in rounds:
                for p, _o, _n in r["edits"]:
                    if s[0] <= p <= s[-1]:
                        off = p - s[0]
                        buckets["lt" if off < cut else "eq" if off == cut else "gt"] += 1
            trace_rows.append({"seq": seq, "slot": j, "request_id": rec["request_id"], "cut": None if cut == 96 and 2 not in final else cut})
    require(positions == 119 * 96 and rounds_n == 3648 and forwards == 7296 and reveals == 11424 and edits_n == 434 and len(edited) == 375, "HOLD_CPU",
            f"trajectory totals {positions} {rounds_n} {forwards} {reveals} {edits_n} {len(edited)}")
    require(buckets == {"lt": 409, "eq": 5, "gt": 20}, "HOLD_CPU", f"edit buckets {buckets}")
    return {"positions": positions, "rounds": rounds_n, "forward_records": forwards, "first_reveals": reveals, "edits": edits_n, "edited_positions": len(edited),
            "buckets": buckets, "old_body_including_boundary": buckets["lt"] + buckets["eq"]}


def run(ctx) -> dict:
    require(os.environ.get("CUDA_VISIBLE_DEVICES", None) == "", "HOLD_ENV", "audit requires CUDA_VISIBLE_DEVICES to be the empty string")
    base = check_base(ctx)
    parents = check_parents(ctx)
    illada, qwen = tokenizers(ctx)
    inputs = read_jsonl(ctx.b / "infer" / "inputs.jsonl")
    pattern = read_json(ctx.v / "schema_regex.json")[SCHEMA]
    j_raw = read_jsonl(ctx.b / "pred" / "raw" / "FIX-J.jsonl")
    ar_raw = read_jsonl(ctx.b / "pred" / "raw" / "AR.jsonl")
    dgo_raw = read_jsonl(ctx.g / "pred" / "raw" / "FIX-J+DINGO.jsonl")
    require([r["request_id"] for r in inputs] == [r["request_id"] for r in j_raw] == [r["request_id"] for r in ar_raw] == [r["request_id"] for r in dgo_raw], "HOLD_CPU", "row order")

    decoded = {"FIX-J": [], "AR": [], "FIX-J+DINGO": []}
    text_mismatch = []
    for seq, (rec, j, a, d) in enumerate(zip(inputs, j_raw, ar_raw, dgo_raw), 1):
        jt, at, dt = [], [], []
        for slot in j["slots"]:
            text, eos, cut = decode_ids(illada, slot["token_ids"], 2)
            jt.append((text, eos, cut, sum(t == 5 for t in slot["token_ids"])))
        for slot in a["slots"]:
            text, eos, cut = decode_ids(qwen, slot["token_ids"], qwen.eos_token_id)
            if text != slot["text"]:
                text_mismatch.append({"arm": "AR", "seq": seq, "slot": slot["index"]})
            at.append((text, eos, cut, 0))
        for slot in d["slots"]:
            text, eos, cut = decode_ids(illada, slot["token_ids"], 2)
            if text != slot["text"]:
                text_mismatch.append({"arm": "FIX-J+DINGO", "seq": seq, "slot": slot["index"]})
            dt.append((text, eos, cut, sum(t == 5 for t in slot["token_ids"])))
        decoded["FIX-J"].append(jt)
        decoded["AR"].append(at)
        decoded["FIX-J+DINGO"].append(dt)
    require(not text_mismatch, "HOLD_CPU", "decoded text differs from sealed text", text_mismatch[:5])

    methods = {}
    slot_out, group_out = [], []
    for method in ("FIX-J", "CLOSE", "CLOSE_REGEX", "FIX-J+DINGO", "AR"):
        src = "FIX-J" if method in ("CLOSE", "CLOSE_REGEX") else method
        groups, slot_groups = [], []
        for seq, rec in enumerate(inputs, 1):
            packed = decoded[src][seq - 1]
            rows = slot_rows(method, [x[0] for x in packed], [x[1] for x in packed], [x[2] for x in packed], [x[3] for x in packed], pattern)
            strict = all(s["slot_strict"] for s in rows)
            g = group_metrics(rows, rec, strict)
            groups.append(g)
            slot_groups.append(rows)
            for k, s in enumerate(rows):
                slot_out.append({"method": method, "seq": seq, "slot": k, "request_id": rec["request_id"], "item_ok": s["item_ok"], "slot_strict": s["slot_strict"],
                                 "eos": s["eos"], "eos_index": s["eos_index"], "text": s["text"], "used": s["used"], "regex_ok": s["regex_ok"], "scope": s["scope"]})
            group_out.append({"method": method, "seq": seq, "request_id": rec["request_id"], "n": rec["plan"]["n"], **g})
        methods[method] = {"groups": groups, "slots": slot_groups, "table": method_table(groups, slot_groups, [r["plan"]["n"] for r in inputs])}

    checks = []
    for method, want in TABLE.items():
        got = tuple(methods[method]["table"])
        old = list(OLD_TABLE[method])
        checks.append(check(f"table.{method}", old, list(got), list(want), "experiment_artifacts/fixv3_dingo_joint_01/eval/metrics.json",
                            "CLOSE_REGEX item_ok corrected" if method == "CLOSE_REGEX" else "main table", ok=got == want))
    empty_scope = sum(1 for g in methods["CLOSE"]["slots"] for s in g if s["item"] is not None and s["scope"] == "" and not s["regex_ok"])
    checks.append(check("close_empty_scope_regex_reject", 9, empty_scope, 9, "V/schema_regex.json", "empty scope rejected by regex"))

    boot = bootstrap(inputs, {m: methods[m]["groups"] for m in methods})
    old_boot = read_json(ctx.g / "eval" / "bootstrap.json")
    boot_ok = True
    for pair, res in boot["pairs"].items():
        for key, val in res.items():
            old = old_boot["pairs"][pair][key]
            for field in ("diff", "ci_low", "ci_high"):
                if abs(val[field] - old[field]) > 1e-12:
                    boot_ok = False
            if val["crosses_zero"] != old["crosses_zero"]:
                boot_ok = False
    close = boot["pairs"]["FIX-J+DINGO-CLOSE"]
    checks.append(check("bootstrap.15", old_boot["pairs"], boot["pairs"], old_boot["pairs"], "experiment_artifacts/fixv3_dingo_joint_01/eval/bootstrap.json", "paired intervals", ok=boot_ok))
    fdiff = methods["FIX-J+DINGO"]["table"][8] - methods["CLOSE"]["table"][8]
    checks.append(check("F_clean_diff_vs_CLOSE", None, fdiff, 5, "recomputed groups", "5/57"))
    verdict = decide(methods["FIX-J+DINGO"]["table"][2], methods["FIX-J+DINGO"]["table"][7], methods["FIX-J+DINGO"]["table"][8], close["U_clean"]["ci_low"], close["F_clean"]["ci_low"])
    checks.append(check("historical_decision", "INCONCLUSIVE_REPORT_ONLY", verdict, "INCONCLUSIVE_REPORT_ONLY", "fixv3_dingo compare.decide conditions", "conclusion is not upgraded"))
    checks.append(check("F_clean_ci_vs_CLOSE", [-1 / 57, 11 / 57], [close["F_clean"]["ci_low"], close["F_clean"]["ci_high"]], [-1 / 57, 11 / 57],
                        "recomputed bootstrap", "interval", ok=abs(close["F_clean"]["ci_low"] + 1 / 57) <= 1e-12 and abs(close["F_clean"]["ci_high"] - 11 / 57) <= 1e-12))

    traj = trajectory(ctx, inputs, illada)
    checks.append(check("edit_buckets", {"body_including_boundary": 414, "source": "fixv3_dingo/report.py counts offset<=cut as body"}, traj["buckets"], {"lt": 409, "eq": 5, "gt": 20},
                        "experiment_artifacts/fixv3_dingo_joint_01/requests", "boundary edits separated"))

    # E17: the 17 J slots whose text is one of the four fragments, scored on DINGO outputs of the same slots.
    e17 = []
    for seq in range(1, 58):
        for k in range(len(decoded["FIX-J"][seq - 1])):
            if decoded["FIX-J"][seq - 1][k][0] in E17:
                e17.append((seq, k))
    require(len(e17) == 17, "HOLD_CPU", f"E17 count {len(e17)}")
    dgo_slots = {(seq, k): methods["FIX-J+DINGO"]["slots"][seq - 1][k] for seq, k in e17}
    parseable = sum(1 for key in e17 if dgo_slots[key]["item"] is not None)
    blank = sum(1 for key in e17 if dgo_slots[key]["item"] is not None and dgo_slots[key]["item"][0].strip() == "")
    phrase = sum(1 for key in e17 if dgo_slots[key]["item"] is not None and norm(dgo_slots[key]["item"][0]) in SHORT)
    single = sum(1 for key in e17 if dgo_slots[key]["slot_strict"])
    strict_in_group = sum(1 for seq, k in e17 if methods["FIX-J+DINGO"]["groups"][seq - 1]["strict"] and dgo_slots[(seq, k)]["slot_strict"])
    e17_counts = {"parseable": parseable, "blank_value": blank, "phrase": phrase, "single_slot_strict": single, "strict_group_slots": strict_in_group}
    checks.append(check("E17", None, e17_counts, {"parseable": 17, "blank_value": 11, "phrase": 2, "single_slot_strict": 4, "strict_group_slots": 2},
                        "J texts in E17_TEXTS, DINGO outputs of the same slots", "not 17 recovered facts"))

    arch = archive(ctx)
    checks.append(check("archive", {"zip": ZIP_SHA, "manifest": 427}, arch, {"disk_matches": 425}, "H/delivery", "two post-package log files restored in memory",
                        ok=arch["disk_matches"] == 425 and arch["superseded_requests_equal"] == 57))

    events = read_jsonl(ctx.h / "meter" / "ledger.jsonl")
    meter = meter_summary(events)
    final_events = [e for e in events if str(e.get("attempt", "")).startswith("w-9fe5e50a")]
    final_meter = meter_summary(final_events)
    checks.append(check("meter_all", {"gpu_wall_seconds": 15889.638, "gpu_elapsed_seconds": 7945.749, "incomplete": True},
                        {"gpu_wall_seconds": meter["gpu_wall_seconds"], "gpu_elapsed_seconds": meter["gpu_elapsed_seconds"], "incomplete": meter["meter_incomplete"]},
                        {"gpu_wall_seconds": 15889.638, "gpu_elapsed_seconds": 7945.749, "incomplete": True}, "H/meter/ledger.jsonl", "incomplete sessions kept",
                        ok=abs(meter["gpu_wall_seconds"] - 15889.638) <= 0.002 and abs(meter["gpu_elapsed_seconds"] - 7945.749) <= 0.002 and meter["meter_incomplete"]))
    checks.append(check("meter_final_attempt", {"gpu_wall_seconds": 8672.845, "gpu_elapsed_seconds": 4336.488},
                        {"gpu_wall_seconds": final_meter["gpu_wall_seconds"], "gpu_elapsed_seconds": final_meter["gpu_elapsed_seconds"]},
                        {"gpu_wall_seconds": 8672.845, "gpu_elapsed_seconds": 4336.488}, "H/meter/ledger.jsonl w-9fe5e50a", "final attempt only",
                        ok=abs(final_meter["gpu_wall_seconds"] - 8672.845) <= 0.002 and abs(final_meter["gpu_elapsed_seconds"] - 4336.488) <= 0.002))

    expo = exposure(ctx)
    checks.append(check("exposure.coefficients", None, [round(expo["coefficients"][m], 3) for m in ("FULL", "PLAN", "FILL")], [58.067, 58.094, 57.839],
                        "B/train exposures", "loss-weight coefficients",
                        ok=all(abs(expo["coefficients"][m] - w) <= 0.001 for m, w in (("FULL", 58.067), ("PLAN", 58.094), ("FILL", 57.839))) and abs(expo["coefficient_sum"] - 174) <= 0.001))
    checks.append(check("exposure.fill", None, {k: expo[k] for k in ("fill_serial", "fill_nonserial", "nonserial_realized_full", "nonserial_realized_full_uids", "fill_uids_without_nonserial_realized_full", "dual_slot_uids", "serial_slot0_realized_full")},
                        {"fill_serial": 235, "fill_nonserial": 689, "nonserial_realized_full": 178, "nonserial_realized_full_uids": 145, "fill_uids_without_nonserial_realized_full": 163, "dual_slot_uids": 133, "serial_slot0_realized_full": 32},
                        "ab_maskfix_12/audit/masks.jsonl joined to exposures", "descriptive only",
                        ok=expo["fill_serial"] == 235 and expo["fill_nonserial"] == 689 and expo["nonserial_realized_full"] == 178 and expo["nonserial_realized_full_by_slots"] == {"1": 12, "2": 160, "3": 6}
                        and expo["nonserial_realized_full_uids"] == 145 and expo["fill_uids"] == 308 and expo["fill_uids_without_nonserial_realized_full"] == 163
                        and expo["dual_slot_events"] == 160 and expo["dual_slot_uids"] == 133 and expo["serial_slot0_realized_full"] == 32))

    deviations = [
        {"item": "preflight_reads_gold_before_seal", "evidence": "gmem_research/src/gmem/fixv3_dingo/__main__.py cmd_preflight -> lock.baseline reads score/gold.jsonl", "finding": "historical process parsed gold before seal"},
        {"item": "verify_final_existence_only", "evidence": "gmem_research/src/gmem/fixv3_dingo/__main__.py cmd_verify_final checks eval files with is_file", "finding": "some metrics were checked for existence only"},
        {"item": "guard_write_implies_read", "evidence": "gmem_research/src/gmem/fixv3_dingo/guard.py read check allows write roots", "finding": "historical guard merged read and write permission"},
        {"item": "seed_and_inference_mode", "evidence": "gmem_research/src/gmem/fixv3_dingo/worker.py", "finding": "no explicit per-arm seed reset or inference_mode in the historical worker"},
        {"item": "test_coverage", "evidence": "gmem_research/runs/fixv3_dingo_joint_01/tests/cpu_tests.xml", "finding": "historical XML recorded 16 passes; that is a historical result only"},
        {"item": "isolation", "evidence": "worker tickets and guard logs", "finding": "no generation worker read of answers was found; absolute isolation is not proven"},
    ]
    failed = [c["name"] for c in checks if not c["pass"]]
    require(not failed, "HOLD_CPU", f"unexplained differences: {failed}", failed)

    (ctx.o / "cpu").mkdir(parents=True, exist_ok=True)
    (ctx.d / "cpu").mkdir(parents=True, exist_ok=True)
    write_jsonl(ctx.d / "cpu" / "slots.jsonl", slot_out)
    write_jsonl(ctx.d / "cpu" / "groups.jsonl", group_out)
    write_json(ctx.o / "cpu" / "checks.json", {"base": base, "parents": parents, "checks": checks, "deviations": deviations, "trajectory": traj, "e17": e17_counts, "meter": meter, "meter_final_attempt": final_meter})
    write_json(ctx.o / "cpu" / "metrics.json", {m: methods[m]["table"] for m in methods})
    write_json(ctx.o / "cpu" / "bootstrap.json", boot)
    write_json(ctx.o / "cpu" / "archive_diff.json", arch)
    write_json(ctx.o / "cpu" / "exposure_counts.json", expo)
    lines = ["# ERRATA", "", "Historical CPU recomputation. Listed deviations that match the expected corrections pass and remain marked as historical non-compliance.", ""]
    for c in checks:
        lines.append(f"- {c['name']}: pass={c['pass']} old={json.dumps(c['old'], ensure_ascii=False)} recomputed={json.dumps(c['recomputed'], ensure_ascii=False)} expected={json.dumps(c['expected'], ensure_ascii=False)} impact={c['impact']}")
    lines += ["", "## Process deviations", ""]
    for d in deviations:
        lines.append(f"- {d['item']}: {d['finding']} ({d['evidence']})")
    write_text(ctx.o / "cpu" / "ERRATA.md", "\n".join(lines) + "\n")
    # edits table for the trajectory erratum
    edit_rows = []
    for seq in range(1, 58):
        req = read_json(ctx.g / "requests" / f"{seq:03d}.json")
        for r in req["rounds"]:
            for p, old, new in r["edits"]:
                edit_rows.append({"seq": seq, "request_id": req["raw"]["request_id"], "t": r["t"], "p": p, "old": old, "new": new})
    write_jsonl(ctx.d / "cpu" / "edits.jsonl", edit_rows)
    return {"checks": len(checks), "failed": failed, "decision": verdict, "tables": {m: methods[m]["table"] for m in methods}}
