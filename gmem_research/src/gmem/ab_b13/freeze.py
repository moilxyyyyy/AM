"""CPU preflight and freeze: parent locks, sources, shared rows, blind inputs and method locks."""

from __future__ import annotations

import hashlib
import os
import platform
import secrets
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from gmem.ab_b13 import PROTOCOL, REVISION, canvases
from gmem.ab_b13.util import Hold, atomic_write, csha, git, jsonl_bytes, now, read_json, read_jsonl, require, sha_bytes, sha_file, write_json, write_jsonl

SOURCE_HASHES = {
    "dev_t2_input": "552373af949e6799143c35f8ed3720dbe640ef8da1d34a5d8104df3e80b89d5a",
    "dev_t2_reference": "7715db9e88b5e02291c142cb11a22b1f2d41ca72fad5d295b28abb5c2c5238c9",
    "split_lock": "edfd4d15b5316ec0275739dd36cb0ba5770180ecc030b78d784f813279b98c09",
}
PARENT_HASHES = {
    "aout/locks/panel.json": "7f8ef3c51a66ca654bb85f0931252ee60224c4faaf38d24cf4c4b0c88b3e63d1",
    "aout/locks/parity.json": "e767a12133592f907da6f8e436f17866df2c6c008fc86ab682bfe5bf6debb163",
    "aout/status.json": "04d5af2deb41a4605f3f673d4adef5683f6da70913e4005e174080ca1695efff",
    "aout/env/model_fingerprints.json": "1a9e7605211aa2ba13238ec99a9f796a931e79bcb2d7d644e6126017c416709d",
    "adata/source/qualification.jsonl": "eb6896accb4790d4e061475dc7c52b7cb51c2051fa26e7926e3b54ef3cfe3873",
    "adata/freeze/train.jsonl": "ad22563b1a01be2c10d9c88f49940f27d0f62bbf0258a97c463b00e596883289",
    "adata/freeze/eval_panel.json": "26629924d8de6624098bd3f68adfdd9f0cfb720a9424952f12b328eeae776d2c",
    "adata/audit/masks.jsonl": "d753d37dda5bb1e9311ed32e7a3158531ad05b16ca6e3cd9c054b271e02aa05a",
}
DOUBLE_REVIEW_SHA = "e17d350509e1aa5fd6a956a87bac072731b1462c997f0c6b4cd62fd923f74210"
EXPECTED_VERSIONS = {"python": "3.11.18", "torch": "2.6.0+cu124", "peft": "0.17.1", "transformers": "4.57.0"}
CODE_FILES = (
    "configs/ab/maskfix_b13.yaml", "configs/v3/h_exploratory.yaml",
    "src/gmem/ab/noise.py", "src/gmem/ab/panel.py", "src/gmem/ab/oracle.py",
    "src/gmem/experiment/h_explore.py", "src/gmem/experiment/h_explore_canvas.py", "src/gmem/experiment/h_explore_loss.py",
    "src/gmem/experiment/h_explore_eval_generate.py", "src/gmem/experiment/train_load_v3.py",
    "src/gmem/models/adapters.py", "src/gmem/models/sampler_v3.py", "src/gmem/models/prompt_v3.py", "src/gmem/models/length_guard.py",
    "src/gmem/models/views_v3.py", "src/gmem/models/collator_v3.py", "src/gmem/state/schema_v3.py", "src/gmem/state/score_v3.py",
    "src/gmem/state/multiset.py", "src/gmem/state/wire.py", "src/gmem/datasets/alps_v3.py",
)
CODE_DIRS = ("src/gmem/ab_b13", "prompts/ab", "prompts/v3")
REVIEW_PROMPTS = ("primary.txt", "secondary.txt", "arbiter.txt", "common.txt", "repair.txt")


def key_path(run: str) -> Path:
    """Anonymisation master key, outside the work tree."""
    return Path(os.environ.get("GMEM_KEY_DIR", str(Path.home() / ".config" / "gmem_ab"))) / f"{run}.review.key"


