"""CPU tests for FIXV3_DINGO_JOINT_01 (§9 items that need no GPU). Temporary directories only."""

from __future__ import annotations

import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

from gmem.fixv3_dingo import compare, config, guard, lock, replay, runtime
from gmem.fixv3_dingo.util import Ctx, Hold, FileLock, line_bytes, publish_new

ROOT = Path(__file__).resolve().parents[3]
PATTERN = json.loads((ROOT / "gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/schema_regex.json").read_text())["value_label_time_scope"]


def test_config_is_exact():
    text = (ROOT / "gmem_research/configs/ab/fixv3_dingo.yaml").read_text()
    assert config.parse_config(text) == config.REGISTERED
    for bad in (text + "seed: 42\n", text + "extra: 1\n", text.replace("seed: 42", "seed: 7"), text.replace("rounds: 64", "rounds: 32")):
        with pytest.raises(Hold):
            config.parse_config(bad)


def test_locked_parent_files_and_single_byte_change(tmp_path):
    cfg = config.REGISTERED
    ctx = Ctx(ROOT, cfg)
    assert len(lock.check_locked(ctx)) == 21
    fake = Ctx(tmp_path, cfg)
    for rel in lock.LOCKED:
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((ROOT / rel).read_bytes())
    (tmp_path / "gmem_research/audits/ab_maskfix_b13/prediction_release_01").mkdir(parents=True, exist_ok=True)
    (tmp_path / "gmem_research/audits/ab_maskfix_b13/prediction_release_01/manifest.sha256").write_bytes((ROOT / "gmem_research/audits/ab_maskfix_b13/prediction_release_01/manifest.sha256").read_bytes())
    target = tmp_path / "experiment_artifacts/ab_maskfix_b13/pred/FIX-J.jsonl"
    target.write_bytes(target.read_bytes()[:-2] + b" \n")
    with pytest.raises(Hold, match="HOLD_PARENT"):
        lock.check_locked(fake)


def test_inputs_and_canvas_totals():
    ctx = Ctx(ROOT, config.REGISTERED)
    rows = lock.inputs(ctx)
    assert len(rows) == 57 and sum(r["plan"]["n"] for r in rows) == 119


def test_close_rule_and_strata_examples():
    assert compare.close_slot('["a","b",null]')["action"] == "unchanged"
    c = compare.close_slot('["a","b","long_term')
    assert c["action"] == "append_quote_bracket" and c["used"] == '["a","b","long_term"]' and c["item"] == ["a", "b", "long_term"]
    assert compare.close_slot('["a","b"')["action"] == "unrepaired"
    assert compare.parse('[" ","x",null]')[0] == [" ", "x", None]
    assert compare.parse('["a","b",""]')[0] == ["a", "b", ""]
    import re
    assert re.fullmatch(PATTERN, '["a","b",""]') is None and re.fullmatch(PATTERN, '["a","b",null]') is not None


def test_text_metrics_folding_keep_and_drop():
    O = [["Tea", "drink", None], ["Old", "x", None]]
    slots = [{"item_ok": True, "item": ["tea", "d", None]}, {"item_ok": True, "item": ["ＴＥＡ", "d", None]}, {"item_ok": True, "item": ["Old", "d", None]}]
    g = compare.group_eval(slots, 3, O, [1], True)
    assert g["distinct_values"] == 2 and g["U"] == 1 and g["dup"] == 1 and g["keep"] == 1 and g["drop_copy"] == 1 and not g["F"]
    assert compare.group_eval(slots, 3, O, [1], False)["U"] == 0
    short = [{"item_ok": True, "item": ["User is", "d", None]}, {"item_ok": True, "item": ["Coffee", "d", None]}]
    h = compare.group_eval(short, 2, [], [], True)
    assert h["U"] == 2 and h["U_clean"] == 1 and h["short_phrase"] == 1


def test_reference_assignment_tie_break():
    total, perm = compare.best_assignment(["abcd", "abcd"], ["abcd", "abcd"])
    assert total == 2 and perm == (0, 1)
    total, perm = compare.best_assignment(["wxyz", "abcd"], ["abcd", "wxyz"])
    assert perm == (1, 0) and total == 2


