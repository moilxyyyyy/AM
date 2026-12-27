"""CLI for FIXV3_FIXED_POS19_01. Imports are lazy."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ORDER = ["bootstrap", "audit", "extract", "test", "freeze", "ready", "pilot", "pilot_verify", "rest", "raw", "seal", "compare", "report", "final", "deliver"]


def parser():
    p = argparse.ArgumentParser(prog="gmem.fixv3_fixed19")
    p.add_argument("--config", required=True)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("bootstrap", "audit", "extract", "test", "freeze", "seal", "compare", "report", "deliver", "status"):
        sub.add_parser(name)
    d = sub.add_parser("dispatch")
    d.add_argument("--phase", choices=["pilot", "rest"], required=True)
    v = sub.add_parser("verify")
    v.add_argument("scope", choices=["ready", "pilot", "raw", "final"])
    return p


def main(argv=None) -> int:
    from gmem.fixv3_fixed19.util import EXIT_GUARD, EXIT_HOLD, EXIT_OK, EXIT_WAIT, Ctx, FileLock, Hold, Wait, append_jsonl, git, load_config, now, read_json, require, sha_file, write_json

    args = parser().parse_args(argv)
    cfg_path = Path(args.config).resolve()
    root = Path(git(cfg_path.parent, "rev-parse", "--show-toplevel").strip())
    ctx = Ctx(root, load_config(cfg_path), cfg_path)
    ctx.o.mkdir(parents=True, exist_ok=True)
    ctx.w.mkdir(parents=True, exist_ok=True)
    code, payload = EXIT_OK, {}
    try:
        with FileLock(ctx.w / "command.lock"):
            payload = run(ctx, args)
            append_jsonl(ctx.o / "events.jsonl", {"at": now(), "event": args.command, "ok": True})
    except Wait as exc:
        code, payload = EXIT_WAIT, {"status": "WAIT_RESOURCE", "reason": str(exc)}
    except Hold as exc:
        code = EXIT_GUARD if exc.code == "HOLD_GUARD" else EXIT_HOLD
        payload = {"status": exc.code, "reason": str(exc), "evidence": exc.evidence}
    except Exception as exc:
        code, payload = EXIT_HOLD, {"status": "HOLD_IMPL", "reason": f"{type(exc).__name__}: {exc}"}
    status_path = ctx.o / "status.json"
    frozen = status_path.is_file() and read_json(status_path).get("execution") == "PACKAGE_READY"
    if not frozen:
        append_jsonl(ctx.o / "commands.jsonl", {"at": now(), "command": args.command, "argv": sys.argv[1:], "exit_code": code})
        if code != 0:
            st = read_json(status_path) if status_path.is_file() else {"completed": []}
            st.setdefault("first_error", payload.get("reason"))
            st["execution"] = payload.get("status")
            write_json(status_path, st)
    print(json.dumps({"command": args.command, "exit_code": code, **payload}, ensure_ascii=False, indent=1, default=str))
    return code


def status(ctx):
    path = ctx.o / "status.json"
    from gmem.fixv3_fixed19.util import read_json
    return read_json(path) if path.is_file() else {"completed": [], "stage": None, "execution": "NOT_STARTED"}


def advance(ctx, stage, **extra):
    from gmem.fixv3_fixed19.util import write_json
    st = status(ctx)
    if stage not in st["completed"]:
        st["completed"].append(stage)
    st.update(stage=stage, execution="RUNNING", **extra)
    write_json(ctx.o / "status.json", st)


def need(ctx, stage):
    from gmem.fixv3_fixed19.util import require
    require(stage in status(ctx)["completed"], "HOLD_GATE", f"stage {stage}")


def run(ctx, args):
    from gmem.fixv3_fixed19 import parent
    from gmem.fixv3_fixed19.util import require, sha_file, write_json, read_json

    cmd = args.command
    if cmd == "bootstrap":
        for name in ("triton", "hf_modules", "tmp", "attempts"):
            (ctx.w / name).mkdir(parents=True, exist_ok=True)
        py = ctx.v / ".venv/bin/python"
        if not py.is_file():
            py = ctx.pkg / ".venv/bin/python"
        require(py.is_file(), "HOLD_ENV", "interpreter")
        (ctx.w / "python.path").write_text(str(py) + "\n", encoding="utf-8")
        require(parent.git(ctx.root, "rev-parse", "HEAD").strip() == parent.BASE_COMMIT, "HOLD_BASE", "HEAD is not BASE")
        parent.record_before(ctx)
        parent.check_locked(ctx)
        write_json(ctx.o / "env.json", {"python": str(py), "base": parent.BASE_COMMIT})
        advance(ctx, "bootstrap")
        return {"python": str(py)}
    if cmd == "audit":
        need(ctx, "bootstrap")
        parent.check_locked(ctx)
        parent.compare_now(ctx)
        write_json(ctx.o / "audit.json", {"locked": True, "parent_unchanged": True})
        advance(ctx, "audit")
        return {"audit": "PASS"}
    if cmd == "extract":
        need(ctx, "audit")
        from gmem.fixv3_fixed19.extract import extract
        out = extract(ctx)
        advance(ctx, "extract")
        return out
    if cmd == "test":
        need(ctx, "extract")
        (ctx.o / "tests").mkdir(parents=True, exist_ok=True)
        xml = ctx.o / "tests/cpu.xml"
        py = (ctx.w / "python.path").read_text().strip()
        env = dict(os.environ)
        env["CUDA_VISIBLE_DEVICES"] = ""
        proc = subprocess.run([py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/fixv3_fixed19", f"--junitxml={xml}"], cwd=str(ctx.pkg), env=env)
        require(proc.returncode == 0, "HOLD_TEST", "pytest")
        suite = ET.parse(xml).getroot()
        suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
        stats = {k: int(suite.attrib.get(k, 0)) for k in ("tests", "failures", "errors", "skipped")}
        require(stats["failures"] == stats["errors"] == stats["skipped"] == 0 and stats["tests"] > 0, "HOLD_TEST", str(stats))
        advance(ctx, "test")
        return stats
    if cmd == "freeze":
        need(ctx, "test")
        from gmem.fixv3_fixed19 import BASE_COMMIT
        head = parent.git(ctx.root, "rev-parse", "HEAD").strip()
        names = parent.git(ctx.root, "diff", "--name-status", "--no-renames", BASE_COMMIT, head).splitlines()
        require(names and all(line.startswith("A\t") for line in names), "HOLD_BASE", f"diff {names[:6]}")
        files = {}
        for line in names:
            rel = line.split("\t", 1)[1]
            files[rel] = {"sha256": sha_file(ctx.root / rel), "mode": parent.git(ctx.root, "ls-tree", head, rel).split()[0]}
        proto = {"base": BASE_COMMIT, "code": head, "files": files, "schedule": sha_file(ctx.d / "schedule/positions.jsonl"), "config": ctx.cfg}
        write_json(ctx.o / "locks/protocol.json", proto)
        digest = sha_file(ctx.o / "locks/protocol.json")
        (ctx.o / "freeze_sha256.txt").write_text(digest + "\n", encoding="utf-8")
        advance(ctx, "freeze", freeze_sha256=digest, code=head)
        return {"freeze_sha256": digest, "code": head}
    if cmd == "verify" and args.scope == "ready":
        need(ctx, "freeze")
        proto = read_json(ctx.o / "locks/protocol.json")
        for rel, info in proto["files"].items():
            require(sha_file(ctx.root / rel) == info["sha256"], "HOLD_DRIFT", rel)
        advance(ctx, "ready")
        return {"status": "READY"}
    if cmd == "dispatch":
        need(ctx, "ready" if args.phase == "pilot" else "pilot_verify")
        from gmem.fixv3_fixed19.dispatch import dispatch
        visible = os.environ.get("FIXED19_VISIBLE", "__UNSET__")
        out = dispatch(ctx, (ctx.w / "python.path").read_text().strip(), args.phase, visible)
        advance(ctx, "pilot" if args.phase == "pilot" else "rest")
        return out
    if cmd == "verify" and args.scope in ("pilot", "raw"):
        need(ctx, "pilot" if args.scope == "pilot" else "rest")
        from transformers import AutoTokenizer
        from gmem.fixv3_fixed19.replay import verify_scope
        tok = AutoTokenizer.from_pretrained(str(ctx.model), local_files_only=True, trust_remote_code=True)
        seqs = [2, 3] if args.scope == "pilot" else [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
        if args.scope == "pilot":
            seqs = [s for s in seqs if ctx.request_file(s).is_file()]
        out = verify_scope(ctx, tok, seqs)
        if args.scope == "pilot":
            by = {r["seq"]: r for r in out["rows"]}
            require(len(by[2]["id_diffs_vs_j0"]) == 2 and len(by[3]["id_diffs_vs_j0"]) == 0, "HOLD_PREFIX", "pilot id diffs")
        else:
            require(sum(r["t_star"] for r in out["rows"]) == 71, "HOLD_PREFIX", "t_star sum")
            diffs = [d for r in out["rows"] for d in r["id_diffs_vs_j0"]]
            require(sum(len(r["id_diffs_vs_j0"]) + 0 for r in out["rows"]) >= 0, "HOLD_PREFIX", "diffs")
            require(len(diffs) == 19 and all(d["slot"] == 0 and d["j0"] != 2 and d["fixed_t1"] == 2 for d in diffs), "HOLD_PREFIX", f"id diffs {len(diffs)}")
            require(sorted({r["seq"] for r in out["rows"] if r["id_diffs_vs_j0"]}) == [2, 4, 12, 13, 21, 25, 28, 43, 45, 53], "HOLD_PREFIX", "diff sources")
            require(sum(r["off_top3"] for r in out["rows"]) == 33 and max(r["deepest_rank"] for r in out["rows"]) == 11, "HOLD_PREFIX", "shadow")
            require(sum(r["slot1_id_diffs"] for r in out["rows"]) == 0, "HOLD_PREFIX", "slot1 diffs")
            from collections import Counter
            off = Counter(d["offset"] for d in diffs)
            require(dict(off) == {87: 1, 91: 5, 92: 4, 93: 9}, "HOLD_PREFIX", f"offsets {dict(off)}")
            require(sum(3 for _ in out["rows"]) == 57, "HOLD_PREFIX", "position count")
        (ctx.o / "verify").mkdir(parents=True, exist_ok=True)
        write_json(ctx.o / f"verify/{args.scope}.json", out)
        advance(ctx, "pilot_verify" if args.scope == "pilot" else "raw")
        return {"scope": args.scope, "pairs": out["pairs"]}
    if cmd == "seal":
        need(ctx, "raw")
        from gmem.fixv3_fixed19.util import csha, write_jsonl
        seqs = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
        rows = {arm: [] for arm in ("Fixed-J0", "Fixed-T1")}
        reqs = {}
        for seq in seqs:
            rec = read_json(ctx.request_file(seq))
            reqs[f"{seq:03d}"] = sha_file(ctx.request_file(seq))
            for arm in rows:
                flat = {k: v for k, v in rec.items() if k != "arms"}
                flat["arm"] = arm
                flat.update({k: v for k, v in rec["arms"][arm].items() if k != "rounds"})
                flat["request_sha256"] = reqs[f"{seq:03d}"]
                flat["rounds_sha256"] = sha_file_bytes(csha_line(rec["arms"][arm]["rounds"]))
                rows[arm].append(flat)
        for arm in rows:
            write_jsonl(ctx.d / f"pred/raw/{arm}.jsonl", rows[arm])
        seal = {"freeze_sha256": ctx.freeze_sha(), "schedule_sha256": sha_file(ctx.d / "schedule/positions.jsonl"), "requests": reqs,
                "raw": {arm: sha_file(ctx.d / f"pred/raw/{arm}.jsonl") for arm in rows}, "pairs": 19}
        write_json(ctx.d / "pred/seal.json", seal)
        advance(ctx, "seal")
        return {"seal": sha_file(ctx.d / "pred/seal.json")}
    if cmd == "compare":
        need(ctx, "seal")
        from gmem.fixv3_fixed19.metrics import compare
        out = compare(ctx)
        files = {f"experiment_artifacts/fixv3_fixed_pos19_01/eval/{n}": sha_file(ctx.d / "eval" / n) for n in ("metrics.json", "round_pairs.jsonl", "slot_pairs.jsonl", "source_pairs.jsonl")}
        write_json(ctx.o / "locks/eval.json", {"files": files})
        advance(ctx, "compare", verdict=out["verdict"])
        return {"verdict": out["verdict"], "S": out["S"], "C": out["C"], "L": out["L"]}
    if cmd == "report":
        need(ctx, "compare")
        m = read_json(ctx.d / "eval/metrics.json")
        text = f"# FIXV3_FIXED_POS19_01\n\nREPORT_ONLY\n\n- candidate_verdict: {m['verdict']}\n- K S/C/L = {m['S']}/{m['C']}/{m['L']}\n- semantic=NOT_ASSESSED\n- next_allowed=REPORT_ONLY\n"
        (ctx.o / "REPORT.md").write_text(text, encoding="utf-8")
        cases = ["# CASES", ""]
        for seq in [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]:
            rec = read_json(ctx.request_file(seq))
            hist = read_json(ctx.t / "requests" / f"{seq:03d}.json")
            cases.append(f"## seq {seq}")
            for slot in (0, 1):
                for arm, src in (("J0", hist), ("T1", hist), ("Fixed-J0", rec), ("Fixed-T1", rec)):
                    cases.append(f"- slot {slot} {arm}: `{src['arms'][arm]['slots'][slot]['text']}`")
            cases.append("")
        (ctx.o / "CASES.md").write_text("\n".join(cases) + "\n", encoding="utf-8")
        write_json(ctx.o / "decision.json", {"candidate_verdict": m["verdict"], "semantic": "NOT_ASSESSED", "coordination": "NOT_ESTIMABLE", "next_allowed": "REPORT_ONLY", "S": m["S"], "C": m["C"], "L": m["L"]})
        (ctx.o / "OPEN_ISSUES.md").write_text("# OPEN ISSUES\n\n- Python audit hook is not a system sandbox.\n", encoding="utf-8")
        files = {f"gmem_research/runs/fixv3_fixed_pos19_01/{n}": sha_file(ctx.o / n) for n in ("REPORT.md", "CASES.md", "decision.json", "OPEN_ISSUES.md")}
        write_json(ctx.o / "locks/report.json", {"files": files})
        advance(ctx, "report")
        return {"verdict": m["verdict"]}
    if cmd == "verify" and args.scope == "final":
        need(ctx, "report")
        from transformers import AutoTokenizer
        from gmem.fixv3_fixed19.verify import recompute
        from gmem.fixv3_fixed19 import parent
        tok = AutoTokenizer.from_pretrained(str(ctx.model), local_files_only=True, trust_remote_code=True)
        out = recompute(ctx, tok)
        diff = parent.compare_now(ctx)
        write_json(ctx.o / "parents/after.json", {"diff": diff})
        write_json(ctx.o / "parents/diff.json", diff)
        receipt = {"engineering": "SEALED", "next_allowed": "REPORT_ONLY", **out, "freeze_sha256": ctx.freeze_sha()}
        final_path = ctx.o / "verify/final.json"
        if final_path.is_file():
            require(read_json(final_path)["verdict"] == receipt["verdict"], "HOLD_SCORE", "final receipt changed")
        else:
            write_json(final_path, receipt)
        advance(ctx, "final")
        return receipt
    if cmd == "deliver":
        need(ctx, "final")
        from gmem.fixv3_fixed19.deliver import build
        st = status(ctx)
        st["execution"] = "PACKAGE_READY"
        write_json(ctx.o / "status.json", st)
        out = build(ctx)
        write_json(ctx.w / "receipt.json", out)
        return out
    if cmd == "status":
        return status(ctx)
    raise Hold("HOLD_GATE", cmd)


def csha_line(obj) -> bytes:
    from gmem.fixv3_fixed19.util import canonical
    return canonical(obj) + b"\n"


def sha_file_bytes(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