def code_entries(ctx) -> dict:
    files = [ctx.package / p for p in CODE_FILES]
    for directory in CODE_DIRS:
        files += sorted(p for p in (ctx.package / directory).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    out = {}
    for path in sorted(set(files)):
        out[path.relative_to(ctx.root).as_posix()] = {"mode": "100755" if os.access(path, os.X_OK) else "100644", "sha256": sha_file(path)}
    return out


def check_code_lock(ctx) -> dict:
    lock = read_json(ctx.lock("code"))
    current = code_entries(ctx)
    changed = sorted(k for k in set(lock["files"]) | set(current) if lock["files"].get(k) != current.get(k))
    require(not changed, "HOLD_DRIFT", f"frozen code or config changed: {changed[:5]}")
    return lock


def versions() -> dict:
    import peft
    import torch
    import transformers

    return {"python": platform.python_version(), "torch": torch.__version__, "peft": peft.__version__, "transformers": transformers.__version__}


def preflight(ctx, fingerprint=True) -> dict:
    run_path = ctx.out / "run.json"
    if run_path.is_file():
        run = read_json(run_path)
        require(run["execution_profile"] == REVISION and run["protocol"] == PROTOCOL, "HOLD_EXISTING_RUN", "a different execution is frozen here")
    else:
        # The CLI's own write lock exists before preflight runs; nothing else may be in runtime/.
        lock_only = all(p.name == "command.lock" for p in (ctx.out / "runtime").rglob("*")) if (ctx.out / "runtime").is_dir() else True
        allowed = ("tests", "logs", "runtime") if lock_only else ("tests", "logs")
        extra = [p.name for p in ctx.out.iterdir() if p.name not in allowed] if ctx.out.is_dir() else []
        require(not extra, "HOLD_EXISTING_RUN", f"unexpected existing files: {extra}")
        require(not (ctx.data / "train").exists(), "HOLD_EXISTING_RUN", "training artifacts exist without a run record")
        run = {"run_id": f"b13-{now()[:10].replace('-', '')}-{uuid.uuid4().hex[:8]}", "protocol": PROTOCOL, "execution_profile": REVISION, "created_at": now()}
        write_json(run_path, run)
    base = ctx.cfg["base_commit"]
    require(git(ctx.root, "merge-base", base, "HEAD") == base, "HOLD_GIT", "base commit is not an ancestor")
    env = versions()
    require(all(env[k] == v for k, v in EXPECTED_VERSIONS.items()), "HOLD_ENV", f"software stack drift: {env}")
    env.update({"platform": platform.platform(), "cpu_count": os.cpu_count(), "offline": os.environ.get("HF_HUB_OFFLINE") == "1"})
    env["determinism"] = {"PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"), "torch_deterministic_algorithms": False, "note": "same settings as the registered historical training"}
    write_json(ctx.out / "env" / "environment.json", env)
    write_json(ctx.out / "env" / "git_state.json", {"branch": git(ctx.root, "branch", "--show-current"), "head": git(ctx.root, "rev-parse", "HEAD"), "status": git(ctx.root, "status", "--porcelain=v1").splitlines(), "diff_stat_vs_base": git(ctx.root, "diff", "--stat", base).splitlines()[-1:]})
    check_parent(ctx)
    check_sources(ctx)
    if fingerprint:
        locked = read_json(ctx.aout / "env" / "model_fingerprints.json")["files"]
        observed = {}
        for role in ("ar", "illada"):
            observed[role] = {p.name: {"size": p.stat().st_size, "sha256": sha_file(p)} for p in sorted(ctx.model_dir(role).iterdir()) if p.is_file()}
            require(observed[role] == locked[role], "HOLD_ENV", f"{role} base snapshot differs from the A0 fingerprint")
        write_json(ctx.out / "env" / "model_fingerprints.json", {"files": observed, "matches_parent": True})
    return run


def check_parent(ctx) -> dict:
    checks = {}
    for key, expected in PARENT_HASHES.items():
        base, rel = key.split("/", 1)
        path = (ctx.aout if base == "aout" else ctx.adata) / rel
        observed = sha_file(path) if path.is_file() else None
        checks[path.relative_to(ctx.root).as_posix()] = {"expected_sha256": expected, "observed_sha256": observed, "ok": observed == expected}
    require(all(c["ok"] for c in checks.values()), "HOLD_PARITY", "a parent artifact differs")
    status = read_json(ctx.aout / "status.json")
    parity = read_json(ctx.aout / "locks" / "parity.json")
    require(status["a0"] == "A0_PASS" and status["a1"] == "A1_PASS" and parity["status"] == "PARITY_OK", "HOLD_PARITY", "parent stage did not pass")
    write_json(ctx.lock("parent"), {"checks": checks, "a0": status["a0"], "a1": status["a1"], "parity": parity["status"]})
    return checks


