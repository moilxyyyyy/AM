"""CLI of stage B (§11). Every command writes its own log directory."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import traceback

from gmem.ab_b13 import guard, state
from gmem.ab_b13.config import load_context
from gmem.ab_b13.util import EXIT_HOLD, EXIT_OK, EXIT_VIOLATION, EXIT_WAIT, FileLock, Hold, Violation, Wait, git, now, read_json, require, write_json


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gmem.ab_b13")
    p.add_argument("--config", required=True)
    p.add_argument("--data-root", required=True)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("preflight", "freeze", "structural", "seal", "score", "decide", "report", "status", "deliver"):
        sub.add_parser(name)
    sub.add_parser("verify").add_argument("--scope", required=True, choices=["ready", "b0", "b1", "pred", "progress", "final"])
    sub.add_parser("dispatch").add_argument("--batch", required=True, choices=["b0", "train", "infer-pair", "infer-serial"])
    review = sub.add_parser("review")
    review.add_argument("action", choices=["plan", "register", "pack", "import", "sync", "finalize"])
    review.add_argument("--phase", choices=["CAL", "B"])
    review.add_argument("--round", choices=["primary-secondary", "arbiter"])
    return p


def execute(ctx, args) -> tuple[int, dict]:
    command = args.command
    if command == "preflight":
        from gmem.ab_b13 import freeze

        run = freeze.preflight(ctx)
        state.update(ctx, done="preflight", stage="preflight", execution="RUNNING", reasons=[])
        return EXIT_OK, {"run_id": run["run_id"]}
    require((ctx.out / "run.json").is_file(), "HOLD_GATE", "run preflight first")
    if command == "freeze":
        from gmem.ab_b13 import freeze

        record = freeze.freeze(ctx)
        state.update(ctx, done="freeze", stage="freeze", execution="RUNNING")
        return EXIT_OK, {"eval": record["eval"], "first64_changed": record["first64_changed"], "probe_uids": len(record["probe_uids"])}
    if command == "dispatch":
        from gmem.ab_b13.scheduler import Scheduler

        return Scheduler(ctx).dispatch(args.batch)
    if command == "verify":
        return cmd_verify(ctx, args.scope)
    if command == "structural":
        from gmem.ab_b13 import freeze, infer

        freeze.check_code_lock(ctx)
        tok = freeze.load_tokenizers(ctx)
        result = infer.structural_bound(ctx, tok)
        path = ctx.out / "structural.json"
        if path.is_file():
            require(read_json(path) == result, "HOLD_DRIFT", "structural decision already recorded")
        else:
            write_json(path, result)
        state.update(ctx, done="structural", stage="structural")
        return EXIT_OK, {"B_J": result["B_J"], "trigger_serial": result["trigger_serial"], "arms": result["arms"]}
    if command == "seal":
        from gmem.ab_b13 import freeze, infer

        freeze.check_code_lock(ctx)
        out = infer.seal(ctx, freeze.load_tokenizers(ctx))
        state.update(ctx, done="seal", stage="seal")
        return EXIT_OK, {"requests": out["requests"], "slots": out["slots"], "arms": sorted(out["arms"])}
    if command == "review":
        return cmd_review(ctx, args)
    if command == "score":
        from gmem.ab_b13 import score

        score.score(ctx)
        state.update(ctx, done="score", stage="score")
        return EXIT_OK, {"status": "SCORED"}
    if command == "decide":
        from gmem.ab_b13 import decision

        result = decision.decide(ctx)
        complete = result["execution"] == "COMPLETE"
        state.update(ctx, done="decide" if complete else None, stage="decide", next_allowed=result["next_allowed"], **({"execution": "COMPLETE"} if complete else {}))
        return EXIT_OK, {k: result[k] for k in ("execution", "delivery", "capability", "coordination", "next_allowed")}
    if command == "report":
        from gmem.ab_b13 import report

        state.update(ctx)
        out = report.write_report(ctx)
        state.update(ctx, done="report")
        return EXIT_OK, out
    if command == "status":
        status = state.update(ctx)
        return EXIT_OK, {k: status[k] for k in ("stage", "execution", "completed", "pending", "gpu_wall_seconds", "gpu_elapsed_seconds", "next_command", "reason_codes")}
    if command == "deliver":
        from gmem.ab_b13 import delivery

        state.update(ctx)
        return EXIT_OK, delivery.deliver(ctx)
    raise Hold("HOLD_GATE", command)


def cmd_verify(ctx, scope: str) -> tuple[int, dict]:
    if scope == "ready":
        from gmem.ab_b13 import freeze

        out = freeze.verify_ready(ctx)
        state.update(ctx, done="ready", stage="ready", next_command="dispatch --batch b0")
        return EXIT_OK, out
    if scope == "b0":
        from gmem.ab_b13 import train

        out = train.verify_b0(ctx)
        state.update(ctx, done="b0", stage="b0", next_command="dispatch --batch train")
        return EXIT_OK, {"status": out["status"], "changed_exposures": out["changed_exposures"], "checks": out["checks"]}
    if scope == "b1":
        from gmem.ab_b13 import train

        out = train.verify_b1(ctx)
        state.update(ctx, done="b1", stage="b1", next_command="dispatch --batch infer-pair")
        return EXIT_OK, {"status": "B1_PASS", "checks": out["checks"]}
    if scope == "pred":
        from gmem.ab_b13 import freeze, infer

        out = infer.verify_pred(ctx, freeze.load_tokenizers(ctx))
        state.update(ctx, done="pred", stage="pred", next_command="review plan")
        return EXIT_OK, out
    from gmem.ab_b13 import report

    out = report.verify_final(ctx) if scope == "final" else report.verify_progress(ctx, "progress")
    if scope == "final" and out["ok"]:
        state.update(ctx, done="final", stage="final", execution="COMPLETE")
    return (EXIT_OK if out["ok"] else EXIT_HOLD), {"ok": out["ok"], "failed": [c for c in out["checks"] if not c["ok"]], "n_checks": len(out["checks"])}


def cmd_review(ctx, args) -> tuple[int, dict]:
    from gmem.ab_b13 import review

    action = args.action
    if action == "plan":
        out = review.plan(ctx)
        state.update(ctx, done="review_plan", stage="review")
        return EXIT_OK, out
    if action == "register":
        review.register(ctx)
        return EXIT_OK, {"status": "REGISTERED"}
    if action == "finalize":
        st = review.load_state(ctx, "B")
        pool = review.candidate_pool(ctx)
        if pool["cases"]:
            require("arbiter" in st["rounds"] and review.round_complete(st, ("primary", "secondary", "arbiter")), "HOLD_REVIEW", "review incomplete")
        state.update(ctx, done="review", stage="review")
        return EXIT_OK, {"status": "FINALIZED"}
    require(args.phase is not None, "HOLD_REVIEW", "--phase required")
    if action == "pack":
        out = review.pack(ctx, args.phase, args.round)
    elif action == "sync":
        out = review.sync(ctx, args.phase)
    else:
        out = review.import_returns(ctx, args.phase)
    transfers = {p: review.used_transfers(review.load_state(ctx, p)) for p in ("CAL", "B")}
    state.update(ctx, stage="review", review_transfers=transfers)
    if out.get("status") in ("WAIT", "WAIT_REPAIR"):
        code = "WAIT_CAL_RETURNS" if args.phase == "CAL" else "WAIT_B_R3" if args.round == "arbiter" else "WAIT_B_R12"
        state.update(ctx, execution="WAIT_REPAIR" if out["status"] == "WAIT_REPAIR" else code, reasons=[code])
        return EXIT_WAIT, out
    return EXIT_OK, out


class Tee(io.TextIOBase):
    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for stream in self.streams:
            stream.write(text)
        return len(text)

    def flush(self):
        for stream in self.streams:
            stream.flush()


def log_dir(ctx, name: str):
    base = ctx.out / "logs"
    base.mkdir(parents=True, exist_ok=True)
    index = 1
    while True:
        folder = base / f"{index:03d}_{name}"
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            index += 1


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    ctx = load_context(args.config, args.data_root)
    name = "_".join(x for x in (args.command, getattr(args, "action", None), getattr(args, "batch", None), getattr(args, "scope", None), getattr(args, "phase", None), getattr(args, "round", None)) if x)
    folder = log_dir(ctx, name)
    before = read_json(ctx.out / "status.json") if (ctx.out / "status.json").is_file() else None
    record = {"command": ["python", "-m", "gmem.ab_b13", *(argv if argv is not None else sys.argv[1:])], "started_at": now(), "head": git(ctx.root, "rev-parse", "HEAD"), "pid": os.getpid(), "status_before": before}
    guard.install(ctx, "cpu")
    payload: dict = {}
    with (folder / "stdout.log").open("w", encoding="utf-8") as out_file, (folder / "stderr.log").open("w", encoding="utf-8") as err_file:
        with contextlib.redirect_stdout(Tee(sys.__stdout__, out_file)), contextlib.redirect_stderr(Tee(sys.__stderr__, err_file)):
            try:
                if args.command == "dispatch":
                    code, payload = execute(ctx, args)
                else:
                    with FileLock(ctx.out / "runtime" / "command.lock"):
                        code, payload = execute(ctx, args)
            except Wait as exc:
                code, payload = EXIT_WAIT, {"status": exc.code, "reason": str(exc)}
                if (ctx.out / "run.json").is_file():
                    state.update(ctx, execution=exc.code, reasons=[str(exc)])
            except Violation as exc:
                code, payload = EXIT_VIOLATION, {"status": "VIOLATION", "reason": str(exc)}
            except Hold as exc:
                code, payload = EXIT_HOLD, {"status": exc.code, "reason": str(exc)}
                if (ctx.out / "run.json").is_file() and args.command not in ("status", "deliver", "report"):
                    state.update(ctx, execution=exc.code, reasons=[str(exc)])
            except Exception:
                traceback.print_exc()
                code, payload = EXIT_VIOLATION, {"status": "ERROR"}
            print(json.dumps({"command": name, "exit_code": code, **payload}, ensure_ascii=False, indent=1))
    record.update({"finished_at": now(), "exit_code": code, "status_after": read_json(ctx.out / "status.json") if (ctx.out / "status.json").is_file() else None, "denied_reads": guard.report()["denied"]})
    write_json(folder / "command.json", record)
    return code


if __name__ == "__main__":
    sys.exit(main())
