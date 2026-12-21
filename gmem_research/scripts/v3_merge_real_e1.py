"""Merge per-model real E1 traces into desensitized canvas and length reports."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def resolve_run_dir(raw: str) -> Path:
    path = Path(raw)
    if path.is_absolute() or str(path).startswith("runs/"):
        return path
    return Path("runs") / raw


def load(run_dir: Path, role: str) -> dict | None:
    path = run_dir / "E1" / f"real_{role}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def model_length_ok(payload: dict | None, role: str) -> bool:
    if payload is None:
        return False
    rows = (payload.get("lengths") or {}).get("rows") or []
    needed = (1024, 2048, 4096, 8192) if role in {"ar", "illada"} else (1024, 2048)
    by_target = {row.get("target"): row for row in rows}
    for target in needed:
        row = by_target.get(target)
        if row is None:
            return False
        if row.get("reason") == "exceeds_model_cap" and role == "dream":
            continue
        if not row.get("ok") or not row.get("backward_ok") or row.get("backward_oom"):
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    run_dir = resolve_run_dir(args.run)
    roles = {role: load(run_dir, role) for role in ("ar", "illada", "dream")}
    missing_primary = [role for role in ("ar", "illada") if roles[role] is None]
    canvas = {
        "real_fit": True,
        "technical_only": False,
        "missing_roles": [role for role, payload in roles.items() if payload is None],
        "models": {},
    }
    lengths = {
        "real_fit": True,
        "technical_only": False,
        "filled_with_eos_or_pad": False,
        "missing_roles": [role for role, payload in roles.items() if payload is None],
        "models": {},
    }
    for role, payload in roles.items():
        if payload is None:
            continue
        canvas_model = dict(payload["canvas"])
        length_model = dict(payload["lengths"])
        canvas_model["canvas_trace_sha256"] = payload.get("canvas_trace_sha256")
        length_model["length_trace_sha256"] = payload.get("length_trace_sha256")
        canvas["models"][role] = canvas_model
        lengths["models"][role] = length_model
    canvas["ok"] = (not missing_primary) and all((roles[role]["canvas"] or {}).get("ok") for role in ("ar", "illada"))
    lengths["ok"] = (not missing_primary) and all(model_length_ok(roles[role], role) for role in ("ar", "illada"))
    lengths["fail_count"] = sum(int((roles[role] or {}).get("lengths", {}).get("fail_count") or 0) for role in ("ar", "illada") if roles[role])
    lengths["oom_count"] = sum(int((roles[role] or {}).get("lengths", {}).get("oom_count") or 0) for role in ("ar", "illada") if roles[role])
    # Dream is a 2K reference and does not decide the primary gate.
    if roles["dream"] is not None:
        canvas["dream_ok"] = roles["dream"]["canvas"].get("ok")
        lengths["dream_ok"] = model_length_ok(roles["dream"], "dream")
    (run_dir / "E1").mkdir(parents=True, exist_ok=True)
    (run_dir / "E1" / "canvas.json").write_text(json.dumps(canvas, indent=2), encoding="utf-8")
    (run_dir / "E1" / "lengths.json").write_text(json.dumps(lengths, indent=2), encoding="utf-8")
    print(json.dumps({"canvas_ok": canvas["ok"], "lengths_ok": lengths["ok"], "missing_primary": missing_primary, "dream_present": roles["dream"] is not None}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
