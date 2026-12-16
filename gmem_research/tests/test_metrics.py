import pytest

from gmem.evaluation.write import score_prediction
from gmem.state.canonical import CanonError, canon


def item(index, **extra):
    row = {
        "label": f"l{index}",
        "value": f"v{index}",
        "type": "fact",
        "preference_attitude": "neutral",
        "time_scope": "always",
        "emotion": "none",
    }
    row.update(extra)
    return row


def test_copy_old_official_point_nine_and_delta_zero():
    old = [item(i) for i in range(10)]
    gold = [item(i) for i in range(9)] + [item(100)]
    scored = score_prediction(old, gold, list(old), valid=True)
    assert scored["official_f1"] == pytest.approx(0.90)
    assert scored["delta_f1"] == 0.0


def test_illegal_empty_on_empty_gold():
    scored = score_prediction([], [], pred=None, valid=False)
    assert scored["official_f1"] == 1.0
    assert scored["strict_f1"] == 0.0


def test_missing_key_fails_before_a_score():
    broken = item(1)
    del broken["emotion"]
    with pytest.raises(CanonError):
        canon(broken)
    with pytest.raises(CanonError):
        score_prediction([], [broken], [], valid=True)


def test_evidence_field_does_not_change_official_f1():
    left = [item(1, evidence="secret-a")]
    right = [item(1, evidence="secret-b")]
    scored = score_prediction([], right, left, valid=True)
    assert scored["official_f1"] == 1.0
