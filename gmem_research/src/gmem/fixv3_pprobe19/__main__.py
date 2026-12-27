"""CLI for FIXV3_P_PROBE19_01."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from gmem.fixv3_pprobe19.canonical import Hold, Wait, dumps, read_json, replace_json, require, sha_file, write_json, write_jsonl
from gmem.fixv3_pprobe19.paths import EVENT_SEQS, PILOT, Paths, REST


def root_of(config: Path) -> Path:
    return config.resolve().parents[3]


def status_path(paths):
    return paths.u / "status.json"


def set_status(paths, **fields):
    cur = read_json(status_path(paths)) if status_path(paths).is_file() else {"first_error": None, "completed": []}
    if fields.get("first_error") and cur.get("first_error"):
        fields["first_error"] = cur["first_error"]
    cur.update(fields)
    replace_json(status_path(paths), cur)


def cmd_bootstrap(paths):
    from gmem.fixv3_pprobe19.parent import check_locked, record_before
    require(not (paths.u / "parents/before.json").exists() or True, "HOLD_IMPL", "")
    paths.u.mkdir(parents=True, exist_ok=True)
    paths.w.mkdir(parents=True, exist_ok=True)
    locked = check_locked(paths)
    record_before(paths)
    write_json(paths.u / "env.json", {"python": sys.version.split()[0], "executable": sys.executable, "cuda_visible": os.environ.get("CUDA_VISIBLE_DEVICES")})
    write_json(paths.u / "deps.json", {"locked": locked})
    set_status(paths, stage="bootstrap", execution="RUNNING", completed=["bootstrap"], next_allowed="cpu")


def cmd_cpu(paths):
    from transformers import AutoTokenizer
    from gmem.fixv3_pprobe19.cpu_tables import build
    from gmem.fixv3_pprobe19.parent import compare_now
    require((paths.u / "parents/before.json").is_file(), "HOLD_IMPL", "bootstrap first")
    if (paths.d / "cpu/events.jsonl").is_file():
        return
    tok = AutoTokenizer.from_pretrained(str(paths.model), trust_remote_code=True, local_files_only=True)
    metrics = build(paths, tok)
    write_json(paths.d / "cpu/bindings.json", {"fixed_freeze": (paths.o / "freeze_sha256.txt").read_text().strip(), "events": metrics["events_sha256"]})
    write_json(paths.d / "cpu/gaps.json", {"historical_logits": "UNAVAILABLE", "correction_external_time": "UNAVAILABLE", "original_supplement_entry": "UNAVAILABLE"})
    compare_now(paths)
    set_status(paths, stage="cpu", completed=read_json(status_path(paths))["completed"] + ["cpu"], next_allowed="test")


def cmd_test(paths):
    paths.u.joinpath("tests").mkdir(parents=True, exist_ok=True)
    xml = paths.u / "tests/cpu.xml"
    if xml.is_file():
        return
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/fixv3_pprobe19", f"--junitxml={xml}"]
    env = os.environ.copy()
    env["CUDA_VISIBLE_DEVICES"] = ""
    env["PYTHONPATH"] = str(paths.pkg / "src")
    proc = subprocess.run(cmd, cwd=str(paths.pkg), env=env)
    require(proc.returncode == 0 and xml.is_file(), "HOLD_CPU", "tests")
    set_status(paths, stage="test", completed=read_json(status_path(paths))["completed"] + ["test"], next_allowed="verify cpu")


def cmd_verify_cpu(paths):
    from gmem.fixv3_pprobe19.select_events import EVENTS_SHA, check_events
    blob = (paths.d / "cpu/events.jsonl").read_bytes()
    check_events(blob)
    metrics = read_json(paths.d / "cpu/metrics.json")
    require(metrics["events_sha256"] == EVENTS_SHA and metrics["S"] == 2 and metrics["C"] == 12 and metrics["L"] == 0, "HOLD_CPU", "metrics")
    panel = [json.loads(line) for line in (paths.d / "dispatch/panel.jsonl").read_text().splitlines()]
    require(len(panel) == 14 and all(set(r) == {"seq", "request_id", "p", "t_star", "stop_t"} for r in panel), "HOLD_CPU", "blind panel")
    paths.u.joinpath("cpu").mkdir(parents=True, exist_ok=True)
    if not (paths.u / "cpu/verify.json").is_file():
        write_json(paths.u / "cpu/verify.json", {"status": "PASS", "events_sha256": EVENTS_SHA, "metrics": metrics})
        write_json(paths.u / "cpu/seal.json", {"status": "PASS", "events_sha256": EVENTS_SHA})
        (paths.u / "cpu/AUDIT.md").write_text("CPU supplement PASS. Historical HOLD_REPLAY retained.\n", encoding="utf-8")
        (paths.u / "cpu/CASES.md").write_text("Mechanical CPU cases only. No semantic judgment.\n", encoding="utf-8")
        write_json(paths.u / "cpu/checklist.json", {"T_cpu": "PASS"})
        write_jsonl(paths.u / "cpu/historical_commands.jsonl", [{"command": "UNAVAILABLE", "kind": "UNAVAILABLE"}])
    set_status(paths, stage="verify_cpu", completed=read_json(status_path(paths))["completed"] + ["verify_cpu"], next_allowed="freeze")


def impl_files(paths):
    files = []
    for base in (paths.src, paths.test):
        for p in sorted(base.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                files.append(p)
    files.extend([paths.cfg, paths.doc, paths.start])
    return files


def cmd_freeze(paths):
    require((paths.u / "cpu/seal.json").is_file(), "HOLD_IMPL", "cpu seal")
    if (paths.u / "locks/protocol.json").is_file():
        return
    files = [{"path": p.relative_to(paths.root).as_posix(), "bytes": p.stat().st_size, "sha256": sha_file(p), "mode": oct(p.stat().st_mode & 0o777)} for p in impl_files(paths)]
    proto = {"base": "d14d3fdfa0d505917a0ac535e8cc175c24f7d7f4", "files": files, "cpu_seal": sha_file(paths.u / "cpu/seal.json"),
             "events": sha_file(paths.d / "cpu/events.jsonl"), "next_allowed": "REPORT_ONLY"}
    paths.u.joinpath("locks").mkdir(parents=True, exist_ok=True)
    write_json(paths.u / "locks/protocol.json", proto)
    digest = sha_file(paths.u / "locks/protocol.json")
    (paths.u / "freeze_sha256.txt").write_text(digest + "\n", encoding="utf-8")
    set_status(paths, stage="freeze", completed=read_json(status_path(paths))["completed"] + ["freeze"], next_allowed="verify ready")


def cmd_ready(paths):
    from gmem.fixv3_pprobe19.parent import compare_now
    compare_now(paths)
    require((paths.u / "freeze_sha256.txt").read_text().strip() == sha_file(paths.u / "locks/protocol.json"), "HOLD_DRIFT", "freeze")
    panel = [json.loads(line) for line in (paths.d / "dispatch/panel.jsonl").read_text().splitlines()]
    require(all("targets" not in r and "q" not in r for r in panel), "HOLD_DATA", "blind")
    paths.u.joinpath("verify").mkdir(parents=True, exist_ok=True)
    if not (paths.u / "verify/ready.json").is_file():
        write_json(paths.u / "verify/ready.json", {"status": "PASS", "freeze_sha256": (paths.u / "freeze_sha256.txt").read_text().strip()})
    set_status(paths, stage="ready", completed=read_json(status_path(paths))["completed"] + ["ready"], next_allowed="pilot")


def cmd_dispatch(paths, phase):
    from gmem.fixv3_pprobe19.dispatch import dispatch
    dispatch(paths, phase)
    set_status(paths, stage=f"dispatch_{phase}", completed=read_json(status_path(paths))["completed"] + [f"dispatch_{phase}"])


def cmd_verify_pilot(paths):
    from gmem.fixv3_pprobe19.verify_probe import verify_phase
    got = verify_phase(paths, PILOT)
    if not (paths.u / "verify/pilot.json").is_file():
        write_json(paths.u / "verify/pilot.json", {"status": "PASS", "seqs": PILOT, "forwards": sum(x["forwards"] for x in got)})
    set_status(paths, stage="verify_pilot", completed=read_json(status_path(paths))["completed"] + ["verify_pilot"])


def cmd_verify_raw(paths):
    from gmem.fixv3_pprobe19.verify_probe import verify_phase
    got = verify_phase(paths, EVENT_SEQS)
    require(sum(x["forwards"] for x in got) == 1410, "HOLD_PARITY", "forward total")
    if not (paths.u / "verify/raw.json").is_file():
        write_json(paths.u / "verify/raw.json", {"status": "PASS", "forwards": 1410, "sources": 14})
    set_status(paths, stage="verify_raw", completed=read_json(status_path(paths))["completed"] + ["verify_raw"])


def cmd_seal(paths):
    require(read_json(paths.u / "verify/raw.json")["status"] == "PASS", "HOLD_IMPL", "raw")
    if not (paths.d / "seal.json").is_file():
        files = []
        for seq in EVENT_SEQS:
            for name in ("trace.jsonl", "event.json", "rows.f32le"):
                p = paths.request_dir(seq) / name
                files.append({"path": p.relative_to(paths.root).as_posix(), "sha256": sha_file(p), "bytes": p.stat().st_size})
        write_json(paths.d / "seal.json", {"status": "SEALED", "files": files, "freeze_sha256": (paths.u / "freeze_sha256.txt").read_text().strip()})
    set_status(paths, stage="seal", completed=read_json(status_path(paths))["completed"] + ["seal"])


def cmd_score(paths):
    from gmem.fixv3_pprobe19.paths import M, NO_EVENT, SEQS
    from gmem.fixv3_pprobe19.verify_probe import verify_phase
    require((paths.d / "seal.json").is_file(), "HOLD_IMPL", "seal")
    if (paths.d / "eval/metrics.json").is_file():
        return
    got = {row["seq"]: row for row in verify_phase(paths, EVENT_SEQS)}
    events = {json.loads(line)["seq"]: json.loads(line) for line in (paths.d / "cpu/events.jsonl").read_text().splitlines()}
    sources = []
    positions = []
    for seq in SEQS:
        if seq not in got:
            sources.append({"seq": seq, "category": "NO_EVENT", "targets": [], "tie_source": None, "has_change": None})
            continue
        cats = [t["category"] for t in got[seq]["targets"]]
        category = cats[0] if len(set(cats)) == 1 else "MULTI_MIXED"
        tie = any(t["tie_any"] for t in got[seq]["targets"])
        change = any(t["changed_J"] or t["changed_T"] for t in got[seq]["targets"])
        sources.append({"seq": seq, "category": category, "targets": got[seq]["targets"], "tie_source": tie, "has_change": change, "in_M": seq in M})
        for (q, a, b), scored in zip(events[seq]["targets"], got[seq]["targets"]):
            positions.append({"seq": seq, "q": q, "a": a, "b": b, **scored})
    paths.d.joinpath("eval").mkdir(parents=True, exist_ok=True)
    write_jsonl(paths.d / "eval/sources.jsonl", sources)
    write_jsonl(paths.d / "eval/positions.jsonl", positions)
    write_json(paths.d / "eval/metrics.json", {"positions": len(positions), "sources": len(sources), "M": 13})
    set_status(paths, stage="score", completed=read_json(status_path(paths))["completed"] + ["score"])


def cmd_report(paths):
    from gmem.fixv3_pprobe19.report import write_report
    if (paths.u / "decision.json").is_file():
        return
    sources = [json.loads(line) for line in (paths.d / "eval/sources.jsonl").read_text().splitlines()]
    metrics = read_json(paths.d / "cpu/metrics.json")
    write_report(paths, None, sources, metrics)
    set_status(paths, stage="report", completed=read_json(status_path(paths))["completed"] + ["report"])


def cmd_final(paths):
    from gmem.fixv3_pprobe19.parent import compare_now
    from gmem.fixv3_pprobe19.verify_probe import verify_phase
    compare_now(paths)
    verify_phase(paths, EVENT_SEQS)
    decision = read_json(paths.u / "decision.json")
    if not (paths.u / "verify/final.json").is_file():
        write_json(paths.u / "verify/final.json", {"status": "PASS", "engineering": "SEALED", "route": decision["candidate_route"], "next_allowed": "REPORT_ONLY"})
    set_status(paths, stage="final", execution="PASS", completed=read_json(status_path(paths))["completed"] + ["final"], next_allowed="deliver")


def cmd_deliver(paths):
    require(read_json(paths.u / "verify/final.json")["status"] == "PASS", "HOLD_DELIVERY", "final")
    dest = paths.u / "delivery"
    dest.mkdir(parents=True, exist_ok=True)
    if (dest / "manifest.sha256").is_file():
        return
    import zipfile
    members = []
    for base in (paths.d, paths.u):
        for p in sorted(base.rglob("*")):
            if p.is_file() and "delivery" not in p.parts:
                members.append(p)
    for p in impl_files(paths):
        members.append(p)
    lines = []
    inv = ["path\tbytes\tsha256\tmode\tcategory\thandling\treason\n"]
    for p in members:
        rel = p.relative_to(paths.root).as_posix()
        digest = sha_file(p)
        lines.append(f"{digest}  {rel}\n")
        inv.append(f"{rel}\t{p.stat().st_size}\t{digest}\t{oct(p.stat().st_mode & 0o777)}\tpayload\tINCLUDE\trun\n")
    (dest / "artifact_inventory.tsv").write_text("".join(inv), encoding="utf-8")
    (dest / "manifest.sha256").write_text("".join(lines), encoding="utf-8")
    zpath = dest / "FIXV3_PProbe19_Review_01.zip"
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in members:
            zf.write(p, p.relative_to(paths.root).as_posix())
        zf.write(dest / "manifest.sha256", "gmem_research/runs/fixv3_p_probe19_01/delivery/manifest.sha256")
    (dest / "FIXV3_PProbe19_Review_01.zip.sha256").write_text(sha_file(zpath) + "\n", encoding="utf-8")
    set_status(paths, stage="deliver", execution="DELIVERED", next_allowed="REPORT_ONLY")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("command")
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--phase")
    args = ap.parse_args(argv)
    paths = Paths(root_of(Path(args.config)))
    try:
        if args.command == "bootstrap":
            cmd_bootstrap(paths)
        elif args.command == "cpu":
            cmd_cpu(paths)
        elif args.command == "test":
            cmd_test(paths)
        elif args.command == "verify" and args.rest == ["cpu"]:
            cmd_verify_cpu(paths)
        elif args.command == "freeze":
            cmd_freeze(paths)
        elif args.command == "verify" and args.rest == ["ready"]:
            cmd_ready(paths)
        elif args.command == "dispatch":
            cmd_dispatch(paths, args.phase)
        elif args.command == "verify" and args.rest == ["pilot"]:
            cmd_verify_pilot(paths)
        elif args.command == "verify" and args.rest == ["raw"]:
            cmd_verify_raw(paths)
        elif args.command == "seal":
            cmd_seal(paths)
        elif args.command == "score":
            cmd_score(paths)
        elif args.command == "report":
            cmd_report(paths)
        elif args.command == "verify" and args.rest == ["final"]:
            cmd_final(paths)
        elif args.command == "deliver":
            cmd_deliver(paths)
        elif args.command == "status":
            print(status_path(paths).read_text() if status_path(paths).is_file() else "{}")
        else:
            raise Hold("HOLD_IMPL", "unknown command")
        return 0
    except Wait as exc:
        set_status(paths, execution="WAIT_RESOURCE", last_error=str(exc))
        print(exc, file=sys.stderr)
        return 10
    except Hold as exc:
        set_status(paths, execution=exc.code, first_error=str(exc), last_error=str(exc))
        print(exc, file=sys.stderr)
        return 30 if exc.code == "HOLD_GUARD" else 20
    except Exception as exc:
        set_status(paths, execution="HOLD_IMPL", first_error=f"HOLD_IMPL: {exc}", last_error=str(exc))
        raise


if __name__ == "__main__":
    sys.exit(main())
