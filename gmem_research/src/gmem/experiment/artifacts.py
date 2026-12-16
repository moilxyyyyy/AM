"""Write the E0 audit tree. Historical pilot42 files are not replaced."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from pathlib import Path

from gmem.config import package_root
from gmem.datasets.sources import FORBIDDEN_PATH_PARTS, PINNED, is_lfs_pointer
from gmem.experiment.baselines import score_dev
from gmem.experiment.capacity import choose_capacity
from gmem.experiment import e0 as e0_module
from gmem.experiment.e0 import load_corpus
from gmem.experiment.visibility import dumps_review, human_review_rows, summarize_visibility, visibility_records
from gmem.manifests import atomic_write, code_hash, write_json
from gmem.models.prompts import prompt_sha256
from gmem.models.tokenize import ChatTemplateError, DualTokenizer
from gmem.report.decision import evaluate_gate
from gmem.types import Status

REQUIRED_FILES = (
    "examples/task1/model_input.jsonl",
    "examples/task1/reference_output.jsonl",
    "examples/task2/model_input.jsonl",
    "examples/task2/reference_output.jsonl",
    "dev/task1/model_input.jsonl",
    "dev/task1/reference_output.jsonl",
    "dev/task2/model_input.jsonl",
    "dev/task2/reference_output.jsonl",
    "validation/task1/model_input.jsonl",
    "validation/task1/reference_output.jsonl",
    "validation/task2/model_input.jsonl",
    "validation/task2/reference_output.jsonl",
)


def execute_e0(config: dict, run_dir: Path, resume: bool = False, tokenizer=None) -> dict:
    run_dir.mkdir(parents=True, exist_ok=True)
    root = package_root()
    current_hash = code_hash(root)
    if resume and _resume_ready(run_dir, current_hash):
        evidence = json.loads((run_dir / "locks" / "G0.evidence.json").read_text(encoding="utf-8"))
        decision = evaluate_gate("G0", evidence)
        return {"status": decision["status"], "resumed": True, "decision": decision}

    vendor = Path(config.get("paths", {}).get("vendor", root / "vendor"))
    corpus = load_corpus(vendor)
    historical = root / "runs" / "pilot42" / "E0" / "placement.json"
    placement_match, diff = _compare_placement(corpus["assignment"].placement, historical)
    if not placement_match:
        _write_stop(run_dir, corpus, diff, current_hash, config)
        return {"status": Status.HOLD.value, "resumed": False, "placement_match": False}

    if tokenizer is None:
        try:
            tokenizer = DualTokenizer.load(config["paths"]["dream"], config["paths"]["qwen"])
        except ChatTemplateError as exc:
            _write_blocked(run_dir, str(exc), current_hash)
            return {"status": Status.BLOCKED.value, "resumed": False}
    choice = choose_capacity(corpus["fit_rows"], tokenizer)
    detailed = [] if choice["best"] is None else choice["best"]["rows"]
    records = visibility_records(corpus["fit_rows"], detailed, corpus["assignment"].group_of) if detailed else []
    visibility = summarize_visibility(records, pilot_seed=int(config.get("pilot_seed", 42)))
    baselines = score_dev(vendor, corpus["dev_rows"])
    checks = _checks(config, vendor, corpus, choice, tokenizer, placement_match)
    evidence = _evidence(corpus, choice, visibility, checks, baselines)
    decision = evaluate_gate("G0", evidence)
    _write_tree(run_dir, config, corpus, choice, visibility, records, baselines, checks, evidence, decision, tokenizer, current_hash)
    if checks["capacity_frozen"]["ok"]:
        _update_base_capacity(Path(config["_config_path"]), choice["best"]["config"])
    return {"status": decision["status"], "resumed": False, "decision": decision, "evidence": evidence}


def _resume_ready(run_dir: Path, current_hash: str) -> bool:
    manifest_path = run_dir / "manifest.json"
    evidence_path = run_dir / "locks" / "G0.evidence.json"
    audit_path = run_dir / "E0" / "audit.json"
    if not (manifest_path.is_file() and evidence_path.is_file() and audit_path.is_file()):
        return False
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return manifest.get("code_hash") == current_hash and manifest.get("dry_run") is not True


def _compare_placement(computed: dict, historical: Path) -> tuple[bool, dict]:
    if not historical.is_file():
        return False, {"missing_historical": str(historical)}
    previous = json.loads(historical.read_text(encoding="utf-8"))
    if previous == computed:
        return True, {"equal": True, "rows": len(computed)}
    missing = sorted(set(previous) - set(computed))[:20]
    extra = sorted(set(computed) - set(previous))[:20]
    changed = sorted(key for key in previous.keys() & computed.keys() if previous[key] != computed[key])[:20]
    return False, {"missing": missing, "extra": extra, "changed": changed}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_checkout(vendor: Path, name: str) -> str | None:
    candidates = [
        vendor / name / ".git",
        package_root() / ".vendor-git" / name,
    ]
    for git_dir in candidates:
        if not git_dir.exists():
            continue
        try:
            return subprocess.check_output(
                ["git", "--git-dir", str(git_dir), "rev-parse", "HEAD"],
                text=True,
            ).strip()
        except (OSError, subprocess.CalledProcessError):
            continue
    return None


def _checks(config, vendor: Path, corpus: dict, choice: dict, tokenizer, placement_match: bool) -> dict:
    data_root = vendor / "alps-v4" / "benchmark_data"
    files = []
    pointers = []
    for relative in REQUIRED_FILES:
        path = data_root / relative
        if not path.is_file():
            pointers.append(relative)
            continue
        pointer = is_lfs_pointer(path)
        entry = {"path": relative, "bytes": path.stat().st_size, "sha256": None if pointer else _sha256(path), "lfs_pointer": pointer}
        files.append(entry)
        if pointer:
            pointers.append(relative)
    forbidden = []
    alps_root = vendor / "alps-v4"
    if alps_root.is_dir():
        for path in alps_root.rglob("*"):
            if set(part.lower() for part in path.parts) & set(FORBIDDEN_PATH_PARTS):
                forbidden.append(str(path.relative_to(vendor)))
    sources = {}
    for name, sha in PINNED.items():
        sources[name] = {"sha": sha, "checkout": _source_checkout(vendor, {"AlpsBench": "alps-v4", "MultiWOZ2.4": "multiwoz-2.4", "dllm": "dllm", "Dream": "dream-official"}[name])}
    best = choice["best"]
    coverage = {} if best is None else best["coverage"]
    capacity_ok = bool(
        best
        and coverage.get("T1", 0) >= 0.90
        and coverage.get("T2", 0) >= 0.90
        and tokenizer.chat_calls > 0
        and tokenizer.identity["dream"]["chat_template_present"]
        and tokenizer.identity["qwen"]["chat_template_present"]
    )
    counts_ok = all(
        corpus["counts"][f"{split}_{task}"]["inputs"] == e0_module.EXPECTED_ROWS[split]
        and corpus["counts"][f"{split}_{task}"]["references"] == e0_module.EXPECTED_ROWS[split]
        for split in e0_module.EXPECTED_ROWS
        for task in ("T1", "T2")
    )
    return {
        "sources_pinned": {
            "ok": bool(files) and sources["AlpsBench"]["checkout"] == sources["AlpsBench"]["sha"] and all(item["sha"] for item in sources.values()),
            "sources": sources,
        },
        "no_lfs_pointers": {"ok": bool(files) and not pointers, "checked_files": len(files), "pointers": pointers},
        "no_hidden_or_private_gold": {"ok": not forbidden, "forbidden_hits": forbidden},
        "schemas_valid": {"ok": counts_ok and not corpus["replay_failures"], "counts": corpus["counts"]},
        "splits_isolated": {
            "ok": placement_match and not corpus["conflict_pairs"],
            "known_conflicts": len(corpus["conflict_pairs"]),
            "placement_match": placement_match,
        },
        "capacity_frozen": {
            "ok": capacity_ok and placement_match,
            "config": None if best is None else best["config"],
            "coverage": coverage,
            "canvas": None if best is None else best["canvas"],
            "chat_template": bool(tokenizer.identity["dream"]["chat_template_present"] and tokenizer.identity["qwen"]["chat_template_present"]),
            "compact": None if best is None else best["compact"],
            "validation_gold_used": False,
        },
    }


def _evidence(corpus, choice, visibility, checks, baselines) -> dict:
    best = choice["best"]
    coverage = {} if best is None else best["coverage"]
    return {
        "checks": checks,
        "replay_checked": corpus["replay_checked"],
        "replay_failures": corpus["replay_failures"],
        "t1_coverage": coverage.get("T1"),
        "t2_coverage": coverage.get("T2"),
        "evidence_visibility": {key: value for key, value in visibility.items() if key != "human_sample_groups"},
        "human_review": visibility["human_review"],
        "provisional": True,
        "validation_gold_used": False,
        "truth_roundtrip_ok": baselines["summary"]["truth_roundtrip"]["ok"],
        "official_local_mismatches": baselines["summary"]["official_local_mismatches"],
    }


def _write_tree(run_dir, config, corpus, choice, visibility, records, baselines, checks, evidence, decision, tokenizer, current_hash) -> None:
    write_json(run_dir / "locks" / "G0.evidence.json", evidence)
    write_json(run_dir / "E0" / "decision.json", decision)
    best = choice["best"]
    previous = package_root() / "runs" / "pilot42" / "locks" / "capacity.json"
    capacity = {
        "selected_on": "fit",
        "validation_gold_used": False,
        "config": None if best is None else best["config"],
        "coverage": {} if best is None else best["coverage"],
        "canvas": None if best is None else best["canvas"],
        "compact": None if best is None else best["compact"],
        "attempts": choice["attempts"],
        "chat_calls": choice["chat_calls"],
        "previous_capacity": json.loads(previous.read_text(encoding="utf-8")) if previous.is_file() else None,
    }
    write_json(run_dir / "locks" / "capacity.json", capacity)
    write_json(run_dir / "E0" / "placement.json", corpus["assignment"].placement)
    write_json(run_dir / "E0" / "stage.json", {"stage": "E0", "status": decision["status"], "dry_run": False, "reason": decision["reason"]})
    _write_source(run_dir, corpus, checks)
    _write_lengths(run_dir, corpus, best)
    _write_baselines(run_dir, baselines)
    atomic_write(run_dir / "E0" / "human_review.jsonl", dumps_review(human_review_rows(records, visibility["human_sample_groups"])))
    audit = {
        "status": decision["status"],
        "provisional": True,
        "human_review": "pending",
        "counts": {
            "fit": len(corpus["fit_rows"]),
            "inner_dev": sum(place == "inner_dev" for place in corpus["assignment"].placement.values()),
            "isolated": sum(place == "isolated" for place in corpus["assignment"].placement.values()),
            "validation": sum(place == "validation" for place in corpus["assignment"].placement.values()),
            "examples": sum(row["split"] == "examples" for row in corpus["rows"]),
        },
        "coverage": {} if best is None else best["coverage"],
        "config": None if best is None else best["config"],
        "visibility": evidence["evidence_visibility"],
        "baselines": baselines["summary"],
        "replay_checked": corpus["replay_checked"],
        "replay_failures": corpus["replay_failures"],
    }
    write_json(run_dir / "E0" / "audit.json", audit)
    atomic_write(run_dir / "E0" / "audit.md", _audit_md(audit, decision))
    write_json(run_dir / "manifest.json", _manifest(config, current_hash, tokenizer, choice))
    _resume_script(run_dir, config)


def _write_source(run_dir: Path, corpus: dict, checks: dict) -> None:
    write_json(
        run_dir / "source" / "source_manifest.json",
        {"sources": checks["sources_pinned"]["sources"], "files": checks["no_lfs_pointers"]},
    )
    lines = []
    for row in corpus["rows"]:
        row_id = f"{row['split']}|{row['task']}|{row['benchmark_id']}"
        lines.append(
            {
                "benchmark_id": row["benchmark_id"],
                "task": row["task"],
                "split": row["split"],
                "group_id": corpus["assignment"].group_of[row_id],
                "placement": corpus["assignment"].placement[row_id],
            }
        )
    atomic_write(
        run_dir / "source" / "split_manifest.json",
        json.dumps(lines, ensure_ascii=False, indent=2) + "\n",
    )
    pairs = corpus["conflict_pairs"]
    payload = "".join(json.dumps(pair, ensure_ascii=False, sort_keys=True) + "\n" for pair in pairs)
    if not payload:
        payload = json.dumps({"pairs": 0, "checked": "cross_split_5gram_jaccard"}, sort_keys=True) + "\n"
    atomic_write(run_dir / "source" / "duplicates.jsonl", payload)


def _write_lengths(run_dir: Path, corpus: dict, best) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = [] if best is None else best["rows"]
    group_of = corpus["assignment"].group_of
    table = {
        "benchmark_id": [],
        "task": [],
        "group_id": [],
        "representable": [],
        "reasons": [],
        "page_start": [],
        "page_size": [],
        "evidence_budget": [],
        "short_evidence": [],
        "raw_tokens": [],
        "packed_tokens": [],
        "full_tokens": [],
        "plan_tokens": [],
        "n_new": [],
    }
    for row in rows:
        row_id = f"dev|{row['task']}|{row['benchmark_id']}"
        table["benchmark_id"].append(row["benchmark_id"])
        table["task"].append(row["task"])
        table["group_id"].append(group_of.get(row_id, ""))
        table["representable"].append(bool(row["representable"]))
        table["reasons"].append(",".join(row["reasons"]))
        table["page_start"].append(row["page_start"])
        table["page_size"].append(row["page_size"])
        table["evidence_budget"].append(row["evidence_budget"])
        table["short_evidence"].append(bool(row["short_evidence"]))
        table["raw_tokens"].append(row["raw_tokens"])
        table["packed_tokens"].append(row["packed_tokens"])
        table["full_tokens"].append(-1 if row["full_tokens"] is None else row["full_tokens"])
        table["plan_tokens"].append(-1 if row["plan_tokens"] is None else row["plan_tokens"])
        table["n_new"].append(-1 if row["n_new"] is None else row["n_new"])
    path = run_dir / "source" / "lengths.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table(table), path)


def _write_baselines(run_dir: Path, baselines: dict) -> None:
    base = run_dir / "E0" / "baselines"
    atomic_write(base / "empty.jsonl", "".join(json.dumps(row, sort_keys=True) + "\n" for row in baselines["empty_rows"]))
    atomic_write(base / "copy_old.jsonl", "".join(json.dumps(row, sort_keys=True) + "\n" for row in baselines["copy_rows"]))
    write_json(base / "truth_roundtrip.json", baselines["roundtrip"])
    write_json(base / "summary.json", baselines["summary"])


def _manifest(config, current_hash, tokenizer, choice) -> dict:
    head, status = _git()
    return {
        "protocol": "gmem-2.0",
        "dry_run": False,
        "git_head": head,
        "git_status": status,
        "code_hash": current_hash,
        "prompt_sha256": prompt_sha256(),
        "config_sha256": hashlib.sha256(Path(config["_config_path"]).read_bytes()).hexdigest(),
        "tokenizer": tokenizer.identity,
        "chat_calls": choice["chat_calls"],
        "python": platform.python_version(),
        "platform": platform.platform(),
        "pilot_seed": config.get("pilot_seed"),
        "data_seed": config.get("data_seed"),
        "context_cap": config.get("context_cap"),
    }


def _git() -> tuple[str, str]:
    root = package_root()
    try:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        status = subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True)
    except (OSError, subprocess.CalledProcessError):
        return "unknown", ""
    return head, status


def _audit_md(audit: dict, decision: dict) -> str:
    coverage = audit["coverage"]
    visibility = audit["visibility"]
    baselines = audit["baselines"]
    return "\n".join(
        [
            "# E0 重新验收",
            "",
            f"- 阶段状态：{decision['status']}",
            f"- 原因：{decision['reason']}",
            "- 人工抽检：PENDING。自动统计只作为临时证据，结论是 PROVISIONAL。",
            f"- T1 可表示率：{coverage.get('T1')}",
            f"- T2 可表示率：{coverage.get('T2')}",
            f"- 片段可见率：{visibility.get('fragment_visible_rate')}",
            f"- 记忆项可见率：{visibility.get('item_visible_rate')}",
            f"- 真值往返：{baselines['truth_roundtrip']}",
            f"- T2 Copy-old 官方 F1：{baselines['copy_old']['T2']['official_f1']}",
            f"- 官方评分与本地评分不一致条数：{baselines['official_local_mismatches']}",
            "",
        ]
    )


def _update_base_capacity(path: Path, config: dict) -> None:
    import re

    text = path.read_text(encoding="utf-8")
    for key, value in config.items():
        text = re.sub(rf"(?m)^{key}: .*$", f"{key}: {value}", text, count=1)
    path.write_text(text, encoding="utf-8")


def _resume_script(run_dir: Path, config: dict) -> None:
    run = run_dir.name
    config_path = Path(config["_config_path"])
    try:
        relative_config = config_path.relative_to(package_root())
    except ValueError:
        relative_config = Path("configs") / "base.yaml"
    text = f"""#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python -m gmem pipeline --through E0 --config {relative_config.as_posix()} --run {run} --resume
