"""Review protocol refusals, §7.2 numeric cases, reliability thresholds and the decision table."""

from __future__ import annotations

import copy
import json

import pytest

import pipeline
import synth
from gmem.ab_b13 import decision, delivery, fixtures, freeze, review, score
from gmem.ab_b13.util import Hold, Wait, read_json, sha_file, write_json, write_jsonl


# -- §7.2 numbers -------------------------------------------------------------------
def _gold(n=2):
    G = [[f"g{i}", "hobby", None] for i in range(n)]
    return {"request_id": "r", "group_key": "k", "O": [], "G": G, "gold_items": G, "plan": {"drop": [], "n": n}}


def _row(values, legacy=True):
    items = [[v, "hobby", None] for v in values]
    return {"request_id": "r", "legacy_valid": legacy, "strict_valid": legacy, "all_nonblank": legacy, "parsed_items": items if legacy else None}


def _verdict(links, states=None, kept=None, pair="DISTINCT"):
    n = len(links)
    slots = [{"state": (states or ["SUPPORTED"] * n)[i], "kept": (kept or ["NONE"] * n)[i], "links": links[i], "why": "w", "e": []} for i in range(n)]
    return {"mode": "SINGLE", "slots": slots, "pairs": {(i, j): pair for i in range(n) for j in range(i + 1, n)}}


M, O = ["MATCH", "OK", "OK"], ["OTHER", "NA", "NA"]


def test_registered_numeric_cases():
    gold = _gold()
    both_first = score.request_metrics(_row(["a", "b"]), gold, _verdict([[M, O], [M, O]]))
    assert both_first["f_lo"] == both_first["f_hi"] == 0.5
    swapped = score.request_metrics(_row(["a", "b"]), gold, _verdict([[O, M], [M, O]]))
    assert swapped["f_lo"] == 1.0 and swapped["clean_lo"]
    metadata = score.request_metrics(_row(["a", "b"]), gold, _verdict([[["MATCH", "BAD", "OK"], O], [O, M]]))
    assert metadata["f_lo"] == 1.0 and metadata["f3_lo"] == 0.5 and not metadata["cleanv3_lo"]
    possible = score.request_metrics(_row(["a", "b"]), gold, _verdict([[M, O], [O, M]], states=["SUPPORTED", "UNRESOLVED"]))
    assert (possible["f_lo"], possible["f_hi"]) == (0.5, 1.0) and not possible["clean_lo"] and possible["clean_hi"]
    invalid = score.request_metrics(_row([], legacy=False), gold, None)
    assert invalid["f_hi"] == 0.0 and invalid["invalid"] and not invalid["clean_hi"]
    with pytest.raises(Hold):
        score.request_metrics(_row(["a", "b"]), gold, None)
    with pytest.raises(Hold):
        score.paired({"a": both_first}, {}, ["a"], 10, 2701)


def test_three_way_disagreement_and_majority():
    votes = [_verdict([[M, O]], states=[s]) for s in ("SUPPORTED", "PARTIAL", "UNSUPPORTED")]
    for v in votes:
        v["pairs"] = []
    merged = score.merge_candidate(votes, [["a", "b", None]], 2)
    assert merged["mode"] == "TRIPLE" and merged["slots"][0]["state"] == "UNRESOLVED"
    meta = [_verdict([[["MATCH", x, "OK"]]]) for x in ("OK", "BAD", "UNKNOWN")]
    for v in meta:
        v["pairs"] = []
    assert score.merge_candidate(meta, [["a", "b", None]], 1)["slots"][0]["links"][0] == ["MATCH", "UNKNOWN", "OK"]


def test_bootstrap_is_paired_and_reproducible():
    assert score.bootstrap_table(5, 2701, 50) == score.bootstrap_table(5, 2701, 50)
    table = score.bootstrap_table(4, 2701, 10000)
    assert score.interval([0.5] * 4, table) == (0.5, 0.5)


