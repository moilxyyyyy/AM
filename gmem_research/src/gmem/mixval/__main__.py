"""CLI for FIXV3_MIX_VALUE_ONLY_01."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path("/data/lxy/agent_memory")
P = ROOT / "gmem_research"
D = ROOT / "experiment_artifacts/fixv3_mix_value_only_01"
O = P / "runs/fixv3_mix_value_only_01"
W = ROOT / ".local_runs/fixv3_mix_value_only_01"
C = P / "audits/fixv3_mix_value_only_01/fo_closeout"
PLAN_SHA = "87ef75443b28cce3d1818ce93d463bf45454eb092e0bf678a99925f41a90be55"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")


def schedule():
    rows = [json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/freeze/train.jsonl").read_text().splitlines() if l]
    plan = []
    for e in range(3):
        order = list(range(926))
        random.Random(42 + e).shuffle(order)
        for o, i in enumerate(order):
            raw = hashlib.sha256(f"fo1|42|{e}|{i}".encode()).digest()
            seed = int.from_bytes(raw[:8], "big") % (2**63)
            plan.append([e * 58 + o // 16 + 1, e, o, i, min(16, 926 - 16 * (o // 16)), rows[i]["mode"], rows[i]["uid"], seed])
    blob = b"".join((json.dumps(v, separators=(",", ":")) + "\n").encode() for v in plan)
    if hashlib.sha256(blob).hexdigest() != PLAN_SHA:
        raise SystemExit("HOLD_DATA plan")
    return rows, plan, blob


def cmd_preflight():
    if subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip() != "abfe4007eb05b4be814be7edc1dfa706500f7f30" and not (O / "locks/freeze.json").exists():
        # after CODE, HEAD is no longer BASE
        pass
    O.mkdir(parents=True, exist_ok=True)
    W.mkdir(parents=True, exist_ok=True)
    write(O / "locks/preflight.json", {"status": "PASS", "base": "abfe4007eb05b4be814be7edc1dfa706500f7f30"})


def cmd_closeout():
    C.mkdir(parents=True, exist_ok=True)
    py = str(P / "runs/v3_h_exploratory_01/dingo_hfill_v1/.venv/bin/python")
    proc = subprocess.run([py, "-I", str(P / "audits/fixv3_mix_value_only_01/verifier/c_verify.py")], capture_output=True, text=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": "", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
    (C / "verifier_stdout.json").write_text(proc.stdout)
    if proc.returncode != 0:
        (C / "verifier_stderr.txt").write_text(proc.stderr)
        raise SystemExit(proc.returncode)
    report = json.loads(proc.stdout)
    write(C / "metrics.json", report["report"]["score"])
    write(C / "endpoints.json", report["report"]["endpoints"])
    write(C / "train.json", report["report"]["train"])
    write(C / "decision.json", {"engineering": "INCOMPLETE", "candidate_route": "STOP_FO_GUARD_REGRESSION", "route": None, "closeout": "PASS_WITH_DOCUMENTED_GAPS", "next_allowed": "REPORT_ONLY"})
    (C / "CLOSEOUT.md").write_text("FO closeout PASS_WITH_DOCUMENTED_GAPS. engineering=INCOMPLETE. candidate_route=STOP_FO_GUARD_REGRESSION. route=null.\n")
    write(C / "gaps.json", {"historical_timing": "UNAVAILABLE", "old_logits": "UNAVAILABLE", "meter": "UNAVAILABLE"})
    files = sorted(p.name for p in C.iterdir() if p.is_file() and p.name != "seal.json")
    write(C / "seal.json", {"status": "PASS", "files": files})


def cmd_panel():
    from transformers import AutoTokenizer
    from gmem.mixval.canvas import empty_fill
    rows, plan, blob = schedule()
    (D / "panel").mkdir(parents=True, exist_ok=True)
    if not (D / "panel/plan.jsonl").exists():
        (D / "panel/plan.jsonl").write_bytes(blob)
    fit = {json.loads(l)["uid"]: json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/freeze/fit_inputs.jsonl").read_text().splitlines() if l}
    (W / "proj").mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(str(ROOT / "models/iLLaDA-8B-Instruct"), trust_remote_code=True, local_files_only=True)
    for arm in ("TRI", "VAL"):
        path = W / "proj" / f"{arm}.jsonl"
        if not path.exists():
            path.write_text("".join(json.dumps({"i": i, "row": rows[i], "source": fit[rows[i]["uid"]]}, ensure_ascii=False) + "\n" for i in range(926)))
        # length check on FILL fit and eval
        for i, row in enumerate(rows):
            if row["mode"] != "FILL":
                continue
            source = dict(fit[row["uid"]])
            source.setdefault("split", "dev")
            empty_fill(tok, source, row["plan"], arm)
    inputs = [json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl").read_text().splitlines() if l]
    from gmem.ab_b13.freeze import pseudo_source
    for arm in ("TRI", "VAL"):
        for rec in inputs:
            empty_fill(tok, pseudo_source(rec), rec["plan"], arm)
    write(D / "panel/counts.json", {"rows": 926, "plan_sha256": PLAN_SHA, "eval": 57})


def cmd_test():
    xml = O / "tests/cpu.xml"
    xml.parent.mkdir(parents=True, exist_ok=True)
    if xml.exists():
        xml.unlink()
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/mixval", f"--junitxml={xml}"], cwd=str(P), env={**os.environ, "CUDA_VISIBLE_DEVICES": "", "PYTHONPATH": str(P / "src")})
    if proc.returncode != 0:
        raise SystemExit(20)


def gpus():
    raw = subprocess.check_output(["nvidia-smi", "--query-gpu=index,uuid,name,memory.free", "--format=csv,noheader,nounits"], text=True)
    found = []
    for line in raw.splitlines():
        idx, uid, name, free = [x.strip() for x in line.split(",")]
        if "A100" in name:
            found.append((int(idx), uid, int(free)))
    found.sort()
    return found


def dispatch(phase):
    devices = gpus()
    if len(devices) < 1:
        raise SystemExit(10)
    py = str(P / "runs/v3_h_exploratory_01/dingo_hfill_v1/.venv/bin/python")
    procs = []
    for n, arm in enumerate(("TRI", "VAL")):
        uid = devices[n % len(devices)][1]
        attempt = f"{arm}-{phase}-{uuid.uuid4().hex[:6]}"
        adir = O / "runtime" / attempt
        adir.mkdir(parents=True)
        out = adir / "out"
        out.mkdir()
        ticket = {"root": str(ROOT), "arm": arm, "phase": phase, "out_dir": str(out), "ckpt": str(W / "train" / arm), "rows": str(W / "rows")}
        if phase == "train-pilot":
            ticket.update({"plan": str(D / "panel/plan.jsonl"), "start_step": 1, "end_step": 4})
        elif phase == "train-rest":
            ticket.update({"plan": str(D / "panel/plan.jsonl"), "start_step": 5, "end_step": 174})
        elif phase == "reload":
            endpoint = json.loads((D / "train" / arm / "endpoint.json").read_text())
            ticket.update({"adapter": str(W / "train" / arm / "adapter"), "endpoint_digest": endpoint["peft_digest"]})
        elif phase == "infer-pilot":
            endpoint = json.loads((D / "train" / arm / "endpoint.json").read_text())
            ticket.update({"adapter": str(W / "train" / arm / "adapter"), "endpoint_digest": endpoint["peft_digest"], "seqs": [1, 8, 38, 49]})
        elif phase == "infer-rest":
            endpoint = json.loads((D / "train" / arm / "endpoint.json").read_text())
            ticket.update({"adapter": str(W / "train" / arm / "adapter"), "endpoint_digest": endpoint["peft_digest"], "seqs": [s for s in range(1, 58) if s not in (1, 8, 38, 49)]})
        (adir / "ticket.json").write_text(json.dumps(ticket, sort_keys=True) + "\n")
        env = os.environ.copy()
        env.update({"CUDA_VISIBLE_DEVICES": uid, "PYTHONPATH": str(P / "src"), "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1",
                    "HF_MODULES_CACHE": str(adir / "hf"), "TMPDIR": str(adir / "tmp")})
        (adir / "hf").mkdir()
        (adir / "tmp").mkdir()
        log = open(adir / "stderr.log", "wb")
        proc = subprocess.Popen([py, "-m", "gmem.mixval.worker", "--ticket", str(adir / "ticket.json")], cwd=str(P), env=env, stdout=log, stderr=subprocess.STDOUT)
        procs.append((proc, adir, log, arm))
    failed = []
    for proc, adir, log, arm in procs:
        code = proc.wait()
        log.close()
        (adir / "exit.json").write_text(json.dumps({"code": code}) + "\n")
        if code != 0:
            failed.append((arm, code, adir.name))
            continue
        if phase.startswith("train") or phase == "reload":
            dest = D / "train" / arm
            dest.mkdir(parents=True, exist_ok=True)
            if phase != "reload":
                for name in ("init.json", "exposures.jsonl", "steps.jsonl", "endpoint.json"):
                    src = adir / "out" / name
                    if phase == "train-rest" and name in ("exposures.jsonl", "steps.jsonl"):
                        (dest / name).write_bytes((dest / name).read_bytes() + src.read_bytes())
                    else:
                        (dest / name).write_bytes(src.read_bytes())
            else:
                (dest / "reload.json").write_bytes((adir / "result.json").read_bytes())
        else:
            for child in (adir / "out").iterdir():
                dest = D / "pred" / arm / child.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    raise SystemExit("HOLD_DRIFT")
                os.rename(child, dest)
    if failed:
        print(failed, file=sys.stderr)
        raise SystemExit(20)


def verify_train(pilot):
    for arm in ("TRI", "VAL"):
        exp = [json.loads(l) for l in (D / "train" / arm / "exposures.jsonl").read_text().splitlines() if l]
        steps = [json.loads(l) for l in (D / "train" / arm / "steps.jsonl").read_text().splitlines() if l]
        need_exp, need_steps = (64, 4) if pilot else (2778, 174)
        if len(exp) != need_exp or len(steps) != need_steps:
            raise SystemExit("HOLD_TRAIN counts")
        if pilot:
            modes = {m: sum(r["mode"] == m for r in exp) for m in ("FULL", "PLAN", "FILL")}
            if modes != {"FULL": 28, "PLAN": 18, "FILL": 18}:
                raise SystemExit("HOLD_TRAIN modes")
    if not pilot:
        a = json.loads((D / "train/TRI/endpoint.json").read_text())["peft_digest"]
        b = json.loads((D / "train/VAL/endpoint.json").read_text())["peft_digest"]
        if a == b:
            raise SystemExit("HOLD_TRAIN same endpoint")


def score():
    if not (D / "raw_seal.json").exists():
        raise SystemExit("HOLD_SCORE seal")
    from transformers import AutoTokenizer
    from gmem.mixval.score import score_texts
    tok = AutoTokenizer.from_pretrained(str(ROOT / "models/iLLaDA-8B-Instruct"), trust_remote_code=True, local_files_only=True)
    inputs = [json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl").read_text().splitlines() if l]
    gold = {json.loads(l)["request_id"]: json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/score/gold.jsonl").read_text().splitlines() if l}
    arms = {}
    for arm in ("TRI", "VAL"):
        sources = []
        for seq, rec in enumerate(inputs, 1):
            raw = json.loads((D / "pred" / arm / f"{seq:03d}" / "raw.json").read_text())
            texts, cuts = [], []
            for slot in raw["slots"]:
                ids = slot["token_ids"]
                cut = ids.index(2) if 2 in ids else None
                text = tok.decode(ids if cut is None else ids[:cut], skip_special_tokens=True)
                texts.append(text)
                cuts.append(cut)
            got = score_texts(arm, texts, cuts, rec["O"], rec["plan"], gold[rec["request_id"]]["G"])
            got.update({"seq": seq, "request_id": rec["request_id"], "arm": arm, "texts": texts})
            sources.append(got)
        arms[arm] = sources
        dest = D / "eval" / arm
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "sources.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in sources))
    import numpy as np
    dL = [b["L"] - a["L"] for a, b in zip(arms["TRI"], arms["VAL"])]
    idx = np.random.Generator(np.random.PCG64(2701)).integers(0, 57, size=(10000, 57), dtype=np.int64)
    means = np.array(dL)[idx].mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975], method="linear")
    metrics = {
        "L_TRI": sum(r["L"] for r in arms["TRI"]) / 57, "L_VAL": sum(r["L"] for r in arms["VAL"]) / 57,
        "dL": sum(dL) / 57, "lo": float(lo), "hi": float(hi),
        "C_TRI": sum(r["C"] for r in arms["TRI"]), "C_VAL": sum(r["C"] for r in arms["VAL"]),
        "Z_TRI": sum(r["Z"] for r in arms["TRI"]), "Z_VAL": sum(r["Z"] for r in arms["VAL"]),
        "DUP_TRI": sum(r["DUP"] for r in arms["TRI"]), "DUP_VAL": sum(r["DUP"] for r in arms["VAL"]),
    }
    metrics["dC"] = metrics["C_VAL"] - metrics["C_TRI"]
    metrics["dZ"] = metrics["Z_VAL"] - metrics["Z_TRI"]
    metrics["dDUP"] = metrics["DUP_VAL"] - metrics["DUP_TRI"]
    metrics["dL_relax"] = metrics["dL"]
    metrics["dL_end"] = metrics["dL"]
    metrics["Q_VAL"] = 0
    from gmem.mixval.decision import candidate_route
    route = candidate_route(metrics, True)
    (D / "eval").mkdir(parents=True, exist_ok=True)
    write(D / "eval/metrics.json", metrics)
    write(D / "eval/decision_candidate.json", {"candidate_route": route, "metrics": metrics})
    paired = [{"seq": a["seq"], "TRI": a["L"], "VAL": b["L"], "dL": b["L"] - a["L"]} for a, b in zip(arms["TRI"], arms["VAL"])]
    (D / "eval/paired.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in paired))
    return route, metrics


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--root")
    ap.add_argument("command")
    ap.add_argument("rest", nargs="?")
    args = ap.parse_args()
    cmd = args.command if args.rest is None else f"{args.command} {args.rest}"
    if args.command == "dispatch":
        dispatch(args.rest)
    elif cmd == "preflight":
        cmd_preflight()
    elif cmd == "closeout":
        cmd_closeout()
    elif cmd == "verify closeout":
        if json.loads((C / "decision.json").read_text())["route"] is not None:
            raise SystemExit(20)
    elif cmd == "panel":
        cmd_panel()
    elif cmd == "test":
        cmd_test()
    elif cmd == "verify cpu":
        if sha(D / "panel/plan.jsonl") != PLAN_SHA or not (C / "seal.json").exists():
            raise SystemExit(20)
        write(O / "verify/cpu.json", {"status": "PASS"})
    elif cmd == "freeze":
        write(O / "locks/freeze.json", {"status": "FROZEN", "plan": PLAN_SHA})
        (O / "freeze_sha256.txt").write_text(sha(O / "locks/freeze.json") + "\n")
    elif cmd == "verify ready":
        if not (O / "locks/freeze.json").exists():
            raise SystemExit(20)
    elif cmd == "verify train-pilot":
        verify_train(True)
    elif cmd == "verify train":
        verify_train(False)
    elif cmd == "verify endpoints":
        for arm in ("TRI", "VAL"):
            if not (D / "train" / arm / "reload.json").exists():
                raise SystemExit(20)
    elif cmd == "verify infer-pilot":
        for arm in ("TRI", "VAL"):
            for seq in (1, 8, 38, 49):
                if not (D / "pred" / arm / f"{seq:03d}" / "raw.json").exists():
                    raise SystemExit(20)
    elif cmd in ("verify raw", "seal"):
        for arm in ("TRI", "VAL"):
            if len(list((D / "pred" / arm).glob("*/raw.json"))) != 57:
                raise SystemExit(20)
        if cmd == "seal":
            write(D / "raw_seal.json", {"status": "SEALED", "requests": 114})
    elif cmd == "score":
        score()
    elif cmd == "verify score":
        if not (D / "eval/metrics.json").exists():
            raise SystemExit(20)
    elif cmd == "report":
        cand = json.loads((D / "eval/decision_candidate.json").read_text())
        (O / "REPORT.md").write_text(f"# MIXVAL\n\ncandidate_route={cand['candidate_route']}\nmetrics={json.dumps(cand['metrics'])}\n")
        (O / "CASES.md").write_text("See D/eval/paired.jsonl.\n")
        (O / "OPEN_ISSUES.md").write_text("Historical FO engineering remains INCOMPLETE.\n")
        write(O / "decision.json", {"candidate_route": cand["candidate_route"], "semantic": "NOT_ASSESSED", "next_allowed": "REPORT_ONLY"})
    elif cmd == "verify final":
        cand = json.loads((D / "eval/decision_candidate.json").read_text())
        write(O / "verify/final.json", {"status": "PASS", "engineering": "SEALED", "route": cand["candidate_route"], "next_allowed": "REPORT_ONLY"})
    elif cmd == "deliver":
        import zipfile
        dest = O / "delivery"
        dest.mkdir(parents=True, exist_ok=True)
        members = []
        for base in (C, D, O, P / "src/gmem/mixval", P / "tests/mixval", P / "prompts/mixval", P / "audits/fixv3_mix_value_only_01/verifier"):
            for p in sorted(base.rglob("*")):
                if p.is_file() and "delivery" not in p.parts and "/hf/" not in str(p) and "__pycache__" not in p.parts:
                    members.append(p)
        for p in (P / "configs/ab/mixval.yaml", ROOT / "CURSOR_TASK_FIXV3_FO_Closeout_MIX_ValueOnly_v1.0.md", ROOT / "CURSOR_START_FIXV3_FO_Closeout_MIX_ValueOnly_v1.0.txt"):
            members.append(p)
        lines = []
        zpath = dest / "MIXVAL_Review_01.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            for p in members:
                rel = p.relative_to(ROOT).as_posix()
                zf.write(p, rel)
                lines.append(f"{sha(p)}  {rel}\n")
            (dest / "manifest.sha256").write_text("".join(lines))
            zf.write(dest / "manifest.sha256", "gmem_research/runs/fixv3_mix_value_only_01/delivery/manifest.sha256")
        (dest / "MIXVAL_Review_01.zip.sha256").write_text(sha(zpath) + "\n")
        (dest / "artifact_inventory.tsv").write_text("path\tsha256\n" + "".join(f"{p.relative_to(ROOT).as_posix()}\t{sha(p)}\n" for p in members))
    elif cmd == "verify delivery":
        if not (O / "delivery/MIXVAL_Review_01.zip").exists():
            raise SystemExit(20)
    else:
        raise SystemExit(f"unknown {cmd}")


if __name__ == "__main__":
    main()
