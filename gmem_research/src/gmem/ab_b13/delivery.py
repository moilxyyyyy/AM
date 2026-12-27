"""Inventory, review ZIP and manifest (§15). Blind material is deferred until review is sealed."""

from __future__ import annotations

import csv
import io
import os
import zipfile
from pathlib import Path

from gmem.ab_b13.util import git, now, read_json, require, sha_bytes, sha_file, write_json

FINAL_ZIP = "B13_Review_Package.zip"
# Relative to DATA / OUT: anything that could unblind reviewers while review is open.
DEFERRED_DATA = ("pred/", "maps/", "score/", "review/", "reviewer_registry")
DEFERRED_OUT = ("structural.json", "eval/", "runtime/B2/")


def review_open(ctx) -> bool:
    seal = ctx.data / "pred" / "seal.json"
    merged = ctx.data / "score" / "merged.jsonl"
    return (seal.is_file() or (ctx.data / "pred" / "raw").is_dir()) and not merged.is_file()


def classify(ctx, path: Path, open_review: bool) -> tuple[str, str]:
    name = path.name
    if name.endswith((".pt", ".safetensors")):
        return "EXCLUDE", "模型权重/断点：本地保留，记录摘要"
    if "__pycache__" in path.parts or name.endswith((".tmp", ".lock", ".pyc")):
        return "EXCLUDE", "缓存/锁文件"
    if path.is_relative_to(ctx.data):
        rel = path.relative_to(ctx.data).as_posix()
        if open_review and rel.startswith(DEFERRED_DATA):
            return "DEFER_UNTIL_SEALED", "盲评未结束：可能揭盲"
    if path.is_relative_to(ctx.out):
        rel = path.relative_to(ctx.out).as_posix()
        if open_review and rel.startswith(DEFERRED_OUT):
            return "DEFER_UNTIL_SEALED", "盲评未结束：可能揭盲"
    return "INCLUDE", "本轮应归档工件"


def payload_files(ctx) -> list[Path]:
    files = []
    for base in (ctx.out, ctx.data):
        files += [p for p in sorted(base.rglob("*")) if p.is_file()]
    code = git(ctx.root, "ls-files", "-z", "--", "gmem_research/src/gmem/ab_b13", "gmem_research/tests/ab_b13", "gmem_research/prompts/ab", "gmem_research/configs/ab/maskfix_b13.yaml", "CURSOR_TASK_DLM_Memory_AB_MaskFix_AIReview_v1.3.md")
    files += [ctx.root / p for p in code.split("\0") if p]
    return files


def check_package(ctx, inventory_path: Path, manifest_path: Path) -> None:
    """Omissions, changed bytes and blind material in a progress package are failures."""
    rows = list(csv.DictReader(io.StringIO(inventory_path.read_text(encoding="utf-8")), delimiter="\t"))
    listed = {r["path"] for r in rows}
    manifest = dict(reversed(line.split("  ", 1)) for line in manifest_path.read_text(encoding="utf-8").splitlines())
    open_review = review_open(ctx)
    delivery_dir = ctx.out / "delivery"
    for path in payload_files(ctx):
        rel = path.relative_to(ctx.root).as_posix()
        if path.parent == delivery_dir or path.is_relative_to(ctx.out / "logs") or rel in listed:
            continue
        require(False, "HOLD_DELIVERY", f"not in inventory: {rel}")
    for r in rows:
        if r["handling"] == "INCLUDE":
            require(r["path"] in manifest and manifest[r["path"]] == r["sha256"] == sha_file(ctx.root / r["path"]), "HOLD_DELIVERY", f"manifest omits or differs: {r['path']}")
        else:
            require(r["path"] not in manifest, "HOLD_DELIVERY", f"excluded file in manifest: {r['path']}")
        if open_review and r["handling"] == "INCLUDE":
            require(classify(ctx, ctx.root / r["path"], True)[0] == "INCLUDE", "HOLD_DELIVERY", f"blind material in package: {r['path']}")


