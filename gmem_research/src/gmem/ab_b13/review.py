"""File-transport AI review of predictions only (§4–§6). This module never calls a model."""

from __future__ import annotations

import hashlib
import hmac
import json
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

from gmem.ab_b13 import fixtures
from gmem.ab_b13.freeze import key_path
from gmem.ab_b13.util import Hold, Wait, atomic_write, canonical, csha, now, read_json, read_jsonl, require, sha_bytes, sha_file, write_json, write_jsonl

PROTOCOL = "ab-output-ai-v11"
ROLES = ("primary", "secondary", "arbiter")
STATES = ("SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTED", "NO_CONTENT", "UNCERTAIN")
KEPT = ("NONE", "DUPLICATE", "CONFLICT", "UNCERTAIN")
CONTENT = ("MATCH", "PARTIAL", "CONFLICT", "OTHER", "UNCERTAIN")
META = ("OK", "BAD", "UNKNOWN", "NA")
PAIR = ("DISTINCT", "DUPLICATE", "CONFLICT", "UNCERTAIN", "NA")
MAX_INPUT_TOKENS = 24000
MAX_OUTPUT_TOKENS = 8192
CHUNK_SOURCES = 4
BUDGET = {"CAL": 6, "B": 64}
REGISTRY_KEYS = ("role", "reviewer_id", "platform", "model_family", "model_label", "version", "sampling", "channel_confirmed")
TRANSPORT_KEYS = ("reviewer_id", "model_label", "session_id", "received_at", "packet_id", "attempt")


def _str_enum(values):
    return {"type": "string", "enum": list(values)}


ANSWER_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object", "additionalProperties": False, "required": ["protocol", "packet_id", "cases"],
    "properties": {
        "protocol": {"const": PROTOCOL},
        "packet_id": {"type": "string"},
        "cases": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["case_id", "reviews"],
            "properties": {"case_id": {"type": "string"}, "reviews": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["cid", "slots", "pairs"],
                "properties": {
                    "cid": {"type": "string"},
                    "slots": {"type": "array", "items": {
                        "type": "object", "additionalProperties": False, "required": ["i", "state", "e", "kept", "links", "why"],
                        "properties": {
                            "i": {"type": "integer"}, "state": _str_enum(STATES),
                            "e": {"type": "array", "maxItems": 3, "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}}},
                            "kept": _str_enum(KEPT),
                            "links": {"type": "array", "items": {"type": "array", "minItems": 3, "maxItems": 3, "prefixItems": [_str_enum(CONTENT), _str_enum(META), _str_enum(META)]}},
                            "why": {"type": "string", "minLength": 1, "maxLength": 36},
                        }}},
                    "pairs": {"type": "array", "items": {"type": "array", "minItems": 3, "maxItems": 3, "prefixItems": [{"type": "integer"}, {"type": "integer"}, _str_enum(PAIR)]}},
                }}}},
        }},
    },
}


# -- parsing and validation ------------------------------------------------------
def strict_json(text: str):
    def pairs(items):
        keys = [k for k, _ in items]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate key")
        return dict(items)

    def constant(_value):
        raise ValueError("NaN or Infinity")

    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def looks_truncated(text: str) -> bool:
    stripped = text.rstrip()
    return not stripped or not stripped.endswith("}")


def _punct_only(text: str) -> bool:
    return all(c.isspace() or unicodedata.category(c).startswith(("P", "S")) for c in text)


def quote_sources(case: dict) -> dict:
    out = {}
    for i, item in enumerate(case["O"]):
        out[f"O:{i}"] = [x for x in item if isinstance(x, str)]
    for name in ("H", "N"):
        for i, turn in enumerate(case[name]):
            out[f"{name}:{i}"] = [turn[1]]
    return out


def locate_quote(case: dict, ref: str, quote: str) -> dict | None:
    fields = quote_sources(case).get(ref)
    if fields is None:
        return None
    for index, text in enumerate(fields):
        begin = text.find(quote)
        if begin >= 0:
            count = sum(1 for k in range(len(text)) if text.startswith(quote, k))
            return {"field": index, "begin": begin, "end": begin + len(quote), "occurrences": count}
    return None


