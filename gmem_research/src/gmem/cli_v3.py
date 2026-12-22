"""Handlers for protocol gmem-3.0. v2 commands stay in cli.py."""

from __future__ import annotations

import hashlib
import json
import os
import platform
from pathlib import Path

import yaml

from gmem.datasets.alps_v3 import load_gold, load_inputs, load_split_lock
from gmem.experiment.e0_v3 import run_audit
from gmem.experiment.private_root import PrivateRootError, require_private_root
from gmem.experiment.review import (
    VIEWS,
    actions_for,
    double_subset,
    export_view_batch,
    group_order,
    import_batch,
    view_batch_id,
)
from gmem.manifests import write_json
from gmem.models.common import cuda_available
from gmem.report.decision_v3 import decide_g0, decide_g1
from gmem.types import ExitCode, Status


def _model_ready(path: str) -> bool:
    root = Path(path)
    return root.is_dir() and ((root / "config.json").is_file() or (root / "tokenizer_config.json").is_file())


def doctor(config: dict, run_dir: Path) -> int:
    paths = config["paths"]
    missing = []
    optional = []
    models = {}
    for name in ("qwen", "dream", "illada", "embedder"):
        ready = _model_ready(paths[name])
        models[name] = {"path": paths[name], "ready": ready}
        if not ready and name == "illada":
            optional.append("illada")
        elif not ready and name != "embedder":
            missing.append(name)
        elif not ready:
            optional.append(name)
    payload = {
        "protocol": "gmem-3.0",
        "status": Status.PASS.value if not missing else Status.BLOCKED.value,
        "python": platform.python_version(),
        "cuda": cuda_available(),
        "in_tmux": bool(os.environ.get("TMUX")),
        "models": models,
        "missing": missing,
        "optional_missing": optional,
        "note": "missing iLLaDA does not block data-structure tests; the primary pair cannot PASS without it",
        "dependency_graph": ["E0", "review", "G0", "E1", "G1", "E2F"],
    }
    write_json(run_dir / "env" / "doctor.json", payload)
    resolved = {key: value for key, value in config.items() if not key.startswith("_")}
    (run_dir / "locks").mkdir(parents=True, exist_ok=True)
    (run_dir / "locks" / "resolved.yaml").write_text(yaml.safe_dump(resolved, sort_keys=True, allow_unicode=True), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return ExitCode.OK if not missing else ExitCode.MISSING


def fetch(config: dict, run_dir: Path, datasets: str) -> int:
    wanted = [item.strip() for item in datasets.split(",") if item.strip()]
    report = {"requested": wanted, "results": {}}
    if "illada" in wanted:
        dest = Path(config["paths"]["illada"])
        meta = Path(config["paths"]["package_root"]) / "runs" / "v3_illada_fetch.json"
        if _model_ready(str(dest)):
            report["results"]["illada"] = {"status": "PRESENT", "path": str(dest)}
        elif meta.is_file():
            report["results"]["illada"] = json.loads(meta.read_text(encoding="utf-8"))
        else:
            report["results"]["illada"] = {
                "status": "BLOCKED",
                "reason": "iLLaDA is absent and no fetch record exists",
                "resume": "tmux new-session -d -s v3_illada_fetch ...",
            }
    for name in wanted:
        if name == "illada":
            continue
        report["results"][name] = {"status": "LOCAL_CHECK_ONLY", "note": "existing vendor snapshots are reused; this command does not re-download them"}
    write_json(run_dir / "source" / "fetch.json", report)
    blocked = any(item.get("status") == "BLOCKED" for item in report["results"].values())
    return ExitCode.MISSING if blocked else ExitCode.OK


def audit(config: dict, run_dir: Path, split: str) -> int:
    if split != "dev":
        write_json(run_dir / "E0" / "stage.json", {"status": "BLOCKED", "reason": "v3 audit currently materializes split dev and locks the validation panel from inputs"})
        return ExitCode.PROTOCOL
    try:
        audit_payload = run_audit(config, run_dir, split=split)
    except PrivateRootError as exc:
        write_json(run_dir / "E0" / "stage.json", {"status": "BLOCKED", "reason": str(exc), "protocol": "gmem-3.0"})
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}, indent=2))
        return ExitCode.MISSING
    status = Status.HOLD if audit_payload["review_status"]["status"] != "COMPLETE" else Status.DONE
    write_json(
        run_dir / "E0" / "stage.json",
        {
            "stage": "E0",
            "status": status.value,
            "protocol": "gmem-3.0",
            "reverse_mismatch": audit_payload["reverse_mismatch"],
            "I_status": audit_payload["I_status"],
            "review": audit_payload["review_status"],
        },
    )
    print(json.dumps({
        "reverse_mismatch": audit_payload["reverse_mismatch"],
        "dev_stats": audit_payload["dev_stats"],
        "fit_stats": audit_payload["fit_stats"],
        "legacy": audit_payload["legacy_dev_fragment_check"],
        "fit_unrepresentable": audit_payload["fit_unrepresentable"],
        "I_status": audit_payload["I_status"],
        "replay_failures": len(audit_payload["replay_failures"]),
        "schema_drift": audit_payload["schema_drift"],
    }, ensure_ascii=False, indent=2))
    return ExitCode.OK