def check_sources(ctx) -> dict:
    from gmem.datasets.alps_v3 import track_dir

    paths = {
        "dev_t2_input": track_dir(ctx.vendor, "dev", "T2") / "model_input.jsonl",
        "dev_t2_reference": track_dir(ctx.vendor, "dev", "T2") / "reference_output.jsonl",
        "split_lock": ctx.split_lock,
    }
    panel = read_json(ctx.aout / "locks" / "panel.json")["checks"]
    out = {}
    for key, path in paths.items():
        observed = sha_file(path)
        ok = observed == SOURCE_HASHES[key] == panel[key]["observed_sha256"]
        out[key] = {"path": path.relative_to(ctx.root).as_posix(), "expected_sha256": SOURCE_HASHES[key], "observed_sha256": observed, "status": "VERIFIED" if ok else "MISMATCH"}
    require(all(v["status"] == "VERIFIED" for v in out.values()), "HOLD_DATA", "source hash mismatch")
    write_json(ctx.lock("source"), out)
    return out


def check_tests(ctx) -> dict:
    out = {}
    for name in ("ab", "b13"):
        path = ctx.out / "tests" / f"{name}.xml"
        require(path.is_file(), "HOLD_TESTS", f"missing {name}.xml")
        cases = list(ET.parse(path).getroot().iter("testcase"))
        failed = [c.get("name") for c in cases if c.find("failure") is not None or c.find("error") is not None]
        skipped = [c.get("name") for c in cases if c.find("skipped") is not None]
        require(cases and not failed and not skipped, "HOLD_TESTS", f"{name}: n={len(cases)} failed={failed[:3]} skipped={skipped[:3]}")
        out[name] = {"tests": len(cases), "failed": 0, "skipped": 0, "sha256": sha_file(path)}
    return out


def load_tokenizers(ctx) -> dict:
    from transformers import AutoTokenizer

    out = {}
    for role in ("ar", "illada"):
        tok = AutoTokenizer.from_pretrained(str(ctx.model_dir(role)), local_files_only=True, trust_remote_code=role == "illada")
        if getattr(tok, "truncation", False):
            tok.truncation = False
        out[role] = tok
    return out


def rebuild_shared_table(ctx, tok):
    """Rebuild A's qualification and training rows with the accepted functions and compare bytes."""
    from gmem.ab.panel import check_group_weights, epoch_orders, qualification_table, shared_training_rows
    from gmem.datasets.alps_v3 import load_gold, load_inputs, load_split_lock
    from gmem.state.wire import dumps

    lock_rows = load_split_lock(ctx.split_lock)
    inputs = load_inputs(ctx.vendor, "dev", "T2", lock_rows)
    fit = [r for r in inputs if r["placement"] == "fit"]
    inner = [r for r in inputs if r["placement"] == "inner_dev"]
    require(len(fit) == 385 and len(inner) == 69, "HOLD_DATA", "placement counts")
    for key in ("uid", "group_key"):
        require(not ({r[key] for r in fit} & {r[key] for r in inner}), "HOLD_DATA", f"{key} leak")
    gold = load_gold(ctx.vendor, "dev", "T2", fit + inner)
    table = qualification_table(fit + inner, gold, tok)
    require(table == read_jsonl(ctx.adata / "source" / "qualification.jsonl"), "HOLD_DATA", "qualification table differs from the parent")
    rows = shared_training_rows(fit, gold, [r for r in table if r["placement"] == "fit"])
    require(sha_bytes_of("".join(dumps(r) + "\n" for r in rows)) == PARENT_HASHES["adata/freeze/train.jsonl"], "HOLD_PARITY", "training rows differ from the parent")
    check_group_weights(rows)
    modes = {m: sum(r["mode"] == m for r in rows) for m in ("FULL", "PLAN", "FILL")}
    require(len(rows) == 926 and modes == {"FULL": 309, "PLAN": 309, "FILL": 308}, "HOLD_PARITY", str(modes))
    per_group: dict = {}
    for row in rows:
        per_group[row["group_key"]] = per_group.get(row["group_key"], 0) + 1
    for row in rows:
        size = per_group[row["group_key"]]
        require(row["raw_weight"] == 1.0 / size and row["weight"] == (1.0 / size) * (926 / 309), "HOLD_PARITY", "weight formula")
    return fit, inner, gold, rows, epoch_orders(len(rows))


def sha_bytes_of(text: str) -> str:
    return sha_bytes(text.encode("utf-8"))


def blind_payload(source: dict) -> tuple[list, list, list]:
    from gmem.datasets.alps_v3 import public_dialogue

    return source["old_items"], public_dialogue(source["old_dialogue"]), public_dialogue(source["new_dialogue"])