def validate_answer(answer, packet_input: dict) -> list[dict]:
    """Mechanical checks only; they never suggest a semantic answer."""
    import jsonschema

    errors: list[dict] = []

    def err(pointer, code, message):
        errors.append({"packet_id": packet_input["packet_id"], "pointer": pointer, "code": code, "message": message})

    validator = jsonschema.Draft202012Validator(ANSWER_SCHEMA)
    for problem in validator.iter_errors(answer):
        err("/" + "/".join(str(p) for p in problem.absolute_path), "SCHEMA", problem.message[:200])
    if errors:
        return errors

    def walk_types(value, pointer):
        if isinstance(value, dict):
            for k, v in value.items():
                walk_types(v, f"{pointer}/{k}")
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk_types(v, f"{pointer}/{i}")
        elif isinstance(value, bool):
            err(pointer, "TYPE", "boolean where integer or string expected")

    walk_types(answer, "")
    if answer["packet_id"] != packet_input["packet_id"]:
        err("/packet_id", "PACKET_ID", "packet_id differs from the request")
    if [c["case_id"] for c in answer["cases"]] != [c["case_id"] for c in packet_input["cases"]]:
        err("/cases", "CASES", "case ids or order differ")
        return errors
    for ci, (case_answer, case) in enumerate(zip(answer["cases"], packet_input["cases"])):
        base = f"/cases/{ci}/reviews"
        if [r["cid"] for r in case_answer["reviews"]] != [c["cid"] for c in case["candidates"]]:
            err(base, "CIDS", "candidate ids or order differ")
            continue
        drop = set(case["drop"])
        retained = [i for i in range(len(case["O"])) if i not in drop]
        for ri, (review, candidate) in enumerate(zip(case_answer["reviews"], case["candidates"])):
            items = candidate["items"]
            path = f"{base}/{ri}"
            if [s["i"] for s in review["slots"]] != list(range(len(items))):
                err(f"{path}/slots", "SLOTS", "slot indices must be 0..n-1 in order")
                continue
            empty = set()
            for si, (slot, item) in enumerate(zip(review["slots"], items)):
                sp = f"{path}/slots/{si}"
                state, links = slot["state"], slot["links"]
                if len(links) != len(case["G"]):
                    err(f"{sp}/links", "LINK_COUNT", f"links length must equal {len(case['G'])}")
                if not item[0].strip() and state != "NO_CONTENT":
                    err(f"{sp}/state", "BLANK_VALUE", "a blank value slot must be NO_CONTENT")
                if state == "NO_CONTENT":
                    empty.add(si)
                    if any(link != ["OTHER", "NA", "NA"] for link in links):
                        err(f"{sp}/links", "NO_CONTENT_LINKS", "no-content slot links must be OTHER/NA/NA")
                    if slot["kept"] != "NONE":
                        err(f"{sp}/kept", "NO_CONTENT_KEPT", "no-content slot kept must be NONE")
                if not retained and slot["kept"] != "NONE":
                    err(f"{sp}/kept", "NO_RETAINED", "there are no retained items")
                for li, (content, label, scope) in enumerate(links):
                    if content == "OTHER" and (label, scope) != ("NA", "NA"):
                        err(f"{sp}/links/{li}", "OTHER_META", "OTHER requires NA metadata")
                    if content != "OTHER" and "NA" in (label, scope):
                        err(f"{sp}/links/{li}", "NA_META", "NA only allowed with OTHER")
                if state in ("SUPPORTED", "PARTIAL", "CONTRADICTED") and not slot["e"]:
                    err(f"{sp}/e", "EVIDENCE_REQUIRED", "this state needs at least one quote")
                if state in ("UNSUPPORTED", "NO_CONTENT") and slot["e"]:
                    err(f"{sp}/e", "EVIDENCE_FORBIDDEN", "this state takes no quote")
                for qi, (ref, quote) in enumerate(slot["e"]):
                    if not 1 <= len(quote) <= 64 or _punct_only(quote) or locate_quote(case, ref, quote) is None:
                        err(f"{sp}/e/{qi}", "QUOTE", "quote is not a verbatim span of the referenced field")
            expected_pairs = [[i, j] for i in range(len(items)) for j in range(i + 1, len(items))]
            if [p[:2] for p in review["pairs"]] != expected_pairs:
                err(f"{path}/pairs", "PAIRS", "pairs must list every i<j in order")
                continue
            for pi, (i, j, kind) in enumerate(review["pairs"]):
                if (i in empty or j in empty) != (kind == "NA"):
                    err(f"{path}/pairs/{pi}", "PAIR_NA", "NA exactly for pairs involving a no-content slot")
    return errors


def changed_outside_errors(original, repaired, pointers: list[str], path: str = "") -> list[str]:
    """Leaf paths that differ although no error pointed at them (vote swapping)."""
    if any(path == p or path.startswith(p.rstrip("/") + "/") for p in pointers):
        return []
    if type(original) is not type(repaired):
        return [path]
    if isinstance(original, dict):
        out = []
        for key in set(original) | set(repaired):
            if key not in original or key not in repaired:
                out.append(f"{path}/{key}")
            else:
                out += changed_outside_errors(original[key], repaired[key], pointers, f"{path}/{key}")
        return [p for p in out if not any(p == q or p.startswith(q.rstrip("/") + "/") for q in pointers)]
    if isinstance(original, list):
        if len(original) != len(repaired):
            return [path]
        out = []
        for i, (a, b) in enumerate(zip(original, repaired)):
            out += changed_outside_errors(a, b, pointers, f"{path}/{i}")
        return out
    return [] if original == repaired else [path]


# -- anonymisation, rendering and packing ----------------------------------------
def master_key(ctx) -> bytes:
    path = key_path(ctx.cfg["run"])
    check = path.with_suffix(".check")
    require(path.is_file() and check.is_file() and sha_bytes(path.read_bytes()) == read_json(check)["sha256"], "HOLD_REVIEW", "anonymisation key lost")
    return path.read_bytes()


def anon(key: bytes, phase: str, role: str, kind: str, local_key) -> str:
    return hmac.new(key, canonical([phase, role, kind, local_key]), hashlib.sha256).digest()[:16].hex()


def prompt_text(ctx, name: str) -> str:
    return (ctx.package / "prompts" / "ab" / f"{name}.txt").read_bytes().decode("utf-8")


