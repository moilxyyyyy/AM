"""EXP2 runner. Non-privileged generation is sealed before gold scoring."""

from __future__ import annotations

import csv
import json
import math
import multiprocessing as mp
import traceback
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from peft import PeftModel

from gmem.experiment.h_explore import load_tokenizers, sha_bytes
from gmem.experiment.h_explore_eval import (
    ADAPTER_SHA,
    ARMS,
    EVAL_BANNER,
    EVAL_PROTOCOL,
    build_manifest,
    load_inner_dev_t2,
    load_v2_ledger,
    population_flags,
    preflight_exp2,
    write_eval_lock,
)
from gmem.experiment.h_explore_eval_artifacts import (
    cost_rows,
    extra_population_counts,
    full_metric_rows,
    plan_metric_rows,
    score_rule_baselines,
    summarize_plans,
    summarize_writes,
)
from gmem.experiment.h_explore_eval_generate import (
    apply_plan,
    generate_ar,
    generate_dlm_fill,
    generate_dlm_span,
    parse_items,
    parse_plan,
)
from gmem.experiment.private_root import require_private_root
from gmem.manifests import write_json
from gmem.models.adapters import Backend
from gmem.models.length_guard import view_payload
from gmem.models.prompt_v3 import chat_ids, encode_text, plan_json, special_token_strings
from gmem.models.views_v3 import build_h
from gmem.state.schema_v3 import canon_for, plan_and_new
from gmem.state.score_v3 import score_v1, score_v3
from gmem.state.wire import project_arm

csv.field_size_limit(10_000_000)

DEVICES = {"ar": "cuda:0", "illada": "cuda:1"}
PROVISIONAL_S = 32
ROLE_ARMS = {
    "ar": ("ar_v1", "ar_v3"),
    "illada": ("illada_v1", "illada_v3"),
}


def _project_old(old, schema):
    if schema == "value_only":
        return [[item[0]] for item in old]
    return [list(item) for item in old]


def _load_peft(config, arm, device):
    spec = ARMS[arm]
    backend = Backend(spec["role"], config["paths"][spec["model_key"]], device).load()
    adapter = Path(config["paths"]["package_root"]) / "runs" / "v3_h_exploratory_01" / "train" / arm / "adapter"
    model = PeftModel.from_pretrained(backend.model, adapter)
    model.eval()
    backend.model = model
    return backend


def _prompt(backend, source, mode):
    view = build_h(source)
    payload = view_payload(view, special_token_strings(backend.tokenizer))
    return chat_ids(backend.tokenizer, "T2", mode, payload)


def _plan_ok_both(plan, tokenizers) -> bool:
    text = plan_json(plan)
    for tok in tokenizers.values():
        if len(encode_text(tok, text)) > 95:
            return False
    return True


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()


def _pred_key(row: dict) -> tuple:
    return (row.get("uid"), row.get("arm"), row.get("method"), row.get("schema"))


def _role_path(priv_dir: Path, role: str) -> Path:
    return priv_dir / f"predictions_{role}.jsonl"


def _merge_raw(priv_dir: Path) -> list[dict]:
    merged = {}
    for path in (priv_dir / "predictions_raw.jsonl", _role_path(priv_dir, "ar"), _role_path(priv_dir, "illada")):
        for row in _read_jsonl(path):
            merged[_pred_key(row)] = row
    rows = list(merged.values())
    _write_jsonl(priv_dir / "predictions_raw.jsonl", rows)
    return rows


def _seed_role_files(priv_dir: Path) -> None:
    raw_rows = _read_jsonl(priv_dir / "predictions_raw.jsonl")
    for role, arms in ROLE_ARMS.items():
        path = _role_path(priv_dir, role)
        existing = {_pred_key(row) for row in _read_jsonl(path)}
        for row in raw_rows:
            if row.get("arm") in arms and _pred_key(row) not in existing:
                _append_jsonl(path, row)
                existing.add(_pred_key(row))


def _drop_methods(priv_dir: Path, methods: set[str]) -> None:
    for path in (priv_dir / "predictions_raw.jsonl", _role_path(priv_dir, "ar"), _role_path(priv_dir, "illada")):
        if not path.is_file():
            continue
        _write_jsonl(path, [row for row in _read_jsonl(path) if row.get("method") not in methods])


def _launch_workers(payloads: list[dict]) -> None:
    ctx = mp.get_context("spawn")
    procs = []
    for payload in payloads:
        proc = ctx.Process(target=exp2_worker, args=(payload,), name=f"exp2-{payload['role']}-{payload['phase']}")
        proc.start()
        procs.append(proc)
    failed = []
    for proc in procs:
        proc.join()
        if proc.exitcode != 0:
            failed.append((proc.name, proc.exitcode))
    if failed:
        raise RuntimeError(f"EXP2 worker failed: {failed}")


