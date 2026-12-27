"""§12.1 scheduling matrix with simulated devices, processes, time and faults."""

from __future__ import annotations

from pathlib import Path

import pytest

import synth
from gmem.ab_b13 import meter, scheduler, state
from gmem.ab_b13.util import EXIT_HOLD, EXIT_OK, EXIT_WAIT, FileLock, Hold, read_json, read_jsonl, write_json

BUS0, BUS1 = scheduler.PREFERRED_BUS[0], scheduler.PREFERRED_BUS[1]


def card(index, bus, uid, free=80000):
    return {"index": index, "uuid": uid, "bus": bus, "name": "A100", "total_mib": 81920, "free_mib": free, "util": "0"}


class Devices:
    def __init__(self, cards, visible=None, load="NOT_OBSERVED"):
        self.cards, self.load = cards, load
        self.visible = visible if visible is not None else [c["uuid"] for c in cards]
        self.probes = 0

    def smi(self):
        return [dict(c) for c in self.cards]

    def visible_uuids(self):
        self.probes += 1
        return list(self.visible)

    def external(self, uid, running_own):
        return self.load, next((c["free_mib"] for c in self.cards if c["uuid"] == uid), None)


class Clock:
    def __init__(self):
        self.ns = 0

    def __call__(self):
        return self.ns

    def sleep(self, seconds):
        self.ns += int(seconds * 1e9)


class Harness:
    """Fake workers: ``script[arm]`` is a list of (seconds, exit_code) per attempt."""

    def __init__(self, ctx, devices, script=None):
        self.ctx, self.devices = ctx, devices
        self.clock = Clock()
        self.script = script or {}
        self.launches, self.completed, self.order = [], set(), []
        self.live = set()
        self.max_live = 0

    def launcher(self, ticket, env, stdout, stderr):
        arm = ticket["arm"]
        assert env["CUDA_VISIBLE_DEVICES"] == ticket["device_uuid"]
        assert ticket["device_uuid"] not in self.live
        self.live.add(ticket["device_uuid"])
        self.max_live = max(self.max_live, len(self.live))
        plan = self.script.get(arm, [(5, 0)])
        seconds, code = plan.pop(0) if len(plan) > 1 else plan[0]
        self.launches.append((arm, ticket["device_uuid"], ticket["attempt_id"]))
        harness, start = self, self.clock.ns

        class Proc:
            pid = 1000 + len(self.launches)
            returncode = None

            def poll(self):
                if self.returncode is None and harness.clock.ns - start >= seconds * 1e9:
                    self.returncode = code
                    harness.live.discard(ticket["device_uuid"])
                    harness.order.append(arm)
                    if code == 0:
                        harness.completed.add((ticket["batch"], arm))
                    write_json(Path(ticket["run_dir"]) / "result.json", {"status": "OK" if code == 0 else "RESOURCE_ERROR", "reason": None if code == 0 else "out of memory"})
                return self.returncode

            def terminate(self):
                self.returncode = -15

        return Proc()

    def make(self, **kwargs):
        return scheduler.Scheduler(self.ctx, devices=self.devices, launcher=self.launcher, sleep=self.clock.sleep, clock_ns=self.clock,
                                   completion=lambda ctx, batch, task: (batch, task["arm"]) in self.completed, **kwargs)


def ready_ctx(tmp_path, trigger=True):
    ctx = synth.make_ctx(tmp_path)
    write_json(ctx.out / "ready.json", {"status": "READY_B0"})
    write_json(ctx.out / "b0.json", {"status": "TRAINABLE"})
    write_json(ctx.lock("endpoints"), {"synthetic": True})
    write_json(ctx.out / "structural.json", {"trigger_serial": trigger})
    return ctx


def two_cards(load="NOT_OBSERVED", **kwargs):
    return Devices([card(0, BUS0, "GPU-a"), card(1, BUS1, "GPU-b")], load=load, **kwargs)


@pytest.mark.parametrize("load", ["NOT_OBSERVED", "OBSERVED", "UNKNOWN"])
def test_two_cards_start_both_before_waiting(tmp_path, load):
    for batch in ("train", "infer-pair"):
        ctx = ready_ctx(tmp_path / batch / load)
        h = Harness(ctx, two_cards(load))
        code, payload = h.make().dispatch(batch)
        assert code == EXIT_OK and payload["status"] == "COMPLETE" and h.max_live == 2
        assert {d for _a, d, _n in h.launches} == {"GPU-a", "GPU-b"}
        ar = next(d for a, d, _n in h.launches if a == "AR")
        assert ar == "GPU-b"


def test_b0_uses_one_card_only(tmp_path):
    ctx = ready_ctx(tmp_path)
    h = Harness(ctx, two_cards())
    h.make().dispatch("b0")
    assert h.launches == [("B0", "GPU-a", "b0-B0-a01")] and h.max_live == 1