def compact(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def render_request(ctx, role: str, input_obj: dict) -> str:
    parts = [prompt_text(ctx, role).rstrip("\n"), prompt_text(ctx, "common").rstrip("\n"), "INPUT_JSON", compact(input_obj)]
    return "\n\n".join(parts) + "\n"


def estimate_output(cases: list[dict]) -> int:
    total = 128
    for case in cases:
        total += 64
        for cand in case["candidates"]:
            n = len(cand["items"])
            total += 64 + n * (240 + 24 * n) + 20 * n * (n - 1) // 2
    return total


def case_payload(case: dict, case_id: str, candidates: list[dict]) -> dict:
    return {"case_id": case_id, "O": case["O"], "H": case["H"], "N": case["N"], "drop": case["drop"], "G": case["G"], "candidates": candidates}


def build_packets(ctx, phase: str, role: str, cases: list[dict], key: bytes, count_tokens, max_input=MAX_INPUT_TOKENS, max_output=MAX_OUTPUT_TOKENS, chunk=CHUNK_SOURCES, primary_order: dict | None = None) -> list[dict]:
    """``cases`` carry ``local_key`` and candidates with ``hash`` and ``items``."""
    prepared = []
    for case in cases:
        case_id = anon(key, phase, role, "case", case["local_key"])
        cands = []
        for cand in case["candidates"]:
            cands.append({"cid": anon(key, phase, role, "cid", [case["local_key"], cand["hash"]]), "hash": cand["hash"], "items": cand["items"]})
        cands.sort(key=lambda c: c["cid"])
        if role == "secondary" and len(cands) > 1 and primary_order is not None and [c["hash"] for c in cands] == primary_order.get(case["local_key"]):
            cands = cands[1:] + cands[:1]
        prepared.append({"case": case, "case_id": case_id, "candidates": cands})
    prepared.sort(key=lambda c: c["case_id"])

    def make(group):
        ids = [g["case_id"] for g in group]
        cids = [c["cid"] for g in group for c in g["candidates"]]
        packet_id = anon(key, phase, role, "packet", [ids, cids])
        input_obj = {"protocol": PROTOCOL, "packet_id": packet_id, "cases": [case_payload(g["case"], g["case_id"], [{"cid": c["cid"], "items": c["items"]} for c in g["candidates"]]) for g in group]}
        request = render_request(ctx, role, input_obj)
        return {
            "packet_id": packet_id, "role": role, "phase": phase, "input": input_obj, "request": request,
            "tokens": count_tokens(request), "estimated_output": estimate_output(input_obj["cases"]),
            "cases": [{"case_id": g["case_id"], "local_key": g["case"]["local_key"], "cids": {c["cid"]: c["hash"] for c in g["candidates"]}} for g in group],
        }

    def fits(packet):
        return packet["tokens"] <= max_input and packet["estimated_output"] <= max_output

    packets, current = [], []
    for entry in prepared:
        trial = current + [entry]
        if len(trial) <= chunk and fits(make(trial)):
            current = trial
            continue
        if current:
            packets.append(make(current))
            current = []
        if fits(make([entry])):
            current = [entry]
            continue
        piece: list = []
        for cand in entry["candidates"]:
            if fits(make([{**entry, "candidates": piece + [cand]}])):
                piece.append(cand)
                continue
            require(bool(piece), "HOLD_CONTEXT", "a single candidate does not fit")
            packets.append(make([{**entry, "candidates": piece}]))
            require(fits(make([{**entry, "candidates": [cand]}])), "HOLD_CONTEXT", "a single candidate does not fit")
            piece = [cand]
        if piece:
            packets.append(make([{**entry, "candidates": piece}]))
    if current:
        packets.append(make(current))
    return packets


def qwen_counter(ctx):
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(ctx.model_dir("ar")), local_files_only=True)
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False))


# -- candidate pool ---------------------------------------------------------------
def candidate_pool(ctx) -> dict:
    """Only candidates of the sealed run; exact de-duplication within each source."""
    seal = read_json(ctx.data / "pred" / "seal.json")
    gold = {r["request_id"]: r for r in read_jsonl(ctx.data / "score" / "gold.jsonl")}
    derived = {arm: {r["request_id"]: r for r in read_jsonl(ctx.data / "pred" / f"{arm}.jsonl")} for arm in seal["arms"]}
    for arm, info in seal["arms"].items():
        require(sha_file(ctx.data / "pred" / f"{arm}.jsonl") == info["derived_sha256"], "HOLD_DRIFT", f"{arm} predictions changed after seal")
    cases, mechanical = [], []
    for rid, record in gold.items():
        groups: dict = {}
        for arm, rows in derived.items():
            row = rows[rid]
            require(row["run_id"] == seal["run_id"] and row["endpoints_lock_sha256"] == seal["endpoints_lock_sha256"], "HOLD_IMPL", "foreign prediction")
            if row["legacy_valid"]:
                groups.setdefault(csha(row["parsed_items"]), {"items": row["parsed_items"], "arms": []})["arms"].append(arm)
        candidates = []
        for digest_, info in sorted(groups.items()):
            entry = {"hash": digest_, "items": info["items"], "arms": sorted(info["arms"])}
            if any(item[0].strip() for item in info["items"]):
                candidates.append(entry)
            else:
                mechanical.append({"group_key": record["group_key"], "request_id": rid, **entry})
        if candidates:
            cases.append({"local_key": record["group_key"], "request_id": rid, "group_key": record["group_key"], "O": record["O"], "H": record["H"], "N": record["N"], "drop": record["plan"]["drop"], "G": record["G"], "candidates": candidates})
    double = read_json(ctx.data / "maps" / "double_review.json")["group_keys"]
    return {"cases": cases, "mechanical": mechanical, "double": double, "arms": list(seal["arms"])}


