"""E1 technical probe entry. Formal G1 stays closed until real GPU checks finish."""

from __future__ import annotations

import json
from pathlib import Path

from gmem.manifests import write_json
from gmem.types import ExitCode


def run_probe(config: dict, run_dir: Path, models: str, resume: bool) -> int:
    requested = [item.strip() for item in models.split(",") if item.strip()]
    illada = Path(config["paths"]["illada"])
    illada_ready = (illada / "config.json").is_file()
    summary = {
        "protocol": "gmem-3.0",
        "requested": requested,
        "resume": resume,
        "illada_status": "READY" if illada_ready else "BLOCKED",
        "primary_status": "PENDING",
        "smoke_status": "PENDING",
        "reason_code": "probe_not_finished",
        "note": "CPU schedule tests are not a GPU admission result",
    }
    write_json(run_dir / "E1" / "summary.json", summary)
    print(json.dumps(summary, indent=2))
    if not illada_ready and "illada" in requested:
        return ExitCode.MISSING
    return ExitCode.OK