def pseudo_source(record: dict) -> dict:
    """Rebuild a source from a blind inference record (uid/group_key = request_id)."""
    def turns(seq, prefix):
        return [{"ref": f"{prefix}:{i:06d}", "role": role, "text": text, "source_turn_id": None, "begin": 0, "end": len(text)} for i, (role, text) in enumerate(seq)]

    rid = record["request_id"]
    return {"uid": rid, "group_key": rid, "task": "T2", "split": "dev", "old_items": record["O"], "old_dialogue": turns(record["H"], "H"), "new_dialogue": turns(record["N"], "N")}


def request_digest(record: dict) -> str:
    return csha({k: record[k] for k in ("O", "H", "N", "plan")})


def build_eval_files(ctx, inner, gold, tok) -> dict:
    """§9.1 blind inputs and the scorer-side gold file."""
    from gmem.datasets.alps_v3 import public_dialogue
    from gmem.models.length_guard import view_payload
    from gmem.models.prompt_v3 import special_token_strings
    from gmem.models.views_v3 import build_h
    from gmem.state.schema_v3 import plan_and_new

    panel = read_json(ctx.adata / "freeze" / "eval_panel.json")
    require(len(panel["E_plus"]) == 57 and panel["E"] == panel["E_plus"] and len(panel["E2"]) == 56, "HOLD_DATA", "frozen panel counts")
    by_uid = {r["uid"]: r for r in inner}
    ordered = sorted((by_uid[u] for u in panel["E_plus"]), key=lambda r: (hashlib.sha256(f"ab11-eval|{r['group_key']}".encode()).digest(), r["group_key"]))
    map_path = ctx.data / "maps" / "infer.json"
    mapping = read_json(map_path) if map_path.is_file() else {}
    by_group = {v["uid"]: k for k, v in mapping.items()}
    inputs, scorer = [], []
    items_total = 0
    n_dist: dict = {}
    for source in ordered:
        rid = by_group.get(source["uid"]) or secrets.token_hex(16)
        mapping[rid] = {"uid": source["uid"], "group_key": source["group_key"]}
        plan, new = plan_and_new(source["old_items"], gold[source["uid"]]["items"], "value_label_time_scope")
        plan = {"drop": list(plan["drop"]), "n": int(plan["n"])}
        O, H, N = blind_payload(source)
        record = {"request_id": rid, "O": O, "H": H, "N": N, "plan": plan}
        rebuilt = pseudo_source(record)
        require(public_dialogue(rebuilt["old_dialogue"]) == H and public_dialogue(rebuilt["new_dialogue"]) == N, "HOLD_DATA", "dialogue rebuild")
        require(build_h(rebuilt)["visible_hash"] == build_h(source)["visible_hash"], "HOLD_DATA", "visible hash")
        for t in tok.values():
            specials = special_token_strings(t)
            require(view_payload(build_h(rebuilt), specials) == view_payload(build_h(source), specials), "HOLD_DATA", "payload differs")
        inputs.append(record)
        scorer.append({"request_id": rid, "group_key": source["group_key"], "O": O, "H": H, "N": N, "plan": plan, "G": new, "gold_items": gold[source["uid"]]["items"]})
        items_total += len(new)
        n_dist[plan["n"]] = n_dist.get(plan["n"], 0) + 1
    require(len({r["request_id"] for r in inputs}) == 57 and items_total == 119 and n_dist == {1: 1, 2: 51, 3: 4, 4: 1}, "HOLD_DATA", f"eval counts {items_total} {n_dist}")
    write_json(map_path, mapping)
    write_jsonl(ctx.data / "infer" / "inputs.jsonl", inputs)
    write_jsonl(ctx.data / "score" / "gold.jsonl", scorer)
    double = sorted(ordered, key=lambda r: (hashlib.sha256(f"ab11-r2|{r['group_key']}".encode()).digest(), r["group_key"]))[:16]
    uids = [r["uid"] for r in double]
    require(csha(uids) == DOUBLE_REVIEW_SHA, "HOLD_DATA", f"double-review list digest {csha(uids)}")
    sizes = sorted(len(plan_and_new(r["old_items"], gold[r["uid"]]["items"], "value_label_time_scope")[1]) for r in double)
    require(sizes == [2] * 14 + [3] * 2, "HOLD_DATA", f"double-review slot sizes {sizes}")
    write_json(ctx.data / "maps" / "double_review.json", {"uids": uids, "group_keys": [r["group_key"] for r in double], "canonical_sha256": csha(uids)})
    return {"n": len(inputs), "items": items_total, "inputs_sha256": sha_file(ctx.data / "infer" / "inputs.jsonl"), "gold_sha256": sha_file(ctx.data / "score" / "gold.jsonl")}