def exp2_worker(payload: dict) -> None:
    log_path = Path(payload["log_path"])
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"START {payload['role']} {payload['phase']}\n")
            log.flush()
            _exp2_worker_body(payload, log)
            log.write(f"DONE {payload['role']} {payload['phase']}\n")
    except Exception:
        with log_path.open("a", encoding="utf-8") as log:
            log.write(traceback.format_exc())
        raise


def _exp2_worker_body(payload: dict, log) -> None:
    config = payload["config"]
    priv_dir = Path(payload["priv_dir"])
    role = payload["role"]
    phase = payload["phase"]
    steps = payload.get("steps")
    sources, gold = load_inner_dev_t2(config)
    if phase != "privileged":
        gold = None
    manifest = json.loads((priv_dir / "evaluation_manifest_private.json").read_text(encoding="utf-8"))["rows"]
    man_by_uid = {row["uid"]: row for row in manifest}
    tokenizers = load_tokenizers(config)
    out_path = priv_dir / f"privileged_{role}.jsonl" if phase == "privileged" else _role_path(priv_dir, role)
    done = {_pred_key(row) for row in _read_jsonl(out_path)}
    loaded = {}

    def backend_for(arm):
        if arm not in loaded:
            for old in list(loaded):
                loaded[old].model = None
            loaded.clear()
            torch.cuda.empty_cache()
            loaded[arm] = _load_peft(config, arm, DEVICES[role])
            log.write(f"loaded {arm} on {DEVICES[role]}\n")
            log.flush()
        return loaded[arm]

    def record(row):
        key = _pred_key(row)
        if key in done:
            return
        _append_jsonl(out_path, row)
        done.add(key)
        log.write(f"{row.get('arm')} {row.get('method')} valid={row.get('valid')} skip={row.get('skip')} sec={row.get('seconds')}\n")
        log.flush()

    raw_rows = _read_jsonl(priv_dir / "predictions_raw.jsonl")
    plans = {(row["uid"], row["schema"], row["method"]): row for row in raw_rows if row.get("method") in {"P-A", "P-D"}}
    if phase == "full_plan":
        _worker_full_plan(role, sources, man_by_uid, backend_for, record, int(steps or PROVISIONAL_S))
    elif phase == "ad_sweep":
        _worker_ad_sweep(sources, man_by_uid, backend_for, record, plans, tokenizers)
    elif phase == "fill":
        _worker_fill(role, sources, man_by_uid, backend_for, record, plans, tokenizers, int(steps), raw_rows)
    elif phase == "privileged":
        _worker_privileged(role, sources, gold, man_by_uid, backend_for, record, tokenizers, int(steps))
    else:
        raise RuntimeError(f"unknown EXP2 phase: {phase}")
    for backend in loaded.values():
        backend.model = None
    torch.cuda.empty_cache()


def _worker_full_plan(role, sources, man_by_uid, backend_for, record, steps: int) -> None:
    for arm in ROLE_ARMS[role]:
        spec = ARMS[arm]
        backend = backend_for(arm)
        full_method = "AF" if role == "ar" else "DF"
        plan_method = "P-A" if role == "ar" else "P-D"
        for source in sources:
            meta = man_by_uid[source["uid"]]
            base = {
                "uid": source["uid"],
                "group_key": source["group_key"],
                "arm": arm,
                "schema": spec["schema"],
                "banner": EVAL_BANNER,
            }
            if meta["I_common"] != 1:
                for method, mode in ((full_method, "FULL"), (plan_method, "PLAN")):
                    record({**base, "method": method, "mode": mode, "skip": True, "error_code": "I_ZERO", "valid": False})
                continue
            for mode, width, method in (("FULL", 640, full_method), ("PLAN", 96, plan_method)):
                prompt = _prompt(backend, source, mode)
                if role == "ar":
                    gen = generate_ar(backend, prompt, width)
                    text = gen["text"]
                else:
                    gen = generate_dlm_span(backend, prompt, width, steps)
                    text = gen["slots"][0]["text"] if gen.get("slots") else ""
                parsed, err = (parse_items(text, spec["schema"]) if mode == "FULL" else parse_plan(text))
                record({
                    **base,
                    "method": method,
                    "mode": mode,
                    "text": text,
                    "parsed": parsed,
                    "valid": err is None,
                    "error_code": err,
                    "eos": gen.get("eos"),
                    "forwards": gen.get("forwards"),
                    "seconds": gen.get("seconds"),
                    "skip": False,
                    "decode_steps": None if role == "ar" else steps,
                })