def _load_views(run_dir: Path) -> list[dict]:
    path = run_dir / "E0" / "views.jsonl"
    if not path.is_file():
        return []
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def review(config: dict, run_dir: Path, kind: str, split: str, action: str) -> int:
    if action == "preflight":
        from gmem.experiment.review_preflight import preflight_review_batches

        if kind != "evidence" or split != "dev":
            print(json.dumps({"status": "BLOCKED", "reason": "this round preflights dev evidence review only"}, indent=2))
            return ExitCode.PROTOCOL
        try:
            private = require_private_root(config, run_dir.name, create=False)
        except PrivateRootError as exc:
            print(json.dumps({"status": "BLOCKED", "reason": str(exc), "signed_by_agent": False}, indent=2))
            return ExitCode.MISSING
        report = preflight_review_batches(config, run_dir, private)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return ExitCode.MISSING if report.get("status") == "BLOCKED" else ExitCode.OK
    if kind != "evidence" or split != "dev":
        write_json(run_dir / "review_receipts" / "stage.json", {"status": "BLOCKED", "reason": "this round exports dev evidence review only"})
        return ExitCode.PROTOCOL
    try:
        private = require_private_root(config, run_dir.name, create=True)
    except PrivateRootError as exc:
        write_json(run_dir / "review_receipts" / "stage.json", {"status": "BLOCKED", "reason": str(exc), "signed_by_agent": False})
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}, indent=2))
        return ExitCode.MISSING
    if action == "import":
        results = []
        outbox = private / "outbox"
        if outbox.is_dir():
            for batch in sorted(path.name for path in outbox.iterdir() if path.is_dir()):
                results.append(import_batch(config, run_dir.name, run_dir, batch))
        pending = (not results) or any(item.get("status") != "IMPORTED" for item in results)
        print(json.dumps({"imported_batches": len(results), "pending": pending, "signed_by_agent": False}, indent=2))
        return ExitCode.MISSING if pending else ExitCode.OK

    views_path = private / "e0" / "views.jsonl"
    views = []
    if views_path.is_file():
        with views_path.open(encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    views.append(json.loads(line))
    if not views:
        return ExitCode.MISSING
    package = Path(config["paths"]["package_root"])
    vendor = Path(config["paths"]["vendor"])
    lock_rows = load_split_lock(package / config["paths"]["split_lock"])
    sources = {}
    gold = {}
    for task in ("T1", "T2"):
        rows = load_inputs(vendor, "dev", task, lock_rows)
        loaded = load_gold(vendor, "dev", task, rows)
        for row in rows:
            sources[row["uid"]] = row
            gold[row["uid"]] = loaded[row["uid"]]

    fit_groups = sorted(
        {row["group_key"] for row in sources.values() if row["placement"] == "fit"},
        key=lambda key: group_order(key, "fit-review|"),
    )
    pilot = set(fit_groups[:60])
    inner_groups = {row["group_key"] for row in sources.values() if row["placement"] == "inner_dev"}

    def visible_text(view_row, source):
        # The audit view record does not store dialogue text. Rebuild from the source view.
        from gmem.models.views_v3 import build_d, build_h, build_n
        from gmem.experiment.review import _visible_blocks

        kind = view_row["kind"]
        if kind == "D":
            view = build_d(source)
        elif kind == "N":
            view = build_n(source)
        elif kind == "H":
            view = build_h(source)
        else:
            return None
        if view["visible_hash"] != view_row["visible_hash"]:
            raise RuntimeError("visible hash changed since audit")
        return _visible_blocks(view)

    batches = {"fit-pilot-60": [], "inner-dev": []}
    skipped = {"I_unknown": 0, "I_zero": 0}
    for view_row in views:
        if view_row["kind"] not in {"D", "N", "H"}:
            continue
        if view_row["I"] is None:
            skipped["I_unknown"] += 1
            continue
        if view_row["I"] != 1:
            skipped["I_zero"] += 1
            continue
        source = sources[view_row["uid"]]
        if source["placement"] == "fit" and source["group_key"] in pilot:
            batch = "fit-pilot-60"
        elif source["placement"] == "inner_dev" and source["group_key"] in inner_groups:
            batch = "inner-dev"
        else:
            continue
        text = visible_text(view_row, source)
        for action_row in actions_for(source, gold[source["uid"]]["items"], view_row["kind"]):
            batches[batch].append(
                {
                    "uid": source["uid"],
                    "group_key": source["group_key"],
                    "task": source["task"],
                    "view": view_row["kind"],
                    "visible_hash": view_row["visible_hash"],
                    "action_id": action_row["action_id"],
                    "item": action_row["item"],
                    "visible_text": text,
                }
            )
    logical_groups = {
        "fit-pilot-60": list(fit_groups[:60]),
        "inner-dev": sorted(inner_groups),
    }
    receipts = {}
    exported = {}
    for logical_id, rows in batches.items():
        locked = double_subset(logical_groups[logical_id])
        for view in VIEWS:
            view_rows = [row for row in rows if row["view"] == view]
            batch_id = view_batch_id(logical_id, view)
            receipt_path = run_dir / "review_receipts" / f"{batch_id}.json"
            if receipt_path.is_file():
                existing = json.loads(receipt_path.read_text(encoding="utf-8"))
                if existing.get("status") == "IMPORTED":
                    receipts[batch_id] = existing
                    exported[batch_id] = {
                        "row_count": existing.get("row_count"),
                        "n_source_groups": existing.get("n_source_groups"),
                        "n_double_review_groups": existing.get("n_double_review_groups"),
                        "n_double_review_rows": existing.get("n_double_review_rows"),
                        "skipped": "imported",
                    }
                    continue
            receipts[batch_id] = export_view_batch(
                config,
                run_dir.name,
                run_dir,
                logical_id,
                view,
                view_rows,
                split,
                logical_groups[logical_id],
                locked,
            )
            exported[batch_id] = {
                "row_count": receipts[batch_id]["row_count"],
                "n_source_groups": receipts[batch_id]["n_source_groups"],
                "n_double_review_groups": receipts[batch_id]["n_double_review_groups"],
                "n_double_review_rows": receipts[batch_id]["n_double_review_rows"],
            }
    print(json.dumps({"exported": exported, "skipped": skipped, "signed_by_agent": False, "human_signed": False}, indent=2))
    return ExitCode.OK


def decide(config: dict, run_dir: Path, gate: str) -> int:
    if gate == "G0":
        decision = decide_g0(run_dir, config)
    elif gate == "G1":
        decision = decide_g1(run_dir, config)
    else:
        return ExitCode.PROTOCOL
    print(json.dumps(decision, ensure_ascii=False, indent=2))
    if decision["status"] == Status.PASS.value:
        return ExitCode.OK
    if decision["status"] == Status.BLOCKED.value:
        return ExitCode.MISSING
    return ExitCode.MISSING


def dispatch(args, config: dict, run_dir: Path) -> int:
    if args.cmd == "doctor":
        return doctor(config, run_dir)
    if args.cmd == "fetch":
        return fetch(config, run_dir, args.datasets)
    if args.cmd == "audit" and args.stage == "E0":
        return audit(config, run_dir, args.split or "dev")
    if args.cmd == "review":
        return review(config, run_dir, args.kind, args.split, args.action)
    if args.cmd == "decide":
        return decide(config, run_dir, args.gate)
    if args.cmd == "probe" and args.stage == "E1":
        from gmem.experiment.e1_v3 import run_probe

        return run_probe(config, run_dir, models=args.models or "ar,illada,dream", resume=bool(args.resume))
    if args.cmd == "smoke":
        g0 = run_dir / "decisions" / "G0.json"
        status = None
        if g0.is_file():
            status = json.loads(g0.read_text(encoding="utf-8")).get("status")
        if status != Status.PASS.value:
            write_json(run_dir / "E1" / "smoke.json", {"status": "HOLD", "reason": "G0 has not passed; formal smoke refused", "technical_only": False})
            return ExitCode.MISSING
        write_json(run_dir / "E1" / "smoke.json", {"status": "HOLD", "reason": "formal smoke is not started in this repair handler", "technical_only": False})
        return ExitCode.MISSING
    if args.cmd == "train":
        write_json(run_dir / "E2F" / "stage.json", {"status": "BLOCKED", "reason": "formal training requires G0 and G1 PASS"})
        return ExitCode.PROTOCOL
    write_json(run_dir / str(args.cmd) / "stage.json", {"status": "PENDING", "reason": "handler is not part of the current batch", "protocol": "gmem-3.0"})
    return ExitCode.PROTOCOL