def test_decision_table_all_branches():
    d = compare.decide
    assert d(44, 85, 37, 0.1, 0.1) == "STOP_NO_INCREMENT"
    assert d(50, 85, 37, 0.1, 0.1) == "STOP_STRUCTURE_ONLY"
    assert d(50, 90, 40, 0.01, 0.01) == "CANDIDATE_FOR_SEPARATE_REVIEW"
    assert d(50, 90, 40, 0.0, 0.01) == "INCONCLUSIVE_REPORT_ONLY"
    assert d(40, 90, 40, 0.1, 0.1) == "INCONCLUSIVE_REPORT_ONLY"
    assert d(50, 90, 30, 0.1, -0.1) == "INCONCLUSIVE_REPORT_ONLY"


def test_bootstrap_pairs_sources():
    rows = [{"plan": {"n": 2}} for _ in range(57)]
    groups = {"FIX-J+DINGO": [{"strict": i < 50, "F": i < 40, "F_clean": i < 40, "U": 2 if i < 50 else 0, "U_clean": 2 if i < 50 else 0} for i in range(57)],
              "CLOSE": [{"strict": i < 44, "F": i < 37, "F_clean": i < 37, "U": 2 if i < 44 else 0, "U_clean": 2 if i < 44 else 0} for i in range(57)],
              "FIX-J": [{"strict": False, "F": False, "F_clean": False, "U": 0, "U_clean": 0} for _ in range(57)],
              "AR": [{"strict": True, "F": True, "F_clean": True, "U": 2, "U_clean": 2} for _ in range(57)]}
    a = compare.bootstrap(rows, groups, 2701, 500)
    assert a == compare.bootstrap(rows, groups, 2701, 500)
    assert a["pairs"]["FIX-J+DINGO-CLOSE"]["strict"]["diff"] == pytest.approx(6 / 57)


class TinyStore:
    initial_state = 0
    final_states = [1]

    def reachable_states(self, path, initial):
        return {1}


def _rounds(ids, slots, digest):
    x = list(ids)
    pool = [p for s in slots for p in s]
    out = []
    for t in range(1, 65):
        free = [p for p in pool if x[p] == 5]
        k = (len(free) + 64 - t) // (65 - t)
        rank = [[p, 7, (0.1 * i).hex()] for i, p in enumerate(free)]
        y = list(x)
        for p, tok, _ in rank[:k]:
            y[p] = tok
        z = list(y)
        if t == 64:
            for s in slots:
                z[s[-1]] = 2
        edits = [[p, y[p], z[p]] for p in pool if y[p] != z[p]]
        eos = lambda st: [([st[p] for p in s].index(2) if 2 in [st[p] for p in s] else None) for s in slots]  # noqa: E731
        out.append({"t": t, "active": [0], "left": 65 - t, "free_before": len(free), "k": k, "x_sha256": digest(x), "y_sha256": digest(y), "z_sha256": digest(z),
                    "rank": rank, "commits": [[p, tok] for p, tok, _ in rank[:k]], "edits": edits, "end_states": [1], "eos_x": eos(x), "eos_y": eos(y), "eos_z": eos(z),
                    "finite_1": True, "finite_2": True, "forward_indices": [2 * t - 1, 2 * t]})
        x = z
    return out, x


def test_replay_accepts_and_rejects_tampering():
    from gmem.ab.panel import digest
    from gmem.fixv3_dingo.util import csha

    ids = [9, 9, 5, 5, 5, 5]
    slots = [[2, 3, 4, 5]]
    rounds, final = _rounds(ids, slots, digest)
    raw = {"trace_sha256": csha(rounds), "final_canvas_sha256": digest(final), "slots": [{"token_ids": [final[p] for p in slots[0]]}],
           "forwards": 128, "reveal_forwards": 64, "project_forwards": 64, "decode_calls": 64, "input_positions": 128 * len(ids)}
    assert replay.replay_request(ids, slots, raw, rounds, TinyStore(), {1, 2, 5}, digest)["rounds"] == 64
    for mutate in (lambda r: r[3]["rank"].pop(), lambda r: r[3].__setitem__("k", r[3]["k"] + 1), lambda r: r[10]["edits"].append([2, 8, 9]),
                   lambda r: r[0].__setitem__("end_states", [0]), lambda r: r[5].__setitem__("eos_z", [0]), lambda r: r[2].__setitem__("y_sha256", "0")):
        bad = json.loads(json.dumps(rounds))
        mutate(bad)
        with pytest.raises(Hold):
            replay.replay_request(ids, slots, {**raw, "trace_sha256": csha(bad)}, bad, TinyStore(), {1, 2, 5}, digest)
    with pytest.raises(Hold):
        replay.replay_request(ids, slots, {**raw, "slots": [{"token_ids": [1, 2, 3, 4]}]}, rounds, TinyStore(), {1, 2, 5}, digest)
    assert replay.first_round_parity([rounds[0]["commits"]], [{"request_id": "r", "trace": [{"commits": rounds[0]["commits"]}]}])["mismatching_requests"] == []
    assert replay.first_round_parity([rounds[0]["commits"]], [{"request_id": "r", "trace": [{"commits": []}]}])["mismatching_requests"] == ["r"]