def cal_cases() -> list[dict]:
    out = []
    for case in fixtures.CASES:
        out.append({"local_key": f"CAL-{case['name']}", "name": case["name"], "O": case["O"], "H": case["H"], "N": case["N"], "drop": case["drop"], "G": case["G"],
                    "candidates": [{"hash": csha([i, items]), "index": i, "items": items} for i, items in enumerate(case["candidates"])]})
    return out


# -- phase state and file transport ----------------------------------------------
def review_dir(ctx, phase: str) -> Path:
    return ctx.data / "review" / phase


def load_state(ctx, phase: str) -> dict:
    path = review_dir(ctx, phase) / "state.json"
    return read_json(path) if path.is_file() else {"phase": phase, "packets": {}, "transfers": [], "rounds": []}


def save_state(ctx, phase: str, st: dict) -> None:
    write_json(review_dir(ctx, phase) / "state.json", st)
    header = ["role", "packet_id", "attempt", "request_path", "request_sha256", "return_path", "transport_path", "status"]
    lines = ["\t".join(header)]
    for key in sorted(st["packets"]):
        p = st["packets"][key]
        lines.append("\t".join(str(p[h]) for h in header))
    atomic_write(review_dir(ctx, phase) / "dispatch.tsv", ("\n".join(lines) + "\n").encode("utf-8"))


def registry(ctx) -> dict:
    path = ctx.data / "review" / "registry_lock.json"
    require(path.is_file(), "HOLD_REVIEW", "reviewers are not registered")
    return read_json(path)


def registry_template() -> dict:
    return {"review_run": None, "reviewers": [{k: (role if k == "role" else None) for k in REGISTRY_KEYS} for role in ROLES]}


def register(ctx) -> dict:
    path = ctx.data / "reviewer_registry.json"
    if not path.is_file():
        write_json(ctx.data / "reviewer_registry.template.json", registry_template())
        raise Wait("WAIT_CHANNEL", "DATA/reviewer_registry.json is missing")
    data = strict_json(path.read_text(encoding="utf-8"))
    require(set(data) == {"review_run", "reviewers"} and isinstance(data["review_run"], str) and data["review_run"], "HOLD_REVIEW", "registry top level")
    require([r.get("role") for r in data["reviewers"]] == list(ROLES), "HOLD_REVIEW", "three roles in order")
    for r in data["reviewers"]:
        require(set(r) == set(REGISTRY_KEYS), "HOLD_REVIEW", "registry keys")
        for k in ("reviewer_id", "platform", "model_family", "model_label", "version"):
            require(isinstance(r[k], str) and r[k].strip() != "", "HOLD_REVIEW", f"{r['role']} {k} is empty")
        require(isinstance(r["sampling"], dict) or r["sampling"] == "NOT_EXPOSED", "HOLD_REVIEW", "sampling")
        require(r["channel_confirmed"] is True, "HOLD_REVIEW", f"{r['role']} channel not confirmed")
    families = [r["model_family"].strip().lower() for r in data["reviewers"]]
    require(len(set(families)) == 3, "HOLD_REVIEW", "one model family may hold only one role")
    lock = ctx.data / "review" / "registry_lock.json"
    if lock.is_file():
        require(read_json(lock) == data, "HOLD_REVIEW", "registry changed; a new review_run needs authorization")
    else:
        write_json(lock, data)
    return data


def used_transfers(st: dict) -> int:
    return len(st["transfers"])


def reserved_slots(st: dict) -> int:
    sent = {(t["role"], t["packet_id"], t["attempt"]) for t in st["transfers"]}
    return sum(1 for p in st["packets"].values() if p["status"] in ("READY_TO_SEND",) and (p["role"], p["packet_id"], p["attempt"]) not in sent)


