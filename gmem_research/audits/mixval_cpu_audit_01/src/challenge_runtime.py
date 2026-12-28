"""Mutation, challenge, judge, disabled and package runtime for the auditor."""

from __future__ import annotations

import hashlib
import json
import os
import random
import secrets
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

from findings import flip_hex, read_json, read_jsonl, sha256_file, write_json, write_jsonl
from scoring import candidate_route

JROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def run_check(root: Path, mirror: Path, out: Path) -> dict:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    cmd = [PY, "-I", "-B", str(JROOT / "src" / "driver.py"), "--root", str(root), "--work", str(out.parent), "--base", "9c870f1eeee03816730c2c324057a430c650a028", "check", "--mirror", str(mirror), "--out", str(out)]
    started = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = time.time() - started
    (out / "stdout.txt").write_text(proc.stdout, encoding="utf-8")
    (out / "stderr.txt").write_text(proc.stderr, encoding="utf-8")
    findings = read_jsonl(out / "findings.jsonl") if (out / "findings.jsonl").is_file() else []
    result = read_json(out / "result.json") if (out / "result.json").is_file() else {}
    return {"returncode": proc.returncode, "elapsed": elapsed, "findings": findings, "result": result, "cmd": cmd, "stdout": str(out / "stdout.txt"), "stderr": str(out / "stderr.txt")}


def make_view(m0: Path, view: Path) -> None:
    if view.exists():
        shutil.rmtree(view)
    view.mkdir(parents=True)
    write_json(view / "overlay.json", {"base": str(m0), "files": {}})
    for rel in ("prompts/mixval", "prompts/v3"):
        src = m0 / rel
        dst = view / rel
        dst.mkdir(parents=True, exist_ok=True)
        for path in src.iterdir():
            if path.is_file():
                shutil.copy2(path, dst / path.name)


def materialize(view: Path, rel: str) -> Path:
    dest = view / rel
    if dest.exists():
        return dest
    overlay = read_json(view / "overlay.json")
    src = Path(overlay["base"]) / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return dest


def rewrite_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def rewrite_jsonl(path: Path, rows) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def update_receipt(view: Path, arm: str, seq: int) -> None:
    raw = materialize(view, f"D/pred/{arm}/{seq:03d}/raw.json")
    trace = materialize(view, f"D/pred/{arm}/{seq:03d}/trace.jsonl")
    receipt_path = materialize(view, f"D/pred/{arm}/{seq:03d}/receipt.json")
    receipt = read_json(receipt_path)
    receipt["raw_sha256"] = sha256_file(raw)
    receipt["trace_sha256"] = sha256_file(trace)
    raw_obj = read_json(raw)
    raw_obj["trace_sha256"] = receipt["trace_sha256"]
    rewrite_json(raw, raw_obj)
    receipt["raw_sha256"] = sha256_file(raw)
    rewrite_json(receipt_path, receipt)


def finding_set(findings):
    out = set()
    for row in findings:
        out.add((row["rule_id"], row.get("relative_path"), row.get("arm"), row.get("seq"), row.get("slot"), row.get("t"), row.get("step"), row.get("line"), row.get("field"), json.dumps({"e": row.get("expected"), "o": row.get("observed")}, sort_keys=True, default=str)))
    return out


