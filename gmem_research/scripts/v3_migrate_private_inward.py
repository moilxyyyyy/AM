"""Copy historical private review data into the project experiment_artifacts root."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from pathlib import Path

SOURCE = Path("/data/lxy/private_reviews/v3_pilot42_reaudit")
DEST = Path("/data/lxy/agent_memory/experiment_artifacts/v3_pilot42_reaudit")
BACKUP = Path("/data/lxy/agent_memory/experiment_artifacts/_migration_backup/v3_pilot42_reaudit_from_external")
MANIFEST = Path("/data/lxy/agent_memory/gmem_research/runs/v3_pilot42_reaudit_private01/privacy_inward_migration.json")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inventory(root: Path) -> dict:
    files = []
    links = []
    if not root.exists():
        return {"exists": False, "files": [], "links": [], "count": 0}
    for path in sorted(root.rglob("*")):
        rel = str(path.relative_to(root))
        if path.is_symlink():
            links.append({"rel": rel, "target": os.readlink(path)})
            continue
        if path.is_file():
            files.append({"rel": rel, "size": path.stat().st_size, "sha256": sha256_file(path)})
    return {"exists": True, "files": files, "links": links, "count": len(files)}


def chmod_tree(root: Path) -> None:
    os.chmod(root, 0o700)
    for path in root.rglob("*"):
        if path.is_dir() and not path.is_symlink():
            os.chmod(path, 0o700)


def compare(src: dict, dst: dict) -> dict:
    src_map = {item["rel"]: item for item in src["files"]}
    dst_map = {item["rel"]: item for item in dst["files"]}
    missing = sorted(set(src_map) - set(dst_map))
    extra = sorted(set(dst_map) - set(src_map))
    mismatch = []
    for rel, item in src_map.items():
        other = dst_map.get(rel)
        if other and (other["sha256"] != item["sha256"] or other["size"] != item["size"]):
            mismatch.append(rel)
    return {
        "source_count": src["count"],
        "dest_count": dst["count"],
        "missing": missing,
        "extra": extra,
        "mismatch": mismatch,
        "ok": not missing and not extra and not mismatch and src["count"] == dst["count"],
    }


def main() -> int:
    report = {
        "source": str(SOURCE),
        "dest": str(DEST),
        "backup": str(BACKUP),
        "conflicts": [],
        "source_links": [],
        "dest_preexisting": DEST.exists(),
    }
    if not SOURCE.is_dir():
        report["status"] = "BLOCKED"
        report["reason"] = "source private root is missing"
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2
    src_inv = inventory(SOURCE)
    report["source_links"] = src_inv["links"]
    if src_inv["links"]:
        report["status"] = "BLOCKED"
        report["reason"] = "source contains symlinks"
        report["conflicts"] = src_inv["links"]
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps({k: report[k] for k in report if k != "source_links"}, indent=2))
        return 2
    DEST.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(DEST.parent, 0o700)
    if DEST.exists():
        dst_inv = inventory(DEST)
        checked = compare(src_inv, dst_inv)
        if not checked["ok"]:
            report["status"] = "BLOCKED"
            report["reason"] = "destination exists and differs from source"
            report["compare"] = {k: checked[k] for k in checked if k not in {"missing", "extra", "mismatch"}}
            report["conflicts"] = {
                "missing_count": len(checked["missing"]),
                "extra_count": len(checked["extra"]),
                "mismatch_count": len(checked["mismatch"]),
            }
            MANIFEST.parent.mkdir(parents=True, exist_ok=True)
            MANIFEST.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report, indent=2))
            return 2
    else:
        shutil.copytree(SOURCE, DEST, symlinks=False)
    chmod_tree(DEST)
    dst_inv = inventory(DEST)
    checked = compare(src_inv, dst_inv)
    report["compare"] = {
        "source_count": checked["source_count"],
        "dest_count": checked["dest_count"],
        "ok": checked["ok"],
        "missing_count": len(checked["missing"]),
        "extra_count": len(checked["extra"]),
        "mismatch_count": len(checked["mismatch"]),
    }
    report["dest_mode"] = oct(stat.S_IMODE(DEST.stat().st_mode))
    report["parent_mode"] = oct(stat.S_IMODE(DEST.parent.stat().st_mode))
    if not checked["ok"] or stat.S_IMODE(DEST.stat().st_mode) != 0o700:
        report["status"] = "BLOCKED"
        report["reason"] = "post-copy verification failed"
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2
    BACKUP.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(BACKUP.parent, 0o700)
    if SOURCE.exists() and not BACKUP.exists():
        shutil.move(str(SOURCE), str(BACKUP))
        chmod_tree(BACKUP)
        report["source_moved_to_backup"] = True
    else:
        report["source_moved_to_backup"] = BACKUP.exists()
    report["status"] = "DONE"
    report["file_sha256"] = {item["rel"]: item["sha256"] for item in dst_inv["files"]}
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    # Public manifest keeps counts and hashes, not file contents.
    public = {key: value for key, value in report.items() if key != "file_sha256"}
    public["file_sha256_count"] = len(report["file_sha256"])
    public["manifest_sha256"] = hashlib.sha256(json.dumps(report["file_sha256"], sort_keys=True).encode("utf-8")).hexdigest()
    MANIFEST.write_text(json.dumps(public, indent=2), encoding="utf-8")
    print(json.dumps(public, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
