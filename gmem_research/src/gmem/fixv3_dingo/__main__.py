"""CLI of FIXV3_DINGO_JOINT_01 (§10). CPU commands never touch CUDA."""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path

from gmem.fixv3_dingo import BANNER, PROTOCOL
from gmem.fixv3_dingo.util import (EXIT_HOLD, EXIT_OK, EXIT_VIOLATION, EXIT_WAIT, Ctx, FileLock, Hold, Wait, append_jsonl, csha, git, now, read_json,
                                   read_jsonl, require, sha_file, write_json, write_jsonl)

ORDER = ["bootstrap", "preflight", "cpu", "freeze", "ready", "dispatch", "raw", "seal", "compare", "report", "final", "deliver"]
ENV_KEYS = ("CUDA_VISIBLE_DEVICES", "DGO_ALLOWED_VISIBLE", "PYTHONHASHSEED", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "TRITON_CACHE_DIR", "HF_MODULES_CACHE", "TMPDIR")


def parser():
    p = argparse.ArgumentParser(prog="gmem.fixv3_dingo")
    p.add_argument("--config", required=True)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("bootstrap", "preflight", "freeze", "dispatch", "seal", "compare", "report", "deliver", "status"):
        s = sub.add_parser(name)
        if name == "dispatch":
            s.add_argument("--resume", action="store_true")
    sub.add_parser("verify").add_argument("scope", choices=["cpu", "ready", "raw", "final"])
    return p


def ctx_of(args) -> Ctx:
    from gmem.fixv3_dingo import config

    cfg_path = Path(args.config).resolve()
    root = Path(git(cfg_path.parent, "rev-parse", "--show-toplevel").strip())
    return Ctx(root, config.load(cfg_path), cfg_path)


def status(ctx) -> dict:
    path = ctx.o1 / "status.json"
    return read_json(path) if path.is_file() else {"stage": None, "completed": [], "execution": "NOT_STARTED"}


def advance(ctx, stage, **extra) -> None:
    st = status(ctx)
    if stage not in st["completed"]:
        st["completed"].append(stage)
    st.update({"stage": stage, "execution": "RUNNING", **extra})
    write_json(ctx.o1 / "status.json", st)


def need(ctx, stage) -> None:
    require(stage in status(ctx)["completed"], "HOLD_GATE", f"stage {stage} not complete")


def event(ctx, name, **payload) -> None:
    append_jsonl(ctx.o1 / "events.jsonl", {"at": now(), "event": name, **payload})


