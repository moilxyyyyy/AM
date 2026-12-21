"""Copy sensitive tracked artifacts to the private root, then untrack them.

Prints only paths, counts, sizes, and SHA256. Does not print source text.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

REPO = Path("/data/lxy/agent_memory")
PACKAGE = REPO / "gmem_research"
PRIVATE = Path("/data/lxy/private_reviews/v3_pilot42_reaudit")
LEGACY = PRIVATE / "legacy"

# Paths relative to the repository root.
SENSITIVE = [
    "gmem_research/runs/v3_pilot42/reviews/outbox/fit-pilot-60",
    "gmem_research/runs/v3_pilot42/reviews/outbox/inner-dev",
    "gmem_research/runs/v3_pilot42/E0/audit.json",
    "gmem_research/runs/v3_pilot42/E0/views.jsonl",
    "gmem_research/runs/v3_pilot42/E0/evidence_L.jsonl",
    "gmem_research/runs/v3_pilot42/E1/multiwoz_ar.json",
    "gmem_research/runs/v3_pilot42/E1/multiwoz_illada.json",
    "gmem_research/runs/v3_pilot42/E1/multiwoz_dream.json",
    "gmem_research/runs/v3_pilot42/E1/multiwoz_ar.log",
    "gmem_research/runs/v3_pilot42/E1/multiwoz_illada.log",
    "gmem_research/runs/v3_pilot42/E1/multiwoz_dream.log",
    "gmem_research/runs/v3_pilot42/locks/validation_panel.json",
    "gmem_research/runs/e1_pilot42/E1/examples.jsonl",
    "gmem_research/runs/e1_pilot42/E1/examples_gold.jsonl",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def iter_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    return sorted(item for item in path.rglob("*") if item.is_file())


def copy_verified(src: Path, dst: Path) -> list[dict]:
    records = []
    if src.is_dir():
        dst.mkdir(parents=True, exist_ok=True)
    for file_path in iter_files(src):
        relative = file_path.name if src.is_file() else file_path.relative_to(src)
        target = dst if src.is_file() else dst / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file_path, target)
        src_sha = sha256_file(file_path)
        dst_sha = sha256_file(target)
        if file_path.stat().st_size != target.stat().st_size or src_sha != dst_sha:
            raise RuntimeError(f"copy mismatch: {file_path}")
        records.append(
            {
                "source": str(file_path.relative_to(REPO)),
                "bytes": file_path.stat().st_size,
                "sha256": src_sha,
            }
        )
    return records


def main() -> int:
    worktree = Path(
        subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "--show-toplevel"], text=True).strip()
    ).resolve()
    if PRIVATE.resolve().is_relative_to(worktree):
        raise SystemExit("private root is inside the git worktree")
    PRIVATE.mkdir(parents=True, exist_ok=True)
    os.chmod(PRIVATE, 0o700)
    os.chmod(PRIVATE.parent, 0o700)
    if stat.S_IMODE(PRIVATE.stat().st_mode) != 0o700:
        raise SystemExit("private root mode is not 0700")

    manifest = []
    for relative in SENSITIVE:
        src = REPO / relative
        if not src.exists():
            raise SystemExit(f"missing source: {relative}")
        dest = LEGACY / relative
        manifest.extend(copy_verified(src, dest))

    manifest_path = PRIVATE / "legacy_sha256.json"
    manifest_path.write_text(json.dumps({"files": manifest, "n": len(manifest)}, indent=2), encoding="utf-8")

    # Re-read and verify every copied file before touching the Git index.
    for record in manifest:
        copied = LEGACY / record["source"]
        if sha256_file(copied) != record["sha256"] or copied.stat().st_size != record["bytes"]:
            raise SystemExit(f"verification failed: {record['source']}")
        original = REPO / record["source"]
        if sha256_file(original) != record["sha256"]:
            raise SystemExit(f"source changed during copy: {record['source']}")

    tracked = subprocess.check_output(["git", "-C", str(REPO), "ls-files", "--", *SENSITIVE], text=True).splitlines()
    if tracked:
        subprocess.check_call(["git", "-C", str(REPO), "rm", "--cached", "-r", "--", *SENSITIVE])

    moved = []
    for relative in SENSITIVE:
        src = REPO / relative
        dest = PRIVATE / "migrated_worktree" / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.exists():
            shutil.move(str(src), str(dest))
            moved.append(relative)

    # Working copies must match the verified private backup.
    for record in manifest:
        moved_path = PRIVATE / "migrated_worktree" / record["source"]
        backup = LEGACY / record["source"]
        if not moved_path.is_file() or sha256_file(moved_path) != record["sha256"]:
            raise SystemExit(f"moved copy mismatch: {record['source']}")
        if sha256_file(backup) != record["sha256"]:
            raise SystemExit(f"backup changed: {record['source']}")

    remaining = subprocess.check_output(["git", "-C", str(REPO), "ls-files"], text=True).splitlines()
    still = [path for path in remaining if path in set(SENSITIVE) or path.startswith("gmem_research/runs/v3_pilot42/reviews/outbox/")]
    report = {
        "private_root_outside_worktree": True,
        "mode": "0700",
        "copied_files": len(manifest),
        "untracked": tracked,
        "moved": moved,
        "index_remaining_sensitive": still,
        "manifest_sha256": sha256_file(manifest_path),
    }
    out = PACKAGE / "runs" / "v3_pilot42_reaudit" / "privacy_migration.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("copied_files", "index_remaining_sensitive", "manifest_sha256")}, indent=2))
    print("untracked_count", len(tracked))
    return 0 if not still else 2


if __name__ == "__main__":
    raise SystemExit(main())
