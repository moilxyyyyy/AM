import json
from pathlib import Path

from gmem.cli_v3 import dispatch
from gmem.types import ExitCode


class Args:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def test_smoke_refuses_when_g0_is_not_pass(tmp_path):
    run_dir = tmp_path / "v3_pilot42_reaudit"
    (run_dir / "decisions").mkdir(parents=True)
    (run_dir / "decisions" / "G0.json").write_text(json.dumps({"status": "HOLD"}), encoding="utf-8")
    code = dispatch(Args(cmd="smoke", models="ar,illada"), {"paths": {}}, run_dir)
    assert code == ExitCode.MISSING
    smoke = json.loads((run_dir / "E1" / "smoke.json").read_text(encoding="utf-8"))
    assert smoke["status"] == "HOLD"
    assert "G0" in smoke["reason"]


def test_train_refuses_before_gates(tmp_path):
    run_dir = tmp_path / "v3_pilot42_reaudit"
    code = dispatch(Args(cmd="train"), {"paths": {}}, run_dir)
    assert code == ExitCode.PROTOCOL
    stage = json.loads((run_dir / "E2F" / "stage.json").read_text(encoding="utf-8"))
    assert stage["status"] == "BLOCKED"