def check_package(ctx, inventory_path: Path, manifest_path: Path) -> None:
    """Omissions, changed bytes and blind material in a progress package are failures."""
    rows = list(csv.DictReader(io.StringIO(inventory_path.read_text(encoding="utf-8")), delimiter="\t"))
    listed = {r["path"] for r in rows}
    manifest = dict(reversed(line.split("  ", 1)) for line in manifest_path.read_text(encoding="utf-8").splitlines())
    open_review = review_open(ctx)
    delivery_dir = ctx.out / "delivery"
    for path in payload_files(ctx):
        rel = path.relative_to(ctx.root).as_posix()
        if path.parent == delivery_dir or path.is_relative_to(ctx.out / "logs") or rel in listed:
            continue
        require(False, "HOLD_DELIVERY", f"not in inventory: {rel}")
    for r in rows:
        if r["handling"] == "INCLUDE":
            require(r["path"] in manifest and manifest[r["path"]] == r["sha256"] == sha_file(ctx.root / r["path"]), "HOLD_DELIVERY", f"manifest omits or differs: {r['path']}")
        else:
            require(r["path"] not in manifest, "HOLD_DELIVERY", f"excluded file in manifest: {r['path']}")
        if open_review and r["handling"] == "INCLUDE":
            require(classify(ctx, ctx.root / r["path"], True)[0] == "INCLUDE", "HOLD_DELIVERY", f"blind material in package: {r['path']}")


def next_progress_number(ctx) -> int:
    existing = sorted((ctx.out / "delivery").glob("B13_Review_Package_progress_*.zip"))
    return len(existing) + 1


def deliver(ctx) -> dict:
    delivery = ctx.out / "delivery"
    delivery.mkdir(parents=True, exist_ok=True)
    open_review = review_open(ctx)
    status = read_json(ctx.out / "status.json") if (ctx.out / "status.json").is_file() else {}
    final = status.get("execution") == "COMPLETE" and not open_review
    zip_name = FINAL_ZIP if final else f"B13_Review_Package_progress_{next_progress_number(ctx):02d}.zip"
    suffix = "" if final else "_" + zip_name.rsplit("_", 1)[1].removesuffix(".zip")
    inventory_path = delivery / f"artifact_inventory{suffix}.tsv"
    manifest_path = delivery / f"manifest{suffix}.sha256"
    own = {inventory_path, manifest_path, delivery / zip_name, delivery / f"{zip_name}.sha256"}
    rows = []
    for path in payload_files(ctx):
        if path in own or (path.parent == delivery and path.name.startswith(("artifact_inventory", "manifest", "B13_Review_Package"))):
            continue
        handling, reason = classify(ctx, path, open_review)
        rel = path.relative_to(ctx.root).as_posix()
        category = "data" if path.is_relative_to(ctx.data) else "out" if path.is_relative_to(ctx.out) else "code"
        digest = sha_file(path) if handling != "DEFER_UNTIL_SEALED" else ""
        rows.append({"path": rel, "category": category, "bytes": path.stat().st_size, "sha256": digest, "mode": "100755" if os.access(path, os.X_OK) else "100644", "handling": handling, "reason": reason})
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=["path", "category", "bytes", "sha256", "mode", "handling", "reason"], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    inventory_path.write_text(buffer.getvalue(), encoding="utf-8")

    included = [r for r in rows if r["handling"] == "INCLUDE"]
    small = [r for r in included if r["bytes"] < 2_000_000]
    with zipfile.ZipFile(delivery / zip_name, "w", zipfile.ZIP_DEFLATED) as handle:
        for r in small:
            handle.write(ctx.root / r["path"], r["path"])
        handle.writestr("README_PACKAGE.txt", "Progress package. Large per-row files are referenced by relative path and SHA256 in the inventory (same commit).\n")
    with zipfile.ZipFile(delivery / zip_name) as handle:
        require(handle.testzip() is None, "HOLD_DELIVERY", "zip is corrupt")
        for r in small:
            require(sha_bytes(handle.read(r["path"])) == r["sha256"], "HOLD_DELIVERY", f"zip member differs: {r['path']}")
    zip_sha = sha_file(delivery / zip_name)
    (delivery / f"{zip_name}.sha256").write_text(f"{zip_sha}  {zip_name}\n", encoding="utf-8")
    covered = [ctx.root / r["path"] for r in included] + [inventory_path, delivery / zip_name, delivery / f"{zip_name}.sha256"]
    manifest_path.write_text("".join(f"{sha_file(p)}  {p.relative_to(ctx.root).as_posix()}\n" for p in covered), encoding="utf-8")
    check_package(ctx, inventory_path, manifest_path)
    check_package(ctx, inventory_path, manifest_path)
    counts: dict = {}
    for r in rows:
        counts[r["handling"]] = counts.get(r["handling"], 0) + 1
    result = {
        "zip": (delivery / zip_name).relative_to(ctx.root).as_posix(), "zip_sha256": zip_sha, "inventory": inventory_path.relative_to(ctx.root).as_posix(),
        "manifest": manifest_path.relative_to(ctx.root).as_posix(), "counts": counts, "review_open": open_review, "at": now(),
    }
    return result
