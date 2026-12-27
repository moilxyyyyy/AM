"""Package the fixed-position run and the replay-boundary correction."""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from pathlib import Path

ROOT = Path("/data/lxy/agent_memory")
OUT = ROOT / "gmem_research/audits/fixv3_fixed_pos19_01/replay_boundary_correction_01"
DELIVERY = OUT / "delivery"
ZIP_NAME = "FIXV3_FixedPositions19_Review_01.zip"


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def members():
    roots = [
        ROOT / "gmem_research/src/gmem/fixv3_fixed19",
        ROOT / "gmem_research/tests/fixv3_fixed19",
        ROOT / "gmem_research/configs/ab/fixv3_fixed19.yaml",
        ROOT / "CURSOR_TASK_FIXV3_FixedPositions19_v1.0.md",
        ROOT / "CURSOR_START_FIXV3_FixedPositions19_v1.0.txt",
        ROOT / "gmem_research/runs/fixv3_fixed_pos19_01",
        ROOT / "experiment_artifacts/fixv3_fixed_pos19_01",
        OUT,
    ]
    files = []
    for root in roots:
        if root.is_file():
            files.append(root)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "delivery")]
            files.extend(Path(dirpath) / n for n in filenames if not n.endswith(".pyc"))
    return sorted(set(files), key=lambda p: p.relative_to(ROOT).as_posix())


def main():
    final = json.loads((OUT / "supplemental_verify_final.json").read_text())
    if final.get("engineering") != "SEALED_WITH_DOCUMENTED_CORRECTION":
        raise SystemExit("final receipt missing")
    DELIVERY.mkdir(parents=True, exist_ok=True)
    files = members()
    lines = ["path\tbytes\tsha256\tmode\tcategory\thandling\treason"]
    manifest = []
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        digest = sha_file(p)
        mode = "100755" if os.access(p, os.X_OK) else "100644"
        lines.append(f"{rel}\t{p.stat().st_size}\t{digest}\t{mode}\tpayload\tINCLUDE\t本轮工件")
        manifest.append(f"{digest}  {rel}")
    for rel, reason in ((".local_runs/fixv3_fixed_pos19_01/", "缓存不入库"), ("models/", "基座不入库"),
                        ("experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_model.safetensors", "权重不入库")):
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
    digest = sha_file(zpath)
    (DELIVERY / (ZIP_NAME + ".sha256")).write_text(digest + "  " + ZIP_NAME + "\n", encoding="utf-8")
    print(json.dumps({"zip_sha256": digest, "files": len(files), "manifest": len(manifest)}))


if __name__ == "__main__":
    main()
