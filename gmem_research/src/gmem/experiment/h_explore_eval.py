"""EXP2 exploratory evaluation for inner_dev T2-H. Not a formal E2V result."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from gmem.datasets.alps_v3 import load_gold, load_inputs, load_split_lock, project_raw_item
from gmem.experiment.delta_oracle_v3 import input_hashes
from gmem.experiment.h_explore import (
    EXPECTED_INPUTS,
    PROTOCOL,
    ExploreError,
    assert_exploratory_config,
    assert_run_isolated,
    load_tokenizers,
    sha_bytes,
)
from gmem.experiment.private_root import require_private_root
from gmem.manifests import write_json
from gmem.models.length_guard import measure_view, target_representable
from gmem.models.prompt_v3 import (
    chat_ids,
    encode_text,
    plan_json,
    prompt_hashes,
    special_token_strings,
)
from gmem.models.sampler_v3 import run_infill
from gmem.models.views_v3 import build_h
from gmem.models.length_guard import view_payload
from gmem.state.schema_v3 import canon_for, full_target, plan_and_new
from gmem.state.score_v3 import score_v1, score_v3
from gmem.state.wire import dumps, escape_model_json, project_arm

EVAL_PROTOCOL = "gmem-3.0-h-explore-eval-v1"
EVAL_BANNER = (
    "EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — INNER_DEV_H — TRAINING_DISJOINT — "
    "DEVELOPMENT_SET_NOT_FINAL_TEST — SINGLE_SEED — NOT_FOR_FORMAL_CLAIMS"
)
TRAIN_BANNER = "EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS"
ADAPTER_SHA = {
    "ar_v1": "70a9c6995a867d9d95bb7135e228ee051b4fecf99e5002d0043786bd3fb7ea77",
    "illada_v1": "da0a24b04bddad10f587307ad906510521405da3549b7c41c62b8b9e3fb517f4",
    "ar_v3": "1f764119e12aa8b812e854d8874fba22b579a63581122e104cc9b63701fceb17",
    "illada_v3": "ebb1d86dce061ff357c168d08f8e7a487831b8fd84415e3d770683c3c267607a",
}
REVISED_CKPT_SHA = {
    "ar_v1": "411468f70399dfce4220555e31035927d6a709355fe0848f384e4bd3c460babc",
    "illada_v1": "dfca5b897f08fd3a4c30967e141499733e2df9a953de74a9f6a4b729985d18a8",
    "ar_v3": "d50cac156970a642b4ede542fff915da48dd1e141f65fba39a0a3590adff0990",
    "illada_v3": "b0e149080bf41ecffee9ea6dafac4a7920a5cf55562c56742814be3228abb123",
}
RECEIPT_SHA_CLUE = "33b96d66f6fe8ad74b71fcb8a323f11aa4e34e68174931b6a9d0a9ceedf7cfc7"
ARMS = {
    "ar_v1": {"role": "ar", "schema": "value_only", "model_key": "qwen", "adapter": "ar_v1"},
    "illada_v1": {"role": "illada", "schema": "value_only", "model_key": "illada", "adapter": "illada_v1"},
    "ar_v3": {"role": "ar", "schema": "value_label_time_scope", "model_key": "qwen", "adapter": "ar_v3"},
    "illada_v3": {"role": "illada", "schema": "value_label_time_scope", "model_key": "illada", "adapter": "illada_v3"},
}
WIDTH = {"FULL": 640, "PLAN": 96, "FILL": 96}


def _sha_file(path: Path) -> str:
    return sha_bytes(path)


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    if not path.is_file():
        return rows
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(dumps(row) + "\n")


def load_inner_dev_t2(config: dict) -> tuple[list[dict], dict]:
    package = Path(config["paths"]["package_root"])
    vendor = Path(config["paths"]["vendor"])
    lock_rows = load_split_lock(package / config["paths"]["split_lock"])
    hashes = input_hashes(vendor, package / config["paths"]["split_lock"])
    for key, expected in EXPECTED_INPUTS.items():
        if hashes.get(key) != expected:
            raise ExploreError(f"source hash mismatch for {key}")
    rows = load_inputs(vendor, "dev", "T2", lock_rows)
    inner = [row for row in rows if row["placement"] == "inner_dev"]
    if len(inner) != 69:
        raise ExploreError(f"inner_dev T2 count drifted: {len(inner)}")
    # Gold is loaded only for scoring namespaces. Callers that generate must not use it.
    gold_all = load_gold(vendor, "dev", "T2", rows)
    gold = {row["uid"]: gold_all[row["uid"]] for row in inner}
    return inner, gold


def verify_isolation(config: dict) -> dict:
    package = Path(config["paths"]["package_root"])
    lock_rows = load_split_lock(package / config["paths"]["split_lock"])
    fit = {row["group_id"] for row in lock_rows if row["task"] == "T2" and row["placement"] == "fit"}
    inner = {row["group_id"] for row in lock_rows if row["task"] == "T2" and row["placement"] == "inner_dev"}
    val = {row["group_id"] for row in lock_rows if row["task"] == "T2" and row["placement"] == "validation"}
    overlap = {
        "fit_inner": sorted(fit & inner),
        "fit_val": sorted(fit & val),
        "inner_val": sorted(inner & val),
    }
    if any(overlap.values()):
        raise ExploreError(f"split group overlap: {overlap}")
    return {"fit_t2": len(fit), "inner_t2": len(inner), "validation_t2": len(val), "overlap": overlap}


def load_v2_ledger(config: dict) -> dict:
    project = Path(config["paths"]["project_root"])
    receipt = project / "gmem_research" / "runs" / "v3_pilot42_reaudit_grok01" / "review_receipts" / "inner-dev-H.json"
    ledger = project / "experiment_artifacts" / "v3_pilot42_reaudit_grok01" / "imported" / "inner-dev-H.json"
    index = project / "experiment_artifacts" / "v3_pilot42_reaudit_grok01" / "outbox" / "inner-dev-H" / "row_index.json"
    if not receipt.is_file() or not ledger.is_file() or not index.is_file():
        raise ExploreError("inner-dev-H v2 receipt, ledger, or row index is missing")
    receipt_obj = json.loads(receipt.read_text(encoding="utf-8"))
    ledger_obj = json.loads(ledger.read_text(encoding="utf-8"))
    index_obj = json.loads(index.read_text(encoding="utf-8"))["rows"]
    if receipt_obj.get("status") != "IMPORTED":
        raise ExploreError("inner-dev-H receipt is not IMPORTED")
    if receipt_obj.get("review_protocol") != "gmem-ai-gemini-grok-chatgpt-v2":
        raise ExploreError("inner-dev-H receipt is not the historical v2 protocol")
    if ledger_obj.get("review_protocol") != "gmem-ai-gemini-grok-chatgpt-v2":
        raise ExploreError("inner-dev-H ledger is not the historical v2 protocol")
    accepted = ledger_obj.get("accepted") or {}
    if set(accepted) != set(index_obj):
        raise ExploreError("inner-dev-H ledger row keys do not match the frozen row index")
    receipt_sha = _sha_file(receipt)
    return {
        "receipt_path": str(receipt),
        "ledger_path": str(ledger),
        "index_path": str(index),
        "receipt_sha256": receipt_sha,
        "ledger_sha256": _sha_file(ledger),
        "index_sha256": _sha_file(index),
        "receipt_sha_matches_handoff_clue": receipt_sha == RECEIPT_SHA_CLUE,
        "review_protocol_v2": "gmem-ai-gemini-grok-chatgpt-v2",
        "accepted": accepted,
        "index": index_obj,
        "n_rows": len(accepted),
        "n_source_groups": receipt_obj.get("n_source_groups"),
    }


def group_review_status(group_key: str, ledger: dict) -> dict:
    labels = []
    row_keys = []
    for row_key, meta in ledger["index"].items():
        if meta["group_key"] == group_key:
            labels.append(ledger["accepted"][row_key])
            row_keys.append(row_key)
    if not labels:
        status = "UNREVIEWED"
    elif all(label == "YES" for label in labels):
        status = "YES"
    elif any(label == "CONFLICT" for label in labels):
        status = "CONFLICT"
    elif any(label == "NO" for label in labels):
        status = "NO"
    elif any(label == "UNCLEAR" for label in labels):
        status = "UNCLEAR"
    else:
        status = "UNVERIFIED"
    return {
        "review_protocol_v2": ledger["review_protocol_v2"],
        "review_status_v2": status,
        "review_receipt_sha256": ledger["receipt_sha256"],
        "review_row_keys": sorted(row_keys),
        "n_review_rows": len(row_keys),
    }


def preflight_exp2(config: dict, run_dir: Path) -> dict:
    assert_exploratory_config(config)
    assert_run_isolated(run_dir.name, run_dir)
    exp0 = json.loads((run_dir / "EXP0" / "summary.json").read_text(encoding="utf-8"))
    exp1 = json.loads((run_dir / "EXP1" / "summary.json").read_text(encoding="utf-8"))
    freeze = json.loads((run_dir / "locks" / "H_common.json").read_text(encoding="utf-8"))
    if exp0.get("status") != "PASS" or exp1.get("status") != "PASS":
        raise ExploreError("EXP0 or EXP1 has not passed")
    if freeze.get("status") != "FROZEN" or freeze.get("H_common") != 309:
        raise ExploreError("H_common is not frozen at 309")
    arms = {}
    for arm, expected in ADAPTER_SHA.items():
        adapter = run_dir / "train" / arm / "adapter" / "adapter_model.safetensors"
        revised = run_dir / "audit" / "sft_metadata_revision_20261224" / "revised" / arm / "checkpoint.pt"
        provenance = run_dir / "train" / arm / "adapter" / "provenance.json"
        status = json.loads((run_dir / "train" / arm / "status.json").read_text(encoding="utf-8"))
        if _sha_file(adapter) != expected:
            raise ExploreError(f"{arm} adapter sha mismatch")
        if _sha_file(revised) != REVISED_CKPT_SHA[arm]:
            raise ExploreError(f"{arm} revised checkpoint sha mismatch")
        if not provenance.is_file():
            raise ExploreError(f"{arm} provenance missing")
        if status.get("status") != "PASS" or not (status.get("reload") or {}).get("reload_ok"):
            raise ExploreError(f"{arm} training or reload is not PASS")
        arms[arm] = {"adapter_sha256": expected, "revised_checkpoint_sha256": REVISED_CKPT_SHA[arm]}
    revision = run_dir / "audit" / "sft_metadata_revision_20261224" / "revision_audit.json"
    if not revision.is_file():
        raise ExploreError("revision_audit.json is missing")
    isolation = verify_isolation(config)
    ledger = load_v2_ledger(config)
    if not ledger["receipt_sha_matches_handoff_clue"]:
        raise ExploreError("inner-dev-H receipt sha does not match the live artifact check")
    return {
        "status": "PASS",
        "banner": EVAL_BANNER,
        "eval_protocol": EVAL_PROTOCOL,
        "arms": arms,
        "isolation": isolation,
        "receipt_sha256": ledger["receipt_sha256"],
        "ledger_sha256": ledger["ledger_sha256"],
        "revision_audit_sha256": _sha_file(revision),
        "prompt_hashes": prompt_hashes(),
        "validation_gold_opened": False,
    }


def write_eval_lock(config: dict, run_dir: Path, preflight: dict, manifest_sha: str) -> dict:
    lock = {
        "banner": EVAL_BANNER,
        "eval_protocol": EVAL_PROTOCOL,
        "train_protocol": PROTOCOL,
        "status": "LOCKED",
        "seed": 42,
        "bootstrap_seed": 2701,
        "permutation_seed": 2702,
        "context_cap": 8192,
        "decode_steps_candidates": [16, 32, 64],
        "methods": ["AF", "DF", "AA", "AD", "DA", "DD", "OA", "ODJ", "ODS", "EMPTY", "COPY", "DROP", "COUNT2"],
        "append_status": "BLOCKED",
        "append_reason": "no registered faithful H dialogue extractor; APPEND not invented from gold",
        "adapter_sha256": ADAPTER_SHA,
        "revised_checkpoint_sha256": REVISED_CKPT_SHA,
        "prompt_hashes": prompt_hashes(),
        "preflight": preflight,
        "evaluation_manifest_sha256": manifest_sha,
        "output_dir": str(run_dir / "evaluation"),
        "formal": False,
    }
    path = run_dir / "evaluation" / "locks" / "h_exploratory_eval_v1.json"
    if path.is_file():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if existing.get("status") != "LOCKED":
            raise ExploreError("evaluation lock exists but is not LOCKED")
        return existing
    write_json(path, lock)
    return lock


def build_manifest(config: dict, run_dir: Path, sources: list[dict], gold: dict, ledger: dict) -> list[dict]:
    tokenizers = load_tokenizers(config)
    rows = []
    for source in sources:
        view = build_h(source)
        measured = measure_view(view, {"ar": tokenizers["qwen"], "illada": tokenizers["illada"]}, 8192)
        review = group_review_status(source["group_key"], ledger)
        f_by_arm = {}
        for arm, spec in ARMS.items():
            tok = tokenizers["qwen" if spec["role"] == "ar" else "illada"]
            old = source["old_items"]
            plan, new = plan_and_new(old, gold[source["uid"]]["items"], spec["schema"])
            # F is diagnostic only and is computed in the scoring namespace later if needed.
            # Manifest stores F after gold is available to the lock builder, but generation must not read F to drop rows.
            rep = target_representable(tok, "T2", old, gold[source["uid"]]["items"], plan, new, spec["schema"])
            f_by_arm[arm] = int(rep["F"])
        i_ar = int(measured["models"]["ar"]["fits"])
        i_illada = int(measured["models"]["illada"]["fits"])
        rows.append(
            {
                "uid": source["uid"],
                "group_key": source["group_key"],
                "split": "inner_dev",
                "task": "T2",
                "view": "H",
                "visible_hash": view["visible_hash"],
                "I_AR": i_ar,
                "I_iLLaDA": i_illada,
                "I_common": int(i_ar == 1 and i_illada == 1),
                "F_by_arm": f_by_arm,
                "F_common": int(all(v == 1 for v in f_by_arm.values())),
                "review_protocol_v2": review["review_protocol_v2"],
                "review_status_v2": review["review_status_v2"],
                "review_receipt_sha256": review["review_receipt_sha256"],
                "review_row_keys": review["review_row_keys"],
                "S_cert": "NOT_APPLICABLE_V2_LEDGER_ONLY",
                "S_assumed": None,
            }
        )
    return rows


def population_flags(row: dict) -> dict:
    intact = row["I_common"] == 1
    reviewed_yes = row["review_status_v2"] == "YES"
    return {
        "ALL-H": True,
        "INTACT-H": intact,
        "REVIEWED-YES-v2": reviewed_yes,
        "PRIMARY-EXP-H": intact and reviewed_yes,
        "REVIEWED-YES-FIT-H": intact and reviewed_yes and row["F_common"] == 1,
        "UNREVIEWED/UNVERIFIED": row["review_status_v2"] in {"UNREVIEWED", "UNVERIFIED"},
    }