def _unit(group, match_a, match_b, state="SUPPORTED"):
    a = _verdict([[M if match_a else O]])
    b = _verdict([[M if match_b else O]], states=[state])
    a["pairs"], b["pairs"] = [], []
    items = [["x", "y", None]]
    return {"group": group, "items": items, "r1": a, "r2": b, "r3": None, "merged": score.merge_candidate([a, b], items, 1), "challenge": False}


def test_reliability_thresholds():
    assert score.reliability([_unit(f"g{i}", True, True) for i in range(12)])["status"] == "OK"
    assert score.reliability([_unit(f"g{i}", True, True) for i in range(11)])["status"] == "LOW_INFORMATION"
    nine = [_unit(f"g{i}", i < 9, i < 9) for i in range(12)]
    assert score.reliability(nine)["status"] == "LOW_INFORMATION"
    zero = score.reliability([_unit(f"g{i}", False, False) for i in range(12)])
    assert zero["positive_agreement"] is None and zero["status"] == "LOW_INFORMATION"
    disagree = [_unit(f"g{i}", True, i > 6) for i in range(12)]
    assert score.reliability(disagree)["status"] == "HOLD_REVIEW"
    empty = score.reliability([])
    assert empty["state_agreement"] is None and empty["label_scope_agreement"] is None


# -- decision table -----------------------------------------------------------------
def _metrics(J=(0.6, 0.6), JA=0.1, joint=(0.1, 0.02, 0.2), clean=0.5, u=0.0, serial=True, strict=None):
    def arm(value):
        return {"E+": {"f_lo": value[0], "f_hi": value[1], "strict_f_lo": value[0], "strict_f_hi": value[1], "clean_lo": clean, "clean_hi": clean, "u_lo": u, "u_hi": u}}

    def diff(mean, lo, hi):
        return {c: {"mean": mean, "ci_low": lo, "ci_high": hi} for c in ("conservative", "optimistic")}

    zero = diff(0.0, 0.0, 0.0)
    ja = diff(JA, JA - 0.05, JA + 0.05)
    s = diff(*joint)
    return {
        "arms": {"FIX-J": arm(J), "AR": arm((0.5, 0.5))} | ({"FIX-S": arm((0.5, 0.5))} if serial else {}),
        "comparisons": {"FIX-J_vs_AR": {"status": "COMPLETE", "n": 57, "f": ja, "strict_f": ja},
                        "FIX-J_vs_FIX-S": {"status": "COMPLETE", "n": 56, "f": s, "strict_f": diff(*strict) if strict else s, "clean": zero, "u": zero} if serial else {"status": "NOT_ESTIMABLE", "n": 0}},
        "reliability": {name: {"status": "OK"} for name in ("global", "AR", "FIX-J", "FIX-S")},
        "sensitivity": {},
    }


GO = {"trigger_serial": True}


def test_decision_boundaries_and_sensitivity():
    assert decision.decide_from(None, None)["delivery"] == "NOT_ASSESSED"
    assert decision.decide_from({"trigger_serial": False}, None)["coordination"] == "NOT_ESTIMABLE"
    good = decision.decide_from(GO, _metrics())
    assert (good["capability"], good["coordination"], good["robustness"], good["next_allowed"]) == ("CAPABLE_SIGNAL", "JOINT_SIGNAL", "STABLE", "DISCUSS_INDEPENDENT_REPLICATION")
    fragile = decision.decide_from(GO, _metrics(J=(0.42, 0.42)))
    assert fragile["robustness"] == "HOLD_FRAGILE" and fragile["next_allowed"] == "REPORT_ONLY"
    assert decision.decide_from(GO, _metrics(J=(0.38, 0.45)))["capability"] == "HOLD_UNCERTAINTY"
    assert decision.decide_from(GO, _metrics(J=(0.2, 0.2)))["capability"] in ("HOLD_CAPABILITY", "STOP_WEAK")
    weak = _metrics(J=(0.2, 0.2))
    weak["j_ci"] = {"f_conservative": (0.1, 0.25), "f_optimistic": (0.1, 0.25)}
    assert decision.decide_from(GO, weak)["capability"] == "STOP_WEAK"
    assert decision.decide_from(GO, _metrics(joint=(0.0, -0.02, 0.04)))["coordination"] == "NO_USEFUL_JOINT_SIGNAL"
    assert decision.decide_from(GO, _metrics(joint=(0.06, -0.02, 0.2)))["coordination"] == "HOLD_JOINT"
    assert decision.decide_from(GO, _metrics(serial=False))["coordination"] == "NOT_ESTIMABLE"
    strict = decision.decide_from(GO, _metrics(strict=(0.0, -0.1, 0.02)))
    assert strict["next_allowed"] == "REPORT_ONLY" and "STRICT_SENSITIVITY_FAILED" in strict["reason_codes"]


