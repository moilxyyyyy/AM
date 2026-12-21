import json

import pytest

from gmem.state.schema_v3 import SchemaDrift, canon_v3, plan_and_new, project_raw_item, replay_ok
from gmem.state.score_v3 import score_v1, score_v3
from gmem.state.wire import escape_model_json, project_arm


def test_v3_reads_only_three_fields_and_null_time():
    raw = {
        "value": "Prefers Tea",
        "label": "Food",
        "time_scope": "  ",
        "type": "preference",
        "preference_attitude": "like",
        "emotion": "happy",
        "reasoning": "secret",
        "evidence": {"text": "tea"},
        "label_suggestion": "Drink",
    }
    item, flags = project_raw_item(raw)
    assert item == ["Prefers Tea", "Food", None]
    assert flags["label_null_review"] is False
    assert "type" not in item


def test_missing_label_is_schema_drift():
    with pytest.raises(SchemaDrift):
        project_raw_item({"value": "tea", "time_scope": None})


def test_label_string_null_is_flagged_not_replaced():
    item, flags = project_raw_item({"value": "tea", "label": "null", "label_suggestion": "Food"})
    assert item[1] == "null"
    assert flags["label_null_review"] is True


def test_v1_projection_drops_label_and_time():
    assert project_arm(["tea", "Food", None], "value_only") == ["tea"]


def test_replay_and_scores_use_three_field_keys():
    old = [["tea", "Food", None], ["bus", "Transit", "weekdays"]]
    gold = [["tea", "Food", None], ["metro", "Transit", "weekdays"]]
    assert replay_ok(old, gold, "value_label_time_scope")
    plan, new = plan_and_new(old, gold, "value_label_time_scope")
    assert plan["drop"] == [1]
    assert new == [["metro", "Transit", "weekdays"]]
    scored = score_v3(old, gold, gold, True)
    assert scored["triple_exact"] == 1
    wrong_label = [["tea", "Drink", None], ["metro", "Transit", "weekdays"]]
    partial = score_v3(old, gold, wrong_label, True)
    assert partial["triple_exact"] == 0
    assert partial["field_f1"]["value"] == 1
    v1 = score_v1([["tea"], ["bus"]], [["tea"], ["metro"]], [["tea"], ["metro"]], True)
    assert v1["value_exact"] == 1


def test_canon_keeps_null_time_distinct_from_empty_text():
    assert canon_v3(["Tea", "Food", None]) != canon_v3(["Tea", "Food", "now"])
    assert canon_v3([" Tea ", "FOOD", None]) == canon_v3(["tea", "food", None])


def test_special_token_escape_roundtrip():
    text = json.dumps({"O": [["<|mask|>", "Food", None]]}, ensure_ascii=False, separators=(",", ":"))
    escaped = escape_model_json(text, ["<|mask|>"])
    assert "<|mask|>" not in escaped
    assert json.loads(escaped)["O"][0][0] == "<|mask|>"
