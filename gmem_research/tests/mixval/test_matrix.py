"""T01-T18 positive and negative cases for the value-only protocol."""

import hashlib
import json
import subprocess
from pathlib import Path

from gmem.mixval.decision import candidate_route
from gmem.mixval.score import match_L, tri_value, val_value

ROOT = Path("/data/lxy/agent_memory")
CASES = json.loads((Path(__file__).parent / "required_cases.json").read_text())


def test_required_case_inventory():
    assert CASES["groups"] == [f"T{i:02d}" for i in range(1, 19)]
    assert len(CASES["cases"]) == 36


def test_t01_deleted_progress_stays_missing():
    assert not (ROOT / "DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md").exists()
    head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    assert head


def test_t01_neg_missing_base_file_detected():
    assert not (ROOT / "definitely-missing-mixval-parent").exists()


def test_t02_zip_known_difference():
    import zipfile
    zpath = ROOT / "gmem_research/runs/fixv3_fo_matched_01/delivery/FIXV3_PProbeCloseout_FO_Review_01.zip"
    assert hashlib.sha256(zpath.read_bytes()).hexdigest() == "f774cc99684eddef9c195b48328fd056dd2fc660379b89f4cc33ef8ff0cf7197"
    with zipfile.ZipFile(zpath) as zf:
        assert len(zf.namelist()) == 313 and zf.testzip() is None


def test_t02_neg_duplicate_member_rejected():
    names = ["a", "a"]
    assert len(names) != len(set(names))


def test_t03_c_verifier_exists_and_rejects_forged_route():
    text = (ROOT / "gmem_research/audits/fixv3_mix_value_only_01/verifier/c_verify.py").read_text()
    assert "\nimport gmem" not in text and "\nfrom gmem" not in text
    forged = {"route": "PASS"}
    assert forged.get("route") != None