def add_packet(ctx, phase: str, st: dict, packet: dict, attempt: int = 0, parent: str | None = None, request: str | None = None) -> None:
    root = review_dir(ctx, phase) / packet["role"]
    folder = root / "outbox" / packet["packet_id"]
    if attempt:
        folder = folder / "repair"
    atomic_write(folder / "role.txt", prompt_text(ctx, packet["role"]).encode("utf-8"))
    atomic_write(folder / "common.txt", prompt_text(ctx, "common").encode("utf-8"))
    atomic_write(folder / "input.json", compact(packet["input"]).encode("utf-8"))
    text = request if request is not None else packet["request"]
    atomic_write(folder / "request.txt", text.encode("utf-8"))
    inbox = root / "inbox" / packet["packet_id"] / ("repair" if attempt else "")
    inbox.mkdir(parents=True, exist_ok=True)
    key = f"{packet['role']}|{packet['packet_id']}|{attempt}"
    request_path = (folder / "request.txt").relative_to(ctx.root).as_posix()
    marker = text.index("INPUT_JSON") if "INPUT_JSON" in text else len(text)
    entry = {
        "role": packet["role"], "packet_id": packet["packet_id"], "attempt": attempt, "request_path": request_path,
        "request_sha256": sha_bytes(text.encode("utf-8")), "prompt_sha256": sha_bytes(text[:marker].encode("utf-8")),
        "input_sha256": sha_bytes(compact(packet["input"]).encode("utf-8")),
        "return_path": (inbox / "answer.raw.txt").relative_to(ctx.root).as_posix(), "transport_path": (inbox / "transport.json").relative_to(ctx.root).as_posix(),
        "status": "READY_TO_SEND", "cases": packet["cases"], "input": packet["input"], "parent": parent,
        "tokens": packet.get("tokens"), "estimated_output": packet.get("estimated_output"),
    }
    st["packets"][key] = entry
    manifest = {
        "phase": phase, "role": packet["role"], "review_run": registry(ctx)["review_run"], "packet_id": packet["packet_id"], "attempt": attempt,
        "cases": [[c["case_id"], list(c["cids"])] for c in packet["cases"]], "prompt_sha256": entry["prompt_sha256"], "input_sha256": entry["input_sha256"],
        "request_sha256": entry["request_sha256"], "source_lock_sha256": sha_file(ctx.lock("source")), "schema_sha256": csha(ANSWER_SCHEMA),
        "estimated_tokens": packet.get("tokens"), "parent": parent, "status": "READY_TO_SEND",
    }
    path = review_dir(ctx, phase) / "manifest.jsonl"
    write_jsonl(path, read_jsonl(path) + [manifest])


def check_budget(st: dict, phase: str, new: int) -> None:
    total = used_transfers(st) + reserved_slots(st) + new
    require(total <= BUDGET[phase], "HOLD_REVIEW_BUDGET", f"{phase}: {used_transfers(st)} used + {reserved_slots(st)} reserved + {new} new > {BUDGET[phase]}")


def plan(ctx, count_tokens=None) -> dict:
    pool = candidate_pool(ctx)
    write_json(ctx.data / "reviewer_registry.template.json", registry_template())
    workload = {"phase_budget": BUDGET, "reviewable_sources": len(pool["cases"]), "dedup_candidates": sum(len(c["candidates"]) for c in pool["cases"]),
                "mechanical_candidates": len(pool["mechanical"]), "double_review_sources": len(pool["double"]),
                "double_reviewable": sum(c["group_key"] in pool["double"] for c in pool["cases"]), "arms": pool["arms"]}
    if not pool["cases"]:
        workload["status"] = "NO_REVIEWABLE"
        write_json(ctx.data / "review" / "B" / "workload.json", workload)
        return workload
    key = master_key(ctx)
    count_tokens = count_tokens or qwen_counter(ctx)
    first = build_packets(ctx, "B", "primary", pool["cases"], key, count_tokens)
    order = {c["local_key"]: [h for h in c["cids"].values()] for p in first for c in p["cases"]}
    double = [c for c in pool["cases"] if c["group_key"] in pool["double"]]
    second = build_packets(ctx, "B", "secondary", double, key, count_tokens, primary_order=order)
    third = build_packets(ctx, "B", "arbiter", double, key, count_tokens)
    for name, packets in (("primary", first), ("secondary", second), ("arbiter_if_all_double", third)):
        workload[name] = {"first_packets": len(packets), "input_tokens": sorted(p["tokens"] for p in packets), "estimated_output": sorted(p["estimated_output"] for p in packets)}
    workload["CAL"] = {"first_packets": 3, "max_transfers": BUDGET["CAL"]}
    workload["B_minimum_transfers"] = len(first) + len(second)
    workload["B_worst_first_transfers"] = len(first) + len(second) + len(third)
    workload["status"] = "PLANNED"
    write_json(ctx.data / "review" / "B" / "workload.json", workload)
    return workload


