from pathlib import Path

import pytest

from gmem.datasets.alps_v3 import load_gold, load_inputs, load_split_lock
from gmem.state.schema_v3 import replay_ok


ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor"
LOCK = ROOT / "runs" / "pilot42_e0fix" / "source" / "split_manifest.json"


@pytest.mark.external
def test_frozen_split_and_dev_replay():
    if not LOCK.is_file() or not (VENDOR / "alps-v4").is_dir():
        pytest.skip("frozen split or AlpsBench checkout is absent")
    lock = load_split_lock(LOCK)
    t2 = load_inputs(VENDOR, "dev", "T2", lock)
    gold = load_gold(VENDOR, "dev", "T2", t2)
    assert len(t2) == 454
    assert t2[0]["old_items"], "T2 input memory must be preserved"
    failures = [row["uid"] for row in t2 if not replay_ok(row["old_items"], gold[row["uid"]]["items"], "value_label_time_scope")]
    assert failures == []


@pytest.mark.external
def test_validation_gold_loader_refuses_references():
    if not LOCK.is_file():
        pytest.skip("frozen split is absent")
    lock = load_split_lock(LOCK)
    rows = load_inputs(VENDOR, "validation", "T2", lock)
    assert len(rows) == 454
    assert rows[0]["old_items"] is not None
    with pytest.raises(Exception):
        load_gold(VENDOR, "validation", "T2", rows)
