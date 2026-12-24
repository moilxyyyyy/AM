"""Desensitized exploratory report. Formal claims are forbidden."""

from __future__ import annotations

import json
from pathlib import Path

from gmem.experiment.h_explore import BANNER, PROTOCOL, S_ASSUMED, S_CERT
from gmem.manifests import write_json

ARMS = ("ar_v1", "illada_v1", "ar_v3", "illada_v3")
ALLOWED = (
    "在 fit split 的完整 T2-H、I=1、F=1 子集上，完成了一次 S 未经审核的探索性训练；"
    "训练损失与工程指标仅用于判断训练链路和初步可训练性。"
)
FORBIDDEN_PHRASES = (
    "S=YES 样本训练结果",
    "证据充分的 H 样本",
    "正式 E2F 结果",
    "DLM 已证明优于 AR",
    "H 比 N 更好",
    "历史证据带来提升",
)


def _load(path: Path) -> dict | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_report(config: dict, run_dir: Path) -> dict:
    exp0 = _load(run_dir / "EXP0" / "summary.json") or {}
    exp1 = _load(run_dir / "EXP1" / "summary.json") or {}
    freeze = _load(run_dir / "locks" / "H_common.json") or {}
    arms = {}
    missing = []
    failed = []
    for arm in ARMS:
        status = _load(run_dir / "train" / arm / "status.json")
        if status is None:
            missing.append(arm)
            continue
        arms[arm] = {
            "status": status.get("status"),
            "n_rows": status.get("n_rows"),
            "updates": status.get("updates"),
            "gpu_seconds": status.get("gpu_seconds"),
            "peak_allocated_mb": status.get("peak_allocated_mb"),
            "reload": status.get("reload"),
        }
        if status.get("status") != "PASS":
            failed.append(arm)
    paired_complete = not missing and not failed
    if missing or failed:
        claim = "配对实验未完成；失败臂或缺失臂保留在报告中，不得删除后宣称完成。"
        status = "PARTIAL"
    else:
        claim = ALLOWED
        status = "PASS"
    report = {
        "title": BANNER,
        "banner": BANNER,
        "protocol": PROTOCOL,
        "status": status,
        "formal_g0": "UNCHANGED",
        "formal_g1": "UNCHANGED",
        "formal_e2f_started": False,
        "validation_started": False,
        "S_cert": S_CERT,
        "S_assumed": S_ASSUMED,
        "exp0": {
            "status": exp0.get("status"),
            "fit_t2_groups": exp0.get("fit_t2_groups"),
            "I_AR": exp0.get("I_AR"),
            "I_iLLaDA": exp0.get("I_iLLaDA"),
            "I_common": exp0.get("I_common"),
            "F_by_arm": exp0.get("F_by_arm"),
            "H_common": exp0.get("H_common"),
            "H_common_ratio": exp0.get("H_common_ratio"),
            "exclusions": exp0.get("exclusions"),
            "S_cert_NOT_REVIEWED": exp0.get("S_cert_NOT_REVIEWED"),
            "S_assumed_YES_EXPLORATORY_ONLY": exp0.get("S_assumed_YES_EXPLORATORY_ONLY"),
        },
        "exp1": {"status": exp1.get("status"), "formal_g1": False},
        "freeze": {
            "status": freeze.get("status"),
            "H_common": freeze.get("H_common"),
            "row_counts": freeze.get("row_counts"),
            "schema_mode_sets_equal": freeze.get("schema_mode_sets_equal"),
        },
        "arms": arms,
        "missing_arms": missing,
        "failed_arms": failed,
        "paired_complete": paired_complete,
        "allowed_conclusion": claim,
        "forbidden_phrases_present": [phrase for phrase in FORBIDDEN_PHRASES if phrase in claim],
    }
    if BANNER not in report["title"]:
        raise RuntimeError("report title lost the exploratory banner")
    write_json(run_dir / "report" / "exploratory.json", report)
    markdown = [
        f"# {BANNER}",
        "",
        ALLOWED if paired_complete else claim,
        "",
        f"- EXP0: {exp0.get('status')}",
        f"- EXP1: {exp1.get('status')} (not formal G1)",
        f"- H_common: {exp0.get('H_common')} / {exp0.get('fit_t2_groups')}",
        f"- S_cert: {S_CERT}",
        f"- S_assumed: {S_ASSUMED}",
        f"- missing arms: {missing}",
        f"- failed arms: {failed}",
        "",
        "本报告不得用于正式 E2F、G0/G1 判定或 DLM/AR 正式比较。",
        "",
    ]
    (run_dir / "report").mkdir(parents=True, exist_ok=True)
    (run_dir / "report" / "exploratory.md").write_text("\n".join(markdown), encoding="utf-8")
    return report
