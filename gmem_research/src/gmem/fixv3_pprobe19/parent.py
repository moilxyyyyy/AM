"""BASE-defined parent inventory and locked historical hashes."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

from gmem.fixv3_pprobe19.canonical import require, sha_file, write_json, read_json

BASE = "d14d3fdfa0d505917a0ac535e8cc175c24f7d7f4"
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
    "experiment_artifacts/ab_maskfix_b13/pred/raw/FIX-J.jsonl": "19424a3c1a10042bbb4ac25f273a12ce199ff8ab0c307af8a30433851083881f",
    "gmem_research/runs/ab_maskfix_b13/env/model_fingerprints.json": "2cedfb3b0cf14accecdb76912e422111a3247a1ac6657cf307dee6a2c2408dfb",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/ADAPTER_OK.json": "1707f263563ee8779725515c613f2b448cc481b898ee3104b24505bafb84903d",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/summary.json": "6057c57b34d8b9d29cd4c1802e8ab2a399a9fdf610039b4d2e3cfeae4df8f26d",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/provenance.json": "24783cfc0f8d6b3e6dc2d1ccf7dd945d17f92da6054d36caa54664a76f9acd00",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/metrics.jsonl": "f9e6bfd79e802fd026317b9e11aefb010161c791fa40c202780de740f7613a64",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_config.json": "f3ba2546e86867099abadd30d89515bc2945cb466522997b0c285dac59425ef6",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_model.safetensors": "ca9ba3692a67067714b1fa6f4bb00196ebc8a1e05b7ead865ea923093732aa5b",
    "CURSOR_TASK_FIXV3_FixedPositions19_v1.0.md": "5dd9e6fa6261bc5d7b645939f3ff5229d7c1ac6a20201c7e3738287d5bd0b917",
    "gmem_research/runs/fixv3_fixed_pos19_01/locks/protocol.json": "371b82941449ad30c9a87b6c524c1c69918370bdae3690e90193021311abfc67",
    "gmem_research/runs/fixv3_fixed_pos19_01/status.json": "b87ddc6ed7b1b0036389e9f5765a504630b3b13c0d349c4e9c3756e0684c0b74",
    "experiment_artifacts/fixv3_fixed_pos19_01/schedule/panel.jsonl": "e177e77f7041dd822de0f098a88da63e22bfb3d19601ff8795108dcb065a5242",
    "experiment_artifacts/fixv3_fixed_pos19_01/schedule/positions.jsonl": "7cdfbbe292ec659186213bde15c6f3febbab5dcfcb54e10dfd95576a724644b4",
    "experiment_artifacts/fixv3_fixed_pos19_01/pred/seal.json": "fe0668dce36c0e51e0df85a828fb7c8b24c207396cc48186419f8dd09e65def4",
    "experiment_artifacts/fixv3_fixed_pos19_01/pred/raw/Fixed-J0.jsonl": "48d2a64c3319366af70a8a49715bbe9752057f14dc09316bf4dc10694ee80c17",
    "experiment_artifacts/fixv3_fixed_pos19_01/pred/raw/Fixed-T1.jsonl": "38175b3b5ae8254b6cec9ee5a707515b4a1f3b4267255ef69a842990c8192a59",
    "gmem_research/audits/fixv3_fixed_pos19_01/replay_boundary_correction_01/replay_fixed.py": "d4176af171d5a1e866c654e83dfcc867bba6458f3cc932f9673405084fc09a5e",
    "gmem_research/audits/fixv3_fixed_pos19_01/replay_boundary_correction_01/supplemental_verify_pilot.json": "726451378582eb138ff8c519ef7a3e7409a2133778eeecdf6954a8d2a92c5685",
    "gmem_research/audits/fixv3_fixed_pos19_01/replay_boundary_correction_01/supplemental_verify_raw.json": "03f1f3995e54951085b933e08447e5ba6eece89c7a5abc97b74147274f6640dd",
    "gmem_research/audits/fixv3_fixed_pos19_01/replay_boundary_correction_01/supplemental_verify_final.json": "8e5074ef0f6f26bd94915f795c52950df03e3bdb646684024f88253c6c1710db",
    "gmem_research/audits/fixv3_fixed_pos19_01/replay_boundary_correction_01/delivery/manifest.sha256": "18851ce4d1242a8fe7dc9d1df20c1251d877fd09d6078bf22f7b67e793cf4acf",
    "gmem_research/audits/fixv3_fixed_pos19_01/replay_boundary_correction_01/delivery/FIXV3_FixedPositions19_Review_01.zip": "29581b85abd560a9d9ee943ca0e1edf475fc67ee6760e47f0ce07c13d2bdd3ee",
}
PROTECTED = (
    "experiment_artifacts/ab_maskfix_b13",
    "gmem_research/runs/ab_maskfix_b13",
    "experiment_artifacts/fixv3_tail19_01",
    "gmem_research/runs/fixv3_tail19_01",
    "gmem_research/audits/fixv3_tail19_01/parent_scope_correction_01",
    "experiment_artifacts/fixv3_fixed_pos19_01",
    "gmem_research/runs/fixv3_fixed_pos19_01",
    "gmem_research/audits/fixv3_fixed_pos19_01/replay_boundary_correction_01",
    "experiment_artifacts/fixv3_dingo_joint_01",
    "gmem_research/runs/fixv3_dingo_joint_01",
)


def git(root, *args) -> str:
    return subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args], check=True, capture_output=True, text=True).stdout


def git_bytes(root, *args) -> bytes:
    return subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args], check=True, capture_output=True).stdout


def base_tree(root) -> dict:
    raw = git_bytes(root, "ls-tree", "-r", "-z", BASE)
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
    require(stat.S_ISREG(st.st_mode), "HOLD_PARENT", rel)
    return {"type": "file", "sha256": sha_file(p), "exec": bool(st.st_mode & 0o111), "bytes": st.st_size, "mtime_ns": st.st_mtime_ns}


def protected_files(root) -> dict:
    files = {}
    for rel in PROTECTED:
        base = Path(root) / rel
        if not base.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in filenames:
                p = Path(dirpath) / name
                files[p.relative_to(root).as_posix()] = materialize(root, p.relative_to(root).as_posix())
    return files


def check_locked(paths) -> dict:
    out = {}
    for rel, want in LOCKED.items():
        got = sha_file(paths.root / rel)
        out[rel] = got
        require(got == want, "HOLD_DATA", rel)
    require(git(paths.root, "rev-parse", "HEAD^").strip() == "f6a1dfefe86d909d223837d3cc3eb99fd3a71cdc", "HOLD_DATA", "parent commit")
    require(git(paths.root, "rev-parse", "HEAD^^").strip() == "c5ce8680cfdb7114f4bc8f65221070106b3d9237", "HOLD_DATA", "grandparent")
    require(len(git(paths.root, "diff", "--name-only", "--no-renames", "c5ce8680cfdb7114f4bc8f65221070106b3d9237", "HEAD").splitlines()) == 96, "HOLD_DATA", "96 files")
    status = read_json(paths.o / "status.json")
    require(status["execution"] == "HOLD_REPLAY" and status["first_error"] == "HOLD_REPLAY: prefix seq 2 t 5", "HOLD_DATA", "fixed status")
    final = read_json(paths.a / "supplemental_verify_final.json")
    require(final["original_verify_pilot"] == "HOLD_REPLAY" and final["replay_boundary_correction"] == "PASS" and final["engineering"] == "SEALED_WITH_DOCUMENTED_CORRECTION", "HOLD_DATA", "correction receipt")
    require(final["verdict"] == "PERSISTENT_UNDER_FIXED_POSITIONS" and (final["S"], final["C"], final["L"]) == (2, 12, 0), "HOLD_DATA", "historical verdict")
    summary = read_json(paths.b / "train/FIX/summary.json")
    require(summary.get("status") == "ADAPTER_OK" and summary["checks"]["reload"] is True, "HOLD_DATA", "adapter summary")
    metrics = (paths.b / "train/FIX/metrics.jsonl").read_text(encoding="utf-8").splitlines()
    require(len([x for x in metrics if x]) == 174, "HOLD_DATA", "174 steps")
    models = read_json(paths.l / "env/model_fingerprints.json")["files"]["illada"]
    observed = {p.name: {"size": p.stat().st_size, "sha256": sha_file(p)} for p in sorted(paths.model.iterdir()) if p.is_file()}
    require(observed == models, "HOLD_ENV", "model fingerprint")
    # inventory_before: 19 files unchanged; attempts.jsonl may only append
    inv = read_json(paths.a / "inventory_before.json")
    require(len(inv) == 20, "HOLD_DATA", "inventory count")
    attempts = paths.o / "runtime/attempts.jsonl"
    prefix = None
    for rel, info in inv.items():
        data = (paths.root / rel).read_bytes()
        if rel.endswith("runtime/attempts.jsonl"):
            require(sha_file_bytes(data[: info["bytes"]]) == info["sha256"] and len(data) >= info["bytes"], "HOLD_DATA", "attempts prefix")
            prefix = info
        else:
            require(sha_file(paths.root / rel) == info["sha256"], "HOLD_DATA", rel)
    require(prefix is not None, "HOLD_DATA", "attempts inventory")
    return out


def sha_file_bytes(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def record_before(paths) -> dict:
    dest = paths.u / "parents"
    dest.mkdir(parents=True, exist_ok=True)
    before = dest / "before.json"
    if before.is_file():
        return read_json(before)
    tree = base_tree(paths.root)
    write_json(dest / "base_tree.json", tree)
    materialized = {rel: materialize(paths.root, rel) for rel in tree}
    missing = sorted(rel for rel, info in materialized.items() if info["type"] == "missing")
    require(missing in ([], [DELETED]), "HOLD_PARENT", f"missing {missing[:5]}")
    porcelain = [x.decode() for x in git_bytes(paths.root, "status", "--porcelain=v1", "-z").split(b"\0") if x]
    write_json(dest / "exceptions.json", {"porcelain": porcelain, "deleted": DELETED, "missing": not (paths.root / DELETED).exists()})
    doc = {"materialized": materialized, "protected": protected_files(paths.root)}
    write_json(before, doc)
    return doc


def compare_now(paths) -> dict:
    before = read_json(paths.u / "parents/before.json")
    changed, missing = [], []
    for rel, info in before["materialized"].items():
        now = materialize(paths.root, rel)
        if info["type"] == "missing":
            if now["type"] != "missing":
                changed.append(rel)
            continue
        if now["type"] == "missing":
            missing.append(rel)
        elif now.get("sha256") != info.get("sha256") or now.get("exec") != info.get("exec") or now.get("target") != info.get("target"):
            changed.append(rel)
    prot = protected_files(paths.root)
    added = sorted(set(prot) - set(before["protected"]))
    removed = sorted(set(before["protected"]) - set(prot))
    pchanged = sorted(k for k in set(prot) & set(before["protected"]) if prot[k].get("sha256") != before["protected"][k].get("sha256") or prot[k].get("exec") != before["protected"][k].get("exec"))
    diff = {"changed": changed, "missing": missing, "protected_added": added, "protected_removed": removed, "protected_changed": pchanged}
    require(not any(diff.values()), "HOLD_PARENT", str({k: v[:4] for k, v in diff.items()}))
    return diff
