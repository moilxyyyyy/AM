import pytest

from gmem.evaluation.stats import paired_indices
from gmem.experiment.protocol import ValidationSeal, apply_planner_failure, cache_key, classify_output
from gmem.retrieval.stream import MemoryStore


def test_validation_stays_sealed():
    seal = ValidationSeal()
    with pytest.raises(PermissionError):
        seal.validation_gold([{"gold": 1}])
    seal.unseal("G2 passed")
    assert seal.validation_gold([{"gold": 1}]) == [{"gold": 1}]


def test_failed_planner_fails_both_arms():
    assert apply_planner_failure(False, ["AA", "AD"]) == {"AA": "fail", "AD": "fail"}


def test_cache_is_isolated_by_method():
    left = cache_key("AA", "hist", "state", "cfg")
    right = cache_key("AD", "hist", "state", "cfg")
    assert left != right


def test_paired_denominator_is_kept():
    indexes = paired_indices(n_groups=10, n_boot=20, seed=2701)
    assert indexes.shape == (20, 10)


def test_repeated_query_does_not_change_state():
    store = MemoryStore()
    store.insert("ns", {"id": "1", "text": "alpha", "time": "2020-01-01"})
    store.seal("ns")
    first = store.retrieve("ns", "question", None, 100)
    second = store.retrieve("ns", "question", None, 100)
    assert first == second
    assert store.export_audit()["ns"]["writes_after_seal"] == 0


def test_truncation_is_not_a_syntax_error():
    assert classify_output("{", hit_budget=True) == "truncation"
    assert classify_output("{", hit_budget=False) == "syntax_error"
