"""Atomic run files. A changed config cannot reuse a finished prediction."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from gmem.state.provenance import ProvenanceError


class ReuseError(RuntimeError):
    pass


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def write_json(path: Path, payload: dict) -> None:
    atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def code_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.joinpath("src").rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


class PredictionLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.rows: list[dict] = []
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.rows.append(json.loads(line))
        self.seen = {(row["uid"], row["arm"], row["config_hash"]) for row in self.rows}

    def append(self, row: dict) -> bool:
        for uid, arm, config_hash in self.seen:
            if uid == row["uid"] and arm == row["arm"] and config_hash != row["config_hash"]:
                raise ReuseError("config or model changed; refusing to reuse this prediction")
        key = (row["uid"], row["arm"], row["config_hash"])
        if key in self.seen:
            return False
        self.rows.append(row)
        self.seen.add(key)
        payload = "".join(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n" for item in self.rows)
        atomic_write(self.path, payload)
        return True

    def read(self) -> list[dict]:
        return list(self.rows)


def build_report(scores_path: Path) -> dict:
    """Recompute from the raw score file. A sidecar summary is not read."""
    scores = []
    for line in Path(scores_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("provenance") == "fixture" or row.get("dry_run") is True:
            raise ProvenanceError("fixture or dry-run rows cannot enter a report")
        scores.append(float(row["score"]))
    mean = sum(scores) / len(scores) if scores else None
    return {"mean": mean, "n": len(scores), "source": str(scores_path)}
