"""Inventory, portable review ZIP and checksum manifests for stage A0/A1 (§15).

Run after report/verify/status. The key behind the anonymous source ids stays
outside the work tree and is never committed.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import secrets
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
BASE = "093778fa565b99d3c44a0d8d14fcee567af55a5e"
OUT = ROOT / "gmem_research" / "runs" / "ab_maskfix_12"
DATA = ROOT / "experiment_artifacts" / "ab_maskfix_12"
DELIVERY = OUT / "delivery"
KEY_PATH = Path.home() / ".config" / "gmem_ab" / "ab_maskfix_12.anon.key"
ZIP_NAME = "AB_A0_A1_Review_Package_v1.3.zip"
HIST = "gmem_research/runs/v3_h_exploratory_01"
OWN_OUTPUTS = {
    f"gmem_research/runs/ab_maskfix_12/delivery/{n}"
    for n in ("artifact_inventory.tsv", "work_manifest.sha256", "manifest.sha256", ZIP_NAME, ZIP_NAME + ".sha256")
}


def git_z(*args: str) -> list[str]:
    out = subprocess.check_output(["git", "-C", str(ROOT), "-c", "core.quotePath=false", *args])
    return [x for x in out.decode("utf-8").split("\0") if x]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def cache_reason(path: str) -> str | None:
    parts = path.split("/")
    for name, reason in (
        (".venv", "运行环境"), ("__pycache__", "缓存"), (".pytest_cache", "缓存"), ("dfa_store", "DFA 生成缓存"),
        ("target", "Rust 编译缓存"), ("wandb", "原工程忽略的离线跟踪缓存"), ("gmem.egg-info", "构建产物"),
    ):
        if name in parts:
            return reason
    return None


def classify(path: str) -> tuple[str, str] | None:
    """Return (handling, reason) for untracked/ignored paths under the delivery union, or None."""
    reason = cache_reason(path)
    if reason:
        return "EXCLUDE", reason
    if "/tmp_adapter_" in path or "/tmp_lora_" in path:
        return "EXCLUDE", "临时 adapter/checkpoint（沿用原工程策略）"
    if path.endswith((".safetensors", ".pt")):
        return "EXCLUDE", "模型权重/训练断点（单列哈希，原件保留在本机原路径）"
    if path.startswith(f"{HIST}/packages/"):
        return "EXCLUDE", "adapter 权重压缩包（单列哈希，原件保留在本机原路径）"
    if path.startswith("Save_temporarily/"):
        return "EXCLUDE", "不在 §15.3 并集内的工作区既有文件，待研究者决定"
    if path.startswith("gmem_research/runs/") and not path.startswith((HIST, "gmem_research/runs/ab_maskfix_12", "gmem_research/runs/v3_pilot42_reaudit/e0_fetch.log")):
        return "EXCLUDE", "非本实验相关运行目录"
    return "INCLUDE", "应归档项目文件"


def category(path: str) -> str:
    if path.startswith("experiment_artifacts/ab_maskfix_12/"):
        return "本轮 DATA"
    if path.startswith("experiment_artifacts/"):
        return "迁移树"
    if path.startswith("gmem_research/runs/ab_maskfix_12/"):
        return "本轮 OUT"
    if path.startswith("gmem_research/runs/"):
        return "历史运行树"
    if path.startswith(("gmem_research/src", "gmem_research/tests", "gmem_research/scripts", "gmem_research/configs")):
        return "代码与配置"
    return "文档及其他"


def collect() -> tuple[list[dict], list[dict]]:
    base_paths = set(git_z("ls-tree", "-r", "-z", "--name-only", BASE))
    tracked = set(git_z("ls-files", "-z"))
    untracked = set(git_z("ls-files", "-o", "--exclude-standard", "-z"))
    ignored_scope = git_z("ls-files", "-o", "-i", "--exclude-standard", "-z", "--", "gmem_research/runs", "experiment_artifacts", "gmem_research/src", "gmem_research/tests", "gmem_research/scripts", "gmem_research/configs")
    changed = set(git_z("diff", "-z", "--name-only", "--no-renames", "--diff-filter=AM", BASE))
    rows, excluded_dirs = [], {}
    include = []
    for path in sorted(untracked | set(ignored_scope)):
        if path in OWN_OUTPUTS or path.endswith(".tmp"):
            continue
        handling, reason = classify(path)
        if handling == "INCLUDE":
            include.append(path)
        elif reason in ("运行环境", "缓存", "DFA 生成缓存", "Rust 编译缓存", "原工程忽略的离线跟踪缓存", "构建产物"):
            key = (path.rsplit("/", 1)[0].split("/.venv/")[0], reason)
            excluded_dirs[key] = excluded_dirs.get(key, 0) + 1
        elif (ROOT / path).is_file():
            heavy = path.endswith((".safetensors", ".pt", ".zip"))
            rows.append({"path": path, "old_path": "", "category": category(path), "bytes": (ROOT / path).stat().st_size, "sha256": sha256_file(ROOT / path) if heavy or (ROOT / path).stat().st_size < 50_000_000 else "", "handling": "EXCLUDE", "reason": reason})
    for (directory, reason), count in sorted(excluded_dirs.items()):
        rows.append({"path": f"{directory}/ ({count} files)", "old_path": "", "category": category(directory + "/"), "bytes": "", "sha256": "", "handling": "EXCLUDE_DIR", "reason": reason})

    deliver = set(include) | changed | {p for p in tracked if p.startswith(("experiment_artifacts/", HIST + "/", "gmem_research/runs/ab_maskfix_12/"))}
    for path in sorted(deliver - OWN_OUTPUTS):
        full = ROOT / path
        if not full.is_file():
            continue
        old_path = ""
        if path.startswith("experiment_artifacts/") and "private_reviews" + path[len("experiment_artifacts"):] in base_paths:
            old_path = "private_reviews" + path[len("experiment_artifacts"):]
        if old_path:
            state = "MIGRATED_UNCHANGED"
        elif path in base_paths:
            state = "MODIFIED" if path in changed else "TRACKED_UNCHANGED"
        else:
            state = "NEW"
        rows.append({"path": path, "old_path": old_path, "category": category(path), "bytes": full.stat().st_size, "sha256": sha256_file(full), "handling": state, "reason": "应归档项目文件"})
    deleted = git_z("diff", "-z", "--name-only", "--no-renames", "--diff-filter=D", BASE)
    for path in deleted:
        if path.startswith("private_reviews/"):
            continue
        rows.append({"path": path, "old_path": "", "category": "文档及其他", "bytes": "", "sha256": "", "handling": "NOT_COMMITTED_DELETION", "reason": "本轮开始前已在工作区删除，未提交该删除，远端保留"})
    payload = [r for r in rows if r["handling"] in ("MIGRATED_UNCHANGED", "MODIFIED", "TRACKED_UNCHANGED", "NEW")]
    return rows, payload


def anon_key() -> bytes:
    if not KEY_PATH.is_file():
        KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        KEY_PATH.write_bytes(secrets.token_bytes(32))
        os.chmod(KEY_PATH, 0o600)
    return KEY_PATH.read_bytes()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_bytes().decode("utf-8").split("\n") if line.strip()]


def jsonl(rows) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")


def portable_tables() -> dict[str, bytes]:
    """De-identified copies: anonymous source ids, no dialogue, items, token ids or digests."""
    key = anon_key()
    qualification = read_jsonl(DATA / "source" / "qualification.jsonl")
    group_of = {r["uid"]: r["group_key"] for r in qualification}

    def anon(group: str) -> str:
        return "src-" + hmac.new(key, group.encode("utf-8"), hashlib.sha256).hexdigest()[:16]

    drop = {"uid", "group_key", "view_hash", "O_sha256", "H_sha256", "N_sha256"}
    tables = {"tables/qualification.jsonl": jsonl({"source": anon(r["group_key"]), **{k: v for k, v in r.items() if k not in drop}} for r in qualification)}
    masks = read_jsonl(DATA / "audit" / "masks.jsonl")
    tables["tables/masks.jsonl"] = jsonl({"source": anon(group_of[r["uid"]]), **{k: v for k, v in r.items() if k != "uid" and not k.endswith("_sha256")}} for r in masks)
    requests = read_jsonl(DATA / "archive" / "requests.jsonl")
    tables["tables/archive_requests.jsonl"] = jsonl({"source": anon(r["group_key"]), **{k: v for k, v in r.items() if k not in ("uid", "group_key")}} for r in requests)
    train = read_jsonl(DATA / "freeze" / "train.jsonl")
    tables["tables/train_rows.jsonl"] = jsonl({"source": anon(r["group_key"]), "row_id": f"r{i:04d}-{r['mode']}", "mode": r["mode"], "n": r["plan"]["n"], "n_drop": len(r["plan"]["drop"]), "raw_weight": r["raw_weight"], "weight": r["weight"]} for i, r in enumerate(train))
    tables["tables/step_reconciliation.jsonl"] = (DATA / "audit" / "step_reconciliation.jsonl").read_bytes()

    witnesses = json.loads((DATA / "audit" / "witnesses.json").read_text(encoding="utf-8"))
    out = {}
    for name, w in witnesses.items():
        # Token ids are reversible, so each value is replaced by what it is relative to the truth token.
        positions = []
        for p in w["positions"]:
            kind = "EOS" if p["truth"] == 2 else "BODY"
            label = lambda v: "MASK" if v == 5 else ("TRUTH_" + kind if v == p["truth"] else "OTHER")
            positions.append({"abs": p["abs"], "slot": p["slot"], "offset": p["offset"], "role": p["role"], "truth": kind, "expected": label(p["expected"]), "old": label(p["old"]), "fixed": label(p["fixed"]), "active": p["active"], "restored": p["old"] != p["fixed"]})
        first_eos = {}
        for p in positions:
            if p["truth"] == "EOS":
                first_eos.setdefault(p["slot"], p["offset"])
        for p in positions:
            if p["truth"] == "EOS":
                p["truth"] = "FIRST_EOS" if p["offset"] == first_eos[p["slot"]] else "TAIL_EOS"
        meta = {k: v for k, v in w.items() if k not in ("uid", "positions")}
        out[name] = {"source": anon(group_of[w["uid"]]), **meta, "positions": positions}
    tables["tables/witnesses_deidentified.json"] = json.dumps(out, ensure_ascii=False, indent=1).encode("utf-8")
    return tables


def zip_members() -> dict[str, bytes]:
    members: dict[str, bytes] = {}
    code = git_z("ls-files", "-co", "--exclude-standard", "-z", "--", "gmem_research/src/gmem/ab", "gmem_research/tests/ab", "gmem_research/configs/ab")
    code += [f"gmem_research/{p}" for p in ("scripts/ab_delivery.py", "scripts/ab_path_inventory.py", "scripts/ab_run_a0a1.sh", "scripts/ab_guarded_pytest.py", "scripts/ab_test_summary.py", "src/gmem/experiment/private_root.py", "src/gmem/experiment/h_explore_loss.py", "src/gmem/experiment/h_explore_canvas.py")]
    for path in code:
        members[path] = (ROOT / path).read_bytes()
    skip_locks = set()
    for path in sorted(OUT.rglob("*")):
        rel = path.relative_to(ROOT).as_posix()
        if not path.is_file() or rel in OWN_OUTPUTS or path.name in skip_locks:
            continue
        if rel.endswith(("locks/panel.json", "audit/archive.json", "audit/mask_report.md")) or path.name == "junit_all.xml":
            continue
        members[rel] = path.read_bytes()
    panel = json.loads((OUT / "locks" / "panel.json").read_text(encoding="utf-8"))
    members["locks_redacted/panel.json"] = json.dumps({k: v for k, v in panel.items() if k != "schedule"} | {"schedule_orders": [{"epoch": e["epoch"], "order_sha256": e["order_sha256"], "n_steps": e["n_steps"]} for e in panel["schedule"]]}, ensure_ascii=False, indent=1).encode("utf-8")
    archive = json.loads((OUT / "audit" / "archive.json").read_text(encoding="utf-8"))
    members["audit_redacted/archive.json"] = json.dumps({k: archive[k] for k in ("status", "methods", "totals", "note", "shards_concat_equal")}, ensure_ascii=False, indent=1).encode("utf-8")
    report = (OUT / "audit" / "mask_report.md").read_text(encoding="utf-8")
    head, rest = report.split("## 见证", 1)
    spy = "## 真实画布上的 CPU spy" + rest.split("## 真实画布上的 CPU spy", 1)[1]
    note = "## 见证\n\n真实 token ID 可逆，便携包内不含原见证表；逐位置的脱敏版本见 tables/witnesses_deidentified.json。\n\n"
    members["audit_redacted/mask_report.md"] = (head + note + spy).encode("utf-8")
    members.update(portable_tables())
    members["README_PACKAGE.txt"] = (
        "Portable de-identified review package for A0/A1.\n"
        "Sources are anonymous (src-...). No dialogue, memory items, token ids of real data, review tickets, weights or credentials.\n"
        "Synthetic test values are kept. Full originals are in the Git repository, see delivery/README.md.\n"
    ).encode("utf-8")
    return members


def token_table_leaks(members: dict[str, bytes]) -> list[str]:
    """Rows of real witness tables (token id columns) must not be present."""
    witnesses = json.loads((DATA / "audit" / "witnesses.json").read_text(encoding="utf-8"))
    rows = set()
    for w in witnesses.values():
        for p in w["positions"]:
            if p["truth"] != 2:
                rows.add("| " + " | ".join(str(p[k]) for k in ("abs", "slot", "offset", "role", "truth", "expected", "old", "fixed", "active")) + " |")
                rows.add(f'"truth": {p["truth"]},')
    return sorted(name for name, data in members.items() if not name.startswith(("gmem_research/tests/", "gmem_research/src/")) and any(r in data.decode("utf-8", "replace") for r in rows))


def leak_check(members: dict[str, bytes]) -> list[str]:
    """No real uid, group key or long dialogue string may appear in any member."""
    needles = set()
    for r in read_jsonl(DATA / "source" / "qualification.jsonl"):
        needles.update((r["uid"], r["group_key"]))
    for r in read_jsonl(DATA / "freeze" / "train.jsonl"):
        target = r["target"] if r["mode"] != "PLAN" else []
        needles.update(item[0] for item in target if len(item[0]) >= 24)
    hits = []
    for name, data in members.items():
        text = data.decode("utf-8", "replace")
        for needle in needles:
            if needle in text:
                hits.append(name)
                break
    return sorted(set(hits))


def main() -> None:
    members = zip_members()
    leaks = leak_check(members) + token_table_leaks(members)
    if leaks:
        raise SystemExit(f"portable package would leak identifiers: {leaks}")
    rows, payload = collect()

    # 1. Freeze the work payload list, 2. build the ZIP, 3. cover everything with manifest.sha256.
    work = DELIVERY / "work_manifest.sha256"
    work.write_text("".join(f"{r['sha256']}  {r['path']}\n" for r in payload), encoding="utf-8")
    inventory = DELIVERY / "artifact_inventory.tsv"
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=["path", "old_path", "category", "bytes", "sha256", "handling", "reason"], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: json.dumps(v, ensure_ascii=False) if k in ("path", "old_path") and any(c in str(v) for c in "\t\n\"") else v for k, v in row.items()})
    inventory.write_text(buffer.getvalue(), encoding="utf-8")

    members["delivery/path_migration.json"] = (DELIVERY / "path_migration.json").read_bytes()
    members.pop("gmem_research/runs/ab_maskfix_12/delivery/path_migration.json", None)
    archive_path = DELIVERY / ZIP_NAME
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as handle:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 27, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            handle.writestr(info, members[name])
    zip_sha = sha256_file(archive_path)
    (DELIVERY / (ZIP_NAME + ".sha256")).write_text(f"{zip_sha}  {ZIP_NAME}\n", encoding="utf-8")

    covered = [r["path"] for r in payload] + [p.relative_to(ROOT).as_posix() for p in (work, inventory, archive_path, DELIVERY / (ZIP_NAME + ".sha256"))]
    (DELIVERY / "manifest.sha256").write_text("".join(f"{sha256_file(ROOT / p)}  {p}\n" for p in covered), encoding="utf-8")

    counts: dict[str, int] = {}
    for row in rows:
        counts[row["handling"]] = counts.get(row["handling"], 0) + 1
    print(json.dumps({"counts": counts, "payload": len(payload), "manifest_entries": len(covered), "zip_members": len(members), "zip_bytes": archive_path.stat().st_size, "zip_sha256": zip_sha}, ensure_ascii=False))


if __name__ == "__main__":
    main()
