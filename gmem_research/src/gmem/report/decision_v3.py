"""G0 and G1 decisions recomputed from independent artifacts. Summary strings are not gates."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from gmem.experiment.private_root import PrivateRootError, require_private_root
from gmem.experiment.review import REVIEW_PROTOCOL_V2, REVIEW_PROTOCOL_V3, is_supported_protocol, verify_imported_batch
from gmem.experiment.review_metadata import (
    load_trusted_views,
    metadata_allows_g0_index,
    validate_batch_metadata,
)
from gmem.manifests import write_json
from gmem.report.g1_trace import check_lengths, load_json, sha256_file, verify_canvas_trace, verify_trace_hashes
from gmem.types import Status

THRESHOLDS = {
    "fit_unrepresentable_max": 0.10,
    "T2_N": 120,
    "T2_N_multi": 60,
    "D": 80,
    "NH_pair": 40,
    "inner_T2_N_multi": 20,
}


def resume_g0(run_name: str) -> str:
    return (
        "python -m gmem review --kind evidence --split dev --action import "
        f"--config configs/v3/base.yaml --run {run_name}"
    )


def resume_g1(run_name: str) -> str:
    return (
        "python -m gmem probe --stage E1 --models ar,illada,dream "
        f"--config configs/v3/base.yaml --run {run_name} --resume"
    )


def _read(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_gate(run_dir: Path, decision: dict) -> dict:
    write_json(run_dir / "decisions" / f"{decision['gate']}.json", decision)
    write_json(run_dir / "locks" / f"{decision['gate']}.json", decision)
    return decision


def _load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _view_certified(views: list[dict], accepted: dict[str, str], actions_by_view: dict) -> dict:
    """Count independent source groups. Action rows are not the denominator."""
    groups = {
        "T2_N": set(),
        "T2_N_multi": set(),
        "D": set(),
        "NH_pair": set(),
        "inner_T2_N_multi": set(),
    }
    by_group_view = {}
    for view in views:
        if view.get("kind") not in {"D", "N", "H"}:
            continue
        by_group_view[(view["group_key"], view["task"], view["kind"], view["placement"])] = view
    # S=YES only when every required action for that view is an imported YES.
    view_yes = {}
    for key, action_keys in actions_by_view.items():
        if not action_keys:
            view_yes[key] = False
            continue
        view_yes[key] = all(accepted.get(action_key) == "YES" for action_key in action_keys)
    fit_n_yes = set()
    fit_h_yes = set()
    for (group, task, kind, placement), view in by_group_view.items():
        yes = view.get("I") == 1 and view.get("F") == 1 and view_yes.get((view["uid"], kind), False)
        if not yes:
            continue
        if placement == "fit" and task == "T2" and kind == "N":
            groups["T2_N"].add(group)
            fit_n_yes.add(group)
            if int(view.get("n") or 0) >= 2:
                groups["T2_N_multi"].add(group)
        if placement == "fit" and task == "T1" and kind == "D":
            groups["D"].add(group)
        if placement == "fit" and task == "T2" and kind == "H":
            fit_h_yes.add(group)
        if placement == "inner_dev" and task == "T2" and kind == "N" and int(view.get("n") or 0) >= 2:
            groups["inner_T2_N_multi"].add(group)
    groups["NH_pair"] = fit_n_yes & fit_h_yes
    return {key: len(value) for key, value in groups.items()}


def decide_g0(run_dir: Path, config: dict | None = None) -> dict:
    run_dir = Path(run_dir)
    audit_path = run_dir / "E0" / "audit.json"
    audit = _read(audit_path)
    missing = []
    reasons = []
    measured = {}
    status = Status.HOLD
    reason_code = "audit_missing"
    certified = {key: 0 for key in ("T2_N", "T2_N_multi", "D", "NH_pair", "inner_T2_N_multi")}
    artifacts = []
    input_sha = None
    if audit is None:
        missing.append("E0/audit.json")
    if config is None:
        missing.append("config")
        reasons.append("config")
    private = None
    if config is not None:
        try:
            private = require_private_root(config, run_dir.name, create=False)
        except PrivateRootError as exc:
            missing.append("private_reviews_root")
            reasons.append("private_root")
            measured["private_root_error"] = str(exc)
    if audit is not None:
        artifacts.append("E0/audit.json")
        input_sha = audit.get("input_sha256")
        measured = {
            "split_ok": audit.get("split_ok"),
            "replay_failures": len(audit.get("replay_failures") or []),
            "schema_drift": audit.get("schema_drift"),
            "reverse_mismatch": audit.get("reverse_mismatch"),
            "oracle_ok": (audit.get("oracle") or {}).get("ok"),
            "fit_unrepresentable": audit.get("fit_unrepresentable"),
            "I_status": audit.get("I_status"),
            "prompt_hashes": audit.get("prompt_hashes"),
        }
        if not audit.get("split_ok"):
            reasons.append("split")
        if audit.get("replay_failures"):
            reasons.append("replay")
        if audit.get("schema_drift"):
            reasons.append("schema_drift")
        if audit.get("reverse_mismatch") or not (audit.get("oracle") or {}).get("ok"):
            reasons.append("reverse_check")
        unfit = audit.get("fit_unrepresentable") or {}
        counts = audit.get("fit_unrepresentable_counts") or {}
        totals = counts.get("total") or {}
        if totals.get("T1") != 385 or totals.get("T2") != 385:
            reasons.append("F_denominator")
        for task, rate in unfit.items():
            if rate is None:
                reasons.append(f"F_missing_{task}")
            elif rate > 0.10:
                reasons.append(f"F_{task}")
        if audit.get("I_status") != "DONE":
            reasons.append("I")
        if audit.get("validation_reference_opened"):
            reasons.append("validation_reference")
        six = audit.get("six_field_diagnostic") or {}
        if six and (audit.get("dev_stats") or {}).get("added") == six.get("added"):
            reasons.append("six_field_isolation")
    receipts = sorted((run_dir / "review_receipts").glob("*.json")) if (run_dir / "review_receipts").is_dir() else []
    if receipts:
        artifacts.append("review_receipts/")
    review_complete = False
    if private is not None and audit is not None:
        views_path = private / "e0" / "views.jsonl"
        expected_sha = (audit.get("row_artifact_sha256") or {}).get("views_sha256")
        if not views_path.is_file():
            missing.append("private_e0_views")
            reasons.append("row_audit")
        elif expected_sha and _sha(views_path) != expected_sha:
            reasons.append("row_audit_hash")
        else:
            views = _load_jsonl(views_path)
            accepted = {}
            pending_receipt = False
            protocol_ok = True
            if not receipts:
                pending_receipt = True
            review_receipts = [path for path in receipts if path.name != "stage.json"]
            if not review_receipts:
                pending_receipt = True
            for receipt_path in review_receipts:
                receipt = _read(receipt_path) or {}
                batch_id = receipt.get("batch_id") or receipt_path.stem
                if not is_supported_protocol(receipt.get("review_protocol")):
                    protocol_ok = False
                    pending_receipt = True
                    continue
                verified = verify_imported_batch(config, private, run_dir, batch_id)
                if not verified.get("ok"):
                    pending_receipt = True
                    continue
                accepted.update(verified.get("accepted") or {})
            actions_by_view = {}
            metadata_ok = True
            metadata_failures = []
            views_bundle = load_trusted_views(private, run_dir)
            if views_bundle.get("status") != "PASS":
                metadata_ok = False
                metadata_failures.append(views_bundle.get("reason") or "e0_views_untrusted")
            outbox = private / "outbox"
            if outbox.is_dir():
                for batch in sorted(path for path in outbox.iterdir() if path.is_dir()):
                    checked = validate_batch_metadata(
                        batch,
                        batch_id=batch.name,
                        views_bundle=views_bundle,
                    )
                    if not metadata_allows_g0_index(checked):
                        metadata_ok = False
                        pending_receipt = True
                        metadata_failures.append(batch.name)
                        continue
                    index_path = batch / "row_index.json"
                    index = (_read(index_path) or {}).get("rows") or {}
                    for key, meta in index.items():
                        actions_by_view.setdefault((meta["uid"], meta["view"]), []).append(key)
            measured["review_metadata_ok"] = metadata_ok
            if metadata_failures:
                measured["review_metadata_failures"] = metadata_failures
            if not metadata_ok:
                pending_receipt = True
            label_null = audit.get("label_null_review") or {}
            measured["label_null_status"] = label_null.get("status") or "PENDING"
            measured["validation_semantic_status"] = "PENDING"
            measured["e4_qa_status"] = "PENDING"
            measured["review_protocol"] = {
                "imported_v2": REVIEW_PROTOCOL_V2,
                "remaining_v3": REVIEW_PROTOCOL_V3,
            }
            if pending_receipt or not accepted or not protocol_ok:
                reasons.append("S")
            else:
                certified = _view_certified(views, accepted, actions_by_view)
                review_complete = True
            if measured["label_null_status"] != "PENDING":
                reasons.append("label_null")
            measured["certified"] = certified
            measured["review_complete"] = review_complete
    else:
        reasons.append("S")
        measured["certified"] = certified
    for key, need in THRESHOLDS.items():
        if key == "fit_unrepresentable_max":
            continue
        if certified.get(key, 0) < need:
            reasons.append(key)
    if "private_root" in reasons or missing:
        status = Status.BLOCKED if "private_root" in reasons or "E0/audit.json" in missing else Status.HOLD
        reason_code = "blocked:" + ",".join(reasons or missing)
    elif reasons:
        status = Status.HOLD
        reason_code = "pending:" + ",".join(reasons)
    else:
        status = Status.PASS
        reason_code = "g0_requirements_met"
    decision = {
        "gate": "G0",
        "status": status.value,
        "reason_code": reason_code,
        "measured": measured,
        "thresholds": THRESHOLDS,
        "denominators": (audit or {}).get("denominators"),
        "missing": missing,
        "input_sha256": input_sha,
        "artifacts": artifacts,
        "artifact_sha256": {
            **{name: _sha(run_dir / name) for name in artifacts if (run_dir / name).is_file()},
            **{
                f"review_receipts/{path.name}": _sha(path)
                for path in sorted((run_dir / "review_receipts").glob("*.json"))
                if path.name != "stage.json"
            },
        },
        "resume_command": resume_g0(run_dir.name),
        "protocol": "gmem-3.0",
        "note": "Pending AI model review is not a NO. Certified counts are independent source groups. This gate is not human review.",
    }
    return _write_gate(run_dir, decision)


def _require_file(path: Path, missing: list, reasons: list, label: str) -> dict | None:
    payload = _read(path)
    if payload is None:
        missing.append(label)
        reasons.append(label)
    return payload


def decide_g1(run_dir: Path, config: dict | None = None) -> dict:
    run_dir = Path(run_dir)
    missing = []
    reasons = []
    measured = {}
    artifacts = []
    blocked = False
    g0 = _read(run_dir / "decisions" / "G0.json")
    if not g0 or g0.get("status") != Status.PASS.value:
        reasons.append("G0")
    private = None
    if config is None:
        missing.append("config")
        reasons.append("config")
    else:
        try:
            private = require_private_root(config, run_dir.name, create=False)
        except PrivateRootError as exc:
            missing.append("private_reviews_root")
            reasons.append("private_root")
            measured["private_root_error"] = str(exc)

    required = {
        "alignment_ar": run_dir / "E1" / "alignment_ar.json",
        "alignment_illada": run_dir / "E1" / "alignment_illada.json",
        "sentinel": run_dir / "E1" / "sentinel.json",
        "canvas": run_dir / "E1" / "canvas.json",
        "lengths": run_dir / "E1" / "lengths.json",
        "lora": run_dir / "E1" / "lora.json",
        "reload": run_dir / "E1" / "reload.json",
        "multiwoz": run_dir / "E1" / "multiwoz_summary.json",
        "oom_recovery": run_dir / "E1" / "oom_recovery.json",
    }
    loaded = {}
    for label, path in required.items():
        payload = _require_file(path, missing, reasons, label)
        loaded[label] = payload
        if payload is not None:
            artifacts.append(str(path.relative_to(run_dir)))
            if payload.get("technical_only") and label in {"lora", "reload", "canvas", "lengths"}:
                reasons.append(f"{label}_technical_only")
            if label in {"canvas", "lengths"} and not payload.get("real_fit"):
                reasons.append(f"{label}_not_real_fit")
            if payload.get("ok") is False and label not in {"lengths", "canvas", "oom_recovery"}:
                reasons.append(label)
    # summary.json is display only.
    summary = _read(run_dir / "E1" / "summary.json")
    measured["summary_ignored_for_pass"] = True
    measured["summary_present"] = summary is not None

    length_reasons = check_lengths(loaded.get("lengths"))
    reasons.extend(length_reasons)
    measured["length_reasons"] = length_reasons

    canvas = loaded.get("canvas") or {}
    if canvas:
        illada = (canvas.get("models") or {}).get("illada") or {}
        if illada.get("ok") is False:
            reasons.append("canvas")
        overflow_groups = [
            group
            for group in (illada.get("groups") or [])
            if any((row.get("reason") == "overflow") for row in (group.get("rows") or []))
        ]
        if overflow_groups:
            reasons.append("canvas_overflow")
            measured["canvas_overflow_groups"] = len(overflow_groups)

    if private is not None:
        for role in ("ar", "illada"):
            reasons.extend(verify_trace_hashes(run_dir, private, loaded.get("canvas"), "canvas", role))
            reasons.extend(verify_trace_hashes(run_dir, private, loaded.get("lengths"), "length", role))
        canvas_trace = load_json(private / "e1" / "canvas_trace_illada.json")
        canvas_trace_reasons = verify_canvas_trace(canvas_trace, loaded.get("canvas"))
        reasons.extend(canvas_trace_reasons)
        measured["canvas_trace_reasons"] = canvas_trace_reasons
        if canvas_trace is not None:
            measured["canvas_trace_sha256"] = sha256_file(private / "e1" / "canvas_trace_illada.json")
        length_trace = private / "e1" / "length_trace_illada.json"
        if length_trace.is_file():
            measured["length_trace_sha256"] = sha256_file(length_trace)

    oom = loaded.get("oom_recovery")
    if oom is not None:
        measured["oom_recovery"] = {
            "exhausted": oom.get("recovery_exhausted"),
            "ar_8k_ok": ((oom.get("models") or {}).get("ar") or {}).get("recovered_8k"),
            "illada_8k_ok": ((oom.get("models") or {}).get("illada") or {}).get("recovered_8k"),
        }
        if oom.get("recovery_exhausted") and not (
            ((oom.get("models") or {}).get("ar") or {}).get("recovered_8k")
            and ((oom.get("models") or {}).get("illada") or {}).get("recovered_8k")
        ):
            reasons.append("oom_8k")
            blocked = True
        elif not (
            ((oom.get("models") or {}).get("ar") or {}).get("recovered_8k")
            and ((oom.get("models") or {}).get("illada") or {}).get("recovered_8k")
        ):
            reasons.append("oom_8k")

    smoke = _read(run_dir / "E1" / "smoke.json")
    if smoke is None:
        reasons.append("smoke")
        missing.append("E1/smoke.json")
    elif smoke.get("status") != "PASS" or smoke.get("technical_only"):
        reasons.append("smoke")
    measured["artifacts_ok"] = {key: bool(value and value.get("ok", True)) for key, value in loaded.items()}
    # Deduplicate while preserving order.
    reasons = list(dict.fromkeys(reasons))
    missing = list(dict.fromkeys(missing))
    if "private_root" in reasons or any(item.startswith("alignment") or item in {"config"} for item in missing):
        status = Status.BLOCKED if "private_root" in reasons else Status.HOLD
    elif blocked:
        status = Status.BLOCKED
    elif reasons:
        status = Status.HOLD
    else:
        status = Status.PASS
    reason_code = "g1_requirements_met" if status == Status.PASS else ("blocked:" if status == Status.BLOCKED else "pending:") + ",".join(reasons)
    decision = {
        "gate": "G1",
        "status": status.value,
        "reason_code": reason_code,
        "measured": measured,
        "thresholds": {"primary_pair": ["ar", "illada"]},
        "denominators": None,
        "missing": missing,
        "input_sha256": None,
        "artifacts": artifacts,
        "artifact_sha256": {name: _sha(run_dir / name) for name in artifacts if (run_dir / name).is_file()},
        "resume_command": resume_g1(run_dir.name),
        "protocol": "gmem-3.0",
        "note": "Dream, MultiWOZ zero-shot scores, synthetic length forwards, and technical LoRA checks cannot pass G1.",
    }
    return _write_gate(run_dir, decision)
