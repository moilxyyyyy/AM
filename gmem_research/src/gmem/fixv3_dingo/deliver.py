"""Local delivery package (§10.2). Git add, commit, push and remote verification are done by the operator."""

from __future__ import annotations

import csv
import io
import os
import zipfile
from pathlib import Path

from gmem.fixv3_dingo.util import now, require, sha_bytes, sha_file

ZIP = "FIXV3_DINGO_Review_01.zip"


def payload(ctx) -> list[Path]:
    files = []
    for base in (ctx.o1, ctx.d1):
        files += [p for p in sorted(base.rglob("*")) if p.is_file() and "delivery" not in p.relative_to(base).parts[:1]]
    files += sorted((ctx.pkg / "src/gmem/fixv3_dingo").glob("*.py")) + sorted(p for p in (ctx.pkg / "tests/fixv3_dingo").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    files += [ctx.pkg / "configs/ab/fixv3_dingo.yaml", ctx.root / "CURSOR_TASK_DLM_Memory_FIXV3_DINGO_v1.0.md", ctx.root / "CURSOR_START_FIXV3_DINGO_v1.0.txt"]
    return files


def build(ctx) -> dict:
    out = ctx.o1 / "delivery"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for p in payload(ctx):
        rel = p.relative_to(ctx.root).as_posix()
        cat = "code" if "/src/" in rel or "/tests/" in rel or rel.endswith((".yaml", ".md", ".txt")) and "runs/" not in rel else "data" if rel.startswith("experiment_artifacts/") else "report"
        rows.append({"path": rel, "category": cat, "bytes": p.stat().st_size, "sha256": sha_file(p), "mode": "100755" if os.access(p, os.X_OK) else "100644", "handling": "INCLUDE", "reason": "本轮工件"})
    for rel, why in (("experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_model.safetensors", "权重不入库，摘要见 endpoints"), ("models/", "基座模型不入库"), (".local_runs/fixv3_dingo_joint_01/", "隔离依赖、DFA 缓存与临时文件不入库")):
        rows.append({"path": rel, "category": "excluded", "bytes": "", "sha256": "", "mode": "", "handling": "EXCLUDE", "reason": why})
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    inv = out / "artifact_inventory.tsv"
    inv.write_text(buf.getvalue(), encoding="utf-8")
    included = [r for r in rows if r["handling"] == "INCLUDE"]
    man = out / "manifest.sha256"
    man.write_text("".join(f"{r['sha256']}  {r['path']}\n" for r in included) + f"{sha_file(inv)}  {inv.relative_to(ctx.root).as_posix()}\n", encoding="utf-8")
    zp = out / ZIP
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for r in included:
            z.write(ctx.root / r["path"], r["path"])
        z.write(inv, inv.relative_to(ctx.root).as_posix())
        z.write(man, man.relative_to(ctx.root).as_posix())
    with zipfile.ZipFile(zp) as z:
        require(z.testzip() is None, "HOLD_GIT", "zip corrupt")
        for r in included:
            require(sha_bytes(z.read(r["path"])) == r["sha256"], "HOLD_GIT", f"zip member differs {r['path']}")
    digest = sha_file(zp)
    (out / f"{ZIP}.sha256").write_text(f"{digest}  {ZIP}\n", encoding="utf-8")
    return {"zip": zp.relative_to(ctx.root).as_posix(), "zip_sha256": digest, "files": len(included), "at": now()}
