"""CLI of FIXV3_TAIL19_01. CPU commands never touch CUDA."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path

from gmem.fixv3_tail19 import BANNER, BASE_COMMIT, PROTOCOL, RUN_ID
from gmem.fixv3_tail19.util import (EXIT_HOLD, EXIT_OK, EXIT_VIOLATION, EXIT_WAIT, Ctx, FileLock, Hold, Wait, append_jsonl, csha, git, load_config,
                                    now, read_json, require, sha_file, write_json)

ORDER = ["bootstrap", "audit", "panel", "test", "freeze", "ready", "pilot", "pilot_verify", "rest", "raw", "seal", "compare", "report", "final", "deliver"]
ENV_KEYS = ("CUDA_VISIBLE_DEVICES", "TAIL19_VISIBLE", "PYTHONHASHSEED", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")


def parser():
    p = argparse.ArgumentParser(prog="gmem.fixv3_tail19")
    p.add_argument("--config", required=True)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("bootstrap", "audit", "panel", "test", "freeze", "seal", "compare", "report", "deliver", "status"):
        sub.add_parser(name)
    d = sub.add_parser("dispatch")
    d.add_argument("--phase", choices=["pilot", "rest"], required=True)
    v = sub.add_parser("verify")
    v.add_argument("scope", choices=["ready", "pilot", "raw", "final"])
    return p


def ctx_of(args) -> Ctx:
    cfg_path = Path(args.config).resolve()
    root = Path(git(cfg_path.parent, "rev-parse", "--show-toplevel").strip())
    return Ctx(root, load_config(cfg_path), cfg_path)


def status(ctx) -> dict:
    path = ctx.o / "status.json"
    return read_json(path) if path.is_file() else {"stage": None, "completed": [], "execution": "NOT_STARTED"}


def frozen_logs(ctx) -> bool:
    return status(ctx).get("execution") == "PACKAGE_READY"


def advance(ctx, stage, **extra) -> None:
    if frozen_logs(ctx):
        return
    st = status(ctx)
    if stage not in st["completed"]:
        st["completed"].append(stage)
    st.update({"stage": stage, "execution": "RUNNING", **extra})
    write_json(ctx.o / "status.json", st)


def need(ctx, stage) -> None:
    require(stage in status(ctx)["completed"], "HOLD_GATE", f"stage {stage} not complete")


def event(ctx, name, **payload) -> None:
    if not frozen_logs(ctx):
        append_jsonl(ctx.o / "events.jsonl", {"at": now(), "event": name, **payload})


def cmd_bootstrap(ctx) -> dict:
    from gmem.fixv3_tail19 import audit

    ctx.w.mkdir(parents=True, exist_ok=True)
    for name in ("triton", "hf_modules", "tmp", "attempts"):
        (ctx.w / name).mkdir(parents=True, exist_ok=True)
    candidates = [ctx.v / ".venv" / "bin" / "python", ctx.pkg / ".venv" / "bin" / "python"]
    chosen = next((p for p in candidates if p.is_file()), None)
    require(chosen is not None, "HOLD_ENV", "no interpreter")
    (ctx.w / "python.path").write_text(str(chosen) + "\n", encoding="utf-8")
    base = audit.check_base(ctx)
    if not (ctx.o / "parent_before.json").is_file():
        files = audit.snapshot(ctx)
        write_json(ctx.o / "parent_before.json", {"at": now(), "files": files, "count": len(files), "summary_sha256": csha(files)})
    parents = audit.check_parents(ctx)
    advance(ctx, "bootstrap", base=base["head"])
    return {"python": str(chosen), "base": base, "locked": len(parents)}


def cmd_audit(ctx) -> dict:
    from gmem.fixv3_tail19 import audit

    need(ctx, "bootstrap")
    out = audit.run(ctx)
    advance(ctx, "audit")
    return out


def cmd_panel(ctx) -> dict:
    from gmem.fixv3_tail19 import panel

    need(ctx, "audit")
    out = panel.screen(ctx)
    advance(ctx, "panel")
    return out


def cmd_test(ctx) -> dict:
    need(ctx, "panel")
    (ctx.o / "tests").mkdir(parents=True, exist_ok=True)
    xml = ctx.o / "tests" / "cpu.xml"
    py = (ctx.w / "python.path").read_text(encoding="utf-8").strip()
    env = dict(os.environ)
    env["CUDA_VISIBLE_DEVICES"] = ""
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run([py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/fixv3_tail19", f"--junitxml={xml}"], cwd=str(ctx.pkg), env=env)
    require(proc.returncode == 0 and xml.is_file(), "HOLD_TEST", f"pytest exit {proc.returncode}")
    root = ET.parse(xml).getroot()
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    stats = {k: int(suite.attrib.get(k, 0)) for k in ("tests", "failures", "errors", "skipped")}
    require(stats["failures"] == 0 and stats["errors"] == 0 and stats["skipped"] == 0 and stats["tests"] > 0, "HOLD_TEST", str(stats))
    require(suite.attrib.get("skipped", "0") == "0", "HOLD_TEST", "skipped")
    write_json(ctx.o / "tests" / "cpu.json", {**stats, "xml_sha256": sha_file(xml)})
    advance(ctx, "test")
    return stats


def code_files(ctx) -> dict:
    files = sorted(p for p in (ctx.pkg / "src/gmem/fixv3_tail19").glob("*.py"))
    files += sorted(p for p in (ctx.pkg / "tests/fixv3_tail19").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    files += [ctx.pkg / "configs/ab/fixv3_tail19.yaml", ctx.pkg / "configs/ab/tail19.csv",
              ctx.root / "CURSOR_TASK_FIXV3_CPU_Errata_Tail19_v1.0.md", ctx.root / "CURSOR_START_FIXV3_Tail19_v1.0.txt"]
    out = {}
    for p in files:
        require(p.is_file(), "HOLD_PARENT", f"missing {p}")
        out[p.relative_to(ctx.root).as_posix()] = {"sha256": sha_file(p), "mode": "100755" if os.access(p, os.X_OK) else "100644"}
    return out


def cmd_freeze(ctx) -> dict:
    from gmem.fixv3_tail19 import audit

    need(ctx, "test")
    if ctx.lock("protocol.json").is_file():
        require(sha_file(ctx.lock("protocol.json")) == ctx.freeze_sha(), "HOLD_DRIFT", "freeze digest")
        return {"freeze_sha256": ctx.freeze_sha(), "idempotent": True}
    head = git(ctx.root, "rev-parse", "HEAD").strip()
    require(git(ctx.root, "merge-base", BASE_COMMIT, head).strip() == BASE_COMMIT, "HOLD_BASE", "BASE ancestor")
    changed = git(ctx.root, "diff", "--name-only", BASE_COMMIT, "HEAD").splitlines()
    allowed_prefix = ("gmem_research/src/gmem/fixv3_tail19/", "gmem_research/tests/fixv3_tail19/", "gmem_research/configs/ab/fixv3_tail19.yaml",
                      "gmem_research/configs/ab/tail19.csv", "CURSOR_TASK_FIXV3_CPU_Errata_Tail19_v1.0.md", "CURSOR_START_FIXV3_Tail19_v1.0.txt")
    require(all(p.startswith(allowed_prefix) or p in allowed_prefix for p in changed), "HOLD_BASE", f"tracked diff outside whitelist: {changed[:8]}")
    files = code_files(ctx)
    for rel, info in files.items():
        blob = git(ctx.root, "rev-parse", f"HEAD:{rel}").strip()
        require(blob, "HOLD_GIT", rel)
    proto = {
        "protocol": PROTOCOL, "banner": BANNER, "run_id": RUN_ID, "base_commit": BASE_COMMIT, "code_commit": head,
        "files": files, "config": ctx.cfg, "decision_version": "tail19-decide-v1",
        "cpu": {name: sha_file(ctx.o / "cpu" / name) for name in ("checks.json", "metrics.json", "bootstrap.json", "archive_diff.json", "exposure_counts.json", "ERRATA.md")},
        "panel_csv": sha_file(ctx.d / "panel" / "selected.csv"),
        "parents": audit.LOCKED, "fix_tensors": audit.FIX_TENSORS,
    }
    ctx.lock("protocol.json").parent.mkdir(parents=True, exist_ok=True)
    write_json(ctx.lock("protocol.json"), proto)
    digest = sha_file(ctx.lock("protocol.json"))
    (ctx.o / "freeze_sha256.txt").write_text(digest + "\n", encoding="utf-8")
    advance(ctx, "freeze", freeze_sha256=digest)
    return {"freeze_sha256": digest, "head": head}


def cmd_ready(ctx) -> dict:
    from transformers import AutoTokenizer

    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source
    from gmem.experiment.h_explore_eval_generate import _dlm_fill_ids
    from types import SimpleNamespace

    need(ctx, "freeze")
    require(sha_file(ctx.lock("protocol.json")) == ctx.freeze_sha(), "HOLD_DRIFT", "protocol digest")
    proto = read_json(ctx.lock("protocol.json"))
    require(proto["files"] == code_files(ctx), "HOLD_DRIFT", "locked code changed")
    tok = AutoTokenizer.from_pretrained(str(ctx.model), local_files_only=True, trust_remote_code=True)
    inputs = {r["request_id"]: r for r in __import__("gmem.fixv3_tail19.util", fromlist=["read_jsonl"]).read_jsonl(ctx.b / "infer" / "inputs.jsonl")}
    import csv
    n = 0
    for row in csv.DictReader((ctx.d / "panel" / "selected.csv").open(encoding="utf-8")):
        rec = inputs[row["request_id"]]
        ids, slots = _dlm_fill_ids(SimpleNamespace(tokenizer=tok, mask_id=5), pseudo_source(rec), rec["plan"], rec["plan"]["n"])
        require(len(ids) <= 8192 and slots[0][95] == int(row["p"]) and digest(ids), "HOLD_IMPL", f"canvas seq {row['seq']}")
        n += 1
    require(n == 19, "HOLD_PANEL", "ready canvas count")
    ticket_keys = {"run_id", "freeze_sha256", "attempt", "uuid", "out_dir", "pairs"}
    advance(ctx, "ready")
    return {"status": "READY", "canvases": n, "ticket_keys": sorted(ticket_keys)}


def cmd_dispatch(ctx, phase) -> dict:
    from gmem.fixv3_tail19 import dispatch

    need(ctx, "ready" if phase == "pilot" else "pilot_verify")
    py = (ctx.w / "python.path").read_text(encoding="utf-8").strip()
    visible = os.environ.get("TAIL19_VISIBLE", "__UNSET__")
    out = dispatch.dispatch(ctx, py, phase, visible)
    advance(ctx, "pilot" if phase == "pilot" else "rest")
    return out


def tokenizer(ctx):
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(str(ctx.model), local_files_only=True, trust_remote_code=True)


def cmd_verify(ctx, scope) -> dict:
    from gmem.fixv3_tail19 import audit, replay

    if scope == "ready":
        return cmd_ready(ctx)
    if scope == "pilot":
        need(ctx, "pilot")
        seqs = [s for s in (2, 3) if ctx.request_file(s).is_file()]
        require(seqs, "HOLD_REPLAY", "pilot outputs missing")
        out = replay.verify_scope(ctx, tokenizer(ctx), seqs)
        (ctx.o / "verify").mkdir(parents=True, exist_ok=True)
        write_json(ctx.o / "verify" / "pilot.json", out)
        if 3 not in seqs:
            require(ctx.request_file(2).is_file(), "HOLD_REPLAY", "single-card pilot requires seq 2")
        advance(ctx, "pilot_verify")
        return {"scope": "pilot", "pairs": out["pairs"]}
    if scope == "raw":
        need(ctx, "rest")
        seqs = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
        out = replay.verify_scope(ctx, tokenizer(ctx), seqs)
        require(sum(r["prefix"]["xy"] for r in out["rows"]) == 958 and sum(r["prefix"]["z_before"] for r in out["rows"]) == 939, "HOLD_PREFIX", "prefix totals")
        require(all(r["prefix"]["next_commit_sets_differ"] for r in out["rows"]), "HOLD_PREFIX", "t_star+1 commit sets")
        (ctx.o / "verify").mkdir(parents=True, exist_ok=True)
        write_json(ctx.o / "verify" / "replay.json", {"pairs": out["pairs"], "seqs": seqs})
        write_json(ctx.o / "verify" / "parity.json", {"rows": [r["parity"] for r in out["rows"]]})
        write_json(ctx.o / "verify" / "prefix.json", {"rows": [r["prefix"] for r in out["rows"]], "xy": 958, "z_before": 939})
        advance(ctx, "raw")
        return {"scope": "raw", "pairs": 19, "xy": 958, "z_before": 939}
    need(ctx, "report")
    from gmem.fixv3_tail19 import metrics

    again = metrics.compare(ctx)
    saved = read_json(ctx.d / "eval" / "metrics.json")
    require(again == saved, "HOLD_SCORE", "independent recompute differs")
    before = read_json(ctx.o / "parent_before.json")["files"]
    after = audit.snapshot(ctx)
    diff = {"added": sorted(set(after) - set(before)), "removed": sorted(set(before) - set(after)), "changed": sorted(k for k in set(before) & set(after) if before[k] != after[k])}
    write_json(ctx.o / "parent_after.json", {"at": now(), "files": after, "count": len(after), "diff": diff})
    require(not any(diff.values()), "HOLD_PARENT", f"parent files changed: {diff}")
    result = {"ok": True, "verdict": saved["verdict"], "at": now(), "checks": ["raw", "metrics", "parent_snapshot", "pytest"]}
    write_json(ctx.o / "verify" / "final.json", result)
    advance(ctx, "final")
    return result


def cmd_seal(ctx) -> dict:
    from gmem.fixv3_tail19.util import read_jsonl, write_jsonl

    need(ctx, "raw")
    seqs = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
    rows = {arm: [] for arm in ("J0", "T1")}
    req_sha = {}
    for seq in seqs:
        rec = read_json(ctx.request_file(seq))
        req_sha[f"{seq:03d}"] = sha_file(ctx.request_file(seq))
        for arm in ("J0", "T1"):
            flat = {k: v for k, v in rec.items() if k != "arms"}
            flat["arm"] = arm
            flat.update({k: v for k, v in rec["arms"][arm].items() if k != "rounds"})
            flat["rounds_sha256"] = csha(rec["arms"][arm]["rounds"])
            flat["request_sha256"] = req_sha[f"{seq:03d}"]
            rows[arm].append(flat)
    (ctx.d / "pred" / "raw").mkdir(parents=True, exist_ok=True)
    for arm in ("J0", "T1"):
        write_jsonl(ctx.d / "pred" / "raw" / f"{arm}.jsonl", rows[arm])
    seal = {"run_id": RUN_ID, "freeze_sha256": ctx.freeze_sha(), "requests": req_sha, "panel_sha256": sha_file(ctx.d / "panel" / "selected.csv"),
            "raw": {arm: sha_file(ctx.d / "pred" / "raw" / f"{arm}.jsonl") for arm in ("J0", "T1")}, "pairs": 19, "sealed_at": now()}
    write_json(ctx.d / "pred" / "seal.json", seal)
    advance(ctx, "seal")
    return {"pairs": 19, "seal": sha_file(ctx.d / "pred" / "seal.json")}


def cmd_compare(ctx) -> dict:
    from gmem.fixv3_tail19 import metrics

    need(ctx, "seal")
    out = metrics.compare(ctx)
    advance(ctx, "compare", verdict=out["verdict"])
    return {"verdict": out["verdict"], "C1": out["C1"], "R1": out["R1"], "L1": out["L1"]}


def cmd_report(ctx) -> dict:
    from gmem.fixv3_tail19 import metrics
    from gmem.fixv3_tail19.util import write_text

    need(ctx, "compare")
    m = read_json(ctx.d / "eval" / "metrics.json")
    metrics.write_cases(ctx)
    cpu = read_json(ctx.o / "cpu" / "metrics.json")
    lines = [f"# {PROTOCOL}", "", BANNER, "",
             f"- 工程状态待 verify final 绑定；研究判断草案 **{m['verdict']}**",
             "- B13 维持 WAIT_CHANNEL、B_J=7/57、STOP_DELIVERY。DINGO 维持既有封存结论。semantic=NOT_ASSESSED，coordination=NOT_ESTIMABLE，next_allowed=REPORT_ONLY。",
             "", "## CPU 勘误主表", ""]
    for name, row in cpu.items():
        lines.append(f"- {name}: {row}")
    lines += ["", "## 干预读数", "",
              f"- 槽0 {m['classes']['slot0']}", f"- 槽1 {m['classes']['slot1']}",
              f"- C1={m['C1']} R1={m['R1']} L1={m['L1']} C0={m['C0']} R0={m['R0']} L0={m['L0']}",
              f"- body_changed_0={m['body_changed_0']} body_changed_1={m['body_changed_1']} pure_swap_in_C1={m['pure_swap_in_C1']}",
              f"- 阈值附表 {m['threshold_sensitivity']}", "",
              "局限：事后选定来源；单次干预；无语义判定；不能把路径敏感性写成 DINGO 收益比例；不能断言 padding 是根因。", ""]
    write_text(ctx.o / "REPORT.md", "\n".join(lines) + "\n")
    write_json(ctx.o / "decision.json", {"engineering": "PENDING_FINAL", "research_verdict": m["verdict"], "semantic": "NOT_ASSESSED",
                                         "coordination": "NOT_ESTIMABLE", "next_allowed": "REPORT_ONLY", "b13_unchanged": True, "inputs": m})
    write_text(ctx.o / "OPEN_ISSUES.md", "# OPEN ISSUES\n\n- 审计钩子只覆盖 Python 层访问，不是系统级沙箱。\n- 远端核验以回传回执为准。\n")
    advance(ctx, "report")
    return {"verdict": m["verdict"]}


def cmd_deliver(ctx) -> dict:
    from gmem.fixv3_tail19 import deliver

    need(ctx, "final")
    st = status(ctx)
    st["execution"] = "PACKAGE_READY"
    write_json(ctx.o / "status.json", st)
    out = deliver.build(ctx)
    write_json(ctx.w / "receipt.json", {"at": now(), "deliver": out})
    return out


def cmd_status(ctx) -> dict:
    st = status(ctx)
    done = [s for s in (2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53) if ctx.request_file(s).is_file()]
    nxt = next((s for s in ORDER if s not in st.get("completed", [])), None)
    return {**st, "completed_seq": done, "missing_seq": [s for s in (2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53) if s not in done], "next": nxt}


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    started = now()
    code = EXIT_OK
    payload = {}
    ctx = None
    try:
        ctx = ctx_of(args)
        ctx.o.mkdir(parents=True, exist_ok=True)
        ctx.w.mkdir(parents=True, exist_ok=True)
        with FileLock(ctx.w / "command.lock"):
            if args.command == "bootstrap":
                payload = cmd_bootstrap(ctx)
            elif args.command == "audit":
                payload = cmd_audit(ctx)
            elif args.command == "panel":
                payload = cmd_panel(ctx)
            elif args.command == "test":
                payload = cmd_test(ctx)
            elif args.command == "freeze":
                payload = cmd_freeze(ctx)
            elif args.command == "dispatch":
                payload = cmd_dispatch(ctx, args.phase)
            elif args.command == "verify":
                payload = cmd_verify(ctx, args.scope)
            elif args.command == "seal":
                payload = cmd_seal(ctx)
            elif args.command == "compare":
                payload = cmd_compare(ctx)
            elif args.command == "report":
                payload = cmd_report(ctx)
            elif args.command == "deliver":
                payload = cmd_deliver(ctx)
            elif args.command == "status":
                payload = cmd_status(ctx)
            event(ctx, args.command, ok=True)
    except Wait as exc:
        code, payload = EXIT_WAIT, {"status": "WAIT_RESOURCE", "reason": str(exc)}
    except Hold as exc:
        code = EXIT_VIOLATION if exc.code == "HOLD_GUARD" else EXIT_HOLD
        payload = {"status": exc.code, "reason": str(exc), "evidence": exc.evidence}
    except Exception as exc:
        code, payload = EXIT_HOLD, {"status": "HOLD_IMPL", "reason": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()}
    if ctx is not None and not frozen_logs(ctx):
        append_jsonl(ctx.o / "commands.jsonl", {"at": started, "ended": now(), "argv": sys.argv[1:], "command": args.command, "exit_code": code,
                                                "env": {k: os.environ.get(k) for k in ENV_KEYS}})
        if code != 0:
            st = status(ctx)
            st["first_error"] = payload.get("reason")
            st["execution"] = payload.get("status")
            write_json(ctx.o / "status.json", st)
    print(json.dumps({"command": args.command, "exit_code": code, **payload}, ensure_ascii=False, indent=1, default=str))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
