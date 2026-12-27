"""Supplemental acceptance for FIXV3_TAIL19_01 parent-snapshot scope error.

Read-only with respect to frozen source, original predictions, and original failure evidence.
Does not load a model onto GPU and does not rewrite status.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path("/data/lxy/agent_memory")
OUT = ROOT / "gmem_research/audits/fixv3_tail19_01/parent_scope_correction_01"
BASE = "e778420af666c182a2fe2f3a76cbc67f741dcf93"
CODE = "4e919fa4468824e6b677b54c0c295524798f1e64"
FREEZE = "cbc91bddfe6bbef866a721d3704bd9d4ff5b13581204b9d33d98e9d0a8baf4b2"
SEAL = "ac758c4e7bc0a0544da8b5e7b0677e1687c0714b8a7eb3534863d93416800bd2"
SEQS = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
SHORT = {"user", "user is", "user has"}
AUTHORIZED_PREFIXES = (
    "gmem_research/src/gmem/fixv3_tail19/",
    "gmem_research/tests/fixv3_tail19/",
    "gmem_research/configs/ab/fixv3_tail19.yaml",
    "gmem_research/configs/ab/tail19.csv",
    "CURSOR_TASK_FIXV3_CPU_Errata_Tail19_v1.0.md",
    "CURSOR_START_FIXV3_Tail19_v1.0.txt",
    "gmem_research/runs/fixv3_tail19_01/",
    "experiment_artifacts/fixv3_tail19_01/",
    "gmem_research/audits/fixv3_tail19_01/",
)
BROAD_FORBIDDEN = (
    "gmem_research/src/",
    "gmem_research/src/gmem/",
    "gmem_research/tests/",
    "gmem_research/configs/",
    "gmem_research/configs/ab/",
)


class Reject(Exception):
    pass


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args) -> str:
    import subprocess

    return subprocess.run(["git", "-C", str(ROOT), "--no-optional-locks", *args], check=True, capture_output=True, text=True).stdout


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n", encoding="utf-8")


def authorized(path: str) -> bool:
    return any(path == p or path.startswith(p) for p in AUTHORIZED_PREFIXES)


def base_paths() -> set[str]:
    return set(git("ls-tree", "-r", "--name-only", BASE).splitlines())


def snapshot_historical() -> dict:
    roots = [
        ROOT / "experiment_artifacts/ab_maskfix_b13",
        ROOT / "gmem_research/runs/ab_maskfix_b13",
        ROOT / "experiment_artifacts/fixv3_dingo_joint_01",
        ROOT / "gmem_research/runs/fixv3_dingo_joint_01",
        ROOT / "gmem_research/src",
        ROOT / "gmem_research/configs",
        ROOT / "gmem_research/tests",
        ROOT / "CURSOR_TASK_DLM_Memory_FIXV3_DINGO_v1.0.md",
        ROOT / "CURSOR_TASK_DLM_Memory_AB_MaskFix_AIReview_v1.3.md",
    ]
    files = {}
    for base in roots:
        paths = [base] if base.is_file() else []
        if base.is_dir():
            for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
                dirnames[:] = [d for d in dirnames if d != "__pycache__"]
                paths.extend(Path(dirpath) / n for n in sorted(dirnames + filenames))
        for p in paths:
            if "__pycache__" in p.parts or (not p.exists() and not p.is_symlink()):
                continue
            st = os.lstat(p)
            rel = p.relative_to(ROOT).as_posix()
            if stat.S_ISLNK(st.st_mode):
                files[rel] = {"type": "link", "target": os.readlink(p), "mode": oct(st.st_mode & 0o7777)}
            elif stat.S_ISREG(st.st_mode):
                files[rel] = {"type": "file", "size": st.st_size, "mode": oct(st.st_mode & 0o7777), "sha256": sha_file(p)}
    return files


def content_view(info: dict) -> dict:
    return {k: info[k] for k in info if k != "mtime_ns"}


def exclusion_reason(path: str, base: set[str], code_paths: set[str]) -> str | None:
    if path in BROAD_FORBIDDEN or path.rstrip("/") in {p.rstrip("/") for p in BROAD_FORBIDDEN}:
        return None
    if not authorized(path):
        return None
    if path in base:
        return None
    if path in code_paths:
        return "absent from BASE and present in code commit 4e919fa"
    if path.startswith("gmem_research/audits/fixv3_tail19_01/"):
        return "supplemental acceptance file added after the original HOLD"
    if path.startswith("gmem_research/runs/fixv3_tail19_01/") or path.startswith("experiment_artifacts/fixv3_tail19_01/"):
        return "this-round run output, absent from BASE"
    return None


def compare_parent(before: dict, current: dict, excluded: dict) -> dict:
    b = {k: v for k, v in before.items() if k not in excluded}
    c = {k: v for k, v in current.items() if k not in excluded}
    added = sorted(set(c) - set(b))
    removed = sorted(set(b) - set(c))
    changed, mode_changed, meta = [], [], []
    for k in sorted(set(b) & set(c)):
        if content_view(b[k]) != content_view(c[k]):
            if b[k].get("mode") != c[k].get("mode") and {x: b[k][x] for x in b[k] if x != "mode"} == {x: c[k][x] for x in c[k] if x != "mode"}:
                mode_changed.append(k)
            else:
                changed.append(k)
        elif b[k] != c[k]:
            meta.append(k)
    return {"added": added, "removed": removed, "changed": changed, "mode_changed": mode_changed, "metadata_only": meta}


def check_parent() -> dict:
    before_doc = json.loads((ROOT / "gmem_research/runs/fixv3_tail19_01/parent_before.json").read_text(encoding="utf-8"))
    after_doc = json.loads((ROOT / "gmem_research/runs/fixv3_tail19_01/parent_after.json").read_text(encoding="utf-8"))
    before, after = before_doc["files"], after_doc["files"]
    original = {
        "added": sorted(set(after) - set(before)),
        "removed": sorted(set(before) - set(after)),
        "changed": sorted(k for k in set(before) & set(after) if before[k] != after[k]),
    }
    if original != after_doc["diff"]:
        raise Reject(f"stored parent_after diff does not match recomputation: {original}")
    base = base_paths()
    code_paths = set(git("ls-tree", "-r", "--name-only", CODE).splitlines())
    current = snapshot_historical()
    candidates = sorted(set(before) | set(after) | set(current))
    excluded = {}
    rejected_broad = []
    for path in candidates:
        reason = exclusion_reason(path, base, code_paths)
        if reason:
            excluded[path] = {
                "reason": reason,
                "in_base": path in base,
                "in_code_commit": path in code_paths,
                "authorized_new_path": authorized(path),
                "before": before.get(path),
                "after": after.get(path),
                "current_sha256": None if path not in current or current[path].get("type") != "file" else current[path]["sha256"],
            }
    # The two paths named by the original HOLD must be excluded only with the precise rule.
    for path in ("gmem_research/src/gmem/fixv3_tail19/audit.py", "gmem_research/tests/fixv3_tail19/test_gates.py"):
        if path not in excluded:
            raise Reject(f"HOLD path was not precisely excluded: {path}")
    corrected = compare_parent(before, current, excluded)
    # Also compare the original after snapshot, which is historical evidence, against before under the same exclusion.
    corrected_vs_after = compare_parent(before, after, excluded)
    remaining = {k: corrected[k] for k in ("added", "removed", "changed", "mode_changed")}
    if any(remaining.values()) or any(corrected_vs_after[k] for k in ("added", "removed", "changed", "mode_changed")):
        raise Reject(f"historical parent assets differ after precise exclusion: {remaining} vs_after={corrected_vs_after}")
    return {
        "original_diff": original,
        "excluded": excluded,
        "corrected_vs_current": corrected,
        "corrected_vs_original_after": corrected_vs_after,
        "before_count": len(before),
        "excluded_count": len(excluded),
        "historical_remaining": len(before) - sum(1 for k in before if k in excluded),
    }


def check_frozen() -> dict:
    proto_path = ROOT / "gmem_research/runs/fixv3_tail19_01/locks/protocol.json"
    if sha_file(proto_path) != FREEZE or (ROOT / "gmem_research/runs/fixv3_tail19_01/freeze_sha256.txt").read_text().strip() != FREEZE:
        raise Reject("freeze digest changed")
    if sha_file(ROOT / "experiment_artifacts/fixv3_tail19_01/pred/seal.json") != SEAL:
        raise Reject("seal digest changed")
    if git("rev-parse", "HEAD").strip() != CODE and git("merge-base", CODE, "HEAD").strip() != CODE:
        raise Reject("code commit is not an ancestor of HEAD")
    proto = json.loads(proto_path.read_text(encoding="utf-8"))
    if proto["code_commit"] != CODE or proto["base_commit"] != BASE:
        raise Reject("protocol commit fields changed")
    rows = {}
    for rel, info in proto["files"].items():
        disk = sha_file(ROOT / rel)
        blob = git("rev-parse", f"{CODE}:{rel}").strip()
        mode = git("ls-tree", CODE, rel).split()[0]
        # Compare blob content by hashing the committed bytes.
        import subprocess

        data = subprocess.run(["git", "-C", str(ROOT), "cat-file", "blob", f"{CODE}:{rel}"], check=True, capture_output=True).stdout
        commit_sha = hashlib.sha256(data).hexdigest()
        ok = disk == info["sha256"] == commit_sha and mode == info["mode"]
        rows[rel] = {"lock_sha256": info["sha256"], "disk_sha256": disk, "commit_sha256": commit_sha, "git_blob": blob, "mode": mode, "pass": ok}
        if not ok:
            raise Reject(f"frozen file differs: {rel}")
    # Prove the two HOLD paths were already the frozen bytes before freeze.
    audit_lock = proto["files"]["gmem_research/src/gmem/fixv3_tail19/audit.py"]["sha256"]
    gates_lock = proto["files"]["gmem_research/tests/fixv3_tail19/test_gates.py"]["sha256"]
    if audit_lock != "d708c8c6c5e97216e7fc1377546403b6387a73f706a8b2cbfa87522867541a5a":
        raise Reject("audit.py lock is not the post-repair digest")
    if gates_lock != "e6372319ab40102e5a4f6a7b98295c36878ccb1935af7708dd9c26240ffb2528":
        raise Reject("test_gates.py lock mismatch")
    commands = [json.loads(x) for x in (ROOT / "gmem_research/runs/fixv3_tail19_01/commands.jsonl").read_text().splitlines() if x]
    freeze_at = next(c["at"] for c in commands if c["command"] == "freeze" and c["exit_code"] == 0)
    audit_ok = next(c["at"] for c in commands if c["command"] == "audit" and c["exit_code"] == 0)
    test_ok = [c["at"] for c in commands if c["command"] == "test" and c["exit_code"] == 0]
    if not (audit_ok < freeze_at and test_ok and test_ok[-1] < freeze_at):
        raise Reject("repair evidence is not ordered before freeze")
    before = json.loads((ROOT / "gmem_research/runs/fixv3_tail19_01/parent_before.json").read_text())["files"]
    if before["gmem_research/src/gmem/fixv3_tail19/audit.py"]["sha256"] == audit_lock:
        raise Reject("parent_before already had the frozen audit.py; the HOLD explanation would be wrong")
    if "gmem_research/tests/fixv3_tail19/test_gates.py" in before:
        raise Reject("parent_before already contained test_gates.py")
    endpoint = json.loads((ROOT / "gmem_research/runs/ab_maskfix_b13/locks/endpoints.json").read_text())["endpoints"]["FIX"]
    if endpoint["tensors_digest"] != "b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57":
        raise Reject("endpoint digest")
    if sha_file(ROOT / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl") != "7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0":
        raise Reject("inputs digest")
    return {
        "freeze_sha256": FREEZE,
        "code_commit": CODE,
        "files": rows,
        "audit_before_freeze": {"parent_before_sha256": before["gmem_research/src/gmem/fixv3_tail19/audit.py"]["sha256"], "frozen_sha256": audit_lock, "successful_audit_at": audit_ok, "freeze_at": freeze_at},
        "test_gates_before_freeze": {"absent_from_parent_before": True, "frozen_sha256": gates_lock, "successful_test_at": test_ok[-1], "freeze_at": freeze_at},
        "endpoint_tensors": endpoint["tensors_digest"],
        "pass": True,
    }


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def first_string(text: str):
    if not text.startswith('["'):
        return None
    try:
        value, _end = json.JSONDecoder().raw_decode(text, 1)
    except ValueError:
        return None
    return value if isinstance(value, str) else None


def readable(text: str) -> str:
    value = first_string(text)
    if value is None:
        return "MISSING"
    n = norm(value)
    if not any(c.isalnum() for c in n):
        return "EMPTY"
    if n in SHORT:
        return "SHORT"
    return "READABLE"


def classify(a: str, b: str) -> str:
    ra, rb = readable(a) == "READABLE", readable(b) == "READABLE"
    if ra and rb:
        return "SAME" if norm(first_string(a)) == norm(first_string(b)) else "CHANGE"
    if ra:
        return "LOSS"
    if rb:
        return "GAIN"
    return "UNKNOWN"


def decide(C1, L1, C0, L0, R0, R1, B0, B1, high=5) -> str:
    if C1 >= high:
        return "CROSS_SLOT_VALUE_SENSITIVE"
    if L1 >= high or C0 >= high or L0 >= high:
        return "LOCAL_OR_READABILITY_SENSITIVE"
    if R0 >= 12 and R1 >= 12 and C0 + L0 <= 1 and C1 + L1 <= 1 and max(B0, B1) <= 3:
        return "WEAK_VISIBLE_EFFECT"
    return "MIXED_OR_UNRESOLVED"


def independent_replay_and_metrics() -> dict:
    import sys

    sys.path.insert(0, str(ROOT / "gmem_research/src"))
    from transformers import AutoTokenizer

    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source, request_digest
    from gmem.experiment.h_explore_eval_generate import _dlm_fill_ids
    from types import SimpleNamespace

    tok = AutoTokenizer.from_pretrained(str(ROOT / "models/iLLaDA-8B-Instruct"), local_files_only=True, trust_remote_code=True)
    inputs = {}
    for line in (ROOT / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl").read_text(encoding="utf-8").splitlines():
        if line:
            rec = json.loads(line)
            inputs[rec["request_id"]] = rec
    j_hist = {}
    for line in (ROOT / "experiment_artifacts/ab_maskfix_b13/pred/raw/FIX-J.jsonl").read_text(encoding="utf-8").splitlines():
        if line:
            rec = json.loads(line)
            j_hist[rec["request_id"]] = rec
    dgo_hist = {}
    for line in (ROOT / "experiment_artifacts/fixv3_dingo_joint_01/pred/raw/FIX-J+DINGO.jsonl").read_text(encoding="utf-8").splitlines():
        if line:
            rec = json.loads(line)
            dgo_hist[rec["request_id"]] = rec
    seal = json.loads((ROOT / "experiment_artifacts/fixv3_tail19_01/pred/seal.json").read_text())
    if seal["freeze_sha256"] != FREEZE or seal["pairs"] != 19:
        raise Reject("seal header")
    panel = {}
    import csv

    for row in csv.DictReader((ROOT / "experiment_artifacts/fixv3_tail19_01/panel/selected.csv").open(encoding="utf-8")):
        panel[int(row["seq"])] = row

    replay_rows, slot_rows, source_rows = [], [], []
    xy = z_before = edits = 0
    for seq in SEQS:
        path = ROOT / f"experiment_artifacts/fixv3_tail19_01/requests/{seq:03d}.json"
        if sha_file(path) != seal["requests"][f"{seq:03d}"]:
            raise Reject(f"request digest seq {seq}")
        rec = json.loads(path.read_text(encoding="utf-8"))
        src = inputs[rec["request_id"]]
        ids, slots = _dlm_fill_ids(SimpleNamespace(tokenizer=tok, mask_id=5), pseudo_source(src), src["plan"], src["plan"]["n"])
        if digest(ids) != rec["input_sha256"] or request_digest(src) != rec["request_input_digest"] or rec["freeze_sha256"] != FREEZE:
            raise Reject(f"input binding seq {seq}")
        if rec["p"] != slots[0][95] or int(panel[seq]["p"]) != rec["p"] or int(panel[seq]["t_star"]) != rec["t_star"]:
            raise Reject(f"panel binding seq {seq}")
        arm_final = {}
        for arm in ("J0", "T1"):
            x = list(ids)
            arm_edits = 0
            rounds = rec["arms"][arm]["rounds"]
            if len(rounds) != 64 or rec["arms"][arm]["forwards"] != 64:
                raise Reject(f"round count seq {seq} {arm}")
            for t, r in enumerate(rounds, 1):
                free = [q for s in slots for q in s if x[q] == 5]
                if r["t"] != t or r["x_sha256"] != digest(x) or r["free_before"] != len(free) or len(r["rank"]) != len(free):
                    raise Reject(f"replay x seq {seq} {arm} t {t}")
                if r["commits"] != [[q, v] for q, v, _h in r["rank"][:3]]:
                    raise Reject(f"commits seq {seq} {arm} t {t}")
                y = list(x)
                for q, v in r["commits"]:
                    if y[q] != 5:
                        raise Reject(f"commit mask seq {seq}")
                    y[q] = v
                if r["y_sha256"] != digest(y):
                    raise Reject(f"y seq {seq} {arm} t {t}")
                z = list(y)
                if arm == "T1" and t == rec["t_star"]:
                    if r["edits"] != [[rec["p"], 220, 2]] or y[rec["p"]] != 220:
                        raise Reject(f"edit seq {seq}")
                    z[rec["p"]] = 2
                    arm_edits += 1
                elif r["edits"]:
                    raise Reject(f"unexpected edit seq {seq} {arm} t {t}")
                if r["z_sha256"] != digest(z):
                    raise Reject(f"z seq {seq} {arm} t {t}")
                x = z
            if arm_edits != (1 if arm == "T1" else 0) or digest(x) != rec["arms"][arm]["final_canvas_sha256"]:
                raise Reject(f"final seq {seq} {arm}")
            for k, s in enumerate(slots):
                token_ids = [x[q] for q in s]
                cut = token_ids.index(2) if 2 in token_ids else None
                text = tok.decode(token_ids if cut is None else token_ids[:cut], skip_special_tokens=True)
                slot = rec["arms"][arm]["slots"][k]
                if slot["token_ids"] != token_ids or slot["text"] != text or slot["eos_index"] != cut:
                    raise Reject(f"decode seq {seq} {arm} slot {k}")
            arm_final[arm] = x
            edits += arm_edits
        hist = j_hist[rec["request_id"]]
        for t, (live, old) in enumerate(zip(rec["arms"]["J0"]["rounds"], hist["trace"]), 1):
            if live["active"] != old["active"] or live["commits"] != old["commits"]:
                raise Reject(f"J parity seq {seq} t {t}")
        if [s["token_ids"] for s in rec["arms"]["J0"]["slots"]] != [s["token_ids"] for s in hist["slots"]]:
            raise Reject(f"J final ids seq {seq}")
        dgo_req = json.loads((ROOT / f"experiment_artifacts/fixv3_dingo_joint_01/requests/{seq:03d}.json").read_text())
        t_second = int(panel[seq]["t_second"])
        for t in range(1, t_second + 1):
            a, b = rec["arms"]["T1"]["rounds"][t - 1], dgo_req["rounds"][t - 1]
            if a["x_sha256"] != b["x_sha256"] or a["y_sha256"] != b["y_sha256"] or a["commits"] != b["commits"]:
                raise Reject(f"DINGO prefix xy seq {seq} t {t}")
            xy += 1
            if t < t_second:
                if a["z_sha256"] != b["z_sha256"]:
                    raise Reject(f"DINGO prefix z seq {seq} t {t}")
                z_before += 1
            elif a["z_sha256"] != a["y_sha256"] or b["z_sha256"] == b["y_sha256"]:
                raise Reject(f"t_second divergence seq {seq}")
        # natural divergence after the edit is recorded, not required to stay equal
        first_div = None
        for t in range(rec["t_star"] + 1, 65):
            if rec["arms"]["J0"]["rounds"][t - 1]["commits"] != rec["arms"]["T1"]["rounds"][t - 1]["commits"]:
                first_div = t
                break
        values = {"J0": [], "T1": []}
        classes, bodies = [], []
        for slot in (0, 1):
            ja, ta = rec["arms"]["J0"]["slots"][slot], rec["arms"]["T1"]["slots"][slot]
            dg = dict(dgo_hist[rec["request_id"]]["slots"][slot])
            if "eos_index" not in dg:
                dg["eos_index"] = dg["token_ids"].index(2) if 2 in dg["token_ids"] else None
            cls = classify(ja["text"], ta["text"])
            classes.append(cls)
            bodies.append(ja["text"] != ta["text"])
            row = {
                "seq": seq, "request_id": rec["request_id"], "slot": slot,
                "J0": {"text": ja["text"], "eos_index": ja["eos_index"], "first_string": first_string(ja["text"]), "norm": None if first_string(ja["text"]) is None else norm(first_string(ja["text"])), "readable": readable(ja["text"])},
                "T1": {"text": ta["text"], "eos_index": ta["eos_index"], "first_string": first_string(ta["text"]), "norm": None if first_string(ta["text"]) is None else norm(first_string(ta["text"])), "readable": readable(ta["text"])},
                "DINGO": {"text": dg["text"], "eos_index": dg["eos_index"], "first_string": first_string(dg["text"]), "norm": None if first_string(dg["text"]) is None else norm(first_string(dg["text"])), "readable": readable(dg["text"])},
                "class": cls, "body_changed": ja["text"] != ta["text"],
            }
            slot_rows.append(row)
            for arm, text in (("J0", ja["text"]), ("T1", ta["text"])):
                values[arm].append(first_string(text) if readable(text) == "READABLE" else None)
        pure = None
        duplicate = None
        if all(v is not None for v in values["J0"] + values["T1"]):
            cj, ct = Counter(norm(v) for v in values["J0"]), Counter(norm(v) for v in values["T1"])
            pure = [norm(v) for v in values["J0"]] != [norm(v) for v in values["T1"]] and cj == ct
            duplicate = any(n > 1 for n in cj.values()) or any(n > 1 for n in ct.values())
        source_rows.append({"seq": seq, "request_id": rec["request_id"], "class_0": classes[0], "class_1": classes[1],
                            "body_changed_0": bodies[0], "body_changed_1": bodies[1], "pure_swap": pure, "duplicate": duplicate,
                            "first_divergence_round": first_div, "t_star": rec["t_star"]})
        replay_rows.append({"seq": seq, "request_id": rec["request_id"], "j0_matches_historical_j": True, "t1_edits": 1, "j0_edits": 0,
                            "t_second": t_second, "request_sha256": seal["requests"][f"{seq:03d}"]})
    if xy != 958 or z_before != 939 or edits != 19:
        raise Reject(f"prefix or edit totals {xy} {z_before} {edits}")

    def count(slot, label):
        return sum(1 for r in slot_rows if r["slot"] == slot and r["class"] == label)

    classes = {f"slot{slot}": {k: count(slot, k) for k in ("SAME", "CHANGE", "LOSS", "GAIN", "UNKNOWN")} for slot in (0, 1)}
    if any(sum(classes[s].values()) != 19 for s in classes):
        raise Reject(f"class totals {classes}")
    C0, C1 = classes["slot0"]["CHANGE"], classes["slot1"]["CHANGE"]
    L0 = classes["slot0"]["LOSS"] + classes["slot0"]["GAIN"]
    L1 = classes["slot1"]["LOSS"] + classes["slot1"]["GAIN"]
    R0 = classes["slot0"]["SAME"] + classes["slot0"]["CHANGE"]
    R1 = classes["slot1"]["SAME"] + classes["slot1"]["CHANGE"]
    B0 = sum(r["body_changed_0"] for r in source_rows)
    B1 = sum(r["body_changed_1"] for r in source_rows)
    pure = sum(1 for r in source_rows if r["class_1"] == "CHANGE" and r["pure_swap"])
    verdict = decide(C1, L1, C0, L0, R0, R1, B0, B1)
    sensitivity = {str(h): decide(C1, L1, C0, L0, R0, R1, B0, B1, high=h) for h in (4, 5, 6)}
    metrics = {"classes": classes, "C0": C0, "C1": C1, "L0": L0, "L1": L1, "R0": R0, "R1": R1, "body_changed_0": B0, "body_changed_1": B1,
               "pure_swap_in_C1": pure, "verdict": verdict, "threshold_sensitivity": sensitivity,
               "j0_readable": {"slot0": sum(r["J0"]["readable"] == "READABLE" for r in slot_rows if r["slot"] == 0),
                               "slot1": sum(r["J0"]["readable"] == "READABLE" for r in slot_rows if r["slot"] == 1)}}
    draft = json.loads((ROOT / "experiment_artifacts/fixv3_tail19_01/eval/metrics.json").read_text())
    for key in ("C0", "C1", "L0", "L1", "R0", "R1", "body_changed_0", "body_changed_1", "pure_swap_in_C1", "verdict", "classes", "threshold_sensitivity"):
        if metrics[key] != draft[key]:
            raise Reject(f"independent metric differs from draft at {key}: {metrics[key]} != {draft[key]}")
    return {"replay": replay_rows, "slots": slot_rows, "sources": source_rows, "metrics": metrics, "xy": xy, "z_before": z_before, "edits": edits}


def deletion_record() -> dict:
    path = "DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md"
    head = git("ls-tree", "HEAD", path).strip()
    base = git("ls-tree", BASE, path).strip()
    code = git("ls-tree", CODE, path).strip()
    present = (ROOT / path).exists()
    in_code_diff = path in git("diff", "--name-only", BASE, CODE).splitlines()
    return {
        "path": path,
        "working_tree_present": present,
        "head_tree": head,
        "base_tree": base,
        "code_commit_tree": code,
        "code_commit_changes_path": in_code_diff,
        "restored": False,
        "included_in_delivery_commit": False,
        "evidence_limit": "Git records the tracked blob at BASE, the code commit, and HEAD, and the current absence from the working tree. Git does not store the timestamp of an uncommitted deletion. The first status check of this task observed the deletion before bootstrap, but that observation is not a repository object.",
        "this_round_modified_tracked_blob": head != base or code != base,
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    parent = check_parent()
    write_json(OUT / "original_parent_diff.json", {"parent_before_sha256": sha_file(ROOT / "gmem_research/runs/fixv3_tail19_01/parent_before.json"),
                                                   "parent_after_sha256": sha_file(ROOT / "gmem_research/runs/fixv3_tail19_01/parent_after.json"),
                                                   "diff": parent["original_diff"]})
    write_json(OUT / "excluded_paths.json", parent["excluded"])
    write_json(OUT / "corrected_parent_diff.json", {"vs_current": parent["corrected_vs_current"], "vs_original_after": parent["corrected_vs_original_after"],
                                                    "historical_remaining": parent["historical_remaining"], "excluded_count": parent["excluded_count"]})
    frozen = check_frozen()
    write_json(OUT / "frozen_files_verification.json", frozen)
    indep = independent_replay_and_metrics()
    write_json(OUT / "independent_replay.json", {"pairs": 19, "xy": indep["xy"], "z_before": indep["z_before"], "edits": indep["edits"], "rows": indep["replay"]})
    with open(OUT / "independent_slot_pairs.jsonl", "w", encoding="utf-8") as f:
        for row in indep["slots"]:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
    write_json(OUT / "independent_metrics.json", indep["metrics"])
    deletion = deletion_record()
    if deletion["this_round_modified_tracked_blob"] or deletion["code_commit_changes_path"]:
        raise Reject("historical progress file blob changed")
    write_json(OUT / "worktree_deletion.json", deletion)
    final = {
        "original_verify_final": "HOLD_PARENT",
        "parent_scope_correction": "PASS",
        "historical_parent_integrity": "PASS",
        "frozen_asset_integrity": "PASS",
        "supplemental_verify_final": "PASS",
        "engineering": "SEALED_WITH_DOCUMENTED_CORRECTION",
        "semantic": "NOT_ASSESSED",
        "next_allowed": "REPORT_ONLY",
        "research_verdict": indep["metrics"]["verdict"],
        "freeze_sha256": FREEZE,
        "seal_sha256": SEAL,
        "code_commit": CODE,
    }
    write_json(OUT / "supplemental_verify_final.json", final)
    write_json(OUT / "supplemental_decision.json", {**final, "metrics": indep["metrics"], "coordination": "NOT_ESTIMABLE"})
    print(json.dumps({"status": "PASS", "verdict": indep["metrics"]["verdict"], "C1": indep["metrics"]["C1"], "excluded": parent["excluded_count"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Reject as exc:
        print(json.dumps({"status": "HOLD", "reason": str(exc)}, ensure_ascii=False))
        raise SystemExit(20)
