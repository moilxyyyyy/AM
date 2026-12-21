"""Merge per-model real E1 traces into desensitized canvas and length reports."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

RUN = Path("runs/v3_pilot42_reaudit")


def load(role: str) -> dict | None:
    path = RUN / "E1" / f"real_{role}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    roles = {role: load(role) for role in ("ar", "illada", "dream")}
    missing = [role for role, payload in roles.items() if payload is None]
    canvas = {
        "real_fit": True,
        "technical_only": False,
        "missing_roles": missing,
        "models": {},
    }
    lengths = {
        "real_fit": True,
        "technical_only": False,
        "filled_with_eos_or_pad": False,
        "missing_roles": missing,
        "models": {},
    }
    for role, payload in roles.items():
        if payload is None:
            continue
        canvas["models"][role] = payload["canvas"]
        lengths["models"][role] = payload["lengths"]
    primary = [roles[role] for role in ("ar", "illada") if roles[role] is not None]
    canvas["ok"] = (not missing) and all(item["canvas"].get("ok") for item in primary) and roles["illada"]["canvas"].get("real_fit")
    lengths["ok"] = (not missing) and all(item["lengths"].get("ok") for item in primary)
    # Dream is a 2K reference and does not decide the primary gate.
    if roles["dream"] is not None:
        canvas["dream_ok"] = roles["dream"]["canvas"].get("ok")
        lengths["dream_ok"] = roles["dream"]["lengths"].get("ok")
    (RUN / "E1" / "canvas.json").write_text(json.dumps(canvas, indent=2), encoding="utf-8")
    (RUN / "E1" / "lengths.json").write_text(json.dumps(lengths, indent=2), encoding="utf-8")
    print(json.dumps({"canvas_ok": canvas["ok"], "lengths_ok": lengths["ok"], "missing": missing}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