def pack(ctx, phase: str, round_name: str | None = None, count_tokens=None) -> dict:
    require(phase in ("CAL", "B"), "HOLD_REVIEW", f"phase {phase} is not allowed")
    registry(ctx)
    st = load_state(ctx, phase)
    key = master_key(ctx)
    count_tokens = count_tokens or qwen_counter(ctx)
    if phase == "CAL":
        if "CAL" not in st["rounds"]:
            packets = []
            for role in ROLES:
                built = build_packets(ctx, "CAL", role, cal_cases(), key, count_tokens, chunk=len(fixtures.CASES))
                require(len(built) == 1, "HOLD_CAL", "calibration must fit in one packet")
                packets += built
            check_budget(st, "CAL", len(packets))
            write_json(review_dir(ctx, "CAL") / "key.json", {"critical": list(fixtures.CRITICAL), "pass_min": fixtures.PASS_MIN, "fixtures_sha256": csha(fixtures.CASES)})
            for packet in packets:
                add_packet(ctx, "CAL", st, packet)
            st["rounds"].append("CAL")
            save_state(ctx, "CAL", st)
    else:
        require(round_name in ("primary-secondary", "arbiter"), "HOLD_REVIEW", "round")
        cal = review_dir(ctx, "CAL") / "result.json"
        require(cal.is_file() and read_json(cal)["status"] == "CAL_PASS", "HOLD_CAL", "calibration has not passed")
        pool = candidate_pool(ctx)
        if not pool["cases"]:
            return {"status": "NO_REVIEWABLE"}
        if round_name == "primary-secondary" and round_name not in st["rounds"]:
            first = build_packets(ctx, "B", "primary", pool["cases"], key, count_tokens)
            order = {c["local_key"]: list(c["cids"].values()) for p in first for c in p["cases"]}
            double = [c for c in pool["cases"] if c["group_key"] in pool["double"]]
            second = build_packets(ctx, "B", "secondary", double, key, count_tokens, primary_order=order)
            check_budget(st, "B", len(first) + len(second))
            for packet in first + second:
                add_packet(ctx, "B", st, packet)
            st["rounds"].append(round_name)
            save_state(ctx, "B", st)
        if round_name == "arbiter" and round_name not in st["rounds"]:
            require("primary-secondary" in st["rounds"] and round_complete(st, ("primary", "secondary")), "HOLD_REVIEW", "R1/R2 not complete")
            selection = arbitration_selection(ctx, st, pool)
            write_json(review_dir(ctx, "B") / "arbitration.json", selection)
            chosen = [c for c in pool["cases"] if c["group_key"] in selection["all"]]
            packets = build_packets(ctx, "B", "arbiter", chosen, key, count_tokens) if chosen else []
            check_budget(st, "B", len(packets))
            for packet in packets:
                add_packet(ctx, "B", st, packet)
            st["rounds"].append(round_name)
            save_state(ctx, "B", st)
            if not packets:
                return {"status": "NO_ARBITRATION_REQUIRED"}
    waiting = [p for p in st["packets"].values() if p["status"] in ("READY_TO_SEND", "SENT")]
    return {"status": "WAIT" if waiting else "COMPLETE", "waiting": len(waiting), "dispatch": (review_dir(ctx, phase) / "dispatch.tsv").relative_to(ctx.root).as_posix()}


def round_complete(st: dict, roles) -> bool:
    mine = [p for p in st["packets"].values() if p["role"] in roles]
    return bool(mine) and all(p["status"] in ("RECEIVED", "SUPERSEDED") for p in mine) if mine else True


def sync(ctx, phase: str) -> dict:
    """Count real transfers from the operator's sent.tsv (idempotent; failures count too)."""
    st = load_state(ctx, phase)
    path = review_dir(ctx, phase) / "sent.tsv"
    require(path.is_file(), "HOLD_REVIEW", "sent.tsv is missing")
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    require(lines and lines[0].split("\t") == ["packet_id", "role", "attempt", "sent_at", "session_id"], "HOLD_REVIEW", "sent.tsv header")
    known = {(t["role"], t["packet_id"], t["attempt"]): t for t in st["transfers"]}
    sessions = {t["session_id"] for t in st["transfers"]} | {t["session_id"] for other in ("CAL", "B") if other != phase for t in load_state(ctx, other)["transfers"]}
    for line in lines[1:]:
        packet_id, role, attempt, sent_at, session_id = line.split("\t")
        attempt = int(attempt)
        key = (role, packet_id, attempt)
        state_key = f"{role}|{packet_id}|{attempt}"
        require(state_key in st["packets"], "HOLD_REVIEW", f"unknown packet {packet_id}")
        datetime.fromisoformat(sent_at)
        if key in known:
            require(known[key]["session_id"] == session_id, "HOLD_REVIEW", "same packet re-sent under another session")
            continue
        require(session_id not in sessions, "HOLD_REVIEW", "every packet needs its own session")
        entry = {"role": role, "packet_id": packet_id, "attempt": attempt, "sent_at": sent_at, "session_id": session_id}
        st["transfers"].append(entry)
        known[key] = entry
        sessions.add(session_id)
        if st["packets"][state_key]["status"] == "READY_TO_SEND":
            st["packets"][state_key]["status"] = "SENT"
    require(used_transfers(st) <= BUDGET[phase], "HOLD_REVIEW_BUDGET", "transfer budget exceeded")
    save_state(ctx, phase, st)
    return {"status": "SYNCED", "transfers": used_transfers(st)}


def _split_packet(ctx, phase: str, st: dict, entry: dict, key: bytes, count_tokens) -> None:
    cases = entry["input"]["cases"]
    if len(cases) > 1:
        half = (len(cases) + 1) // 2
        groups = [cases[:half], cases[half:]]
    else:
        cands = cases[0]["candidates"]
        require(phase != "CAL", "HOLD_CAL", "calibration packet truncated")
        require(len(cands) > 1, "HOLD_CONTEXT", "cannot split a single candidate")
        half = (len(cands) + 1) // 2
        groups = [[{**cases[0], "candidates": cands[:half]}], [{**cases[0], "candidates": cands[half:]}]]
    require(phase != "CAL", "HOLD_CAL", "calibration packet truncated")
    check_budget(st, phase, len(groups))
    mapping = {c["case_id"]: c for c in entry["cases"]}
    for group in groups:
        ids = [c["case_id"] for c in group]
        cids = [x["cid"] for c in group for x in c["candidates"]]
        packet_id = anon(key, phase, entry["role"], "packet", [ids, cids])
        input_obj = {"protocol": PROTOCOL, "packet_id": packet_id, "cases": group}
        packet = {"packet_id": packet_id, "role": entry["role"], "input": input_obj, "request": render_request(ctx, entry["role"], input_obj),
                  "cases": [{**mapping[c["case_id"]], "cids": {x["cid"]: mapping[c["case_id"]]["cids"][x["cid"]] for x in c["candidates"]}} for c in group]}
        packet["tokens"], packet["estimated_output"] = count_tokens(packet["request"]), estimate_output(group)
        add_packet(ctx, phase, st, packet, parent=entry["packet_id"])
    entry["status"] = "SUPERSEDED"


