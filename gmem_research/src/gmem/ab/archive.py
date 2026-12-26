"""Archive verification and request reconciliation. Only allowed after the panel is locked."""

from __future__ import annotations

import json

from gmem.ab import isolation
from gmem.ab.panel import SCHEMA, require
from gmem.ab.provenance import git, git_blob_id, sha256_bytes
from gmem.experiment.h_explore_eval_generate import apply_plan
from gmem.state.schema_v3 import plan_and_new

PRIVILEGED = {"bytes": 243641, "lines": 414, "blob": "309d25d2d216879f0ebbaca937e7470e8562283b"}
SHARDS = {"privileged_ar.jsonl": (97880, 138), "privileged_illada.jsonl": (145761, 276)}
# label: (file key, arm, method, expected requests, parseable, all value/label non-blank)
METHODS = {
    "ARCH-AR": ("privileged", "ar_v3", "OA", 57, 57, 57),
    "OLD-J": ("privileged", "illada_v3", "ODJ", 57, 7, 7),
    "OLD-S": ("privileged", "illada_v3", "ODS", 57, 0, 0),
    "DFA-J": ("dingo", "illada_v3", "ODJ", 57, 57, 33),
    "DFA-S": ("dingo", "illada_v3", "ODS", 57, 57, 39),
}


def _read_checked(ctx, relative: str, *, allow_git_show: bool = False) -> tuple[bytes, dict]:
    """Read one archived file as bytes and compare it with the baseline commit.

    Only the two shards may fall back to the fixed commit (§2.1 step 2).
    """
    path = ctx.raw / relative
    record = {"path": path.relative_to(ctx.root).as_posix(), "base_path": f"private_reviews/{ctx.cfg['historic_run']}/{relative}"}
    spec = f"{ctx.cfg['base_commit']}:{record['base_path']}"
    base_blob = git(ctx.root, "rev-parse", spec)
    if path.is_file():
        isolation.allow(path)
        data = path.read_bytes()
        record["origin"] = "worktree"
    else:
        require(allow_git_show, f"{record['path']} is missing; it is not rebuilt or substituted")
        data = git(ctx.root, "show", spec, binary=True)
        record["origin"] = "git show"
    record.update({"bytes": len(data), "lines": data.count(b"\n"), "sha256": sha256_bytes(data), "blob": git_blob_id(data), "base_blob": base_blob})
    require(record["blob"] == base_blob, f"{record['path']} differs from the baseline blob")
    return data, record


def parse_request(row: dict, old_items: list) -> tuple[bool, bool]:
    """(parseable, all value and label non-blank) from the archived parsed field."""
    parsed, plan = row.get("parsed"), row.get("plan")
    ok = bool(row.get("valid")) and isinstance(parsed, list) and all(
        isinstance(x, list) and len(x) == 3 and isinstance(x[0], str) and isinstance(x[1], str) and x[0] and x[1] and (x[2] is None or isinstance(x[2], str))
        for x in parsed
    )
    if ok:
        pred, err = apply_plan(old_items, plan, parsed, SCHEMA)
        ok = err is None and pred is not None
    nonblank = ok and all(x[0].strip() and x[1].strip() for x in parsed)
    return ok, bool(nonblank)


def audit_archive(ctx, eval_sources: list[dict], gold: dict, e_plus: list[str]) -> tuple[dict, list[dict]]:
    data, privileged = _read_checked(ctx, "evaluation/privileged_predictions.jsonl")
    require(privileged["sha256"] == ctx.cfg["source_hashes"]["privileged_predictions"], "privileged predictions SHA256 differs")
    require(privileged["blob"] == PRIVILEGED["blob"] and privileged["bytes"] == PRIVILEGED["bytes"] and privileged["lines"] == PRIVILEGED["lines"], "privileged predictions identity differs")
    shards = {}
    pieces = []
    for name, (size, lines) in SHARDS.items():
        piece, record = _read_checked(ctx, f"evaluation/{name}", allow_git_show=True)
        require(record["bytes"] == size and record["lines"] == lines, f"{name} size or line count differs")
        shards[name] = record
        pieces.append(piece)
    require(b"".join(pieces) == data, "AR shard followed by iLLaDA shard does not equal the merged original")
    dingo_data, dingo = _read_checked(ctx, "dingo_hfill_v1/predictions_illada_v3.jsonl")

    rows = {
        "privileged": [json.loads(line) for line in data.split(b"\n") if line.strip()],
        "dingo": [json.loads(line) for line in dingo_data.split(b"\n") if line.strip()],
    }
    sources = {s["uid"]: s for s in eval_sources}
    pstar = {}
    for uid in e_plus:
        plan, _new = plan_and_new(sources[uid]["old_items"], gold[uid]["items"], SCHEMA)
        pstar[uid] = {"drop": list(plan["drop"]), "n": int(plan["n"])}
    wanted = set(e_plus)
    requests, summary, problems = [], {}, []
    for label, (file_key, arm, method, exp_n, exp_parse, exp_nonblank) in METHODS.items():
        selected = [r for r in rows[file_key] if r.get("privileged") is True and r.get("arm") == arm and r.get("method") == method and r.get("schema") == SCHEMA and r.get("uid") in wanted]
        seen = {}
        for r in selected:
            if r["uid"] in seen:
                problems.append(f"{label}: duplicate request {r['uid']}")
            seen[r["uid"]] = r
        missing = wanted - set(seen)
        if missing:
            problems.append(f"{label}: {len(missing)} requests missing")
        n_parse = n_nonblank = 0
        for uid in e_plus:
            r = seen.get(uid)
            if r is None:
                continue
            if r.get("skip") is not False:
                problems.append(f"{label}: skip flag for {uid}")
            if r.get("plan") != pstar[uid]:
                problems.append(f"{label}: plan differs from P* for {uid}")
            if r.get("group_key") != sources[uid]["group_key"]:
                problems.append(f"{label}: group_key differs for {uid}")
            parseable, nonblank = parse_request(r, sources[uid]["old_items"])
            n_parse += parseable
            n_nonblank += nonblank
            requests.append({"method_label": label, "uid": uid, "group_key": r["group_key"], "arm": arm, "method": method, "schema": SCHEMA, "n": pstar[uid]["n"], "parseable": parseable, "all_nonblank": nonblank, "error_code": r.get("error_code")})
        summary[label] = {"requests": len(seen), "parseable": n_parse, "all_nonblank": n_nonblank, "expected": [exp_n, exp_parse, exp_nonblank]}
        if [len(seen), n_parse, n_nonblank] != [exp_n, exp_parse, exp_nonblank]:
            problems.append(f"{label}: observed {[len(seen), n_parse, n_nonblank]} differs from expected {[exp_n, exp_parse, exp_nonblank]}")
    total = sum(v["requests"] for v in summary.values())
    parsed_total = sum(v["parseable"] for v in summary.values())
    report = {
        "status": "HOLD_DATA" if problems else "ARCHIVE_OK",
        "problems": problems[:50],
        "privileged_predictions": privileged,
        "shards": shards,
        "shards_concat_equal": True,
        "dingo": dingo,
        "methods": summary,
        "totals": {"requests": total, "parseable": parsed_total, "not_executable": total - parsed_total},
        "note": "archive reconciliation only; this is not the A2 output review",
    }
    return report, requests