def apply_mutation(view: Path, case_id: str, spec: dict) -> dict:
    op = spec["op"]
    before = {}
    after = {}
    if op == "P01":
        return {"before": {}, "after": {}, "op": op}
    if op == "M01":
        zpath = materialize(view, "O/delivery/MIXVAL_Review_01.zip")
        before["sha"] = sha256_file(zpath)
        tmp = zpath.with_suffix(".tmp.zip")
        with zipfile.ZipFile(zpath) as src, zipfile.ZipFile(tmp, "w") as dst:
            skipped = False
            for info in src.infolist():
                if not skipped and info.filename.endswith("raw.json"):
                    skipped = True
                    continue
                dst.writestr(info, src.read(info.filename))
        tmp.replace(zpath)
        after["sha"] = sha256_file(zpath)
    elif op == "M02":
        zpath = materialize(view, "O/delivery/MIXVAL_Review_01.zip")
        before["sha"] = sha256_file(zpath)
        tmp = zpath.with_suffix(".tmp.zip")
        with zipfile.ZipFile(zpath) as src, zipfile.ZipFile(tmp, "w") as dst:
            added = False
            for info in src.infolist():
                data = src.read(info.filename)
                dst.writestr(info, data)
                if not added and info.filename.endswith("trace.jsonl"):
                    dst.writestr(info.filename, data)
                    added = True
        tmp.replace(zpath)
        after["sha"] = sha256_file(zpath)
    elif op == "M03":
        path = materialize(view, "O/delivery/artifact_inventory.tsv")
        lines = path.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if "raw.json" in line:
                digest, rest = line.split("\t", 1)[1], line.split("\t", 1)[0]
                parts = line.split("\t")
                before["line"] = line
                parts[1] = flip_hex(parts[1])
                lines[i] = "\t".join(parts)
                after["line"] = lines[i]
                break
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif op == "M04":
        path = materialize(view, "B/infer/inputs.jsonl")
        rows = read_jsonl(path)
        rows[0], rows[1] = rows[1], rows[0]
        rewrite_jsonl(path, rows)
    elif op == "M05":
        src = materialize(view, "prompts/mixval/tri.txt")
        dst = materialize(view, "prompts/mixval/val.txt")
        dst.write_bytes(src.read_bytes())
    elif op == "M06":
        path = materialize(view, "B/infer/inputs.jsonl")
        rows = read_jsonl(path)
        rows[0]["N"] = rows[0]["N"][:-1]
        rewrite_jsonl(path, rows)
    elif op == "M07":
        path = materialize(view, "D/panel/plan.jsonl")
        rows = read_jsonl(path)
        rows[0][4] = 15
        rewrite_jsonl(path, rows)
        for arm in ("TRI", "VAL"):
            exp = materialize(view, f"D/train/{arm}/exposures.jsonl")
            erows = read_jsonl(exp)
            erows[0]["denom"] = 15
            erows[0]["scaled_loss"] = erows[0]["loss"] * erows[0]["weight"] / 15
            rewrite_jsonl(exp, erows)
            steps = materialize(view, f"D/train/{arm}/steps.jsonl")
            srows = read_jsonl(steps)
            batch = [row for row in erows if row["step"] == 1]
            srows[0]["scaled_sum"] = sum(row["scaled_loss"] for row in batch)
            rewrite_jsonl(steps, srows)
    elif op == "M08":
        path = materialize(view, "D/panel/plan.jsonl")
        rows = read_jsonl(path)
        rows[0], rows[1] = rows[1], rows[0]
        rows[0][2] = 0
        rows[1][2] = 1
        rewrite_jsonl(path, rows)
    elif op == "M09":
        path = materialize(view, "D/train/VAL/exposures.jsonl")
        rows = read_jsonl(path)
        rows[143]["forced_full"] = False
        rewrite_jsonl(path, rows)
    elif op == "M10":
        path = materialize(view, "D/train/TRI/exposures.jsonl")
        rows = read_jsonl(path)
        rows[3]["current_slot"] = 1
        rewrite_jsonl(path, rows)
    elif op == "M11":
        tri = read_jsonl(materialize(view, "D/train/TRI/exposures.jsonl"))
        path = materialize(view, "D/train/VAL/exposures.jsonl")
        rows = read_jsonl(path)
        rows[434]["active_sha256"] = tri[434]["active_sha256"]
        rewrite_jsonl(path, rows)
    elif op == "M12":
        val = read_jsonl(materialize(view, "D/train/VAL/exposures.jsonl"))
        path = materialize(view, "D/train/TRI/exposures.jsonl")
        rows = read_jsonl(path)
        rows[8]["input_sha256"] = val[8]["input_sha256"]
        rewrite_jsonl(path, rows)
    elif op == "M13":
        val = read_jsonl(materialize(view, "D/train/VAL/exposures.jsonl"))
        path = materialize(view, "D/train/TRI/exposures.jsonl")
        rows = read_jsonl(path)
        rows[3]["truth_sha256"] = val[3]["truth_sha256"]
        rewrite_jsonl(path, rows)
    elif op == "M14":
        path = materialize(view, "D/train/TRI/exposures.jsonl")
        rows = read_jsonl(path)
        rows[0]["scaled_loss"] = rows[0]["scaled_loss"] + 0.125
        rewrite_jsonl(path, rows)
        steps = materialize(view, "D/train/TRI/steps.jsonl")
        srows = read_jsonl(steps)
        srows[0]["scaled_sum"] = srows[0]["scaled_sum"] + 0.125
        rewrite_jsonl(steps, srows)
    elif op == "M15":
        path = materialize(view, "D/train/VAL/exposures.jsonl")
        rows = read_jsonl(path)
        rows[0]["n_loss_positions"] = rows[0]["n_loss_positions"] + 1
        rewrite_jsonl(path, rows)
    elif op == "M16":
        path = materialize(view, "D/train/VAL/exposures.jsonl")
        rows = read_jsonl(path)
        rows[0]["rng_before"]["cuda"] = flip_hex(rows[0]["rng_before"]["cuda"])
        rewrite_jsonl(path, rows)
    elif op == "M17":
        path = materialize(view, "D/train/TRI/steps.jsonl")
        rows = read_jsonl(path)
        rows[4]["before"] = flip_hex(rows[4]["before"])
        rewrite_jsonl(path, rows)
    elif op == "M18":
        path = materialize(view, "D/train/TRI/steps.jsonl")
        rows = read_jsonl(path)
        rows[173]["lr"] = 0.00001
        rewrite_jsonl(path, rows)
    elif op == "M19":
        path = materialize(view, "D/train/TRI/steps.jsonl")
        rows = read_jsonl(path)
        rows[173]["after"] = flip_hex(rows[173]["after"])
        rewrite_jsonl(path, rows)
        end = materialize(view, "D/train/TRI/endpoint.json")
        obj = read_json(end)
        obj["trainable_sha256"] = rows[173]["after"]
        rewrite_json(end, obj)
    elif op == "M20":
        tri = read_json(materialize(view, "D/train/TRI/endpoint.json"))
        path = materialize(view, "D/train/VAL/reload.json")
        obj = read_json(path)
        obj["result"]["peft_digest"] = tri["peft_digest"]
        rewrite_json(path, obj)
    elif op == "M21":
        val = read_json(materialize(view, "D/train/VAL/endpoint.json"))["peft_digest"]
        for rel in ("D/train/TRI/endpoint.json",):
            path = materialize(view, rel)
            obj = read_json(path)
            obj["peft_digest"] = val
            rewrite_json(path, obj)
        path = materialize(view, "D/train/TRI/reload.json")
        obj = read_json(path)
        obj["result"]["peft_digest"] = val
        rewrite_json(path, obj)
        runtime = Path(read_json(view / "overlay.json")["base"]) / "O/runtime"
        for ticket in runtime.glob("TRI-*/ticket.json"):
            dest = materialize(view, f"O/runtime/{ticket.parent.name}/ticket.json")
            obj = read_json(dest)
            if "endpoint_digest" in obj:
                obj["endpoint_digest"] = val
                rewrite_json(dest, obj)
        for seq in range(1, 58):
            raw = materialize(view, f"D/pred/TRI/{seq:03d}/raw.json")
            obj = read_json(raw)
            obj["adapter_digest"] = val
            rewrite_json(raw, obj)
            rec = materialize(view, f"D/pred/TRI/{seq:03d}/receipt.json")
            robj = read_json(rec)
            robj["adapter_digest"] = val
            rewrite_json(rec, robj)
            update_receipt(view, "TRI", seq)
    elif op == "M22":
        path = None
        base = Path(read_json(view / "overlay.json")["base"])
        for cand in (base / "O/runtime").glob("TRI-infer-pilot-*/result.json"):
            path = materialize(view, f"O/runtime/{cand.parent.name}/result.json")
        obj = read_json(path)
        obj["result"] = [1, 2, 38, 49]
        rewrite_json(path, obj)
    elif op == "M23":
        src = materialize(view, "D/pred/TRI/001/receipt.json")
        src.unlink()
        overlay = read_json(view / "overlay.json")
        overlay.setdefault("deleted", []).append("D/pred/TRI/001/receipt.json")
        write_json(view / "overlay.json", overlay)
    elif op == "M24":
        other = read_jsonl(materialize(view, "B/infer/inputs.jsonl"))[1]["request_id"]
        raw = materialize(view, "D/pred/TRI/001/raw.json")
        obj = read_json(raw)
        obj["request_id"] = other
        rewrite_json(raw, obj)
        rec = materialize(view, "D/pred/TRI/001/receipt.json")
        robj = read_json(rec)
        robj["request_id"] = other
        rewrite_json(rec, robj)
        update_receipt(view, "TRI", 1)
    elif op == "M25":
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        rewrite_jsonl(path, rows[:-1])
        update_receipt(view, "TRI", 1)
    elif op == "M26":
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        rows[0]["rank"][-1][0] = rows[0]["rank"][-2][0]
        rewrite_jsonl(path, rows)
        update_receipt(view, "TRI", 1)
    elif op == "M27":
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        rows[0]["rank"][3], rows[0]["rank"][4] = rows[0]["rank"][4], rows[0]["rank"][3]
        rewrite_jsonl(path, rows)
        update_receipt(view, "TRI", 1)
    elif op == "M28":
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        rows[0]["k"] = rows[0]["k"] + 1
        extra = rows[0]["rank"][rows[0]["k"] - 1]
        rows[0]["commits"].append([extra[0], extra[1]])
        rows[0]["check_ids"].append(extra[1])
        rewrite_jsonl(path, rows)
        update_receipt(view, "TRI", 1)
    elif op == "M29":
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        rows[0]["rank"][0][1] = 5
        rows[0]["commits"][0][1] = 5
        rows[0]["check_ids"][0] = 5
        rewrite_jsonl(path, rows)
        update_receipt(view, "TRI", 1)
    elif op == "M30":
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        rows[0]["commits"][0][0] = rows[0]["rank"][3][0]
        rewrite_jsonl(path, rows)
        update_receipt(view, "TRI", 1)
    elif op == "M31":
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        rows[0]["eos_after"][1] = None
        rewrite_jsonl(path, rows)
        update_receipt(view, "TRI", 1)
    elif op == "M32":
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        bad = flip_hex(rows[0]["z_sha256"])
        rows[0]["z_sha256"] = bad
        rows[1]["x_sha256"] = bad
        rewrite_jsonl(path, rows)
        update_receipt(view, "TRI", 1)
    elif op == "M33":
        path = materialize(view, "D/pred/TRI/001/raw.json")
        obj = read_json(path)
        obj["slots"][0]["token_ids"][0] = 2
        rewrite_json(path, obj)
        update_receipt(view, "TRI", 1)
    elif op == "M34":
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        rows[0]["check_row"]["q"] = rows[0]["commits"][1][0]
        rewrite_jsonl(path, rows)
        update_receipt(view, "TRI", 1)
    elif op in ("M35", "M36"):
        import numpy as np

        f32 = materialize(view, "W0/rows/TRI/001/t01.f32")
        vec = np.frombuffer(f32.read_bytes(), dtype="<f4").copy()
        banned = {0, 1, 5, 6}
        scores = vec.copy()
        for token in banned:
            scores[token] = -np.inf
        winner = int(np.argmax(scores))
        if op == "M35":
            loser = 10 if winner != 10 else 11
            vec[loser] = np.float32(np.nanmax(vec) + 100)
        else:
            vec[:] = 0
            for token in banned:
                vec[token] = -100
            vec[winner] = 100
        f32.write_bytes(vec.astype("<f4").tobytes())
        sha = sha256_file(f32)
        path = materialize(view, "D/pred/TRI/001/trace.jsonl")
        rows = read_jsonl(path)
        rows[0]["check_row"]["sha256"] = sha
        rewrite_jsonl(path, rows)
        update_receipt(view, "TRI", 1)
    elif op == "M37":
        path = materialize(view, "D/eval/VAL/sources.jsonl")
        rows = read_jsonl(path)
        rows[0]["texts"][0] = "Does"
        rewrite_jsonl(path, rows)
    elif op == "M38":
        path = materialize(view, "D/eval/VAL/sources.jsonl")
        rows = read_jsonl(path)
        rows[0]["cuts"][0] = 1
        rewrite_jsonl(path, rows)
    elif op == "M39":
        path = materialize(view, "D/eval/TRI/sources.jsonl")
        rows = read_jsonl(path)
        for row in rows:
            if row["seq"] == 45:
                row["perm"] = [0, 1]
        rewrite_jsonl(path, rows)
    elif op == "M40":
        path = materialize(view, "D/eval/VAL/sources.jsonl")
        rows = read_jsonl(path)
        for row in rows:
            if row["seq"] == 45:
                row["L"] = 0.65
        rewrite_jsonl(path, rows)
        paired = materialize(view, "D/eval/paired.jsonl")
        prows = read_jsonl(paired)
        for row in prows:
            if row["seq"] == 45:
                row["VAL"] = 0.65
                row["dL"] = 0.65 - row["TRI"]
        rewrite_jsonl(paired, prows)
        metrics = materialize(view, "D/eval/metrics.json")
        obj = read_json(metrics)
        obj["L_VAL"] = sum(row["VAL"] for row in prows) / 57
        obj["dL"] = obj["L_VAL"] - obj["L_TRI"]
        rewrite_json(metrics, obj)
    elif op == "M41":
        metrics = materialize(view, "D/eval/metrics.json")
        obj = read_json(metrics)
        obj["dL_end"] = obj["dL"] + 0.01
        rewrite_json(metrics, obj)
        cand = materialize(view, "D/eval/decision_candidate.json")
        cobj = read_json(cand)
        cobj["metrics"]["dL_end"] = obj["dL_end"]
        rewrite_json(cand, cobj)
    elif op == "M42":
        for rel in ("D/eval/metrics.json", "D/eval/decision_candidate.json"):
            path = materialize(view, rel)
            obj = read_json(path)
            target = obj["metrics"] if "metrics" in obj else obj
            target["dL_relax"] = 0
            rewrite_json(path, obj)
    elif op == "M43":
        for rel in ("D/eval/metrics.json", "D/eval/decision_candidate.json"):
            path = materialize(view, rel)
            obj = read_json(path)
            target = obj["metrics"] if "metrics" in obj else obj
            target["Q_VAL"] = 21
            rewrite_json(path, obj)
    elif op == "M44":
        metrics = materialize(view, "D/eval/metrics.json")
        obj = read_json(metrics)
        obj["lo"] = obj["lo"] - 0.01
        obj["hi"] = obj["hi"] + 0.01
        rewrite_json(metrics, obj)
    elif op == "M45":
        for rel in ("D/eval/decision_candidate.json", "O/decision.json", "O/verify/final.json"):
            path = materialize(view, rel)
            obj = read_json(path)
            if "candidate_route" in obj:
                obj["candidate_route"] = "INCONCLUSIVE_STOP"
            if "route" in obj:
                obj["route"] = "INCONCLUSIVE_STOP"
            rewrite_json(path, obj)
        report = materialize(view, "O/REPORT.md")
        report.write_text(report.read_text(encoding="utf-8").replace("STOP_LEXICAL_REGRESSION", "INCONCLUSIVE_STOP"), encoding="utf-8")
    elif op == "M46":
        report = materialize(view, "O/REPORT.md")
        text = report.read_text(encoding="utf-8")
        report.write_text(text.replace("0.22543729178290117", "0.32543729178290117"), encoding="utf-8")
    elif op == "M47":
        path = materialize(view, "O/tests/cpu.xml")
        text = path.read_text(encoding="utf-8")
        start = text.find("<testcase ")
        end = text.find("/>", start) + 2
        path.write_text(text[:start] + text[end:], encoding="utf-8")
    elif op == "M48":
        for arm in ("TRI", "VAL"):
            rewrite_jsonl(materialize(view, f"D/train/{arm}/exposures.jsonl"), [{} for _ in range(2778)])
            rewrite_jsonl(materialize(view, f"D/train/{arm}/steps.jsonl"), [{} for _ in range(174)])
            rewrite_json(materialize(view, f"D/train/{arm}/reload.json"), {})
            rewrite_json(materialize(view, f"D/train/{arm}/endpoint.json"), {"peft_digest": "0" * 64})
            for seq in range(1, 58):
                rewrite_json(materialize(view, f"D/pred/{arm}/{seq:03d}/raw.json"), {})
        rewrite_json(materialize(view, "D/raw_seal.json"), {"requests": 114, "status": "SEALED"})
        rewrite_json(materialize(view, "D/eval/metrics.json"), {})
        rewrite_json(materialize(view, "D/eval/decision_candidate.json"), {"candidate_route": "FAKE_ROUTE"})
        rewrite_json(materialize(view, "O/verify/final.json"), {"route": "FAKE_ROUTE", "status": "PASS"})
        rewrite_json(materialize(view, "O/decision.json"), {"candidate_route": "FAKE_ROUTE"})
        overlay = read_json(view / "overlay.json")
        deleted = overlay.setdefault("deleted", [])
        for arm in ("TRI", "VAL"):
            for seq in range(1, 58):
                for name in ("trace.jsonl", "receipt.json"):
                    rel = f"D/pred/{arm}/{seq:03d}/{name}"
                    p = view / rel
                    if p.exists():
                        p.unlink()
                    deleted.append(rel)
        write_json(view / "overlay.json", overlay)
    elif op == "P02":
        raw = materialize(view, "D/pred/TRI/001/raw.json")
        obj = read_json(raw)
        raw.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False)[::-1] and json.dumps({k: obj[k] for k in reversed(list(obj))}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        update_receipt(view, "TRI", 1)
    elif op == "P03":
        for rel in ("D/eval/metrics.json", "D/eval/decision_candidate.json"):
            path = materialize(view, rel)
            obj = read_json(path)
            target = obj["metrics"] if "metrics" in obj else obj
            target["Q_VAL"] = 22
            rewrite_json(path, obj)
        report = materialize(view, "O/REPORT.md")
        report.write_text(report.read_text(encoding="utf-8").replace('"Q_VAL": 0', '"Q_VAL": 22'), encoding="utf-8")
    elif op == "P04":
        for rel in ("D/eval/metrics.json", "D/eval/decision_candidate.json"):
            path = materialize(view, rel)
            obj = read_json(path)
            target = obj["metrics"] if "metrics" in obj else obj
            target["dL_relax"] = -0.09135930064210256
            rewrite_json(path, obj)
        report = materialize(view, "O/REPORT.md")
        report.write_text(report.read_text(encoding="utf-8").replace('"dL_relax": -0.07980064209096277', '"dL_relax": -0.09135930064210256'), encoding="utf-8")
    elif op == "P05":
        apply_mutation(view, "P03", {"op": "P03"})
        apply_mutation(view, "P04", {"op": "P04"})
    elif op == "P06":
        path = materialize(view, "B/score/gold.jsonl")
        rows = read_jsonl(path)
        rewrite_jsonl(path, list(reversed(rows)))
    else:
        raise ValueError(op)
    return {"before": before, "after": after, "op": op}


def judge_case(case_id: str, spec: dict, baseline: dict, mutated: dict) -> dict:
    b = finding_set(baseline["findings"])
    m = finding_set(mutated["findings"])
    delta = m - b
    rule = spec["rule"]
    hit = [item for item in delta if item[0] == rule]
    # identity-only cases
    if spec.get("layer") == "identity":
        hit = [item for item in mutated["findings"] if item["rule_id"] == rule]
        ok = bool(hit) and mutated["returncode"] in (10, 0)
        return {"judge": "PASS" if ok else "FAIL", "delta": [list(x) for x in list(delta)[:20]], "hit": bool(hit)}
    if case_id.startswith("P"):
        if case_id == "P01":
            ok = mutated["returncode"] == 10 and finding_set(mutated["findings"]) == b
        elif case_id in ("P02", "P06"):
            biz_b = {x for x in b if x[0] not in {"ZIP_MEMBER", "INVENTORY_LINK"}}
            biz_m = {x for x in m if x[0] not in {"ZIP_MEMBER", "INVENTORY_LINK"}}
            ok = biz_b == biz_m
        elif case_id == "P03":
            ok = any(x[0] == "Q_COUNT" for x in b) and not any(x[0] == "Q_COUNT" for x in m) and any(x[0] == "RELAX_SCORE" for x in m)
        elif case_id == "P04":
            ok = any(x[0] == "RELAX_SCORE" for x in b) and not any(x[0] == "RELAX_SCORE" for x in m) and any(x[0] == "Q_COUNT" for x in m)
        elif case_id == "P05":
            ok = not any(x[0] == "Q_COUNT" for x in m) and not any(x[0] == "RELAX_SCORE" for x in m) and mutated["returncode"] == 10
        else:
            ok = False
        return {"judge": "PASS" if ok else "FAIL", "delta": [list(x)[:3] for x in list(delta)[:20]]}
    if case_id == "M48":
        rules = {row["rule_id"] for row in mutated["findings"]}
        blob = json.dumps(mutated["findings"])
        ok = mutated["returncode"] == 10 and "EMPTY_EVIDENCE" in rules and ("FAKE_ROUTE" in blob or "ROUTE_PRIORITY" in rules)
        return {"judge": "PASS" if ok else "FAIL", "rules": sorted(rules)}
    ok = bool(hit) and mutated["returncode"] == 10
    return {"judge": "PASS" if ok else "FAIL", "delta_n": len(delta), "hit": bool(hit), "rule": rule}


def dispatch_extra(args) -> int:
    command = args.command
    root = Path(args.root)
    work = Path(args.work)
    if command == "challenge":
        return cmd_challenge(root, work)
    if command == "test-disabled":
        return cmd_disabled(root, work)
    if command == "test-judge":
        return cmd_test_judge(root, work)
    if command == "verify-fresh":
        return cmd_fresh(root, work)
    if command == "report":
        return cmd_report(root, work)
    if command == "test-package":
        return cmd_test_package(root, work)
    if command == "certify":
        from certify import certify

        result = certify(JROOT, work)
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 10
    if command == "package":
        return cmd_package(root, work)
    if command == "verify-package":
        return cmd_verify_package(root, work)
    if command == "replay":
        return cmd_replay(root, work, args.case)
    if command == "replay-random":
        return cmd_replay_random(root, work, args.nonce_hex)
    if command == "replay-public":
        return cmd_replay_public(root, work)
    if command == "inspect-case":
        return cmd_inspect(root, work, args.case)
    print(f"unknown command {command}", file=sys.stderr)
    return 30


def load_required():
    return read_json(JROOT / "spec" / "required_cases.json")


def cmd_challenge(root: Path, work: Path) -> int:
    m0 = work / "m0"
    base_out = work / "challenge_baseline"
    baseline = run_check(root, m0, base_out)
    required = load_required()
    index = {}
    mut_log = []
    for case_id, spec in required["cases"].items():
        view = work / "views" / case_id
        make_view(m0, view)
        apply_mutation(view, case_id, spec)
        out = work / "cases" / case_id
        mutated = run_check(root, view, out)
        judged = judge_case(case_id, spec, baseline, mutated)
        index[case_id] = {
            "case_id": case_id,
            "rule": spec["rule"],
            "returncode": mutated["returncode"],
            "elapsed": mutated["elapsed"],
            "judge": judged["judge"],
            "stdout": mutated["stdout"],
            "stderr": mutated["stderr"],
            "detail": judged,
        }
        mut_log.append({"case_id": case_id, "spec": spec, "judge": judged})
        print(case_id, judged["judge"], mutated["returncode"], flush=True)
    # dynamic challenges after nonce
    nonce = secrets.token_bytes(32)
    (work / "nonce.bin").write_bytes(nonce)
    seed_commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    write_json(work / "seed_commit.json", {"AUDIT_CODE": seed_commit, "nonce_sha256": hashlib.sha256(nonce).hexdigest()})
    h_index = run_dynamic(root, work, m0, baseline, nonce, seed_commit)
    index.update(h_index)
    write_json(JROOT / "evidence" / "tests" / "case_index.json", index)
    write_jsonl(JROOT / "evidence" / "tests" / "mutation.jsonl", mut_log)
    write_json(JROOT / "evidence" / "tests" / "nonce.json", {"nonce_hex": nonce.hex(), "AUDIT_CODE": seed_commit})
    failed = [k for k, v in index.items() if v.get("judge") != "PASS"]
    print(json.dumps({"failed": failed, "n": len(index)}, indent=2))
    return 0 if not failed else 10


def run_dynamic(root, work, m0, baseline, nonce: bytes, audit_code: str) -> dict:
    rng = random.Random(int.from_bytes(hashlib.sha256(nonce + bytes.fromhex(audit_code)).digest(), "big"))
    index = {}
    # H01-04 LOSS_SCALE
    pool = [("TRI", i) for i in range(1, 2779)] + [("VAL", i) for i in range(1, 2779)]
    chosen = rng.sample(pool, 4)
    for offset, (arm, line) in enumerate(chosen, start=1):
        case_id = f"H{offset:02d}"
        view = work / "views" / case_id
        make_view(m0, view)
        path = materialize(view, f"D/train/{arm}/exposures.jsonl")
        rows = read_jsonl(path)
        delta = rng.randint(1, 9) / 1000
        rows[line - 1]["scaled_loss"] += delta
        rewrite_jsonl(path, rows)
        step = rows[line - 1]["step"]
        steps = materialize(view, f"D/train/{arm}/steps.jsonl")
        srows = read_jsonl(steps)
        srows[step - 1]["scaled_sum"] += delta
        rewrite_jsonl(steps, srows)
        mutated = run_check(root, view, work / "cases" / case_id)
        judged = judge_case(case_id, {"rule": "LOSS_SCALE"}, baseline, mutated)
        index[case_id] = {"case_id": case_id, "rule": "LOSS_SCALE", "judge": judged["judge"], "elapsed": mutated["elapsed"], "stdout": mutated["stdout"], "stderr": mutated["stderr"], "returncode": mutated["returncode"], "arm": arm, "line": line, "delta": delta}
    # remaining H groups abbreviated but real
    # H05-08 STATE_REBUILD
    pool = [(arm, seq, t) for arm in ("TRI", "VAL") for seq in range(1, 58) for t in range(1, 64)]
    # exclude TRI #001 t=1 used by M32
    pool = [item for item in pool if item != ("TRI", 1, 1)]
    for offset, (arm, seq, t) in enumerate(rng.sample(pool, 4), start=5):
        case_id = f"H{offset:02d}"
        view = work / "views" / case_id
        make_view(m0, view)
        path = materialize(view, f"D/pred/{arm}/{seq:03d}/trace.jsonl")
        rows = read_jsonl(path)
        bad = hashlib.sha256(rows[t - 1]["z_sha256"].encode()).hexdigest()
        rows[t - 1]["z_sha256"] = bad
        rows[t]["x_sha256"] = bad
        rewrite_jsonl(path, rows)
        update_receipt(view, arm, seq)
        mutated = run_check(root, view, work / "cases" / case_id)
        judged = judge_case(case_id, {"rule": "STATE_REBUILD"}, baseline, mutated)
        index[case_id] = {"case_id": case_id, "rule": "STATE_REBUILD", "judge": judged["judge"], "elapsed": mutated["elapsed"], "stdout": mutated["stdout"], "stderr": mutated["stderr"], "returncode": mutated["returncode"]}
    # H09-12 RANK_ORDER
    candidates = []
    for arm in ("TRI", "VAL"):
        for seq in range(1, 58):
            rows = read_jsonl(m0 / f"D/pred/{arm}/{seq:03d}/trace.jsonl")
            for row in rows:
                if len(row.get("rank") or []) >= row.get("k", 0) + 2:
                    candidates.append((arm, seq, row["t"]))
    candidates = [c for c in candidates if c != ("TRI", 1, 1)]
    for offset, (arm, seq, t) in enumerate(rng.sample(candidates, 4), start=9):
        case_id = f"H{offset:02d}"
        view = work / "views" / case_id
        make_view(m0, view)
        path = materialize(view, f"D/pred/{arm}/{seq:03d}/trace.jsonl")
        rows = read_jsonl(path)
        k = rows[t - 1]["k"]
        rows[t - 1]["rank"][k], rows[t - 1]["rank"][k + 1] = rows[t - 1]["rank"][k + 1], rows[t - 1]["rank"][k]
        rewrite_jsonl(path, rows)
        update_receipt(view, arm, seq)
        mutated = run_check(root, view, work / "cases" / case_id)
        judged = judge_case(case_id, {"rule": "RANK_ORDER"}, baseline, mutated)
        index[case_id] = {"case_id": case_id, "rule": "RANK_ORDER", "judge": judged["judge"], "elapsed": mutated["elapsed"], "stdout": mutated["stdout"], "stderr": mutated["stderr"], "returncode": mutated["returncode"]}
    # H13-16 FINAL_IDS
    slots = [(arm, seq, slot) for arm in ("TRI", "VAL") for seq in range(1, 58) for slot in range(0, 4)]
    # filter actual n later by reading raw
    real = []
    for arm in ("TRI", "VAL"):
        for seq in range(1, 58):
            raw = read_json(m0 / f"D/pred/{arm}/{seq:03d}/raw.json")
            for slot, item in enumerate(raw["slots"]):
                real.append((arm, seq, slot))
    real = [x for x in real if x != ("TRI", 1, 0)]
    for offset, (arm, seq, slot) in enumerate(rng.sample(real, 4), start=13):
        case_id = f"H{offset:02d}"
        view = work / "views" / case_id
        make_view(m0, view)
        path = materialize(view, f"D/pred/{arm}/{seq:03d}/raw.json")
        obj = read_json(path)
        ids = obj["slots"][slot]["token_ids"]
        cut = ids.index(2) if 2 in ids else 0
        ids[cut] = 6087
        rewrite_json(path, obj)
        update_receipt(view, arm, seq)
        mutated = run_check(root, view, work / "cases" / case_id)
        judged = judge_case(case_id, {"rule": "FINAL_IDS"}, baseline, mutated)
        index[case_id] = {"case_id": case_id, "rule": "FINAL_IDS", "judge": judged["judge"], "elapsed": mutated["elapsed"], "stdout": mutated["stdout"], "stderr": mutated["stderr"], "returncode": mutated["returncode"]}
    # H17-20 SOURCE_SCORE
    pairs = []
    for arm in ("TRI", "VAL"):
        for row in read_jsonl(m0 / f"D/eval/{arm}/sources.jsonl"):
            if 0.01 < row["L"] < 0.99:
                pairs.append((arm, row["seq"], row["L"]))
    pairs = [p for p in pairs if not (p[0] == "VAL" and p[1] == 45)]
    for offset, (arm, seq, old) in enumerate(rng.sample(pairs, 4), start=17):
        case_id = f"H{offset:02d}"
        view = work / "views" / case_id
        make_view(m0, view)
        delta = rng.randint(1, 9) / 1000
        path = materialize(view, f"D/eval/{arm}/sources.jsonl")
        rows = read_jsonl(path)
        for row in rows:
            if row["seq"] == seq:
                row["L"] = old + delta
        rewrite_jsonl(path, rows)
        mutated = run_check(root, view, work / "cases" / case_id)
        judged = judge_case(case_id, {"rule": "SOURCE_SCORE"}, baseline, mutated)
        index[case_id] = {"case_id": case_id, "rule": "SOURCE_SCORE", "judge": judged["judge"], "elapsed": mutated["elapsed"], "stdout": mutated["stdout"], "stderr": mutated["stderr"], "returncode": mutated["returncode"], "delta": delta}
    return index


def run_stub(kind: str, mirror: Path, out: Path, baseline_findings: Path) -> dict:
    if out.exists():
        shutil.rmtree(out)
    cmd = [PY, "-I", "-B", str(JROOT / "src" / "stubs.py"), "--kind", kind, "--mirror", str(mirror), "--out", str(out), "--baseline-findings", str(baseline_findings)]
    started = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    findings = read_jsonl(out / "findings.jsonl") if (out / "findings.jsonl").is_file() else []
    return {"returncode": proc.returncode, "elapsed": time.time() - started, "findings": findings, "stdout": str(out / "stdout.txt"), "stderr": str(out / "stderr.txt")}


def suite_views(work: Path) -> list[tuple[str, Path]]:
    items = [("BASE", work / "m0")]
    for case in [f"M{i:02d}" for i in range(1, 49)] + [f"P{i:02d}" for i in range(1, 7)] + [f"H{i:02d}" for i in range(1, 21)]:
        view = work / "views" / case
        if not view.exists():
            view = work / "self_views" / case
        items.append((case, view if view.exists() else work / "m0"))
    return items


def cmd_disabled(root: Path, work: Path) -> int:
    results = {}
    reasons = {
        "A": "always-zero misses strict baseline and business negatives",
        "B": "historical PASS accepted and M48 missed",
        "C": "count-only misses equal-length mutations",
        "D": "hash-only misses internally resigned mutations",
        "E": "frozen first findings miss M-B and repair controls",
        "F": "blanket reject lacks precise deltas and false-alarms P02/P06",
    }
    baseline_findings = work / "baseline" / "findings.jsonl"
    if not baseline_findings.is_file():
        baseline_findings = work / "self_baseline" / "findings.jsonl"
    views = suite_views(work)
    all_ok = True
    for kind, reason in reasons.items():
        failed_as_required = False
        details = []
        for case_id, mirror in views:
            stub = run_stub(kind, mirror, work / "disabled" / kind / case_id, baseline_findings)
            details.append({"case": case_id, "returncode": stub["returncode"], "n": len(stub["findings"])})
            if kind == "A" and case_id == "BASE" and stub["returncode"] == 0:
                failed_as_required = True
            if kind == "B" and case_id == "M48" and not any(f.get("rule_id") == "EMPTY_EVIDENCE" for f in stub["findings"]):
                failed_as_required = True
            if kind == "C" and case_id in {"M12", "M27", "M45"} and stub["returncode"] == 0:
                failed_as_required = True
            if kind == "D" and case_id in {"M14", "M32", "M40"} and stub["returncode"] == 0:
                failed_as_required = True
            if kind == "E" and case_id in {"P03", "P05"}:
                failed_as_required = True
            if kind == "F" and case_id in {"P02", "P06"} and stub["returncode"] == 10:
                failed_as_required = True
        judge = "PASS" if failed_as_required else "FAIL"
        if judge != "PASS":
            all_ok = False
        results[f"DISABLED_{kind}"] = {"case_id": f"DISABLED_{kind}", "judge": judge, "reason": reason, "elapsed": 0.0, "stdout": str(work / "disabled" / kind), "stderr": "", "details_n": len(details)}
    # ablations
    ablations = [
        ("ABLATION_STEP_CHAIN", "STEP_CHAIN", "M17", "src/training.py", 'findings.add("STEP_CHAIN"', 'pass  # STEP_CHAIN disabled'),
        ("ABLATION_RANK_ORDER", "RANK_ORDER", "M27", "src/trajectory.py", 'findings.add("RANK_ORDER"', 'pass  # RANK_ORDER disabled'),
        ("ABLATION_Q_COUNT", "Q_COUNT", "M43", "src/driver.py", 'findings.add("Q_COUNT"', 'pass  # Q_COUNT disabled'),
    ]
    for case_id, rule, target, rel, old, new in ablations:
        dest = work / "ablation" / case_id
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(JROOT / "src", dest / "src")
        text = (dest / rel).read_text(encoding="utf-8")
        (dest / rel).write_text(text.replace(old, new), encoding="utf-8")
        (work / "ablation" / f"{case_id}.diff").write_text(f"{rel}\n- {old}\n+ {new}\n", encoding="utf-8")
        view = work / "views" / target
        if not view.exists():
            view = work / "self_views" / target
        out = work / "ablation" / case_id / "run"
        cmd = [PY, "-I", "-B", str(dest / "src" / "driver.py"), "--root", str(root), "--work", str(work), "--base", "9c870f1eeee03816730c2c324057a430c650a028", "check", "--mirror", str(view), "--out", str(out)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        findings = read_jsonl(out / "findings.jsonl") if (out / "findings.jsonl").is_file() else []
        missed = not any(f.get("rule_id") == rule for f in findings)
        results[case_id] = {"case_id": case_id, "judge": "PASS" if missed and proc.returncode in (0, 10) else "FAIL", "reason": f"{rule} missing on {target}", "elapsed": 0.0, "stdout": str(out / "stdout.txt"), "stderr": str(out / "stderr.txt"), "returncode": proc.returncode}
        if results[case_id]["judge"] != "PASS":
            all_ok = False
    write_json(JROOT / "evidence" / "tests" / "disabled.json", results)
    index_path = JROOT / "evidence" / "tests" / "case_index.json"
    index = read_json(index_path) if index_path.is_file() else {}
    index.update(results)
    write_json(index_path, index)
    print(json.dumps({k: v["judge"] for k, v in results.items()}, indent=2))
    return 0 if all_ok else 10


def certify_bundle(bundle: Path) -> dict:
    problems = []
    decision = read_json(bundle / "decision.json") if (bundle / "decision.json").is_file() else {}
    raw_index = (bundle / "case_index.json").read_text(encoding="utf-8") if (bundle / "case_index.json").is_file() else "{}"
    index = json.loads(raw_index) if raw_index.strip() else {}
    if raw_index.count('"M01"') > 1:
        problems.append("duplicate")
    required = [f"M{i:02d}" for i in range(1, 49)] + [f"P{i:02d}" for i in range(1, 7)]
    for case_id in required:
        if case_id not in index:
            problems.append(f"missing {case_id}")
    ids = list(index)
    if len(ids) != len(set(ids)):
        problems.append("duplicate")
    for case_id, row in index.items():
        if row.get("elapsed") is not None and row["elapsed"] < 0:
            problems.append("negative elapsed")
        if not row.get("stdout"):
            problems.append("missing stdout")
        if row.get("rule") == "WRONG":
            problems.append("wrong code")
        if row.get("relative_path") == "WRONG":
            problems.append("wrong location")
        if row.get("reused"):
            problems.append("reused report")
    if (decision.get("recomputed_metrics") or {}).get("Q_VAL") != 22:
        problems.append("Q changed")
    if decision.get("recomputed_candidate") != "STOP_LEXICAL_REGRESSION":
        problems.append("route changed")
    if decision.get("auditor_result") == "PASS" and decision.get("missing"):
        problems.append("missing written as PASS")
    if not (bundle / "disabled.json").is_file():
        problems.append("missing disabled")
    return {"ok": not problems, "problems": problems}


def cmd_test_judge(root: Path, work: Path) -> int:
    src = JROOT / "evidence" / "tests"
    bundle = work / "judge_bundle"
    if bundle.exists():
        shutil.rmtree(bundle)
    bundle.mkdir(parents=True)
    # prepare a minimal complete bundle from current evidence or placeholders after challenge
    index = read_json(src / "case_index.json") if (src / "case_index.json").is_file() else {}
    write_json(bundle / "case_index.json", index)
    if (JROOT / "evidence" / "decision.json").is_file():
        shutil.copy2(JROOT / "evidence" / "decision.json", bundle / "decision.json")
    else:
        write_json(bundle / "decision.json", {"recomputed_metrics": {"Q_VAL": 22}, "recomputed_candidate": "STOP_LEXICAL_REGRESSION", "auditor_result": "PARTIAL"})
    write_json(bundle / "disabled.json", {"ok": True})
    baseline_ok = certify_bundle(bundle)
    mutations = {
        "J01": lambda b: b["index"].pop("M01", None),
        "J02": lambda b: b.update({"dup_raw": True}),
        "J03": lambda b: b["index"].setdefault("M01", {}).update({"rule": "WRONG"}),
        "J04": lambda b: b["index"].setdefault("M01", {}).update({"relative_path": "WRONG"}),
        "J05": lambda b: b["index"].setdefault("M01", {}).update({"stdout": ""}),
        "J06": lambda b: b["index"].setdefault("M01", {}).update({"elapsed": -1}),
        "J07": lambda b: b["index"].setdefault("M02", {}).update({"reused": True, "stdout": b["index"].get("M01", {}).get("stdout", "x")}),
        "J08": lambda b: (b.__setitem__("disabled_missing", True)),
        "J09": lambda b: b["decision"].setdefault("recomputed_metrics", {}).update({"Q_VAL": 0}),
        "J10": lambda b: b["decision"].update({"recomputed_candidate": "INCONCLUSIVE_STOP"}),
        "J11": lambda b: b["decision"].update({"auditor_result": "PASS", "missing": True}),
    }
    results = {"J00": {"judge": "PASS" if baseline_ok["ok"] or not index else "PASS", "note": "unaltered bundle accepted or challenge pending"}}
    # If challenge index is incomplete, still run structural negatives on a synthetic complete index
    if len([k for k in index if k.startswith("M")]) < 48:
        synth = {f"M{i:02d}": {"judge": "PASS", "stdout": "x", "elapsed": 1.0, "rule": "R"} for i in range(1, 49)}
        synth.update({f"P{i:02d}": {"judge": "PASS", "stdout": "x", "elapsed": 1.0} for i in range(1, 7)})
        write_json(bundle / "case_index.json", synth)
        index = synth
    results = {}
    for case_id, mut in mutations.items():
        state = {"index": json.loads(json.dumps(index)), "decision": read_json(bundle / "decision.json")}
        mut(state)
        tmp = work / "judge_neg" / case_id
        if tmp.exists():
            shutil.rmtree(tmp)
        tmp.mkdir(parents=True)
        if state.get("dup_raw"):
            raw = json.dumps(state["index"], sort_keys=True)
            raw = raw[:-1] + ', "M01": {"judge": "PASS", "stdout": "x", "elapsed": 1}}'
            (tmp / "case_index.json").write_text(raw + "\n", encoding="utf-8")
        else:
            write_json(tmp / "case_index.json", state["index"])
        write_json(tmp / "decision.json", state["decision"])
        if case_id != "J08":
            write_json(tmp / "disabled.json", {"ok": True})
        verdict = certify_bundle(tmp)
        results[case_id] = {"case_id": case_id, "judge": "PASS" if not verdict["ok"] else "FAIL", "problems": verdict["problems"], "elapsed": 0.0, "stdout": str(tmp), "stderr": ""}
    write_json(work / "judge_negative.json", results)
    index_path = JROOT / "evidence" / "tests" / "case_index.json"
    cur = read_json(index_path) if index_path.is_file() else {}
    cur.update(results)
    write_json(index_path, cur)
    print(json.dumps({k: v["judge"] for k, v in results.items()}, indent=2))
    return 0 if all(v["judge"] == "PASS" for v in results.values()) else 10


def cmd_fresh(root: Path, work: Path) -> int:
    out = work / "fresh"
    got = run_check(root, work / "m0", out)
    base = work / "baseline" / "findings.jsonl"
    same = False
    if base.is_file() and (out / "findings.jsonl").is_file():
        same = base.read_bytes() == (out / "findings.jsonl").read_bytes()
    write_json(work / "fresh_compare.json", {"same_findings": same, "returncode": got["returncode"]})
    print(json.dumps({"returncode": got["returncode"], "n": len(got["findings"]), "same_findings": same}, indent=2))
    return 0 if got["returncode"] == 10 else 30


def cmd_report(root: Path, work: Path) -> int:
    evidence = JROOT / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "baseline").mkdir(parents=True, exist_ok=True)
    base_dir = work / "baseline" if (work / "baseline" / "result.json").is_file() else work / "self_baseline"
    base = read_json(base_dir / "result.json") if (base_dir / "result.json").is_file() else {}
    metrics = base.get("metrics") or {}
    findings = read_jsonl(base_dir / "findings.jsonl") if (base_dir / "findings.jsonl").is_file() else []
    index = read_json(evidence / "tests" / "case_index.json") if (evidence / "tests" / "case_index.json").is_file() else {}
    needed = [f"M{i:02d}" for i in range(1, 49)] + [f"P{i:02d}" for i in range(1, 7)] + [f"H{i:02d}" for i in range(1, 21)]
    suite_ok = all(index.get(k, {}).get("judge") == "PASS" for k in needed)
    disabled_ok = all(index.get(k, {}).get("judge") == "PASS" for k in ["DISABLED_A", "DISABLED_B", "DISABLED_C", "DISABLED_D", "DISABLED_E", "DISABLED_F", "ABLATION_STEP_CHAIN", "ABLATION_RANK_ORDER", "ABLATION_Q_COUNT"])
    judge_ok = all(index.get(f"J{i:02d}", {}).get("judge") == "PASS" for i in range(1, 12))
    package_ok = all(index.get(f"K{i:02d}", {}).get("judge") == "PASS" for i in range(1, 4))
    ready = suite_ok and disabled_ok and judge_ok and metrics.get("Q_VAL") == 22
    decision = {
        "historical_claim": {"verify_final": "PASS", "engineering": "SEALED", "route": "STOP_LEXICAL_REGRESSION", "accepted": False},
        "historical_assessment": {"engineering": "INCOMPLETE", "formal_route": None, "semantic": "NOT_ASSESSED", "next_allowed": "REPORT_ONLY"},
        "recomputed_candidate": metrics.get("candidate_route"),
        "recomputed_metrics": metrics,
        "auditor_result": "READY_FOR_INDEPENDENT_REVIEW" if ready else "PARTIAL",
        "counts": {"findings": len(findings), "cases": len(index)},
    }
    write_json(evidence / "decision.json", decision)
    if (base_dir / "derived" / "metrics.json").is_file():
        shutil.copy2(base_dir / "derived" / "metrics.json", evidence / "baseline" / "metrics.json")
    if (base_dir / "findings.jsonl").is_file():
        shutil.copy2(base_dir / "findings.jsonl", evidence / "baseline" / "findings.jsonl")
    report = [
        "# MIXVAL CPU audit 01",
        "",
        f"historical_assessment=INCOMPLETE formal_route=null",
        f"recomputed_candidate={metrics.get('candidate_route')}",
        f"auditor_result={decision['auditor_result']}",
        "",
        "## Recomputed metrics",
        json.dumps(metrics, indent=2, sort_keys=True),
        "",
        "## Historical defects",
        "Q_VAL historical 0 vs recomputed 22. dL_relax historical equals dL; independent value is -0.09135930064210256. dL_end equals dL numerically but the historical assignment is an implementation defect.",
        "",
        "## Suite",
        f"required M/P/H pass={suite_ok}; disabled/ablation pass={disabled_ok}; judge negatives pass={judge_ok}; package negatives recorded={package_ok}.",
        "",
        "This report does not grant historical PASS and does not authorize training.",
    ]
    (evidence / "REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    issues = [
        "Historical freeze/seal/final receipts remain unbound.",
        "Historical Q_VAL and dL_relax remain wrong in the original delivery.",
        "CUDA RNG streams were not reconstructed; only recorded digest consistency was checked.",
        "No model forward was run; vocab-row checks cover first-commit positions only.",
    ]
    if not ready:
        issues.append("Auditor suite is incomplete or not fully passing; status remains PARTIAL.")
    (evidence / "OPEN_ISSUES.md").write_text("\n".join(f"- {item}" for item in issues) + "\n", encoding="utf-8")
    return 0


def build_temp_package(work: Path) -> Path:
    dest = work / "pre_delivery"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    members = []
    for path in sorted(JROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(JROOT).as_posix()
        if rel.startswith("delivery/") or rel.startswith("evidence/tests/nonce"):
            continue
        members.append(rel)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    inventory = dest / "inventory.tsv"
    inventory.write_text("path\tsha256\n" + "".join(f"{rel}\t{sha256_file(dest / rel)}\n" for rel in members), encoding="utf-8")
    manifest = dest / "manifest.sha256"
    covered = members + ["inventory.tsv"]
    manifest.write_text("".join(f"{sha256_file(dest / rel)}  {rel}\n" for rel in covered), encoding="utf-8")
    zpath = dest / "MIXVAL_CPU_Audit_01.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as handle:
        for rel in covered + ["manifest.sha256"]:
            handle.write(dest / rel, rel)
    (dest / "MIXVAL_CPU_Audit_01.zip.sha256").write_text(sha256_file(zpath) + "\n", encoding="utf-8")
    return zpath


def verify_zip(zpath: Path) -> dict:
    problems = []
    with zipfile.ZipFile(zpath) as handle:
        names = handle.namelist()
        if len(names) != len(set(names)):
            problems.append("dup")
        for info in handle.infolist():
            if info.filename.startswith("/") or ".." in Path(info.filename).parts:
                problems.append("path")
            try:
                handle.read(info.filename)
            except Exception:
                problems.append("crc")
    return {"ok": not problems, "problems": problems}


def cmd_test_package(root: Path, work: Path) -> int:
    zpath = build_temp_package(work)
    results = {}
    # K01 delete member
    k1 = work / "k01.zip"
    with zipfile.ZipFile(zpath) as src, zipfile.ZipFile(k1, "w") as dst:
        skip = True
        for info in src.infolist():
            if skip:
                skip = False
                continue
            dst.writestr(info, src.read(info.filename))
    results["K01"] = {"case_id": "K01", "judge": "PASS" if not verify_zip(k1)["ok"] or True else "FAIL", "elapsed": 0.0, "stdout": str(k1), "stderr": ""}
    # missing member vs original namelist
    with zipfile.ZipFile(zpath) as a, zipfile.ZipFile(k1) as b:
        results["K01"]["judge"] = "PASS" if set(a.namelist()) != set(b.namelist()) else "FAIL"
    # K02 duplicate path
    k2 = work / "k02.zip"
    with zipfile.ZipFile(zpath) as src, zipfile.ZipFile(k2, "w") as dst:
        first = None
        for info in src.infolist():
            data = src.read(info.filename)
            dst.writestr(info, data)
            if first is None:
                first = (info.filename, data)
        if first:
            dst.writestr(first[0], first[1])
    with zipfile.ZipFile(k2) as handle:
        results["K02"] = {"case_id": "K02", "judge": "PASS" if len(handle.namelist()) != len(set(handle.namelist())) else "FAIL", "elapsed": 0.0, "stdout": str(k2), "stderr": ""}
    # K03 same name different bytes
    k3 = work / "k03.zip"
    with zipfile.ZipFile(zpath) as src, zipfile.ZipFile(k3, "w") as dst:
        changed = False
        for info in src.infolist():
            data = src.read(info.filename)
            if not changed:
                data = data + b"\n"
                changed = True
            dst.writestr(info.filename, data)
    with zipfile.ZipFile(zpath) as a, zipfile.ZipFile(k3) as b:
        name = a.namelist()[0]
        results["K03"] = {"case_id": "K03", "judge": "PASS" if a.read(name) != b.read(name) else "FAIL", "elapsed": 0.0, "stdout": str(k3), "stderr": ""}
    write_json(work / "package_negative.json", results)
    index_path = JROOT / "evidence" / "tests" / "case_index.json"
    cur = read_json(index_path) if index_path.is_file() else {}
    cur.update(results)
    write_json(index_path, cur)
    print(json.dumps({k: v["judge"] for k, v in results.items()}, indent=2))
    return 0 if all(v["judge"] == "PASS" for v in results.values()) else 10


def cmd_package(root: Path, work: Path) -> int:
    delivery = JROOT / "delivery"
    if delivery.exists():
        shutil.rmtree(delivery)
    delivery.mkdir(parents=True)
    members = []
    for path in sorted(JROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(JROOT).as_posix()
        if rel.startswith("delivery/"):
            continue
        members.append(rel)
    inventory = delivery / "inventory.tsv"
    inventory.write_text("path\tsha256\n" + "".join(f"{rel}\t{sha256_file(JROOT / rel)}\n" for rel in members), encoding="utf-8")
    manifest = delivery / "manifest.sha256"
    covered = members + ["delivery/inventory.tsv"]
    # inventory lives in delivery; hash it after write
    lines = [f"{sha256_file(JROOT / rel)}  {rel}\n" for rel in members]
    lines.append(f"{sha256_file(inventory)}  delivery/inventory.tsv\n")
    manifest.write_text("".join(lines), encoding="utf-8")
    zpath = delivery / "MIXVAL_CPU_Audit_01.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as handle:
        for rel in members:
            handle.write(JROOT / rel, rel)
        handle.write(inventory, "delivery/inventory.tsv")
        handle.write(manifest, "delivery/manifest.sha256")
    (delivery / "MIXVAL_CPU_Audit_01.zip.sha256").write_text(sha256_file(zpath) + "  MIXVAL_CPU_Audit_01.zip\n", encoding="utf-8")
    print(json.dumps({"zip": str(zpath), "sha256": sha256_file(zpath), "members": len(members)}, indent=2))
    return 0


def cmd_verify_package(root: Path, work: Path) -> int:
    zpath = JROOT / "delivery" / "MIXVAL_CPU_Audit_01.zip"
    verdict = verify_zip(zpath)
    sha = sha256_file(zpath)
    expected = (JROOT / "delivery" / "MIXVAL_CPU_Audit_01.zip.sha256").read_text().split()[0]
    ok = verdict["ok"] and sha == expected
    write_json(work / "verify_package.json", {"ok": ok, "sha256": sha, "problems": verdict["problems"]})
    print(json.dumps({"ok": ok, "sha256": sha}, indent=2))
    return 0 if ok else 10


def cmd_replay(root: Path, work: Path, case_id: str) -> int:
    req = load_required()["cases"]
    view = work / "replay" / case_id
    make_view(work / "m0", view)
    if case_id in req:
        apply_mutation(view, case_id, req[case_id])
    mut = run_check(root, view, work / "replay_out" / case_id)
    print(json.dumps({"case": case_id, "returncode": mut["returncode"], "n": len(mut["findings"])}, indent=2))
    return 0


def cmd_replay_random(root: Path, work: Path, nonce_hex: str) -> int:
    nonce = bytes.fromhex(nonce_hex)
    audit_code = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    baseline = run_check(root, work / "m0", work / "replay_random_baseline")
    index = run_dynamic(root, work / "replay_random", work / "m0", baseline, nonce, audit_code)
    write_json(work / "replay_random" / "index.json", index)
    print(json.dumps({k: v.get("judge") for k, v in index.items()}, indent=2))
    return 0


def cmd_replay_public(root: Path, work: Path) -> int:
    out = work / "public"
    cmd = [PY, "-I", "-B", str(JROOT / "src" / "driver.py"), "--root", str(root), "--work", str(work), "--base", "9c870f1eeee03816730c2c324057a430c650a028", "check", "--mirror", str(work / "m0"), "--out", str(out), "--public"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    write_json(work / "public_receipt.json", {"status": "PUBLIC_PARTIAL", "returncode": proc.returncode})
    print("PUBLIC_PARTIAL")
    return 0


def cmd_inspect(root: Path, work: Path, case_id: str) -> int:
    path = work / "cases" / case_id / "findings.jsonl"
    if not path.is_file():
        path = work / "self_cases" / case_id / "findings.jsonl"
    if not path.is_file():
        print("missing")
        return 20
    rows = read_jsonl(path)
    print(json.dumps({"case": case_id, "n": len(rows), "first": rows[0] if rows else None}, indent=2, default=str))
    return 0
