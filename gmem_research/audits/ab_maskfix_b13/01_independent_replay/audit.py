import collections, csv, hashlib, inspect, json, struct, sys
from fractions import Fraction
from pathlib import Path

ROOT = Path("/data/lxy/agent_memory"); PKG = ROOT / "gmem_research"
OUT = PKG / "runs/ab_maskfix_b13"; DATA = ROOT / "experiment_artifacts/ab_maskfix_b13"
bad = []; checks = collections.Counter()
def check(cond, group, detail=""):
    checks[group] += 1
    if not cond: bad.append((group, str(detail)[:160]))
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()
def J(p): return json.loads(Path(p).read_bytes())
def L(p): return [json.loads(x) for x in Path(p).read_bytes().decode().split("\n") if x]
def dumps(o): return json.dumps(o, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
def dg(o): return hashlib.sha256(dumps(o).encode()).hexdigest()
def csha(o): return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

seal = J(DATA / "pred/seal.json"); struct_ = J(OUT / "structural.json"); ep = J(OUT / "locks/endpoints.json")
run = J(OUT / "run.json"); inputs = L(DATA / "infer/inputs.jsonl"); freeze = J(OUT / "freeze.json")
lock_sha = sha(OUT / "locks/endpoints.json")
inv = {r["path"]: r for r in csv.DictReader(open(OUT / "delivery/artifact_inventory_01.tsv", encoding="utf-8"), delimiter="\t")}
report = {"sources_sha256": {}}

# ---- 1. adapters and B2 runtime records
NAMES = {"FIX": "FIX", "AR": "AR"}; report["adapters"] = {}
for name in ("FIX", "AR"):
    folder = DATA / "train" / name; ad = folder / "adapter"
    prov = J(folder / "provenance.json"); summ = J(folder / "summary.json"); ok = J(folder / "ADAPTER_OK.json")
    e = ep["endpoints"][name]; h = sha(ad / "adapter_model.safetensors")
    check(ROOT / e["adapter_dir"] == ad, "adapter.path", name)
    check(h == e["adapter_model_sha256"] == prov["adapter_files"]["adapter_model.safetensors"] == summ["adapter_model_sha256"] == ok["adapter_model_sha256"], "adapter.file_sha", name)
    check(sha(folder / "summary.json") == ok["summary_sha256"] and sha(folder / "provenance.json") == ok["provenance_sha256"], "adapter.ok_marker", name)
    for fn, want in prov["adapter_files"].items():
        check(sha(ad / fn) == want, "adapter.files", f"{name}/{fn}")
        row = inv.get((ad / fn).relative_to(ROOT).as_posix())
        check(row is not None and row["bytes"] == str((ad / fn).stat().st_size) and (row["handling"] == "DEFER_UNTIL_SEALED" or row["sha256"] == want), "adapter.inventory", f"{name}/{fn}")
    blob = (ad / "adapter_model.safetensors").read_bytes(); n = struct.unpack("<Q", blob[:8])[0]
    head = json.loads(blob[8:8 + n]); head.pop("__metadata__", None)
    whole = hashlib.sha256(); per = {}
    for k in sorted(head):
        a, b = head[k]["data_offsets"]; raw = blob[8 + n + a: 8 + n + b]
        whole.update(k.encode()); whole.update(raw); per[k] = hashlib.sha256(raw).hexdigest()
    check(whole.hexdigest() == e["tensors_digest"] == prov["endpoint_tensors_digest"], "adapter.tensor_digest", name)
    check(per == prov["endpoint_tensor_sha256"], "adapter.per_tensor", name)
    report["adapters"][name] = {"file_sha256": h, "tensors_digest": whole.hexdigest(), "tensors": len(head), "dtypes": sorted({v["dtype"] for v in head.values()})}

dispatch = L(OUT / "runtime/dispatch.jsonl"); report["runtime"] = {}
locks_now = {p.stem: sha(p) for p in sorted((OUT / "locks").glob("*.json"))}
for arm in ("AR", "FIX-J"):
    att = f"infer-pair-{arm}-a01"; d = OUT / "runtime/B2" / arm / att
    res = J(d / "result.json"); tic = J(d / "ticket.json"); name = "AR" if arm == "AR" else "FIX"
    check([x.name for x in d.parent.iterdir()] == [att], "runtime.single_attempt", arm)
    check(tic["arm"] == arm and tic["attempt_id"] == att and tic["run_id"] == run["run_id"] and tic["batch"] == "infer-pair" and tic["stage"] == "B2" and tic["lock_sha256"] == locks_now, "runtime.ticket", arm)
    launches = [x for x in dispatch if x["event"] == "LAUNCH" and x["batch"] == "infer-pair" and x["arm"] == arm]
    check(len(launches) == 1 and launches[0]["device_uuid"] == tic["device_uuid"] and launches[0]["attempt_id"] == att, "runtime.device", arm)
    check(res["status"] == "OK" and res["exit_code"] == 0, "runtime.status", arm)
    s = res["summary"]
    check(s["arm"] == arm and s["completed"] == s["generated"] == 57, "runtime.summary", arm)
    check(s["adapter_tensors_digest"] == ep["endpoints"][name]["tensors_digest"], "runtime.tensor_digest", arm)
    allowed = [OUT / "locks", OUT / "runtime", OUT / "run.json", OUT / "structural.json", DATA / "infer", DATA / "train" / name / "adapter", DATA / "pred/raw", DATA / "pred/attempts"]
    opened = [Path(p) for p in res["read_audit"]["opened"]]
    check(res["read_audit"]["denied"] == [], "runtime.denied", arm)
    check(all(any(p == a or p.is_relative_to(a) for a in allowed) for p in opened), "runtime.read_scope", arm)
    report["runtime"][arm] = {"device_uuid": tic["device_uuid"], "attempt": att, "wall_before": tic["wall_before"], "denied": len(res["read_audit"]["denied"]),
                              "opened": sorted(p.relative_to(ROOT).as_posix() for p in opened), "peak_process_mib": s["peak_allocated_mb_process"]}

# ---- 2. seal / structural locked files
check(sha(DATA / "infer/inputs.jsonl") == freeze["eval"]["inputs_sha256"], "lock.inputs")
check(seal["run_id"] == run["run_id"] and seal["endpoints_lock_sha256"] == lock_sha == struct_["endpoints_lock_sha256"], "lock.seal_ids")
check(sorted(seal["arms"]) == ["AR", "FIX-J"] and seal["requests"] == 114 and seal["slots"] == 2 * sum(r["plan"]["n"] for r in inputs), "lock.seal_counts")
check(sha(DATA / "maps/dedup.json") == seal["dedup_sha256"], "lock.dedup")
check(not (DATA / "pred/raw/FIX-S.jsonl").exists(), "lock.no_serial")
report["sources_sha256"].update({"infer/inputs.jsonl": sha(DATA / "infer/inputs.jsonl"), "pred/seal.json": sha(DATA / "pred/seal.json"), "structural.json": sha(OUT / "structural.json"), "locks/endpoints.json": lock_sha, "maps/dedup.json": sha(DATA / "maps/dedup.json")})
ids = [r["request_id"] for r in inputs]; check(len(ids) == len(set(ids)) == 57, "inputs.unique")
raws, ders = {}, {}
for arm in ("AR", "FIX-J"):
    rp, dp = DATA / f"pred/raw/{arm}.jsonl", DATA / f"pred/{arm}.jsonl"
    info = seal["arms"][arm]
    check(sha(rp) == info["raw_sha256"] == struct_["raw_sha256"][arm], "lock.raw", arm)
    check(sha(dp) == info["derived_sha256"], "lock.derived", arm)
    report["sources_sha256"].update({f"pred/raw/{arm}.jsonl": sha(rp), f"pred/{arm}.jsonl": sha(dp)})
    raws[arm], ders[arm] = L(rp), L(dp)
    check([r["request_id"] for r in raws[arm]] == ids == [r["request_id"] for r in ders[arm]], "rows.order_unique", arm)
    name = "AR" if arm == "AR" else "FIX"; e = ep["endpoints"][name]
    check(info["checkpoint_sha256"] == e["adapter_model_sha256"], "rows.seal_ckpt", arm)
    for rec, r, d in zip(inputs, raws[arm], ders[arm]):
        pub = csha({k: rec[k] for k in ("O", "H", "N", "plan")})
        for row, kind in ((r, "raw"), (d, "derived")):
            check(row["request_input_digest"] == pub, f"rows.public_digest.{kind}", arm)
            check(row["run_id"] == run["run_id"] and row["endpoints_lock_sha256"] == lock_sha and row["checkpoint_sha256"] == e["adapter_model_sha256"] and row["arm"] == arm and row["plan"] == rec["plan"], f"rows.provenance.{kind}", arm)
        check(r["adapter_tensors_digest"] == e["tensors_digest"] and r["attempt"] == f"infer-pair-{arm}-a01", "rows.tensor_attempt", arm)

# ---- tokenizers and independently rebuilt prefixes
from transformers import AutoTokenizer
cfg_paths = J_paths = None
import yaml
hp = yaml.safe_load((PKG / "configs/v3/h_exploratory.yaml").read_text())["paths"]
mdir = {k: ROOT / Path(hp[k]).relative_to(hp["project_root"]) for k in ("qwen", "illada")}
tok = {"AR": AutoTokenizer.from_pretrained(str(mdir["qwen"]), local_files_only=True),
       "FIX-J": AutoTokenizer.from_pretrained(str(mdir["illada"]), local_files_only=True, trust_remote_code=True)}
prompts = {n: (PKG / f"prompts/v3/{n}.txt").read_bytes().decode() for n in ("common", "fill")}
def enc(t, s): return list(t.encode(s, add_special_tokens=False))
def escape(text, specials):
    out = text.replace("<", "\\u003c").replace(">", "\\u003e")
    for s in specials:
        if s and s in out: out = out.replace(s, "\\u%04x" % ord(s[0]) + s[1:])
    assert not any(s and s in out for s in specials); json.loads(out); return out
def prefix(t, rec):
    specials = [s for s in t.all_special_tokens if isinstance(s, str) and s]
    payload = escape(dumps({"O": rec["O"], "H": rec["H"], "N": rec["N"], "D": []}), specials)
    content = prompts["common"] + "\n\nTASK=T2 MODE=FILL\n" + prompts["fill"] + "\nDATA\n" + payload
    kw = {"tokenize": True, "add_generation_prompt": True}
    if "enable_thinking" in inspect.signature(t.apply_chat_template).parameters: kw["enable_thinking"] = False
    ids_ = t.apply_chat_template([{"role": "user", "content": content}], **kw)
    if hasattr(ids_, "tolist"): ids_ = ids_.tolist()
    if isinstance(ids_, dict) or hasattr(ids_, "input_ids"): ids_ = ids_["input_ids"]
    if ids_ and isinstance(ids_[0], list): ids_ = ids_[0]
    return [int(x) for x in ids_] + enc(t, "PLAN\n") + enc(t, dumps({"drop": rec["plan"]["drop"], "n": rec["plan"]["n"]}))

# ---- 3. AR mechanics
t = tok["AR"]; eos = t.eos_token_id; banned = set(t.all_special_ids) - {eos}
ar_stat = collections.Counter(); max_prefix = 0
for rec, r in zip(inputs, raws["AR"]):
    ids_ = prefix(t, rec); n = rec["plan"]["n"]; forwards = positions = 0; first = None; prev_ok = True
    check(len(r["slots"]) == n and [s["index"] for s in r["slots"]] == list(range(n)), "ar.slot_count")
    check(r["mode"] is None and r["steps"] is None and r["slot_positions"] is None and "trace" not in r, "ar.mode")
    for i, s in enumerate(r["slots"]):
        if s["status"] != "GENERATED":
            ar_stat["not_attempted"] += 1; check(not prev_ok and s["token_ids"] == [], "ar.abort"); continue
        ids_ = ids_ + enc(t, f"\nSLOT {i}\n")
        if first is None: first = list(ids_)
        out = s["token_ids"]; max_prefix = max(max_prefix, len(ids_))
        check(dg(ids_) == s["prefix_sha256"], "ar.prefix", f"slot{i}")
        check(1 <= len(out) <= 96, "ar.cap96"); check(len(ids_) + len(out) <= 8192 + 96 and len(ids_) <= 8192, "ar.cap8192_prefix")
        check(len(ids_) + 96 <= 8192, "ar.cap8192_with_reserve")
        hit = eos in out
        check(hit == s["eos"], "ar.eos_flag"); check((not hit) or out.index(eos) == len(out) - 1, "ar.nothing_after_eos")
        check(hit or len(out) == 96, "ar.stop_state"); check(s["forwards"] == len(out), "ar.slot_forwards")
        check(not banned & set(out), "ar.special_tokens")
        ar_stat["eos" if hit else "cap96_no_eos"] += 1
        forwards += len(out); positions += sum(len(ids_) + k for k in range(len(out)))
        ids_ = ids_ + out
    check(dg(first) == r["input_sha256"], "ar.first_input")
    check(forwards == r["forwards"] and positions == r["input_positions"], "ar.forwards")
report["ar_mechanics"] = dict(ar_stat) | {"max_slot_prefix_len": max_prefix}

# ---- 3. FIX-J mechanics
t = tok["FIX-J"]; eos = t.eos_token_id; MASK = 5
check(eos == 2 and t.convert_tokens_to_ids("<[MASK]>") == MASK, "fix.ids")
banned = set(t.all_special_ids) - {eos}
first_commit = []; max_len = 0
for rec, r in zip(inputs, raws["FIX-J"]):
    ids_ = prefix(t, rec); n = rec["plan"]["n"]; slots = []
    for i in range(n):
        ids_ += enc(t, f"\nSLOT {i}\n"); start = len(ids_); ids_ += [MASK] * 96; slots.append(list(range(start, start + 96)))
    max_len = max(max_len, len(ids_)); pool = [p for s in slots for p in s]
    check(dg(ids_) == r["input_sha256"], "fix.initial_canvas")
    check(sum(x == MASK for x in ids_) == 96 * n and len(ids_) <= 8192, "fix.canvas_shape")
    check(r["mode"] == "joint" and r["steps"] == 64 and r["slot_positions"] == [[s[0], s[-1]] for s in slots], "fix.mode_positions")
    check(len(r["trace"]) == 64 == r["forwards"] and r["input_positions"] == 64 * len(ids_), "fix.64_forwards")
    x = list(ids_); when = {}
    for k, step in enumerate(r["trace"]):
        free = {p for p in pool if x[p] == MASK}; left = 64 - k
        pos = [p for p, _ in step["commits"]]
        check(step["active"] == list(range(n)), "fix.active")
        check(len(pos) == -(-len(free) // left), "fix.commit_count")
        check(len(pos) == len(set(pos)) and set(pos) <= free, "fix.commit_positions")
        for p, v in step["commits"]:
            check(v != MASK and v not in banned, "fix.commit_token"); x[p] = v; when[p] = k + 1
    check(all(x[p] != MASK for p in pool), "fix.residual_mask")
    check([s["index"] for s in r["slots"]] == list(range(n)) and all(s["status"] == "GENERATED" for s in r["slots"]), "fix.slot_status")
    check([[x[p] for p in s] for s in slots] == [s["token_ids"] for s in r["slots"]], "fix.replay")
    rounds = []
    for s in slots:
        hits = [p for p in s if x[p] == eos]
        rounds.append({"first_eos_position_round": when[hits[0]] if hits else None, "earliest_eos_commit_round": min(when[p] for p in hits) if hits else None})
    first_commit.append(rounds)
report["fix_mechanics"] = {"max_canvas_len": max_len}

# ---- 4. independent parsing
def parse(t, eos, rec, r, joint):
    slots = []
    for s in r["slots"]:
        if s["status"] != "GENERATED":
            slots.append({"kind": "not_attempted", "tok": [], "text": None, "eos": False, "idx": None, "item": None}); continue
        ids_ = s["token_ids"]; idx = ids_.index(eos) if eos in ids_ else None
        text = t.decode(ids_ if idx is None else ids_[:idx], skip_special_tokens=True)
        if "text" in s: check(text == s["text"], "parse.ar_raw_text")
        item, kind, msg = None, "ok", None
        try: obj = json.loads(text)
        except json.JSONDecodeError as ex: kind, msg = "json", "json_invalid:" + ex.msg
        else:
            if isinstance(obj, list) and len(obj) == 3 and isinstance(obj[0], str) and isinstance(obj[1], str) and obj[0] and obj[1] and (obj[2] is None or isinstance(obj[2], str)):
                item = [obj[0], obj[1], obj[2]]
            else: kind, msg = "schema", "item_schema"
        slots.append({"kind": kind, "tok": ids_, "text": text, "eos": idx is not None, "idx": idx, "item": item, "msg": msg})
    n = rec["plan"]["n"]
    fails = [(i, s) for i, s in enumerate(slots) if s["kind"] != "ok"]
    first_err, err, items = None, None, [s["item"] for s in slots if s["kind"] == "ok"]
    if fails:
        first_err = fails[0][1]["kind"]; err = fails[0][1].get("msg")
    elif len(items) != n: first_err, err = "count_or_apply", "fill_count_mismatch"
    elif any(i >= len(rec["O"]) for i in rec["plan"]["drop"]): first_err, err = "count_or_apply", "plan_drop_oob"
    legal = first_err is None
    nonblank = legal and all(a[0].strip() and a[1].strip() for a in items)
    masks = joint and any(v == 5 for s in slots for v in s["tok"])
    strict = legal and nonblank and all(s["eos"] for s in slots) and not masks
    return slots, {"parsed_items": items if legal else None, "legacy_valid": legal, "all_nonblank": bool(nonblank), "strict_valid": bool(strict),
                   "nonblank_value_slots": sum(1 for a in items if a[0].strip()) if legal else 0, "error_code": err}, first_err, fails

tables = {}; total = Fraction(0); terms = []
for arm in ("AR", "FIX-J"):
    t = tok[arm]; eos = t.eos_token_id; per = collections.defaultdict(lambda: collections.Counter()); hist = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for k, (rec, r, d) in enumerate(zip(inputs, raws[arm], ders[arm])):
        slots, got, first_err, fails = parse(t, eos, rec, r, arm != "AR")
        n = rec["plan"]["n"]
        for key, val in got.items(): check(d[key] == val, f"derived.{key}", arm)
        check(d["slot_status"] == [s["status"] for s in r["slots"]], "derived.slot_status", arm)
        check(d["slots"] == [{"token_ids": s["tok"], "text": s["text"], "eos": s["eos"], "eos_index": s["idx"]} for s in slots], "derived.slots", arm)
        check(d["trace_sha256"] == csha(r.get("trace") if r.get("trace") is not None else [s["token_ids"] for s in r["slots"]]), "derived.trace_sha", arm)
        for key in ("input_sha256", "mode", "steps", "slot_positions", "forwards", "seconds", "gpu_wall_seconds", "peak_mb", "attempt"):
            check(d[key] == r[key], "derived.copied_fields", f"{arm}.{key}")
        c = per[n]
        c["requests"] += 1; c["legal"] += got["legacy_valid"]; c["strict"] += got["strict_valid"]; c["illegal"] += not got["legacy_valid"]
        if first_err: c["first_error_" + first_err] += 1
        c["req_exactly_one_slot_failed"] += len(fails) == 1; c["req_multi_slot_failed"] += len(fails) > 1; c["req_all_slots_failed"] += len(fails) == n
        if fails: hist[n]["first_failed_slot_index"][fails[0][0]] += 1
        for i, s in enumerate(slots):
            c["slots"] += 1
            c["slot_" + s["kind"]] += 1
            if s["kind"] == "not_attempted": continue
            c["slot_empty_body"] += s["text"] == ""
            c["slot_no_eos"] += not s["eos"]
            body_ok = s["item"] is not None
            c["slot_blank_field"] += bool(body_ok and any(isinstance(v, str) and not v.strip() for v in s["item"]))
            c["slot_no_eos_and_failed"] += (not s["eos"]) and s["kind"] != "ok"
            c["slot_first_eos_at_0"] += s["idx"] == 0
            if s["eos"]:
                b = s["idx"]; hist[n]["first_eos_position"]["0" if b == 0 else "1-7" if b < 8 else "8-15" if b < 16 else "16-31" if b < 32 else "32-63" if b < 64 else "64-95"] += 1
            if arm != "AR":
                for field in ("first_eos_position_round", "earliest_eos_commit_round"):
                    v = first_commit[k][i][field]
                    lab = "none" if v is None else "1" if v == 1 else "2-8" if v <= 8 else "9-16" if v <= 16 else "17-32" if v <= 32 else "33-48" if v <= 48 else "49-64"
                    hist[n][field + ("|ok" if s["kind"] == "ok" else "|failed")][lab] += 1
        if arm == "FIX-J":
            num = got["nonblank_value_slots"] if got["legacy_valid"] else 0
            total += Fraction(num, n); terms.append({"request_id": rec["request_id"], "nonblank_value_slots": num, "n": n})
    legal = sum(c["legal"] for c in per.values()); strict = sum(c["strict"] for c in per.values())
    check(struct_["arms"][arm] == {"n": 57, "legacy_valid": legal, "strict_valid": strict} and seal["arms"][arm]["legacy_valid"] == legal and seal["arms"][arm]["strict_valid"] == strict, "counts.totals", arm)
    tables[arm] = {"by_n": {str(n): {k: v for k, v in sorted(c.items())} for n, c in sorted(per.items())},
                   "hist": {str(n): {k: dict(v) for k, v in h.items()} for n, h in sorted(hist.items())}}
b = total / 57
check(struct_["terms"] == terms, "B_J.terms")
check(struct_["B_J"]["num"] == b.numerator and struct_["B_J"]["den"] == b.denominator and struct_["trigger_serial"] == (b >= Fraction(3, 10)), "B_J.value")
tot = collections.Counter()
for c in tables["FIX-J"]["by_n"].values(): tot.update(c)
check(tot["illegal"] == 57 - tot["legal"] == sum(v for k, v in tot.items() if k.startswith("first_error_")), "B_J.reconcile_illegal")
report["B_J"] = f"{b.numerator}/{b.denominator}"
report["tables"] = tables
report["checks_total"] = sum(checks.values()); report["mismatches"] = len(bad)
report["checks_by_group"] = dict(sorted(checks.items()))
report["mismatch_by_group"] = dict(collections.Counter(g for g, _ in bad))
report["tokenizer_files_sha256"] = {a: {p.name: sha(p) for p in sorted(mdir[k].iterdir()) if p.name.startswith(("tokenizer", "vocab", "merges", "added_tokens", "special_tokens", "chat_template"))} for a, k in (("AR", "qwen"), ("FIX-J", "illada"))}
json.dump(report, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
print("checks", report["checks_total"], "mismatches", len(bad))
for g, c in collections.Counter(g for g, _ in bad).items(): print("  ", g, c)
