"""Command implementations for scope a0-a1."""

from __future__ import annotations

import json
import os
import platform
import sys
from datetime import datetime, timezone

import yaml

from gmem.ab import BANNER, isolation
from gmem.ab.archive import audit_archive
from gmem.ab.mask_audit import GROUP_FIELDS, aggregate, audit_mask, summarize, to_csv
from gmem.ab.panel import (
    DataHold,
    check_group_weights,
    eval_sets,
    panel_counts,
    qualification_table,
    require,
    schedule_digests,
    shared_training_rows,
)
from gmem.ab.parity import audit_parity
from gmem.ab.provenance import atomic_write, git, read_json, read_jsonl, sha256_file, struct_sha, write_json, write_jsonl
from gmem.ab.source import load_sources, load_tokenizers, model_file_fingerprints, source_paths
from gmem.state.wire import dumps

THREE = ("dev_t2_input", "dev_t2_reference", "split_lock")
FORMAL_G0 = "gmem_research/runs/v3_pilot42_reaudit_grok01/decisions/G0.json"
FORMAL_G0_SHA = "04f72bc448e697ce056cd4fcbdfb0b94cab51e8eb7154aa5cb932911d5782e9f"
PROTECTED = (
    "gmem_research/runs/v3_h_exploratory_01",
    "gmem_research/runs/v3_pilot42_reaudit_grok01",
    "gmem_research/vendor",
    "gmem_research/prompts",
    "DLM_Generative_Memory_Research_Plan_v3.2.md",
    "CURSOR_TASK_DLM_Generative_Memory_v3.2.md",
    "DLM_Generative_Memory_H_Exploratory_Track_v1.0.md",
    "DLM_Generative_Memory_H_Exploratory_Track_v1.1.md",
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _lock(ctx, name: str):
    return ctx.out / "locks" / f"{name}.json"


def _ledger_state(ctx) -> dict:
    ledger = ctx.out / "budget" / "ledger.jsonl"
    require(ledger.is_file(), "budget ledger missing; run preflight")
    require(ledger.read_bytes() == b"", "A0/A1 must not have any GPU ledger entry")
    return {"gpu_wall_seconds": 0, "by_stage": {s: {"gpu_wall_seconds": 0} for s in ("B0", "B1", "B2")}, "ledger_seq": 0}


def update_status(ctx, **changes) -> dict:
    path = ctx.out / "status.json"
    status = read_json(path) if path.is_file() else {
        "scope": "a0-a1", "a0": "NOT_RUN", "a1": "NOT_RUN", "steps": {}, "reason_codes": [],
    }
    steps = changes.pop("step", {})
    status["steps"].update(steps)
    status.update(changes)
    s = status["steps"]
    a0_parts = [s.get(k, "NOT_RUN") for k in ("sources", "parity", "archive")]
    if all(p in ("PANEL_LOCKED", "PARITY_OK", "ARCHIVE_OK") for p in a0_parts):
        status["a0"] = "A0_PASS"
    elif any(p.startswith(("HOLD", "STOP")) for p in a0_parts):
        status["a0"] = next(p for p in a0_parts if p.startswith(("HOLD", "STOP")))
    else:
        status["a0"] = "INCOMPLETE"
    status["a1"] = s.get("mask", "NOT_RUN")
    status["reason_codes"] = [f"{k}:{v}" for k, v in s.items() if v.startswith(("HOLD", "STOP"))]
    status["next_allowed"] = "DELIVER_AND_WAIT_FOR_INDEPENDENT_REVIEW" if status["a0"] == "A0_PASS" and status["a1"] == "A1_PASS" else "FIX_THIS_STAGE_OR_WAIT"
    status.update({"formal": False, "e2v_allowed": False, "banner": BANNER, "updated_at": now()})
    status.update(_ledger_state(ctx))
    write_json(path, status)
    return status


def cmd_preflight(ctx):
    require(os.environ.get("CUDA_VISIBLE_DEVICES") == "", "A0/A1 require CUDA_VISIBLE_DEVICES=\"\"")
    require(os.environ.get("HF_HUB_OFFLINE") == "1" and os.environ.get("TRANSFORMERS_OFFLINE") == "1", "offline switches are required")
    import peft
    import torch
    import transformers

    require(not torch.cuda.is_available() and not torch.cuda.is_initialized(), "CUDA must not be visible")
    ledger = ctx.out / "budget" / "ledger.jsonl"
    if not ledger.is_file():
        atomic_write(ledger, b"")
    budget_rules = {**ctx.cfg["budget"], "unit": "gpu_wall_seconds", "heartbeat_seconds": 10, "note": "rules only; never rewritten by heartbeats"}
    if _lock(ctx, "budget").is_file():
        require(read_json(_lock(ctx, "budget")) == budget_rules, "budget lock differs from the protocol")
    else:
        write_json(_lock(ctx, "budget"), budget_rules)
    write_json(ctx.out / "budget" / "initial_state.json", {**_ledger_state(ctx), "kernel_seconds": None, "note": "no device was ever requested"})

    env = {
        "python": sys.version, "platform": platform.platform(), "torch": torch.__version__,
        "transformers": transformers.__version__, "peft": peft.__version__,
        "CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "cpu_count": os.cpu_count(), "machine": platform.machine(),
        "mem_total": next((l.split(":", 1)[1].strip() for l in open("/proc/meminfo") if l.startswith("MemTotal")), None),
        "gpu_hardware": "NOT_QUERIED (CPU-only stage)",
        "torch_cuda_available": torch.cuda.is_available(), "torch_cuda_initialized": torch.cuda.is_initialized(),
        "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"), "b_stage_runtime_fields": "NOT_RUN",
    }
    write_json(ctx.out / "env" / "environment.json", env)
    fingerprints = {key: model_file_fingerprints(ctx.model_dir(key)) for key in ("ar", "illada")}
    write_json(ctx.out / "env" / "model_fingerprints.json", {"models": {k: str(ctx.model_dir(k)) for k in fingerprints}, "files": fingerprints})
    resolved = {
        **ctx.cfg,
        "paths": {
            "experiment_artifacts_root": str(ctx.art), "data_root": str(ctx.data), "out_root": str(ctx.out),
            "vendor": str(ctx.vendor), "split_lock": str(source_paths(ctx)["split_lock"]),
            "qwen": str(ctx.model_dir("ar")), "illada": str(ctx.model_dir("illada")),
        },
        "original_config_sha256": sha256_file(ctx.original_path),
        "protocol_config_sha256": sha256_file(ctx.cfg_path),
    }
    atomic_write(ctx.out / "resolved.yaml", yaml.safe_dump(resolved, sort_keys=False, allow_unicode=True).encode("utf-8"))
    write_json(ctx.data / "reviewer_registry.template.json", {
        "status": "BLANK_TEMPLATE_NOT_A_LOCK",
        "roles": {r: {"platform": None, "model_label": None, "version": None, "sampling": None} for r in ("primary", "secondary", "arbiter")},
    })
    write_json(ctx.out / "env" / "git_state.json", {
        "branch": git(ctx.root, "branch", "--show-current"), "head": git(ctx.root, "rev-parse", "HEAD"),
        "base_commit": ctx.cfg["base_commit"],
        "base_is_ancestor": git(ctx.root, "merge-base", ctx.cfg["base_commit"], "HEAD") == ctx.cfg["base_commit"],
        "status_porcelain": git(ctx.root, "status", "--porcelain=v1").splitlines(),
    })
    status = update_status(ctx, step={"preflight": "OK"})
    return 0, {"status": "OK", "gpu_wall_seconds": status["gpu_wall_seconds"]}


