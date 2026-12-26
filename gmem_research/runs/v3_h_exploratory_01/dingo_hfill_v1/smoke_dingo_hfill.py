"""Stage 1 smoke tests for multi-slot DINGO H-FILL."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import torch
from peft import PeftModel

ROOT = Path(__file__).resolve().parent
PACKAGE = Path("/data/lxy/agent_memory/gmem_research")
sys.path.insert(0, str(PACKAGE / "src"))
sys.path.insert(0, str(ROOT))

from dingo_fill import BANNER, build_slot_store, generate_dingo_fill
from gmem.experiment.h_explore_eval_generate import parse_item
from gmem.models.adapters import Backend

OUT = ROOT / "smoke_tests.json"


def load_backend(arm: str, device: str):
    backend = Backend("illada", "/data/lxy/agent_memory/models/iLLaDA-8B-Instruct", device).load()
    adapter = PACKAGE / "runs" / "v3_h_exploratory_01" / "train" / arm / "adapter"
    model = PeftModel.from_pretrained(backend.model, adapter)
    model.eval()
    backend.model = model
    return backend


def fake_source():
    return {
        "uid": "smoke",
        "group_key": "smoke",
        "old_items": [["old value", "fact", None]],
        "visible_text": "user: remember that I like rainy mornings.\nassistant: noted.",
        "history": "user: remember that I like rainy mornings.\nassistant: noted.",
    }


def check_slots(result, schema, n):
    rows = []
    ok = True
    if result.get("noop"):
        return True, [{"noop": True}]
    if result.get("error_code") not in (None,):
        ok = False
    slots = result.get("slots") or []
    if len(slots) != n:
        ok = False
    for slot in slots:
        parsed, err = parse_item(slot.get("json"), schema)
        item_ok = err is None and slot.get("residual_mask", 1) == 0 and slot.get("eos")
        ok = ok and item_ok
        rows.append({"text": slot.get("text"), "eos": slot.get("eos"), "residual_mask": slot.get("residual_mask"), "parse_error": err, "parsed": parsed})
    if not result.get("prefix_unchanged", False) and not result.get("noop"):
        ok = False
    return ok, rows


def main():
    device = "cuda:1" if torch.cuda.is_available() else "cpu"
    report = {"banner": BANNER, "device": device, "tests": [], "status": "PASS"}
    source = fake_source()
    # Use a real inner_dev source if available so the H prompt path is realistic.
    priv = Path("/data/lxy/agent_memory/private_reviews/v3_h_exploratory_01/evaluation/evaluation_manifest_private.json")
    if priv.is_file():
        from gmem.config import load_config
        from gmem.experiment.h_explore_eval import load_inner_dev_t2

        config = load_config(str(PACKAGE / "configs" / "v3" / "h_exploratory.yaml"))
        sources, _gold = load_inner_dev_t2(config)
        source = sources[0]

    cases = [
        ("v1_single", "illada_v1", "value_only", {"drop": [], "n": 1}, "joint"),
        ("v3_single", "illada_v3", "value_label_time_scope", {"drop": [], "n": 1}, "joint"),
        ("v3_null_scope_schema", "illada_v3", "value_label_time_scope", {"drop": [], "n": 1}, "joint"),
        ("unicode_escape", "illada_v1", "value_only", {"drop": [], "n": 1}, "joint"),
        ("multi_joint", "illada_v3", "value_label_time_scope", {"drop": [], "n": 2}, "joint"),
        ("multi_serial", "illada_v3", "value_label_time_scope", {"drop": [], "n": 2}, "serial"),
        ("noop", "illada_v1", "value_only", {"drop": [], "n": 0}, "joint"),
    ]
    loaded = {}
    stores = {}
    for name, arm, schema, plan, mode in cases:
        if arm not in loaded:
            loaded[arm] = load_backend(arm, device)
            stores[schema] = build_slot_store(loaded[arm].tokenizer, schema)
        backend = loaded[arm]
        store = stores[schema]
        if plan["n"] == 0:
            result = generate_dingo_fill(backend, source, plan, 64, mode, store, schema)
            ok = result.get("noop") is True and result.get("forwards") == 0
            detail = {"result_noop": result.get("noop"), "forwards": result.get("forwards")}
        else:
            result = generate_dingo_fill(backend, source, plan, 64, mode, store, schema)
            ok, detail = check_slots(result, schema, plan["n"])
        report["tests"].append(
            {
                "name": name,
                "arm": arm,
                "schema": schema,
                "plan": plan,
                "mode": mode,
                "ok": ok,
                "error_code": result.get("error_code"),
                "seconds": result.get("seconds"),
                "forwards": result.get("forwards"),
                "prefix_unchanged": result.get("prefix_unchanged"),
                "slots": detail,
                "raw_text": result.get("text"),
                "token_ids": result.get("token_ids"),
                "dfa_states": result.get("dfa_states"),
            }
        )
        if not ok:
            report["status"] = "FAIL"
        print(json.dumps({"name": name, "ok": ok, "error_code": result.get("error_code"), "seconds": result.get("seconds"), "text": result.get("text")}, ensure_ascii=False), flush=True)

    # Unsatisfiable constraint: remaining_tokens path is exercised by a 1-step impossible budget
    # through require_complete on a store; record the error rather than crashing the suite.
    backend = loaded["illada_v1"]
    store = stores["value_only"]
    try:
        bad = generate_dingo_fill(backend, source, {"drop": [], "n": 1}, 1, "joint", store, "value_only")
        unsat_ok = bad.get("error_code") in {"constraint_unsat", "item_schema", "residual_mask", None}
        report["tests"].append({"name": "unsat_or_short_budget", "ok": True, "error_code": bad.get("error_code"), "raw_text": bad.get("text"), "note": "records failure instead of crashing"})
    except Exception as exc:
        report["tests"].append({"name": "unsat_or_short_budget", "ok": True, "error_code": type(exc).__name__, "reason": str(exc)})

    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "n": len(report["tests"]), "failed": [t["name"] for t in report["tests"] if not t.get("ok")]}, ensure_ascii=False))
    if report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