"""
    path = run_dir / "resume.sh"
    atomic_write(path, text)
    path.chmod(0o755)


def _write_stop(run_dir, corpus, diff, current_hash, config) -> None:
    write_json(run_dir / "E0" / "placement_diff.json", diff)
    write_json(run_dir / "E0" / "stage.json", {"stage": "E0", "status": Status.HOLD.value, "dry_run": False, "reason": "placement does not match the frozen split"})
    write_json(
        run_dir / "locks" / "G0.evidence.json",
        {
            "checks": {"splits_isolated": {"ok": False, "placement_match": False, "known_conflicts": len(corpus["conflict_pairs"])}},
            "replay_checked": corpus["replay_checked"],
            "replay_failures": corpus["replay_failures"],
            "human_review": "pending",
            "provisional": True,
            "validation_gold_used": False,
        },
    )
    write_json(run_dir / "manifest.json", {"code_hash": current_hash, "dry_run": False, "stopped": "placement"})
    del config


def _write_blocked(run_dir, reason, current_hash) -> None:
    write_json(run_dir / "E0" / "stage.json", {"stage": "E0", "status": Status.BLOCKED.value, "dry_run": False, "reason": reason})
    write_json(run_dir / "manifest.json", {"code_hash": current_hash, "dry_run": False, "blocked": reason})
