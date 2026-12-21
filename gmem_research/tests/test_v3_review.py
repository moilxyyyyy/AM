from gmem.experiment.evidence_v3 import locate_item
from gmem.experiment.review import actions_for, double_subset


def test_same_turn_number_in_history_and_new_dialogue_stay_distinct():
    view = {
        "H": [{"ref": "H:000000", "role": "user", "text": "I like tea", "begin": 0, "end": 10}],
        "N": [{"ref": "N:000000", "role": "user", "text": "I switched to coffee", "begin": 0, "end": 20}],
        "D": [],
    }
    report = locate_item({"evidence": {"text": "switched to coffee", "role": "user"}}, view)
    assert report["L"] == "located"
    assert report["fragments"][0]["hits"][0]["ref"] == "N:000000"


def test_automatic_hit_is_not_a_yes_label():
    view = {
        "H": [],
        "N": [{"ref": "N:000000", "role": "user", "text": "I like tea", "begin": 0, "end": 10}],
        "D": [],
    }
    report = locate_item({"evidence": {"text": "I like tea"}}, view)
    assert report["L"] == "located"
    assert "YES" not in report.values()


def test_empty_state_adds_no_change_action():
    source = {"task": "T2", "old_items": []}
    actions = actions_for(source, [], "N")
    assert [row["action_id"] for row in actions] == ["NO_CHANGE"]


def test_double_review_subset_is_ceil_twenty_percent():
    groups = [f"g{i}" for i in range(10)]
    chosen = double_subset(groups)
    assert len(chosen) == 2
    assert chosen == double_subset(list(reversed(groups)))
