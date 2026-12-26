"""Full DINGO H-FILL evaluation. Reuses sealed EXP2 plans; does not overwrite EXP2."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from peft import PeftModel

ROOT = Path(__file__).resolve().parent
PACKAGE = Path("/data/lxy/agent_memory/gmem_research")
PRIV = Path("/data/lxy/agent_memory/private_reviews/v3_h_exploratory_01")
sys.path.insert(0, str(PACKAGE / "src"))
sys.path.insert(0, str(ROOT))

from dingo_fill import BANNER, build_slot_store, generate_dingo_fill
from gmem.config import load_config
from gmem.experiment.h_explore_eval import load_inner_dev_t2, population_flags
from gmem.experiment.h_explore_eval_generate import apply_plan
from gmem.models.adapters import Backend
from gmem.state.score_v3 import score_v1, score_v3
from gmem.state.wire import project_arm

STEPS = 64
METHODS = (
    ("AD", "P-A", "joint", False),
    ("DD", "P-D", "joint", False),
    ("ODJ", "PSTAR", "joint", True),
    ("ODS", "PSTAR", "serial", True),
)
ARMS = (
    ("illada_v1", "value_only", "cuda:0"),
    ("illada_v3", "value_label_time_scope", "cuda:1"),
)


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()


def project_old(old, schema):
    if schema == "value_only":
        return [[item[0]] for item in old]
    return [list(item) for item in old]


def load_backend(arm: str, device: str):
    backend = Backend("illada", "/data/lxy/agent_memory/models/iLLaDA-8B-Instruct", device).load()
    adapter = PACKAGE / "runs" / "v3_h_exploratory_01" / "train" / arm / "adapter"
    model = PeftModel.from_pretrained(backend.model, adapter)
    model.eval()
    backend.model = model
    return backend


def sealed_plans():
    raw = read_jsonl(PRIV / "evaluation" / "predictions_raw.jsonl")
    priv = read_jsonl(PRIV / "evaluation" / "privileged_predictions.jsonl")
    plans = {}
    for row in raw:
        if row.get("method") in {"P-A", "P-D"}:
            plans[(row["uid"], row["schema"], row["method"])] = row
    for row in priv:
        if row.get("method") == "OA":
            plans[(row["uid"], row["schema"], "PSTAR")] = row
    return plans


def run_arm(arm: str, schema: str, device: str) -> None:
    config = load_config(str(PACKAGE / "configs" / "v3" / "h_exploratory.yaml"))
    sources, gold = load_inner_dev_t2(config)
    manifest = {row["uid"]: row for row in json.loads((PRIV / "evaluation" / "evaluation_manifest_private.json").read_text())["rows"]}
    plans = sealed_plans()
    out = PRIV / "dingo_hfill_v1" / f"predictions_{arm}.jsonl"
    done = set()
    if out.is_file():
        for row in read_jsonl(out):
            done.add((row["uid"], row["method"]))
    backend = load_backend(arm, device)
    store = build_slot_store(backend.tokenizer, schema)
    log_path = ROOT / "logs" / f"{arm}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"START {arm} {device}\n")
        log.flush()
        for method, plan_method, mode, privileged in METHODS:
            for source in sources:
                key = (source["uid"], method)
                if key in done:
                    continue
                meta = manifest[source["uid"]]
                plan_row = plans.get((source["uid"], schema, plan_method))
                base = {
                    "uid": source["uid"],
                    "group_key": source["group_key"],
                    "arm": arm,
                    "schema": schema,
                    "method": method,
                    "mode": mode,
                    "privileged": privileged,
                    "banner": BANNER,
                    "decode": "dingo",
                    "steps": STEPS,
                }
                if meta["I_common"] != 1:
                    append_jsonl(out, {**base, "skip": True, "error_code": "I_ZERO", "valid": False})
                    continue
                if not plan_row or (plan_method != "PSTAR" and not plan_row.get("valid")):
                    append_jsonl(out, {**base, "skip": False, "error_code": "plan_invalid", "valid": False, "plan": None if not plan_row else plan_row.get("parsed") or plan_row.get("plan")})
                    continue
                plan = plan_row.get("plan") if plan_method == "PSTAR" else plan_row.get("parsed")
                if not plan:
                    append_jsonl(out, {**base, "skip": False, "error_code": "plan_invalid", "valid": False})
                    continue
                gen = generate_dingo_fill(backend, source, plan, STEPS, mode, store, schema)
                items = gen.get("parsed")
                err = gen.get("error_code")
                valid = err is None and items is not None
                row = {
                    **base,
                    "plan": plan,
                    "text": gen.get("text"),
                    "slots": gen.get("slots"),
                    "token_ids": gen.get("token_ids"),
                    "eos": gen.get("eos"),
                    "residual_mask": gen.get("residual_mask"),
                    "dfa_states": gen.get("dfa_states"),
                    "prefix_unchanged": gen.get("prefix_unchanged"),
                    "parsed": items,
                    "valid": valid,
                    "error_code": err,
                    "forwards": gen.get("forwards"),
                    "seconds": gen.get("seconds"),
                    "peak_allocated_mb": gen.get("peak_allocated_mb"),
                    "peak_reserved_mb": gen.get("peak_reserved_mb"),
                    "skip": False,
                    "noop": gen.get("noop", False),
                }
                append_jsonl(out, row)
                log.write(f"{method} valid={valid} err={err} sec={gen.get('seconds')} text={gen.get('text')}\n")
                log.flush()
        log.write(f"DONE {arm}\n")
    backend.model = None
    torch.cuda.empty_cache()


def score_all() -> dict:
    config = load_config(str(PACKAGE / "configs" / "v3" / "h_exploratory.yaml"))
    sources, gold = load_inner_dev_t2(config)
    source_by = {row["uid"]: row for row in sources}
    manifest = {row["uid"]: row for row in json.loads((PRIV / "evaluation" / "evaluation_manifest_private.json").read_text())["rows"]}
    vanilla_raw = read_jsonl(PRIV / "evaluation" / "predictions_raw.jsonl")
    vanilla_priv = read_jsonl(PRIV / "evaluation" / "privileged_predictions.jsonl")
    vanilla = {}
    for row in vanilla_raw + vanilla_priv:
        if row.get("method") in {"AD", "DD", "ODJ", "ODS"} and row.get("arm", "").startswith("illada"):
            vanilla[(row["uid"], row["schema"], row["method"])] = row
        elif row.get("method") in {"AD", "DD"} and row.get("schema"):
            vanilla[(row["uid"], row["schema"], row["method"])] = row
        elif row.get("method") in {"ODJ", "ODS"}:
            vanilla[(row["uid"], row["schema"], row["method"])] = row
    dingo_rows = []
    for arm, schema, _device in ARMS:
        dingo_rows.extend(read_jsonl(PRIV / "dingo_hfill_v1" / f"predictions_{arm}.jsonl"))
    paired = []
    for row in dingo_rows:
        source = source_by[row["uid"]]
        schema = row["schema"]
        old = project_old(source["old_items"], schema)
        g = [project_arm(item, schema) for item in gold[row["uid"]]["items"]]
        flags = population_flags(manifest[row["uid"]])
        scorer = score_v1 if schema == "value_only" else score_v3
        pred = None
        valid = bool(row.get("valid"))
        err = row.get("error_code")
        if valid:
            pred, err = apply_plan(source["old_items"], row["plan"], row["parsed"], schema)
            valid = err is None and pred is not None
        metrics = scorer(old, g, pred or [], valid)
        van = vanilla.get((row["uid"], schema, row["method"]), {})
        van_valid = bool(van.get("valid"))
        van_pred = None
        van_err = van.get("error_code")
        if van_valid and van.get("method") in {"AD", "DD", "ODJ", "ODS"}:
            van_pred, van_err = apply_plan(source["old_items"], van.get("plan"), van.get("parsed"), schema)
            van_valid = van_err is None and van_pred is not None
        van_metrics = scorer(old, g, van_pred or [], van_valid)
        paired.append(
            {
                "uid": row["uid"],
                "group_key": row["group_key"],
                "schema": schema,
                "method": row["method"],
                "dingo_valid": valid,
                "vanilla_valid": van_valid,
                "dingo_delta_f1": metrics.get("delta_f1"),
                "vanilla_delta_f1": van_metrics.get("delta_f1"),
                "dingo_new_f1": metrics.get("new_f1"),
                "vanilla_new_f1": van_metrics.get("new_f1"),
                "dingo_seconds": row.get("seconds"),
                "vanilla_seconds": van.get("seconds"),
                **flags,
                "banner": BANNER,
            }
        )
    # write artifacts
    pub = ROOT
    with (pub / "paired_metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        keys = sorted({k for row in paired for k in row})
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(paired)
    # public predictions without raw text
    with (pub / "predictions_dingo.jsonl").open("w", encoding="utf-8") as handle:
        for row in dingo_rows:
            handle.write(json.dumps({k: row.get(k) for k in ("uid", "group_key", "arm", "schema", "method", "valid", "error_code", "seconds", "forwards", "eos", "residual_mask", "skip", "banner")}, ensure_ascii=False) + "\n")
    summary = summarize(paired, dingo_rows)
    (pub / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_cost(dingo_rows, vanilla)
    write_report(summary)
    return summary


def _mean(vals):
    nums = [float(v) for v in vals if v is not None]
    return float(np.mean(nums)) if nums else None


def summarize(paired, dingo_rows):
    out = {"banner": BANNER, "status": "COMPLETE", "formal": False, "populations": {}}
    for pop in ("ALL-H", "INTACT-H", "PRIMARY-EXP-H"):
        out["populations"][pop] = {}
        for schema in ("value_only", "value_label_time_scope"):
            out["populations"][pop][schema] = {}
            for method in ("AD", "DD", "ODJ", "ODS"):
                sel = [r for r in paired if r.get(pop) and r["schema"] == schema and r["method"] == method]
                if not sel:
                    continue
                out["populations"][pop][schema][method] = {
                    "n": len(sel),
                    "dingo_valid_rate": sum(1 for r in sel if r["dingo_valid"]) / len(sel),
                    "vanilla_valid_rate": sum(1 for r in sel if r["vanilla_valid"]) / len(sel),
                    "dingo_delta_f1": _mean([r["dingo_delta_f1"] for r in sel]),
                    "vanilla_delta_f1": _mean([r["vanilla_delta_f1"] for r in sel]),
                    "dingo_new_f1": _mean([r["dingo_new_f1"] for r in sel]),
                    "vanilla_new_f1": _mean([r["vanilla_new_f1"] for r in sel]),
                }
    return out


def write_cost(dingo_rows, vanilla):
    rows = []
    for schema in ("value_only", "value_label_time_scope"):
        for method in ("AD", "DD", "ODJ", "ODS"):
            dsel = [r for r in dingo_rows if r.get("schema") == schema and r.get("method") == method and not r.get("skip")]
            vsel = [r for (uid, sch, meth), r in vanilla.items() if sch == schema and meth == method and not r.get("skip")]
            rows.append(
                {
                    "schema": schema,
                    "method": method,
                    "dingo_n": len(dsel),
                    "vanilla_n": len(vsel),
                    "dingo_seconds_sum": float(np.sum([r.get("seconds") or 0 for r in dsel])) if dsel else 0.0,
                    "vanilla_seconds_sum": float(np.sum([r.get("seconds") or 0 for r in vsel])) if vsel else 0.0,
                    "dingo_p50": float(np.percentile([r.get("seconds") or 0 for r in dsel], 50)) if dsel else None,
                    "dingo_p95": float(np.percentile([r.get("seconds") or 0 for r in dsel], 95)) if dsel else None,
                    "banner": BANNER,
                }
            )
    with (ROOT / "cost_metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_report(summary):
    lines = [
        f"# {BANNER}",
        "",
        "本报告是 DINGO H-FILL 探索性对照，不是正式 v3.2 结果，也不改写原 EXP2。",
        "",
        f"- 状态：`{summary.get('status')}`",
        "- Vanilla 复用原 EXP2 封存结果",
        "- DINGO 固定 S=64、槽宽 96",
        "",
    ]
    primary = summary.get("populations", {}).get("PRIMARY-EXP-H", {})
    for schema, methods in primary.items():
        lines.append(f"## PRIMARY-EXP-H / {schema}")
        lines.append("")
        for method, row in methods.items():
            lines.append(
                f"- {method}: n={row['n']}, vanilla_valid={row['vanilla_valid_rate']:.4f}, dingo_valid={row['dingo_valid_rate']:.4f}, "
                f"vanilla_delta_f1={row['vanilla_delta_f1']}, dingo_delta_f1={row['dingo_delta_f1']}, "
                f"vanilla_new_f1={row['vanilla_new_f1']}, dingo_new_f1={row['dingo_new_f1']}"
            )
        lines.append("")
    lines += [
        "格式合法率不能替代内容正确率。不得据此声称正式研究假设成立。",
        "",
    ]
    (ROOT / "report.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "arm":
        run_arm(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "score":
        print(json.dumps(score_all(), ensure_ascii=False, indent=2))
    else:
        raise SystemExit("usage: run_dingo_hfill.py arm <arm> <schema> <device> | score")
