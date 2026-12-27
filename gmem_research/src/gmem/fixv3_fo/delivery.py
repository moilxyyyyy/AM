"""Package declared artifacts. Does not record the future git SHA."""

from __future__ import annotations

import zipfile

from gmem.fixv3_fo.io_safe import require, sha_file


def deliver(paths):
    require(read_final(paths), "HOLD_DELIVERY", "final")
    dest = paths.o / "delivery"
    dest.mkdir(parents=True, exist_ok=True)
    if (dest / "manifest.sha256").is_file():
        return sha_file(dest / "FIXV3_PProbeCloseout_FO_Review_01.zip")
    members = []
    for base in (paths.c, paths.d, paths.o, paths.src, paths.test):
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file() and "delivery" not in p.parts and "__pycache__" not in p.parts:
                members.append(p)
    for p in (paths.cfg, paths.doc, paths.start):
        members.append(p)
    lines, inv = [], ["path\tbytes\tsha256\tmode\tcategory\thandling\n"]
    for p in members:
        rel = p.relative_to(paths.root).as_posix()
        digest = sha_file(p)
        lines.append(f"{digest}  {rel}\n")
        inv.append(f"{rel}\t{p.stat().st_size}\t{digest}\t{oct(p.stat().st_mode & 0o777)}\tpayload\tINCLUDE\n")
    (dest / "artifact_inventory.tsv").write_text("".join(inv), encoding="utf-8")
    (dest / "manifest.sha256").write_text("".join(lines), encoding="utf-8")
    zpath = dest / "FIXV3_PProbeCloseout_FO_Review_01.zip"
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in members:
            zf.write(p, p.relative_to(paths.root).as_posix())
        zf.write(dest / "manifest.sha256", "gmem_research/runs/fixv3_fo_matched_01/delivery/manifest.sha256")
        zf.write(dest / "artifact_inventory.tsv", "gmem_research/runs/fixv3_fo_matched_01/delivery/artifact_inventory.tsv")
    (dest / "FIXV3_PProbeCloseout_FO_Review_01.zip.sha256").write_text(sha_file(zpath) + "\n", encoding="utf-8")
    return sha_file(zpath)


def read_final(paths):
    import json
    path = paths.o / "verify/final.json"
    return path.is_file() and json.loads(path.read_text()).get("status") == "PASS"