def check_prefix_parity(fit_by_uid, rows, tok) -> dict:
    """Inference prefixes equal the training canvases, for both writers, on every fit FILL row."""
    from types import SimpleNamespace

    from gmem.experiment.h_explore_eval_generate import _dlm_fill_ids

    eos_ar, _ = canvases.special_ids(tok["ar"], "ar")
    _, mask = canvases.special_ids(tok["illada"], "illada")
    stub = SimpleNamespace(tokenizer=tok["illada"], mask_id=mask)
    checked = 0
    for row in rows:
        source = fit_by_uid[row["uid"]]
        if row["mode"] == "FILL":
            train = canvases.example_for(tok["illada"], source, row, "illada")
            ids, slots = _dlm_fill_ids(stub, source, row["plan"], row["plan"]["n"])
            require(ids == train["ids"] and slots == train["holes"], "HOLD_IMPL", "DLM inference canvas differs from training")
            ar = canvases.example_for(tok["ar"], source, row, "ar")
            prefix = canvases.fill_prefix(tok["ar"], source, row["plan"]) + canvases.slot_header(tok["ar"], 0)
            require(ar["ids"][: len(prefix)] == prefix, "HOLD_IMPL", "AR inference prefix differs from training")
            checked += 1
        ar = canvases.example_for(tok["ar"], source, row, "ar")
        require(ar["ids"] == canvases.teacher_forced_ar(tok["ar"], source, row, eos_ar), "HOLD_IMPL", "AR teacher forcing differs")
    return {"fill_rows_checked": checked, "rows_checked": len(rows)}