def repair_request(ctx, original_request: str, original_output: str, errors: list) -> str:
    parts = [prompt_text(ctx, "repair").rstrip("\n"), "ORIGINAL_REQUEST", json.dumps(original_request, ensure_ascii=False), "ORIGINAL_OUTPUT", json.dumps(original_output, ensure_ascii=False), "ERRORS", json.dumps(errors, ensure_ascii=False)]
    return "\n\n".join(parts) + "\n"


def import_returns(ctx, phase: str, count_tokens=None) -> dict:
    require(phase in ("CAL", "B"), "HOLD_REVIEW", "phase")
    reg = {r["role"]: r for r in registry(ctx)["reviewers"]}
    st = load_state(ctx, phase)
    key = master_key(ctx)
    missing, repairs = [], []
    session_of = {(t["role"], t["packet_id"], t["attempt"]): t["session_id"] for t in st["transfers"]}
    for state_key in sorted(st["packets"]):
        entry = st["packets"][state_key]
        if entry["status"] == "SUPERSEDED":
            continue
        answer_path, transport_path = ctx.root / entry["return_path"], ctx.root / entry["transport_path"]
        if entry["status"] == "RECEIVED":
            require(sha_file(answer_path) == entry["answer_raw_sha256"], "HOLD_REVIEW", "a received answer was overwritten")
            continue
        if not (answer_path.is_file() and transport_path.is_file()):
            missing.append(state_key)
            continue
        ident = (entry["role"], entry["packet_id"], entry["attempt"])
        require(ident in session_of, "HOLD_REVIEW", f"return without a recorded transfer: {entry['packet_id']}")
        transport = strict_json(transport_path.read_text(encoding="utf-8"))
        require(set(transport) == set(TRANSPORT_KEYS), "HOLD_REVIEW", "transport keys")
        require(transport["packet_id"] == entry["packet_id"] and type(transport["attempt"]) is int and transport["attempt"] == entry["attempt"], "HOLD_REVIEW", "transport packet/attempt")
        require(transport["session_id"] == session_of[ident], "HOLD_REVIEW", "session differs from sent.tsv")
        require(transport["reviewer_id"] == reg[entry["role"]]["reviewer_id"] and transport["model_label"] == reg[entry["role"]]["model_label"], "HOLD_REVIEW", "reviewer differs from registry")
        require(datetime.fromisoformat(transport["received_at"]).tzinfo is not None, "HOLD_REVIEW", "received_at needs a timezone")
        raw = answer_path.read_bytes()
        text = raw.decode("utf-8")
        answer = None
        try:
            answer = strict_json(text)
        except ValueError as exc:
            if looks_truncated(text):
                _split_packet(ctx, phase, st, entry, key, count_tokens or qwen_counter(ctx))
                repairs.append(state_key + " (truncated, split)")
                continue
            errors = [{"packet_id": entry["packet_id"], "pointer": "", "code": "JSON", "message": str(exc)[:200]}]
        else:
            if answer == {"error": "CANNOT_REPAIR"}:
                entry["status"] = "FAILED"
                save_state(ctx, phase, st)
                raise Hold("HOLD_REVIEW", f"{entry['packet_id']} cannot be repaired")
            errors = validate_answer(answer, entry["input"])
        if entry["attempt"] == 1:
            original = st["packets"][f"{entry['role']}|{entry['packet_id']}|0"]
            previous = original.get("parsed")
            if previous is not None and answer is not None:
                pointers = [e["pointer"] for e in original["errors"]]
                swapped = changed_outside_errors(previous, answer, pointers)
                require(not swapped, "HOLD_REVIEW", f"repair changed unreported votes: {swapped[:3]}")
        if errors:
            write_json(answer_path.parent / "errors.json", errors)
            require(entry["attempt"] == 0, "HOLD_REVIEW", f"{entry['packet_id']} failed again after repair")
            entry["errors"], entry["parsed"] = errors, answer
            entry["status"] = "REPAIR_REQUESTED"
            check_budget(st, phase, 1)
            original_request = (ctx.root / entry["request_path"]).read_text(encoding="utf-8")
            packet = {"packet_id": entry["packet_id"], "role": entry["role"], "input": entry["input"], "cases": entry["cases"]}
            add_packet(ctx, phase, st, packet, attempt=1, request=repair_request(ctx, original_request, text, errors))
            repairs.append(state_key)
            continue
        entry["status"] = "RECEIVED"
        entry["answer"] = answer
        entry["answer_raw_sha256"] = sha_bytes(raw)
        if entry["attempt"] == 1:
            st["packets"][f"{entry['role']}|{entry['packet_id']}|0"]["status"] = "SUPERSEDED"
        receipt = {
            "role": entry["role"], "phase": phase, "review_run": registry(ctx)["review_run"], "protocol": PROTOCOL, "packet_id": entry["packet_id"], "attempt": entry["attempt"],
            "prompt_sha256": entry["prompt_sha256"], "input_sha256": entry["input_sha256"], "answer_raw_sha256": entry["answer_raw_sha256"],
            "answer_canonical_sha256": csha(answer), "schema_sha256": csha(ANSWER_SCHEMA), "model_family": reg[entry["role"]]["model_family"],
            "human_signed": False, "status": "RECEIVED", "imported_at": now(),
        }
        write_json(answer_path.parent / "receipt.json", receipt)
    save_state(ctx, phase, st)
    pending = [k for k, p in st["packets"].items() if p["status"] in ("READY_TO_SEND", "SENT")]
    result = {"status": "WAIT_REPAIR" if repairs else "WAIT" if pending or missing else "COMPLETE", "pending": pending, "repairs": repairs}
    if phase == "CAL" and result["status"] == "COMPLETE":
        result["calibration"] = calibrate(ctx, st)
    return result


