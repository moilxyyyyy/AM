"""CLI for FIXV3_FO_MATCHED_V1."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from gmem.fixv3_fo.config import load_config
from gmem.fixv3_fo.io_safe import Hold, Wait, read_json, replace_json, require, sha_file, write_json
from gmem.fixv3_fo.paths import Paths


def root_of(config: Path) -> Path:
    return config.resolve().parents[3]


def status(paths, **fields):
    path = paths.o / "status.json"
    cur = read_json(path) if path.is_file() else {"first_error": None, "completed": []}
    if fields.get("first_error") and cur.get("first_error"):
        fields["first_error"] = cur["first_error"]
    cur.update(fields)
    replace_json(path, cur)


def cmd_preflight(paths):
    from gmem.fixv3_fo.parent import check_locked, compare_now, snapshot_base
    require(os.environ.get("CUDA_VISIBLE_DEVICES", None) == "", "HOLD_ENV", "CPU mask")
    paths.o.mkdir(parents=True, exist_ok=True)
    paths.w.mkdir(parents=True, exist_ok=True)
    observed = check_locked(paths)
    snapshot_base(paths)
    compare_now(paths)
    write_json(paths.o / "env/preflight.json", {"python": sys.version.split()[0], "locked": len(observed), "cuda": os.environ.get("CUDA_VISIBLE_DEVICES")})
    status(paths, stage="preflight", execution="RUNNING", completed=["preflight"])


def cmd_test(paths):
    paths.o.joinpath("tests").mkdir(parents=True, exist_ok=True)
    xml = paths.o / "tests/cpu.xml"
    if xml.is_file():
        return
    env = os.environ.copy()
    env["CUDA_VISIBLE_DEVICES"] = ""
    env["PYTHONPATH"] = str(paths.pkg / "src")
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/fixv3_fo", f"--junitxml={xml}"], cwd=str(paths.pkg), env=env)
    require(proc.returncode == 0, "HOLD_TEST", "pytest")
    status(paths, stage="test", completed=read_json(paths.o / "status.json")["completed"] + ["test"])


def cmd_closeout(paths):
    from gmem.fixv3_fo.closeout import run_closeout
    if (paths.c / "decision.json").is_file():
        return
    run_closeout(paths)
    status(paths, stage="closeout", completed=read_json(paths.o / "status.json")["completed"] + ["closeout"])


def cmd_verify_closeout(paths):
    from gmem.fixv3_fo.verify.closeout import verify_closeout
    got = verify_closeout(paths)
    if not (paths.c / "VERIFY.json").is_file():
        write_json(paths.c / "VERIFY.json", got)
    if not (paths.c / "seal.json").is_file():
        files = sorted(p.relative_to(paths.root).as_posix() for p in paths.c.rglob("*") if p.is_file() and p.name != "seal.json")
        write_json(paths.c / "seal.json", {"status": "PASS", "files": files, "decision": sha_file(paths.c / "decision.json")})
    status(paths, stage="verify_closeout", completed=read_json(paths.o / "status.json")["completed"] + ["verify_closeout"])


def cmd_panel(paths):
    from gmem.fixv3_fo.panel import build_panel
    build_panel(paths)
    status(paths, stage="panel", completed=read_json(paths.o / "status.json")["completed"] + ["panel"])


def cmd_verify_cpu(paths):
    from gmem.fixv3_fo.panel import FO_SHA, MIX_SHA
    require(sha_file(paths.d / "panel/MIX.jsonl") == MIX_SHA and sha_file(paths.d / "panel/FO.jsonl") == FO_SHA, "HOLD_DATA", "panel")
    require((paths.c / "seal.json").is_file(), "HOLD_DATA", "c seal")
    paths.o.joinpath("verify").mkdir(parents=True, exist_ok=True)
    if not (paths.o / "verify/cpu.json").is_file():
        write_json(paths.o / "verify/cpu.json", {"status": "PASS", "mix": MIX_SHA, "fo": FO_SHA})
    status(paths, stage="verify_cpu", completed=read_json(paths.o / "status.json")["completed"] + ["verify_cpu"])


def impl_files(paths):
    files = []
    for base in (paths.src, paths.test):
        for p in sorted(base.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                files.append(p)
    files.extend([paths.cfg, paths.doc, paths.start])
    return files


def cmd_freeze(paths):
    require((paths.o / "verify/cpu.json").is_file(), "HOLD_IMPL", "cpu")
    if (paths.o / "locks/protocol.json").is_file():
        return
    files = [{"path": p.relative_to(paths.root).as_posix(), "bytes": p.stat().st_size, "sha256": sha_file(p)} for p in impl_files(paths)]
    paths.o.joinpath("locks").mkdir(parents=True, exist_ok=True)
    write_json(paths.o / "locks/protocol.json", {"base": "edd3aa7e658960f3ad2254708387782b0ffbd847", "files": files, "next_allowed": "REPORT_ONLY"})
    (paths.o / "freeze_sha256.txt").write_text(sha_file(paths.o / "locks/protocol.json") + "\n")
    status(paths, stage="freeze", completed=read_json(paths.o / "status.json")["completed"] + ["freeze"])


def cmd_ready(paths):
    from gmem.fixv3_fo.parent import compare_now
    compare_now(paths)
    require(sha_file(paths.o / "locks/protocol.json") == (paths.o / "freeze_sha256.txt").read_text().strip(), "HOLD_DRIFT", "freeze")
    if not (paths.o / "verify/ready.json").is_file():
        write_json(paths.o / "verify/ready.json", {"status": "PASS"})
    status(paths, stage="ready", completed=read_json(paths.o / "status.json")["completed"] + ["ready"])


def cmd_dispatch(paths, phase):
    from gmem.fixv3_fo.dispatch import dispatch
    dispatch(paths, phase)
    status(paths, stage=phase, completed=read_json(paths.o / "status.json")["completed"] + [phase])


def cmd_verify_train(paths, pilot: bool):
    for arm, n_exp, n_steps in (("MIX", 64 if pilot else 2778, 4 if pilot else 174), ("FO", 18 if pilot else 924, 4 if pilot else 174)):
        rows = [json.loads(line) for line in (paths.d / "train" / arm / "exposures.jsonl").read_text().splitlines() if line]
        steps = [json.loads(line) for line in (paths.d / "train" / arm / "steps.jsonl").read_text().splitlines() if line]
        require(len(rows) == n_exp and len(steps) == n_steps, "HOLD_TRAIN", f"{arm} counts {len(rows)} {len(steps)}")
        if arm == "FO":
            require(all(r["mode"] == "FILL" for r in rows), "HOLD_TRAIN", "FO mode")
    name = "train_pilot" if pilot else "train"
    if not (paths.o / f"verify/{name}.json").is_file():
        write_json(paths.o / f"verify/{name}.json", {"status": "PASS"})
    status(paths, stage=name, completed=read_json(paths.o / "status.json")["completed"] + [name])


def reload_endpoints(paths):
    """Record PEFT digests after training. Runs in a fresh process per arm from the controller via worker? Here CPU-only file checks plus optional GPU reload are done by a helper script."""
    return


def cmd_verify_raw(paths):
    for arm in ("MIX", "FO"):
        n = len(list((paths.d / "pred" / arm).glob("*/raw.json")))
        require(n == 57, "HOLD_REPLAY", f"{arm} raw {n}")
    if not (paths.d / "raw_seal.json").is_file():
        write_json(paths.d / "raw_seal.json", {"status": "SEALED", "arms": ["MIX", "FO"], "requests": 114})
    status(paths, stage="raw", completed=read_json(paths.o / "status.json")["completed"] + ["raw"])


def cmd_score(paths):
    from transformers import AutoTokenizer
    from gmem.fixv3_fo.decision import route_of
    from gmem.fixv3_fo.score import run_score
    tok = AutoTokenizer.from_pretrained(str(paths.model), trust_remote_code=True, local_files_only=True)
    metrics = run_score(paths, tok)
    route = route_of(metrics, True)
    write_json(paths.d / "eval/decision_candidate.json", {"candidate_route": route, "metrics": metrics})
    status(paths, stage="score", completed=read_json(paths.o / "status.json")["completed"] + ["score"])


def cmd_report(paths):
    from gmem.fixv3_fo.report import write_report
    cand = read_json(paths.d / "eval/decision_candidate.json")
    write_report(paths, cand["metrics"], cand["candidate_route"])
    status(paths, stage="report", completed=read_json(paths.o / "status.json")["completed"] + ["report"])


def cmd_final(paths):
    from gmem.fixv3_fo.parent import compare_now
    compare_now(paths)
    decision = read_json(paths.o / "decision.json")
    if not (paths.o / "verify/final.json").is_file():
        write_json(paths.o / "verify/final.json", {"status": "PASS", "engineering": "SEALED", "route": decision["candidate_route"],
                                                  "c_engineering": "INCOMPLETE", "next_allowed": "REPORT_ONLY"})
    status(paths, stage="final", execution="PASS", completed=read_json(paths.o / "status.json")["completed"] + ["final"])


def cmd_deliver(paths):
    from gmem.fixv3_fo.delivery import deliver
    digest = deliver(paths)
    status(paths, stage="deliver", execution="SEALED_READY_FOR_DELIVERY", zip_sha256=digest)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("command")
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--phase")
    args = ap.parse_args(argv)
    paths = Paths(root_of(Path(args.config)))
    load_config(args.config)
    try:
        if args.command == "preflight":
            cmd_preflight(paths)
        elif args.command == "test":
            cmd_test(paths)
        elif args.command == "closeout":
            cmd_closeout(paths)
        elif args.command == "verify" and args.rest == ["closeout"]:
            cmd_verify_closeout(paths)
        elif args.command == "panel":
            cmd_panel(paths)
        elif args.command == "verify" and args.rest == ["cpu"]:
            cmd_verify_cpu(paths)
        elif args.command == "freeze":
            cmd_freeze(paths)
        elif args.command == "verify" and args.rest == ["ready"]:
            cmd_ready(paths)
        elif args.command == "dispatch":
            cmd_dispatch(paths, args.phase)
        elif args.command == "verify" and args.rest == ["train-pilot"]:
            cmd_verify_train(paths, True)
        elif args.command == "verify" and args.rest == ["train"]:
            cmd_verify_train(paths, False)
        elif args.command == "verify" and args.rest == ["infer-pilot"]:
            for arm in ("MIX", "FO"):
                require(all((paths.d / "pred" / arm / f"{s:03d}" / "raw.json").is_file() for s in (1, 8, 38, 49)), "HOLD_REPLAY", arm)
            write_json(paths.o / "verify/infer_pilot.json", {"status": "PASS"})
        elif args.command == "verify" and args.rest == ["raw"]:
            cmd_verify_raw(paths)
        elif args.command == "seal":
            cmd_verify_raw(paths)
        elif args.command == "score":
            cmd_score(paths)
        elif args.command == "report":
            cmd_report(paths)
        elif args.command == "verify" and args.rest == ["final"]:
            cmd_final(paths)
        elif args.command == "deliver":
            cmd_deliver(paths)
        elif args.command == "status":
            print((paths.o / "status.json").read_text() if (paths.o / "status.json").is_file() else "{}")
        else:
            raise Hold("HOLD_IMPL", "unknown command")
        return 0
    except Wait as exc:
        status(paths, execution="WAIT_RESOURCE", last_error=str(exc))
        print(exc, file=sys.stderr)
        return 10
    except Hold as exc:
        status(paths, execution=exc.code, first_error=str(exc), last_error=str(exc))
        print(exc, file=sys.stderr)
        return 20
    except Exception as exc:
        status(paths, execution="HOLD_IMPL", first_error=f"HOLD_IMPL: {exc}", last_error=str(exc))
        raise


if __name__ == "__main__":
    sys.exit(main())
