"""Config contract, archive byte checks, lock ordering and artifact read isolation."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from gmem.ab import archive, isolation, stages
from gmem.ab.config import ConfigError, parse_config
from gmem.ab.panel import DataHold
from gmem.ab.provenance import git_blob_id, sha256_bytes

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / "configs" / "ab" / "maskfix_v12.yaml").read_text(encoding="utf-8")


def mutate(edit) -> str:
    data = yaml.safe_load(TEXT)
    edit(data)
    return yaml.safe_dump(data, sort_keys=False)


def test_registered_config_parses():
    assert parse_config(TEXT)["source_hashes"].keys() == {"dev_t2_input", "dev_t2_reference", "split_lock", "privileged_predictions"}


def swap(d):
    h = d["source_hashes"]
    h["dev_t2_input"], h["split_lock"] = h["split_lock"], h["dev_t2_input"]


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d["source_hashes"].pop("split_lock"),
        lambda d: d["source_hashes"].__setitem__("extra", "0" * 64),
        swap,
        lambda d: d["source_hashes"].__setitem__("split_lock", d["source_hashes"]["split_lock"].upper()),
        lambda d: d["source_hashes"].__setitem__("split_lock", "abc"),
        lambda d: d.__setitem__("seed", True),
        lambda d: d["training"].__setitem__("epochs", 3.0),
        lambda d: d["noise"].__setitem__("serial_p", "0.25"),
        lambda d: d.__setitem__("unknown", 1),
        lambda d: d.__setitem__("formal", True),
        lambda d: d["canvas"].__setitem__("fill", 128),
        lambda d: d["decode"].__setitem__("steps", 128),
        lambda d: d["budget"].__setitem__("gpu_wall_seconds", 28800),
        lambda d: d["review"].__setitem__("allow_model_api", True),
    ],
)
def test_config_rejects_drift(edit):
    with pytest.raises(ConfigError):
        parse_config(mutate(edit))


def test_duplicate_key_is_rejected():
    line = next(l for l in TEXT.splitlines() if l.strip().startswith("split_lock:"))
    with pytest.raises(ConfigError, match="duplicate"):
        parse_config(TEXT.replace(line, line + "\n" + line))


def test_raw_byte_digests_see_line_endings():
    data = b'{"a":1}\n{"a":2}\n'
    for other in (data.replace(b"\n", b"\r\n"), data + b"\n", data[:-1]):
        assert sha256_bytes(other) != sha256_bytes(data) and git_blob_id(other) != git_blob_id(data)


def _git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], text=True).strip()


def make_archive(tmp_path, monkeypatch, order=("ar", "illada"), merged_suffix=b"", drop_original=False):
    plan = {"drop": [], "n": 1}

    def row(arm, method):
        return {"uid": "u1", "group_key": "g1", "schema": "value_label_time_scope", "method": method, "arm": arm, "plan": plan, "privileged": True, "skip": False, "valid": True, "parsed": [["v", "l", None]]}

    ar = (json.dumps(row("ar_v3", "OA")) + "\n").encode()
    ill = (json.dumps(row("illada_v3", "ODJ")) + "\n" + json.dumps(row("illada_v3", "ODS")) + "\n").encode()
    dingo = ill
    parts = {"ar": ar, "illada": ill}
    merged = b"".join(parts[k] for k in order) + merged_suffix
    repo = tmp_path / "repo"
    base = repo / "private_reviews" / "run"
    (base / "evaluation").mkdir(parents=True)
    (base / "dingo_hfill_v1").mkdir()
    (base / "evaluation" / "privileged_predictions.jsonl").write_bytes(merged)
    (base / "evaluation" / "privileged_ar.jsonl").write_bytes(ar)
    (base / "evaluation" / "privileged_illada.jsonl").write_bytes(ill)
    (base / "dingo_hfill_v1" / "predictions_illada_v3.jsonl").write_bytes(dingo)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    commit = _git(repo, "rev-parse", "HEAD")
    _git(repo, "mv", "private_reviews", "experiment_artifacts")
    if drop_original:
        _git(repo, "rm", "-qf", "experiment_artifacts/run/evaluation/privileged_predictions.jsonl")
    monkeypatch.setattr(archive, "PRIVILEGED", {"bytes": len(merged), "lines": merged.count(b"\n"), "blob": git_blob_id(merged)})
    monkeypatch.setattr(archive, "SHARDS", {"privileged_ar.jsonl": (len(ar), 1), "privileged_illada.jsonl": (len(ill), 2)})
    monkeypatch.setattr(archive, "METHODS", {"ARCH-AR": ("privileged", "ar_v3", "OA", 1, 1, 1), "OLD-J": ("privileged", "illada_v3", "ODJ", 1, 1, 1), "DFA-S": ("dingo", "illada_v3", "ODS", 1, 1, 1)})
    cfg = {"base_commit": commit, "historic_run": "run", "source_hashes": {"privileged_predictions": sha256_bytes(merged)}}
    ctx = SimpleNamespace(root=repo, raw=repo / "experiment_artifacts" / "run", cfg=cfg)
    sources = [{"uid": "u1", "group_key": "g1", "old_items": []}]
    gold = {"u1": {"items": [["g", "l", None]]}}
    return ctx, sources, gold


def test_archive_reconciliation_on_synthetic_tree(tmp_path, monkeypatch):
    report, requests = archive.audit_archive(*make_archive(tmp_path, monkeypatch), ["u1"])
    assert report["status"] == "ARCHIVE_OK" and len(requests) == 3


@pytest.mark.parametrize("kwargs", [{"order": ("illada", "ar")}, {"merged_suffix": b"\n"}])
def test_archive_rejects_reordered_shards_and_extra_lf(tmp_path, monkeypatch, kwargs):
    with pytest.raises(DataHold):
        archive.audit_archive(*make_archive(tmp_path, monkeypatch, **kwargs), ["u1"])


def test_missing_original_is_a_hold_and_not_rebuilt_from_shards(tmp_path, monkeypatch):
    ctx, sources, gold = make_archive(tmp_path, monkeypatch, drop_original=True)
    with pytest.raises(DataHold, match="missing"):
        archive.audit_archive(ctx, sources, gold, ["u1"])


def test_missing_shard_may_be_read_from_the_fixed_commit(tmp_path, monkeypatch):
    ctx, sources, gold = make_archive(tmp_path, monkeypatch)
    (ctx.raw / "evaluation" / "privileged_ar.jsonl").unlink()
    report, _ = archive.audit_archive(ctx, sources, gold, ["u1"])
    assert report["shards"]["privileged_ar.jsonl"]["origin"] == "git show"


def test_predictions_stay_closed_before_the_panel_lock(tmp_path):
    ctx = SimpleNamespace(out=tmp_path / "out", data=tmp_path / "data")
    with pytest.raises(DataHold, match="panel is not locked"):
        stages.cmd_archive(ctx)


def test_artifact_reads_are_whitelisted(tmp_path):
    art = tmp_path / "experiment_artifacts"
    ticket = art / "old_review" / "receipt.json"
    mine = art / "ab_maskfix_12" / "x.json"
    optional = art / "ab_maskfix_12" / "optional" / "a.json"
    for path in (ticket, mine, optional):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}")
    try:
        isolation.install(art, art / "ab_maskfix_12")
        assert mine.read_text() == "{}"
        for blocked in (ticket, optional):
            with pytest.raises(isolation.IsolationError):
                blocked.read_text()
        for listing in (os.listdir, lambda p: list(os.scandir(p))):
            with pytest.raises(isolation.IsolationError):
                listing(art)
        assert list(art.glob("*")) == []
        isolation.allow(ticket)
        assert ticket.read_text() == "{}"
    finally:
        isolation.disable()


def test_old_selection_entrypoints_are_not_imported():
    sources = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "src" / "gmem" / "ab").glob("*.py"))
    for name in ("load_v2_ledger", "group_review_status", "build_manifest", "population_flags", "_select_steps"):
        assert name not in sources