def votes_by_role(st: dict) -> dict:
    """role -> (local_key, candidate hash) -> review."""
    out: dict = {r: {} for r in ROLES}
    for entry in st["packets"].values():
        if entry["status"] != "RECEIVED":
            continue
        mapping = {c["case_id"]: c for c in entry["cases"]}
        for case in entry["answer"]["cases"]:
            info = mapping[case["case_id"]]
            for review in case["reviews"]:
                key = (info["local_key"], info["cids"][review["cid"]])
                require(key not in out[entry["role"]], "HOLD_REVIEW", "duplicate vote")
                out[entry["role"]][key] = review
    return out


def calibrate(ctx, st: dict) -> dict:
    index = {(f"CAL-{c['name']}", cand["hash"]): (c["name"], cand["index"]) for c in cal_cases() for cand in c["candidates"]}
    votes = votes_by_role(st)
    roles = {}
    for role in ROLES:
        mine = {index[k]: v for k, v in votes[role].items()}
        roles[role] = fixtures.judge(mine)
    status = "CAL_PASS" if all(r["pass"] for r in roles.values()) else "HOLD_CAL"
    result = {"status": status, "roles": roles}
    write_json(review_dir(ctx, "CAL") / "result.json", result)
    require(status == "CAL_PASS", "HOLD_CAL", "calibration failed")
    return result


# -- disagreement and arbitration ------------------------------------------------
def atoms(review: dict) -> dict:
    out = {}
    for slot in review["slots"]:
        i = slot["i"]
        out[("state", i)] = slot["state"]
        out[("kept", i)] = slot["kept"]
        for g, link in enumerate(slot["links"]):
            out[("link", i, g)] = tuple(link)
    for i, j, kind in review["pairs"]:
        out[("pair", i, j)] = kind
    return out


def has_uncertain(review: dict) -> bool:
    for value in atoms(review).values():
        parts = value if isinstance(value, tuple) else (value,)
        if "UNCERTAIN" in parts or "UNKNOWN" in parts:
            return True
    return False


def challenge_order(phase: str, group_key: str) -> bytes:
    return hashlib.sha256(f"ab11-challenge|{phase}|{group_key}".encode()).digest()


def arbitration_selection(ctx, st: dict, pool: dict) -> dict:
    votes = votes_by_role(st)
    disagreements, agreeing = [], []
    for case in pool["cases"]:
        g = case["group_key"]
        if g not in pool["double"]:
            continue
        differs = False
        for cand in case["candidates"]:
            a = votes["primary"].get((g, cand["hash"]))
            b = votes["secondary"].get((g, cand["hash"]))
            require(a is not None and b is not None, "HOLD_REVIEW", "double review incomplete")
            if atoms(a) != atoms(b) or has_uncertain(a) or has_uncertain(b):
                differs = True
        (disagreements if differs else agreeing).append(g)
    challenge = sorted(agreeing, key=lambda g: (challenge_order("B", g), g))[:2]
    return {"disagreement": disagreements, "challenge": challenge, "all": disagreements + challenge}


def review_lock(ctx) -> dict:
    return {
        "protocol": PROTOCOL, "roles": {"primary": "grok_cursor_ask", "secondary": "gemini_web", "arbiter": "chatgpt_web"},
        "prompts": {n: sha_file(ctx.package / "prompts" / "ab" / f"{n}.txt") for n in ("primary", "secondary", "arbiter", "common", "repair")},
        "answer_schema_sha256": csha(ANSWER_SCHEMA), "fixtures_sha256": csha(fixtures.CASES),
        "salts": {"double": "ab11-r2|", "eval_order": "ab11-eval|", "challenge": "ab11-challenge|"},
        "budget": BUDGET, "limits": {"input_tokens": MAX_INPUT_TOKENS, "output_tokens": MAX_OUTPUT_TOKENS, "chunk_sources": CHUNK_SOURCES, "repairs": 1, "challenge": 2, "double_sources": 16},
        "calibration": {"pass_min": fixtures.PASS_MIN, "critical": list(fixtures.CRITICAL)},
        "reliability": {"state_agreement": 0.80, "positive_agreement": 0.70, "min_double": 12, "min_positive_union": 10, "core_unresolved": 0.10, "sensitivity_sign": 0.10, "sensitivity_abs": 0.20},
    }