def test_review_problems_block_only_affected_conclusions():
    m = _metrics()
    m["reliability"]["FIX-S"] = {"status": "LOW_INFORMATION"}
    out = decision.decide_from(GO, m)
    assert out["capability"] == "CAPABLE_SIGNAL" and out["coordination"] == "LOW_INFORMATION"
    m = _metrics()
    m["reliability"]["global"] = {"status": "HOLD_REVIEW"}
    out = decision.decide_from(GO, m)
    assert out["capability"] == out["coordination"] == "HOLD_REVIEW" and out["next_allowed"] == "REPORT_ONLY"
    m = _metrics()
    m["sensitivity"] = {"FIX-J_vs_FIX-S": {"status": "HOLD_JUDGE_SENSITIVITY"}}
    assert decision.decide_from(GO, m)["capability"] == "CAPABLE_SIGNAL"


# -- review protocol ------------------------------------------------------------------
def test_calibration_scoring_and_critical_items():
    votes = {(name, index): pipeline.cal_review(name, index) for name, index in
             [("C1", 0), ("C1", 1), ("C1", 2), ("C2", 0), ("C2", 1), ("C3", 0), ("C3", 1)]}
    assert fixtures.judge(votes)["pass"] and fixtures.judge(votes)["score"] == 12
    one_minor = copy.deepcopy(votes)
    one_minor[("C1", 0)]["slots"][0]["state"] = "PARTIAL"
    assert fixtures.judge(one_minor)["pass"] and fixtures.judge(one_minor)["score"] == 11
    critical = copy.deepcopy(votes)
    critical[("C1", 2)]["pairs"] = [[0, 1, "DISTINCT"]]
    assert not fixtures.judge(critical)["pass"]


def test_strict_json_and_vote_swapping():
    for text in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}'):
        with pytest.raises(ValueError):
            review.strict_json(text)
    before = {"cases": [{"state": "SUPPORTED", "why": "x"}]}
    after = {"cases": [{"state": "UNSUPPORTED", "why": "y"}]}
    assert review.changed_outside_errors(before, after, ["/cases/0/why"]) == ["/cases/0/state"]
    assert review.changed_outside_errors(before, after, ["/cases/0"]) == []


@pytest.fixture
def sealed(tmp_path, monkeypatch):
    ctx = synth.make_ctx(tmp_path)
    synth.write_eval(ctx)
    pipeline.run_b2(ctx, monkeypatch, {"AR": "partial", "FIX-J": "good", "FIX-S": "duplicate"})
    pipeline.review_key(ctx)
    pipeline.seal_all(ctx)
    return ctx


def test_registry_refusals(sealed):
    with pytest.raises(Wait, match="reviewer_registry"):
        review.register(sealed)
    assert (sealed.data / "reviewer_registry.template.json").is_file()
    with pytest.raises(Hold, match="family"):
        pipeline.register(sealed, ("alpha", "alpha", "gamma"))
    pipeline.register(sealed)
    data = read_json(sealed.data / "reviewer_registry.json")
    data["reviewers"][0]["version"] = "2"
    write_json(sealed.data / "reviewer_registry.json", data)
    with pytest.raises(Hold, match="registry changed"):
        review.register(sealed)


