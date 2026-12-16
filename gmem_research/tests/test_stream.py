from gmem.retrieval.pack import pack_reader
from gmem.retrieval.stream import MemoryStore, load_old_state
from gmem.state.provenance import write_hash, writer_view


def test_history_can_be_cleared():
    store = MemoryStore()
    store.insert("a", {"id": "1", "text": "one", "time": "2020-01-01"})
    store.reset("a")
    assert store.retrieve("a", "q", None, 100) == []


def test_question_does_not_change_write_hash_and_has_answer_is_hidden():
    base = {"dialogue": "hi", "memory": [], "question": "Q1", "has_answer": True}
    other = {"dialogue": "hi", "memory": [], "question": "Q2", "has_answer": False}
    assert write_hash(base) == write_hash(other)
    view = writer_view({"dialogue": "hi", "has_answer": True, "gold": {"answer": "SECRET"}})
    assert "has_answer" not in view
    assert "gold" not in view


def test_old_state_is_not_replaced_by_gold():
    example = {
        "input": {"memory": [{"label": "a"}]},
        "gold": {"memory_items": [{"label": "b"}]},
    }
    assert load_old_state(example) == [{"label": "a"}]


def test_archive_is_readable_at_a_time_and_budget_counts_citations():
    store = MemoryStore()
    store.insert("ns", {"id": "a", "text": "early", "time": "2020-01-01"})
    store.insert("ns", {"id": "b", "text": "late", "time": "2021-01-01"})
    texts = [item["text"] for item in store.retrieve("ns", "q", "2020-06-01", 100)]
    assert texts == ["early"]
    without = pack_reader([{"id": "c1", "text": "hello"}], budget_tokens=1, count_citations=False)
    counted = pack_reader([{"id": "c1", "text": "hello"}], budget_tokens=1, count_citations=True)
    wider = pack_reader([{"id": "c1", "text": "hello"}], budget_tokens=2, count_citations=True)
    assert len(without["items"]) == 1
    assert counted["items"] == []
    assert wider["citation_tokens"] > 0
    assert wider["total_tokens"] <= 2
