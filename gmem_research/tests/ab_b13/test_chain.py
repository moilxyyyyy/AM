"""Whole GPU chain on CPU: CLI dispatch -> real worker (with its read guard) -> verify -> seal.

Only the device query, the model backend and the launcher are simulated.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import torch

import pipeline
import synth
import test_training as training
from gmem.ab_b13 import __main__ as cli
from gmem.ab_b13 import freeze, infer, scheduler, train, worker
from gmem.ab_b13.util import read_json, read_jsonl, write_json
from test_scheduler import BUS0, BUS1, Devices, card


@pytest.fixture
def chain(tmp_path, monkeypatch):
    ctx = synth.make_ctx(tmp_path)
    training.build_world(ctx)
    write_json(ctx.lock("source"), {"synthetic": True})
    synth.write_eval(ctx)
    write_json(ctx.out / "ready.json", {"status": "READY_B0"})

    import gmem.models.adapters

    monkeypatch.setattr(train, "wrap_lora", synth.fake_wrap_lora)
    monkeypatch.setattr(train, "enable_checkpointing", lambda model: {"enabled": True})
    monkeypatch.setattr(train, "enable_sdpa", lambda model: {"applied": False})
    synth.patch_peft(monkeypatch)
    monkeypatch.setattr(infer, "_choose", lambda row, banned, eos: (0.0, row))
    monkeypatch.setattr(gmem.models.adapters, "Backend", pipeline.Writer)
    monkeypatch.setattr(cli, "load_context", lambda config, data: ctx)
    monkeypatch.setattr(worker, "load_context", lambda config, data: ctx)
    monkeypatch.setattr(freeze, "check_code_lock", lambda c: {})
    monkeypatch.setattr(freeze, "load_tokenizers", lambda c: synth.TOKENIZERS)
    monkeypatch.setattr(freeze, "check_parent", lambda c: {})
    current = {}
    monkeypatch.setattr(torch.cuda, "device_count", lambda: 1)
    monkeypatch.setattr(torch.cuda, "get_device_properties", lambda i: SimpleNamespace(uuid=current["uuid"].removeprefix("GPU-")))
    monkeypatch.setattr(torch.cuda, "mem_get_info", lambda *a: (1 << 36, 1 << 37))
    monkeypatch.setattr(torch.cuda, "max_memory_allocated", lambda *a: 0)

    class InProcess(scheduler.Scheduler):
        def __init__(self, c):
            def launch(ticket, env, stdout, stderr):
                current["uuid"] = env["CUDA_VISIBLE_DEVICES"]
                code = worker.main(["--config", "x", "--data-root", "y", "--ticket", ticket["ticket_path"]])
                return SimpleNamespace(pid=1, returncode=code, poll=lambda: code, terminate=lambda: None)

            super().__init__(c, devices=Devices([card(0, BUS0, "GPU-a"), card(1, BUS1, "GPU-b")]), launcher=launch, sleep=lambda s: None)

    monkeypatch.setattr(scheduler, "Scheduler", InProcess)
    return ctx


def test_dispatch_worker_guard_and_verification_chain(chain, capsys):
    ctx = chain
    base = ["--config", "x", "--data-root", "y"]

    def run(*args):
        code = cli.main(base + list(args))
        out = capsys.readouterr()
        assert code == 0, (args, out.out[-3000:], out.err[-3000:], [read_json(p) for p in (ctx.out / "runtime").rglob("result.json")][-1:])

    run("dispatch", "--batch", "b0")
    run("verify", "--scope", "b0")
    run("dispatch", "--batch", "train")
    run("verify", "--scope", "b1")
    run("dispatch", "--batch", "infer-pair")
    run("structural")
    run("dispatch", "--batch", "infer-serial")
    run("seal")
    run("verify", "--scope", "pred")
    results = [read_json(p) for p in (ctx.out / "runtime").rglob("result.json")]
    assert len(results) == 6 and all(r["status"] == "OK" and not r["read_audit"]["denied"] for r in results)
    assert read_json(ctx.data / "pred" / "seal.json")["requests"] == 171
    assert len(read_jsonl(ctx.data / "train" / "AR" / "exposures.jsonl")) == 2778
    status = read_json(ctx.out / "status.json")
    assert not status["meter_incomplete"] and {"b0", "b1", "structural", "seal", "pred"} <= set(status["completed"])
    for args in (["report"], ["verify", "--scope", "progress"], ["status"], ["deliver"]):
        run(*args)


def test_worker_refuses_foreign_tickets_and_changed_locks(chain, tmp_path):
    ctx = chain
    path = ctx.out / "runtime" / "B0" / "B0" / "x" / "ticket.json"
    ticket = {"batch": "b0", "stage": "B0", "arm": "B0", "model": "illada", "attempt_id": "x", "session_id": "s", "device_uuid": "GPU-a", "wall_before": 0.0,
              "run_dir": str(path.parent), "run_id": "b13-test", "ticket_path": str(path), "lock_sha256": {}}
    for change in ({}, {"run_id": "other"}, {"ticket_path": str(tmp_path / "outside.json")}):
        write_json(path, {**ticket, **change})
        assert worker.main(["--config", "x", "--data-root", "y", "--ticket", str(path)]) == 20
    assert not (ctx.data / "train" / "BUG4").exists()
