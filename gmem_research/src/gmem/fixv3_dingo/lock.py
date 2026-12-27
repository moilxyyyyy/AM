"""Parent hashes, read-only parent snapshot, canvases, baseline anchors and the freeze locks."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from types import SimpleNamespace

from gmem.fixv3_dingo import BASE_COMMIT, PARENT_RUN_ID
from gmem.fixv3_dingo.util import csha, git, read_json, read_jsonl, require, sha_file, write_json, write_jsonl

B, T, V = "gmem_research/runs/ab_maskfix_b13", "experiment_artifacts/ab_maskfix_b13", "gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1"
LOCKED = {
    "gmem_research/audits/ab_maskfix_b13/prediction_release_01/manifest.sha256": "2f586acedbd79cb487634390b055876001ad26590545958dee7607f35e8b0459",
    f"{B}/freeze.json": "172964c6fe5a4f58e1a3d6e6ad188b21da7dd3c679224c9e7a4296b4222ae0ea",
    f"{B}/locks/endpoints.json": "2186d859c816714f7518e722a576db209a5fe06b95c9772cea4f3d2462695d9b",
    f"{B}/env/model_fingerprints.json": "2cedfb3b0cf14accecdb76912e422111a3247a1ac6657cf307dee6a2c2408dfb",
    f"{B}/status.json": "3e3bba03c4196c712be1031a0324108e858ff08f651c4ef1ed607b70722b4605",
    f"{B}/decision.json": "2a9a159cfa0b34f83ece04670b3f425ae3eaf48b6666e8e7daa5dbf9f4f150db",
    f"{B}/structural.json": "f9666b898d55a77313481a03a791a6acdb6bd350997736afc013657e73b336b1",
    f"{T}/infer/inputs.jsonl": "7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0",
    f"{T}/score/gold.jsonl": "8a46a1d53d1916d67b9f6fae2339d0c3499eb80b0d29b3201b709efa0d28b79c",
    f"{T}/pred/seal.json": "11b1d5c0dc03ab4c1455f4284be9b1abeb3fc912ec1ce3a18fca46c7e236adc8",
    f"{T}/pred/raw/FIX-J.jsonl": "19424a3c1a10042bbb4ac25f273a12ce199ff8ab0c307af8a30433851083881f",
    f"{T}/pred/FIX-J.jsonl": "8cb0e809d23c7f0f74e521c7bc4d3245d1ff3036b3487623ef20d6720bd38302",
    f"{T}/pred/raw/AR.jsonl": "6872025376517d7d3234b4048e9f1cf6e27a489b0036f911bf7f07b347bb2eb4",
    f"{T}/pred/AR.jsonl": "28b16558a84b7ce6fa0c1e961f3edceec2dc12d84c5f0327116060229eca4c86",
    f"{T}/train/FIX/ADAPTER_OK.json": "1707f263563ee8779725515c613f2b448cc481b898ee3104b24505bafb84903d",
    f"{T}/train/FIX/adapter/adapter_config.json": "f3ba2546e86867099abadd30d89515bc2945cb466522997b0c285dac59425ef6",
    f"{T}/train/FIX/adapter/adapter_model.safetensors": "ca9ba3692a67067714b1fa6f4bb00196ebc8a1e05b7ead865ea923093732aa5b",
    f"{V}/dingo_fill.py": "840b09f84df0085135cec4f8b9572797ed5795d4540e55d03de2989b122ad7ed",
    f"{V}/schema_regex.json": "3ffbde4c664eee704e4c6e539e5f421684977e5789b0df38867b92b4e92e0472",
    f"{V}/vendor/DINGO/src/models/constrained_decode.py": "497a98d76aac72186ce99533a93a6720a1ca4b4959ae7af42eaa2b09a938481c",
    f"{V}/vendor/DINGO/src/dfa.py": "556a3a4091d382e7e98bb4b428f0ea6c761c9583ea578591a896ccaa33c6d818",
}
FIX_TENSORS = "b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57"
CANVAS_TOTAL, CANVAS_MAX = 230398, 7485
N_DIST = {1: 1, 2: 51, 3: 4, 4: 1}
# §6.3 anchors: item_ok slots, legacy groups, S, strict slots, V, U, F, reference intersection (numerators).
ANCHORS = {
    "FIX-J": (30, 7, 7, 14, 13, 13, 6, 1),
    "CLOSE": (98, 44, 44, 92, 89, 85, 37, 1),
    "CLOSE_REGEX": (89, 39, 39, 81, 78, 75, 33, 1),
    "AR": (119, 57, 57, 119, 117, 115, 53, 1),
}
STRATA = {"A": 30, "B": 50, "C": 18, "D": 3, "E": 18, "E17": 17}
FIRST_REVEALS = 181


def check_base(ctx) -> dict:
    require(git(ctx.root, "branch", "--show-current").strip() == "h-explore-s-assumed-v1", "HOLD_PARENT", "branch")
    head = git(ctx.root, "rev-parse", "HEAD").strip()
    require(git(ctx.root, "merge-base", BASE_COMMIT, head).strip() == BASE_COMMIT, "HOLD_PARENT", "BASE is not an ancestor")
    return {"head": head, "base": BASE_COMMIT}


def check_locked(ctx) -> dict:
    out = {}
    for rel, want in LOCKED.items():
        p = ctx.root / rel
        got = sha_file(p) if p.is_file() else None
        out[rel] = got
        require(got == want, "HOLD_PARENT", f"locked file differs: {rel}")
    manifest = ctx.root / "gmem_research/audits/ab_maskfix_b13/prediction_release_01/manifest.sha256"
    entries = [line.split("  ", 1) for line in manifest.read_text(encoding="utf-8").splitlines() if line]
    require(len(entries) == 28, "HOLD_PARENT", "release manifest entry count")
    for digest, rel in entries:
        require(sha_file(ctx.root / rel) == digest, "HOLD_PARENT", f"release file differs: {rel}")
    return out


def check_cross(ctx) -> dict:
    """Cross-check the B13 records that the locked files reference."""
    freeze = read_json(ctx.b / "freeze.json")
    require(freeze["eval"]["inputs_sha256"] == LOCKED[f"{T}/infer/inputs.jsonl"] and freeze["eval"]["gold_sha256"] == LOCKED[f"{T}/score/gold.jsonl"], "HOLD_PARENT", "freeze eval hashes")
    for name, digest in freeze["lock_sha256"].items():
        require(sha_file(ctx.b / "locks" / f"{name}.json") == digest, "HOLD_PARENT", f"B13 lock {name}")
    code = read_json(ctx.b / "locks" / "code.json")["files"]
    for rel, info in code.items():
        p = ctx.root / rel
        mode = "100755" if os.access(p, os.X_OK) else "100644"
        require(p.is_file() and sha_file(p) == info["sha256"] and mode == info["mode"], "HOLD_PARENT", f"B13 code lock {rel}")
    seal = read_json(ctx.t / "pred" / "seal.json")
    for arm in ("FIX-J", "AR"):
        require(sha_file(ctx.t / "pred" / "raw" / f"{arm}.jsonl") == seal["arms"][arm]["raw_sha256"] and sha_file(ctx.t / "pred" / f"{arm}.jsonl") == seal["arms"][arm]["derived_sha256"], "HOLD_PARENT", f"seal {arm}")
    ep = read_json(ctx.b / "locks" / "endpoints.json")["endpoints"]["FIX"]
    ok = read_json(ctx.t / "train" / "FIX" / "ADAPTER_OK.json")
    require(ep["adapter_model_sha256"] == ok["adapter_model_sha256"] == LOCKED[f"{T}/train/FIX/adapter/adapter_model.safetensors"], "HOLD_PARENT", "FIX endpoint file")
    require(ep["tensors_digest"] == FIX_TENSORS, "HOLD_PARENT", "FIX tensor digest")
    folder = ctx.t / "train" / "FIX"
    require(sha_file(folder / "summary.json") == ok["summary_sha256"] and sha_file(folder / "provenance.json") == ok["provenance_sha256"], "HOLD_PARENT", "ADAPTER_OK references")
    checks = read_json(folder / "summary.json")["checks"]
    require(checks["steps_174"] is True and checks["reload"] is True, "HOLD_PARENT", "FIX summary checks")
    prov = read_json(folder / "provenance.json")
    for name, digest in prov["adapter_files"].items():
        require(sha_file(folder / "adapter" / name) == digest, "HOLD_PARENT", f"adapter file {name}")
    require(prov["endpoint_tensors_digest"] == FIX_TENSORS, "HOLD_PARENT", "provenance tensor digest")
    require(seal["run_id"] == PARENT_RUN_ID and read_json(ctx.b / "run.json")["run_id"] == PARENT_RUN_ID, "HOLD_PARENT", "parent run id")
    status, decision = read_json(ctx.b / "status.json"), read_json(ctx.b / "decision.json")
    require(status["execution"] == "WAIT_CHANNEL" and decision["execution"] == "WAIT_REVIEW", "HOLD_PARENT", "B13 state changed")
    return {"code_files": len(code), "fix_adapter_sha256": ep["adapter_model_sha256"]}


def check_models(ctx) -> dict:
    locked = read_json(ctx.b / "env" / "model_fingerprints.json")["files"]
    out = {}
    for role, folder in (("illada", ctx.model), ("ar", ctx.qwen)):
        observed = {p.name: {"size": p.stat().st_size, "sha256": sha_file(p)} for p in sorted(Path(folder).iterdir()) if p.is_file()}
        require(observed == locked[role], "HOLD_ENV", f"{role} model directory differs from the B13 fingerprint")
        out[role] = len(observed)
    return out


def snapshot(ctx) -> dict:
    """Read-only inventory of every file under B and T (bytes are hashed, never interpreted)."""
    files = {}
    for base in (ctx.b, ctx.t):
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            for name in sorted(dirnames + filenames):
                p = Path(dirpath) / name
                st = os.lstat(p)
                rel = p.relative_to(ctx.root).as_posix()
                if stat.S_ISLNK(st.st_mode):
                    target = os.readlink(p)
                    require(Path(os.path.realpath(p)).is_relative_to(ctx.root), "HOLD_PARENT", f"link leaves the repository: {rel}")
                    files[rel] = {"type": "link", "target": target, "mode": oct(st.st_mode & 0o7777)}
                elif stat.S_ISREG(st.st_mode):
                    files[rel] = {"type": "file", "size": st.st_size, "mode": oct(st.st_mode & 0o7777), "mtime_ns": st.st_mtime_ns, "sha256": sha_file(p)}
    return files


def snapshot_diff(before: dict, after: dict) -> dict:
    changed = sorted(k for k in set(before) & set(after) if before[k] != after[k])
    return {"added": sorted(set(after) - set(before)), "removed": sorted(set(before) - set(after)), "changed": changed}


def inputs(ctx) -> list[dict]:
    rows = read_jsonl(ctx.t / "infer" / "inputs.jsonl")
    require(len(rows) == 57 and len({r["request_id"] for r in rows}) == 57, "HOLD_PARENT", "blind inputs count or uniqueness")
    dist: dict = {}
    for r in rows:
        require(set(r) == {"request_id", "O", "H", "N", "plan"} and set(r["plan"]) == {"drop", "n"}, "HOLD_PARENT", "blind input keys")
        drop, n = r["plan"]["drop"], r["plan"]["n"]
        require(type(n) is int and drop == sorted(set(drop)) and all(type(i) is int and 0 <= i < len(r["O"]) for i in drop), "HOLD_PARENT", "plan")
        dist[n] = dist.get(n, 0) + 1
    require(dist == N_DIST and sum(r["plan"]["n"] for r in rows) == 119, "HOLD_PARENT", f"slot distribution {dist}")
    return rows


def canvases(ctx, tok, rows) -> list[dict]:
    """Rebuild every canvas from the blind inputs with the B13 helpers and the vendor copy."""
    import dingo_fill
    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source, request_digest
    from gmem.experiment.h_explore_eval_generate import _dlm_fill_ids

    stub = SimpleNamespace(tokenizer=tok, mask_id=5)
    out, total, longest = [], 0, 0
    for seq, rec in enumerate(rows, 1):
        source = pseudo_source(rec)
        ids, slots = _dlm_fill_ids(stub, source, rec["plan"], rec["plan"]["n"])
        ids2, slots2 = dingo_fill.fill_ids(stub, source, rec["plan"])
        require(ids == ids2 and slots == slots2, "HOLD_PARENT", f"vendor canvas differs at seq {seq}")
        require(len(ids) <= 8192 and all(len(s) == 96 and s == list(range(s[0], s[0] + 96)) and all(ids[p] == 5 for p in s) for s in slots), "HOLD_PARENT", f"canvas shape seq {seq}")
        flat = [p for s in slots for p in s]
        require(len(flat) == len(set(flat)), "HOLD_PARENT", "slot overlap")
        total += len(ids)
        longest = max(longest, len(ids))
        out.append({"seq": seq, "request_id": rec["request_id"], "request_input_digest": request_digest(rec), "input_sha256": digest(ids), "length": len(ids), "slot_positions": [[s[0], s[-1]] for s in slots]})
    require(total == CANVAS_TOTAL and longest == CANVAS_MAX, "HOLD_PARENT", f"canvas totals {total} {longest}")
    j = read_jsonl(ctx.t / "pred" / "raw" / "FIX-J.jsonl")
    require([r["request_id"] for r in j] == [r["request_id"] for r in rows], "HOLD_PARENT", "J order")
    for c, r in zip(out, j):
        require(r["input_sha256"] == c["input_sha256"] and r["slot_positions"] == c["slot_positions"], "HOLD_PARENT", f"J canvas differs at seq {c['seq']}")
    return out


def baseline(ctx, toks) -> dict:
    """Recompute J, AR and CLOSE from the sealed B13 files and compare with the §6.3 anchors."""
    from gmem.ab_b13 import infer
    from gmem.fixv3_dingo import compare

    rows = inputs(ctx)
    gold = {g["request_id"]: g for g in read_jsonl(ctx.t / "score" / "gold.jsonl")}
    require(list(gold) == [r["request_id"] for r in rows], "HOLD_PARENT", "gold order")
    derived = {}
    for arm, role in (("FIX-J", "illada"), ("AR", "ar")):
        raw = read_jsonl(ctx.t / "pred" / "raw" / f"{arm}.jsonl")
        sealed = read_jsonl(ctx.t / "pred" / f"{arm}.jsonl")
        require([r["request_id"] for r in raw] == [r["request_id"] for r in rows] == [r["request_id"] for r in sealed], "HOLD_PARENT", f"{arm} order")
        again = []
        for rec, r, d in zip(rows, raw, sealed):
            require(r["run_id"] == PARENT_RUN_ID and r["arm"] == arm and r["plan"] == rec["plan"], "HOLD_PARENT", f"{arm} provenance")
            if arm == "FIX-J":
                infer.replay_dlm(toks["illada"], rec, r)
            row = infer.derived_row(_Shim(ctx), toks[role], rec, r)
            require(all(row[k] == d[k] for k in ("slots", "parsed_items", "legacy_valid", "strict_valid", "all_nonblank", "error_code")), "HOLD_PARENT", f"{arm} derived differs at {rec['request_id']}")
            again.append(row)
        derived[arm] = again
    table = compare.baseline_table(rows, derived, gold, ctx.cfg["schema"])
    for method, want in ANCHORS.items():
        got = tuple(table["anchors"][method])
        require(got == want, "HOLD_BASELINE", f"{method} anchor {got} != {want}")
    require(table["strata"] == STRATA, "HOLD_BASELINE", f"strata {table['strata']}")
    require(table["close_clean"] == {"U_clean": 85, "F_clean": 37}, "HOLD_BASELINE", f"CLOSE clean {table['close_clean']}")
    require(table["j_failures"] == {"unclosed_string": 88, "extra_content": 1}, "HOLD_BASELINE", f"J failure split {table['j_failures']}")
    require(table["close_added_item_ok"] == 68 and table["close_empty_scope_regex_fail"] == 9, "HOLD_BASELINE", "CLOSE increments")
    require(table["j_first_string_slots"] == 101 and table["j_starts_with_bracket_quote"] == 119, "HOLD_BASELINE", "J first-string layer")
    require(table["e_other_slot"] == [30, 0], "HOLD_BASELINE", f"E remainder {table['e_other_slot']}")
    require(str(table["b_j"]) == "7/57", "HOLD_BASELINE", "B_J")
    return table


class _Shim:
    """derived_row only needs nothing from the context; kept explicit for the parent process."""

    def __init__(self, ctx):
        self.ctx = ctx


def code_files(ctx) -> dict:
    import gmem.fixv3_dingo.dfa as dfa_mod

    files = sorted(p for p in (ctx.pkg / "src/gmem/fixv3_dingo").glob("*.py"))
    files += sorted(p for p in (ctx.pkg / "tests/fixv3_dingo").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    files += [ctx.pkg / "configs/ab/fixv3_dingo.yaml", ctx.root / "CURSOR_TASK_DLM_Memory_FIXV3_DINGO_v1.0.md", ctx.root / "CURSOR_START_FIXV3_DINGO_v1.0.txt"]
    imported = ["ab_b13/infer.py", "ab_b13/freeze.py", "ab_b13/train.py", "ab_b13/util.py", "ab/panel.py", "experiment/h_explore_eval_generate.py",
                "experiment/h_explore_canvas.py", "models/adapters.py", "models/sampler_v3.py", "models/prompt_v3.py", "models/views_v3.py",
                "models/length_guard.py", "state/wire.py", "datasets/alps_v3.py"]
    files += [ctx.pkg / "src/gmem" / p for p in imported]
    files += [ctx.pkg / "prompts/v3" / n for n in ("common.txt", "fill.txt")]
    out = {}
    for p in files:
        require(p.is_file(), "HOLD_PARENT", f"missing {p}")
        out[p.relative_to(ctx.root).as_posix()] = {"sha256": sha_file(p), "mode": "100755" if os.access(p, os.X_OK) else "100644"}
    return out


def check_code_lock(ctx) -> None:
    locked = read_json(ctx.lock("code.json"))["files"]
    current = code_files(ctx)
    diff = sorted(k for k in set(locked) | set(current) if locked.get(k) != current.get(k))
    require(not diff, "HOLD_DRIFT", f"locked code changed: {diff[:5]}")