def test_phase_order_anonymity_and_session_reuse(sealed):
    pipeline.register(sealed)
    workload = review.plan(sealed, pipeline.count_tokens)
    assert workload["double_review_sources"] == 16
    with pytest.raises(Hold):
        review.pack(sealed, "A_REL", None, pipeline.count_tokens)
    with pytest.raises(Hold, match="calibration"):
        review.pack(sealed, "B", "primary-secondary", pipeline.count_tokens)
    operator = pipeline.Operator(sealed)
    assert review.pack(sealed, "CAL", None, pipeline.count_tokens)["status"] == "WAIT"
    requests = [(sealed.root / p["request_path"]).read_text(encoding="utf-8") for p in review.load_state(sealed, "CAL")["packets"].values()]
    assert len(requests) == 3
    operator.send("CAL", session="same-session")
    with pytest.raises(Hold, match="own session"):
        review.sync(sealed, "CAL")


def test_one_repair_then_hold_and_no_vote_swapping(sealed):
    pipeline.register(sealed)
    operator = pipeline.Operator(sealed)
    assert operator.round("CAL")["status"] == "COMPLETE"

    def bad_quote(entry, raw):
        if entry["attempt"] == 0 and entry["role"] == "primary":
            answer = json.loads(raw)
            slot = next(s for c in answer["cases"] for r in c["reviews"] for s in r["slots"] if s["e"])
            slot["e"][0][1] = "not in the source"
            return json.dumps(answer)
        return raw

    out = operator.round("B", "primary-secondary", bad_quote)
    assert out["status"] == "WAIT_REPAIR" and out["repairs"]
    st = review.load_state(sealed, "B")
    repair = next(p for p in st["packets"].values() if p["attempt"] == 1)
    assert "ORIGINAL_REQUEST" in (sealed.root / repair["request_path"]).read_text(encoding="utf-8")

    def swap(entry, raw):
        answer = json.loads(raw)
        answer["cases"][-1]["reviews"][-1]["slots"][-1]["why"] = "changed vote"
        return json.dumps(answer)

    operator.send("B", swap)
    review.sync(sealed, "B")
    with pytest.raises(Hold, match="unreported"):
        review.import_returns(sealed, "B", pipeline.count_tokens)


