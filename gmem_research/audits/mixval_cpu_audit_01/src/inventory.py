"""Identity checks for Git objects, ZIP members, manifests and FO closeout files."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import zipfile
from pathlib import Path

from findings import Findings, read_json, sha256_file

ZIP_SHA = "01e8527208b231d317a9d34da616074b8eaaba18dabb0057c399d7f07d6a91ec"
MANIFEST_SHA = "36ad3ac8567dd270799bfececbf3782977884330073c27743351dce3145387ad"
FO_ZIP = "f774cc99684eddef9c195b48328fd056dd2fc660379b89f4cc33ef8ff0cf7197"


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True)


def git_blob(root: Path, rev: str, path: str) -> tuple[str, str] | None:
    try:
        meta = subprocess.check_output(["git", "-C", str(root), "ls-tree", rev, "--", path], text=True).strip()
    except subprocess.CalledProcessError:
        return None
    if not meta:
        return None
    mode, _kind, oid = meta.split()[:3]
    return mode, oid


def check_zip(zip_path: Path, findings: Findings, relative: str) -> dict:
    info = {"path": relative, "exists": zip_path.is_file()}
    if not zip_path.is_file():
        findings.add("ZIP_MEMBER", "identity", relative_path=relative, expected=ZIP_SHA, observed=None)
        return info
    sha = sha256_file(zip_path)
    info["sha256"] = sha
    if sha != ZIP_SHA:
        findings.add("ZIP_MEMBER", "identity", relative_path=relative, field="sha256", expected=ZIP_SHA, observed=sha)
    try:
        with zipfile.ZipFile(zip_path) as handle:
            names = handle.namelist()
            info["members"] = len(names)
            if len(names) != len(set(names)):
                findings.add("ZIP_DUP", "identity", relative_path=relative, expected="unique", observed=len(names) - len(set(names)))
            for item in handle.infolist():
                if item.filename.startswith("/") or ".." in Path(item.filename).parts:
                    findings.add("ZIP_MEMBER", "identity", relative_path=relative, field="path", expected="safe", observed=item.filename)
                mode = (item.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    findings.add("ZIP_MEMBER", "identity", relative_path=relative, field="symlink", expected=False, observed=item.filename)
                try:
                    handle.read(item.filename)
                except Exception as exc:  # CRC
                    findings.add("ZIP_MEMBER", "identity", relative_path=relative, field="crc", expected="ok", observed=repr(exc))
            info["names"] = names
    except zipfile.BadZipFile as exc:
        findings.add("ZIP_MEMBER", "identity", relative_path=relative, expected="zip", observed=repr(exc))
    return info


def check_manifest(manifest: Path, zip_path: Path, root: Path, base: str, findings: Findings) -> dict:
    if not manifest.is_file():
        findings.add("INVENTORY_LINK", "identity", relative_path="O/delivery/manifest.sha256", expected=MANIFEST_SHA, observed=None)
        return {"n": 0}
    sha = sha256_file(manifest)
    if sha != MANIFEST_SHA:
        findings.add("INVENTORY_LINK", "identity", relative_path="O/delivery/manifest.sha256", field="sha256", expected=MANIFEST_SHA, observed=sha)
    rows = []
    for line_no, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        digest, path = line.split("  ", 1)
        rows.append((digest, path, line_no))
    if len(rows) != 451:
        findings.add("INVENTORY_LINK", "identity", relative_path="O/delivery/manifest.sha256", field="n", expected=451, observed=len(rows))
    zip_bytes = {}
    if zip_path.is_file():
        with zipfile.ZipFile(zip_path) as handle:
            for name in handle.namelist():
                zip_bytes[name] = hashlib.sha256(handle.read(name)).hexdigest()
            man_name = "gmem_research/runs/fixv3_mix_value_only_01/delivery/manifest.sha256"
            if man_name not in zip_bytes:
                findings.add("ZIP_MEMBER", "identity", relative_path="O/delivery/MIXVAL_Review_01.zip", field="manifest", expected=man_name, observed=None)
            elif zip_bytes[man_name] != sha:
                findings.add("ZIP_MEMBER", "identity", relative_path=man_name, expected=sha, observed=zip_bytes[man_name])
    mismatches = []
    for digest, path, line_no in rows:
        full = root / path
        work = sha256_file(full) if full.is_file() else None
        blob = git_blob(root, base, path)
        git_sha = None
        if blob:
            data = subprocess.check_output(["git", "-C", str(root), "cat-file", "-p", blob[1]])
            git_sha = hashlib.sha256(data).hexdigest()
        zsha = zip_bytes.get(path)
        if work != digest or git_sha != digest or (zsha is not None and zsha != digest):
            mismatches.append(path)
            findings.add("INVENTORY_LINK", "identity", relative_path=path, line=line_no, expected=digest, observed={"work": work, "git": git_sha, "zip": zsha})
    return {"n": len(rows), "sha256": sha, "mismatches": mismatches}


def check_inventory_tsv(path: Path, manifest_rows: list[tuple[str, str]], findings: Findings) -> dict:
    if not path.is_file():
        findings.add("INVENTORY_LINK", "identity", relative_path="O/delivery/artifact_inventory.tsv", expected="tsv", observed=None)
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    body = [line.split("\t") for line in lines[1:] if line.strip()]
    man = {path_: digest for digest, path_ in manifest_rows}
    missing = []
    for parts in body:
        if len(parts) < 2:
            continue
        rel, digest = parts[0], parts[1]
        if rel in man and man[rel] != digest:
            findings.add("INVENTORY_LINK", "identity", relative_path=rel, field="inventory", expected=man[rel], observed=digest)
        if rel not in man and not rel.endswith("manifest.sha256"):
            missing.append(rel)
    return {"rows": len(body), "extra_vs_manifest": missing}


def check_fo_closeout(audit_dir: Path, findings: Findings) -> dict:
    expected = ["CLOSEOUT.md", "decision.json", "endpoints.json", "gaps.json", "metrics.json", "train.json", "verifier_stdout.json", "seal.json"]
    present = sorted(p.name for p in audit_dir.iterdir() if p.is_file()) if audit_dir.is_dir() else []
    for name in expected:
        if name not in present:
            findings.add("EMPTY_EVIDENCE", "identity", relative_path=f"P/audits/fixv3_mix_value_only_01/fo_closeout/{name}", expected=name, observed=None)
    seal = read_json(audit_dir / "seal.json") if (audit_dir / "seal.json").is_file() else {}
    if seal.get("files") == ["CLOSEOUT.md", "decision.json", "endpoints.json", "gaps.json", "metrics.json", "train.json", "verifier_stdout.json"] or set(seal.get("files") or []) <= set(expected):
        findings.add("EMPTY_EVIDENCE", "governance", relative_path="P/audits/fixv3_mix_value_only_01/fo_closeout/seal.json", field="files", expected="path+sha bindings", observed=seal.get("files"), severity="WARN")
    train = read_json(audit_dir / "train.json") if (audit_dir / "train.json").is_file() else {}
    metrics = read_json(audit_dir / "metrics.json") if (audit_dir / "metrics.json").is_file() else {}
    return {"files": present, "train": train, "metrics": metrics, "seal": seal}


def snapshot_protected(root: Path, paths: list[Path]) -> list[dict]:
    rows = []
    for path in paths:
        if not path.exists():
            rows.append({"path": str(path), "exists": False})
            continue
        if path.is_file():
            rows.append({"path": str(path), "exists": True, "size": path.stat().st_size, "sha256": sha256_file(path), "mode": oct(path.stat().st_mode)})
    return rows