def _check_three(ctx) -> dict:
    paths = source_paths(ctx)
    lock = read_json(ctx.old / "locks" / "H_common.json")["input_sha256"]
    checks = {}
    for key in THREE:
        observed = sha256_file(paths[key]) if paths[key].is_file() else None
        ok = observed == ctx.cfg["source_hashes"][key] == lock[key]
        checks[key] = {"path": paths[key].relative_to(ctx.root).as_posix(), "status": "VERIFIED" if ok else "MISMATCH_OR_MISSING", "observed_sha256": observed, "old_lock_sha256": lock[key], "reason": None if ok else "hash differs or file missing"}
    return checks


def cmd_sources(ctx):
    _ledger_state(ctx)
    checks = _check_three(ctx)
    pred = source_paths(ctx)["privileged_predictions"]
    checks["privileged_predictions"] = {"path": pred.relative_to(ctx.root).as_posix(), "status": "PENDING_ARCHIVE", "observed_sha256": None, "reason": "not opened before the panel lock"}
    write_json(ctx.out / "locks" / "source.pending.json", {"source_hashes": ctx.cfg["source_hashes"], "checks": checks})
    if any(checks[k]["status"] != "VERIFIED" for k in THREE):
        update_status(ctx, step={"sources": "HOLD_DATA"})
        return 20, {"status": "HOLD_DATA", "checks": checks}

    data = load_sources(ctx)
    tokenizers = load_tokenizers(ctx)
    table = qualification_table(data["fit"] + data["inner_dev"], data["gold"], tokenizers)
    fit_table = [r for r in table if r["placement"] == "fit"]
    rows = shared_training_rows(data["fit"], data["gold"], fit_table)
    check_group_weights(rows)
    counts = panel_counts(table)
    sets = eval_sets(table)
    holds = []
    if not sets["E_plus"]:
        holds.append("HOLD_NO_FILL")
    if counts["fit"]["kept"] != 309 or len(rows) != 926:
        holds.append("HOLD_PARITY")
    if counts["inner_dev"]["kept"] != 57 and counts["inner_dev"]["excluded_only_by_roundtrip"] != 57 - counts["inner_dev"]["kept"]:
        holds.append("HOLD_DATA")

    qualification_path = ctx.data / "source" / "qualification.jsonl"
    train_path = ctx.data / "freeze" / "train.jsonl"
    panel_path = ctx.data / "freeze" / "eval_panel.json"
    write_jsonl(qualification_path, table)
    atomic_write(train_path, "".join(dumps(r) + "\n" for r in rows).encode("utf-8"))
    write_json(panel_path, {k: sets[k] for k in ("E", "E_plus", "E2")})

    modes = {m: sum(1 for r in rows if r["mode"] == m) for m in ("FULL", "PLAN", "FILL")}
    slots = {}
    for r in rows:
        if r["mode"] == "FILL":
            slots[str(r["plan"]["n"])] = slots.get(str(r["plan"]["n"]), 0) + 1
    eligibility = {
        "banner": BANNER, "counts": counts, "train": {"n_rows": len(rows), "n_groups": len({r["group_key"] for r in rows}), "modes": modes, "slot_distribution": dict(sorted(slots.items())), "updates_per_epoch": -(-len(rows) // 16), "exposures": 3 * len(rows)},
        "eval": {"E": len(sets["E"]), "E_plus": len(sets["E_plus"]), "E2": len(sets["E2"]), "items_total": sets["items_total"], "multi_slot_sources": sets["multi_slot_sources"], "n_distribution": sets["n_distribution"]},
    }
    write_json(ctx.out / "audit" / "eligibility.json", eligibility)
    panel_lock = {
        "protocol": ctx.cfg["protocol"],
        "expected_source_mapping_sha256": struct_sha(ctx.cfg["source_hashes"]),
        "checks": {k: checks[k] for k in THREE},
        "tokenizer_files": {k: {n: v["sha256"] for n, v in read_json(ctx.out / "env" / "model_fingerprints.json")["files"][k].items() if not n.endswith(".safetensors")} for k in ("ar", "illada")},
        "qualification_sha256": sha256_file(qualification_path),
        "train_sha256": sha256_file(train_path),
        "eval_panel_sha256": sha256_file(panel_path),
        "train_row_count": len(rows),
        "E_uids_sha256": struct_sha(sets["E"]),
        "E_plus_uids_sha256": struct_sha(sets["E_plus"]),
        "schedule": schedule_digests(rows),
        "predictions_opened_before_lock": [p for p in isolation.opened() if "predictions" in p],
        "holds": holds,
    }
    require(panel_lock["predictions_opened_before_lock"] == [], "a prediction file was opened before the panel lock")
    if _lock(ctx, "panel").is_file():
        previous = read_json(_lock(ctx, "panel"))
        require({k: v for k, v in previous.items() if k != "locked_at"} == panel_lock, "rebuilt panel differs from the existing lock")
    else:
        write_json(_lock(ctx, "panel"), {**panel_lock, "locked_at": now()})
    state = "PANEL_LOCKED" if not holds else holds[0]
    update_status(ctx, step={"sources": state})
    return (0 if not holds else 20), {"status": state, "eligibility": eligibility}


def _locked_rows(ctx) -> list[dict]:
    require(_lock(ctx, "panel").is_file(), "panel is not locked; run audit sources first")
    lock = read_json(_lock(ctx, "panel"))
    train_path = ctx.data / "freeze" / "train.jsonl"
    require(sha256_file(train_path) == lock["train_sha256"], "train.jsonl differs from the panel lock")
    return read_jsonl(train_path)


def _fit_sources(ctx):
    data = load_sources(ctx)
    return {s["uid"]: s for s in data["fit"]}, data


def cmd_parity(ctx):
    rows = _locked_rows(ctx)
    sources, data = _fit_sources(ctx)
    table = read_jsonl(ctx.data / "source" / "qualification.jsonl")
    report, reconciliation = audit_parity(ctx, rows, sources, data["gold"], table)
    write_jsonl(ctx.data / "audit" / "step_reconciliation.jsonl", reconciliation)
    atomic_write(ctx.out / "audit" / "train_reconciliation.csv", to_csv(reconciliation))
    write_json(ctx.out / "audit" / "parity.json", report)
    write_json(_lock(ctx, "parity"), {"status": report["status"], "evidence_level": report["evidence_level"], "train_sha256": sha256_file(ctx.data / "freeze" / "train.jsonl"), "report_sha256": sha256_file(ctx.out / "audit" / "parity.json"), "source_mapping_sha256": struct_sha(ctx.cfg["source_hashes"])})
    update_status(ctx, step={"parity": report["status"]})
    return (0 if report["status"] == "PARITY_OK" else 20), {"status": report["status"], "evidence_level": report["evidence_level"], "problems": report["problems"]}


def cmd_mask(ctx):
    rows = _locked_rows(ctx)
    sources, _data = _fit_sources(ctx)
    tokenizer = load_tokenizers(ctx)["illada"]
    result = audit_mask(rows, sources, tokenizer, ctx.cfg["noise"])
    metrics = read_jsonl(ctx.old / "train" / "illada_v3" / "metrics.jsonl")
    summary = summarize(result, metrics)
    masks_path = ctx.data / "audit" / "masks.jsonl"
    write_jsonl(masks_path, result["records"])
    write_json(ctx.data / "audit" / "witnesses.json", result["witnesses"])
    atomic_write(ctx.out / "audit" / "mask_groups.csv", to_csv(aggregate(result["records"], GROUP_FIELDS)))
    atomic_write(ctx.out / "audit" / "mask_by_mode_serial.csv", to_csv(summary["by_mode_serial"]))
    summary["masks_jsonl_sha256"] = sha256_file(masks_path)
    summary["noise_module"] = {"module": "gmem.ab.noise", "qualname": "apply_dlm_noise_fixed", "sha256": sha256_file(ctx.package / "src" / "gmem" / "ab" / "noise.py"), "old_sha256": sha256_file(ctx.package / "src" / "gmem" / "experiment" / "h_explore_loss.py")}
    write_json(ctx.out / "audit" / "mask_summary.json", summary)
    from gmem.ab.report import mask_report

    atomic_write(ctx.out / "audit" / "mask_report.md", mask_report(summary, result["witnesses"]).encode("utf-8"))
    update_status(ctx, step={"mask": summary["status"]})
    return (0 if summary["status"] == "A1_PASS" else 20), {"status": summary["status"], "evidence_level": summary["evidence_level"], "invariants": summary["invariants"], "token_chain": summary["token_chain"]}


def cmd_archive(ctx):
    require(_lock(ctx, "panel").is_file(), "panel is not locked; predictions stay closed")
    lock = read_json(_lock(ctx, "panel"))
    panel_path = ctx.data / "freeze" / "eval_panel.json"
    require(sha256_file(panel_path) == lock["eval_panel_sha256"], "eval panel differs from the lock")
    panel = read_json(panel_path)
    data = load_sources(ctx)
    report, requests = audit_archive(ctx, data["inner_dev"], data["gold"], panel["E_plus"])
    write_jsonl(ctx.data / "archive" / "requests.jsonl", requests)
    write_json(ctx.out / "audit" / "archive.json", report)
    checks = _check_three(ctx)
    privileged = report["privileged_predictions"]
    checks["privileged_predictions"] = {"path": privileged["path"], "status": "VERIFIED", "observed_sha256": privileged["sha256"], "reason": None}
    verified = all(c["status"] == "VERIFIED" for c in checks.values())
    if verified:
        write_json(_lock(ctx, "source"), {"source_hashes": ctx.cfg["source_hashes"], "checks": checks, "auxiliary": {"shards": report["shards"], "dingo_illada_v3": report["dingo"]}})
    state = report["status"] if verified else "HOLD_DATA"
    update_status(ctx, step={"archive": state})
    return (0 if state == "ARCHIVE_OK" else 20), {"status": state, "methods": report["methods"], "totals": report["totals"], "problems": report["problems"]}


def cmd_report(ctx):
    from gmem.ab.report import review_report

    status = update_status(ctx)
    path = ctx.out / "delivery" / "AB_A0_A1_REVIEW_REPORT.md"
    atomic_write(path, review_report(ctx, status).encode("utf-8"))
    return 0, {"status": "REPORT_WRITTEN", "path": path.relative_to(ctx.root).as_posix()}


def verify_checks(ctx) -> list[dict]:
    checks = []

    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    panel = read_json(_lock(ctx, "panel"))
    add("panel_train_sha", sha256_file(ctx.data / "freeze" / "train.jsonl") == panel["train_sha256"])
    add("panel_eval_sha", sha256_file(ctx.data / "freeze" / "eval_panel.json") == panel["eval_panel_sha256"])
    add("panel_qualification_sha", sha256_file(ctx.data / "source" / "qualification.jsonl") == panel["qualification_sha256"])
    three = _check_three(ctx)
    add("three_source_files", all(c["status"] == "VERIFIED" for c in three.values()))
    pred = source_paths(ctx)["privileged_predictions"]
    isolation.allow(pred)
    add("privileged_predictions_sha", sha256_file(pred) == ctx.cfg["source_hashes"]["privileged_predictions"])
    source = read_json(_lock(ctx, "source")) if _lock(ctx, "source").is_file() else None
    resolved = yaml.safe_load((ctx.out / "resolved.yaml").read_text(encoding="utf-8"))
    add("source_lock_four_verified", source and source["source_hashes"] == ctx.cfg["source_hashes"] == resolved["source_hashes"] and all(c["status"] == "VERIFIED" for c in source["checks"].values()))
    add("source_lock_sha256", source is not None, sha256_file(_lock(ctx, "source")) if source else "null")
    parity = read_json(_lock(ctx, "parity"))
    add("parity_lock", parity["status"] == "PARITY_OK" and parity["report_sha256"] == sha256_file(ctx.out / "audit" / "parity.json"))
    summary = read_json(ctx.out / "audit" / "mask_summary.json")
    masks = ctx.data / "audit" / "masks.jsonl"
    add("mask_exposure_log", sha256_file(masks) == summary["masks_jsonl_sha256"] and masks.read_bytes().count(b"\n") == 3 * panel["train_row_count"])
    add("mask_status", summary["status"] == "A1_PASS", summary["status"])
    add("noise_source_unchanged_since_replay", summary["noise_module"]["sha256"] == sha256_file(ctx.package / "src" / "gmem" / "ab" / "noise.py"))
    changed = git(ctx.root, "diff", "--name-only", "--diff-filter=MDTR", ctx.cfg["base_commit"], "--", *PROTECTED).splitlines()
    add("protected_history_and_formal_files_unchanged", not changed, ",".join(changed[:5]))
    add("formal_g0_unchanged", sha256_file(ctx.root / FORMAL_G0) == FORMAL_G0_SHA)
    base = {}
    for item in git(ctx.root, "ls-tree", "-r", "-z", ctx.cfg["base_commit"], "--", "private_reviews", binary=True).decode("utf-8").split("\0"):
        if item:
            meta, path = item.split("\t", 1)
            base["experiment_artifacts" + path[len("private_reviews"):]] = (meta.split()[0], meta.split()[2])
    index = {}
    for item in git(ctx.root, "ls-files", "-s", "-z", "--", "experiment_artifacts", "private_reviews", binary=True).decode("utf-8").split("\0"):
        if item:
            meta, path = item.split("\t", 1)
            index[path] = (meta.split()[0], meta.split()[1])
    mismatched = [p for p, v in base.items() if index.get(p) != v]
    add("migrated_files_keep_mode_and_blob", not mismatched and len(base) == 669, f"{len(base) - len(mismatched)}/{len(base)}")
    add("old_tree_absent", not (ctx.root / "private_reviews").exists() and not any(p.startswith("private_reviews/") for p in index))
    add("no_review_packets_or_review_locks", not (ctx.data / "review").exists() and not _lock(ctx, "review").exists() and not _lock(ctx, "methods").exists())
    add("no_gpu_usage", _ledger_state(ctx)["gpu_wall_seconds"] == 0)
    add("no_denied_artifact_reads", not isolation.denied(), ",".join(isolation.denied()[:3]))
    return checks


def cmd_verify(ctx):
    checks = verify_checks(ctx)
    ok = all(c["ok"] for c in checks)
    write_json(ctx.out / "verify.json", {"scope": "a0-a1", "ok": ok, "checks": checks, "checked_at": now(), "note": "A decision, review registry and GPU artifacts are out of scope"})
    return (0 if ok else 40), {"status": "VERIFY_OK" if ok else "VERIFY_FAILED", "failed": [c for c in checks if not c["ok"]], "n_checks": len(checks)}


def cmd_status(ctx):
    path = ctx.out / "status.json"
    require(path.is_file(), "no status yet")
    return 0, read_json(path)


COMMANDS = {
    "preflight": cmd_preflight,
    "audit sources": cmd_sources,
    "audit parity": cmd_parity,
    "audit mask": cmd_mask,
    "audit archive": cmd_archive,
    "report": cmd_report,
    "verify": cmd_verify,
    "status": cmd_status,
}