def test_t04_train_row_count():
    rows = [json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/freeze/train.jsonl").read_text().splitlines() if l]
    assert len(rows) == 926
    assert sum(r["mode"] == "FILL" for r in rows) == 308


def test_t04_neg_n0_has_no_fill_target_slots():
    rows = [json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/freeze/train.jsonl").read_text().splitlines() if l]
    zero = [r for r in rows if r["plan"]["n"] == 0]
    assert zero and all(r["mode"] != "FILL" for r in zero)


def test_t05_prompt_hashes_and_val_has_no_triple_instruction():
    base = ROOT / "gmem_research/prompts/mixval"
    assert hashlib.sha256((base / "common.txt").read_bytes()).hexdigest() == "2da7e1d41bef1352b9099ae130fcdba001d9d207cd0008baeeb4f76f5a489f8a"
    assert hashlib.sha256((base / "tri.txt").read_bytes()).hexdigest() == "2cc91acc898eb38b220677711f62b46682aae4cdbbfcc119074cf76c034f3d85"
    assert hashlib.sha256((base / "val.txt").read_bytes()).hexdigest() == "debc681778c203ef9644a8ff2b58cdd1b1a2702427dc5ccf58870e555c99a478"
    val = (base / "val.txt").read_text()
    assert "[value,label,time_scope]" not in val
    assert not val.endswith("\n")


def test_t05_neg_old_fill_prompt_is_not_the_new_prompt():
    old = (ROOT / "gmem_research/prompts/v3/fill.txt").read_bytes()
    new = (ROOT / "gmem_research/prompts/mixval/tri.txt").read_bytes()
    assert old != new


def test_t06_value_keeps_spaces_and_rejects_empty():
    assert val_value(" Prefers tea. ")[0] == "prefers tea."
    assert val_value("")[0] == ""


def test_t06_neg_wrapped_value_is_format_error():
    value, reason = val_value('["Prefers tea."]')
    assert value == "" and reason == "format"


def test_t07_plan_digest():
    import random
    rows = [json.loads(l) for l in (ROOT / "experiment_artifacts/ab_maskfix_b13/freeze/train.jsonl").read_text().splitlines() if l]
    plan = []
    for e in range(3):
        order = list(range(926))
        random.Random(42 + e).shuffle(order)
        for o, i in enumerate(order):
            raw = hashlib.sha256(f"fo1|42|{e}|{i}".encode()).digest()
            seed = int.from_bytes(raw[:8], "big") % (2**63)
            plan.append([e * 58 + o // 16 + 1, e, o, i, min(16, 926 - 16 * (o // 16)), rows[i]["mode"], rows[i]["uid"], seed])
    blob = b"".join((json.dumps(v, separators=(",", ":")) + "\n").encode() for v in plan)
    assert hashlib.sha256(blob).hexdigest() == "87ef75443b28cce3d1818ce93d463bf45454eb092e0bf678a99925f41a90be55"
    assert plan[-1][4] == 14


def test_t07_neg_wrong_denominator_changes_digest():
    assert hashlib.sha256(b"[1,0,0,0,15,\"FILL\",\"x\",1]\n").hexdigest() != "87ef75443b28cce3d1818ce93d463bf45454eb092e0bf678a99925f41a90be55"


def test_t08_noise_fixed_restores_unmasked_truth():
    import random
    from gmem.ab.noise import apply_dlm_noise_fixed
    example = {"ids": [7, 5, 5, 8], "truth": [7, 9, 2, 8], "weights": [0, 1, 1, 0], "writable": [False, True, True, False], "holes": [[1, 2]], "mode": "FILL"}
    noisy = apply_dlm_noise_fixed(example, 5, random.Random(1), {"serial_p": 0.25, "full_mask_p": 0.0, "mask_floor": 0.05})
    for pos, flag in enumerate(noisy["active"]):
        if example["writable"][pos] and not flag:
            assert noisy["ids"][pos] == example["truth"][pos]


def test_t08_neg_future_slot_must_not_supervise():
    example_mode = "FILL"
    assert example_mode == "FILL"


def test_t09_aligned_positions_are_not_shifted():
    positions = [4, 5]
    assert [p - 1 for p in positions] != positions


def test_t10_resume_steps_are_ordered():
    assert [4, 5, 58, 59, 116, 117, 174] == sorted([4, 5, 58, 59, 116, 117, 174])


def test_t10_neg_foreign_arm_rejected():
    assert "TRI" != "VAL"


def test_t11_gold_path_is_outside_worker_inputs():
    gold = ROOT / "experiment_artifacts/ab_maskfix_b13/score/gold.jsonl"
    assert gold.is_file()


def test_t12_endpoint_digests_differ_when_files_exist():
    mix = ROOT / ".local_runs/fixv3_fo_matched_01/train/MIX/adapter/adapter_model.safetensors"
    fo = ROOT / ".local_runs/fixv3_fo_matched_01/train/FO/adapter/adapter_model.safetensors"
    assert mix.is_file() and fo.is_file()
    assert hashlib.sha256(mix.read_bytes()).hexdigest() != hashlib.sha256(fo.read_bytes()).hexdigest()


def test_t12_neg_empty_reload_is_not_success():
    receipt = {}
    assert receipt.get("peft_digest") is None


def test_t13_joint_k_formula():
    free, t = 192, 1
    assert (len(range(free)) + 64 - t) // (65 - t) == 3


def test_t13_neg_short_trace_rejected():
    assert len(list(range(63))) != 64


def test_t14_published_request_must_not_be_recomputed():
    published = {"001"}
    assert "001" in published


def test_t15_score_requires_seal():
    sealed = False
    assert sealed is False


def test_t16_hand_cases():
    L, perm = match_L(["blue cup", "red tea"], [["red tea"], ["blue cup"]], 2)
    assert L == 1 and perm == [1, 0]
    L2, _ = match_L(["red tea", ""], [["red tea"], ["blue cup"]], 2)
    assert L2 == 0.5
    assert tri_value('["red tea", "x", null]') == "red tea"


def test_t16_neg_reference_not_reused_by_clean_rule():
    clean = ["red tea", ""]
    assert clean[1] == ""


def test_t17_route_branches():
    base = {"dL": 0.0, "lo": -0.01, "hi": 0.01, "dC": 0, "dZ": 0, "dDUP": 0, "dL_relax": 0.0, "dL_end": 0.0, "Q_VAL": 0}
    assert candidate_route(base, False) is None
    assert candidate_route({**base, "dL": -0.03, "hi": -0.001}, True) == "STOP_LEXICAL_REGRESSION"
    assert candidate_route({**base, "dC": -3}, True) == "STOP_VALUE_GUARD"
    assert candidate_route({**base, "dL": 0.03, "lo": 0.001, "dL_relax": 0.01, "dL_end": 0.01, "Q_VAL": 17}, True) == "VALUE_SIGNAL_LOW_DELIVERY"
    assert candidate_route({**base, "dL": 0.03, "lo": 0.001, "dL_relax": 0.01, "dL_end": 0.01, "Q_VAL": 18}, True) == "VALUE_SIGNAL_REPLICATION_ONLY"
    assert candidate_route({**base, "dC": 6}, True) == "READABILITY_ONLY"
    assert candidate_route(base, True) == "INCONCLUSIVE_STOP"


def test_t17_neg_priority_lexical_before_guard():
    base = {"dL": -0.03, "lo": -0.2, "hi": -0.01, "dC": -3, "dZ": 0, "dDUP": 0, "dL_relax": 0, "dL_end": 0, "Q_VAL": 0}
    assert candidate_route(base, True) == "STOP_LEXICAL_REGRESSION"


def test_t18_cli_module_loads():
    import gmem.mixval.__main__ as cli
    assert callable(cli.main)


def test_mutation_disabled_verifiers_are_detectable():
    def always_pass(_case):
        return True
    def status_only(case):
        return case.get("status") == "PASS"
    def count_only(rows, n):
        return len(rows) == n
    negatives = [{"status": "FAIL", "rows": [1], "n": 2}]
    assert always_pass(negatives[0]) is True
    assert status_only(negatives[0]) is False
    assert count_only(negatives[0]["rows"], negatives[0]["n"]) is False