def test_authorization_boundary_and_physical_identity(tmp_path):
    ctx = ready_ctx(tmp_path / "one")
    h = Harness(ctx, two_cards(visible=["GPU-b"]))
    assert h.make().dispatch("train")[0] == EXIT_OK
    assert [(a, d) for a, d, _ in h.launches] == [("FIX", "GPU-b"), ("AR", "GPU-b")] and h.max_live == 1
    # Indices reversed and UUID order shuffled: the bus id decides.
    ctx = ready_ctx(tmp_path / "reversed")
    h = Harness(ctx, Devices([card(0, BUS1, "GPU-1"), card(1, BUS0, "GPU-9")]))
    h.make().dispatch("train")
    assert dict((a, d) for a, d, _ in h.launches) == {"FIX": "GPU-9", "AR": "GPU-1"}


def test_shared_load_and_timing_do_not_change_dispatch(tmp_path):
    seen = []
    for name, load, free, seconds in (("a", "NOT_OBSERVED", 80000, 5), ("b", "OBSERVED", 9000, 5000)):
        ctx = ready_ctx(tmp_path / name)
        devices = Devices([card(0, BUS0, "GPU-a", free), card(1, BUS1, "GPU-b", free)], load=load)
        h = Harness(ctx, devices, {"FIX": [(seconds, 0)], "AR": [(seconds, 0)]})
        assert h.make().dispatch("train")[0] == EXIT_OK
        seen.append([(a, d) for a, d, _ in h.launches])
        assert not any(e["event"] == "WAIT_RESOURCE" for e in read_jsonl(ctx.out / "runtime" / "dispatch.jsonl"))
    assert seen[0] == seen[1]


def test_oom_retries_same_card_then_other_without_rerunning_the_finished_arm(tmp_path):
    ctx = ready_ctx(tmp_path)
    h = Harness(ctx, two_cards(), {"FIX": [(3, 75), (3, 75), (3, 0)], "AR": [(20, 0)]})
    code, payload = h.make().dispatch("train")
    fix = [d for a, d, _ in h.launches if a == "FIX"]
    assert code == EXIT_OK and fix[:2] == ["GPU-a", "GPU-a"] and fix[2] == "GPU-b"
    assert sum(a == "AR" for a, _d, _n in h.launches) == 1
    assert [n for a, _d, n in h.launches if a == "FIX"] == ["train-FIX-a01", "train-FIX-a02", "train-FIX-a03"]
    assert len(payload["recoveries"]) == 2
    # Time of failed attempts stays counted.
    assert meter.summarize(read_jsonl(ctx.out / "meter" / "ledger.jsonl"))["by_arm"]["FIX"]["gpu_wall_seconds"] >= 9


def test_b0_with_updates_stays_on_its_card(tmp_path):
    ctx = ready_ctx(tmp_path)
    (ctx.data / "train" / "BUG4").mkdir(parents=True)
    (ctx.data / "train" / "BUG4" / "metrics.jsonl").write_text('{"step":1}\n', encoding="utf-8")
    h = Harness(ctx, two_cards(), {"B0": [(3, 75)]})
    code, _ = h.make(wait_resource=False).dispatch("b0")
    assert code == EXIT_WAIT and {d for _a, d, _n in h.launches} == {"GPU-a"} and len(h.launches) == 2
    assert state.load(ctx)["execution"] == "WAIT_RESOURCE"


def test_failure_on_empty_card_is_a_hold_and_blocks_downstream(tmp_path):
    ctx = ready_ctx(tmp_path)
    devices = Devices([card(0, BUS0, "GPU-a", 81000)])
    h = Harness(ctx, devices, {"FIX": [(3, 75)], "AR": [(3, 0)]})
    with pytest.raises(Hold, match="HOLD_RESOURCE"):
        h.make(wait_resource=False).dispatch("train")


def test_technical_failure_returns_hold_and_keeps_the_other_arm(tmp_path):
    ctx = ready_ctx(tmp_path)
    h = Harness(ctx, two_cards(), {"FIX": [(3, 1)], "AR": [(8, 0)]})
    code, payload = h.make().dispatch("train")
    assert code == EXIT_HOLD and ("train", "AR") in h.completed and payload["failures"][0]["arm"] == "FIX"
    # Re-dispatch only runs the failed arm.
    h.script = {}
    h.launches.clear()
    assert h.make().dispatch("train")[0] == EXIT_OK and [a for a, _d, _n in h.launches] == ["FIX"]


def test_untriggered_serial_never_touches_a_device(tmp_path):
    ctx = ready_ctx(tmp_path, trigger=False)
    devices = two_cards()
    h = Harness(ctx, devices)
    code, payload = h.make().dispatch("infer-serial")
    assert code == EXIT_OK and payload == {"status": "SKIP_UPPER_BOUND", "gpu_requested": False}
    assert devices.probes == 0 and not h.launches and not (ctx.out / "meter" / "ledger.jsonl").exists()


def test_completed_batch_requests_no_device(tmp_path):
    ctx = ready_ctx(tmp_path)
    devices = two_cards()
    h = Harness(ctx, devices)
    h.completed |= {("train", "FIX"), ("train", "AR")}
    assert h.make().dispatch("train")[1]["status"] == "ALREADY_COMPLETE" and devices.probes == 0


