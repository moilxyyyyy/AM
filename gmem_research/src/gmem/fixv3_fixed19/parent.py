"""BASE-defined parent inventory. New sources are locked separately by CODE."""

from __future__ import annotations

import os
import stat
from pathlib import Path

from gmem.fixv3_fixed19 import BASE_COMMIT
from gmem.fixv3_fixed19.util import git, git_bytes, read_json, require, sha_file, write_json

DELETED = "DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md"
LOCKED = {
    "gmem_research/runs/fixv3_tail19_01/locks/protocol.json": "cbc91bddfe6bbef866a721d3704bd9d4ff5b13581204b9d33d98e9d0a8baf4b2",
    "experiment_artifacts/fixv3_tail19_01/pred/seal.json": "ac758c4e7bc0a0544da8b5e7b0677e1687c0714b8a7eb3534863d93416800bd2",
    "gmem_research/audits/fixv3_tail19_01/parent_scope_correction_01/supplemental_verify_final.json": "2f513904cef29415bdaf30975aefd6d98f0ac699e8a29bb6f7c96582085dbee4",
    "experiment_artifacts/fixv3_tail19_01/panel/selected.csv": "efdea017ab0648add173e5253f7d46ce5a165926a442d4c0d9b99f27d13abc50",
    "experiment_artifacts/fixv3_tail19_01/pred/raw/J0.jsonl": "701c7eff0afc8e427157dd5a076814afdd676fbce2097785e57c29fdbec264a7",
    "experiment_artifacts/fixv3_tail19_01/pred/raw/T1.jsonl": "a6b41747ae955d263ff8710452f79be725a40833c8422e192a56d3c83d9d1c97",
    "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl": "7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0",
    "gmem_research/runs/ab_maskfix_b13/locks/endpoints.json": "2186d859c816714f7518e722a576db209a5fe06b95c9772cea4f3d2462695d9b",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_model.safetensors": "ca9ba3692a67067714b1fa6f4bb00196ebc8a1e05b7ead865ea923093732aa5b",
}
PROTECTED_DIRS = (
    "experiment_artifacts/ab_maskfix_b13",
    "gmem_research/runs/ab_maskfix_b13",
    "experiment_artifacts/fixv3_tail19_01",
    "gmem_research/runs/fixv3_tail19_01",
    "gmem_research/audits/fixv3_tail19_01/parent_scope_correction_01",
    "experiment_artifacts/fixv3_dingo_joint_01",
    "gmem_research/runs/fixv3_dingo_joint_01",
)


def base_tree(root) -> dict:
    raw = git_bytes(root, "ls-tree", "-r", "-z", BASE_COMMIT)
    out = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        mode, _kind, oid = meta.decode().split()
        out[path.decode()] = {"mode": mode, "oid": oid}
    return out