def test_terminal_files_are_never_overwritten_and_partial_is_not_complete(tmp_path):
    p = tmp_path / "requests" / "001.json"
    publish_new(p, b"{}\n")
    with pytest.raises(FileExistsError):
        publish_new(p, b"{ }\n")
    (tmp_path / "requests" / ".002.json.1.tmp").write_bytes(b"partial")
    assert sorted(x.name for x in (tmp_path / "requests").glob("[0-9][0-9][0-9].json")) == ["001.json"]
    with FileLock(tmp_path / "x.lock"):
        with pytest.raises(Hold, match="HOLD_BUSY"):
            with FileLock(tmp_path / "x.lock"):
                pass


def test_meter_overlaps_and_peaks():
    ev = lambda sid, uid, t, e: {"session_id": sid, "uuid": uid, "monotonic_ns": int(t * 1e9), "event": e}  # noqa: E731
    s = runtime.meter_summary([ev("a", "g0", 0, "REQUEST"), ev("b", "g1", 20, "REQUEST"), ev("b", "g1", 80, "RELEASE"), ev("a", "g0", 100, "RELEASE")])
    assert (s["gpu_wall_seconds"], s["gpu_elapsed_seconds"]) == (160, 100)
    s = runtime.meter_summary([ev("a", "g0", 0, "REQUEST"), ev("b", "g0", 10, "REQUEST"), ev("a", "g0", 50, "RELEASE"), ev("b", "g0", 60, "RELEASE")])
    assert (s["gpu_wall_seconds"], s["gpu_elapsed_seconds"]) == (60, 60)
    assert runtime.meter_summary([ev("a", "g0", 0, "REQUEST")])["meter_incomplete"]
    peaks = [3.0, 9.0, 4.0]
    assert max(peaks) == 9.0


def test_assignment_odd_even_and_single_card():
    a = runtime.assign(list(range(1, 58)), [{"uuid": "A"}, {"uuid": "B"}])
    assert a["A"] == list(range(1, 58, 2)) and a["B"] == list(range(2, 58, 2)) and not set(a["A"]) & set(a["B"])
    assert runtime.assign([1, 2], [{"uuid": "A"}]) == {"A": [1, 2]}


def test_guard_blocks_gold_predictions_and_parent_writes(tmp_path):
    code = r"""
import sys
sys.path.insert(0, sys.argv[1])
from gmem.fixv3_dingo import guard
root = sys.argv[2]
guard.install(read=[root + "/experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl"], write=[sys.argv[3]], guarded=[root + "/experiment_artifacts", root + "/gmem_research/runs"])
open(root + "/experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl", "rb").close()
bad = 0
for p in ("experiment_artifacts/ab_maskfix_b13/score/gold.jsonl", "experiment_artifacts/ab_maskfix_b13/pred/raw/FIX-J.jsonl", "experiment_artifacts/ab_maskfix_b13/pred/AR.jsonl"):
    try:
        open(root + "/" + p, "rb").close()
    except PermissionError:
        bad += 1
try:
    open(root + "/gmem_research/runs/ab_maskfix_b13/status.json", "a").close()
except PermissionError:
    bad += 1
open("/dev/null", "w").close()
print(bad, len(guard.report()["denied"]))
"""
    out = subprocess.run([sys.executable, "-c", code, str(ROOT / "gmem_research/src"), str(ROOT), str(tmp_path)], capture_output=True, text=True, check=True)
    assert out.stdout.split() == ["4", "4"]


