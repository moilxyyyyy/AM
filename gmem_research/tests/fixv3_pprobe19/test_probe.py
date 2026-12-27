"""Synthetic checks for event selection, scoring, and the live stop rule."""

from gmem.fixv3_pprobe19.scores import classify, score_target
from gmem.fixv3_pprobe19.select_events import event_of


def test_classify_five_ways():
    assert classify(1, 2, 2, 1) == "BOTH_FOLLOW_P"
    assert classify(1, 2, 1, 2) == "BOTH_STAY"
    assert classify(1, 2, 2, 2) == "J_ONLY"
    assert classify(1, 2, 1, 1) == "T_ONLY"
    assert classify(1, 2, 3, 2) == "OTHER_TOKEN"


def test_score_identity():
    banned = {5}
    def row(a, b):
        r = [0.0] * 8
        r[a] = 3.0
        r[b] = 1.0
        return r
    rows = [row(1, 2), row(2, 1), row(2, 1), row(1, 2)]
    got = score_target(rows, banned, 1, 2)
    assert got["category"] == "BOTH_FOLLOW_P"
    assert got["tops"] == [1, 2, 2, 1]


def test_event_none_when_no_slot1_difference():
    rec = {"seq": 3, "p": 10, "t_star": 1, "slot_positions": [[0, 1], [2, 3]],
           "arms": {arm: {"rounds": [{"fixed_positions": [0, 2, 3], "commits": [[0, 7], [2, 8], [3, 9]], "edits": [[10, 220, 2]] if arm == "Fixed-T1" and t == 1 else []} for t in range(1, 65)]} for arm in ("Fixed-J0", "Fixed-T1")}}
    # p is not in the synthetic slot, so event_of will fail the p-value check if a difference appears.
    # No slot-1 difference: targets stay empty.
    got = event_of(rec)
    assert got["tau"] is None and got["targets"] == []


def test_k_and_e_are_different_sets():
    from gmem.fixv3_pprobe19.paths import EVENT_SEQS, K
    assert set(K) != set(EVENT_SEQS)
    assert 4 in K and 4 not in EVENT_SEQS
    assert 2 in EVENT_SEQS and 2 not in K
