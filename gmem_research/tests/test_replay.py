import json

import pytest
import torch

from gmem.manifests import PredictionLog, ReuseError, build_report
from gmem.models.common import resolve_device


def test_resume_does_not_duplicate(tmp_path):
    path = tmp_path / "predictions.jsonl"
    log = PredictionLog(path)
    assert log.append({"uid": "a", "arm": "AF", "config_hash": "h", "score": 1})
    assert log.append({"uid": "b", "arm": "AF", "config_hash": "h", "score": 0})
    resumed = PredictionLog(path)
    assert resumed.append({"uid": "a", "arm": "AF", "config_hash": "h", "score": 1}) is False
    assert resumed.append({"uid": "c", "arm": "AF", "config_hash": "h", "score": 1}) is True
    assert [row["uid"] for row in resumed.read()] == ["a", "b", "c"]


def test_config_change_refuses_reuse(tmp_path):
    log = PredictionLog(tmp_path / "predictions.jsonl")
    log.append({"uid": "a", "arm": "AF", "config_hash": "h1"})
    with pytest.raises(ReuseError):
        log.append({"uid": "a", "arm": "AF", "config_hash": "h2"})


def test_report_recomputes_from_raw_rows(tmp_path):
    raw = tmp_path / "scores.jsonl"
    raw.write_text('{"score": 1}\n{"score": 0}\n', encoding="utf-8")
    (tmp_path / "summary.json").write_text(json.dumps({"mean": 1}), encoding="utf-8")
    assert build_report(raw)["mean"] == 0.5


def test_cpu_path_runs_when_cuda_is_absent(monkeypatch):
    monkeypatch.setattr("gmem.models.common.cuda_available", lambda: False)
    assert resolve_device(require_gpu=False).type == "cpu"
    value = torch.zeros(2)
    assert value.device.type == "cpu"