def test_truncation_splits_and_budget_is_enforced(sealed, monkeypatch):
    pipeline.register(sealed)
    operator = pipeline.Operator(sealed)
    operator.round("CAL")
    seen = []

    def truncate_one(entry, raw):
        if not seen and entry["role"] == "primary":
            seen.append(entry["packet_id"])
            return raw[: len(raw) // 2]
        return raw

    out = operator.round("B", "primary-secondary", truncate_one)
    assert out["status"] == "WAIT_REPAIR"
    st = review.load_state(sealed, "B")
    assert any(p["status"] == "SUPERSEDED" for p in st["packets"].values()) and any(p["parent"] == seen[0] for p in st["packets"].values())
    used = review.used_transfers(st) + review.reserved_slots(st)
    review.check_budget(st, "B", 64 - used)
    with pytest.raises(Hold, match="HOLD_REVIEW_BUDGET"):
        review.check_budget(st, "B", 65 - used)


def test_truncated_calibration_is_a_hold(sealed):
    pipeline.register(sealed)
    operator = pipeline.Operator(sealed)
    with pytest.raises(Hold, match="HOLD_CAL"):
        operator.round("CAL", mutate=lambda entry, raw: raw[:40])


def test_received_answer_cannot_be_overwritten(sealed):
    pipeline.register(sealed)
    operator = pipeline.Operator(sealed)
    operator.round("CAL")
    assert review.import_returns(sealed, "CAL", pipeline.count_tokens)["status"] == "COMPLETE"
    entry = next(iter(review.load_state(sealed, "CAL")["packets"].values()))
    (sealed.root / entry["return_path"]).write_text("{}", encoding="utf-8")
    with pytest.raises(Hold, match="overwritten"):
        review.import_returns(sealed, "CAL", pipeline.count_tokens)


def test_lost_anonymisation_key_is_a_hold(sealed):
    freeze.key_path(sealed.cfg["run"]).write_bytes(b"x" * 32)
    with pytest.raises(Hold, match="key"):
        review.master_key(sealed)


# -- locks, tests gate and package ------------------------------------------------------
def test_preflight_through_the_cli_tolerates_only_its_own_lock(tmp_path, monkeypatch):
    from gmem.ab_b13 import __main__ as cli

    ctx = synth.make_ctx(tmp_path)
    (ctx.out / "run.json").unlink()
    for path in (ctx.out / "locks").glob("*"):
        path.unlink()
    (ctx.out / "locks").rmdir()
    monkeypatch.setattr(cli, "load_context", lambda config, data: ctx)
    monkeypatch.setattr(freeze, "versions", lambda: dict(freeze.EXPECTED_VERSIONS))
    monkeypatch.setattr(freeze, "check_parent", lambda c: {})
    monkeypatch.setattr(freeze, "check_sources", lambda c: {})
    real = freeze.preflight
    monkeypatch.setattr(freeze, "preflight", lambda c: real(c, fingerprint=False))
    assert cli.main(["--config", "x", "--data-root", "y", "preflight"]) == 0
    assert read_json(ctx.out / "run.json")["execution_profile"] == "SHARED_GPU_AUTO_V1"
    assert cli.main(["--config", "x", "--data-root", "y", "preflight"]) == 0
    (ctx.out / "run.json").unlink()
    write_json(ctx.out / "runtime" / "dispatch.jsonl", {})
    assert cli.main(["--config", "x", "--data-root", "y", "preflight"]) == 20



def test_code_drift_and_test_report_gate(tmp_path, monkeypatch):
    ctx = synth.make_ctx(tmp_path)
    (ctx.package / "a.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(freeze, "CODE_FILES", ("a.py",))
    write_json(ctx.lock("code"), {"files": freeze.code_entries(ctx)})
    freeze.check_code_lock(ctx)
    (ctx.package / "a.py").write_text("x = 2\n", encoding="utf-8")
    with pytest.raises(Hold, match="HOLD_DRIFT"):
        freeze.check_code_lock(ctx)

    tests = ctx.out / "tests"
    tests.mkdir()
    ok = '<testsuite><testcase name="a"/></testsuite>'
    (tests / "ab.xml").write_text(ok, encoding="utf-8")
    for bad in ('<testsuite/>', '<testsuite><testcase name="a"><skipped/></testcase></testsuite>', '<testsuite><testcase name="a"><failure/></testcase></testsuite>'):
        (tests / "b13.xml").write_text(bad, encoding="utf-8")
        with pytest.raises(Hold, match="HOLD_TESTS"):
            freeze.check_tests(ctx)
    (tests / "b13.xml").write_text(ok, encoding="utf-8")
    assert freeze.check_tests(ctx)["b13"]["tests"] == 1


def test_package_omission_and_blind_leak_fail(tmp_path, monkeypatch):
    ctx = synth.make_ctx(tmp_path)
    write_jsonl(ctx.data / "pred" / "raw" / "AR.jsonl", [{"request_id": "x"}])
    write_json(ctx.data / "freeze" / "a.json", {"a": 1})
    write_json(ctx.out / "status.json", {"execution": "WAIT_REVIEW"})
    out = delivery.deliver(ctx)
    inventory, manifest = ctx.root / out["inventory"], ctx.root / out["manifest"]
    delivery.check_package(ctx, inventory, manifest)

    write_json(ctx.data / "freeze" / "late.json", {})
    with pytest.raises(Hold, match="not in inventory"):
        delivery.check_package(ctx, inventory, manifest)
    (ctx.data / "freeze" / "late.json").unlink()

    text = manifest.read_text(encoding="utf-8")
    manifest.write_text("".join(line + "\n" for line in text.splitlines() if "freeze/a.json" not in line), encoding="utf-8")
    with pytest.raises(Hold, match="omits"):
        delivery.check_package(ctx, inventory, manifest)

    blind = ctx.data / "pred" / "raw" / "AR.jsonl"
    manifest.write_text(text + f"{sha_file(blind)}  {blind.relative_to(ctx.root).as_posix()}\n", encoding="utf-8")
    with pytest.raises(Hold, match="excluded file"):
        delivery.check_package(ctx, inventory, manifest)
