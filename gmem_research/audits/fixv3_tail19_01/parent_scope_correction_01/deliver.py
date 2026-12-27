"""Supplemental delivery. Reads supplemental_verify_final.json and does not rewrite original status."""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from pathlib import Path

ROOT = Path("/data/lxy/agent_memory")
OUT = ROOT / "gmem_research/audits/fixv3_tail19_01/parent_scope_correction_01"
DELIVERY = OUT / "delivery"
ZIP_NAME = "FIXV3_Tail19_Review_01.zip"


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def members() -> list[Path]:
    roots = [
        ROOT / "gmem_research/src/gmem/fixv3_tail19",
        ROOT / "gmem_research/tests/fixv3_tail19",
        ROOT / "gmem_research/configs/ab/fixv3_tail19.yaml",
        ROOT / "gmem_research/configs/ab/tail19.csv",
        ROOT / "CURSOR_TASK_FIXV3_CPU_Errata_Tail19_v1.0.md",
        ROOT / "CURSOR_START_FIXV3_Tail19_v1.0.txt",
        ROOT / "gmem_research/runs/fixv3_tail19_01",
        ROOT / "experiment_artifacts/fixv3_tail19_01",
        ROOT / "gmem_research/audits/fixv3_tail19_01/parent_scope_correction_01",
    ]
    out = []
    for root in roots:
        if root.is_file():
            out.append(root)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "delivery")]
            for name in filenames:
                p = Path(dirpath) / name
                if p.suffix in {".pyc", ".pyo"}:
                    continue
                out.append(p)
    return sorted(set(out), key=lambda p: p.relative_to(ROOT).as_posix())


def main() -> int:
    final = json.loads((OUT / "supplemental_verify_final.json").read_text(encoding="utf-8"))
    if final.get("supplemental_verify_final") != "PASS" or final.get("original_verify_final") != "HOLD_PARENT":
        raise SystemExit("supplemental verify is not PASS")
    if sha_file(ROOT / "gmem_research/runs/fixv3_tail19_01/locks/protocol.json") != final["freeze_sha256"]:
        raise SystemExit("freeze digest changed")
    if sha_file(ROOT / "experiment_artifacts/fixv3_tail19_01/pred/seal.json") != final["seal_sha256"]:
        raise SystemExit("seal digest changed")
    DELIVERY.mkdir(parents=True, exist_ok=True)
    files = members()
    lines = ["path\tbytes\tsha256\tmode\tcategory\thandling\treason"]
    manifest = []
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        mode = "100755" if os.access(p, os.X_OK) else "100644"
        digest = sha_file(p)
        lines.append(f"{rel}\t{p.stat().st_size}\t{digest}\t{mode}\tpayload\tINCLUDE\t本轮工件")
        manifest.append(f"{digest}  {rel}")
    for rel, reason in (
        (".local_runs/fixv3_tail19_01/", "隔离缓存与运行回执不入库"),
        ("models/", "基座模型不入库"),
        ("experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_model.safetensors", "权重不入库"),
        ("DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md", "本轮开始前已有的工作树删除，不恢复、不提交"),
    ):
        lines.append(f"{rel}\t\t\t\texcluded\tEXCLUDE\t{reason}")
    inv = DELIVERY / "artifact_inventory.tsv"
    inv.write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest.append(f"{sha_file(inv)}  {inv.relative_to(ROOT).as_posix()}")
    man = DELIVERY / "manifest.sha256"
    man.write_text("\n".join(manifest) + "\n", encoding="utf-8")
    zpath = DELIVERY / ZIP_NAME
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.relative_to(ROOT).as_posix())
        zf.write(inv, inv.relative_to(ROOT).as_posix())
        zf.write(man, man.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(zpath) as zf:
        names = zf.namelist()
        if len(names) != len(set(names)) or any(n.startswith("/") or ".." in Path(n).parts for n in names):
            raise SystemExit("zip path error")
        expect = {p.relative_to(ROOT).as_posix() for p in files} | {inv.relative_to(ROOT).as_posix(), man.relative_to(ROOT).as_posix()}
        if set(names) != expect:
            raise SystemExit("zip members differ")
        for line in manifest:
            digest, rel = line.split("  ", 1)
            if hashlib.sha256(zf.read(rel)).hexdigest() != digest:
                raise SystemExit(f"zip digest {rel}")
    digest = sha_file(zpath)
    (DELIVERY / (ZIP_NAME + ".sha256")).write_text(digest + "  " + ZIP_NAME + "\n", encoding="utf-8")
    receipt = {"zip": str(zpath.relative_to(ROOT)), "zip_sha256": digest, "files": len(files), "manifest": len(manifest)}
    (OUT / "delivery_receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
