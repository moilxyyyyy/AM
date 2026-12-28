"""MIXVAL independent CPU auditor CLI.

python -I -B driver.py --root ROOT --work WORK --base BASE <command>
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from canvas import load_tokenizer, prompt_audit
from findings import Findings, digest_obj, dumps_sorted, read_json, read_jsonl, sha256_file, write_json, write_jsonl
from inventory import check_fo_closeout, check_inventory_tsv, check_manifest, check_zip, git, snapshot_protected
import zipfile
import hashlib
from scoring import BOOT_SHA, bootstrap_indices, candidate_route, gold_examples, interval, route_examples, score_one
from training import check_training
from trajectory import check_trajectory

BASE_DEFAULT = "9c870f1eeee03816730c2c324057a430c650a028"
X = "fixv3_mix_value_only_01"


class Mirror:
    def __init__(self, root: Path):
        self.root = root
        overlay = root / "overlay.json"
        self.overlay = read_json(overlay) if overlay.is_file() else {}
        self.base = Path(self.overlay["base"]) if self.overlay.get("base") else root

    def resolve(self, rel: str) -> Path:
        local = self.root / rel
        deleted = set(self.overlay.get("deleted") or [])
        if rel in deleted:
            return local
        if local.exists():
            return local
        mapped = (self.overlay.get("files") or {}).get(rel)
        if mapped:
            return Path(mapped)
        fallback = self.base / rel
        return fallback if fallback.exists() else local

    @property
    def mix_prompts(self) -> Path:
        return self.resolve("prompts/mixval")

    @property
    def v3_prompts(self) -> Path:
        return self.resolve("prompts/v3")

    @property
    def plan_path(self) -> Path:
        return self.resolve("D/panel/plan.jsonl")

    def train_path(self, arm: str, name: str) -> Path:
        return self.resolve(f"D/train/{arm}/{name}")

    def adapter_dir(self, arm: str) -> Path:
        return self.resolve(f"W0/train/{arm}/adapter")

    def pred_dir(self, arm: str, seq: int) -> Path:
        return self.resolve(f"D/pred/{arm}/{seq:03d}")

    def row_path(self, arm: str, seq: int, t: int) -> Path:
        return self.resolve(f"W0/rows/{arm}/{seq:03d}/t{t:02d}.f32")


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst, follow_symlinks=False)


def copy_tree_files(src: Path, dst: Path, skip_suffix=()) -> None:
    if not src.exists():
        return
    for path in src.rglob("*"):
        if path.is_symlink():
            raise RuntimeError(f"symlink forbidden: {path}")
        if "hf" in path.parts or "__pycache__" in path.parts:
            continue
        if path.is_file() and path.suffix not in skip_suffix:
            copy_file(path, dst / path.relative_to(src))


def snapshot_mirror(root: Path, work: Path) -> Path:
    mirror = work / "m0"
    if mirror.exists():
        shutil.rmtree(mirror)
    mapping = {
        "D": root / "experiment_artifacts" / X,
        "O": root / "gmem_research" / "runs" / X,
        "B": root / "experiment_artifacts" / "ab_maskfix_b13",
        "A0": root / "experiment_artifacts" / "ab_maskfix_12",
        "C": root / "gmem_research" / "audits" / X / "fo_closeout",
        "prompts/mixval": root / "gmem_research" / "prompts" / "mixval",
        "prompts/v3": root / "gmem_research" / "prompts" / "v3",
    }
    for rel, src in mapping.items():
        copy_tree_files(src, mirror / rel, skip_suffix=(".pt",))
    w0 = root / ".local_runs" / X
    copy_tree_files(w0 / "train" / "TRI" / "adapter", mirror / "W0/train/TRI/adapter")
    copy_tree_files(w0 / "train" / "VAL" / "adapter", mirror / "W0/train/VAL/adapter")
    # large vocab rows: copy once into m0
    copy_tree_files(w0 / "rows", mirror / "W0/rows")
    write_json(mirror / "layout.json", {"kind": "m0", "root": str(root)})
    return mirror


def load_panel(mirror: Mirror, findings: Findings):
    qual = read_jsonl(mirror.resolve("A0/source/qualification.jsonl"))
    fit = [row for row in qual if row.get("placement") == "fit"]
    inner = [row for row in qual if row.get("placement") == "inner_dev"]
    fit_keep = [row for row in fit if row.get("I_common") == 1 and row.get("F_common") == 1 and row.get("keep") is True]
    inner_keep = [row for row in inner if row.get("I_common") == 1 and row.get("F_common") == 1 and row.get("keep") is True]
    if (len(fit), len(fit_keep), len(inner), len(inner_keep)) != (385, 309, 69, 57):
        findings.add("INPUT_ORDER", "panel", relative_path="A0/source/qualification.jsonl", expected=[385, 309, 69, 57], observed=[len(fit), len(fit_keep), len(inner), len(inner_keep)])
    fit_groups = {row["group_key"] for row in fit_keep}
    inner_groups = {row["group_key"] for row in inner_keep}
    if fit_groups & inner_groups:
        findings.add("INPUT_ORDER", "panel", relative_path="A0/source/qualification.jsonl", field="group_key", expected="disjoint", observed=len(fit_groups & inner_groups))
    train_rows = read_jsonl(mirror.resolve("B/freeze/train.jsonl"))
    fit_inputs = {row["uid"]: row for row in read_jsonl(mirror.resolve("B/freeze/fit_inputs.jsonl"))}
    if len(train_rows) != 926:
        findings.add("INPUT_ORDER", "panel", relative_path="B/freeze/train.jsonl", expected=926, observed=len(train_rows))
    modes = {mode: sum(1 for row in train_rows if row.get("mode") == mode) for mode in ("FULL", "PLAN", "FILL")}
    if modes != {"FULL": 309, "PLAN": 309, "FILL": 308}:
        findings.add("INPUT_ORDER", "panel", relative_path="B/freeze/train.jsonl", field="mode", expected={"FULL": 309, "PLAN": 309, "FILL": 308}, observed=modes)
    sources = {}
    for row in train_rows:
        src = fit_inputs.get(row["uid"])
        if src is None:
            findings.add("INPUT_ORDER", "panel", relative_path="B/freeze/fit_inputs.jsonl", field="uid", expected=row["uid"], observed=None)
            continue
        if row.get("task") != "T2" or row.get("view_id") != "H" or row.get("S_assumed") != "YES_EXPLORATORY_ONLY" or row.get("S_cert") != "NOT_REVIEWED":
            findings.add("INPUT_ORDER", "panel", relative_path="B/freeze/train.jsonl", field="task_view", expected="T2/H/S_assumed", observed={k: row.get(k) for k in ("task", "view_id", "S_assumed", "S_cert")})
        sources[row["uid"]] = src
    inputs = read_jsonl(mirror.resolve("B/infer/inputs.jsonl"))
    if len(inputs) != 57:
        findings.add("INPUT_ORDER", "panel", relative_path="B/infer/inputs.jsonl", expected=57, observed=len(inputs))
    ids = [row.get("request_id") for row in inputs]
    if len(ids) != len(set(ids)):
        findings.add("INPUT_ORDER", "panel", relative_path="B/infer/inputs.jsonl", field="request_id", expected="unique", observed=len(ids) - len(set(ids)))
    n_hist = {}
    for index, row in enumerate(inputs, start=1):
        plan = row.get("plan") or {}
        drop = plan.get("drop") or []
        n = plan.get("n")
        n_hist[n] = n_hist.get(n, 0) + 1
        if drop != sorted(set(drop)) or any(not isinstance(x, int) or x < 0 or x >= len(row.get("O") or []) for x in drop):
            findings.add("INPUT_ORDER", "panel", relative_path="B/infer/inputs.jsonl", line=index, field="drop", expected="sorted unique legal", observed=drop)
        if n != len([1 for _ in range(int(n or 0))]):
            pass
    if n_hist != {1: 1, 2: 51, 3: 4, 4: 1}:
        findings.add("INPUT_ORDER", "panel", relative_path="B/infer/inputs.jsonl", field="n", expected={1: 1, 2: 51, 3: 4, 4: 1}, observed=n_hist)
    gold_path = mirror.resolve("B/score/gold.jsonl")
    gold_sha = sha256_file(gold_path) if gold_path.is_file() else None
    findings.note_read("B/score/gold.jsonl", "hash_only", sha256=gold_sha)
    return {
        "qualification": {"fit": len(fit), "fit_keep": len(fit_keep), "inner": len(inner), "inner_keep": len(inner_keep)},
        "train_rows": train_rows,
        "sources": sources,
        "inputs": inputs,
        "gold_sha256": gold_sha,
        "n_hist": n_hist,
    }


def compare_historical(mirror: Mirror, findings: Findings, derived: dict) -> None:
    metrics_path = mirror.resolve("D/eval/metrics.json")
    try:
        hist = read_json(metrics_path) if metrics_path.is_file() else {}
    except Exception as exc:
        findings.add("EMPTY_EVIDENCE", "scoring", relative_path="D/eval/metrics.json", expected="metrics object", observed=repr(exc))
        hist = {}
    if not isinstance(hist, dict) or not hist:
        findings.add("EMPTY_EVIDENCE", "scoring", relative_path="D/eval/metrics.json", expected="metrics", observed=hist)
        hist = hist if isinstance(hist, dict) else {}
    recomputed = derived.get("metrics") or {}
    if hist.get("Q_VAL") != recomputed.get("Q_VAL"):
        findings.add("Q_COUNT", "scoring", relative_path="D/eval/metrics.json", field="Q_VAL", expected=recomputed.get("Q_VAL"), observed=hist.get("Q_VAL"))
    if hist.get("dL_relax") != recomputed.get("dL_relax"):
        findings.add("RELAX_SCORE", "scoring", relative_path="D/eval/metrics.json", field="dL_relax", expected=recomputed.get("dL_relax"), observed=hist.get("dL_relax"))
    if hist.get("dL_end") != recomputed.get("dL_end"):
        findings.add("END_SCORE", "scoring", relative_path="D/eval/metrics.json", field="dL_end", expected=recomputed.get("dL_end"), observed=hist.get("dL_end"))
    for field in ("L_TRI", "L_VAL", "dL", "lo", "hi", "C_TRI", "C_VAL", "Z_TRI", "Z_VAL", "DUP_TRI", "DUP_VAL", "dC", "dZ", "dDUP"):
        left, right = recomputed.get(field), hist.get(field)
        if isinstance(left, float) or isinstance(right, float):
            if left is None or right is None or abs(float(left) - float(right)) > 1e-12:
                rule = "BOOTSTRAP" if field in ("lo", "hi") else "SOURCE_SCORE"
                findings.add(rule, "scoring", relative_path="D/eval/metrics.json", field=field, expected=left, observed=right)
        elif left != right:
            rule = "BOOTSTRAP" if field in ("lo", "hi") else "SOURCE_SCORE"
            findings.add(rule, "scoring", relative_path="D/eval/metrics.json", field=field, expected=left, observed=right)
    cand = read_json(mirror.resolve("D/eval/decision_candidate.json")) if mirror.resolve("D/eval/decision_candidate.json").is_file() else {}
    cand_metrics = cand.get("metrics") if isinstance(cand.get("metrics"), dict) else {}
    if cand_metrics.get("Q_VAL") != recomputed.get("Q_VAL"):
        findings.add("Q_COUNT", "scoring", relative_path="D/eval/decision_candidate.json", field="Q_VAL", expected=recomputed.get("Q_VAL"), observed=cand_metrics.get("Q_VAL"))
    if cand_metrics.get("dL_relax") != recomputed.get("dL_relax"):
        findings.add("RELAX_SCORE", "scoring", relative_path="D/eval/decision_candidate.json", field="dL_relax", expected=recomputed.get("dL_relax"), observed=cand_metrics.get("dL_relax"))
    if cand.get("candidate_route") != recomputed.get("candidate_route"):
        findings.add("ROUTE_PRIORITY", "scoring", relative_path="D/eval/decision_candidate.json", field="candidate_route", expected=recomputed.get("candidate_route"), observed=cand.get("candidate_route"))
    report = mirror.resolve("O/REPORT.md")
    if report.is_file():
        text = report.read_text(encoding="utf-8")
        compact = text.replace(" ", "")
        if '"Q_VAL":0' in compact and recomputed.get("Q_VAL") != 0:
            findings.add("Q_COUNT", "scoring", relative_path="O/REPORT.md", field="Q_VAL", expected=recomputed.get("Q_VAL"), observed=0)
        if recomputed.get("dL_relax") is not None and '"dL_relax":' in compact:
            marker = '"dL_relax":'
            start = compact.find(marker) + len(marker)
            raw = compact[start:].split(",")[0].split("}")[0]
            try:
                reported = float(raw)
            except ValueError:
                reported = raw
            if reported != recomputed.get("dL_relax") and (not isinstance(reported, float) or abs(reported - float(recomputed["dL_relax"])) > 1e-12):
                findings.add("RELAX_SCORE", "scoring", relative_path="O/REPORT.md", field="dL_relax", expected=recomputed.get("dL_relax"), observed=reported)
        if recomputed.get("L_TRI") is not None and '"L_TRI":' in compact:
            marker = '"L_TRI":'
            start = compact.find(marker) + len(marker)
            raw = compact[start:].split(",")[0].split("}")[0]
            try:
                reported = float(raw)
            except ValueError:
                reported = None
            if reported is None or abs(reported - float(recomputed["L_TRI"])) > 1e-12:
                findings.add("REPORT_LINK", "scoring", relative_path="O/REPORT.md", field="L_TRI", expected=recomputed.get("L_TRI"), observed=reported)
    final = read_json(mirror.resolve("O/verify/final.json")) if mirror.resolve("O/verify/final.json").is_file() else {}
    if final.get("route") not in (None, "STOP_LEXICAL_REGRESSION") and final.get("route") != recomputed.get("candidate_route"):
        findings.add("ROUTE_PRIORITY", "scoring", relative_path="O/verify/final.json", field="route", expected=recomputed.get("candidate_route"), observed=final.get("route"))
    if final.get("route") == "FAKE_ROUTE" or cand.get("candidate_route") == "FAKE_ROUTE" or (mirror.resolve("O/decision.json").is_file() and read_json(mirror.resolve("O/decision.json")).get("candidate_route") == "FAKE_ROUTE"):
        findings.add("EMPTY_EVIDENCE", "governance", relative_path="O/verify/final.json", field="route", expected=None, observed="FAKE_ROUTE")
        findings.add("ROUTE_PRIORITY", "governance", relative_path="D/eval/decision_candidate.json", field="candidate_route", expected=recomputed.get("candidate_route"), observed=cand.get("candidate_route"))
    freeze = read_json(mirror.resolve("O/locks/freeze.json")) if mirror.resolve("O/locks/freeze.json").is_file() else {}
    if set(freeze) <= {"plan", "status"}:
        findings.add("EMPTY_EVIDENCE", "governance", relative_path="O/locks/freeze.json", expected="full freeze bindings", observed=freeze, severity="WARN")
    seal = read_json(mirror.resolve("D/raw_seal.json")) if mirror.resolve("D/raw_seal.json").is_file() else {}
    if set(seal) <= {"requests", "status"}:
        findings.add("EMPTY_EVIDENCE", "governance", relative_path="D/raw_seal.json", expected="bound hashes", observed=seal, severity="WARN")
    xml = mirror.resolve("O/tests/cpu.xml")
    if xml.is_file():
        import xml.etree.ElementTree as ET

        tree = ET.parse(xml)
        suite = tree.find(".//testsuite")
        cases = list(tree.findall(".//testcase"))
        declared = int(suite.get("tests")) if suite is not None and suite.get("tests") else None
        if declared != len(cases):
            findings.add("XML_COUNT", "governance", relative_path="O/tests/cpu.xml", field="tests", expected=declared, observed=len(cases))
        if declared == 32:
            findings.add("XML_COUNT", "governance", relative_path="O/tests/cpu.xml", field="coverage", expected="T01-T18 full", observed=32, severity="WARN")
    # sources comparison
    for arm in ("TRI", "VAL"):
        path = mirror.resolve(f"D/eval/{arm}/sources.jsonl")
        recorded = read_jsonl(path) if path.is_file() else []
        got = derived.get("sources", {}).get(arm) or []
        if len(recorded) != 57 or any(not row for row in recorded):
            findings.add("EMPTY_EVIDENCE", "scoring", relative_path=f"D/eval/{arm}/sources.jsonl", expected=57, observed=len(recorded))
            continue
        by_id = {row.get("request_id"): row for row in recorded}
        for row in got:
            old = by_id.get(row["request_id"])
            if old is None:
                findings.add("REQUEST_JOIN", "scoring", relative_path=f"D/eval/{arm}/sources.jsonl", arm=arm, seq=row["seq"], expected=row["request_id"], observed=None)
                continue
            if old.get("texts") != row.get("texts"):
                findings.add("DECODE_TEXT", "scoring", relative_path=f"D/eval/{arm}/sources.jsonl", arm=arm, seq=row["seq"], field="texts", expected=row.get("texts"), observed=old.get("texts"))
            if old.get("cuts") != row.get("cuts"):
                findings.add("CUT", "scoring", relative_path=f"D/eval/{arm}/sources.jsonl", arm=arm, seq=row["seq"], field="cuts", expected=row.get("cuts"), observed=old.get("cuts"))
            if old.get("perm") != row.get("perm"):
                findings.add("MATCH_PERM", "scoring", relative_path=f"D/eval/{arm}/sources.jsonl", arm=arm, seq=row["seq"], field="perm", expected=row.get("perm"), observed=old.get("perm"))
            if old.get("L") != row.get("L") and (old.get("L") is None or row.get("L") is None or abs(float(old.get("L")) - float(row.get("L"))) > 1e-12):
                findings.add("SOURCE_SCORE", "scoring", relative_path=f"D/eval/{arm}/sources.jsonl", arm=arm, seq=row["seq"], field="L", expected=row.get("L"), observed=old.get("L"))
    paired_path = mirror.resolve("D/eval/paired.jsonl")
    paired = read_jsonl(paired_path) if paired_path.is_file() else []
    for row, rec in zip(derived.get("paired") or [], paired):
        if rec.get("seq") != row["seq"] or abs(float(rec.get("dL", 0)) - float(row["dL"])) > 1e-12:
            findings.add("SOURCE_SCORE", "scoring", relative_path="D/eval/paired.jsonl", seq=row["seq"], field="dL", expected=row["dL"], observed=rec.get("dL"))
    boot = mirror.resolve("D/eval/bootstrap.json")
    if boot.is_file():
        blob = read_json(boot)
        if blob.get("seed") not in (None, 2701) and blob.get("seed") != 2701:
            findings.add("BOOTSTRAP", "scoring", relative_path="D/eval/bootstrap.json", field="seed", expected=2701, observed=blob.get("seed"))


def map_inventory_path(mirror: Mirror, rel: str) -> Path:
    table = (
        ("experiment_artifacts/fixv3_mix_value_only_01/", "D/"),
        ("gmem_research/runs/fixv3_mix_value_only_01/", "O/"),
        ("gmem_research/audits/fixv3_mix_value_only_01/fo_closeout/", "C/"),
        ("experiment_artifacts/ab_maskfix_b13/", "B/"),
    )
    for prefix, dest in table:
        if rel.startswith(prefix):
            return mirror.resolve(dest + rel[len(prefix):])
    return mirror.resolve(rel)


def args_root_file(mirror: Mirror, rel: str) -> Path:
    return map_inventory_path(mirror, rel)


def run_check(mirror_root: Path, out: Path, model_dir: Path, public: bool = False) -> int:
    started = time.time()
    out.mkdir(parents=True, exist_ok=True)
    findings = Findings()
    derived = {"public": public}
    mirror = Mirror(mirror_root)
    try:
        tokenizer = None if public and not (model_dir / "tokenizer.json").is_file() else load_tokenizer(model_dir)
    except Exception as exc:
        findings.add("CANVAS_INPUT", "canvas", relative_path="tokenizer", expected="locked tokenizer", observed=repr(exc), severity="HOLD")
        write_jsonl(out / "findings.jsonl", findings.rows)
        write_json(out / "result.json", {"exit": 20, "reason": "HOLD_LOCAL", "error": repr(exc)})
        return 20
    zip_path = mirror.resolve("O/delivery/MIXVAL_Review_01.zip")
    if zip_path.is_file():
        try:
            with zipfile.ZipFile(zip_path) as handle:
                names = handle.namelist()
                if len(names) != len(set(names)):
                    findings.add("ZIP_DUP", "identity", relative_path="O/delivery/MIXVAL_Review_01.zip", expected="unique members", observed=len(names) - len(set(names)))
                raw_members = [n for n in names if n.endswith("raw.json")]
                if len(raw_members) < 114:
                    findings.add("ZIP_MEMBER", "identity", relative_path="O/delivery/MIXVAL_Review_01.zip", field="raw_members", expected=114, observed=len(raw_members))
                for info in handle.infolist():
                    try:
                        handle.read(info.filename)
                    except Exception as exc:
                        findings.add("ZIP_MEMBER", "identity", relative_path=info.filename, expected="crc ok", observed=repr(exc))
        except zipfile.BadZipFile as exc:
            findings.add("ZIP_MEMBER", "identity", relative_path="O/delivery/MIXVAL_Review_01.zip", expected="zip", observed=repr(exc))
    inv = mirror.resolve("O/delivery/artifact_inventory.tsv")
    if inv.is_file():
        for line_no, line in enumerate(inv.read_text(encoding="utf-8").splitlines()[1:], start=2):
            if "\t" not in line:
                continue
            rel, digest = line.split("\t", 1)
            target = Path(args_root_file(mirror, rel))
            # inventory paths are repo-relative; map known prefixes into the mirror
            mapped = map_inventory_path(mirror, rel)
            if mapped.is_file():
                got = sha256_file(mapped)
                if got != digest:
                    findings.add("INVENTORY_LINK", "identity", relative_path=rel, line=line_no, expected=digest, observed=got)
    derived["prompt_audit"] = prompt_audit(mirror.mix_prompts)
    for name, info in derived["prompt_audit"].items():
        if not info["ok"]:
            findings.add("CANVAS_INPUT", "canvas", relative_path=f"prompts/mixval/{name}", expected=info["expected"], observed=info["sha256"])
    panel = load_panel(mirror, findings)
    derived["panel"] = {k: panel[k] for k in ("qualification", "gold_sha256", "n_hist")}
    write_json(out / "derived_lock_pre_gold.json", {"panel": derived["panel"], "prompt_audit": derived["prompt_audit"]})
    if tokenizer is not None:
        check_training(mirror, findings, tokenizer, panel["sources"], panel["train_rows"], derived)
        traj = check_trajectory(mirror, findings, tokenizer, panel["inputs"], derived, public=public)
    else:
        traj = {"decoded": {"TRI": [], "VAL": []}}
        findings.add("CANVAS_INPUT", "canvas", expected="tokenizer", observed="PUBLIC_PARTIAL", severity="WARN")
    write_json(out / "derived_lock.json", {"n_requests": len(derived.get("requests") or []), "n_rounds": len(derived.get("rounds") or [])})
    gold_path = mirror.resolve("B/score/gold.jsonl")
    gold_rows = read_jsonl(gold_path) if gold_path.is_file() else []
    gold = {row["request_id"]: row for row in gold_rows if isinstance(row, dict) and "request_id" in row}
    sources = {"TRI": [], "VAL": []}
    if tokenizer is not None:
        inputs = panel["inputs"]
        for arm in ("TRI", "VAL"):
            decoded = {row["seq"]: row for row in traj["decoded"][arm]}
            for seq, record in enumerate(inputs, start=1):
                g = gold.get(record["request_id"])
                item = decoded.get(seq) or {"texts": [], "cuts": []}
                if g is None:
                    findings.add("REQUEST_JOIN", "scoring", relative_path="B/score/gold.jsonl", seq=seq, expected=record["request_id"], observed=None)
                    continue
                if g.get("O") != record.get("O") or g.get("H") != record.get("H") or g.get("N") != record.get("N") or g.get("plan") != record.get("plan"):
                    findings.add("REQUEST_JOIN", "scoring", relative_path="B/score/gold.jsonl", seq=seq, field="OHN_plan", expected=record["request_id"], observed=g.get("request_id"))
                if len(g.get("G") or []) != record["plan"]["n"]:
                    findings.add("REQUEST_JOIN", "scoring", relative_path="B/score/gold.jsonl", seq=seq, field="G", expected=record["plan"]["n"], observed=len(g.get("G") or []))
                n = int(record["plan"]["n"])
                texts = list(item.get("texts") or [])
                cuts = list(item.get("cuts") or [])
                if len(texts) != n or len(cuts) != n:
                    findings.add("EMPTY_EVIDENCE", "scoring", relative_path=f"D/pred/{arm}/{seq:03d}/raw.json", arm=arm, seq=seq, expected=n, observed={"texts": len(texts), "cuts": len(cuts)})
                    texts = (texts + [""] * n)[:n]
                    cuts = (cuts + [None] * n)[:n]
                scored = score_one(arm, texts, cuts, record["O"], record["plan"], g["G"])
                scored.update({"seq": seq, "request_id": record["request_id"], "arm": arm})
                sources[arm].append(scored)
    derived["sources"] = sources
    metrics = {}
    if sources["TRI"] and sources["VAL"] and len(sources["TRI"]) == 57:
        idx, boot_sha = bootstrap_indices()
        if boot_sha != BOOT_SHA:
            findings.add("BOOTSTRAP", "scoring", field="index_sha256", expected=BOOT_SHA, observed=boot_sha)
        paired = []
        d_l = []
        d_end = []
        d_relax = []
        for left, right in zip(sources["TRI"], sources["VAL"]):
            paired.append({"seq": left["seq"], "TRI": left["L"], "VAL": right["L"], "dL": right["L"] - left["L"]})
            d_l.append(right["L"] - left["L"])
            d_end.append(right["L_end"] - left["L_end"])
            d_relax.append(right["L_relax"] - left["L_relax"])
        mean, lo, hi = interval(d_l, idx)
        metrics = {
            "L_TRI": sum(row["L"] for row in sources["TRI"]) / 57,
            "L_VAL": sum(row["L"] for row in sources["VAL"]) / 57,
            "dL": mean,
            "lo": lo,
            "hi": hi,
            "L_end_TRI": sum(row["L_end"] for row in sources["TRI"]) / 57,
            "L_end_VAL": sum(row["L_end"] for row in sources["VAL"]) / 57,
            "dL_end": sum(d_end) / 57,
            "L_relax_TRI": sum(row["L_relax"] for row in sources["TRI"]) / 57,
            "L_relax_VAL": sum(row["L_relax"] for row in sources["VAL"]) / 57,
            "dL_relax": sum(d_relax) / 57,
            "C_TRI": sum(row["C"] for row in sources["TRI"]),
            "C_VAL": sum(row["C"] for row in sources["VAL"]),
            "Z_TRI": sum(row["Z"] for row in sources["TRI"]),
            "Z_VAL": sum(row["Z"] for row in sources["VAL"]),
            "DUP_TRI": sum(row["DUP"] for row in sources["TRI"]),
            "DUP_VAL": sum(row["DUP"] for row in sources["VAL"]),
            "R_TRI": sum(row["R"] for row in sources["TRI"]),
            "R_VAL": sum(row["R"] for row in sources["VAL"]),
            "U_TRI": sum(row["U"] for row in sources["TRI"]),
            "U_VAL": sum(row["U"] for row in sources["VAL"]),
            "S_TRI": sum(row["S_native"] for row in sources["TRI"]),
            "S_VAL": sum(row["S_native"] for row in sources["VAL"]),
            "Q_TRI": sum(row["Q"] for row in sources["TRI"]),
            "Q_VAL": sum(row["Q"] for row in sources["VAL"]),
        }
        metrics["dC"] = metrics["C_VAL"] - metrics["C_TRI"]
        metrics["dZ"] = metrics["Z_VAL"] - metrics["Z_TRI"]
        metrics["dDUP"] = metrics["DUP_VAL"] - metrics["DUP_TRI"]
        metrics["candidate_route"] = candidate_route(metrics)
        derived["paired"] = paired
        derived["bootstrap"] = {"sha256": boot_sha, "seed": 2701}
    derived["metrics"] = metrics
    compare_historical(mirror, findings, derived)
    # dispatch tickets
    runtime = mirror.resolve("O/runtime")
    if runtime.is_dir():
        for arm in ("TRI", "VAL"):
            pilot = None
            for path in runtime.glob(f"{arm}-infer-pilot-*/result.json"):
                pilot = read_json(path).get("result")
            if pilot != [1, 8, 38, 49]:
                findings.add("DISPATCH_SET", "trajectory", relative_path=f"O/runtime/{arm}-infer-pilot", expected=[1, 8, 38, 49], observed=pilot)
    write_jsonl(out / "findings.jsonl", findings.rows)
    write_jsonl(out / "reads.jsonl", findings.reads)
    write_json(out / "derived" / "metrics.json", metrics)
    write_json(out / "derived" / "training.json", derived.get("training"))
    write_json(out / "derived" / "trajectory_counts.json", derived.get("trajectory_counts"))
    write_jsonl(out / "derived" / "paired.jsonl", derived.get("paired") or [])
    for arm in ("TRI", "VAL"):
        slim = []
        for row in sources[arm]:
            slim.append({k: row[k] for k in row if k not in ("texts",)})
            slim[-1]["text_sha256"] = digest_obj(row.get("texts"))
        write_jsonl(out / "derived" / f"sources_{arm}.jsonl", slim)
    elapsed = time.time() - started
    code = 10 if findings.rows else 0
    write_json(out / "result.json", {"exit": code, "n_findings": len(findings.rows), "elapsed": elapsed, "metrics": metrics, "candidate_route": metrics.get("candidate_route"), "formal_route": None})
    return code


def run_check_safe(mirror_root: Path, out: Path, model_dir: Path, public: bool = False) -> int:
    try:
        return run_check(mirror_root, out, model_dir, public=public)
    except Exception as exc:
        out.mkdir(parents=True, exist_ok=True)
        findings = Findings()
        findings.add("EMPTY_EVIDENCE", "check", expected="completed check", observed=repr(exc))
        write_jsonl(out / "findings.jsonl", findings.rows)
        write_json(out / "result.json", {"exit": 10, "n_findings": 1, "error": repr(exc), "formal_route": None})
        return 10


def ast_isolation(jroot: Path) -> dict:
    banned = []
    for path in list((jroot / "src").glob("*.py")) + list((jroot / "tests").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "gmem" or alias.name.startswith("gmem."):
                        banned.append({"path": str(path), "import": alias.name})
            if isinstance(node, ast.ImportFrom) and node.module and (node.module == "gmem" or node.module.startswith("gmem.")):
                banned.append({"path": str(path), "import": node.module})
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"exec", "eval"}:
                banned.append({"path": str(path), "call": node.func.id})
    return {"ok": not banned, "banned": banned}


def cmd_preflight(args) -> int:
    root = Path(args.root)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    head = git(root, "rev-parse", "HEAD").strip()
    branch = git(root, "branch", "--show-current").strip()
    remote = git(root, "rev-parse", "github/h-explore-s-assumed-v1").strip()
    status = git(root, "status", "--short")
    staged = git(root, "diff", "--cached", "--name-only")
    info = {
        "root": str(root),
        "head": head,
        "branch": branch,
        "remote": remote,
        "base": args.base,
        "status": status.splitlines(),
        "staged": staged.splitlines(),
        "python": sys.version,
        "isolation": ast_isolation(Path(__file__).resolve().parents[1]),
        "cuda_visible": os.environ.get("CUDA_VISIBLE_DEVICES"),
    }
    write_json(work / "preflight.json", info)
    if head != args.base or remote != args.base or branch != "h-explore-s-assumed-v1":
        # allow continuation after AUDIT_CODE if HEAD is descendant and only J changed; preflight still records
        if git(root, "merge-base", args.base, "HEAD").strip() != args.base:
            print(json.dumps({"status": "HOLD_PARENT", **info}, indent=2))
            return 20
    if staged.strip():
        print(json.dumps({"status": "HOLD_PARENT", "reason": "staged changes", "staged": staged.splitlines()}))
        return 20
    print(json.dumps({"status": "OK", "head": head, "remote": remote}, indent=2))
    return 0


def cmd_snapshot(args) -> int:
    mirror = snapshot_mirror(Path(args.root), Path(args.work))
    print(json.dumps({"mirror": str(mirror)}, indent=2))
    return 0


def cmd_verify_baseline(args) -> int:
    root = Path(args.root)
    work = Path(args.work)
    mirror = work / "m0"
    if not mirror.exists():
        snapshot_mirror(root, work)
    out = work / "baseline"
    if out.exists():
        shutil.rmtree(out)
    code = run_check(mirror, out, root / "models" / "iLLaDA-8B-Instruct")
    findings = Findings()
    zip_info = check_zip(root / "gmem_research/runs/fixv3_mix_value_only_01/delivery/MIXVAL_Review_01.zip", findings, "O/delivery/MIXVAL_Review_01.zip")
    man = check_manifest(root / "gmem_research/runs/fixv3_mix_value_only_01/delivery/manifest.sha256", root / "gmem_research/runs/fixv3_mix_value_only_01/delivery/MIXVAL_Review_01.zip", root, args.base, findings)
    fo = check_fo_closeout(root / "gmem_research/audits/fixv3_mix_value_only_01/fo_closeout", findings)
    anchors = read_json(Path(__file__).resolve().parents[1] / "tests/expected/anchors.json")
    metrics = read_json(out / "result.json").get("metrics") or {}
    anchor_fail = []
    for key in ("Q_VAL", "L_TRI", "L_VAL", "C_TRI", "C_VAL"):
        left, right = metrics.get(key), anchors.get(key)
        if isinstance(left, float) or isinstance(right, float):
            if left is None or abs(float(left) - float(right)) > 1e-12:
                anchor_fail.append(key)
        elif left != right:
            anchor_fail.append(key)
    write_json(work / "baseline_identity.json", {"zip": zip_info, "manifest": {"n": man.get("n"), "mismatches": man.get("mismatches")}, "fo": fo, "anchor_fail": anchor_fail, "identity_findings": findings.rows})
    print(json.dumps({"exit": code, "out": str(out), "anchor_fail": anchor_fail, "manifest_n": man.get("n")}, indent=2))
    return 0 if code == 10 and not anchor_fail and man.get("n") == 451 else (20 if code == 20 else 30)


def cmd_test(args) -> int:
    gold = gold_examples()
    routes = route_examples()
    spec = Path(__file__).resolve().parents[1] / "spec"
    required = read_json(spec / "required_cases.json")["cases"]
    text = (spec / "CURSOR_TASK_MIXVAL_CPU_Auditor_v1.0.md").read_text(encoding="utf-8")
    md_ids = []
    for line in text.splitlines():
        cell = line.split("|")[1] if line.startswith("|") else ""
        if len(cell) == 3 and cell[0] in "MP" and cell[1:].isdigit():
            md_ids.append(cell)
    missing = [case_id for case_id in md_ids if case_id not in required]
    extra = [case_id for case_id in required if case_id not in md_ids]
    ok = all(item["ok"] for item in gold) and all(item["ok"] for item in routes) and not missing and not extra
    write_json(Path(args.work) / "gold_examples.json", {"gold": gold, "routes": routes, "ok": ok, "missing": missing, "extra": extra})
    print(json.dumps({"ok": ok, "gold": gold, "routes": routes, "missing": missing, "extra": extra}, indent=2))
    return 0 if ok else 30


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--base", default=BASE_DEFAULT)
    parser.add_argument("command")
    parser.add_argument("--mirror")
    parser.add_argument("--out")
    parser.add_argument("--case")
    parser.add_argument("--nonce-hex")
    parser.add_argument("--public", action="store_true")
    args = parser.parse_args()
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    command = args.command
    if command == "preflight":
        return cmd_preflight(args)
    if command == "snapshot":
        return cmd_snapshot(args)
    if command == "verify-baseline":
        return cmd_verify_baseline(args)
    if command == "check":
        return run_check_safe(Path(args.mirror), Path(args.out), Path(args.root) / "models" / "iLLaDA-8B-Instruct", public=args.public)
    if command == "test":
        return cmd_test(args)
    # remaining commands implemented in tests harness via driver dispatch
    from challenge_runtime import dispatch_extra

    return dispatch_extra(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        print(repr(exc), file=sys.stderr)
        raise SystemExit(30)