# ---------------------------------------------------------------- bootstrap
def cmd_bootstrap(ctx) -> dict:
    import subprocess

    from gmem.fixv3_dingo import dfa, lock

    for d in (ctx.o1, ctx.d1, ctx.w, ctx.w / "tmp", ctx.w / "triton", ctx.w / "hf_modules"):
        d.mkdir(parents=True, exist_ok=True)
    base = lock.check_base(ctx)
    snap = lock.snapshot(ctx)
    if not (ctx.o1 / "parent_before.json").is_file():
        write_json(ctx.o1 / "parent_before.json", {"at": now(), "files": snap, "summary_sha256": csha(snap), "count": len(snap)})
    lock.check_locked(ctx)
    copy = dfa.build_copy(ctx)
    write_json(ctx.w / "vendor_copy.json", copy)
    probe = ("import sys, json, torch, transformers, peft, numpy, yaml, dill, lark, tqdm, pytest, rust_dfa\n"
             "d = rust_dfa.RegexDFA(); d.initialize('a(b|c)*d')\n"
             "import importlib.machinery, pathlib\n"
             "ext = [str(f) for f in pathlib.Path(rust_dfa.__file__).parent.iterdir() if f.name.endswith(tuple(importlib.machinery.EXTENSION_SUFFIXES))]\n"
             "print(json.dumps({'python': sys.version.split()[0], 'torch': torch.__version__, 'transformers': transformers.__version__, 'peft': peft.__version__, 'rust_dfa': rust_dfa.__file__, 'rust_dfa_extension': ext, 'exe': sys.executable}))")
    chosen, tried = None, []
    for cand in (ctx.v / ".venv/bin/python", ctx.pkg / ".venv/bin/python"):
        if not cand.exists():
            tried.append({"python": str(cand), "error": "missing"})
            continue
        run = subprocess.run([str(cand), "-c", probe], capture_output=True, text=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": "", "HF_HUB_OFFLINE": "1"})
        info = json.loads(run.stdout.strip().splitlines()[-1]) if run.returncode == 0 else {"error": run.stderr[-400:]}
        tried.append({"python": str(cand), **info})
        if run.returncode == 0 and (info["python"], info["torch"], info["transformers"], info["peft"]) == ("3.11.18", "2.6.0+cu124", "4.57.0", "0.17.1") and len(info["rust_dfa_extension"]) == 1:
            chosen = str(cand)
            break
    require(chosen is not None, "HOLD_ENV", f"no environment matches: {tried}")
    (ctx.w / "python.path").write_text(chosen + "\n", encoding="utf-8")
    write_json(ctx.o1 / "env" / "bootstrap.json", {"at": now(), "base": base, "chosen": chosen, "tried": tried, "vendor_copy_files": len(copy)})
    advance(ctx, "bootstrap")
    return {"python": chosen, "vendor_copy_files": len(copy)}


# ---------------------------------------------------------------- preflight
def cmd_preflight(ctx) -> dict:
    from transformers import AutoTokenizer

    from gmem.fixv3_dingo import dfa, lock

    need(ctx, "bootstrap")
    out = {"base": lock.check_base(ctx), "locked": len(lock.check_locked(ctx)), "cross": lock.check_cross(ctx), "models": lock.check_models(ctx)}
    copy = read_json(ctx.w / "vendor_copy.json")
    dfa.check_copy(ctx, copy)
    dfa.activate(ctx)
    tok = dfa.tokenizer(ctx)
    store = dfa.build_store(ctx, tok, allow_build=True)
    out["dfa"] = dfa.describe(ctx, store, tok)
    qwen = AutoTokenizer.from_pretrained(str(ctx.qwen), local_files_only=True)
    require(qwen.eos_token_id == 151645, "HOLD_ENV", "Qwen EOS")
    rows = lock.inputs(ctx)
    canv = lock.canvases(ctx, tok, rows)
    out["canvases"] = {"rows": len(canv), "total_length": sum(c["length"] for c in canv), "max_length": max(c["length"] for c in canv)}
    out["baseline_anchors"] = lock.baseline(ctx, {"illada": tok, "ar": qwen})["anchors"]
    before = read_json(ctx.o1 / "parent_before.json")["files"]
    diff = lock.snapshot_diff(before, lock.snapshot(ctx))
    require(not any(diff.values()), "HOLD_PARENT", f"parent files changed during preflight: {diff}")
    write_json(ctx.o1 / "env" / "preflight.json", {**out, "at": now()})
    advance(ctx, "preflight")
    return {"anchors": out["baseline_anchors"], "dfa_states": out["dfa"]["num_states"], "dfa_edges": out["dfa"]["edges"], "canvases": out["canvases"]}


def cmd_verify_cpu(ctx) -> dict:
    need(ctx, "preflight")
    path = ctx.w / "cpu_tests.xml"
    require(path.is_file(), "HOLD_TESTS", "missing cpu_tests.xml")
    cases = list(ET.parse(path).getroot().iter("testcase"))
    failed = [c.get("name") for c in cases if c.find("failure") is not None or c.find("error") is not None]
    skipped = [c.get("name") for c in cases if c.find("skipped") is not None]
    require(cases and not failed and not skipped, "HOLD_TESTS", f"tests={len(cases)} failed={failed[:5]} skipped={skipped[:5]}")
    from gmem.fixv3_dingo import lock

    rec = {"tests": len(cases), "failed": 0, "skipped": 0, "xml_sha256": sha_file(path), "files": lock.code_files(ctx), "at": now()}
    write_json(ctx.o1 / "tests" / "cpu_tests.json", rec)
    (ctx.o1 / "tests").mkdir(parents=True, exist_ok=True)
    (ctx.o1 / "tests" / "cpu_tests.xml").write_bytes(path.read_bytes())
    advance(ctx, "cpu")
    return {"tests": len(cases), "failed": 0, "skipped": 0}


# ---------------------------------------------------------------- freeze
def cmd_freeze(ctx) -> dict:
    from gmem.fixv3_dingo import lock

    need(ctx, "cpu")
    tested = read_json(ctx.o1 / "tests" / "cpu_tests.json")["files"]
    require(lock.code_files(ctx) == tested, "HOLD_DRIFT", "code changed after the CPU tests")
    head = git(ctx.root, "rev-parse", "HEAD").strip()
    for rel, info in tested.items():
        blob = git(ctx.root, "rev-parse", f"HEAD:{rel}").strip()
        require(git(ctx.root, "hash-object", str(ctx.root / rel)).strip() == blob, "HOLD_GIT", f"not committed: {rel}")
    if ctx.lock("protocol.json").is_file():
        lock.check_code_lock(ctx)
        return {"freeze_sha256": (ctx.o1 / "freeze_sha256.txt").read_text().strip(), "idempotent": True}
    pre = read_json(ctx.o1 / "env" / "preflight.json")
    from gmem.fixv3_dingo import dfa

    dfa.check_copy(ctx, read_json(ctx.w / "vendor_copy.json"))
    dfa.activate(ctx)
    tok = dfa.tokenizer(ctx)
    canv = lock.canvases(ctx, tok, lock.inputs(ctx))
    write_json(ctx.lock("parent.json"), {"locked": lock.LOCKED, "cross": pre["cross"], "models": pre["models"], "parent_snapshot_sha256": read_json(ctx.o1 / "parent_before.json")["summary_sha256"]})
    write_json(ctx.lock("code.json"), {"head_at_freeze": head, "files": tested, "vendor_copy": read_json(ctx.w / "vendor_copy.json")})
    write_json(ctx.lock("environment.json"), read_json(ctx.o1 / "env" / "bootstrap.json"))
    write_json(ctx.lock("dfa.json"), pre["dfa"])
    write_jsonl(ctx.lock("canvases.jsonl"), canv)
    protocol = {"protocol": PROTOCOL, "run_id": ctx.cfg["run_id"], "config": ctx.cfg, "locks": {n: sha_file(ctx.lock(n)) for n in ("parent.json", "code.json", "environment.json", "dfa.json", "canvases.jsonl")},
                "expected": {"requests": 57, "slots": 119, "rounds": 3648, "forwards": 7296, "decode_calls": 7616, "first_reveals": 11424, "input_positions": 29490944},
                "anchors": lock.ANCHORS, "banner": BANNER}
    write_json(ctx.lock("protocol.json"), protocol)
    digest = sha_file(ctx.lock("protocol.json"))
    (ctx.o1 / "freeze_sha256.txt").write_text(digest + "\n", encoding="utf-8")
    advance(ctx, "freeze", freeze_sha256=digest)
    return {"freeze_sha256": digest, "head": head}


def cmd_verify_ready(ctx) -> dict:
    from gmem.fixv3_dingo import dfa, lock

    need(ctx, "freeze")
    lock.check_locked(ctx)
    lock.check_code_lock(ctx)
    protocol = read_json(ctx.lock("protocol.json"))
    for name, digest in protocol["locks"].items():
        require(sha_file(ctx.lock(name)) == digest, "HOLD_DRIFT", f"lock {name}")
    require(sha_file(ctx.lock("protocol.json")) == (ctx.o1 / "freeze_sha256.txt").read_text().strip(), "HOLD_DRIFT", "protocol digest")
    dfa.check_copy(ctx, read_json(ctx.lock("code.json"))["vendor_copy"])
    advance(ctx, "ready")
    return {"status": "READY"}


# ---------------------------------------------------------------- dispatch
def cmd_dispatch(ctx, resume: bool) -> dict:
    from gmem.fixv3_dingo import lock, runtime

    need(ctx, "ready")
    cmd_verify_ready(ctx)
    python = (ctx.w / "python.path").read_text().strip()
    before = len(runtime.pending(ctx))
    out = runtime.dispatch(ctx, python, resume)
    after = lock.snapshot_diff(read_json(ctx.o1 / "parent_before.json")["files"], lock.snapshot(ctx))
    require(not any(after.values()), "HOLD_PARENT", f"parent files changed during dispatch: {after}")
    advance(ctx, "dispatch")
    return {**out, "pending_before": before, "pending_after": len(runtime.pending(ctx))}


# ---------------------------------------------------------------- raw verification and replay
def load_requests(ctx) -> list[dict]:
    files = sorted((ctx.d1 / "requests").glob("[0-9][0-9][0-9].json"))
    require([f.name for f in files] == [f"{s:03d}.json" for s in range(1, 58)], "HOLD_INCOMPLETE", f"{len(files)} terminal files")
    return [read_json(f) for f in files]


def merged_raw(ctx, reqs) -> tuple[bytes, bytes]:
    from gmem.fixv3_dingo.util import line_bytes

    raw = b"".join(line_bytes(r["raw"]) for r in reqs)
    rounds = b"".join(line_bytes(x) for r in reqs for x in r["rounds"])
    return raw, rounds


def verify_raw(ctx) -> dict:
    from types import SimpleNamespace

    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source
    from gmem.experiment.h_explore_eval_generate import _dlm_fill_ids

    from gmem.fixv3_dingo import dfa, lock, replay

    rows = lock.inputs(ctx)
    reqs = load_requests(ctx)
    raw_path, rounds_path = ctx.d1 / "pred/raw/FIX-J+DINGO.jsonl", ctx.d1 / "trace/rounds.jsonl"
    raw_bytes, rounds_bytes = merged_raw(ctx, reqs)
    if ctx.lock("raw.json").is_file():
        old = read_json(ctx.lock("raw.json"))
        if raw_path.is_file() and __import__("hashlib").sha256(raw_bytes).hexdigest() != old["raw_sha256"]:
            raise Hold("HOLD_DRIFT", "raw files changed after locking")
    lockrec = {"raw_sha256": __import__("hashlib").sha256(raw_bytes).hexdigest(), "rounds_sha256": __import__("hashlib").sha256(rounds_bytes).hexdigest(),
               "requests": {f"{r['raw']['seq']:03d}": sha_file(ctx.request_file(r["raw"]["seq"])) for r in reqs}, "attempts_sha256": sha_file(ctx.o1 / "runtime/attempts.jsonl")}
    if ctx.lock("raw.json").is_file():
        require(read_json(ctx.lock("raw.json")) == lockrec, "HOLD_DRIFT", "raw files changed after locking")
    else:
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        rounds_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(raw_bytes)
        rounds_path.write_bytes(rounds_bytes)
        write_json(ctx.lock("raw.json"), lockrec)
    dfa.check_copy(ctx, read_json(ctx.lock("code.json"))["vendor_copy"])
    dfa.activate(ctx)
    tok = dfa.tokenizer(ctx)
    store = dfa.build_store(ctx, tok, allow_build=False)
    dfa.check_locked(store, read_json(ctx.lock("dfa.json")))
    banned = set(tok.all_special_ids or []) | {5}
    stub = SimpleNamespace(tokenizer=tok, mask_id=5)
    freeze_sha = (ctx.o1 / "freeze_sha256.txt").read_text().strip()
    endpoint = read_json(ctx.b / "locks/endpoints.json")["endpoints"]["FIX"]
    results, first = [], []
    for seq, (rec, req) in enumerate(zip(rows, reqs), 1):
        raw, rounds = req["raw"], req["rounds"]
        require(raw["seq"] == seq and raw["request_id"] == rec["request_id"] and raw["freeze_sha256"] == freeze_sha and raw["checkpoint_sha256"] == endpoint["adapter_model_sha256"]
                and raw["adapter_tensors_digest"] == endpoint["tensors_digest"] and raw["run_id"] == ctx.cfg["run_id"] and raw["arm"] == ctx.cfg["arm"], "HOLD_REPLAY", f"provenance seq {seq}")
        ids, slots = _dlm_fill_ids(stub, pseudo_source(rec), rec["plan"], rec["plan"]["n"])
        require(all(r["seq"] == seq and r["request_id"] == rec["request_id"] for r in rounds), "HOLD_REPLAY", f"round identity seq {seq}")
        res = replay.replay_request(ids, slots, raw, rounds, store, banned, digest)
        for s in raw["slots"]:
            cut = s["token_ids"].index(2) if 2 in s["token_ids"] else None
            require(s["text"] == tok.decode(s["token_ids"] if cut is None else s["token_ids"][:cut], skip_special_tokens=True), "HOLD_REPLAY", f"slot text seq {seq}")
        results.append({"seq": seq, **res})
        first.append(res["first_commits"])
    parity = replay.first_round_parity(first, read_jsonl(ctx.t / "pred/raw/FIX-J.jsonl"))
    totals = {"rounds": sum(r["rounds"] for r in results), "edits": sum(r["edits"] for r in results)}
    out = {"requests": 57, "replay": "PASS", "totals": totals, "first_round_parity": parity, "raw_lock": lockrec}
    write_json(ctx.o1 / "tests" / "replay.json", out)
    require(parity["groups"] == 57 and parity["first_reveals"] == lock.FIRST_REVEALS and not parity["mismatching_requests"], "HOLD_PARITY", f"first round differs: {parity}")
    require(totals["rounds"] == 3648, "HOLD_REPLAY", "round total")
    return out


def cmd_verify_raw(ctx) -> dict:
    need(ctx, "dispatch")
    out = verify_raw(ctx)
    advance(ctx, "raw")
    return {"replay": out["replay"], "first_round_parity": out["first_round_parity"], "totals": out["totals"]}


# ---------------------------------------------------------------- seal
def derive_rows(ctx) -> list[dict]:
    import re

    from gmem.ab_b13 import infer

    from gmem.fixv3_dingo import compare, dfa

    tok = dfa.tokenizer(ctx)
    pattern = json.loads((ctx.w / "vendor_copy/schema_regex.json").read_text(encoding="utf-8"))[ctx.cfg["schema"]]
    store = dfa.build_store(ctx, tok, allow_build=False)
    rows = read_jsonl(ctx.t / "infer/inputs.jsonl")
    raw_lines = (ctx.d1 / "pred/raw/FIX-J+DINGO.jsonl").read_bytes().split(b"\n")
    out = []
    for seq, rec in enumerate(rows, 1):
        raw = json.loads(raw_lines[seq - 1])
        shim = {"slots": [{"index": s["index"], "status": s["status"], "token_ids": s["token_ids"]} for s in raw["slots"]], "steps": 64}
        d = infer.derive(tok, rec, shim)
        slots = []
        for s, ds in zip(raw["slots"], d["slots"]):
            item = compare.parse(ds["text"])[0]
            diag = compare.slot_diag(ds["text"], item, ds["eos"], ds["eos_index"], sum(t == 5 for t in s["token_ids"]), pattern)
            reach = store.reachable_states(s["token_ids"], store.initial_state)
            diag.update(dfa_accepting=not reach.isdisjoint(store.final_states), graph_text_agree=(not reach.isdisjoint(store.final_states)) == bool(re.fullmatch(pattern, ds["text"])))
            slots.append(diag)
        out.append({"seq": seq, "request_id": rec["request_id"], "raw_line_sha256": __import__("hashlib").sha256(raw_lines[seq - 1] + b"\n").hexdigest(),
                    **{k: d[k] for k in ("slots", "slot_status", "parsed_items", "legacy_valid", "all_nonblank", "strict_valid", "nonblank_value_slots", "error_code")}, "slot_checks": slots})
    return out


def cmd_seal(ctx) -> dict:
    need(ctx, "raw")
    verify_raw(ctx)
    seal_path = ctx.d1 / "pred/seal.json"
    derived = derive_rows(ctx)
    from gmem.fixv3_dingo.util import line_bytes

    data = b"".join(line_bytes(r) for r in derived)
    path = ctx.d1 / "pred/FIX-J+DINGO.jsonl"
    if seal_path.is_file():
        seal = read_json(seal_path)
        require(path.read_bytes() == data and sha_file(path) == seal["derived_sha256"], "HOLD_DRIFT", "derived rows changed after seal")
        return {"status": "SEALED", "idempotent": True}
    path.write_bytes(data)
    raw_lock = read_json(ctx.lock("raw.json"))
    replay = read_json(ctx.o1 / "tests/replay.json")
    seal = {"run_id": ctx.cfg["run_id"], "freeze_sha256": (ctx.o1 / "freeze_sha256.txt").read_text().strip(), "raw_lock_sha256": sha_file(ctx.lock("raw.json")),
            "derived_sha256": sha_file(path), "requests": 57, "slots": 119, "legacy_valid": sum(r["legacy_valid"] for r in derived), "strict_valid": sum(r["strict_valid"] for r in derived),
            "replay": replay["replay"], "first_round_parity": replay["first_round_parity"], "adapter_sha256": read_json(ctx.b / "locks/endpoints.json")["endpoints"]["FIX"]["adapter_model_sha256"],
            "dfa_edge_sha256": read_json(ctx.lock("dfa.json"))["edge_sha256"], "raw_sha256": raw_lock["raw_sha256"], "rounds_sha256": raw_lock["rounds_sha256"], "sealed_at": now()}
    write_json(seal_path, seal)
    advance(ctx, "seal")
    return {k: seal[k] for k in ("requests", "slots", "legacy_valid", "strict_valid", "derived_sha256")}


# ---------------------------------------------------------------- compare
def cmd_compare(ctx) -> dict:
    from gmem.fixv3_dingo import compare, lock

    need(ctx, "seal")
    rows = lock.inputs(ctx)
    gold = {g["request_id"]: g for g in read_jsonl(ctx.t / "score" / "gold.jsonl")}
    base = {a: read_jsonl(ctx.t / "pred" / f"{a}.jsonl") for a in ("FIX-J", "AR")}
    table = compare.baseline_table(rows, base, gold, ctx.cfg["schema"])
    for m, want in lock.ANCHORS.items():
        require(tuple(table["anchors"][m]) == want, "HOLD_BASELINE", f"{m} anchor changed")
    pattern = json.loads((ctx.w / "vendor_copy/schema_regex.json").read_text(encoding="utf-8"))[ctx.cfg["schema"]]
    dgo = read_jsonl(ctx.d1 / "pred/FIX-J+DINGO.jsonl")
    dgo_slots = [r["slot_checks"] for r in dgo]
    dgo_strict = [all(s["slot_strict"] for s in g) for g in dgo_slots]
    require(dgo_strict == [r["strict_valid"] for r in dgo] and [all(s["item_ok"] for s in g) for g in dgo_slots] == [r["legacy_valid"] for r in dgo], "HOLD_SCORE", "independent strict/legacy differs from B13 derive")
    groups = {"FIX-J": table["groups"]["FIX-J"], "CLOSE": table["groups"]["CLOSE"], "CLOSE_REGEX": table["groups"]["CLOSE_REGEX"], "AR": table["groups"]["AR"],
              "FIX-J+DINGO": compare.method_groups(rows, dgo_slots, dgo_strict, gold)}
    ns = [r["plan"]["n"] for r in rows]
    summary = {m: compare.summarize(groups[m], [s for i, r in enumerate(rows) for s in (dgo_slots[i] if m == "FIX-J+DINGO" else table["slots"].get(m, table["slots"]["CLOSE"])[i])], [g["strict"] for g in groups[m]], ns) for m in groups}
    for m in summary:
        summary[m]["strict_group_slots"] = sum(n for n, g in zip(ns, groups[m]) if g["strict"])
    summary["FIX-J+DINGO"]["legacy_groups"] = sum(r["legacy_valid"] for r in dgo)
    summary["FIX-J+DINGO"]["B"] = str(compare.b_metric(rows, [r["legacy_valid"] for r in dgo], [r["nonblank_value_slots"] for r in dgo]))
    paired = compare.paired(rows, groups)
    boot = compare.bootstrap(rows, groups, ctx.cfg["bootstrap"]["seed"], ctx.cfg["bootstrap"]["replicates"])
    main = boot["pairs"]["FIX-J+DINGO-CLOSE"]
    S, Uc, Fc = summary["FIX-J+DINGO"]["S"], summary["FIX-J+DINGO"]["U_clean"], summary["FIX-J+DINGO"]["F_clean"]
    verdict = compare.decide(S, Uc, Fc, main["U_clean"]["ci_low"], main["F_clean"]["ci_low"])
    ev = ctx.d1 / "eval"
    write_jsonl(ev / "close.jsonl", table["close_rows"])
    labels = table["strata_labels"]
    slots_rows, k = [], 0
    for i, rec in enumerate(rows):
        for j in range(rec["plan"]["n"]):
            slots_rows.append({"seq": i + 1, "request_id": rec["request_id"], "slot": j, "n": rec["plan"]["n"], "stratum": labels[k], "e17": labels[k] == "E" and table["slots"]["FIX-J"][i][j]["text"] in compare.E17_TEXTS,
                               **{m: {kk: src[kk] for kk in ("text", "item_ok", "slot_strict", "eos", "eos_index", "regex_ok", "scope")} for m, src in
                                  (("FIX-J", table["slots"]["FIX-J"][i][j]), ("CLOSE", table["slots"]["CLOSE"][i][j]), ("FIX-J+DINGO", dgo_slots[i][j]), ("AR", table["slots"]["AR"][i][j]))}})
            k += 1
    write_jsonl(ev / "slots.jsonl", slots_rows)
    write_jsonl(ev / "paired.jsonl", paired)
    write_json(ev / "bootstrap.json", boot)
    flips = [{"seq": p["seq"], "request_id": p["request_id"], "CLOSE": p["CLOSE"]["strict"], "DGO": p["FIX-J+DINGO"]["strict"]} for p in paired if p["CLOSE"]["strict"] != p["FIX-J+DINGO"]["strict"]]
    changed = [{"seq": p["seq"], "request_id": p["request_id"], "dU_clean": p["DGO-CLOSE"]["U_clean"], "dF_clean": p["DGO-CLOSE"]["F_clean"]} for p in paired if p["DGO-CLOSE"]["U_clean"] or p["DGO-CLOSE"]["F_clean"]]
    metrics = {"summary": summary, "anchors_reproduced": True, "strata": table["strata"], "decision_inputs": {"S": S, "U_clean": Uc, "F_clean": Fc, "ci_U_clean_low": main["U_clean"]["ci_low"], "ci_F_clean_low": main["F_clean"]["ci_low"]},
               "verdict": verdict, "strict_flips_vs_close": flips, "u_or_f_clean_changes_vs_close": changed,
               "graph_text_disagreements": sum(1 for g in dgo_slots for s in g if not s["graph_text_agree"]), "dfa_accepting_slots": sum(1 for g in dgo_slots for s in g if s["dfa_accepting"])}
    write_json(ev / "metrics.json", metrics)
    decision = {"engineering": "SEALED", "research_verdict": verdict, "semantic": "NOT_ASSESSED", "coordination": "NOT_ESTIMABLE", "next_allowed": "REPORT_ONLY", "review_started": False,
                "fix_s_started": False, "formal": False, "b13_unchanged": True, "inputs": metrics["decision_inputs"]}
    write_json(ctx.o1 / "decision.json", decision)
    advance(ctx, "compare")
    return {"verdict": verdict, "DGO": {k: summary["FIX-J+DINGO"][k] for k in ("legacy_groups", "S", "U", "U_clean", "F", "F_clean")}}


# ---------------------------------------------------------------- report, final, deliver
def cmd_report(ctx) -> dict:
    from gmem.fixv3_dingo import report

    need(ctx, "compare")
    out = report.write(ctx)
    advance(ctx, "report")
    return out


def cmd_verify_final(ctx) -> dict:
    from gmem.fixv3_dingo import lock

    need(ctx, "report")
    checks = []
    lock.check_locked(ctx)
    lock.check_code_lock(ctx)
    verify_raw(ctx)
    checks.append("raw_replay")
    require(sha_file(ctx.d1 / "pred/FIX-J+DINGO.jsonl") == read_json(ctx.d1 / "pred/seal.json")["derived_sha256"], "HOLD_DRIFT", "derived file")
    before = read_json(ctx.o1 / "parent_before.json")["files"]
    after = lock.snapshot(ctx)
    diff = lock.snapshot_diff(before, after)
    write_json(ctx.o1 / "parent_after.json", {"at": now(), "files": after, "summary_sha256": csha(after), "count": len(after), "diff": diff})
    require(not any(diff.values()), "HOLD_PARENT", f"parent files changed: {diff}")
    for rel in ("eval/metrics.json", "eval/paired.jsonl", "eval/slots.jsonl", "eval/bootstrap.json", "eval/close.jsonl"):
        require((ctx.d1 / rel).is_file(), "HOLD_SCORE", rel)
    result = {"ok": True, "checks": checks + ["locked_parent", "code_lock", "derived_seal", "parent_snapshot_unchanged", "eval_files"], "at": now()}
    write_json(ctx.o1 / "verify.json", result)
    advance(ctx, "final")
    return result


def cmd_deliver(ctx) -> dict:
    from gmem.fixv3_dingo import deliver

    need(ctx, "final")
    out = deliver.build(ctx)
    advance(ctx, "deliver", execution="DELIVERED_WAIT_REVIEW")
    return out


def cmd_status(ctx) -> dict:
    from gmem.fixv3_dingo import runtime

    st = status(ctx)
    done = [s for s in range(1, 58) if ctx.request_file(s).is_file()] if ctx.d1.is_dir() else []
    nxt = next((s for s in ORDER if s not in st["completed"]), None)
    return {"stage": st["stage"], "execution": st["execution"], "completed": st["completed"], "terminal_requests": len(done), "next_command": nxt}


def execute(ctx, args) -> dict:
    c = args.command
    if c == "bootstrap":
        return cmd_bootstrap(ctx)
    if c == "status":
        return cmd_status(ctx)
    return {"preflight": cmd_preflight, "freeze": cmd_freeze, "seal": cmd_seal, "compare": cmd_compare, "report": cmd_report, "deliver": cmd_deliver}.get(c, lambda _c: None)(ctx) if c != "dispatch" and c != "verify" else (
        cmd_dispatch(ctx, args.resume) if c == "dispatch" else {"cpu": cmd_verify_cpu, "ready": cmd_verify_ready, "raw": cmd_verify_raw, "final": cmd_verify_final}[args.scope](ctx))


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    started = now()
    code, payload = EXIT_OK, {}
    ctx = None
    try:
        ctx = ctx_of(args)
        if args.command in ("status",):
            payload = execute(ctx, args)
        else:
            with FileLock(ctx.w / "command.lock"):
                payload = execute(ctx, args)
    except Wait as exc:
        code, payload = EXIT_WAIT, {"status": exc.code, "reason": str(exc)}
    except Hold as exc:
        code, payload = (EXIT_VIOLATION if exc.code == "HOLD_GUARD" else EXIT_HOLD), {"status": exc.code, "reason": str(exc), "evidence": exc.evidence}
        if ctx is not None:
            write_json(ctx.o1 / "status.json", {**status(ctx), "execution": exc.code, "first_error": str(exc), "evidence": exc.evidence})
    except Exception:
        traceback.print_exc()
        code, payload = EXIT_HOLD, {"status": "HOLD_IMPL", "reason": "unexpected exception"}
    if ctx is not None and ctx.o1.is_dir():
        append_jsonl(ctx.o1 / "commands.jsonl", {"argv": sys.argv[1:], "env": {k: os.environ.get(k) for k in ENV_KEYS}, "started_at": started, "finished_at": now(), "exit_code": code, "command": args.command})
    print(json.dumps({"command": args.command, "exit_code": code, **payload}, ensure_ascii=False, indent=1, default=str))
    return code


if __name__ == "__main__":
    sys.exit(main())
