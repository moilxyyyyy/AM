"""BASE parent inventory and locked historical hashes."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from gmem.fixv3_fo.io_safe import require, sha_file, write_json, read_json
from gmem.fixv3_fo.paths import BASE, DELETED

LOCKED = {
    "experiment_artifacts/ab_maskfix_12/source/qualification.jsonl": "eb6896accb4790d4e061475dc7c52b7cb51c2051fa26e7926e3b54ef3cfe3873",
    "experiment_artifacts/ab_maskfix_12/audit/masks.jsonl": "d753d37dda5bb1e9311ed32e7a3158531ad05b16ca6e3cd9c054b271e02aa05a",
    "experiment_artifacts/ab_maskfix_b13/freeze/train.jsonl": "ad22563b1a01be2c10d9c88f49940f27d0f62bbf0258a97c463b00e596883289",
    "experiment_artifacts/ab_maskfix_b13/freeze/fit_inputs.jsonl": "2e526631202ccf60d36771559b5a35262cbc9c029fc072319a1c9943ea516314",
    "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl": "7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0",
    "experiment_artifacts/ab_maskfix_b13/score/gold.jsonl": "8a46a1d53d1916d67b9f6fae2339d0c3499eb80b0d29b3201b709efa0d28b79c",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/exposures.jsonl": "e3ff90fbf344a902b40238668664df784300dbcb51622e9c2bc67e6c5e166135",
    "experiment_artifacts/ab_maskfix_b13/train/FIX/metrics.jsonl": "f9e6bfd79e802fd026317b9e11aefb010161c791fa40c202780de740f7613a64",
    "experiment_artifacts/ab_maskfix_b13/train/FIX4/summary.json": "272d88ddcee9a6fa30528b6644f481dfd8317a44b3db436aa2dc47955461e7bb",
    "gmem_research/runs/ab_maskfix_b13/freeze.json": "172964c6fe5a4f58e1a3d6e6ad188b21da7dd3c679224c9e7a4296b4222ae0ea",
    "gmem_research/runs/ab_maskfix_b13/locks/code.json": "391d1e4b817ca8b4d7ffa6040ba7d072095d8e5fa4980dc60193cc31aa023e40",
    "gmem_research/runs/ab_maskfix_b13/env/model_fingerprints.json": "2cedfb3b0cf14accecdb76912e422111a3247a1ac6657cf307dee6a2c2408dfb",
    "experiment_artifacts/fixv3_fixed_pos19_01/pred/seal.json": "fe0668dce36c0e51e0df85a828fb7c8b24c207396cc48186419f8dd09e65def4",
    "experiment_artifacts/fixv3_fixed_pos19_01/schedule/positions.jsonl": "7cdfbbe292ec659186213bde15c6f3febbab5dcfcb54e10dfd95576a724644b4",
    "gmem_research/runs/fixv3_p_probe19_01/locks/protocol.json": "edb987c7dc9d465876f214c2d9fb14dd6adcbe2224433d571b26e5858ee49e7d",
    "experiment_artifacts/fixv3_p_probe19_01/cpu/events.jsonl": "976f6f61eb27f99546302c5fcbf84663026126dfccb0c69abde045411a968ba0",
    "experiment_artifacts/fixv3_p_probe19_01/seal.json": "371702a2f70672af5ea49e5ccf61f4e7f01946ae8ec028c74d937d3c5cb1606e",
    "gmem_research/runs/fixv3_p_probe19_01/status.json": "de243ce460fa77e82fa01bec89d5f3103f34931bf3e6047bcf989e5122cf6c9e",
    "gmem_research/runs/fixv3_p_probe19_01/delivery/manifest.sha256": "529d6d8980bff67b2f732667d617b1ec15e57cb9d1ef91d3d4b4f9da7378c505",
    "gmem_research/runs/fixv3_p_probe19_01/delivery/FIXV3_PProbe19_Review_01.zip": "23ae753cb45fa57df9c059137eaa8de43ec35df45cb61bdebadbbd34a4a4fb48",
    "gmem_research/audits/fixv3_p_probe19_01/adapter_mount_correction_01/inventory_before.json": "87673fc2f06dad66ac611e1afd1537cb7149b7af6127d2fb9fd258d109765e84",
    "gmem_research/audits/fixv3_p_probe19_01/adapter_mount_correction_01/supplemental_verify_pilot.json": "35a7c8ec094358bcc83f3f9a64c545a30fbb24a30fcfcf24811a565b2b2ea1bc",
    "gmem_research/audits/fixv3_p_probe19_01/adapter_mount_correction_01/supplemental_verify_raw.json": "47bb5dfb0af8193c2a120f55a695143c2762d198a195b472cec37e37630c8157",
    "gmem_research/audits/fixv3_p_probe19_01/adapter_mount_correction_01/supplemental_verify_final.json": "e1ecf675d70d0ef76227dbaeaff6933cfa7b3aa0913f22292a15a7da4314c7de",
}


def git(root, *args) -> str:
    return subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args], check=True, capture_output=True, text=True).stdout


def check_locked(paths) -> dict:
    observed = {}
    for rel, want in LOCKED.items():
        got = sha_file(paths.root / rel)
        observed[rel] = got
        require(got == want, "HOLD_DATA", rel)
    code = read_json(paths.l / "locks/code.json")
    for rel, info in code["files"].items():
        require(sha_file(paths.root / rel) == info["sha256"], "HOLD_DATA", rel)
    models = read_json(paths.l / "env/model_fingerprints.json")["files"]["illada"]
    observed_models = {p.name: {"size": p.stat().st_size, "sha256": sha_file(p)} for p in sorted(paths.model.iterdir()) if p.is_file()}
    require(observed_models == models, "HOLD_ENV", "model fingerprint")
    return observed


def snapshot_base(paths) -> dict:
    dest = paths.o / "parents"
    dest.mkdir(parents=True, exist_ok=True)
    before = dest / "before.json"
    if before.is_file():
        return read_json(before)
    initial = paths.w / "base_tree_initial.json"
    require(initial.is_file(), "HOLD_PARENT", "initial snapshot missing")
    doc = json.loads(initial.read_text())
    require(doc["n"] == 3596, "HOLD_PARENT", "base count")
    write_json(dest / "base_tree.json", {"base": BASE, "n": doc["n"]})
    missing = [e["path"] for e in doc["entries"] if e["type"] == "missing"]
    require(missing in ([], [DELETED]), "HOLD_PARENT", f"missing {missing}")
    write_json(dest / "exceptions.json", {"deleted": DELETED, "missing": missing})
    write_json(before, {"entries": doc["entries"]})
    return read_json(before)


def compare_now(paths) -> dict:
    before = read_json(paths.o / "parents/before.json")
    changed, missing = [], []
    for rec in before["entries"]:
        p = paths.root / rec["path"]
        if rec["type"] == "missing":
            if p.exists() or p.is_symlink():
                changed.append(rec["path"])
            continue
        if not p.exists() and not p.is_symlink():
            missing.append(rec["path"])
            continue
        if rec["type"] == "link":
            if not p.is_symlink() or os.readlink(p) != rec["target"]:
                changed.append(rec["path"])
        elif sha_file(p) != rec["sha256"]:
            changed.append(rec["path"])
    diff = {"changed": changed, "missing": missing}
    require(not changed and not missing, "HOLD_PARENT", str(diff))
    return diff