def _worker_ad_sweep(sources, man_by_uid, backend_for, record, plans, tokenizers) -> None:
    dlm_v3 = backend_for("illada_v3")
    for steps in (16, 32, 64):
        for source in sources:
            meta = man_by_uid[source["uid"]]
            plan_row = plans.get((source["uid"], "value_label_time_scope", "P-A"))
            base = {
                "uid": source["uid"],
                "group_key": source["group_key"],
                "arm": "illada_v3",
                "schema": "value_label_time_scope",
                "method": f"AD_S{steps}",
                "mode": "FILL",
                "banner": EVAL_BANNER,
            }
            if meta["I_common"] != 1:
                record({**base, "skip": True, "error_code": "I_ZERO", "valid": False})
                continue
            if not plan_row or not plan_row.get("valid"):
                record({**base, "skip": False, "error_code": "plan_invalid", "valid": False})
                continue
            plan = plan_row["parsed"]
            if not _plan_ok_both(plan, tokenizers):
                record({**base, "skip": False, "error_code": "shared_plan_length", "valid": False})
                continue
            gen = generate_dlm_fill(dlm_v3, source, plan, steps, "joint")
            items, err = _parse_fill_slots(gen, "value_label_time_scope")
            record({
                **base,
                "text": gen.get("text"),
                "parsed": items if not err else None,
                "valid": err is None,
                "error_code": err,
                "forwards": gen.get("forwards"),
                "seconds": gen.get("seconds"),
                "skip": False,
                "plan": plan,
            })


def _worker_fill(role, sources, man_by_uid, backend_for, record, plans, tokenizers, steps: int, raw_rows: list[dict]) -> None:
    ad_locked = {
        (row["uid"], row["schema"]): row
        for row in raw_rows
        if row.get("method") == f"AD_S{steps}"
    }
    for schema, ar_arm, dlm_arm in (
        ("value_only", "ar_v1", "illada_v1"),
        ("value_label_time_scope", "ar_v3", "illada_v3"),
    ):
        arm = ar_arm if role == "ar" else dlm_arm
        backend = backend_for(arm)
        methods = (("AA", "P-A"), ("DA", "P-D")) if role == "ar" else (("AD", "P-A"), ("DD", "P-D"))
        for source in sources:
            meta = man_by_uid[source["uid"]]
            for method, plan_method in methods:
                base = {
                    "uid": source["uid"],
                    "group_key": source["group_key"],
                    "schema": schema,
                    "method": method,
                    "mode": "FILL",
                    "banner": EVAL_BANNER,
                    "arm": arm,
                }
                if meta["I_common"] != 1:
                    record({**base, "skip": True, "error_code": "I_ZERO", "valid": False})
                    continue
                if schema == "value_label_time_scope" and method == "AD":
                    reused = ad_locked.get((source["uid"], schema))
                    if reused:
                        copied = dict(reused)
                        copied["method"] = "AD"
                        record(copied)
                        continue
                plan_row = plans.get((source["uid"], schema, plan_method))
                if not plan_row or not plan_row.get("valid") or not _plan_ok_both(plan_row["parsed"], tokenizers):
                    record({**base, "skip": False, "error_code": "plan_invalid", "valid": False})
                    continue
                plan = plan_row["parsed"]
                if role == "ar":
                    items, err, seconds, forwards = _ar_fill(backend, source, plan, schema)
                else:
                    gen = generate_dlm_fill(backend, source, plan, steps, "joint")
                    items, err = _parse_fill_slots(gen, schema)
                    seconds, forwards = gen.get("seconds"), gen.get("forwards")
                record({
                    **base,
                    "parsed": items,
                    "valid": err is None,
                    "error_code": err,
                    "seconds": seconds,
                    "forwards": forwards,
                    "plan": plan,
                    "skip": False,
                })


def _worker_privileged(role, sources, gold, man_by_uid, backend_for, record, tokenizers, steps: int) -> None:
    for schema, ar_arm, dlm_arm in (("value_only", "ar_v1", "illada_v1"), ("value_label_time_scope", "ar_v3", "illada_v3")):
        arm = ar_arm if role == "ar" else dlm_arm
        backend = backend_for(arm)
        methods = (("OA", "joint"),) if role == "ar" else (("ODJ", "joint"), ("ODS", "serial"))
        for source in sources:
            plan, _new = plan_and_new(source["old_items"], gold[source["uid"]]["items"], schema)
            plan = {"drop": list(plan["drop"]), "n": int(plan["n"])}
            meta = man_by_uid[source["uid"]]
            for method, mode in methods:
                row = {
                    "uid": source["uid"],
                    "group_key": source["group_key"],
                    "schema": schema,
                    "method": method,
                    "plan": plan,
                    "banner": EVAL_BANNER,
                    "privileged": True,
                    "arm": arm,
                }
                if meta["I_common"] != 1:
                    row.update({"skip": True, "error_code": "I_ZERO", "valid": False})
                elif not _plan_ok_both(plan, tokenizers):
                    row.update({"skip": False, "error_code": "shared_plan_length", "valid": False})
                elif role == "ar":
                    items, err, seconds, forwards = _ar_fill(backend, source, plan, schema)
                    row.update({"parsed": items, "valid": err is None, "error_code": err, "seconds": seconds, "forwards": forwards, "skip": False})
                else:
                    gen = generate_dlm_fill(backend, source, plan, steps, mode)
                    items, err = _parse_fill_slots(gen, schema)
                    row.update({"parsed": items, "valid": err is None, "error_code": err, "seconds": gen.get("seconds"), "forwards": gen.get("forwards"), "skip": False})
                record(row)


