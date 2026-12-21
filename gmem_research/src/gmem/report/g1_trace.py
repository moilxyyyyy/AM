"""Recompute G1 canvas and length gates from public summaries and private traces."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

PRIMARY = ("ar", "illada")
LENGTH_TARGETS = (1024, 2048, 4096, 8192)
DREAM_TARGETS = (1024, 2048)
SLOT_COUNTS = (1, 2, 3, 6)
WIDTH = 96


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _row_for_target(rows: list[dict], target: int) -> dict | None:
    for row in rows or []:
        if row.get("target") == target:
            return row
    return None


def check_length_model(payload: dict | None, role: str, cap: int) -> list[str]:
    reasons = []
    if payload is None:
        return [f"lengths_{role}_missing"]
    rows = payload.get("rows") or []
    targets = LENGTH_TARGETS if role in PRIMARY else DREAM_TARGETS
    for target in targets:
        row = _row_for_target(rows, target)
        label = f"lengths_{role}_{target}"
        if row is None:
            reasons.append(f"{label}_missing")
            continue
        if row.get("reason") == "exceeds_model_cap" and role not in PRIMARY:
            continue
        token_count = row.get("token_count")
        if not isinstance(token_count, int) or token_count > cap:
            reasons.append(f"{label}_length")
        if row.get("filled_with_eos_or_pad"):
            reasons.append(f"{label}_filled")
        if row.get("oom") or row.get("finite") is not True:
            reasons.append(f"{label}_forward")
        if row.get("backward_ok") is not True or row.get("backward_oom") or not row.get("backwards"):
            reasons.append(f"{label}_backward")
        if role in PRIMARY and target == 8192:
            if row.get("loss_finite") is False:
                reasons.append(f"{label}_loss")
            grads = row.get("grads") or {}
            if grads and (grads.get("finite") is not True or grads.get("nonzero") is not True):
                reasons.append(f"{label}_grad")
            if not row.get("input_sha256"):
                reasons.append(f"{label}_sha")
    return reasons


def check_lengths(lengths: dict | None) -> list[str]:
    if lengths is None:
        return ["lengths"]
    reasons = []
    if lengths.get("technical_only"):
        reasons.append("lengths_technical_only")
    if not lengths.get("real_fit"):
        reasons.append("lengths_not_real_fit")
    models = lengths.get("models") or {}
    for role in PRIMARY:
        reasons.extend(check_length_model(models.get(role), role, 8192))
    if "dream" in models:
        reasons.extend(check_length_model(models.get("dream"), "dream", 2048))
    return reasons


def _slot_positions(slots: list[list[int]]) -> list[int]:
    return [pos for slot in slots for pos in slot]


def verify_canvas_group(group: dict, mask_id: int = 5) -> list[str]:
    reasons = []
    result = group.get("result") or group
    raw_rows = result.get("raw") or []
    public_rows = result.get("rows") or []
    seen_slots = set()
    for raw in raw_rows:
        n_slots = raw.get("n_slots")
        seen_slots.add(n_slots)
        ids = raw.get("input_ids") or []
        slots = raw.get("slots") or []
        if n_slots not in SLOT_COUNTS:
            reasons.append("canvas_slot_count")
            continue
        if len(slots) != n_slots:
            reasons.append("canvas_slot_count")
        if any(len(slot) != WIDTH for slot in slots):
            reasons.append("canvas_width")
        positions = _slot_positions(slots)
        if len(positions) != len(set(positions)):
            reasons.append("canvas_overlap")
        if any(ids[pos] != mask_id for pos in positions):
            reasons.append("canvas_init_mask")
        joint = raw.get("joint") or {}
        serial = raw.get("serial") or {}
        joint_ids = joint.get("ids") or []
        serial_ids = serial.get("ids") or []
        if joint_ids and any(joint_ids[i] != ids[i] for i in range(len(ids)) if ids[i] != mask_id):
            reasons.append("canvas_fixed_token")
        if serial_ids and any(serial_ids[i] != ids[i] for i in range(len(ids)) if ids[i] != mask_id):
            reasons.append("canvas_fixed_token")
        if any(joint_ids[pos] == mask_id for pos in positions) or any(serial_ids[pos] == mask_id for pos in positions):
            reasons.append("canvas_leftover_mask")
        if serial.get("serial_future_mask_ok") is False:
            reasons.append("canvas_serial_future")
        if n_slots == 1 and joint_ids and serial_ids and joint_ids != serial_ids:
            reasons.append("canvas_n1_mismatch")
        right = raw.get("right_context") or {}
        if n_slots == 1:
            if right and right.get("ok") is False and right.get("reason") not in {None, "need_two_slots_for_right_visible_token"}:
                reasons.append("canvas_right_context")
        else:
            if not right.get("ok"):
                reasons.append("canvas_right_context")
            if right.get("changed_mask_eos_pad"):
                reasons.append("canvas_right_special")
            if right.get("same_length") is False or right.get("same_mask_count") is False:
                reasons.append("canvas_right_shape")
            delta = right.get("right_context_max_abs")
            if not isinstance(delta, (int, float)) or delta <= 1e-5:
                reasons.append("canvas_right_insensitive")
    if set(SLOT_COUNTS) - seen_slots and raw_rows:
        # Overflow groups may stop before producing every slot canvas.
        overflow = any((row.get("reason") == "overflow") for row in public_rows)
        if not overflow:
            reasons.append("canvas_slot_coverage")
    return reasons


def verify_canvas_trace(trace: dict | None, public_canvas: dict | None) -> list[str]:
    reasons = []
    if trace is None:
        return ["canvas_trace"]
    groups = trace.get("canvas") or []
    hashes = []
    overflow = 0
    for group in groups:
        key = group.get("group_key") or group.get("uid")
        hashes.append(key)
        result = group.get("result") or {}
        if any((row.get("reason") == "overflow") for row in (result.get("rows") or [])):
            overflow += 1
        reasons.extend(verify_canvas_group(group))
    if len(hashes) != len(set(hashes)):
        reasons.append("canvas_group_uniqueness")
    if public_canvas:
        illada = ((public_canvas.get("models") or {}).get("illada") or {})
        if illada.get("n_groups") not in {None, len(groups)}:
            reasons.append("canvas_group_count")
        if overflow or illada.get("ok") is False:
            reasons.append("canvas_overflow")
    elif overflow:
        reasons.append("canvas_overflow")
    return reasons


def verify_trace_hashes(run_dir: Path, private: Path, public: dict | None, kind: str, role: str) -> list[str]:
    reasons = []
    path = private / "e1" / f"{kind}_trace_{role}.json"
    if not path.is_file():
        return [f"{kind}_trace_{role}"]
    actual = sha256_file(path)
    expected = None
    if public:
        models = public.get("models") or {}
        expected = (models.get(role) or {}).get(f"{kind}_trace_sha256") or public.get(f"{kind}_trace_sha256")
        if expected is None:
            real = load_json(run_dir / "E1" / f"real_{role}.json") or {}
            expected = real.get(f"{kind}_trace_sha256")
    if not expected:
        reasons.append(f"{kind}_trace_sha_missing_{role}")
    elif expected != actual:
        reasons.append(f"{kind}_trace_hash_{role}")
    return reasons
