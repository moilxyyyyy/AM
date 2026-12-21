import ast
from pathlib import Path

from gmem.datasets.alps_v3 import load_gold, load_inputs, load_split_lock
from gmem.experiment.delta_oracle_v3 import conservation_ok, load_dev_pairs, summarize
from gmem.experiment.e0_v3 import EXPECTED
from gmem.state.schema_v3 import canon_v3, plan_and_new

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / "src" / "gmem" / "experiment" / "delta_oracle_v3.py"
FORBIDDEN = {"canon_v3", "plan_and_new", "make_delta"}


def test_oracle_does_not_import_production_delta():
    tree = ast.parse(ORACLE.read_text(encoding="utf-8"))
    imported = set()
    called = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imported.update(alias.name for alias in node.names)
            if node.module:
                imported.add(node.module)
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called.add(node.func.id)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            called.add(node.func.attr)
    assert not (FORBIDDEN & imported)
    assert not (FORBIDDEN & called)
    text = ORACLE.read_text(encoding="utf-8")
    assert "gmem.state.schema_v3" not in text
    assert "gmem.state.multiset" not in text


def test_oracle_matches_production_and_v32_counts():
    vendor = ROOT / "vendor"
    lock_rows = load_split_lock(ROOT / "runs" / "pilot42_e0fix" / "source" / "split_manifest.json")
    pairs = load_dev_pairs(vendor, lock_rows)
    inputs = load_inputs(vendor, "dev", "T2", lock_rows)
    gold = load_gold(vendor, "dev", "T2", inputs)
    by_id = {row["benchmark_id"]: row for row in pairs}
    for row in inputs:
        plan, new = plan_and_new(row["old_items"], gold[row["uid"]]["items"], "value_label_time_scope")
        oracle = by_id[row["benchmark_id"]]["delta"]
        assert plan["drop"] == oracle["drop"]
        assert plan["n"] == oracle["n"]
        assert [canon_v3(item) for item in new] == [canon_v3(item) for item in oracle["new"]]
    dev = summarize(pairs)
    fit = summarize([row for row in pairs if row["placement"] == "fit"])
    inner = summarize([row for row in pairs if row["placement"] == "inner_dev"])
    assert conservation_ok(dev, fit, inner)["ok"]
    assert dev["n_hist"].get("8") == 1
    assert sum(dev["n_hist"].values()) == 454
    assert EXPECTED["dev_n"] == {"0": 2, "1": 18, "2": 409, "3": 23, "4": 1, "8": 1}
    assert EXPECTED["dev_add"] == 917
    assert EXPECTED["legacy"]["union_only"] == 26
    assert EXPECTED["legacy_fit"]["n_all"] == 565
    # A mistaken summary that writes n=8 frequency as 8 must not match.
    assert EXPECTED["dev_n"]["8"] != 8


def test_six_field_numbers_are_not_v3_expected():
    assert EXPECTED["dev_n"]["2"] != 402
    assert EXPECTED["dev_add"] != 926
    assert EXPECTED["legacy"]["no_fragment"] != 212