def run_exp2(config: dict, run_dir: Path) -> dict:
    preflight = preflight_exp2(config, run_dir)
    private = require_private_root(config, run_dir.name, create=True)
    eval_dir = run_dir / "evaluation"
    priv_dir = private / "evaluation"
    log_dir = eval_dir / "logs"
    eval_dir.mkdir(parents=True, exist_ok=True)
    priv_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    sources, gold = load_inner_dev_t2(config)
    ledger = load_v2_ledger(config)
    manifest = build_manifest(config, run_dir, sources, gold, ledger)
    man_path = eval_dir / "evaluation_manifest.json"
    lock_path = eval_dir / "locks" / "h_exploratory_eval_v1.json"
    if not (man_path.is_file() and lock_path.is_file()):
        write_json(
            man_path,
            {
                "banner": EVAL_BANNER,
                "rows": [
                    {k: v for k, v in row.items() if k not in {"uid", "review_row_keys"}}
                    | {"uid_sha256": __import__("hashlib").sha256(row["uid"].encode()).hexdigest()}
                    for row in manifest
                ],
            },
        )
        write_json(priv_dir / "evaluation_manifest_private.json", {"rows": manifest})
    elif not (priv_dir / "evaluation_manifest_private.json").is_file():
        write_json(priv_dir / "evaluation_manifest_private.json", {"rows": manifest})
    write_eval_lock(config, run_dir, preflight, sha_bytes(man_path))
    write_json(
        eval_dir / "locks" / "dual_gpu_eval_schedule.json",
        {
            "banner": EVAL_BANNER,
            "gpu0": "ar",
            "gpu1": "illada",
            "reason": "user authorized both GPUs to reduce EXP2 wall-clock time",
            "timing_note": "per-call seconds stay per process; wall-clock is parallel across the two GPUs",
            "formal": False,
        },
    )
    man_by_uid = {row["uid"]: row for row in manifest}
    _seed_role_files(priv_dir)

    def payload(role, phase, steps=None):
        return {
            "config": config,
            "run_dir": str(run_dir),
            "priv_dir": str(priv_dir),
            "role": role,
            "phase": phase,
            "steps": steps,
            "log_path": str(log_dir / f"exp2_{role}.log"),
        }

    # Phase 1: AR FULL/PLAN on GPU0 and DLM FULL/PLAN on GPU1. DLM uses provisional S until lock.
    _launch_workers([payload("ar", "full_plan"), payload("illada", "full_plan", PROVISIONAL_S)])
    _merge_raw(priv_dir)

    # Phase 2: AD candidates need P-A, so this waits for AR PLAN.
    _launch_workers([payload("illada", "ad_sweep")])
    _merge_raw(priv_dir)

    selected = _select_steps(priv_dir / "predictions_raw.jsonl", sources, gold, man_by_uid)
    write_json(eval_dir / "locks" / "decode_steps.json", selected)
    steps = selected.get("S")

    # Locked S must be shared by all DLM FULL/PLAN/FILL. Regenerate DF/P-D if provisional S differs.
    if isinstance(steps, int) and steps != PROVISIONAL_S:
        _drop_methods(priv_dir, {"DF", "P-D"})
        _launch_workers([payload("illada", "full_plan", steps)])
        _merge_raw(priv_dir)

    if isinstance(steps, int):
        _launch_workers([payload("ar", "fill", steps), payload("illada", "fill", steps)])
        _merge_raw(priv_dir)

    raw_path = priv_dir / "predictions_raw.jsonl"
    seal = {
        "banner": EVAL_BANNER,
        "path": str(raw_path),
        "sha256": sha_bytes(raw_path),
        "n": sum(1 for _ in raw_path.open()),
    }
    write_json(eval_dir / "locks" / "nonprivileged_seal.json", seal)

    if isinstance(steps, int):
        _launch_workers([payload("ar", "privileged", steps), payload("illada", "privileged", steps)])
        priv_rows = []
        for role in ("ar", "illada"):
            priv_rows.extend(_read_jsonl(priv_dir / f"privileged_{role}.jsonl"))
        _write_jsonl(priv_dir / "privileged_predictions.jsonl", priv_rows)

    return _score_and_report(eval_dir, priv_dir, sources, gold, manifest, selected)


