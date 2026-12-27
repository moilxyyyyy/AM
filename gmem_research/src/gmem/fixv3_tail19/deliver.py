"""Incremental review package. Delivery files themselves are not package members."""

from __future__ import annotations

import os
import zipfile
from pathlib import Path

from gmem.fixv3_tail19.util import require, sha_file, write_text

ZIP_NAME = "FIXV3_Tail19_Review_01.zip"


def members(ctx) -> list[Path]:
    roots = [
        ctx.pkg / "src" / "gmem" / "fixv3_tail19",
        ctx.pkg / "tests" / "fixv3_tail19",
        ctx.pkg / "configs" / "ab" / "fixv3_tail19.yaml",
        ctx.pkg / "configs" / "ab" / "tail19.csv",
        ctx.root / "CURSOR_TASK_FIXV3_CPU_Errata_Tail19_v1.0.md",
        ctx.root / "CURSOR_START_FIXV3_Tail19_v1.0.txt",
        ctx.o,
        ctx.d,
    ]
    out = []
    for root in roots:
        if root.is_file():
            out.append(root)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d != "__pycache__" and d != "delivery"]
            for name in filenames:
                p = Path(dirpath) / name
                if p.suffix in {".pyc", ".pyo"}:
                    continue
                out.append(p)
    return sorted(out, key=lambda p: p.relative_to(ctx.root).as_posix())


def build(ctx) -> dict:
    delivery = ctx.o / "delivery"
    delivery.mkdir(parents=True, exist_ok=True)
    files = members(ctx)
    lines = ["path\tbytes\tsha256\tmode\tcategory\thandling\treason"]
    manifest = []
    for p in files:
        rel = p.relative_to(ctx.root).as_posix()
        mode = "100755" if os.access(p, os.X_OK) else "100644"
        digest = sha_file(p)
        lines.append(f"{rel}\t{p.stat().st_size}\t{digest}\t{mode}\tpayload\tINCLUDE\t本轮工件")
        manifest.append(f"{digest}  {rel}")
    for rel, reason in ((".local_runs/fixv3_tail19_01/", "隔离缓存与运行回执不入库"), ("models/", "基座模型不入库"),
                        ("experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_model.safetensors", "权重不入库")):
        lines.append(f"{rel}\t\t\t\texcluded\tEXCLUDE\t{reason}")
    inv = delivery / "artifact_inventory.tsv"
    write_text(inv, "\n".join(lines) + "\n")
    manifest.append(f"{sha_file(inv)}  {inv.relative_to(ctx.root).as_posix()}")
    man = delivery / "manifest.sha256"
    write_text(man, "\n".join(manifest) + "\n")
    zpath = delivery / ZIP_NAME
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.relative_to(ctx.root).as_posix())
        zf.write(inv, inv.relative_to(ctx.root).as_posix())
        zf.write(man, man.relative_to(ctx.root).as_posix())
    with zipfile.ZipFile(zpath) as zf:
        names = zf.namelist()
        require(len(names) == len(set(names)), "HOLD_DELIVER", "duplicate zip path")
        require(all(not n.startswith("/") and ".." not in Path(n).parts for n in names), "HOLD_DELIVER", "zip path escape")
        expect = {p.relative_to(ctx.root).as_posix() for p in files} | {inv.relative_to(ctx.root).as_posix(), man.relative_to(ctx.root).as_posix()}
        require(set(names) == expect, "HOLD_DELIVER", "zip members differ from the manifest")
        for line in manifest:
            digest, rel = line.split("  ", 1)
            import hashlib
            require(hashlib.sha256(zf.read(rel)).hexdigest() == digest, "HOLD_DELIVER", f"zip digest {rel}")
    digest = sha_file(zpath)
    write_text(delivery / (ZIP_NAME + ".sha256"), digest + "  " + ZIP_NAME + "\n")
    return {"zip": str(zpath.relative_to(ctx.root)), "zip_sha256": digest, "files": len(files), "manifest": len(manifest)}