def materialize(root, rel: str) -> dict:
    p = Path(root) / rel
    if not p.exists() and not p.is_symlink():
        return {"type": "missing"}
    st = os.lstat(p)
    if stat.S_ISLNK(st.st_mode):
        return {"type": "link", "target": os.readlink(p), "exec": bool(st.st_mode & 0o111)}
    require(stat.S_ISREG(st.st_mode), "HOLD_PARENT", f"not a file: {rel}")
    return {"type": "file", "sha256": sha_file(p), "exec": bool(st.st_mode & 0o111), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def protected_files(root) -> dict:
    files = {}
    for rel in PROTECTED_DIRS:
        base = Path(root) / rel
        if not base.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in filenames:
                p = Path(dirpath) / name
                if "__pycache__" in p.parts:
                    continue
                key = p.relative_to(root).as_posix()
                files[key] = materialize(root, key)
    return files


def porcelain(root) -> list[str]:
    raw = git_bytes(root, "status", "--porcelain=v1", "-z")
    return [x.decode() for x in raw.split(b"\0") if x]


def record_before(ctx) -> dict:
    parents = ctx.o / "parents"
    parents.mkdir(parents=True, exist_ok=True)
    tree_path, before_path = parents / "base_tree.json", parents / "before.json"
    if before_path.is_file():
        return read_json(before_path)
    tree = base_tree(ctx.root)
    write_json(tree_path, tree)
    materialized = {rel: materialize(ctx.root, rel) for rel in tree}
    missing = [rel for rel, info in materialized.items() if info["type"] == "missing"]
    require(missing == [DELETED] or missing == [], "HOLD_PARENT", f"unexpected missing BASE files: {missing[:8]}")
    if DELETED in tree:
        require(not (ctx.root / DELETED).exists(), "HOLD_PARENT", "progress file state changed")
    exceptions = porcelain(ctx.root)
    write_json(parents / "worktree_exceptions.json", {"porcelain": exceptions, "deleted": DELETED, "deleted_missing": not (ctx.root / DELETED).exists()})
    protected = protected_files(ctx.root)
    doc = {"base": tree, "materialized": materialized, "protected": protected, "exceptions": exceptions}
    write_json(before_path, doc)
    return doc


def check_locked(ctx) -> dict:
    out = {}
    for rel, want in LOCKED.items():
        got = sha_file(ctx.root / rel)
        out[rel] = got
        require(got == want, "HOLD_DATA", f"locked file differs: {rel}")
    supp = read_json(ctx.c / "supplemental_verify_final.json")
    require(supp["original_verify_final"] == "HOLD_PARENT" and supp["parent_scope_correction"] == "PASS" and supp["engineering"] == "SEALED_WITH_DOCUMENTED_CORRECTION", "HOLD_DATA", "tail19 correction status")
    require(read_json(ctx.c / "supplemental_decision.json")["research_verdict"] == "CROSS_SLOT_VALUE_SENSITIVE", "HOLD_DATA", "tail19 decision")
    require(read_json(ctx.h / "status.json")["execution"] == "HOLD_GATE", "HOLD_DATA", "tail19 status changed")
    require(read_json(ctx.h / "decision.json")["engineering"] == "PENDING_FINAL", "HOLD_DATA", "tail19 decision engineering")
    seal = read_json(ctx.t / "pred/seal.json")
    require(len(seal["requests"]) == 19, "HOLD_DATA", "seal request count")
    for seq, digest in seal["requests"].items():
        require(sha_file(ctx.t / "requests" / f"{seq}.json") == digest, "HOLD_DATA", f"tail19 request {seq}")
    proto = read_json(ctx.h / "locks/protocol.json")
    for rel, info in proto["files"].items():
        require(sha_file(ctx.root / rel) == info["sha256"], "HOLD_DATA", f"tail19 locked source {rel}")
    models = read_json(ctx.l / "env/model_fingerprints.json")["files"]["illada"]
    observed = {p.name: {"size": p.stat().st_size, "sha256": sha_file(p)} for p in sorted(ctx.model.iterdir()) if p.is_file()}
    require(observed == models, "HOLD_ENV", "model fingerprint")
    ep = read_json(ctx.l / "locks/endpoints.json")["endpoints"]["FIX"]
    require(ep["tensors_digest"] == "b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57", "HOLD_DATA", "tensor digest")
    folder = ctx.root / ep["adapter_dir"]
    ok = read_json(folder.parent / "ADAPTER_OK.json")
    require(sha_file(folder / "adapter_model.safetensors") == ep["adapter_model_sha256"] == ok["adapter_model_sha256"], "HOLD_DATA", "adapter file")
    require(sha_file(folder.parent / "summary.json") == ok["summary_sha256"] and sha_file(folder.parent / "provenance.json") == ok["provenance_sha256"], "HOLD_DATA", "adapter references")
    checks = read_json(folder.parent / "summary.json")["checks"]
    require(checks["steps_174"] is True and checks["reload"] is True, "HOLD_DATA", "endpoint checks")
    return out


def compare_now(ctx) -> dict:
    before = read_json(ctx.o / "parents/before.json")
    changed, missing, mode = [], [], []
    for rel, info in before["materialized"].items():
        now = materialize(ctx.root, rel)
        if info["type"] == "missing":
            if now["type"] != "missing":
                changed.append(rel)
            continue
        if now["type"] == "missing":
            missing.append(rel)
        elif now.get("sha256") != info.get("sha256") or now.get("target") != info.get("target") or now.get("exec") != info.get("exec"):
            changed.append(rel)
    prot_now = protected_files(ctx.root)
    prot_added = sorted(set(prot_now) - set(before["protected"]))
    prot_removed = sorted(set(before["protected"]) - set(prot_now))
    prot_changed = sorted(k for k in set(prot_now) & set(before["protected"]) if prot_now[k].get("sha256") != before["protected"][k].get("sha256") or prot_now[k].get("exec") != before["protected"][k].get("exec"))
    diff = {"changed": changed, "missing": missing, "mode": mode, "protected_added": prot_added, "protected_removed": prot_removed, "protected_changed": prot_changed}
    require(not any(diff.values()), "HOLD_PARENT", f"parent changed: {diff}")
    return diff
