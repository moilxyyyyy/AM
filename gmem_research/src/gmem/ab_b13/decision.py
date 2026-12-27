"""Decision table §10.2 and the machine-checkable decision.json (§14)."""

from __future__ import annotations

from gmem.ab_b13 import REVISION
from gmem.ab_b13.util import read_json, sha_file, write_json

BASE = {"capable_J": 0.40, "joint_diff": 0.05}
STRICTER = {"capable_J": 0.45, "joint_diff": 0.08}
LOOSER = {"capable_J": 0.35, "joint_diff": 0.03}


def capability_rule(J, J_hi, JA_mean, JA_hi, clean, u, capable_J) -> str:
    if J_hi < 0.30 or JA_hi < -0.20:
        return "STOP_WEAK"
    if J >= capable_J and JA_mean >= -0.10 and clean >= 0.20 and u <= 0.20:
        return "CAPABLE_SIGNAL"
    return "HOLD_CAPABILITY"


def joint_rule(diff, lo, hi, clean_diff, u_diff, joint_diff) -> str:
    if diff >= joint_diff and lo > 0 and clean_diff >= 0 and u_diff <= 0.05:
        return "JOINT_SIGNAL"
    if hi < joint_diff:
        return "NO_USEFUL_JOINT_SIGNAL"
    return "HOLD_JOINT"


def evaluate(metrics: dict, case: str, thresholds: dict, strict: bool = False) -> tuple[str, str]:
    """Capability and coordination under the conservative or optimistic reading."""
    f_bound, other = ("lo", "hi") if case == "conservative" else ("hi", "lo")
    f_key = "strict_f" if strict else "f"
    j = metrics["arms"]["FIX-J"]["E+"]
    ja = metrics["comparisons"]["FIX-J_vs_AR"][f_key][case]
    J = j[f"{f_key}_{f_bound}"]
    J_table_hi = j[f"{f_key}_{f_bound}"]
    j_ci = metrics.get("j_ci", {}).get(f"{f_key}_{case}")
    if j_ci is not None:
        J_table_hi = j_ci[1]
    cap = capability_rule(J, J_table_hi, ja["mean"], ja.get("ci_high", ja["mean"]), j[f"clean_{f_bound}"], j[f"u_{other}"], thresholds["capable_J"])
    comparison = metrics["comparisons"]["FIX-J_vs_FIX-S"]
    if cap != "CAPABLE_SIGNAL" or comparison["status"] != "COMPLETE" or comparison.get("n", 0) == 0:
        return cap, "NOT_ESTIMABLE"
    d = comparison[f_key][case]
    joint = joint_rule(d["mean"], d["ci_low"], d["ci_high"], comparison["clean"][case]["mean"], comparison["u"][case]["mean"], thresholds["joint_diff"])
    return cap, joint


def review_problems(metrics: dict, sensitivity: dict, arm_names: list[str]) -> tuple[str | None, list[str]]:
    """Which conclusions are blocked (None = none) and why."""
    rel = metrics["reliability"]
    reasons = []
    blocked = set()
    quality = "OK"
    g = rel["global"]["status"]
    if g == "NO_REVIEWABLE":
        return {"capability", "coordination"}, "NO_REVIEWABLE", ["NO_REVIEWABLE"]
    if g == "HOLD_REVIEW":
        blocked |= {"capability", "coordination"}
        quality = "HOLD_REVIEW"
        reasons.append("HOLD_REVIEW:global")
    elif g == "LOW_INFORMATION":
        blocked |= {"capability", "coordination"}
        quality = "LOW_INFORMATION"
        reasons.append("LOW_INFORMATION:global")
    for arm in arm_names:
        status = rel.get(arm, {}).get("status")
        if status in ("HOLD_REVIEW", "LOW_INFORMATION", "NO_REVIEWABLE"):
            affected = {"FIX-J": {"capability", "coordination"}, "AR": {"capability"}, "FIX-S": {"coordination"}}[arm]
            blocked |= affected
            reasons.append(f"{status}:{arm}")
            if status == "HOLD_REVIEW" or quality == "OK":
                quality = status
    for name, target in (("FIX-J_vs_AR", "capability"), ("FIX-J_vs_FIX-S", "coordination")):
        if sensitivity.get(name, {}).get("status") == "HOLD_JUDGE_SENSITIVITY":
            blocked.add(target)
            reasons.append(f"HOLD_JUDGE_SENSITIVITY:{name}")
            if quality == "OK":
                quality = "HOLD_JUDGE_SENSITIVITY"
    return blocked, quality, reasons