def _safe_json(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _parse_fill_slots(gen, schema):
    if gen.get("error_code"):
        return None, gen["error_code"]
    items = []
    from gmem.experiment.h_explore_eval_generate import parse_item
    for slot in gen.get("slots") or []:
        item, err = parse_item(_safe_json(slot["text"]), schema)
        if err:
            return None, err
        items.append(item)
    return items, None


def _ar_fill(backend, source, plan, schema):
    # AR FILL writes each slot greedily after the fixed plan prefix.
    payload = _payload_ids(backend, source)
    ids = list(payload)
    ids += encode_text(backend.tokenizer, "PLAN\n") + encode_text(backend.tokenizer, __import__("gmem.models.prompt_v3", fromlist=["plan_json"]).plan_json(plan))
    items = []
    seconds = 0.0
    forwards = 0
    for index in range(plan["n"]):
        ids += encode_text(backend.tokenizer, f"\nSLOT {index}\n")
        gen = generate_ar(backend, ids, 96)
        seconds += gen["seconds"]
        forwards += gen["forwards"]
        from gmem.experiment.h_explore_eval_generate import parse_item
        item, err = parse_item(_safe_json(gen["text"]), schema)
        if err:
            return None, err, seconds, forwards
        items.append(item)
        ids += gen["token_ids"]
    return items, None, seconds, forwards


def _payload_ids(backend, source):
    return _prompt(backend, source, "FILL")


def _select_steps(raw_path, sources, gold, man_by_uid):
    rows = [json.loads(line) for line in raw_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    # Prefer PRIMARY-EXP-H V3 changed rows. Gold used only here.
    scores = {}
    costs = {}
    primary_n = 0
    for steps in (16, 32, 64):
        vals = []
        secs = []
        for source in sources:
            meta = man_by_uid[source["uid"]]
            flags = population_flags(meta)
            if not flags["PRIMARY-EXP-H"]:
                continue
            old = _project_old(source["old_items"], "value_label_time_scope")
            g = gold[source["uid"]]["items"]
            if old == g:
                continue
            primary_n += 1
            hit = next((r for r in rows if r["uid"] == source["uid"] and r["method"] == f"AD_S{steps}"), None)
            if not hit or not hit.get("valid"):
                vals.append(0.0)
            else:
                pred, err = apply_plan(source["old_items"], hit["plan"], hit["parsed"], "value_label_time_scope")
                scored = score_v3(old, g, pred or [], err is None and pred is not None)
                vals.append(0.0 if scored["delta_f1"] is None else scored["delta_f1"])
            if hit:
                secs.append(hit.get("seconds") or 0.0)
        scores[steps] = float(np.mean(vals)) if vals else None
        costs[steps] = float(np.sum(secs)) if secs else None
    usable = {k: v for k, v in scores.items() if v is not None}
    if not usable:
        return {"S": "NOT_SELECTED", "reason": "no PRIMARY-EXP-H changed rows or all candidates failed", "scores": scores, "population": "PRIMARY-EXP-H"}
    best = max(usable.values())
    close = [k for k, v in usable.items() if best - v <= 0.01]
    close.sort(key=lambda k: (costs.get(k) or 1e18, k))
    return {"S": close[0], "scores": scores, "gpu_seconds": costs, "population": "PRIMARY-EXP-H", "rule": "max delta_f1; ties within 0.01 take lower GPU seconds then lower S", "n_changed_primary_rows_counted_per_candidate": primary_n // 3 if primary_n else 0}


def _run_privileged(config, sources, gold, man_by_uid, backend_for, tokenizers, steps, priv_dir):
    path = priv_dir / "privileged_predictions.jsonl"
    if path.exists():
        path.unlink()
    if not isinstance(steps, int):
        return
    for schema, ar_arm, dlm_arm in (("value_only", "ar_v1", "illada_v1"), ("value_label_time_scope", "ar_v3", "illada_v3")):
        ar = backend_for(ar_arm)
        dlm = backend_for(dlm_arm)
        for source in sources:
            plan, _new = plan_and_new(source["old_items"], gold[source["uid"]]["items"], schema)
            plan = {"drop": list(plan["drop"]), "n": int(plan["n"])}
            meta = man_by_uid[source["uid"]]
            for method, writer, mode in (("OA", "ar", "joint"), ("ODJ", "dlm", "joint"), ("ODS", "dlm", "serial")):
                row = {"uid": source["uid"], "group_key": source["group_key"], "schema": schema, "method": method, "plan": plan, "banner": EVAL_BANNER, "privileged": True}
                if meta["I_common"] != 1:
                    row.update({"skip": True, "error_code": "I_ZERO", "valid": False})
                elif not _plan_ok_both(plan, tokenizers):
                    row.update({"skip": False, "error_code": "shared_plan_length", "valid": False})
                elif writer == "ar":
                    items, err, seconds, forwards = _ar_fill(ar, source, plan, schema)
                    row.update({"parsed": items, "valid": err is None, "error_code": err, "seconds": seconds, "forwards": forwards, "skip": False})
                else:
                    gen = generate_dlm_fill(dlm, source, plan, steps, mode)
                    items, err = _parse_fill_slots(gen, schema)
                    row.update({"parsed": items, "valid": err is None, "error_code": err, "seconds": gen.get("seconds"), "forwards": gen.get("forwards"), "skip": False})
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _score_and_report(eval_dir, priv_dir, sources, gold, manifest, selected):
    man = {row["uid"]: row for row in manifest}
    raw = [json.loads(line) for line in (priv_dir / "predictions_raw.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    priv = []
    ppath = priv_dir / "privileged_predictions.jsonl"
    if ppath.is_file():
        priv = [json.loads(line) for line in ppath.read_text(encoding="utf-8").splitlines() if line.strip()]
    # Promote locked-S AD_S* to AD for V3 if not already present.
    steps = selected.get("S")
    if isinstance(steps, int):
        have_ad = {(r["uid"], r["schema"]) for r in raw if r.get("method") == "AD"}
        for row in raw:
            if row.get("method") == f"AD_S{steps}" and (row["uid"], row["schema"]) not in have_ad:
                copied = dict(row)
                copied["method"] = "AD"
                raw.append(copied)

    scored = []
    source_by = {s["uid"]: s for s in sources}
    for row in raw + priv:
        source = source_by[row["uid"]]
        schema = row["schema"]
        old = _project_old(source["old_items"], schema)
        g = [project_arm(item, schema) for item in gold[row["uid"]]["items"]]
        method = row["method"]
        pred = None
        valid = bool(row.get("valid"))
        err = row.get("error_code")
        if method in {"AF", "DF"} and valid:
            pred = row.get("parsed")
        elif method in {"AA", "AD", "DA", "DD", "OA", "ODJ", "ODS"} and valid:
            pred, err = apply_plan(source["old_items"], row["plan"], row["parsed"], schema)
            valid = err is None and pred is not None
        elif method in {"P-A", "P-D"}:
            pred = None
        if method in {"AF", "DF", "AA", "AD", "DA", "DD", "OA", "ODJ", "ODS"}:
            scorer = score_v1 if schema == "value_only" else score_v3
            metrics = scorer(old, g, pred or [], valid)
        else:
            metrics = {}
        flags = population_flags(man[row["uid"]])
        scored.append({**{k: row.get(k) for k in ("uid", "group_key", "schema", "method", "valid", "error_code", "seconds", "forwards", "skip")}, **metrics, **flags, "changed": old != g})

    scored.extend(score_rule_baselines(sources, gold, manifest, raw))
    plan_rows = plan_metric_rows(sources, gold, manifest, raw)
    full_rows = full_metric_rows(sources, gold, manifest, raw)
    write_summary = summarize_writes(scored)
    plan_summary = summarize_plans(plan_rows)
    costs = cost_rows(scored)
    _write_csv(eval_dir / "write_metrics.csv", scored)
    _write_csv(eval_dir / "full_metrics.csv", full_rows)
    _write_csv(eval_dir / "plan_metrics.csv", plan_rows)
    _write_csv(eval_dir / "write_summary.csv", write_summary)
    _write_csv(eval_dir / "plan_summary.csv", plan_summary)
    _write_csv(eval_dir / "cost_frontier.csv", costs)
    _write_population(eval_dir / "population_counts.csv", manifest)
    pairwise = _pairwise(scored)
    _write_csv(eval_dir / "pairwise.csv", pairwise)
    write_json(eval_dir / "semantic_review_status.json", {"semantic_status": "PENDING", "reason": "semantic review schema/importer is not implemented", "banner": EVAL_BANNER})
    write_json(eval_dir / "append_status.json", {"method": "APPEND", "status": "BLOCKED", "reason": "no registered faithful H dialogue extractor; APPEND not invented from gold", "banner": EVAL_BANNER})
    # public predictions without raw text
    with (eval_dir / "predictions.jsonl").open("w", encoding="utf-8") as handle:
        for row in raw:
            handle.write(json.dumps({k: row.get(k) for k in ("uid", "group_key", "schema", "method", "valid", "error_code", "seconds", "forwards", "skip", "banner")}, ensure_ascii=False) + "\n")
    with (eval_dir / "errors.jsonl").open("w", encoding="utf-8") as handle:
        for row in scored:
            if row.get("error_code") or row.get("skip"):
                handle.write(json.dumps({"uid": row["uid"], "method": row["method"], "schema": row["schema"], "error_code": row.get("error_code"), "skip": row.get("skip"), "banner": EVAL_BANNER}, ensure_ascii=False) + "\n")
    report = _report_text(manifest, scored, pairwise, selected, write_summary, plan_summary, costs)
    (eval_dir / "exploratory_evaluation_report.md").write_text(report, encoding="utf-8")
    summary = {
        "status": "COMPLETE",
        "banner": EVAL_BANNER,
        "eval_protocol": EVAL_PROTOCOL,
        "S": selected,
        "n_scored": len(scored),
        "semantic_status": "PENDING",
        "append_status": "BLOCKED",
        "formal": False,
        "artifacts": [
            "full_metrics.csv",
            "plan_metrics.csv",
            "write_metrics.csv",
            "pairwise.csv",
            "cost_frontier.csv",
            "exploratory_evaluation_report.md",
        ],
    }
    write_json(eval_dir / "summary.json", summary)
    return summary


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = sorted({k for row in rows for k in row})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            cooked = {}
            for key in keys:
                value = row.get(key)
                cooked[key] = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
            writer.writerow(cooked)


def _write_population(path: Path, manifest: list[dict]) -> None:
    counts = []
    for name in ("ALL-H", "INTACT-H", "REVIEWED-YES-v2", "PRIMARY-EXP-H", "REVIEWED-YES-FIT-H", "UNREVIEWED/UNVERIFIED"):
        groups = {row["group_key"] for row in manifest if population_flags(row).get(name)}
        counts.append({"population": name, "n_groups": len(groups), "n_rows": sum(1 for row in manifest if population_flags(row).get(name)), "banner": EVAL_BANNER})
    counts.extend(extra_population_counts(manifest))
    _write_csv(path, counts)


def _pairwise(scored: list[dict]) -> list[dict]:
    # Descriptive paired differences on PRIMARY-EXP-H. Inferential tests only if >=30 groups.
    out = []
    specs = [
        ("H1-H", "ODJ", "ODS", "new_f1", lambda r: r.get("schema") == "value_label_time_scope" and r.get("PRIMARY-EXP-H") and (r.get("n_add") or 0) >= 2),
        ("H1-AR-H", "ODJ", "OA", "new_f1", lambda r: r.get("schema") == "value_label_time_scope" and r.get("PRIMARY-EXP-H") and (r.get("n_add") or 0) >= 2),
        ("H2-H", "AD", "AA", "delta_f1", lambda r: r.get("schema") == "value_label_time_scope" and r.get("PRIMARY-EXP-H") and r.get("changed")),
        ("FULL-H", "DF", "AF", "delta_f1", lambda r: r.get("schema") == "value_label_time_scope" and r.get("PRIMARY-EXP-H") and r.get("changed")),
    ]
    by = defaultdict(dict)
    for row in scored:
        by[(row["uid"], row["schema"], row["method"])] = row
    for cid, left, right, metric, pred in specs:
        diffs = []
        groups = set()
        for row in scored:
            if row["method"] != left or not pred(row):
                continue
            other = by.get((row["uid"], row["schema"], right))
            if not other:
                continue
            lv = row.get(metric)
            rv = other.get(metric)
            if lv is None or rv is None:
                continue
            diffs.append(lv - rv)
            groups.add(row["group_key"])
        mean = float(np.mean(diffs)) if diffs else None
        out.append({
            "contrast": cid,
            "left": left,
            "right": right,
            "metric": metric,
            "n_rows": len(diffs),
            "n_groups": len(groups),
            "mean_diff": mean,
            "inference": "descriptive_only" if len(groups) < 30 else "bootstrap_pending_or_computed",
            "banner": EVAL_BANNER,
            "note": "single seed; not a formal claim",
        })
    return out


def score_exp2_sealed(config: dict, run_dir: Path) -> dict:
    private = require_private_root(config, run_dir.name, create=False)
    eval_dir = run_dir / "evaluation"
    priv_dir = private / "evaluation"
    seal_path = eval_dir / "locks" / "nonprivileged_seal.json"
    raw_path = priv_dir / "predictions_raw.jsonl"
    if not seal_path.is_file() or not raw_path.is_file():
        raise RuntimeError("non-privileged seal or predictions missing")
    seal = json.loads(seal_path.read_text(encoding="utf-8"))
    if seal.get("sha256") != sha_bytes(raw_path):
        raise RuntimeError("non-privileged seal hash mismatch")
    sources, gold = load_inner_dev_t2(config)
    manifest = json.loads((priv_dir / "evaluation_manifest_private.json").read_text(encoding="utf-8"))["rows"]
    selected = json.loads((eval_dir / "locks" / "decode_steps.json").read_text(encoding="utf-8"))
    return _score_and_report(eval_dir, priv_dir, sources, gold, manifest, selected)


def _fmt(value) -> str:
    if value is None:
        return "NA"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _report_text(manifest, scored, pairwise, selected, write_summary, plan_summary, costs) -> str:
    lines = [
        f"# {EVAL_BANNER}",
        "",
        "本报告是 inner_dev T2-H 上的探索性开发集诊断，不是 validation，不是正式 E2V，也不是 G2/G3 结论。",
        "",
        f"- 评估协议：`{EVAL_PROTOCOL}`",
        f"- 锁定 DLM 步数：`{selected.get('S')}`",
        f"- 语义审核：`PENDING`",
        f"- APPEND：`BLOCKED`（无注册的忠实 H 对话抽取器，不从 gold 编造）",
        f"- ALL-H 来源组：{len({r['group_key'] for r in manifest})}",
        f"- INTACT-H 来源组：{len({r['group_key'] for r in manifest if population_flags(r)['INTACT-H']})}",
        f"- PRIMARY-EXP-H 来源组：{len({r['group_key'] for r in manifest if population_flags(r)['PRIMARY-EXP-H']})}",
        f"- REVIEWED-YES-FIT-H 来源组：{len({r['group_key'] for r in manifest if population_flags(r)['REVIEWED-YES-FIT-H']})}",
        "- PRIMARY-EXP-H 独立来源组少于 30，只报告描述性结果，不作推断性显著结论。",
        "- 历史 inner-dev-H v2 ledger 只保留原 provenance，不升级为 v3 `S_cert`。",
        "",
        "## 预注册对比（描述性）",
        "",
    ]
    for row in pairwise:
        lines.append(
            f"- {row['contrast']}: {row['left']}−{row['right']} / {row['metric']}; "
            f"n_groups={row['n_groups']}, n_rows={row['n_rows']}, mean_diff={_fmt(row['mean_diff'])}, inference={row['inference']}"
        )
    lines += ["", "## PRIMARY-EXP-H 写更新（V3 主分析，V1 消融）", ""]
    for schema in ("value_label_time_scope", "value_only"):
        lines.append(f"### {schema}")
        lines.append("")
        for row in write_summary:
            if row["schema"] == schema and row["population"] == "PRIMARY-EXP-H" and row["method"] in {"AF", "DF", "AA", "AD", "DA", "DD", "OA", "ODJ", "ODS", "EMPTY", "COPY", "DROP"}:
                lines.append(
                    f"- {row['method']}: n={row['n_rows']}, valid={_fmt(row['valid_rate'])}, "
                    f"delta_f1={_fmt(row['delta_f1'])}, new_f1={_fmt(row['new_f1'])}, changed_em={_fmt(row['changed_em'])}"
                )
        lines.append("")
    lines += ["## PLAN 指标（PRIMARY-EXP-H）", ""]
    for schema in ("value_label_time_scope", "value_only"):
        lines.append(f"### {schema}")
        lines.append("")
        for row in plan_summary:
            if row["schema"] == schema and row["population"] == "PRIMARY-EXP-H":
                lines.append(
                    f"- {row['method']}: n={row['n_rows']}, valid={_fmt(row['valid_rate'])}, "
                    f"n_acc={_fmt(row['n_acc'])}, drop_em={_fmt(row['drop_em'])}, plan_em={_fmt(row['plan_em'])}"
                )
        lines.append("")
    lines += ["## 成本（按方法分别报告，不跨输入数直接比较吞吐）", ""]
    for row in costs:
        if row["method"] in {"AF", "DF", "P-A", "P-D", "AA", "AD", "DA", "DD", "OA", "ODJ", "ODS"}:
            lines.append(
                f"- {row['schema']} {row['method']}: runnable={row['n_runnable']}, valid={row['n_valid']}, "
                f"gpu_seconds_sum={_fmt(row['gpu_seconds_sum'])}, p50={_fmt(row['seconds_p50'])}, p95={_fmt(row['seconds_p95'])}, "
                f"peak_mem={row['peak_allocated_mb']}"
            )
    lines += [
        "",
        "## 限制",
        "",
        "- 单 seed，开发集，探索性训练使用 `S_assumed`，不是正式 `S_cert`。",
        "- 语义 New-F1 / Unsupported / Contradiction 未完成。",
        "- 双 GPU 评估只改变墙钟调度；峰值显存未逐调用记录。",
        "- 不得据此声称 DLM 优于 AR，或 H 视图已经通过正式证据审核。",
        "",
    ]
    return "\n".join(lines)
