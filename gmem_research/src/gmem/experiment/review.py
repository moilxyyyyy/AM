"""G0 evidence S review.

v2: Gemini primary, Grok 20% double review, ChatGPT adjudication.
v3: Grok primary, Gemini 20% double review, ChatGPT adjudication.

Raw queues, packets, and submissions stay in the project experiment_artifacts root.
This workflow is AI model review, not human review or a human signature.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import zipfile
from pathlib import Path

from gmem.experiment.private_root import PrivateRootError, require_private_root
from gmem.manifests import atomic_write, write_json
from gmem.state.schema_v3 import plan_and_new
from gmem.state.wire import dumps, dumps_sorted

REVIEW_PROTOCOL_V2 = "gmem-ai-gemini-grok-chatgpt-v2"
REVIEW_MODE_V2 = "ai_gemini_grok_cursor_chatgpt_ensemble"
REVIEW_PROTOCOL_V3 = "gmem-ai-grok-gemini-chatgpt-v3"
REVIEW_MODE_V3 = "ai_grok_cursor_gemini_chatgpt_ensemble"
REVIEW_PROTOCOL = REVIEW_PROTOCOL_V2
REVIEW_MODE = REVIEW_MODE_V2
OLD_REVIEW_PROTOCOL = "gmem-ai-web-ensemble-v1"
SUPPORTED_REVIEW_PROTOCOLS = {REVIEW_PROTOCOL_V2, REVIEW_PROTOCOL_V3}
V2_LOCKED_BATCHES = frozenset({"inner-dev-H", "inner-dev-D"})
V3_BATCHES = frozenset({"inner-dev-N", "fit-pilot-60-D", "fit-pilot-60-N", "fit-pilot-60-H"})
GROK_MODEL_VERSION = "Grok 4.7"
GROK_EXECUTION = {
    "platform": "Cursor",
    "interface": "Ask",
    "model_expected": "Grok 4.7",
    "context_window": "500K Long Context",
    "submission_mode": "manual_attachment",
}
VIEWS = ("D", "N", "H")
DECISIONS = {"YES", "NO", "UNCLEAR", "CONFLICT"}
REASONS = {
    "YES": {"direct", "contextual", "history_recovery", "no_change"},
    "NO": {"missing_ref", "missing_change", "missing_scope", "missing_time", "other"},
    "UNCLEAR": {
        "ambiguous",
        "insufficient_context",
        "uncertain_scope",
        "uncertain_time",
        "uncertain_reference",
        "reannotation",
    },
    "CONFLICT": {"explicit_contradiction", "annotation_conflict"},
}
SCOPES = {"personal", "project", "unknown"}
DEPENDENCIES = {"linked", "independent_same_subject", "unrelated", "unknown"}
REVIEWERS_V2 = {
    "gemini_web": {"role": "primary", "round": 1, "prompt": "gemini_primary.md", "queue": "gemini_queue.jsonl"},
    "grok_cursor_ask": {"role": "secondary", "round": 1, "prompt": "grok_secondary.md", "queue": "grok_queue.jsonl"},
    "chatgpt_web": {"role": "adjudicator", "round": 2, "prompt": "chatgpt_adjudication.md", "queue": "queue.jsonl"},
}
REVIEWERS_V3 = {
    "grok_cursor_ask": {"role": "primary", "round": 1, "prompt": "grok_primary.md", "queue": "grok_queue.jsonl"},
    "gemini_web": {"role": "secondary", "round": 1, "prompt": "gemini_secondary.md", "queue": "gemini_queue.jsonl"},
    "chatgpt_web": {"role": "adjudicator", "round": 2, "prompt": "chatgpt_adjudication.md", "queue": "queue.jsonl"},
}
REVIEWERS = REVIEWERS_V2
PROMPT_FILES_V2 = {
    "gemini_web": "gemini_primary.md",
    "grok_cursor_ask": "grok_secondary.md",
    "chatgpt_web": "chatgpt_adjudication.md",
}
PROMPT_FILES_V3 = {
    "gemini_web": "gemini_secondary.md",
    "grok_cursor_ask": "grok_primary.md",
    "chatgpt_web": "chatgpt_adjudication.md",
}
PROMPT_FILES = PROMPT_FILES_V2


def is_supported_protocol(value) -> bool:
    return value in SUPPORTED_REVIEW_PROTOCOLS


def protocol_for_batch(batch_id: str) -> str:
    if batch_id in V3_BATCHES:
        return REVIEW_PROTOCOL_V3
    return REVIEW_PROTOCOL_V2


def protocol_bundle(protocol: str) -> dict:
    if protocol == REVIEW_PROTOCOL_V2:
        return {
            "protocol": REVIEW_PROTOCOL_V2,
            "mode": REVIEW_MODE_V2,
            "reviewers": REVIEWERS_V2,
            "prompt_files": PROMPT_FILES_V2,
            "primary": "gemini_web",
            "secondary": "grok_cursor_ask",
            "kappa_name": "Gemini-Grok model-to-model agreement kappa",
        }
    if protocol == REVIEW_PROTOCOL_V3:
        return {
            "protocol": REVIEW_PROTOCOL_V3,
            "mode": REVIEW_MODE_V3,
            "reviewers": REVIEWERS_V3,
            "prompt_files": PROMPT_FILES_V3,
            "primary": "grok_cursor_ask",
            "secondary": "gemini_web",
            "kappa_name": "Grok-Gemini model-to-model agreement kappa",
        }
    raise ValueError("old or unknown review protocol cannot be imported")


def bundle_for_manifest(manifest: dict) -> dict:
    return protocol_bundle(manifest.get("review_protocol"))


def submission_filename(reviewer: str) -> str:
    return {
        "gemini_web": "gemini.jsonl",
        "grok_cursor_ask": "grok.jsonl",
        "chatgpt_web": "chatgpt.jsonl",
    }[reviewer]


def round1_expected_keys(manifest: dict, reviewer: str, ordered: list[str], double_keys: list[str]) -> set[str]:
    bundle = bundle_for_manifest(manifest)
    if reviewer == bundle["primary"]:
        return set(ordered)
    if reviewer == bundle["secondary"]:
        return set(double_keys)
    raise ValueError(f"{reviewer} is not a round-1 reviewer for this protocol")
CANDIDATE_KEYS = ("decision", "reason", "support_paths", "scope", "dependency")
PACKET_FORBIDDEN = {
    "reviewer",
    "reviewer_role",
    "model_version",
    "submitted_at",
    "prompt_sha256",
    "queue_sha256",
    "packet_sha256",
    "adjudication_note",
    "round",
}
_REF_LINE = re.compile(r"^(O|D|H|N):(\d{6})(?: (.*))?$")
_ACTION = re.compile(r"^(KEEP|REMOVE|ADD):(\d+)$")


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(Path(path).read_bytes())


def group_order(group_key: str, prefix: str) -> str:
    return sha_text(prefix + group_key)


def row_key(uid: str, view_hash: str, kind: str, action_id: str, round_id: int) -> str:
    return sha_text(dumps([uid, view_hash, kind, action_id, round_id]))


def view_batch_id(logical_batch_id: str, view: str) -> str:
    return f"{logical_batch_id}-{view}"


def actions_for(source: dict, gold_items: list, view_kind: str) -> list[dict]:
    old = source["old_items"] if source["task"] == "T2" else []
    plan, new = plan_and_new(old, gold_items, "value_label_time_scope")
    actions = []
    dropped = set(plan["drop"])
    for index, item in enumerate(old):
        if index in dropped:
            actions.append({"action_id": f"REMOVE:{index}", "item": item, "old_index": index})
        else:
            actions.append({"action_id": f"KEEP:{index}", "item": item, "old_index": index})
    for index, item in enumerate(new):
        actions.append({"action_id": f"ADD:{index}", "item": item, "old_index": None})
    if not old and not gold_items:
        actions.append({"action_id": "NO_CHANGE", "item": None, "old_index": None})
    for action in actions:
        action["view"] = view_kind
    return actions


def _visible_blocks(view: dict) -> str:
    parts = []
    for index, item in enumerate(view.get("O") or []):
        parts.append(f"O:{index:06d} {dumps(item)}")
    for section in ("H", "N", "D"):
        for turn in view.get(section) or []:
            parts.append(f"{turn['ref']} {turn['role']}: {turn['text']}")
    return "\n".join(parts) if parts else "(empty view)"


def parse_visible_text(text: str) -> dict[str, dict]:
    blocks: dict[str, dict] = {}
    current = None
    for line in (text or "").splitlines():
        match = _REF_LINE.match(line)
        if match:
            kind, index, rest = match.group(1), match.group(2), match.group(3) or ""
            ref = f"{kind}:{index}"
            if kind == "O":
                blocks[ref] = {"kind": "O", "role": None, "text": rest}
                current = None
            else:
                if ": " in rest:
                    role, body = rest.split(": ", 1)
                else:
                    role, body = "", rest
                blocks[ref] = {"kind": kind, "role": role, "text": body}
                current = ref
        elif current is not None:
            blocks[current]["text"] += "\n" + line
    return blocks


def double_subset(group_keys: list[str]) -> list[str]:
    ordered = sorted(set(group_keys), key=lambda key: group_order(key, "double|"))
    take = math.ceil(0.2 * len(ordered)) if ordered else 0
    return ordered[:take]


def prompt_dir(config: dict | None = None) -> Path:
    if config and (config.get("paths") or {}).get("package_root"):
        return Path(config["paths"]["package_root"]) / "review_prompts"
    return Path(__file__).resolve().parents[3] / "review_prompts"


def prompt_hashes(config: dict | None = None, protocol: str | None = None) -> dict[str, str]:
    root = prompt_dir(config)
    hashes = {}
    files = protocol_bundle(protocol or REVIEW_PROTOCOL)["prompt_files"]
    for reviewer, name in files.items():
        path = root / name
        if not path.is_file():
            raise FileNotFoundError(f"review prompt missing: {path}")
        hashes[reviewer] = sha_file(path)
    return hashes


def _roots(config: dict, run_name: str) -> Path:
    return require_private_root(config, run_name, create=True)


def _reviewer_row(row: dict, key: str) -> dict:
    return {
        "row_key": key,
        "task": row["task"],
        "view": row["view"],
        "action_id": row["action_id"],
        "item": row["item"],
        "visible_text": row["visible_text"],
        "visible_hash": row["visible_hash"],
        "round": 1,
    }


def _write_jsonl(path: Path, rows: list[dict]) -> str:
    text = "".join(dumps(row) + "\n" for row in rows)
    atomic_write(path, text)
    return sha_text(text)


def _write_zip(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)
    temporary.replace(path)


def _zip_names(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as archive:
        return sorted(archive.namelist())


def export_view_batch(
    config: dict,
    run_name: str,
    run_dir: Path,
    logical_batch_id: str,
    view: str,
    rows: list[dict],
    split: str,
    logical_groups: list[str],
    double_groups: list[str] | None = None,
) -> dict:
    if view not in VIEWS:
        raise ValueError(f"unsupported review view: {view}")
    if any(row.get("view") != view for row in rows):
        raise ValueError("view batch contains mixed views")
    private = _roots(config, run_name)
    batch_id = view_batch_id(logical_batch_id, view)
    protocol = protocol_for_batch(batch_id)
    bundle = protocol_bundle(protocol)
    receipt_path = Path(run_dir) / "review_receipts" / f"{batch_id}.json"
    if batch_id in V2_LOCKED_BATCHES and receipt_path.is_file():
        existing = json.loads(receipt_path.read_text(encoding="utf-8"))
        if existing.get("status") == "IMPORTED":
            raise ValueError(f"imported v2 batch cannot be re-exported: {batch_id}")
    outbox = private / "outbox" / batch_id
    inbox = private / "inbox" / batch_id
    outbox.mkdir(parents=True, exist_ok=True)
    inbox.mkdir(parents=True, exist_ok=True)
    locked = list(double_groups) if double_groups is not None else double_subset(logical_groups)
    expected_lock = double_subset(logical_groups)
    if locked != expected_lock:
        raise ValueError("double_review_groups must match the logical-batch lock")
    hashes = prompt_hashes(config, protocol)
    queue_rows = []
    ordered = []
    row_groups = {}
    row_index = {}
    for row in rows:
        key = row_key(row["uid"], row["visible_hash"], "evidence", row["action_id"], 1)
        payload = _reviewer_row(row, key)
        queue_rows.append(payload)
        ordered.append(key)
        row_groups[key] = row["group_key"]
        row_index[key] = {
            "uid": row["uid"],
            "group_key": row["group_key"],
            "view": view,
            "task": row["task"],
            "action_id": row["action_id"],
        }
    double_rows = [row for row in queue_rows if row_groups[row["row_key"]] in set(locked)]
    queue_sha = _write_jsonl(outbox / "queue.jsonl", queue_rows)
    if protocol == REVIEW_PROTOCOL_V2:
        gemini_sha = _write_jsonl(outbox / "gemini_queue.jsonl", queue_rows)
        grok_sha = _write_jsonl(outbox / "grok_queue.jsonl", double_rows)
        if gemini_sha != queue_sha:
            raise RuntimeError("gemini queue must match the full view queue")
        n_double_rows = len(double_rows)
    else:
        grok_sha = _write_jsonl(outbox / "grok_queue.jsonl", queue_rows)
        gemini_sha = _write_jsonl(outbox / "gemini_queue.jsonl", double_rows)
        if grok_sha != queue_sha:
            raise RuntimeError("grok queue must match the full view queue")
        n_double_rows = len(double_rows)
    view_groups = sorted({row["group_key"] for row in rows})
    manifest = {
        "review_protocol": protocol,
        "review_mode": bundle["mode"],
        "logical_batch_id": logical_batch_id,
        "batch_id": batch_id,
        "kind": "evidence",
        "view": view,
        "split": split,
        "ordered_row_keys": ordered,
        "n_rows": len(ordered),
        "n_groups": len(view_groups),
        "n_logical_groups": len(set(logical_groups)),
        "n_action_rows": len(ordered),
        "n_source_groups": len(view_groups),
        "double_review_groups": locked,
        "n_double_review_groups": len(locked),
        "n_double_review_rows": n_double_rows,
        "prompt_sha256": hashes,
        "reviewer_queue_sha256": {
            "gemini_web": gemini_sha,
            "grok_cursor_ask": grok_sha,
            "chatgpt_web": queue_sha,
        },
        "content_sha256": queue_sha,
        "reviewer_roles": {name: spec["role"] for name, spec in bundle["reviewers"].items()},
        "reviewer_execution": {"grok_cursor_ask": dict(GROK_EXECUTION)},
        "signed_by_agent": False,
        "human_signed": False,
    }
    write_json(outbox / "row_groups.json", {"row_groups": row_groups})
    write_json(outbox / "row_index.json", {"rows": row_index})
    manifest["row_groups_sha256"] = sha_file(outbox / "row_groups.json")
    manifest["row_index_sha256"] = sha_file(outbox / "row_index.json")
    write_json(outbox / "manifest.json", manifest)
    if protocol == REVIEW_PROTOCOL_V2:
        readme = (
            "G0 evidence S uses AI model review: Gemini primary on every row, "
            "Grok 4.7 independent review on the locked 20% source groups, and "
            "ChatGPT adjudication of that same subset. This export is not human "
            "review, a human signature, or a human certification. Return gemini.jsonl "
            "and grok.jsonl first. The ChatGPT packet is generated only after "
            "those two submissions validate.\n"
        )
        gemini_prompt = "gemini_primary.md"
        grok_prompt = "grok_secondary.md"
    else:
        readme = (
            "G0 evidence S uses AI model review: Grok 4.7 primary on every row, "
            "Gemini independent review on the locked 20% source groups, and "
            "ChatGPT adjudication of that same subset. This export is not human "
            "review, a human signature, or a human certification. Return grok.jsonl "
            "and gemini.jsonl first. The ChatGPT packet is generated only after "
            "those two submissions validate.\n"
        )
        gemini_prompt = "gemini_secondary.md"
        grok_prompt = "grok_primary.md"
    atomic_write(outbox / "README.txt", readme)
    prompt_root = prompt_dir(config)
    manifest_bytes = (outbox / "manifest.json").read_bytes()
    _write_zip(
        outbox / "gemini.zip",
        {
            "gemini_queue.jsonl": (outbox / "gemini_queue.jsonl").read_bytes(),
            "manifest.json": manifest_bytes,
            gemini_prompt: (prompt_root / gemini_prompt).read_bytes(),
        },
    )
    _write_zip(
        outbox / "grok.zip",
        {
            "grok_queue.jsonl": (outbox / "grok_queue.jsonl").read_bytes(),
            "manifest.json": manifest_bytes,
            grok_prompt: (prompt_root / grok_prompt).read_bytes(),
        },
    )
    packet = inbox / "chatgpt_packet.jsonl"
    if packet.exists():
        packet.unlink()
    chatgpt_zip = outbox / "chatgpt.zip"
    if chatgpt_zip.exists():
        chatgpt_zip.unlink()
    receipt = public_receipt(manifest, status="PENDING")
    write_receipt(run_dir, receipt)
    return receipt


def export_batch(config: dict, run_name: str, run_dir: Path, batch_id: str, rows: list[dict], split: str) -> dict:
    """Export one logical batch as isolated D/N/H view sub-batches."""
    logical_groups = sorted({row["group_key"] for row in rows})
    locked = double_subset(logical_groups)
    receipts = {}
    for view in VIEWS:
        view_rows = [row for row in rows if row.get("view") == view]
        receipts[view] = export_view_batch(
            config,
            run_name,
            run_dir,
            batch_id,
            view,
            view_rows,
            split,
            logical_groups,
            locked,
        )
    return receipts


def _empty_counts() -> dict[str, int]:
    return {"YES": 0, "NO": 0, "UNCLEAR": 0, "CONFLICT": 0}


def public_receipt(
    manifest: dict,
    status: str,
    counts: dict | None = None,
    extra: dict | None = None,
) -> dict:
    counts = counts or _empty_counts()
    bundle = bundle_for_manifest(manifest)
    n_rows = int(manifest.get("n_rows") or 0)
    n_double = int(manifest.get("n_double_review_rows") or 0)
    required = {
        bundle["primary"]: n_rows,
        bundle["secondary"]: n_double,
        "chatgpt_web": n_double,
    }
    receipt = {
        "batch_id": manifest.get("batch_id"),
        "logical_batch_id": manifest.get("logical_batch_id"),
        "kind": manifest.get("kind", "evidence"),
        "split": manifest.get("split", "dev"),
        "view": manifest.get("view"),
        "review_protocol": bundle["protocol"],
        "review_mode": bundle["mode"],
        "row_count": manifest.get("n_rows", 0),
        "n_action_rows": manifest.get("n_action_rows", manifest.get("n_rows", 0)),
        "n_source_groups": manifest.get("n_source_groups", manifest.get("n_groups", 0)),
        "n_double_review_groups": manifest.get("n_double_review_groups", 0),
        "n_double_review_rows": manifest.get("n_double_review_rows", 0),
        "decision_count": sum(counts.values()),
        "YES": counts.get("YES", 0),
        "NO": counts.get("NO", 0),
        "UNCLEAR": counts.get("UNCLEAR", 0),
        "CONFLICT": counts.get("CONFLICT", 0),
        "final_decision_counts": dict(counts),
        "reviewer_counts": {"gemini_web": 0, "grok_cursor_ask": 0, "chatgpt_web": 0},
        "required_reviewer_counts": required,
        "model_versions": {},
        "prompt_sha256": manifest.get("prompt_sha256") or {},
        "reviewer_queue_sha256": manifest.get("reviewer_queue_sha256") or {},
        "content_sha256": manifest.get("content_sha256"),
        "chatgpt_packet_sha256": None,
        "submission_sha256": {},
        "gemini_grok_agree": 0,
        "gemini_grok_disagree": 0,
        "gemini_grok_kappa": None,
        "gemini_grok_kappa_name": bundle["kappa_name"],
        "chatgpt_coverage": 0,
        "chatgpt_changed": 0,
        "double_review_complete": 0,
        "arbitration_pending": required["chatgpt_web"],
        "status": status,
        "signed_by_agent": False,
        "human_signed": False,
    }
    if extra:
        receipt.update(extra)
    receipt["receipt_sha256"] = sha_text(dumps_sorted({k: receipt[k] for k in receipt if k != "receipt_sha256"}))
    return receipt


def write_receipt(run_dir: Path, receipt: dict) -> None:
    write_json(Path(run_dir) / "review_receipts" / f"{receipt['batch_id']}.json", receipt)


def _load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _keep_submitted_at(row: dict):
    """Return the reviewer-emitted JSON value unchanged; do not parse or validate timestamp semantics."""
    if "submitted_at" not in row:
        raise ValueError("submitted_at is missing")
    return row["submitted_at"]


def _model_version_ok(value, reviewer: str | None = None) -> None:
    if not isinstance(value, str) or not value.strip() or "OPERATOR_FILL" in value:
        raise ValueError("model_version is missing or still a placeholder")
    if reviewer == "grok_cursor_ask" and value != GROK_MODEL_VERSION:
        raise ValueError("model_version must be exactly Grok 4.7")


def _validate_support_paths(row: dict, queue_row: dict) -> None:
    paths = row.get("support_paths")
    if not isinstance(paths, list):
        raise ValueError("support_paths must be a list")
    blocks = parse_visible_text(queue_row.get("visible_text") or "")
    view = queue_row.get("view")
    allowed_dialogue = {"D": {"D"}, "N": {"N"}, "H": {"H", "N"}}.get(view, set())
    cited = []
    for path in paths:
        if not isinstance(path, list) or not path:
            raise ValueError("support path must be a non-empty AND list")
        for span in path:
            if not isinstance(span, dict) or not isinstance(span.get("ref"), str):
                raise ValueError("support span is missing ref")
            ref = span["ref"]
            block = blocks.get(ref)
            if block is None:
                raise ValueError("support ref is not visible in this view")
            if block["kind"] == "O":
                if "begin" in span or "end" in span:
                    raise ValueError("O refs must not include begin/end")
            else:
                if block["kind"] not in allowed_dialogue:
                    raise ValueError("support ref belongs to another view")
                begin, end = span.get("begin"), span.get("end")
                if type(begin) is not int or type(end) is not int:
                    raise ValueError("dialogue refs require integer begin/end")
                text = block["text"]
                if begin < 0 or end <= begin or end > len(text):
                    raise ValueError("dialogue begin/end is out of range")
            cited.append(ref)
    action_id = queue_row.get("action_id")
    decision = row.get("decision")
    if decision == "YES" and action_id != "NO_CHANGE" and not paths:
        raise ValueError("YES requires a support path")
    if decision == "YES" and action_id == "NO_CHANGE":
        if row.get("reason") != "no_change":
            raise ValueError("NO_CHANGE YES must use reason no_change")
        if not (queue_row.get("visible_text") or "").strip():
            raise ValueError("NO_CHANGE requires the complete visible view")
    if decision == "YES" and action_id != "NO_CHANGE":
        match = _ACTION.match(action_id or "")
        if not match:
            raise ValueError("action_id is not recognized")
        kind, index = match.group(1), int(match.group(2))
        refs = set(cited)
        if kind in {"KEEP", "REMOVE"} and f"O:{index:06d}" not in refs:
            raise ValueError("KEEP/REMOVE YES must cite the corresponding O item")
        if kind == "REMOVE" and not any(ref[0] in {"D", "N", "H"} for ref in refs):
            raise ValueError("REMOVE YES must cite current-view change evidence")
        if kind == "ADD":
            task = queue_row.get("task")
            if view == "D" and not any(ref.startswith("D:") for ref in refs):
                raise ValueError("T1/D ADD YES must cite D evidence")
            if view == "N" and not any(ref.startswith("N:") for ref in refs):
                raise ValueError("T2/N ADD YES must cite N evidence")
            if view == "H":
                has_n = any(ref.startswith("N:") for ref in refs)
                has_h = any(ref.startswith("H:") for ref in refs)
                if not has_n and not (has_h and row.get("reason") == "history_recovery"):
                    raise ValueError("T2/H ADD YES must cite N or history_recovery H")
            if view == "N" and any(ref.startswith("H:") for ref in refs):
                raise ValueError("N must not cite H")
            if task == "T1" and view != "D":
                raise ValueError("T1 evidence review uses view D")


def _validate_decision_row(
    row: dict,
    expected: set[str],
    reviewer: str,
    manifest: dict,
    queue_by_key: dict[str, dict],
    packet_sha: str | None = None,
) -> None:
    spec = bundle_for_manifest(manifest)["reviewers"][reviewer]
    key = row.get("row_key")
    if key not in expected:
        raise ValueError("unknown or extra row_key")
    if row.get("decision") not in DECISIONS:
        raise ValueError("decision is not an allowed label")
    if row.get("reason") not in REASONS[row["decision"]]:
        raise ValueError("reason is not allowed for this decision")
    if row.get("reviewer") != reviewer:
        raise ValueError("reviewer ID does not match the required model role")
    if row.get("reviewer_role") != spec["role"]:
        raise ValueError("reviewer_role does not match the required model role")
    if row.get("round") != spec["round"]:
        raise ValueError("round does not match the required model role")
    _model_version_ok(row.get("model_version"), reviewer)
    _keep_submitted_at(row)
    if row.get("scope") not in SCOPES:
        raise ValueError("scope is not an allowed label")
    if row.get("dependency") not in DEPENDENCIES:
        raise ValueError("dependency is not an allowed label")
    if row.get("prompt_sha256") != (manifest.get("prompt_sha256") or {}).get(reviewer):
        raise ValueError("prompt SHA mismatch")
    if row.get("queue_sha256") != (manifest.get("reviewer_queue_sha256") or {}).get(reviewer):
        raise ValueError("queue SHA mismatch")
    if reviewer == "chatgpt_web":
        if not packet_sha or row.get("packet_sha256") != packet_sha:
            raise ValueError("packet SHA mismatch")
        note = row.get("adjudication_note")
        if not isinstance(note, str) or not note.strip():
            raise ValueError("ChatGPT adjudication_note is required")
    _validate_support_paths(row, queue_by_key[key])


def _index_submission(rows: list[dict], expected: set[str], reviewer: str, manifest: dict, queue_by_key: dict, packet_sha=None) -> dict[str, dict]:
    indexed = {}
    for row in rows:
        _validate_decision_row(row, expected, reviewer, manifest, queue_by_key, packet_sha)
        key = row["row_key"]
        if key in indexed:
            raise ValueError("duplicate row_key")
        indexed[key] = row
    missing = expected - set(indexed)
    extra = set(indexed) - expected
    if extra:
        raise ValueError("extra row_key")
    if missing:
        raise ValueError("missing row_key")
    return indexed


def _candidate(row: dict) -> dict:
    return {key: row.get(key) for key in CANDIDATE_KEYS}


def _ab_order(row_key_value: str) -> tuple[str, str]:
    digest = sha_text(row_key_value)
    if int(digest[-1], 16) % 2 == 0:
        return "gemini", "grok"
    return "grok", "gemini"


def build_chatgpt_packet(queue_rows: list[dict], gemini: dict[str, dict], grok: dict[str, dict], double_keys: list[str]) -> list[dict]:
    queue_by_key = {row["row_key"]: row for row in queue_rows}
    packet = []
    for key in double_keys:
        source = queue_by_key[key]
        first, second = _ab_order(key)
        mapped = {"gemini": gemini[key], "grok": grok[key]}
        packet.append(
            {
                "row_key": source["row_key"],
                "task": source["task"],
                "view": source["view"],
                "action_id": source["action_id"],
                "item": source["item"],
                "visible_text": source["visible_text"],
                "visible_hash": source["visible_hash"],
                "candidate_A": _candidate(mapped[first]),
                "candidate_B": _candidate(mapped[second]),
            }
        )
    return packet


def _assert_packet_anonymous(packet: list[dict]) -> None:
    for row in packet:
        blob = dumps(row)
        for token in ("gemini_web", "grok_cursor_ask", "deepseek_web", "chatgpt_web", "reviewer_role", "model_version", "submitted_at"):
            if token in blob:
                raise ValueError("ChatGPT packet leaked reviewer identity")
        for side in ("candidate_A", "candidate_B"):
            candidate = row.get(side) or {}
            if set(candidate) - set(CANDIDATE_KEYS):
                raise ValueError("ChatGPT candidate contains forbidden fields")
            if PACKET_FORBIDDEN & set(candidate):
                raise ValueError("ChatGPT candidate contains identity fields")


def _cohen_kappa(pairs: list[tuple[str, str]]) -> float | None:
    if not pairs:
        return None
    labels = sorted(DECISIONS)
    total = len(pairs)
    observed = sum(1 for left, right in pairs if left == right) / total
    left_counts = {label: 0 for label in labels}
    right_counts = {label: 0 for label in labels}
    for left, right in pairs:
        left_counts[left] += 1
        right_counts[right] += 1
    expected = sum((left_counts[label] / total) * (right_counts[label] / total) for label in labels)
    if expected == 1:
        return 1.0 if observed == 1 else 0.0
    return (observed - expected) / (1 - expected)


def _clustered_agreement(pairs_by_group: dict[str, list[tuple[str, str]]]) -> dict:
    group_rates = []
    for group, pairs in sorted(pairs_by_group.items()):
        if not pairs:
            continue
        group_rates.append(sum(1 for left, right in pairs if left == right) / len(pairs))
    if not group_rates:
        return {"n_groups": 0, "mean_group_agreement": None}
    return {
        "n_groups": len(group_rates),
        "mean_group_agreement": sum(group_rates) / len(group_rates),
    }


def _current_prompt_hashes(config: dict, protocol: str | None = None) -> dict[str, str]:
    return prompt_hashes(config, protocol)


def _verify_export_hashes(config: dict, outbox: Path, manifest: dict) -> None:
    protocol = manifest.get("review_protocol")
    if not is_supported_protocol(protocol):
        raise ValueError("old or unknown review protocol cannot be imported")
    current = _current_prompt_hashes(config, protocol)
    if current != manifest.get("prompt_sha256"):
        raise ValueError("prompt files changed after export")
    queue = outbox / "queue.jsonl"
    gemini_queue = outbox / "gemini_queue.jsonl"
    grok_queue = outbox / "grok_queue.jsonl"
    if sha_file(queue) != manifest.get("content_sha256"):
        raise ValueError("outbox content hash mismatch")
    expected = manifest.get("reviewer_queue_sha256") or {}
    if sha_file(gemini_queue) != expected.get("gemini_web"):
        raise ValueError("gemini queue hash mismatch")
    if sha_file(grok_queue) != expected.get("grok_cursor_ask"):
        raise ValueError("grok queue hash mismatch")
    if sha_file(queue) != expected.get("chatgpt_web"):
        raise ValueError("chatgpt queue hash mismatch")


def _jsonl_text(rows: list[dict]) -> str:
    return "".join(dumps(row) + "\n" for row in rows)


def _packet_meta_payload(batch_id: str, packet_sha: str, n_rows: int, protocol: str | None = None) -> dict:
    return {
        "batch_id": batch_id,
        "chatgpt_packet_sha256": packet_sha,
        "n_rows": n_rows,
        "review_protocol": protocol or protocol_for_batch(batch_id),
    }


def _packet_meta_text(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _chatgpt_zip_members(config: dict, outbox: Path, packet_bytes: bytes) -> dict[str, bytes]:
    prompt_root = prompt_dir(config)
    return {
        "chatgpt_packet.jsonl": packet_bytes,
        "manifest.json": (outbox / "manifest.json").read_bytes(),
        "chatgpt_adjudication.md": (prompt_root / "chatgpt_adjudication.md").read_bytes(),
        "submitted_at_raw_policy.md": (prompt_root / "submitted_at_raw_policy.md").read_bytes(),
    }


def _write_chatgpt_zip(config: dict, outbox: Path, inbox: Path) -> None:
    _write_zip(
        outbox / "chatgpt.zip",
        _chatgpt_zip_members(config, outbox, (inbox / "chatgpt_packet.jsonl").read_bytes()),
    )


def _ensure_chatgpt_packet(
    config: dict,
    outbox: Path,
    inbox: Path,
    batch_id: str,
    packet_rows: list[dict],
) -> str:
    """Write ChatGPT packet artifacts once; later imports only verify existing bytes."""
    packet_path = inbox / "chatgpt_packet.jsonl"
    meta_path = inbox / "chatgpt_packet_meta.json"
    zip_path = outbox / "chatgpt.zip"
    expected_text = _jsonl_text(packet_rows)
    expected_bytes = expected_text.encode("utf-8")
    expected_sha = sha_text(expected_text)
    artifacts_exist = packet_path.exists() or meta_path.exists() or zip_path.exists()
    if artifacts_exist:
        if not packet_path.is_file():
            raise ValueError("existing ChatGPT packet artifacts are incomplete: packet missing")
        if not meta_path.is_file():
            raise ValueError("existing ChatGPT packet artifacts are incomplete: packet meta missing")
        if not zip_path.is_file():
            raise ValueError("existing ChatGPT packet artifacts are incomplete: chatgpt.zip missing")
        actual_bytes = packet_path.read_bytes()
        if actual_bytes != expected_bytes or sha_bytes(actual_bytes) != expected_sha:
            raise ValueError("existing ChatGPT packet does not match the rebuilt packet")
        manifest = json.loads((outbox / "manifest.json").read_text(encoding="utf-8"))
        expected_meta = _packet_meta_text(
            _packet_meta_payload(batch_id, expected_sha, len(packet_rows), manifest.get("review_protocol"))
        )
        if meta_path.read_text(encoding="utf-8") != expected_meta:
            raise ValueError("existing ChatGPT packet meta does not match the rebuilt packet meta")
        expected_members = _chatgpt_zip_members(config, outbox, expected_bytes)
        with zipfile.ZipFile(zip_path) as archive:
            if sorted(archive.namelist()) != sorted(expected_members):
                raise ValueError("existing chatgpt.zip members do not match expected members")
            for name, payload in expected_members.items():
                if archive.read(name) != payload:
                    raise ValueError(f"existing chatgpt.zip member {name} does not match expected content")
        return expected_sha
    packet_sha = _write_jsonl(packet_path, packet_rows)
    manifest = json.loads((outbox / "manifest.json").read_text(encoding="utf-8"))
    write_json(meta_path, _packet_meta_payload(batch_id, packet_sha, len(packet_rows), manifest.get("review_protocol")))
    _write_chatgpt_zip(config, outbox, inbox)
    return packet_sha


def _assert_chatgpt_packet_matches_queue(
    packet_rows: list[dict],
    queue_by_key: dict[str, dict],
    double_keys: list[str],
) -> dict[str, dict]:
    packet_keys = [row.get("row_key") for row in packet_rows]
    if packet_keys != list(double_keys):
        raise ValueError("ChatGPT packet row_key order does not match the double-review lock")
    packet_by_key: dict[str, dict] = {}
    for row in packet_rows:
        key = row.get("row_key")
        if not isinstance(key, str) or not key:
            raise ValueError("ChatGPT packet row is missing row_key")
        if key in packet_by_key:
            raise ValueError("ChatGPT packet has duplicate row_key")
        queue_row = queue_by_key.get(key)
        if queue_row is None:
            raise ValueError("ChatGPT packet row_key is missing from the queue")
        if row.get("visible_text") != queue_row.get("visible_text"):
            raise ValueError("ChatGPT packet visible_text does not match the queue")
        if row.get("visible_hash") != queue_row.get("visible_hash"):
            raise ValueError("ChatGPT packet visible_hash does not match the queue")
        packet_by_key[key] = row
    return packet_by_key


def import_batch(config: dict, run_name: str, run_dir: Path, batch_id: str) -> dict:
    private = _roots(config, run_name)
    inbox = private / "inbox" / batch_id
    outbox = private / "outbox" / batch_id
    manifest_path = outbox / "manifest.json"
    if not manifest_path.is_file():
        raise PrivateRootError("outbox manifest is absent")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not is_supported_protocol(manifest.get("review_protocol")):
        raise ValueError("old or unknown review protocol cannot be imported")
    _verify_export_hashes(config, outbox, manifest)
    from gmem.experiment.review_metadata import load_trusted_views, validate_batch_metadata

    metadata = validate_batch_metadata(
        outbox,
        batch_id=batch_id,
        views_bundle=load_trusted_views(private, run_dir),
    )
    if not metadata.get("ok"):
        raise ValueError("batch metadata integrity failed: " + ",".join(metadata.get("reasons") or ["unknown"]))
    queue_rows = _load_jsonl(outbox / "queue.jsonl")
    queue_by_key = {row["row_key"]: row for row in queue_rows}
    expected = list(manifest["ordered_row_keys"])
    expected_set = set(expected)
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    double_groups = set(manifest.get("double_review_groups") or [])
    double_keys = [key for key in expected if row_groups.get(key) in double_groups]
    gemini_path = inbox / "gemini.jsonl"
    grok_path = inbox / "grok.jsonl"
    chatgpt_path = inbox / "chatgpt.jsonl"
    packet_path = inbox / "chatgpt_packet.jsonl"
    pending_receipt = public_receipt(manifest, "PENDING")
    from gmem.experiment.review_correction import inbox_correction_extra
    from gmem.experiment.review_correction_grok import (
        dual_correction_present,
        grok_only_correction_present,
        inbox_grok_only_correction_extra,
    )

    if grok_only_correction_present(inbox) and dual_correction_present(inbox):
        raise ValueError("Grok-only correction must not be combined with Gemini/Grok dual correction")
    correction_extra = inbox_correction_extra(
        inbox,
        manifest,
        outbox / "gemini_queue.jsonl",
        outbox / "grok_queue.jsonl",
    )
    gemini = {}
    grok = {}
    gemini_expected = round1_expected_keys(manifest, "gemini_web", expected, double_keys)
    grok_expected = round1_expected_keys(manifest, "grok_cursor_ask", expected, double_keys)
    if gemini_path.is_file():
        gemini = _index_submission(_load_jsonl(gemini_path), gemini_expected, "gemini_web", manifest, queue_by_key)
    if grok_path.is_file():
        grok = _index_submission(_load_jsonl(grok_path), grok_expected, "grok_cursor_ask", manifest, queue_by_key)
    bundle = bundle_for_manifest(manifest)
    primary_path = inbox / submission_filename(bundle["primary"])
    secondary_path = inbox / submission_filename(bundle["secondary"])
    if not primary_path.is_file() or (double_keys and not secondary_path.is_file()):
        write_receipt(run_dir, pending_receipt)
        _write_pending_ledger(private, batch_id, manifest)
        return pending_receipt
    grok_only_extra = inbox_grok_only_correction_extra(
        inbox,
        manifest,
        outbox / "grok_queue.jsonl",
        outbox / "gemini_queue.jsonl",
    )
    if grok_only_extra:
        if sha_file(grok_path) != grok_only_extra["grok_only_merged_submission_sha256"]:
            raise ValueError("inbox grok.jsonl is not the audited merged submission")
        if sha_file(gemini_path) != grok_only_extra["grok_only_original_submission_sha256"]["gemini.jsonl"]:
            raise ValueError("inbox gemini.jsonl is not the original Gemini submission")
        if correction_extra:
            raise ValueError("Grok-only correction must not be identified as Gemini/Grok dual correction")
    packet_rows = build_chatgpt_packet(queue_rows, gemini, grok, double_keys)
    _assert_packet_anonymous(packet_rows)
    packet_sha = _ensure_chatgpt_packet(config, outbox, inbox, batch_id, packet_rows)
    packet_by_key = _assert_chatgpt_packet_matches_queue(_load_jsonl(packet_path), queue_by_key, double_keys)
    from gmem.experiment.review_correction_chatgpt import inbox_chatgpt_correction_extra

    if double_keys and not chatgpt_path.is_file():
        inbox_chatgpt_correction_extra(
            inbox,
            manifest,
            packet_by_key,
            packet_sha,
            chatgpt_imported=False,
        )
        extra = {
            "reviewer_counts": {
                "gemini_web": len(gemini),
                "grok_cursor_ask": len(grok),
                "chatgpt_web": 0,
            },
            "model_versions": {
                "gemini_web": sorted({row["model_version"] for row in gemini.values()}),
                "grok_cursor_ask": sorted({row["model_version"] for row in grok.values()}),
            },
            "chatgpt_packet_sha256": packet_sha,
            "submission_sha256": {
                "gemini.jsonl": sha_file(gemini_path),
                "grok.jsonl": sha_file(grok_path) if grok_path.is_file() else None,
            },
            "arbitration_pending": len(double_keys),
        }
        extra.update(correction_extra)
        extra.update(grok_only_extra)
        receipt = public_receipt(manifest, "PENDING", extra=extra)
        write_receipt(run_dir, receipt)
        pending_extra = {"chatgpt_packet_sha256": packet_sha}
        pending_extra.update(correction_extra)
        pending_extra.update(grok_only_extra)
        _write_pending_ledger(private, batch_id, manifest, extra=pending_extra)
        return receipt
    chatgpt_rows = _load_jsonl(chatgpt_path) if chatgpt_path.is_file() else []
    chatgpt = _index_submission(chatgpt_rows, set(double_keys), "chatgpt_web", manifest, packet_by_key, packet_sha)
    chatgpt_correction_extra = inbox_chatgpt_correction_extra(
        inbox,
        manifest,
        packet_by_key,
        packet_sha,
        chatgpt_imported=bool(chatgpt_path.is_file()),
    )
    if chatgpt_correction_extra:
        if sha_file(chatgpt_path) != chatgpt_correction_extra["chatgpt_merged_submission_sha256"]:
            raise ValueError("inbox chatgpt.jsonl is not the audited merged submission")
        if any(row.get("model_version") != "GPT-6" for row in chatgpt.values()):
            raise ValueError("ChatGPT model_version does not match the verified GPT-6 submission")
    accepted = {}
    row_audit = {}
    counts = _empty_counts()
    pairs = []
    pairs_by_group: dict[str, list[tuple[str, str]]] = {}
    changed = 0
    primary_rows = gemini if bundle["primary"] == "gemini_web" else grok
    for key in expected:
        if key in double_keys:
            gemini_row = gemini[key]
            grok_row = grok[key]
            chatgpt_row = chatgpt[key]
            accepted[key] = chatgpt_row["decision"]
            pairs.append((gemini_row["decision"], grok_row["decision"]))
            group = row_groups[key]
            pairs_by_group.setdefault(group, []).append((gemini_row["decision"], grok_row["decision"]))
            if chatgpt_row["decision"] != primary_rows[key]["decision"]:
                changed += 1
            row_audit[key] = {
                "gemini": gemini_row["decision"],
                "grok": grok_row["decision"],
                "chatgpt": chatgpt_row["decision"],
                "final": chatgpt_row["decision"],
                "double_review": True,
            }
        else:
            accepted[key] = primary_rows[key]["decision"]
            row_audit[key] = {
                "gemini" if bundle["primary"] == "gemini_web" else "grok": primary_rows[key]["decision"],
                "final": primary_rows[key]["decision"],
                "double_review": False,
            }
        counts[accepted[key]] += 1
    agree = sum(1 for left, right in pairs if left == right)
    disagree = len(pairs) - agree
    extra = {
        "reviewer_counts": {
            "gemini_web": len(gemini),
            "grok_cursor_ask": len(grok),
            "chatgpt_web": len(chatgpt),
        },
        "model_versions": {
            "gemini_web": sorted({row["model_version"] for row in gemini.values()}),
            "grok_cursor_ask": sorted({row["model_version"] for row in grok.values()}),
            "chatgpt_web": sorted({row["model_version"] for row in chatgpt.values()}),
        },
        "chatgpt_packet_sha256": packet_sha,
        "submission_sha256": {
            "gemini.jsonl": sha_file(gemini_path),
            "grok.jsonl": sha_file(grok_path) if grok_path.is_file() else None,
            "chatgpt.jsonl": sha_file(chatgpt_path) if chatgpt_path.is_file() else None,
        },
        "gemini_grok_agree": agree,
        "gemini_grok_disagree": disagree,
        "gemini_grok_kappa": _cohen_kappa(pairs),
        "gemini_grok_clustered": _clustered_agreement(pairs_by_group),
        "chatgpt_coverage": len(chatgpt),
        "chatgpt_changed": changed,
        "double_review_complete": len(double_keys),
        "arbitration_pending": 0,
    }
    extra.update(correction_extra)
    extra.update(grok_only_extra)
    extra.update(chatgpt_correction_extra)
    status = "IMPORTED" if len(accepted) == len(expected) else "PENDING"
    ledger = {
        "batch_id": batch_id,
        "logical_batch_id": manifest.get("logical_batch_id"),
        "view": manifest.get("view"),
        "review_protocol": bundle["protocol"],
        "review_mode": bundle["mode"],
        "status": status,
        "accepted": accepted,
        "row_audit": row_audit,
        "final_decision_counts": counts,
        "reviewer_counts": extra["reviewer_counts"],
        "required_reviewer_counts": pending_receipt["required_reviewer_counts"],
        "model_versions": extra["model_versions"],
        "prompt_sha256": manifest.get("prompt_sha256"),
        "reviewer_queue_sha256": manifest.get("reviewer_queue_sha256"),
        "content_sha256": manifest.get("content_sha256"),
        "chatgpt_packet_sha256": packet_sha,
        "submission_sha256": extra["submission_sha256"],
        "gemini_grok_agree": agree,
        "gemini_grok_disagree": disagree,
        "gemini_grok_kappa": extra["gemini_grok_kappa"],
        "gemini_grok_kappa_name": bundle["kappa_name"],
        "chatgpt_coverage": extra["chatgpt_coverage"],
        "chatgpt_changed": changed,
        "n_action_rows": manifest.get("n_action_rows"),
        "n_source_groups": manifest.get("n_source_groups"),
        "signed_by_agent": False,
        "human_signed": False,
    }
    if correction_extra:
        ledger.update(correction_extra)
    if grok_only_extra:
        ledger.update(grok_only_extra)
    if chatgpt_correction_extra:
        ledger.update(chatgpt_correction_extra)
    write_json(private / "imported" / f"{batch_id}.json", ledger)
    receipt = public_receipt(manifest, status, counts=counts, extra=extra)
    write_receipt(run_dir, receipt)
    return receipt


def _write_pending_ledger(private: Path, batch_id: str, manifest: dict, extra: dict | None = None) -> None:
    payload = {
        "batch_id": batch_id,
        "review_protocol": manifest.get("review_protocol"),
        "review_mode": manifest.get("review_mode"),
        "status": "PENDING",
        "accepted": {},
        "signed_by_agent": False,
        "human_signed": False,
    }
    if extra:
        payload.update(extra)
    write_json(private / "imported" / f"{batch_id}.json", payload)


def recompute_receipt_sha256(receipt: dict) -> str:
    if not isinstance(receipt, dict):
        raise ValueError("receipt is not an object")
    payload = {key: receipt[key] for key in receipt if key != "receipt_sha256"}
    return sha_text(dumps_sorted(payload))


def verify_receipt_sha256(receipt: dict) -> None:
    recorded = receipt.get("receipt_sha256") if isinstance(receipt, dict) else None
    if not isinstance(recorded, str) or len(recorded) != 64:
        raise ValueError("receipt_sha256 is missing or malformed")
    if recompute_receipt_sha256(receipt) != recorded:
        raise ValueError("receipt_sha256 mismatch")


def _recorded_sha(mapping, name: str):
    if mapping in (None, {}):
        return None
    if not isinstance(mapping, dict):
        raise ValueError("submission SHA record is malformed")
    return mapping.get(name)


def _require_matching_file_sha(path: Path, receipt_sha, ledger_sha, label: str) -> str:
    if not path.is_file():
        raise ValueError(f"{label} is missing")
    actual = sha_file(path)
    if receipt_sha != ledger_sha:
        raise ValueError(f"{label} receipt/ledger SHA mismatch")
    if actual != receipt_sha or actual != ledger_sha:
        raise ValueError(f"{label} SHA mismatch")
    return actual


def verify_imported_batch(config: dict, private: Path, run_dir: Path, batch_id: str) -> dict:
    """Recompute whether a view batch can contribute accepted S labels."""
    result = {"ok": False, "accepted": {}, "reason": "missing"}
    receipt_path = Path(run_dir) / "review_receipts" / f"{batch_id}.json"
    outbox = private / "outbox" / batch_id
    ledger_path = private / "imported" / f"{batch_id}.json"
    inbox = private / "inbox" / batch_id
    manifest_path = outbox / "manifest.json"
    if not receipt_path.is_file() or not manifest_path.is_file() or not ledger_path.is_file():
        result["reason"] = "missing_artifact"
        return result
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    try:
        verify_receipt_sha256(receipt)
    except ValueError as exc:
        result["reason"] = str(exc)
        return result
    protocols = {receipt.get("review_protocol"), manifest.get("review_protocol"), ledger.get("review_protocol")}
    if len(protocols) != 1 or not is_supported_protocol(next(iter(protocols))):
        result["reason"] = "old_protocol"
        return result
    if receipt.get("status") != "IMPORTED" or ledger.get("status") != "IMPORTED":
        result["reason"] = "pending"
        return result
    try:
        _verify_export_hashes(config, outbox, manifest)
    except ValueError as exc:
        result["reason"] = str(exc)
        return result
    from gmem.experiment.review_metadata import load_trusted_views, validate_batch_metadata

    metadata = validate_batch_metadata(
        outbox,
        batch_id=batch_id,
        views_bundle=load_trusted_views(private, run_dir),
    )
    if not metadata.get("ok"):
        result["reason"] = "metadata:" + ",".join(metadata.get("reasons") or ["integrity"])
        result["metadata"] = metadata
        return result
    if receipt.get("content_sha256") != manifest.get("content_sha256"):
        result["reason"] = "receipt_hash"
        return result
    if ledger.get("content_sha256") != manifest.get("content_sha256"):
        result["reason"] = "ledger_hash"
        return result
    if receipt.get("reviewer_counts") != receipt.get("required_reviewer_counts"):
        result["reason"] = "reviewer_counts"
        return result
    if ledger.get("reviewer_counts") != ledger.get("required_reviewer_counts"):
        result["reason"] = "ledger_reviewer_counts"
        return result
    if receipt.get("signed_by_agent") is not False or receipt.get("human_signed") is not False:
        result["reason"] = "signature_claim"
        return result
    n_double = int(manifest.get("n_double_review_rows") or 0)
    try:
        receipt_subs = receipt.get("submission_sha256")
        ledger_subs = ledger.get("submission_sha256")
        _require_matching_file_sha(
            inbox / "gemini.jsonl",
            _recorded_sha(receipt_subs, "gemini.jsonl"),
            _recorded_sha(ledger_subs, "gemini.jsonl"),
            "gemini.jsonl",
        )
        if n_double > 0:
            _require_matching_file_sha(
                inbox / "grok.jsonl",
                _recorded_sha(receipt_subs, "grok.jsonl"),
                _recorded_sha(ledger_subs, "grok.jsonl"),
                "grok.jsonl",
            )
            _require_matching_file_sha(
                inbox / "chatgpt.jsonl",
                _recorded_sha(receipt_subs, "chatgpt.jsonl"),
                _recorded_sha(ledger_subs, "chatgpt.jsonl"),
                "chatgpt.jsonl",
            )
        else:
            for name in ("grok.jsonl", "chatgpt.jsonl"):
                rec = _recorded_sha(receipt_subs, name)
                led = _recorded_sha(ledger_subs, name)
                if rec != led:
                    raise ValueError(f"{name} receipt/ledger SHA mismatch")
    except ValueError as exc:
        result["reason"] = str(exc)
        return result
    try:
        from gmem.experiment.review_correction import inbox_correction_extra

        correction_extra = inbox_correction_extra(
            inbox,
            manifest,
            outbox / "gemini_queue.jsonl",
            outbox / "grok_queue.jsonl",
        )
        if bool(receipt.get("correction_applied")) != bool(correction_extra) or bool(ledger.get("correction_applied")) != bool(correction_extra):
            raise ValueError("correction audit presence mismatch")
        if correction_extra:
            for field in (
                "original_submission_sha256",
                "correction_return_sha256",
                "correction_prompt_sha256",
                "correction_package_sha256",
                "merged_submission_sha256",
                "revised_row_keys",
            ):
                if receipt.get(field) != correction_extra.get(field) or ledger.get(field) != correction_extra.get(field):
                    raise ValueError(f"correction {field} mismatch")
            if receipt.get("submission_sha256", {}).get("gemini.jsonl") != correction_extra["merged_submission_sha256"]["gemini.jsonl"]:
                raise ValueError("receipt submission SHA is not the merged gemini submission")
            if n_double > 0 and receipt.get("submission_sha256", {}).get("grok.jsonl") != correction_extra["merged_submission_sha256"]["grok.jsonl"]:
                raise ValueError("receipt submission SHA is not the merged grok submission")
        from gmem.experiment.review_correction_grok import (
            GROK_ONLY_CORRECTION_RECEIPT_FIELDS,
            dual_correction_present,
            grok_only_correction_present,
            inbox_grok_only_correction_extra,
        )

        if grok_only_correction_present(inbox) and dual_correction_present(inbox):
            raise ValueError("Grok-only correction must not be combined with Gemini/Grok dual correction")
        grok_only_extra = inbox_grok_only_correction_extra(
            inbox,
            manifest,
            outbox / "grok_queue.jsonl",
            outbox / "gemini_queue.jsonl",
        )
        claimed_grok_only = bool(receipt.get("grok_only_correction_applied")) or bool(ledger.get("grok_only_correction_applied"))
        materials_grok_only = grok_only_correction_present(inbox)
        if bool(grok_only_extra) != claimed_grok_only or materials_grok_only != claimed_grok_only:
            raise ValueError("Grok-only correction audit presence mismatch")
        if grok_only_extra:
            if correction_extra:
                raise ValueError("Grok-only correction must not be identified as Gemini/Grok dual correction")
            for field in GROK_ONLY_CORRECTION_RECEIPT_FIELDS:
                if receipt.get(field) != grok_only_extra.get(field) or ledger.get(field) != grok_only_extra.get(field):
                    raise ValueError(f"Grok-only correction {field} mismatch")
            if (receipt.get("submission_sha256") or {}).get("grok.jsonl") != grok_only_extra["grok_only_merged_submission_sha256"]:
                raise ValueError("receipt submission SHA is not the merged Grok submission")
            if (ledger.get("submission_sha256") or {}).get("grok.jsonl") != grok_only_extra["grok_only_merged_submission_sha256"]:
                raise ValueError("ledger submission SHA is not the merged Grok submission")
            if (receipt.get("submission_sha256") or {}).get("gemini.jsonl") != grok_only_extra["grok_only_original_submission_sha256"]["gemini.jsonl"]:
                raise ValueError("receipt submission SHA is not the original Gemini submission")
            if (ledger.get("submission_sha256") or {}).get("gemini.jsonl") != grok_only_extra["grok_only_original_submission_sha256"]["gemini.jsonl"]:
                raise ValueError("ledger submission SHA is not the original Gemini submission")
            revised = list(grok_only_extra.get("grok_only_revised_row_keys") or [])
            retained = list(grok_only_extra.get("grok_only_retained_row_keys") or [])
            if set(revised) & set(retained):
                raise ValueError("Grok-only revised and retained row_key sets overlap")
    except ValueError as exc:
        result["reason"] = str(exc)
        return result
    accepted = ledger.get("accepted") or {}
    expected = set(manifest.get("ordered_row_keys") or [])
    if set(accepted) != expected:
        result["reason"] = "coverage"
        return result
    if any(value not in DECISIONS for value in accepted.values()):
        result["reason"] = "invalid_decision"
        return result
    packet = inbox / "chatgpt_packet.jsonl"
    meta_path = inbox / "chatgpt_packet_meta.json"
    if n_double > 0:
        if not packet.is_file():
            result["reason"] = "packet_missing"
            return result
        if not meta_path.is_file():
            result["reason"] = "packet_meta_missing"
            return result
        actual_packet = sha_file(packet)
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if receipt.get("chatgpt_packet_sha256") != ledger.get("chatgpt_packet_sha256"):
            result["reason"] = "packet_hash"
            return result
        if actual_packet != receipt.get("chatgpt_packet_sha256") or actual_packet != ledger.get("chatgpt_packet_sha256"):
            result["reason"] = "packet_hash"
            return result
        if meta.get("chatgpt_packet_sha256") != actual_packet:
            result["reason"] = "packet_meta_hash"
            return result
        if meta.get("review_protocol") != manifest.get("review_protocol") or meta.get("batch_id") != batch_id:
            result["reason"] = "packet_meta_mismatch"
            return result
        try:
            queue_rows = _load_jsonl(outbox / "queue.jsonl")
            queue_by_key = {row["row_key"]: row for row in queue_rows}
            expected_keys = list(manifest.get("ordered_row_keys") or [])
            row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
            double_groups = set(manifest.get("double_review_groups") or [])
            double_keys = [key for key in expected_keys if row_groups.get(key) in double_groups]
            gemini = _index_submission(
                _load_jsonl(inbox / "gemini.jsonl"),
                round1_expected_keys(manifest, "gemini_web", expected_keys, double_keys),
                "gemini_web",
                manifest,
                queue_by_key,
            )
            grok = _index_submission(
                _load_jsonl(inbox / "grok.jsonl"),
                round1_expected_keys(manifest, "grok_cursor_ask", expected_keys, double_keys),
                "grok_cursor_ask",
                manifest,
                queue_by_key,
            )
            rebuilt = build_chatgpt_packet(queue_rows, gemini, grok, double_keys)
            if sha_text(_jsonl_text(rebuilt)) != actual_packet:
                raise ValueError("ChatGPT packet does not match the rebuilt packet")
            packet_by_key = _assert_chatgpt_packet_matches_queue(_load_jsonl(packet), queue_by_key, double_keys)
            chatgpt_rows = _load_jsonl(inbox / "chatgpt.jsonl")
            chatgpt = _index_submission(
                chatgpt_rows,
                set(double_keys),
                "chatgpt_web",
                manifest,
                packet_by_key,
                actual_packet,
            )
            if len(chatgpt) != n_double or len(chatgpt_rows) != n_double:
                raise ValueError("ChatGPT imported row count mismatch")
            if (receipt.get("reviewer_counts") or {}).get("chatgpt_web") != n_double:
                raise ValueError("ChatGPT reviewer count mismatch")
            if (ledger.get("reviewer_counts") or {}).get("chatgpt_web") != n_double:
                raise ValueError("ChatGPT ledger reviewer count mismatch")
            formal_prompt = (manifest.get("prompt_sha256") or {}).get("chatgpt_web")
            if (receipt.get("prompt_sha256") or {}).get("chatgpt_web") != formal_prompt:
                raise ValueError("ChatGPT formal prompt SHA mismatch")
            if (ledger.get("prompt_sha256") or {}).get("chatgpt_web") != formal_prompt:
                raise ValueError("ChatGPT formal prompt SHA mismatch")
            from gmem.experiment.review_correction_chatgpt import (
                CHATGPT_CORRECTION_RECEIPT_FIELDS,
                chatgpt_correction_present,
                inbox_chatgpt_correction_extra,
            )

            chatgpt_extra = inbox_chatgpt_correction_extra(
                inbox,
                manifest,
                packet_by_key,
                actual_packet,
                chatgpt_imported=True,
            )
            claimed = bool(receipt.get("chatgpt_correction_applied")) or bool(ledger.get("chatgpt_correction_applied"))
            materials_present = chatgpt_correction_present(inbox)
            if bool(chatgpt_extra) != claimed or materials_present != claimed:
                raise ValueError("ChatGPT correction audit presence mismatch")
            if chatgpt_extra:
                for field in CHATGPT_CORRECTION_RECEIPT_FIELDS:
                    if receipt.get(field) != chatgpt_extra.get(field) or ledger.get(field) != chatgpt_extra.get(field):
                        raise ValueError(f"ChatGPT correction {field} mismatch")
                if (receipt.get("submission_sha256") or {}).get("chatgpt.jsonl") != chatgpt_extra["chatgpt_merged_submission_sha256"]:
                    raise ValueError("receipt submission SHA is not the merged ChatGPT submission")
                if (ledger.get("submission_sha256") or {}).get("chatgpt.jsonl") != chatgpt_extra["chatgpt_merged_submission_sha256"]:
                    raise ValueError("ledger submission SHA is not the merged ChatGPT submission")
                retained = list(chatgpt_extra.get("chatgpt_retained_row_keys") or [])
                revised = list(chatgpt_extra.get("chatgpt_revised_row_keys") or [])
                if set(revised) | set(retained) != set(double_keys) or set(revised) & set(retained):
                    raise ValueError("ChatGPT revised and retained row_key sets are incomplete")
                if any(row.get("model_version") != "GPT-6" for row in chatgpt.values()):
                    raise ValueError("ChatGPT model_version does not match the verified GPT-6 submission")
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            result["reason"] = str(exc)
            return result
    result.update({"ok": True, "accepted": accepted, "reason": "ok", "manifest": manifest})
    return result


def preflight_chatgpt_round2_import(
    config: dict,
    run_name: str,
    run_dir: Path,
    batch_id: str,
    *,
    candidate_path: Path,
    original_chatgpt: Path,
    correction_return: Path,
    merge_audit_root: Path,
    correction_zip: Path,
    correction_prompt: Path | None = None,
) -> dict:
    """Read-only ChatGPT Round 2 import compatibility check. Does not write inbox, receipt, or ledger."""
    private = require_private_root(config, run_name, create=False)
    inbox = private / "inbox" / batch_id
    outbox = private / "outbox" / batch_id
    manifest = json.loads((outbox / "manifest.json").read_text(encoding="utf-8"))
    _verify_export_hashes(config, outbox, manifest)
    queue_rows = _load_jsonl(outbox / "queue.jsonl")
    queue_by_key = {row["row_key"]: row for row in queue_rows}
    expected = list(manifest["ordered_row_keys"])
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    double_groups = set(manifest.get("double_review_groups") or [])
    double_keys = [key for key in expected if row_groups.get(key) in double_groups]
    gemini = _index_submission(
        _load_jsonl(inbox / "gemini.jsonl"),
        round1_expected_keys(manifest, "gemini_web", expected, double_keys),
        "gemini_web",
        manifest,
        queue_by_key,
    )
    grok = _index_submission(
        _load_jsonl(inbox / "grok.jsonl"),
        round1_expected_keys(manifest, "grok_cursor_ask", expected, double_keys),
        "grok_cursor_ask",
        manifest,
        queue_by_key,
    )
    packet_rows = build_chatgpt_packet(queue_rows, gemini, grok, double_keys)
    _assert_packet_anonymous(packet_rows)
    packet_path = inbox / "chatgpt_packet.jsonl"
    expected_text = _jsonl_text(packet_rows)
    expected_sha = sha_text(expected_text)
    if not packet_path.is_file():
        raise ValueError("ChatGPT packet is missing")
    if packet_path.read_bytes() != expected_text.encode("utf-8") or sha_file(packet_path) != expected_sha:
        raise ValueError("existing ChatGPT packet does not match the rebuilt packet")
    packet_by_key = _assert_chatgpt_packet_matches_queue(_load_jsonl(packet_path), queue_by_key, double_keys)
    from gmem.experiment.review_correction_chatgpt import verify_chatgpt_correction_audit

    prompt_sha = sha_file(correction_prompt) if correction_prompt is not None else None
    audit = verify_chatgpt_correction_audit(
        merge_audit_root,
        manifest,
        packet_by_key,
        expected_sha,
        original_chatgpt=original_chatgpt,
        correction_return=correction_return,
        correction_prompt_sha=prompt_sha,
        merged_path=candidate_path,
    )
    if sha_file(correction_zip) != audit.get("correction_package_sha256"):
        raise ValueError("ChatGPT correction package SHA mismatch")
    candidate_rows = _load_jsonl(candidate_path)
    indexed = _index_submission(candidate_rows, set(double_keys), "chatgpt_web", manifest, packet_by_key, expected_sha)
    keys = [row["row_key"] for row in candidate_rows]
    return {
        "ok": True,
        "batch_id": batch_id,
        "n_gemini": len(gemini),
        "n_grok": len(grok),
        "n_chatgpt": len(indexed),
        "n_revised": len(audit.get("revised_row_keys") or []),
        "n_retained": len(audit.get("retained_row_keys") or []),
        "duplicate_row_key": len(keys) - len(set(keys)),
        "missing_row_key": len(set(double_keys) - set(keys)),
        "packet_sha256": expected_sha,
        "formal_prompt_sha256": (manifest.get("prompt_sha256") or {}).get("chatgpt_web"),
        "candidate_sha256": sha_file(candidate_path),
        "original_submission_sha256": audit.get("original_submission_sha256"),
        "correction_return_sha256": audit.get("correction_return_sha256"),
        "correction_prompt_sha256": audit.get("correction_prompt_sha256"),
        "correction_package_sha256": audit.get("correction_package_sha256"),
        "chatgpt_jsonl_present": (inbox / "chatgpt.jsonl").is_file(),
        "run_dir": str(Path(run_dir)),
    }


def preflight_grok_only_import(
    config: dict,
    run_name: str,
    run_dir: Path,
    batch_id: str,
    *,
    original_gemini: Path,
    original_grok: Path,
    correction_return: Path,
    candidate_path: Path,
    merge_audit_root: Path,
    correction_zip: Path,
    correction_prompt: Path,
    package_manifest: Path,
) -> dict:
    """Read-only Grok-only Round 1 import compatibility check. Does not write inbox, receipt, ledger, or packet."""
    private = require_private_root(config, run_name, create=False)
    inbox = private / "inbox" / batch_id
    outbox = private / "outbox" / batch_id
    manifest = json.loads((outbox / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("review_protocol") != REVIEW_PROTOCOL_V2:
        raise ValueError("Grok-only correction is only defined for imported v2 batches")
    _verify_export_hashes(config, outbox, manifest)
    gemini_queue = outbox / "gemini_queue.jsonl"
    grok_queue = outbox / "grok_queue.jsonl"
    gemini_queue_by_key = {row["row_key"]: row for row in _load_jsonl(gemini_queue)}
    grok_queue_by_key = {row["row_key"]: row for row in _load_jsonl(grok_queue)}
    expected = list(manifest["ordered_row_keys"])
    row_groups = json.loads((outbox / "row_groups.json").read_text(encoding="utf-8"))["row_groups"]
    double_groups = set(manifest.get("double_review_groups") or [])
    double_keys = [key for key in expected if row_groups.get(key) in double_groups]
    from gmem.experiment.review_correction_grok import (
        inspect_grok_only_correction_package,
        verify_grok_only_correction_audit,
    )

    inspection = inspect_grok_only_correction_package(
        original_grok=original_grok,
        original_gemini=original_gemini,
        correction_return=correction_return,
        package_manifest=package_manifest,
        correction_prompt=correction_prompt,
        package_zip=correction_zip,
        batch_manifest=outbox / "manifest.json",
        grok_queue=grok_queue,
        gemini_queue=gemini_queue,
        formal_prompt=prompt_dir(config) / "grok_secondary.md",
    )
    if not inspection["ok"]:
        raise ValueError("Grok-only correction package inspection failed: " + "; ".join(inspection["reasons"]))
    prompt_sha = sha_file(correction_prompt)
    audit = verify_grok_only_correction_audit(
        merge_audit_root,
        manifest,
        grok_queue_by_key,
        original_grok=original_grok,
        correction_return=correction_return,
        original_gemini=original_gemini,
        gemini_queue_by_key=gemini_queue_by_key,
        correction_prompt_sha=prompt_sha,
        merged_path=candidate_path,
    )
    if sha_file(correction_zip) != audit.get("correction_package_sha256"):
        raise ValueError("Grok correction package SHA mismatch")
    gemini_rows = _load_jsonl(original_gemini)
    grok_rows = _load_jsonl(candidate_path)
    gemini = _index_submission(gemini_rows, set(expected), "gemini_web", manifest, gemini_queue_by_key)
    grok = _index_submission(grok_rows, set(double_keys), "grok_cursor_ask", manifest, grok_queue_by_key)
    grok_keys = [row["row_key"] for row in grok_rows]
    gemini_keys = [row["row_key"] for row in gemini_rows]
    return {
        "ok": True,
        "batch_id": batch_id,
        "n_gemini": len(gemini),
        "n_grok": len(grok),
        "n_revised": len(audit.get("revised_row_keys") or []),
        "n_retained": len(audit.get("retained_row_keys") or []),
        "n_chatgpt": 0,
        "duplicate_row_key": (len(gemini_keys) - len(set(gemini_keys))) + (len(grok_keys) - len(set(grok_keys))),
        "missing_row_key": len(set(expected) - set(gemini_keys)) + len(set(double_keys) - set(grok_keys)),
        "formal_prompt_sha256": {
            "gemini_web": (manifest.get("prompt_sha256") or {}).get("gemini_web"),
            "grok_cursor_ask": (manifest.get("prompt_sha256") or {}).get("grok_cursor_ask"),
        },
        "queue_sha256": {
            "gemini_web": sha_file(gemini_queue),
            "grok_cursor_ask": sha_file(grok_queue),
        },
        "candidate_sha256": sha_file(candidate_path),
        "original_submission_sha256": audit.get("original_submission_sha256"),
        "correction_return_sha256": audit.get("correction_return_sha256"),
        "correction_prompt_sha256": audit.get("correction_prompt_sha256"),
        "correction_package_sha256": audit.get("correction_package_sha256"),
        "merge_audit_sha256": sha_file(Path(merge_audit_root) / "merge_audit.json"),
        "merge_manifest_sha256": sha_file(Path(merge_audit_root) / "merge_manifest.json"),
        "submitted_at_preserved": all(
            merged.get("submitted_at") == original.get("submitted_at")
            for original, merged in zip(_load_jsonl(original_grok), grok_rows)
        ),
        "chatgpt_packet_present": (inbox / "chatgpt_packet.jsonl").is_file(),
        "inbox_gemini_present": (inbox / "gemini.jsonl").is_file(),
        "inbox_grok_present": (inbox / "grok.jsonl").is_file(),
        "run_dir": str(Path(run_dir)),
    }
