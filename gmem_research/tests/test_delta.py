from collections import Counter

import pytest

from gmem.state.canonical import canon
from gmem.state.multiset import make_delta
from gmem.state.transaction import MemoryState, TransactionError


def item(index, value=None):
    return {
        "label": f"l{index}",
        "value": f"v{index}" if value is None else value,
        "type": "fact",
        "preference_attitude": "neutral",
        "time_scope": "always",
        "emotion": "none",
    }


def test_copy_old_is_noop():
    old = [item(i) for i in range(4)]
    delta, new = make_delta(old, list(old), canon)
    assert delta == {"drop": [], "n": 0}
    assert new == []


def test_duplicate_multiset_keeps_one_copy():
    old = [item(1), item(1), item(2)]
    gold = [item(1), item(2)]
    delta, new = make_delta(old, gold, canon)
    assert delta["n"] == 0
    assert delta["drop"] == [1]
    assert new == []


def test_pure_delete_and_pure_add():
    old = [item(1), item(2)]
    deleted, new = make_delta(old, [], canon)
    assert deleted == {"drop": [0, 1], "n": 0}
    assert new == []
    added, created = make_delta([], [item(7)], canon)
    assert added == {"drop": [], "n": 1}
    assert created == [item(7)]


def test_order_permutation_does_not_change_delta():
    old = [item(i) for i in range(5)]
    permuted = list(reversed(old))
    assert make_delta(old, old, canon) == make_delta(old, permuted, canon)


def test_roundtrip_counter():
    old = [item(1), item(1), item(2)]
    gold = [item(2), item(3), item(1)]
    delta, new = make_delta(old, gold, canon)
    kept = [row for index, row in enumerate(old) if index not in set(delta["drop"])]
    assert Counter(map(canon, kept + new)) == Counter(map(canon, gold))


def test_stale_replace_rolls_back():
    old = [item(1), item(2)]
    state = MemoryState(old)
    with pytest.raises(TransactionError):
        state.apply([0], [item(3)], expected={0: canon(item(9))})
    assert state.items == old


def test_frozen_page_cannot_be_dropped():
    old = [item(i) for i in range(5)]
    state = MemoryState(old, frozen={3, 4})
    with pytest.raises(TransactionError):
        state.apply([4], [])
    assert state.items == old
    state.apply([1], [item(9)])
    assert state.items[0] == item(0)
    assert item(3) in state.items and item(4) in state.items


def test_replay_is_idempotent():
    old = [item(1), item(2)]
    state = MemoryState(old)
    state.commit("t1", [0], [item(3)])
    again = MemoryState(old)
    again.replay(state.log)
    assert again.items == state.items
    again.replay(state.log)
    assert again.items == state.items
