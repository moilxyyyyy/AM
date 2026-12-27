"""Build the review package after final verification. Delivery files are not package members."""

from __future__ import annotations

import hashlib
import os
import zipfile
from pathlib import Path

from gmem.fixv3_fixed19.util import read_json, require, sha_file

ZIP_NAME = "FIXV3_FixedPositions19_Review_01.zip"


def build(ctx) -> dict:
    final = read_json(ctx.o / "verify/final.json")
    require(final.get("engineering") == "SEALED", "HOLD_GATE", "final receipt")
    roots = [
        ctx.pkg / "src/gmem/fixv3_fixed19", ctx.pkg / "tests/fixv3_fixed19", ctx.pkg / "configs/ab/fixv3_fixed19.yaml",
        ctx.root / "CURSOR_TASK_FIXV3_FixedPositions19_v1.0.md", ctx.root / "CURSOR_START_FIXV3_FixedPositions19_v1.0.txt",
        ctx.o, ctx.d,
    ]
    files = []
    for root in roots:
        if root.is_file():
            files.append(root)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "delivery")]
            files.extend(Path(dirpath) / n for n in filenames if not n.endswith(".pyc"))
    files = sorted(set(files), key=lambda p: p.relative_to(ctx.root).as_posix())
    delivery = ctx.o / "delivery"
    delivery.mkdir(parents=True, exist_ok=True)
    lines = ["path\tbytes\tsha256\tmode\tcategory\thandling\treason"]
    manifest = []
    for p in files:
        rel = p.relative_to(ctx.root).as_posix()
        digest = sha_file(p)
        mode = "100755" if os.access(p, os.X_OK) else "100644"
        lines.append(f"{rel}\t{p.stat().st_size}\t{digest}\t{mode}\tpayload\tINCLUDE\t本轮工件")
        manifest.append(f"{digest}  {rel}")
    for rel, reason in ((".local_runs/fixv3_fixed_pos19_01/", "缓存与回执不入库"), ("models/", "基座不入库"),
                        ("experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_model.safetensors", "权重不入库")):
        lines.append(f"{rel}\t\t\t\texcluded\tEXCLUDE\t{reason}")
    inv = delivery / "artifact_inventory.tsv"
    inv.write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest.append(f"{sha_file(inv)}  {inv.relative_to(ctx.root).as_posix()}")
    man = delivery / "manifest.sha256"
    man.write_text("\n".join(manifest) + "\n", encoding="utf-8")
    zpath = delivery / ZIP_NAME
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.relative_to(ctx.root).as_posix())
        zf.write(inv, inv.relative_to(ctx.root).as_posix())
        zf.write(man, man.relative_to(ctx.root).as_posix())
    with zipfile.ZipFile(zpath) as zf:
        names = zf.namelist()
        require(len(names) == len(set(names)), "HOLD_DELIVER", "duplicate zip path")
        for line in manifest:
            digest, rel = line.split("  ", 1)
            require(hashlib.sha256(zf.read(rel)).hexdigest() == digest, "HOLD_DELIVER", rel)
    digest = sha_file(zpath)
    (delivery / (ZIP_NAME + ".sha256")).write_text(digest + "  " + ZIP_NAME + "\n", encoding="utf-8")
    return {"zip": str(zpath.relative_to(ctx.root)), "zip_sha256": digest, "files": len(files), "manifest": len(manifest)}