def test_gates_and_single_scheduler(tmp_path):
    ctx = synth.make_ctx(tmp_path)
    with pytest.raises(Hold, match="READY_B0"):
        Harness(ctx, two_cards()).make().dispatch("b0")
    write_json(ctx.out / "ready.json", {"status": "READY_B0"})
    with pytest.raises(Hold, match="B0"):
        Harness(ctx, two_cards()).make().dispatch("train")
    with pytest.raises(Hold, match="endpoints"):
        Harness(ctx, two_cards()).make().dispatch("infer-pair")
    with FileLock(ctx.out / "runtime" / "dispatch.lock"):
        with pytest.raises(Hold, match="HOLD_BUSY"):
            Harness(ctx, two_cards()).make().dispatch("b0")


def test_completion_order_does_not_change_the_pairing(tmp_path):
    results = []
    for name, fix, ar in (("x", 3, 9), ("y", 9, 3)):
        ctx = ready_ctx(tmp_path / name)
        h = Harness(ctx, two_cards(), {"FIX": [(fix, 0)], "AR": [(ar, 0)]})
        h.make().dispatch("train")
        results.append(sorted((a, d) for a, d, _ in h.launches))
        dirs = [p.parent for p in (ctx.out / "runtime" / "B1").rglob("ticket.json")]
        assert len(dirs) == len(set(dirs)) == 2
    assert results[0] == results[1]


# -- metering ---------------------------------------------------------------------
def ledger_with(tmp_path, spans):
    clock = Clock()
    ledger = meter.Ledger(tmp_path / "ledger.jsonl", "r", clock=clock)
    events = sorted([(s[2], "REQUEST", i, s) for i, s in enumerate(spans)] + [(s[3], "RELEASE", i, s) for i, s in enumerate(spans) if s[3] is not None])
    for when, kind, i, s in events:
        clock.ns = int(when * 1e9)
        ledger.event(kind, {"stage": "B1", "arm": s[0], "attempt_id": f"a{i}", "session_id": f"s{i}", "device_uuid": s[1]})
    return meter.summarize(read_jsonl(ledger.path)), ledger, clock


@pytest.mark.parametrize("spans,wall,elapsed", [
    ([("FIX", "a", 0, 100), ("AR", "b", 20, 80)], 160, 100),
    ([("FIX", "a", 0, 60), ("AR", "b", 0, 60)], 120, 60),
    ([("FIX", "a", 0, 60), ("AR", "b", 100, 160)], 120, 120),
])
def test_two_time_measures(tmp_path, spans, wall, elapsed):
    summary, _ledger, _clock = ledger_with(tmp_path, spans)
    assert (summary["gpu_wall_seconds"], summary["gpu_elapsed_seconds"]) == (wall, elapsed) and not summary["meter_incomplete"]


def test_heartbeats_missing_tail_and_long_occupancy(tmp_path):
    summary, ledger, clock = ledger_with(tmp_path, [("FIX", "a", 0, None)])
    session = {"stage": "B1", "arm": "FIX", "attempt_id": "a0", "session_id": "s0", "device_uuid": "a"}
    for _ in range(3):
        clock.ns = int(500000 * 1e9)
        ledger.event("HEARTBEAT", session)
    summary = meter.summarize(read_jsonl(ledger.path))
    assert summary["gpu_wall_seconds"] == 500000 and summary["meter_incomplete"]


def test_duplicate_config_keys_and_unknown_fields_are_rejected():
    from gmem.ab_b13 import config

    text = (synth.PACKAGE / "configs" / "ab" / "maskfix_b13.yaml").read_text(encoding="utf-8")
    assert config.parse_config(text) == config.REGISTERED
    for bad in (text + "\nseed: 42\n", text + "\nextra: 1\n", text.replace("seed: 42", "seed: 43")):
        with pytest.raises(Hold):
            config.parse_config(bad)


def test_guard_denies_reads_outside_the_whitelist(tmp_path):
    from gmem.ab_b13 import guard
    from gmem.ab_b13.util import Violation

    ctx = synth.make_ctx(tmp_path)
    secret = ctx.root / "experiment_artifacts" / "old_run" / "votes.json"
    blind = ctx.data / "score" / "gold.jsonl"
    allowed = ctx.data / "infer" / "inputs.jsonl"
    for path in (secret, blind, allowed, ctx.data / "orphans" / "train" / "FIX" / "metrics.jsonl"):
        write_json(path, {})
    guard.install(ctx, "infer", "AR")
    read_json(allowed)
    for path in (secret, blind):
        with pytest.raises(Violation):
            read_json(path)
    guard.disable()
    guard.install(ctx, "train", "FIX")
    read_json(ctx.data / "orphans" / "train" / "FIX" / "metrics.jsonl")
    with pytest.raises(Violation):
        read_json(blind)
    with pytest.raises(Violation):
        read_json(ctx.data / "train" / "AR" / "x.json")
    guard.disable()
