import json
from pathlib import Path

import pytest

from gmem.datasets.sources import (
    SchemaError,
    SourceError,
    assert_public_path,
    assert_sha,
    is_lfs_pointer,
    require_materialized,
    validate_alps_row,
    validate_alps_rows,
)
from gmem.state.provenance import ProvenanceError, assert_trainable, writer_view

FIXTURE = Path(__file__).parent / "fixtures" / "sentinel.json"


def _t1(benchmark_id="a"):
    return {
        "split": "dev",
        "task": "T1",
        "benchmark_id": benchmark_id,
        "input": {"dialogue": "hello"},
        "gold": {"memory_items": []},
    }


def _t2(benchmark_id="a"):
    return {
        "split": "dev",
        "task": "T2",
        "benchmark_id": benchmark_id,
        "input": {"memory": [], "old_dialogue": "", "new_dialogue": "hello"},
        "gold": {"answer": []},
    }


def test_lfs_pointer_blocks(tmp_path):
    path = tmp_path / "weights"
    path.write_text("version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 1\n", encoding="utf-8")
    assert is_lfs_pointer(path)
    with pytest.raises(SourceError):
        require_materialized(path)


def test_wrong_sha_and_hidden_path(tmp_path):
    with pytest.raises(SourceError):
        assert_sha("abc", "def")
    with pytest.raises(SourceError):
        assert_public_path(tmp_path / "hidden" / "gold.json")
    with pytest.raises(SourceError):
        assert_public_path(tmp_path / "private_gold" / "gold.json")


def test_missing_column_duplicate_and_cross_task_id():
    broken = _t1()
    del broken["input"]
    with pytest.raises(SchemaError):
        validate_alps_row(broken)
    with pytest.raises(SchemaError):
        validate_alps_rows([_t1("a"), _t1("a")])
    validate_alps_rows([_t1("same"), _t2("same")])


def test_t2_missing_answer_and_empty_collection():
    row = _t2()
    del row["gold"]["answer"]
    with pytest.raises(SchemaError):
        validate_alps_row(row)
    assert validate_alps_rows([]) == []


def test_gold_sentinel_is_invisible_and_fixture_cannot_train():
    row = json.loads(FIXTURE.read_text(encoding="utf-8"))
    view = writer_view(row)
    blob = json.dumps(view)
    assert "SECRET_GOLD_SENTINEL" not in blob
    assert "has_answer" not in view
    assert row["provenance"] == "fixture"
    with pytest.raises(ProvenanceError):
        assert_trainable([row])