def freeze(ctx) -> dict:
    from gmem.ab_b13 import review

    run = read_json(ctx.out / "run.json")
    tests = check_tests(ctx)
    check_parent(ctx)
    check_sources(ctx)
    tok = load_tokenizers(ctx)
    fit, inner, gold, rows, orders = rebuild_shared_table(ctx, tok)
    kept = {r["uid"] for r in rows}
    fit_inputs = [{k: s[k] for k in ("uid", "group_key", "task", "old_items", "old_dialogue", "new_dialogue")} for s in fit if s["uid"] in kept]
    from gmem.models.views_v3 import build_h

    view_hash = {r["uid"]: r["view_hash"] for r in rows}
    require(all(build_h(s)["visible_hash"] == view_hash[s["uid"]] for s in fit_inputs), "HOLD_DATA", "fit input view hash")
    write_jsonl(ctx.data / "freeze" / "fit_inputs.jsonl", fit_inputs)
    atomic_write(ctx.data / "freeze" / "train.jsonl", (ctx.adata / "freeze" / "train.jsonl").read_bytes())
    eval_info = build_eval_files(ctx, inner, gold, tok)
    fit_by_uid = {s["uid"]: s for s in fit_inputs}
    parity = check_prefix_parity(fit_by_uid, rows, tok)

    probes = canvases.probe_uids(rows, orders)
    require(len(probes) == 3, "HOLD_DATA", "probe sources")
    write_json(ctx.data / "probe" / "probes.json", {"uids": probes, "rule": "fit double-slot FILL outside the groups of the first 64 exposures, sorted by SHA256('ab-probe|'+uid)"})

    masks = read_jsonl(ctx.adata / "audit" / "masks.jsonl")
    first64 = [m for m in masks if m["epoch"] == 0 and m["order_in_epoch"] < 64]
    changed = sum(m["n_diff"] > 0 for m in first64)
    require(len(first64) == 64 and changed == 42, "HOLD_DATA", f"first 64 changed={changed}")

    key_file = key_path(ctx.cfg["run"])
    id_file = ctx.data / "maps" / "key_id.json"
    if id_file.is_file():
        require(key_file.is_file() and sha_bytes(key_file.read_bytes()) == read_json(key_file.with_suffix(".check"))["sha256"], "HOLD_REVIEW", "anonymisation key lost or changed")
    else:
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_bytes(secrets.token_bytes(32))
        os.chmod(key_file, 0o600)
        write_json(key_file.with_suffix(".check"), {"sha256": sha_bytes(key_file.read_bytes())})
        write_json(id_file, {"key_id": secrets.token_hex(8), "location": "outside the work tree"})

    methods = {
        "protocol": PROTOCOL, "run_id": run["run_id"], "seed": 42,
        "training": {"arms": {"FIX": {"role": "illada", "noise_fn": "gmem.ab.noise.apply_dlm_noise_fixed", "resume_from": "FIX4 step 4"}, "AR": {"role": "ar", "noise_fn": None, "start": "Qwen2.5-7B base, fresh LoRA, step 0"}, "BUG4": {"role": "illada", "noise_fn": "gmem.experiment.h_explore_loss.apply_dlm_noise", "steps": 4, "diagnostic_only": True}}, "rows_sha256": sha_file(ctx.data / "freeze" / "train.jsonl"), "steps": 174, "epochs": 3, "steps_per_epoch": 58, "exposures": 2778},
        "expected": {"first64_changed": 42, "active_per_epoch": {"illada": [179941, 181148, 182286], "ar": [58469, 58469, 58469]}},
        "inference": {"order": "SHA256('ab11-eval|'+group_key)", "steps": 64, "slot_width": 96, "arms": ["AR", "FIX-J", "FIX-S"], "trigger": {"name": "B_J", "threshold": "3/10", "condition": "FIX-S runs on all 57 iff B_J >= 0.30"}},
        "comparisons": {"FIX-J_vs_AR": "E+ (57)", "FIX-J_vs_FIX-S": "E2 (56)"},
        "decision_thresholds": {"delivery_B_J": 0.30, "stop_J_hi": 0.30, "stop_JA_hi": -0.20, "capable_J": 0.40, "capable_JA": -0.10, "clean": 0.20, "u": 0.20, "joint_diff": 0.05, "sensitivity": {"capability": [0.35, 0.45], "joint": [0.03, 0.08]}},
    }
    write_json(ctx.lock("methods"), methods)
    write_json(ctx.lock("review"), review.review_lock(ctx))
    write_json(ctx.lock("code"), {"files": code_entries(ctx), "head_at_freeze": git(ctx.root, "rev-parse", "HEAD")})
    freeze_record = {
        "run_id": run["run_id"], "tests": tests, "eval": eval_info, "prefix_parity": parity,
        "fit_inputs_sha256": sha_file(ctx.data / "freeze" / "fit_inputs.jsonl"), "train_sha256": sha_file(ctx.data / "freeze" / "train.jsonl"),
        "first64_changed": changed, "probe_uids": probes, "source_lock_sha256": sha_file(ctx.lock("source")),
        "lock_sha256": {n: sha_file(ctx.lock(n)) for n in ("parent", "source", "methods", "review", "code")},
    }
    previous = read_json(ctx.out / "freeze.json") if (ctx.out / "freeze.json").is_file() else None
    if previous:
        require(previous == freeze_record, "HOLD_DRIFT", "refusing to replace an existing freeze")
    else:
        write_json(ctx.out / "freeze.json", freeze_record)
    resolved = {**ctx.cfg, "paths": ctx.paths, "run_id": run["run_id"], "source_lock_sha256": freeze_record["source_lock_sha256"]}
    import yaml

    atomic_write(ctx.out / "resolved.yaml", yaml.safe_dump(resolved, sort_keys=False, allow_unicode=True).encode("utf-8"))
    return freeze_record


def verify_ready(ctx) -> dict:
    """Recompute static locks and give READY_B0."""
    record = read_json(ctx.out / "freeze.json")
    check_parent(ctx)
    check_sources(ctx)
    check_code_lock(ctx)
    for name, digest in record["lock_sha256"].items():
        require(sha_file(ctx.lock(name)) == digest, "HOLD_DRIFT", f"lock {name} changed")
    require(sha_file(ctx.data / "freeze" / "train.jsonl") == record["train_sha256"] == PARENT_HASHES["adata/freeze/train.jsonl"], "HOLD_DATA", "train rows")
    require(sha_file(ctx.data / "freeze" / "fit_inputs.jsonl") == record["fit_inputs_sha256"], "HOLD_DATA", "fit inputs")
    require(sha_file(ctx.data / "infer" / "inputs.jsonl") == record["eval"]["inputs_sha256"], "HOLD_DATA", "blind inputs")
    require(sha_file(ctx.data / "score" / "gold.jsonl") == record["eval"]["gold_sha256"], "HOLD_DATA", "scorer gold")
    result = {"status": "READY_B0", "run_id": record["run_id"], "at": now()}
    write_json(ctx.out / "ready.json", result)
    return result
