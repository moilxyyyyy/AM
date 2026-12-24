"""H-only exploratory track. S_assumed is not a review result and not S=YES."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from gmem.datasets.alps_v3 import (
    SchemaError,
    load_inputs,
    load_split_lock,
    public_dialogue,
    track_dir,
)
from gmem.experiment.delta_oracle_v3 import input_hashes
from gmem.experiment.private_root import require_private_root
from gmem.manifests import write_json
from gmem.models.length_guard import measure_view, target_representable, view_payload
from gmem.models.prompt_v3 import encode_text, plan_json, prompt_hashes, special_token_strings
from gmem.models.views_v3 import build_h
from gmem.state.schema_v3 import SchemaDrift, full_target, plan_and_new, project_raw_item, replay_ok
from gmem.state.wire import dumps, escape_model_json, project_arm

PROTOCOL = "gmem-3.0-h-explore-s-assumed-v1"
FORMAL_PROTOCOL = "gmem-3.0"
BANNER = "EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS"
TRACK_STATUS = "EXPLORATORY_ONLY"
S_CERT = "NOT_REVIEWED"
S_ASSUMED = "YES_EXPLORATORY_ONLY"
REVIEW_STATUS = "NOT_RUN"
EXPECTED_SPLIT_SHA = "edfd4d15b5316ec0275739dd36cb0ba5770180ecc030b78d784f813279b98c09"
EXPECTED_INPUTS = {
    "split_lock": EXPECTED_SPLIT_SHA,
    "dev_t1_input": "acff03a053f507bf6a65c804a24507b8a50b58bc2cf48024b1cf4723e1d75a37",
    "dev_t2_input": "552373af949e6799143c35f8ed3720dbe640ef8da1d34a5d8104df3e80b89d5a",
    "dev_t1_reference": "270a3605b947fe9c0970a4db3d861e864b7a65ad5ca1a32e1426b7f8a26d517a",
    "dev_t2_reference": "7715db9e88b5e02291c142cb11a22b1f2d41ca72fad5d295b28abb5c2c5238c9",
}
ARMS = {
    "ar_v1": {"writer": "ar", "schema": "value_only", "tokenizer": "qwen"},
    "illada_v1": {"writer": "illada", "schema": "value_only", "tokenizer": "illada"},
    "ar_v3": {"writer": "ar", "schema": "value_label_time_scope", "tokenizer": "qwen"},
    "illada_v3": {"writer": "illada", "schema": "value_label_time_scope", "tokenizer": "illada"},
}
FORBIDDEN_RUNS = frozenset(
    {
        "v3_pilot42",
        "v3_pilot42_reaudit",
        "v3_pilot42_reaudit_ai01",
        "v3_pilot42_reaudit_private01",
        "v3_pilot42_reaudit_grok01",
        "pilot42",
        "pilot42_e0fix",
        "e1_pilot42",
    }
)
FORBIDDEN_PROMPT_MARKERS = (
    "S_assumed",
    "S_cert",
    "YES_EXPLORATORY_ONLY",
    "NOT_REVIEWED",
    '"evidence"',
    '"reasoning"',
    '"group_key"',
    '"benchmark_id"',
    '"support_id"',
    '"uid"',
)
TOKENIZER_KEYS = {"ar": "qwen", "illada": "illada"}


class ExploreError(RuntimeError):
    pass


def sha_bytes(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def group_hash(group_key: str) -> str:
    return sha_text("h-explore-group|" + group_key)


def assert_exploratory_config(config: dict) -> None:
    if config.get("protocol") != PROTOCOL:
        raise ExploreError("exploratory handler requires protocol " + PROTOCOL)
    if config.get("track_status") != TRACK_STATUS:
        raise ExploreError("track_status must be EXPLORATORY_ONLY")
    explore = config.get("explore") or {}
    if explore.get("split") != "fit" or explore.get("task") != "T2" or explore.get("view") != "H":
        raise ExploreError("exploratory track accepts only fit/T2/H")
    if explore.get("S_cert") != S_CERT or explore.get("S_assumed") != S_ASSUMED:
        raise ExploreError("S_assumed and S_cert must stay separated")
    if int(config.get("context_cap", 0)) != 8192:
        raise ExploreError("context_cap must remain 8192")
    if int(config.get("training", {}).get("epochs", 0)) != 3:
        raise ExploreError("exploratory training budget must keep epochs=3")
    if float(config.get("training", {}).get("lr", 0)) != 5.0e-5:
        raise ExploreError("exploratory training budget must keep lr=5e-5")


def assert_run_isolated(run_name: str, run_dir: Path) -> None:
    if run_name in FORBIDDEN_RUNS:
        raise ExploreError(f"exploratory run cannot reuse formal or historical run {run_name}")
    if not str(run_name).startswith("v3_h_exploratory_"):
        raise ExploreError("exploratory run name must start with v3_h_exploratory_")
    resolved = Path(run_dir).resolve()
    for banned in FORBIDDEN_RUNS:
        if banned in resolved.parts:
            raise ExploreError(f"exploratory artifacts cannot be written under {banned}")


def formal_training_eligible(row: dict) -> bool:
    """Formal v3.2 filter. S_assumed is never accepted."""
    if not isinstance(row, dict):
        return False
    if row.get("protocol") == PROTOCOL:
        return False
    if row.get("S_assumed") not in (None, "", False):
        return False
    if row.get("track_status") == TRACK_STATUS:
        return False
    return (
        row.get("I") == 1
        and row.get("S_cert") == "YES"
        and row.get("F") == 1
        and row.get("split") == "fit"
    )


def exploratory_training_eligible(row: dict) -> bool:
    if not isinstance(row, dict):
        return False
    if row.get("protocol") != PROTOCOL:
        return False
    if row.get("S_cert") != S_CERT or row.get("S_assumed") != S_ASSUMED:
        return False
    if row.get("S_cert") == "YES" or row.get("S") == "YES":
        return False
    arms = row.get("F_by_arm") or {}
    return (
        row.get("split") == "fit"
        and row.get("task") == "T2"
        and row.get("view") == "H"
        and row.get("I_common") == 1
        and all(arms.get(name) == 1 for name in ARMS)
    )


def provenance_fields(group_key: str, uid: str, i_common: int, f_by_arm: dict) -> dict:
    return {
        "protocol": PROTOCOL,
        "track_status": TRACK_STATUS,
        "banner": BANNER,
        "split": "fit",
        "task": "T2",
        "view": "H",
        "uid": uid,
        "group_key": group_key,
        "group_hash": group_hash(group_key),
        "I_common": int(i_common),
        "F_by_arm": {name: int(f_by_arm.get(name, 0)) for name in ARMS},
        "S_cert": S_CERT,
        "S_assumed": S_ASSUMED,
        "review_status": REVIEW_STATUS,
        "review_receipt": None,
    }


def load_tokenizers(config: dict) -> dict:
    from transformers import AutoTokenizer

    tokenizers = {}
    for name in ("qwen", "illada"):
        path = Path(config["paths"][name])
        if not (path / "config.json").is_file() and not (path / "tokenizer_config.json").is_file():
            raise ExploreError(f"tokenizer snapshot missing: {name}")
        tokenizer = AutoTokenizer.from_pretrained(
            str(path), local_files_only=True, trust_remote_code=name == "illada"
        )
        if getattr(tokenizer, "truncation", False):
            tokenizer.truncation = False
        tokenizers[name] = tokenizer
    return tokenizers


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def load_fit_t2(config: dict) -> tuple[list[dict], dict, dict]:
    """Load fit T2 inputs and gold only. Validation references stay sealed."""
    package = Path(config["paths"]["package_root"])
    vendor = Path(config["paths"]["vendor"])
    lock_path = package / config["paths"]["split_lock"]
    lock_rows = load_split_lock(lock_path)
    hashes = input_hashes(vendor, lock_path)
    for key, expected in EXPECTED_INPUTS.items():
        if hashes.get(key) != expected:
            raise ExploreError(f"source hash mismatch for {key}")
    t1 = load_inputs(vendor, "dev", "T1", lock_rows)
    t2 = load_inputs(vendor, "dev", "T2", lock_rows)
    fit_t1 = [row for row in t1 if row["placement"] == "fit"]
    fit_t2 = [row for row in t2 if row["placement"] == "fit"]
    if len(fit_t1) != 385 or len(fit_t2) != 385:
        raise ExploreError("fit T1/T2 counts drifted from the frozen split")
    t1_groups = {row["group_key"] for row in fit_t1}
    t2_groups = {row["group_key"] for row in fit_t2}
    if t1_groups != t2_groups:
        raise ExploreError("fit T1/T2 source-group mapping is incomplete")
    if len({row["uid"] for row in fit_t2}) != len(fit_t2):
        raise ExploreError("duplicate fit T2 uid")
    other = {row["group_key"] for row in t2 if row["placement"] != "fit"}
    leaked = t2_groups.intersection(other)
    if leaked:
        raise ExploreError("fit source groups leaked into another placement")
    val_ref = track_dir(vendor, "validation", "T2") / "reference_output.jsonl"
    opened_validation = False
    gold_all = _load_fit_gold_only(vendor, fit_t2)
    return fit_t2, gold_all, {
        "lock_path": str(lock_path),
        "hashes": hashes,
        "n_fit_t1": len(fit_t1),
        "n_fit_t2": len(fit_t2),
        "validation_reference_opened": opened_validation,
        "validation_reference_exists": val_ref.is_file(),
        "fit_t1_groups": sorted(t1_groups),
    }


def _load_fit_gold_only(vendor: Path, fit_rows: list[dict]) -> dict[str, dict]:
    path = track_dir(vendor, "dev", "T2") / "reference_output.jsonl"
    indexed = {}
    for row in _read_jsonl(path):
        benchmark_id = str(row.get("benchmark_id") or "")
        if not benchmark_id:
            raise SchemaError("reference row missing benchmark_id")
        if benchmark_id in indexed:
            raise SchemaError(f"duplicate reference id {benchmark_id}")
        indexed[benchmark_id] = row
    gold = {}
    for source in fit_rows:
        if source["placement"] != "fit" or source["task"] != "T2":
            raise ExploreError("gold loader received a non-fit T2 row")
        raw = indexed.get(source["benchmark_id"])
        if raw is None:
            raise SchemaError(f"missing reference for {source['benchmark_id']}")
        payload = raw.get("gold")
        if not isinstance(payload, dict) or not isinstance(payload.get("answer"), list):
            raise SchemaError("T2 gold.answer is not a list")
        items = []
        flags = []
        for item in payload["answer"]:
            wire, flag = project_raw_item(item)
            items.append(wire)
            flags.append(flag)
        gold[source["uid"]] = {"uid": source["uid"], "items": items, "flags": flags}
    return gold


def _decode_json(tokenizer, text: str):
    ids = encode_text(tokenizer, text)
    decoded = tokenizer.decode(ids, skip_special_tokens=True)
    return json.loads(decoded), ids


def roundtrip_targets(tokenizer, old: list, gold: list, arm: str) -> dict:
    specials = special_token_strings(tokenizer)
    plan, new = plan_and_new(old, gold, arm)
    reasons = []
    try:
        full_items = [project_arm(item, arm) for item in full_target(old, plan, new)]
        full_text = escape_model_json(dumps(full_items), specials)
        parsed_full, _ = _decode_json(tokenizer, full_text)
        if parsed_full != full_items:
            reasons.append("full_roundtrip")
        plan_text = escape_model_json(plan_json(plan), specials)
        parsed_plan, _ = _decode_json(tokenizer, plan_text)
        if parsed_plan != {"drop": list(plan["drop"]), "n": int(plan["n"])}:
            reasons.append("plan_roundtrip")
        for item in new:
            slot = project_arm(item, arm)
            slot_text = escape_model_json(dumps(slot), specials)
            parsed_slot, _ = _decode_json(tokenizer, slot_text)
            if parsed_slot != slot:
                reasons.append("fill_roundtrip")
                break
        if not replay_ok(old, gold, arm):
            reasons.append("replay")
    except (ValueError, json.JSONDecodeError, SchemaDrift) as exc:
        reasons.append(f"roundtrip_error:{type(exc).__name__}")
    drop = plan["drop"]
    if any((not isinstance(index, int)) or index < 0 or index >= len(old) for index in drop):
        reasons.append("illegal_drop")
    if len(drop) != len(set(drop)):
        reasons.append("illegal_drop")
    if not isinstance(plan["n"], int) or plan["n"] < 0 or plan["n"] > 6 or plan["n"] != len(new):
        reasons.append("illegal_plan")
    return {
        "ok": not reasons,
        "reason": ",".join(reasons),
        "plan": {"drop": list(plan["drop"]), "n": int(plan["n"])},
        "n_new": len(new),
        "arm": arm,
    }


def measure_group(source: dict, gold_row: dict, tokenizers: dict, cap: int) -> dict:
    view = build_h(source)
    measured = measure_view(view, {"ar": tokenizers["qwen"], "illada": tokenizers["illada"]}, cap)
    i_ar = int(measured["models"]["ar"]["fits"])
    i_illada = int(measured["models"]["illada"]["fits"])
    i_common = int(i_ar == 1 and i_illada == 1)
    f_by_arm = {}
    f_detail = {}
    exclusions = []
    if i_ar != 1:
        exclusions.append("overflow_ar")
    if i_illada != 1:
        exclusions.append("overflow_illada")
    old = source["old_items"]
    gold = gold_row["items"]
    for arm_name, spec in ARMS.items():
        tokenizer = tokenizers[spec["tokenizer"]]
        plan, new = plan_and_new(old, gold, spec["schema"])
        representable = target_representable(tokenizer, "T2", old, gold, plan, new, spec["schema"])
        trip = roundtrip_targets(tokenizer, old, gold, spec["schema"])
        ok = int(representable["F"] == 1 and trip["ok"])
        f_by_arm[arm_name] = ok
        f_detail[arm_name] = {
            "F": representable["F"],
            "reason": representable["reason"] or trip["reason"],
            "roundtrip_ok": trip["ok"],
            "n": plan["n"],
        }
        if ok != 1:
            reason = representable["reason"] or trip["reason"] or "F"
            if "slot_width" in reason:
                exclusions.append("target_overwidth")
            elif "illegal" in reason or "insert_cap" in reason or "plan_width" in reason:
                exclusions.append("illegal_plan")
            elif "roundtrip" in reason or "replay" in reason:
                exclusions.append("schema_error")
            else:
                exclusions.append("F_" + arm_name)
    record = provenance_fields(source["group_key"], source["uid"], i_common, f_by_arm)
    record.update(
        {
            "I_AR": i_ar,
            "I_iLLaDA": i_illada,
            "visible_hash": view["visible_hash"],
            "lengths": {
                "ar": {k: measured["models"]["ar"][k] for k in ("L_max", "overflow", "fits")},
                "illada": {k: measured["models"]["illada"][k] for k in ("L_max", "overflow", "fits")},
            },
            "F_detail": f_detail,
            "exclusions": sorted(set(exclusions)),
            "in_H_common": int(exploratory_training_eligible({**record, "F_by_arm": f_by_arm, "I_common": i_common})),
        }
    )
    if record["S_cert"] == "YES" or record.get("S") == "YES":
        raise ExploreError("exploratory record forged S=YES")
    return record


def assign_weights(rows: list[dict]) -> list[dict]:
    by_group = {}
    for row in rows:
        by_group.setdefault(row["group_key"], []).append(row)
    n_rows = len(rows)
    n_groups = len(by_group)
    if n_groups == 0:
        return []
    scale = n_rows / n_groups
    out = []
    for group_key, items in by_group.items():
        mode_count = len(items)
        raw = 1.0 / mode_count
        raw_sum = 0.0
        for item in items:
            copied = dict(item)
            copied["raw_weight"] = raw
            copied["weight"] = raw * scale
            raw_sum += raw
            out.append(copied)
        if abs(raw_sum - 1.0) > 1e-9:
            raise ExploreError(f"raw weights for {group_key} do not sum to 1")
    mean = sum(row["weight"] for row in out) / len(out)
    if abs(mean - 1.0) > 1e-9:
        raise ExploreError("scaled weights do not have mean 1")
    return out


def build_training_rows(sources: list[dict], gold: dict, records: list[dict], schema: str) -> list[dict]:
    by_uid = {row["uid"]: row for row in sources}
    rows = []
    for record in records:
        if record.get("in_H_common") != 1:
            continue
        source = by_uid[record["uid"]]
        plan, new = plan_and_new(source["old_items"], gold[source["uid"]]["items"], schema)
        modes = ["FULL", "PLAN"]
        if plan["n"] > 0:
            modes.append("FILL")
        full_items = [project_arm(item, schema) for item in full_target(source["old_items"], plan, new)]
        fill_items = [project_arm(item, schema) for item in new]
        for mode in modes:
            if mode == "FULL":
                target = full_items
            elif mode == "PLAN":
                target = {"drop": list(plan["drop"]), "n": int(plan["n"])}
            else:
                target = fill_items
            row = {
                "uid": source["uid"],
                "group_key": source["group_key"],
                "task": "T2",
                "view_id": "H",
                "mode": mode,
                "view_hash": record["visible_hash"],
                "schema": schema,
                "plan": {"drop": list(plan["drop"]), "n": int(plan["n"])},
                "target": target,
                "protocol": PROTOCOL,
                "track_status": TRACK_STATUS,
                "S_cert": S_CERT,
                "S_assumed": S_ASSUMED,
            }
            rows.append(row)
    return assign_weights(rows)


def prompt_contains_forbidden(text: str) -> list[str]:
    hits = []
    lowered = text
    for marker in FORBIDDEN_PROMPT_MARKERS:
        if marker in lowered:
            hits.append(marker)
    return hits


def render_h_prompt_payload(source: dict, tokenizer) -> str:
    view = build_h(source)
    payload = view_payload(view, special_token_strings(tokenizer))
    hits = prompt_contains_forbidden(payload)
    if hits:
        raise ExploreError(f"H payload contains forbidden markers: {hits}")
    public = dumps(
        {
            "O": source["old_items"],
            "H": public_dialogue(source["old_dialogue"]),
            "N": public_dialogue(source["new_dialogue"]),
            "D": [],
        }
    )
    if prompt_contains_forbidden(public):
        raise ExploreError("public H payload contains forbidden markers")
    return payload


def exclusion_counts(records: list[dict]) -> dict:
    counts = Counter()
    for record in records:
        if record.get("in_H_common") == 1:
            continue
        reasons = record.get("exclusions") or ["unspecified"]
        for reason in reasons:
            counts[reason] += 1
    return dict(sorted(counts.items()))


def summarize_records(records: list[dict]) -> dict:
    n = len(records)
    h_common = [row for row in records if row.get("in_H_common") == 1]
    return {
        "banner": BANNER,
        "protocol": PROTOCOL,
        "track_status": TRACK_STATUS,
        "fit_t2_groups": n,
        "I_AR": sum(row["I_AR"] for row in records),
        "I_iLLaDA": sum(row["I_iLLaDA"] for row in records),
        "I_common": sum(row["I_common"] for row in records),
        "F_by_arm": {name: sum(row["F_by_arm"][name] for row in records) for name in ARMS},
        "H_common": len(h_common),
        "H_common_ratio": (len(h_common) / n) if n else 0.0,
        "exclusions": exclusion_counts(records),
        "S_cert_NOT_REVIEWED": sum(row["S_cert"] == S_CERT for row in records),
        "S_assumed_YES_EXPLORATORY_ONLY": sum(row["S_assumed"] == S_ASSUMED for row in records),
        "S_YES_forged": sum(row.get("S") == "YES" or row.get("S_cert") == "YES" for row in records),
    }


def run_exp0(config: dict, run_dir: Path) -> dict:
    assert_exploratory_config(config)
    assert_run_isolated(run_dir.name, run_dir)
    private = require_private_root(config, run_dir.name, create=True)
    sources, gold, meta = load_fit_t2(config)
    tokenizers = load_tokenizers(config)
    cap = int(config["context_cap"])
    records = []
    for index, source in enumerate(sources):
        if index % 20 == 0:
            print(f"EXP0 H lengths {index}/{len(sources)}", flush=True)
        records.append(measure_group(source, gold[source["uid"]], tokenizers, cap))
    if any(row["S_cert"] != S_CERT or row["S_assumed"] != S_ASSUMED for row in records):
        raise ExploreError("S schema assertion failed")
    if any(row.get("S") == "YES" or row["S_cert"] == "YES" for row in records):
        raise ExploreError("formal S was written during EXP0")
    summary = summarize_records(records)
    summary.update(
        {
            "status": "PASS" if summary["H_common"] > 0 and summary["S_YES_forged"] == 0 else "BLOCKED",
            "split_lock_sha256": meta["hashes"]["split_lock"],
            "input_sha256": meta["hashes"],
            "prompt_hashes": prompt_hashes(),
            "validation_reference_opened": False,
            "n_fit_t1": meta["n_fit_t1"],
            "n_fit_t2": meta["n_fit_t2"],
        }
    )
    private_e0 = private / "exp0"
    private_e0.mkdir(parents=True, exist_ok=True)
    private_path = private_e0 / "h_records.jsonl"
    with private_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(dumps(record) + "\n")
    public_rows = []
    for record in records:
        public_rows.append(
            {
                "group_hash": record["group_hash"],
                "I_AR": record["I_AR"],
                "I_iLLaDA": record["I_iLLaDA"],
                "I_common": record["I_common"],
                "F_by_arm": record["F_by_arm"],
                "in_H_common": record["in_H_common"],
                "exclusions": record["exclusions"],
                "S_cert": record["S_cert"],
                "S_assumed": record["S_assumed"],
                "visible_hash": record["visible_hash"],
            }
        )
    public_path = run_dir / "EXP0" / "h_manifest.jsonl"
    public_path.parent.mkdir(parents=True, exist_ok=True)
    with public_path.open("w", encoding="utf-8") as handle:
        for row in public_rows:
            handle.write(dumps(row) + "\n")
    summary["private_records_sha256"] = sha_bytes(private_path)
    summary["public_manifest_sha256"] = sha_bytes(public_path)
    write_json(run_dir / "EXP0" / "summary.json", summary)
    write_json(run_dir / "EXP0" / "exclusions.json", {"banner": BANNER, "counts": summary["exclusions"]})
    return summary


def freeze_h_common(config: dict, run_dir: Path) -> dict:
    assert_exploratory_config(config)
    assert_run_isolated(run_dir.name, run_dir)
    exp0 = json.loads((run_dir / "EXP0" / "summary.json").read_text(encoding="utf-8"))
    exp1 = json.loads((run_dir / "EXP1" / "summary.json").read_text(encoding="utf-8"))
    if exp0.get("status") != "PASS":
        raise ExploreError("EXP0 has not passed")
    if exp1.get("status") != "PASS":
        raise ExploreError("EXP1 has not passed")
    private = require_private_root(config, run_dir.name, create=False)
    records = _read_jsonl(private / "exp0" / "h_records.jsonl")
    sources, gold, meta = load_fit_t2(config)
    common = [row for row in records if row.get("in_H_common") == 1]
    rows_by_schema = {}
    public_counts = {}
    for schema in ("value_only", "value_label_time_scope"):
        rows = build_training_rows(sources, gold, records, schema)
        rows_by_schema[schema] = rows
        public_counts[schema] = {
            "n_rows": len(rows),
            "n_groups": len({row["group_key"] for row in rows}),
            "modes": dict(Counter(row["mode"] for row in rows)),
            "weight_sum_by_group_ok": True,
        }
        path = private / "freeze" / f"rows_{schema}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(dumps(row) + "\n")
    v1_modes = {(row["group_key"], row["mode"]) for row in rows_by_schema["value_only"]}
    v3_modes = {(row["group_key"], row["mode"]) for row in rows_by_schema["value_label_time_scope"]}
    freeze = {
        "banner": BANNER,
        "protocol": PROTOCOL,
        "track_status": TRACK_STATUS,
        "status": "FROZEN",
        "H_common": len(common),
        "H_common_group_hashes": sorted(row["group_hash"] for row in common),
        "row_counts": public_counts,
        "schema_mode_sets_equal": v1_modes == v3_modes,
        "schema_mode_symmetric_difference": len(v1_modes.symmetric_difference(v3_modes)),
        "prompt_hashes": prompt_hashes(),
        "input_sha256": meta["hashes"],
        "config_sha256": sha_bytes(Path(config["_config_path"])) if config.get("_config_path") else None,
        "S_cert": S_CERT,
        "S_assumed": S_ASSUMED,
        "formal_e2f_started": False,
        "validation_started": False,
    }
    write_json(run_dir / "locks" / "H_common.json", freeze)
    write_json(private / "freeze" / "H_common_private.json", {"n": len(common), "uids": [row["uid"] for row in common]})
    return freeze
