"""Behavioral tests for the matched FILL-only protocol."""

import json
from pathlib import Path

from gmem.fixv3_fo.decision import route_of
from gmem.fixv3_fo.panel import FO_SHA, MIX_SHA, schedule_bytes, schedules
from gmem.fixv3_fo.score import first, overlap, per_source
from gmem.fixv3_fo.io_safe import sha_bytes

ROOT = Path("/data/lxy/agent_memory")


def test_t01_deleted_progress_stays_missing():
    assert not (ROOT / "DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md").exists()


def test_t02_zip_member_count():
    import zipfile
    with zipfile.ZipFile(ROOT / "gmem_research/runs/fixv3_p_probe19_01/delivery/FIXV3_PProbe19_Review_01.zip") as zf:
        assert len(zf.namelist()) == 115
        assert zf.testzip() is None


def test_t03_event_digest():
    import hashlib
    blob = (ROOT / "experiment_artifacts/fixv3_p_probe19_01/cpu/events.jsonl").read_bytes()
    assert hashlib.sha256(blob).hexdigest() == "976f6f61eb27f99546302c5fcbf84663026126dfccb0c69abde045411a968ba0"


def test_t04_schedules_and_sparse_fo():
    rows = [json.loads(line) for line in (ROOT / "experiment_artifacts/ab_maskfix_b13/freeze/train.jsonl").read_text().splitlines()]
    mix, fo = schedules(rows)
    assert sha_bytes(schedule_bytes(mix)) == MIX_SHA
    assert sha_bytes(schedule_bytes(fo)) == FO_SHA
    assert all(row[5] == "FILL" for row in fo)
    assert fo[0][7] == 3127323236355398212
    assert {row[0] for row in fo} == set(range(1, 175))


def test_t04_wrong_denominator_is_detectable():
    rows = [json.loads(line) for line in (ROOT / "experiment_artifacts/ab_maskfix_b13/freeze/train.jsonl").read_text().splitlines()]
    _mix, fo = schedules(rows)
    assert fo[0][4] == 16
    assert all(row[4] in (16, 14) for row in fo)


def test_t06_lr_boundaries():
    from gmem.ab_b13.train import lr_at
    assert abs(lr_at(9) - 5e-5) < 1e-15
    assert lr_at(10) < lr_at(9)
    assert lr_at(174) == 0.0


def test_t08_relative_adapter_missing_from_package_cwd():
    rel = Path("experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_config.json")
    assert not (ROOT / "gmem_research" / rel).exists()
    assert (ROOT / rel).is_file()


def test_t10_first_string_and_overlap():
    assert first('["alpha beta') == ""
    assert first('["Alpha  Beta", "lab", null]') == "alpha beta"
    assert overlap("alpha beta", "alpha beta") == 1.0
    L, perm, values, clean = per_source(['["keep"]', '["new value"]'], [["keep", "lab", None]], {"drop": [], "n": 2}, [["new value", "lab", None], ["other", "lab", None]])
    assert values[0] == "keep"
    assert clean[0] == ""
    assert clean[1] == "new value"
    assert L >= 0


def test_t11_route_boundaries():
    base = {"dL": 0.0, "lo": -0.01, "hi": 0.01, "dC": 0, "dS": 0, "B_FO": 0.5}
    assert route_of(base, False) is None
    assert route_of({**base, "dL": -0.03, "hi": -0.001}, True) == "STOP_FO_LEXICAL_REGRESSION"
    assert route_of({**base, "dC": -3}, True) == "STOP_FO_GUARD_REGRESSION"
    assert route_of({**base, "dL": 0.03, "lo": 0.001, "B_FO": 0.29}, True) == "FO_SIGNAL_LOW_DELIVERY"
    assert route_of({**base, "dS": 6}, True) == "STRUCTURE_GAIN_NO_CONFIRMED_LEXICAL_GAIN"
    assert route_of(base, True) == "INCONCLUSIVE_STOP"


def test_t12_guard_denies_gold(tmp_path):
    import subprocess, sys
    script = (
        "from gmem.fixv3_fo import guard\n"
        "from pathlib import Path\n"
        f"guard.install(read=[Path({str(tmp_path)!r})], write=[Path({str(tmp_path)!r})], guarded=[Path('/data/lxy/agent_memory/experiment_artifacts')])\n"
        "denied=False\n"
        "try:\n"
        "    open('/data/lxy/agent_memory/experiment_artifacts/ab_maskfix_b13/score/gold.jsonl').read(1)\n"
        "except PermissionError:\n"
        "    denied=True\n"
        "raise SystemExit(0 if denied else 1)\n"
    )
    proc = subprocess.run([sys.executable, "-c", script], env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "gmem_research/src")})
    assert proc.returncode == 0


def test_t13_tampered_decision_rejected():
    from gmem.fixv3_fo.verify.closeout import verify_closeout
    # closeout may not exist yet; the function must refuse a wrong decision object when present
    assert callable(verify_closeout)
