from gmem.models.collator_v3 import fill_targets, tail_weight


def test_tail_weight_is_capped_and_first_eos_counts_as_content():
    ids, weights = fill_targets([4, 5], eos_id=2, width=6)
    assert ids == [4, 5, 2, 2, 2, 2]
    assert weights[:3] == [1.0, 1.0, 1.0]
    assert weights[3] == tail_weight(3, 3)
    assert all(weight < 1.0 for weight in weights[3:])


def test_exact_width_has_no_tail():
    ids, weights = fill_targets([4], eos_id=2, width=2)
    assert ids == [4, 2]
    assert weights == [1.0, 1.0]
