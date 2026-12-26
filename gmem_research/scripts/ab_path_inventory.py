"""Byte-level inventory for the private_reviews -> experiment_artifacts rename.

Only file metadata and integrity digests are collected. File contents are never
parsed. Subcommands:

  snapshot <out.json>            record the tree before the rename
  compare  <snap.json> <out.json> compare the renamed tree against the snapshot
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
OLD = "private_reviews"
NEW = "experiment_artifacts"
BASE_COMMIT = "093778fa565b99d3c44a0d8d14fcee567af55a5e"
NEW_RUN_PREFIX = NEW + "/ab_maskfix_12/"


def old_reference_exceptions() -> list[dict]:
    """Files outside the artifact tree that still mention the old name, with the reason."""
    out = subprocess.run(["git", "-C", str(ROOT), "-c", "core.quotePath=false", "grep", "-l", "--untracked", "-E", "private_reviews|gmem_ab_private", "--", ":!experiment_artifacts", ":!gmem_research/runs/ab_maskfix_12"], capture_output=True, text=True).stdout.split("\n")
    reasons = (
        ("CURSOR_TASK_DLM_Memory_AB_MaskFix", "本轮任务书：固定提交内历史路径与迁移说明"),
        ("CURSOR_TASK_DLM_Generative_Memory_v3.2.md", "正式 v3.2 任务书，只读"),
        ("gmem_research/document/", "历史归档文档"),
        ("gmem_research/runs/", "已封存的历史运行记录、锁与脚本，保持原位只读"),
        ("Save_temporarily/", "历史审核记录内嵌路径"),
        ("private_root.py", "旧前缀映射代码与旧键别名 private_reviews_root"),
        ("configs/v3/", "旧键别名 private_reviews_root，值指向新根"),
        ("test", "迁移测试或旧键别名测试"),
        ("ab_path_inventory.py", "迁移清单脚本"),
        ("decision_v3.py", "旧键名作为缺失项标签"),
        ("v3_migrate_private", "历史一次性迁移脚本，引用仓库外旧根 /data/lxy/private_reviews"),
        ("src/gmem/ab/", "固定提交内的历史相对路径，或旧键兼容读取"),
        ("HANDOFF.md", "改名说明"),
    )
    return [{"path": p, "reason": next((r for key, r in reasons if key in p), "未分类")} for p in sorted(out) if p]


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(ROOT), "-c", "core.quotePath=false", *args], text=True)


def zlist(*args: str) -> list[str]:
    return [item for item in git(*args).split("\0") if item]


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tree_entries(rev: str, prefix: str) -> dict[str, tuple[str, str]]:
    out = {}
    for item in zlist("ls-tree", "-r", "-z", "--full-tree", rev, "--", prefix):
        meta, path = item.split("\t", 1)
        mode, _kind, oid = meta.split()
        out[path] = (mode, oid)
    return out


def walk(prefix: str) -> dict[str, dict]:
    tracked = {}
    for item in zlist("ls-files", "-s", "-z", "--", prefix):
        meta, path = item.split("\t", 1)
        mode, oid, _stage = meta.split()
        tracked[path] = (mode, oid)
    untracked = set(zlist("ls-files", "-o", "--exclude-standard", "-z", "--", prefix))
    ignored = set(zlist("ls-files", "-o", "-i", "--exclude-standard", "-z", "--", prefix))
    rows = {}
    base = ROOT / prefix
    if not base.exists():
        return rows
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            if path.is_symlink():
                raise SystemExit(f"symlink found, refusing to continue: {path}")
        for name in filenames:
            path = Path(dirpath) / name
            rel = path.relative_to(ROOT).as_posix()
            data = path.read_bytes()
            fs_mode = "100755" if path.stat().st_mode & stat.S_IXUSR else "100644"
            state = "tracked" if rel in tracked else "untracked" if rel in untracked else "ignored" if rel in ignored else "unknown"
            rows[rel] = {
                "mode": tracked.get(rel, (fs_mode, None))[0],
                "size": len(data),
                "blob": blob_id(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "state": state,
                "index_blob": tracked.get(rel, (None, None))[1],
            }
    missing = sorted(set(tracked) - set(rows))
    if missing:
        raise SystemExit(f"tracked files missing from the work tree: {missing[:5]}")
    return rows


def snapshot(out: Path) -> None:
    if (ROOT / NEW).exists():
        raise SystemExit(f"{NEW} already exists; resolve manually instead of overwriting")
    payload = {
        "root": str(ROOT),
        "branch": git("branch", "--show-current").strip(),
        "head": git("rev-parse", "HEAD").strip(),
        "base_commit": BASE_COMMIT,
        "status_porcelain": git("status", "--porcelain=v1", "-uall").splitlines(),
        "staged": git("diff", "--cached", "--name-status").splitlines(),
        "remotes": git("remote", "-v").splitlines(),
        "empty_dirs": sorted(
            Path(d).relative_to(ROOT).as_posix()
            for d, sub, files in os.walk(ROOT / OLD)
            if not sub and not files
        ),
        "files": walk(OLD),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    states = {}
    for row in payload["files"].values():
        states[row["state"]] = states.get(row["state"], 0) + 1
    print(json.dumps({"files": len(payload["files"]), "states": states, "empty_dirs": len(payload["empty_dirs"])}))


def compare(snap_path: Path, out: Path) -> None:
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    base = tree_entries(BASE_COMMIT, OLD)
    after = walk(NEW)
    mapped = []
    conflicts = []
    differences = []
    for old_path, row in sorted(snap["files"].items()):
        new_path = NEW + old_path[len(OLD):]
        now = after.get(new_path)
        record = {
            "old_path": old_path,
            "new_path": new_path,
            "mode": row["mode"],
            "size": row["size"],
            "blob": row["blob"],
            "sha256": row["sha256"],
            "state_before": row["state"],
            "base_093778f_blob": base.get(old_path, (None, None))[1],
            "base_093778f_mode": base.get(old_path, (None, None))[0],
        }
        record["identical"] = bool(now) and now["blob"] == row["blob"] and now["mode"] == row["mode"]
        if not record["identical"]:
            differences.append(old_path)
        if row["state"] == "tracked" and record["base_093778f_blob"] != row["blob"]:
            record["local_difference_vs_base"] = True
        mapped.append(record)
    extra = sorted(p for p in set(after) - {NEW + path[len(OLD):] for path in snap["files"]} if not p.startswith(NEW_RUN_PREFIX))
    missing_base = sorted(set(base) - set(snap["files"]))
    payload = {
        "from": OLD,
        "to": NEW,
        "base_commit": BASE_COMMIT,
        "pre_migration": {key: snap[key] for key in ("branch", "head", "status_porcelain", "staged", "remotes", "empty_dirs")},
        "method": "git mv private_reviews experiment_artifacts (directory rename, untracked files move with it)",
        "counts": {
            "files_before": len(snap["files"]),
            "tracked_before": sum(1 for r in snap["files"].values() if r["state"] == "tracked"),
            "untracked_before": sum(1 for r in snap["files"].values() if r["state"] == "untracked"),
            "ignored_before": sum(1 for r in snap["files"].values() if r["state"] == "ignored"),
            "base_093778f_entries": len(base),
            "identical_after": sum(1 for r in mapped if r["identical"]),
        },
        "old_tree_exists_after": (ROOT / OLD).exists(),
        "differences": differences,
        "conflicts": conflicts,
        "extra_in_new_tree": extra,
        "base_entries_missing_from_snapshot": missing_base,
        "old_reference_exceptions": old_reference_exceptions(),
        "external_old_root_untouched": "/data/lxy/private_reviews（正式轨道更早的仓库外旧根，非本轮产物）",
        "merge_note": "只有旧树存在，未发生两树合并；脚本在新树已存在时拒绝运行",
        "files": mapped,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({**payload["counts"], "differences": len(differences), "extra": len(extra), "missing_base": len(missing_base), "old_exists": payload["old_tree_exists_after"]}))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "snapshot":
        snapshot(Path(sys.argv[2]))
    elif len(sys.argv) == 4 and sys.argv[1] == "compare":
        compare(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise SystemExit(__doc__)
