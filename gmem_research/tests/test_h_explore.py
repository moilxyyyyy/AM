import json
from pathlib import Path

import pytest
import yaml

from gmem.cli_v3 import dispatch as formal_dispatch
from gmem.experiment.h_explore import (
    ARMS,
    BANNER,
    PROTOCOL,
    ExploreError,
    assert_exploratory_config,
    assert_run_isolated,
    assign_weights,
    exploratory_training_eligible,
    formal_training_eligible,
    prompt_contains_forbidden,
    provenance_fields,
    summarize_records,
)
from gmem.report.h_explore import write_report
from gmem.types import ExitCode

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "configs" / "v3" / "h_exploratory.yaml").read_text(encoding="utf-8"))
BASE = yaml.safe_load((ROOT / "configs" / "v3" / "base.yaml").read_text(encoding="utf-8"))


class Args:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def _record(**overrides):
    row = provenance_fields("g1", "u1", 1, {name: 1 for name in ARMS})
    row.update({"I_AR": 1, "I_iLLaDA": 1, "in_H_common": 1, "exclusions": []})
    row.update(overrides)
    return row


def test_config_is_exploratory_and_base_stays_formal():
    assert_exploratory_config(CONFIG)
    assert BASE["protocol"] == "gmem-3.0"
    assert CONFIG["protocol"] == PROTOCOL
    assert CONFIG["training"]["lr"] == BASE["training"]["lr"]
    assert CONFIG["training"]["epochs"] == 3
    assert CONFIG["context_cap"] == 8192


def test_only_fit_t2_h_is_accepted():
    bad = dict(CONFIG)
    bad["explore"] = dict(CONFIG["explore"], view="N")
    with pytest.raises(ExploreError):
        assert_exploratory_config(bad)
    row = _record(view="N")
    assert exploratory_training_eligible(row) is False
    row = _record(split="inner_dev")
    assert exploratory_training_eligible(row) is False


def test_i_common_requires_both_models():
    row = _record(I_common=0, I_AR=1, I_iLLaDA=0, in_H_common=0)
    assert exploratory_training_eligible(row) is False
    row = _record()
    assert exploratory_training_eligible(row) is True


def test_f_by_arm_is_required_for_h_common():
    arms = {name: 1 for name in ARMS}
    arms["ar_v1"] = 0
    row = _record(F_by_arm=arms, in_H_common=0)
    assert exploratory_training_eligible(row) is False


def test_h_common_intersection_is_reproducible():
    rows = [
        _record(),
        _record(uid="u2", group_key="g2", group_hash="h2", I_common=0, in_H_common=0, exclusions=["overflow_ar"]),
        _record(uid="u3", group_key="g3", group_hash="h3"),
    ]
    first = summarize_records(rows)
    second = summarize_records(list(rows))
    assert first["H_common"] == 2
    assert first == second
    assert first["S_YES_forged"] == 0


def test_s_assumed_and_s_cert_stay_separated():
    row = _record()
    assert row["S_cert"] == "NOT_REVIEWED"
    assert row["S_assumed"] == "YES_EXPLORATORY_ONLY"
    forged = _record(S_cert="YES")
    assert exploratory_training_eligible(forged) is False
    overwritten = _record()
    overwritten["S"] = "YES"
    assert exploratory_training_eligible(overwritten) is False


def test_formal_filter_rejects_s_assumed():
    exploratory = _record()
    assert formal_training_eligible(exploratory) is False
    formal = {"split": "fit", "I": 1, "S_cert": "YES", "F": 1}
    assert formal_training_eligible(formal) is True
    mixed = dict(formal, S_assumed="YES_EXPLORATORY_ONLY")
    assert formal_training_eligible(mixed) is False
    protocol_row = dict(formal, protocol=PROTOCOL)
    assert formal_training_eligible(protocol_row) is False


def test_prompt_markers_reject_s_and_identity_fields():
    assert prompt_contains_forbidden('{"O":[],"H":[],"N":[],"D":[]}') == []
    hits = prompt_contains_forbidden('S_assumed YES_EXPLORATORY_ONLY "evidence" "group_key"')
    assert "S_assumed" in hits
    assert '"evidence"' in hits
    assert '"group_key"' in hits
    # The locked v3 instruction may mention evidence/reasoning as prohibitions.
    assert prompt_contains_forbidden("Do not add explanations, reasoning, Markdown, evidence fields") == []


def test_run_isolation_rejects_formal_directories(tmp_path):
    with pytest.raises(ExploreError):
        assert_run_isolated("v3_pilot42_reaudit_grok01", tmp_path / "v3_pilot42_reaudit_grok01")
    with pytest.raises(ExploreError):
        assert_run_isolated("formal_e2f", tmp_path / "formal_e2f")
    assert_run_isolated("v3_h_exploratory_01", tmp_path / "v3_h_exploratory_01")


def test_weights_sum_to_one_per_group_and_mean_one():
    rows = [
        {"group_key": "g1", "mode": "FULL"},
        {"group_key": "g1", "mode": "PLAN"},
        {"group_key": "g1", "mode": "FILL"},
        {"group_key": "g2", "mode": "FULL"},
        {"group_key": "g2", "mode": "PLAN"},
    ]
    weighted = assign_weights(rows)
    by_group = {}
    for row in weighted:
        by_group.setdefault(row["group_key"], 0.0)
        by_group[row["group_key"]] += row["raw_weight"]
    assert by_group == {"g1": 1.0, "g2": 1.0}
    mean = sum(row["weight"] for row in weighted) / len(weighted)
    assert abs(mean - 1.0) < 1e-9


def test_failed_arm_cannot_be_silently_dropped(tmp_path):
    run_dir = tmp_path / "v3_h_exploratory_01"
    (run_dir / "EXP0").mkdir(parents=True)
    (run_dir / "EXP0" / "summary.json").write_text(json.dumps({"status": "PASS", "H_common": 2, "fit_t2_groups": 3}), encoding="utf-8")
    (run_dir / "train" / "ar_v1").mkdir(parents=True)
    (run_dir / "train" / "ar_v1" / "status.json").write_text(json.dumps({"status": "PASS"}), encoding="utf-8")
    (run_dir / "train" / "illada_v1").mkdir(parents=True)
    (run_dir / "train" / "illada_v1" / "status.json").write_text(json.dumps({"status": "BLOCKED"}), encoding="utf-8")
    report = write_report(CONFIG, run_dir)
    assert report["banner"] == BANNER
    assert "illada_v1" in report["failed_arms"]
    assert "ar_v3" in report["missing_arms"]
    assert report["paired_complete"] is False
    assert report["status"] != "PASS"
    text = (run_dir / "report" / "exploratory.md").read_text(encoding="utf-8")
    assert "EXPLORATORY_ONLY" in text
    assert "illada_v1" in text


def test_report_always_carries_banner(tmp_path):
    run_dir = tmp_path / "v3_h_exploratory_01"
    report = write_report(CONFIG, run_dir)
    assert report["title"] == BANNER
    assert "EXPLORATORY_ONLY" in (run_dir / "report" / "exploratory.md").read_text(encoding="utf-8")
    assert report["formal_e2f_started"] is False


def test_formal_train_still_refuses_before_gates(tmp_path):
    run_dir = tmp_path / "v3_pilot42_reaudit"
    code = formal_dispatch(Args(cmd="train"), {"paths": {}}, run_dir)
    assert code == ExitCode.PROTOCOL
    stage = json.loads((run_dir / "E2F" / "stage.json").read_text(encoding="utf-8"))
    assert stage["status"] == "BLOCKED"
