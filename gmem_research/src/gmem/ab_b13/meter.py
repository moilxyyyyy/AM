"""GPU occupancy accounting. Statistics only: never gates anything (§10.1.3)."""

from __future__ import annotations

import time
from pathlib import Path

from gmem.ab_b13.util import append_jsonl, now, read_jsonl, write_json

PHYSICAL_STAGES = ("B0", "B1", "B2", "PROBE")


def boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return "UNKNOWN"


class Ledger:
    """Append-only ledger written only by the scheduler."""

    def __init__(self, path, run_id: str, clock=time.monotonic_ns):
        self.path = Path(path)
        self.run_id = run_id
        self.clock = clock
        self.seq = len(read_jsonl(self.path))
        self.start = {}

    def event(self, event: str, session: dict, external_load="UNKNOWN", free_mib=None) -> None:
        sid = session["session_id"]
        now_ns = self.clock()
        if event == "REQUEST":
            self.start[sid] = now_ns
        self.seq += 1
        append_jsonl(self.path, {
            "seq": self.seq, "run_id": self.run_id, "stage": session["stage"], "arm": session["arm"],
            "attempt_id": session["attempt_id"], "session_id": sid, "device_uuid": session["device_uuid"],
            "event": event, "utc": now(), "boot_id": boot_id(), "monotonic_ns": now_ns,
            "interval_seconds": (now_ns - self.start.get(sid, now_ns)) / 1e9,
            "external_load": external_load, "free_mib": free_mib,
        })


def sessions(events: list[dict]) -> list[dict]:
    """Latest trusted cumulative interval per session; duplicate heartbeats add nothing."""
    out: dict = {}
    for e in events:
        s = out.setdefault(e["session_id"], {k: e[k] for k in ("session_id", "stage", "arm", "attempt_id", "device_uuid", "boot_id")})
        if e["event"] == "REQUEST":
            s["start_ns"] = e["monotonic_ns"]
        s.setdefault("start_ns", e["monotonic_ns"] - int(e["interval_seconds"] * 1e9))
        s["end_ns"] = max(s.get("end_ns", s["start_ns"]), e["monotonic_ns"])
        s["released"] = s.get("released", False) or e["event"] == "RELEASE"
    return list(out.values())


def union_seconds(intervals: list[tuple]) -> float:
    total, end = 0, None
    for start, stop in sorted(intervals):
        if end is None or start > end:
            total += stop - start
            end = stop
        elif stop > end:
            total += stop - end
            end = stop
    return total / 1e9


def two_numbers(part: list[dict]) -> dict:
    """wall: union per (boot, device), summed. elapsed: union across devices per boot."""
    per_device: dict = {}
    per_boot: dict = {}
    for s in part:
        span = (s["start_ns"], s["end_ns"])
        per_device.setdefault((s["boot_id"], s["device_uuid"]), []).append(span)
        per_boot.setdefault(s["boot_id"], []).append(span)
    return {
        "gpu_wall_seconds": round(sum(union_seconds(v) for v in per_device.values()), 3),
        "gpu_elapsed_seconds": round(sum(union_seconds(v) for v in per_boot.values()), 3),
    }


def summarize(events: list[dict], open_sessions_ok: bool = False) -> dict:
    all_sessions = sessions(events)
    out = two_numbers(all_sessions)
    for key, name in (("stage", "by_stage"), ("arm", "by_arm"), ("device_uuid", "by_device")):
        groups = sorted({s[key] for s in all_sessions})
        out[name] = {g: two_numbers([s for s in all_sessions if s[key] == g]) for g in groups}
    out["meter_incomplete"] = any(not s["released"] for s in all_sessions) and not open_sessions_ok
    out["sessions"] = len(all_sessions)
    return out


def write_summary(ctx) -> dict:
    summary = summarize(read_jsonl(ctx.out / "meter" / "ledger.jsonl"))
    write_json(ctx.out / "meter" / "summary.json", summary)
    return summary