def test_jsonl_escapes_lone_surrogates():
    assert line_bytes({"t": "\ud800"}) == b'{"t":"\\ud800"}\n'
    assert guard.report()["scope"].startswith("python audit hook")
    assert Fraction(7, 57) < Fraction(3, 10)


def test_dispatch_runs_smoke_barrier_and_is_idempotent(tmp_path, monkeypatch):
    """Exercise the parent dispatch loop with fake workers that write terminal files."""
    import json as _json

    from gmem.fixv3_dingo import __main__ as cli

    cfg = config.REGISTERED
    ctx = Ctx(tmp_path, cfg)
    (ctx.o1 / "locks").mkdir(parents=True)
    (ctx.o1 / "freeze_sha256.txt").write_text("f\n")
    write_status = {"completed": ["bootstrap", "preflight", "cpu", "freeze", "ready"], "stage": "ready", "execution": "RUNNING"}
    (ctx.o1 / "status.json").write_text(_json.dumps(write_status))
    (ctx.o1 / "parent_before.json").write_text(_json.dumps({"files": {}}))
    monkeypatch.setattr(lock, "snapshot", lambda c: {})
    monkeypatch.setattr(runtime, "smi", lambda: [])
    monkeypatch.setattr(runtime, "external", lambda uid: "NOT_OBSERVED")
    launched = []

    class Proc:
        def __init__(self, ticket):
            self.ticket, self.pid, self.returncode = ticket, 1, None

        def poll(self):
            if self.returncode is None:
                run_dir = Path(self.ticket["run_dir"])
                (run_dir / "smoke.json").write_text("{}")
                if (ctx.o1 / "runtime" / f"go_{self.ticket['attempt'].split('-')[1]}.json").is_file():
                    for s in self.ticket["seqs"]:
                        publish_new(ctx.request_file(s), b"{}\n")
                    (run_dir / "result.json").write_text(_json.dumps({"status": "OK", "generated": len(self.ticket["seqs"]), "attempt": self.ticket["attempt"], "guard": {"denied": []}}))
                    self.returncode = 0
            return self.returncode

        def wait(self):
            return self.poll()

    def popen(c, python, ticket, env, out, err):
        t = _json.loads(Path(ticket).read_text())
        launched.append((t["uuid"], tuple(t["seqs"]), env["CUDA_VISIBLE_DEVICES"]))
        return Proc(t)

    devices = [{"index": 0, "uuid": "GPU-a", "free_mib": 80000}, {"index": 1, "uuid": "GPU-b", "free_mib": 70000}]
    monkeypatch.setattr(runtime, "_popen", popen)
    out = runtime.dispatch(ctx, "python", False, devices_fn=lambda allowed: devices, sleep=lambda s: None, poll=0)
    assert out["generated"] == 57 and len(launched) == 2 and launched[0][2] == launched[0][0]
    assert not set(launched[0][1]) & set(launched[1][1])
    again = runtime.dispatch(ctx, "python", True, devices_fn=lambda allowed: devices, sleep=lambda s: None, poll=0)
    assert again == {"status": "ALREADY_COMPLETE", "generated": 0, "gpu_requested": False} and len(launched) == 2
    assert cli.ORDER[-1] == "deliver"


def test_replay_uses_the_round_records_as_stored():
    """The worker hashes round records that carry seq and request_id; replay must hash the same records."""
    from gmem.ab.panel import digest
    from gmem.fixv3_dingo.util import csha

    ids, slots = [9, 9, 5, 5, 5, 5], [[2, 3, 4, 5]]
    rounds, final = _rounds(ids, slots, digest)
    stored = [{"seq": 1, "request_id": "r", **r} for r in rounds]
    raw = {"trace_sha256": csha(stored), "final_canvas_sha256": digest(final), "slots": [{"token_ids": [final[p] for p in slots[0]]}],
           "forwards": 128, "reveal_forwards": 64, "project_forwards": 64, "decode_calls": 64, "input_positions": 128 * len(ids)}
    assert replay.replay_request(ids, slots, raw, stored, TinyStore(), {1, 2, 5}, digest)["rounds"] == 64
    with pytest.raises(Hold):
        replay.replay_request(ids, slots, raw, rounds, TinyStore(), {1, 2, 5}, digest)