def decide_from(structural: dict | None, metrics: dict | None) -> dict:
    reasons: list[str] = []
    out = {"delivery": "NOT_ASSESSED", "capability": "NOT_ASSESSED", "coordination": "NOT_ASSESSED", "review_quality": "NOT_ASSESSED", "robustness": "NOT_APPLICABLE", "next_allowed": "REPORT_ONLY"}
    if structural is None:
        return out | {"reason_codes": ["NOT_ASSESSED:prerequisites"]}
    out["delivery"] = "PASS_DELIVERY" if structural["trigger_serial"] else "STOP_DELIVERY"
    if not structural["trigger_serial"]:
        out["capability"], out["coordination"] = "NOT_ASSESSED", "NOT_ESTIMABLE"
        reasons.append("STOP_DELIVERY")
    if metrics is None:
        return out | {"reason_codes": reasons + ["NOT_ASSESSED:review or scoring incomplete"]}
    arms = list(metrics["arms"])
    blocked, quality, why = review_problems(metrics, metrics.get("sensitivity", {}), arms)
    out["review_quality"] = quality
    reasons += why
    if not structural["trigger_serial"]:
        return out | {"reason_codes": reasons}
    conservative = evaluate(metrics, "conservative", BASE)
    optimistic = evaluate(metrics, "optimistic", BASE)
    capability = conservative[0] if conservative[0] == optimistic[0] else "HOLD_UNCERTAINTY"
    coordination = conservative[1] if conservative[1] == optimistic[1] else "HOLD_UNCERTAINTY"
    if capability == "HOLD_UNCERTAINTY":
        coordination = "NOT_ESTIMABLE" if conservative[1] == optimistic[1] == "NOT_ESTIMABLE" else "HOLD_UNCERTAINTY"
    if quality == "NO_REVIEWABLE":
        out["capability"], out["coordination"] = "NOT_ASSESSED", "NOT_ASSESSED"
        return out | {"reason_codes": reasons}
    if "capability" in blocked:
        capability = quality if quality != "OK" else "HOLD_REVIEW"
        coordination = capability if coordination != "NOT_ESTIMABLE" else coordination
    if "coordination" in blocked and coordination not in ("NOT_ESTIMABLE",):
        coordination = quality if quality != "OK" else "HOLD_REVIEW"
    out["capability"], out["coordination"] = capability, coordination
    positive = capability == "CAPABLE_SIGNAL" and coordination == "JOINT_SIGNAL"
    if positive:
        stricter = [evaluate(metrics, c, STRICTER) for c in ("conservative", "optimistic")]
        strict_case = [evaluate(metrics, c, BASE, strict=True) for c in ("conservative", "optimistic")]
        fragile = any(x != ("CAPABLE_SIGNAL", "JOINT_SIGNAL") for x in stricter)
        strict_ok = all(x == ("CAPABLE_SIGNAL", "JOINT_SIGNAL") for x in strict_case)
        out["robustness"] = "HOLD_FRAGILE" if fragile else "STABLE"
        if not fragile and strict_ok:
            out["next_allowed"] = "DISCUSS_INDEPENDENT_REPLICATION"
        elif not strict_ok:
            reasons.append("STRICT_SENSITIVITY_FAILED")
    out["sensitivity_table"] = {name: {c: evaluate(metrics, c, t) for c in ("conservative", "optimistic")} for name, t in (("base", BASE), ("stricter", STRICTER), ("looser", LOOSER))}
    return out | {"reason_codes": reasons}


def decide(ctx) -> dict:
    structural = read_json(ctx.out / "structural.json") if (ctx.out / "structural.json").is_file() else None
    metrics_path = ctx.out / "eval" / "metrics.json"
    metrics = read_json(metrics_path) if metrics_path.is_file() else None
    result = decide_from(structural, metrics)
    endpoints = read_json(ctx.lock("endpoints"))["endpoints"] if ctx.lock("endpoints").is_file() else {}
    arms = {}
    for arm, name in (("AR", "AR"), ("FIX-J", "FIX"), ("FIX-S", "FIX")):
        path = ctx.data / "pred" / "raw" / f"{arm}.jsonl"
        complete = sum(1 for line in path.read_bytes().split(b"\n") if line) if path.is_file() else 0
        status = "COMPLETE" if complete == 57 else "SKIP_UPPER_BOUND" if arm == "FIX-S" and structural and not structural["trigger_serial"] else "NOT_RUN" if complete == 0 else "INCOMPLETE"
        arms[arm] = {"status": status, "n_expected": 57, "n_complete": complete, "endpoint_sha256": endpoints.get(name, {}).get("adapter_model_sha256"), "metrics_path": "OUT/eval/metrics.json" if metrics else None}
    comparisons = {}
    for name, population in (("FIX-J_vs_AR", "E+"), ("FIX-J_vs_FIX-S", "E2")):
        entry = metrics["comparisons"][name] if metrics else {"status": "NOT_ASSESSED", "n": None}
        comparisons[name] = {"population": population, "n": entry.get("n"), "status": entry["status"], "table_path": "OUT/eval/metrics.json" if metrics else None}
    seal = ctx.data / "pred" / "seal.json"
    execution = "COMPLETE" if metrics else "WAIT_REVIEW" if seal.is_file() else read_json(ctx.out / "status.json").get("execution", "IN_PROGRESS")
    decision = {
        "revision": REVISION, "run_id": read_json(ctx.out / "run.json")["run_id"],
        "source_lock_sha256": sha_file(ctx.lock("source")) if ctx.lock("source").is_file() else None,
        "execution": execution, "arms": arms, "comparisons": comparisons,
        **{k: result[k] for k in ("delivery", "capability", "coordination", "review_quality", "robustness", "reason_codes", "next_allowed")},
        "formal": False, "e2v_allowed": False,
    }
    write_json(ctx.out / "decision.json", decision)
    if "sensitivity_table" in result:
        write_json(ctx.out / "eval" / "threshold_sensitivity.json", result["sensitivity_table"])
    return decision
