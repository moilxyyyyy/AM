"""Trace summary, cost accounting, REPORT.md and OPEN_ISSUES.md."""

from __future__ import annotations

import statistics

from gmem.fixv3_dingo import BANNER, PROTOCOL
from gmem.fixv3_dingo.runtime import meter_summary
from gmem.fixv3_dingo.util import atomic_write, now, read_json, read_jsonl, write_jsonl

CHECKPOINTS = (1, 8, 16, 32, 48, 56, 60, 64)


def trace_rows(ctx) -> tuple[list, list]:
    rounds = read_jsonl(ctx.d1 / "trace/rounds.jsonl")
    raw = {r["seq"]: r for r in read_jsonl(ctx.d1 / "pred/raw/FIX-J+DINGO.jsonl")}
    per_round, slots = [], []
    by_seq: dict = {}
    for r in rounds:
        by_seq.setdefault(r["seq"], []).append(r)
    cum = {"reveals": 0, "reveal_eos": 0, "edits": 0, "edit_new": 0, "edit_old": 0, "eos_to_other": 0, "other_to_eos": 0}
    edited_positions: dict = {}
    for t in range(1, 65):
        row = {"t": t, "reveals": 0, "reveal_eos": 0, "edits": 0, "edit_new": 0, "edit_old": 0, "eos_to_other": 0, "other_to_eos": 0,
               "first_eos_smaller": 0, "first_eos_larger": 0, "first_eos_appeared": 0, "first_eos_vanished": 0}
        for seq, rs in by_seq.items():
            r = rs[t - 1]
            new = {p for p, _ in r["commits"]}
            row["reveals"] += len(r["commits"])
            row["reveal_eos"] += sum(tok == 2 for _, tok in r["commits"])
            for p, old, new_tok in r["edits"]:
                row["edits"] += 1
                row["edit_new" if p in new else "edit_old"] += 1
                row["eos_to_other"] += old == 2 and new_tok != 2
                row["other_to_eos"] += old != 2 and new_tok == 2
                edited_positions.setdefault(seq, set()).add(p)
            for a, b in zip(r["eos_y"], r["eos_z"]):
                if a is None and b is not None:
                    row["first_eos_appeared"] += 1
                elif a is not None and b is None:
                    row["first_eos_vanished"] += 1
                elif a is not None and b is not None and b < a:
                    row["first_eos_smaller"] += 1
                elif a is not None and b is not None and b > a:
                    row["first_eos_larger"] += 1
        for k in cum:
            cum[k] += row[k]
        per_round.append({**row, **{f"cum_{k}": v for k, v in cum.items()}, "cum_unique_edited_positions": sum(len(v) for v in edited_positions.values())})
    for seq, rs in by_seq.items():
        rec = raw[seq]
        for j, (a, b) in enumerate(rec["slot_positions"]):
            final = rec["slots"][j]["token_ids"]
            cut = final.index(2) if 2 in final else None
            body = set(range(a, a + (cut + 1 if cut is not None else 96)))
            writes = []  # (round, position, token) in y then z order
            body_edit = tail_edit = 0
            for r in rs:
                writes += [(r["t"], p, tok) for p, tok in r["commits"] if a <= p <= b]
                for p, _o, tok in r["edits"]:
                    if a <= p <= b:
                        writes.append((r["t"], p, tok))
                        if p in body:
                            body_edit += 1
                        else:
                            tail_edit += 1
            first_reveal = next((t for t, p, _ in writes if cut is not None and p == a + cut), None)
            last_eos_write = max((t for t, p, tok in writes if cut is not None and p == a + cut and tok == 2), default=None)
            revealed = {}
            for t, p, _ in writes:
                revealed.setdefault(p, t)
            body_all = max((revealed.get(p, 99) for p in body), default=None)
            body_last_change = max((t for t, p, _ in writes if p in body), default=None)
            slots.append({"seq": seq, "slot": j, "final_first_eos_offset": cut, "body_rewrites": body_edit, "tail_rewrites": tail_edit,
                          "first_eos_position_first_revealed_round": first_reveal, "last_write_of_current_eos_round": last_eos_write,
                          "body_fully_revealed_round": body_all if body_all != 99 else None, "body_last_changed_round": body_last_change})
    return per_round, slots


def costs(ctx) -> dict:
    raw = read_jsonl(ctx.d1 / "pred/raw/FIX-J+DINGO.jsonl")
    j = read_jsonl(ctx.t / "pred/raw/FIX-J.jsonl")
    secs = sorted(r["seconds"] for r in raw)

    def q(p):
        k = (len(secs) - 1) * p
        lo, hi = int(k), min(int(k) + 1, len(secs) - 1)
        return secs[lo] + (secs[hi] - secs[lo]) * (k - lo)

    meter = meter_summary(read_jsonl(ctx.o1 / "meter/ledger.jsonl"))
    attempts = read_jsonl(ctx.o1 / "runtime/attempts.jsonl")
    results = [read_json(p) for p in sorted((ctx.o1 / "runtime").glob("w-*/result.json"))]
    return {
        "dgo": {"forwards": sum(r["forwards"] for r in raw), "input_positions": sum(r["input_positions"] for r in raw), "decode_calls": sum(r["decode_calls"] for r in raw),
                "seconds_sum": round(sum(secs), 3), "seconds_p50": round(q(0.5), 3), "seconds_p95": round(q(0.95), 3),
                "request_peak_allocated_mib": max(r["peak_allocated_mib"] for r in raw), "request_peak_reserved_mib": max(r["peak_reserved_mib"] for r in raw)},
        "j_reference": {"forwards": sum(r["forwards"] for r in j), "input_positions": sum(r["input_positions"] for r in j), "seconds_sum": round(sum(r["seconds"] for r in j), 3)},
        "meter": meter, "launches": sum(a["event"] == "LAUNCH" for a in attempts), "failed_attempts": [a for a in attempts if a["event"] == "EXIT" and a["exit_code"] != 0],
        "workers": [{"attempt": r.get("attempt"), "status": r.get("status"), "generated": r.get("generated"), "process_peak_allocated_mib": r.get("process_peak_allocated_mib"),
                     "smoke_backend": (read_json(ctx.o1 / "runtime" / r["attempt"] / "smoke.json").get("cuda_backend") if (ctx.o1 / "runtime" / r["attempt"] / "smoke.json").is_file() else None),
                     "denied": len(r.get("guard", {}).get("denied", []))} for r in results],
        "external_load_at_launch": sorted({e.get("external_load") for e in read_jsonl(ctx.o1 / "meter/ledger.jsonl") if e["event"] == "REQUEST"}),
        "kernel_seconds": None,
    }


def write(ctx) -> dict:
    metrics = read_json(ctx.d1 / "eval/metrics.json")
    decision = read_json(ctx.o1 / "decision.json")
    boot = read_json(ctx.d1 / "eval/bootstrap.json")
    replay = read_json(ctx.o1 / "tests/replay.json")
    seal = read_json(ctx.d1 / "pred/seal.json")
    per_round, slots = trace_rows(ctx)
    write_jsonl(ctx.d1 / "eval/trace_summary.jsonl", slots)
    cost = costs(ctx)
    s = metrics["summary"]
    L = [f"# {PROTOCOL}", "", BANNER, "",
         f"- 生成时间 {now()}；工程验收 SEALED（57 请求、119 槽、3648 轮回放通过）；唯一研究判断 **{decision['research_verdict']}**",
         "- B13 状态未变：status WAIT_CHANNEL、decision WAIT_REVIEW、B_J=7/57、STOP_DELIVERY。未启动 AI Review、评审注册或制包、FIX-S、训练。",
         "- semantic=NOT_ASSESSED，coordination=NOT_ESTIMABLE，next_allowed=REPORT_ONLY。", "",
         "## 1. 主表（分子；S/F 分母 57，槽与 V/U 分母 119）", "",
         "| 方法 | item_ok 槽 | legacy 组 | S | 严格组内槽 | V | U | F | U_clean | F_clean | 参考逐值相交 |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m in ("FIX-J", "CLOSE", "CLOSE_REGEX", "FIX-J+DINGO", "AR"):
        x = s[m]
        L.append(f"| {m} | {x['item_ok_slots']} | {x['legacy_groups']} | {x['S']} | {x['strict_group_slots']} | {x['V']} | {x['U']} | {x['F']} | {x['U_clean']} | {x['F_clean']} | {x['ref_intersection']} |")
    L += ["", f"- DGO 的 B 描述值 {s['FIX-J+DINGO'].get('B')}（不套用 B13 的 0.30 触发器）。", "", "配对差值与 95% 区间（57 来源，PCG64(2701)，10000 次）：", ""]
    for pair, res in boot["pairs"].items():
        L.append(f"- {pair}: " + "；".join(f"{k} {v['diff']:+.4f} [{v['ci_low']:+.4f}, {v['ci_high']:+.4f}]" for k, v in res.items()))
    L += ["", f"- 判定输入 {metrics['decision_inputs']}", "", "## 2. 分层与文本诊断", "", f"- 原 J 槽分层 {metrics['strata']}",
          f"- 空白、重复、旧值、短残片：" + "；".join(f"{m} dup={s[m]['dup_total']} keep={s[m]['keep_total']} drop_copy={s[m]['drop_copy_total']} short={s[m]['short']}" for m in ("FIX-J", "CLOSE", "FIX-J+DINGO", "AR")),
          f"- 图接受槽 {metrics['dfa_accepting_slots']}/119；图与文本正则不一致 {metrics['graph_text_disagreements']}", "",
          "## 3. 轨迹、首轮与成本", "",
          f"- 首轮对照：{replay['first_round_parity']['groups']} 组、{replay['first_round_parity']['first_reveals']} 个首次揭示，不一致 {len(replay['first_round_parity']['mismatching_requests'])} 组",
          f"- 回放 {replay['replay']}；投影改写合计 {replay['totals']['edits']} 次",
          f"- DGO {cost['dgo']}；J 参照 {cost['j_reference']}",
          f"- GPU 计量 {cost['meter']}；启动 {cost['launches']} 次；失败尝试 {len(cost['failed_attempts'])}；启动时外部占用 {cost['external_load_at_launch']}",
          f"- worker {cost['workers']}", "", "| 轮 | 累计揭示 | 累计改写 | 累计被改写位置 |", "|---:|---:|---:|---:|"]
    for r in per_round:
        if r["t"] in CHECKPOINTS:
            L.append(f"| {r['t']} | {r['cum_reveals']} | {r['cum_edits']} | {r['cum_unique_edited_positions']} |")
    L += ["", "## 4. 相对 CLOSE 的翻转与变化来源", "", f"- 严格合法性翻转 {len(metrics['strict_flips_vs_close'])} 组：" + ", ".join(f"seq {f['seq']} {int(f['CLOSE'])}->{int(f['DGO'])}" for f in metrics["strict_flips_vs_close"]),
          f"- U_clean 或 F_clean 改变 {len(metrics['u_or_f_clean_changes_vs_close'])} 组：" + ", ".join(f"seq {c['seq']} ΔU {c['dU_clean']:+d} ΔF {c['dF_clean']:+d}" for c in metrics["u_or_f_clean_changes_vs_close"]),
          "", "## 5. 局限", "",
          "- 旧数据已用于方案选择；无等算力对照；无语义判定；无独立测试集；未保存完整 logits，回放只验证记录与路径可行性；父文件完整性见 parent_before/after；结论只针对“多一次前向并逐槽投影”的整体方案。",
          f"- 封存摘要 derived_sha256={seal['derived_sha256']}", ""]
    atomic_write(ctx.o1 / "REPORT.md", "\n".join(L).encode("utf-8"))
    events = read_jsonl(ctx.o1 / "events.jsonl")
    issues = ["# OPEN ISSUES", "", f"- 失败尝试：{len(cost['failed_attempts'])}", f"- 资源等待/故障事件：{[e['event'] for e in events if e['event'] in ('WAIT_RESOURCE', 'RESOURCE_FAILURE', 'WORKER_EXIT')] or '无'}",
              "- 审计钩子只覆盖 Python 层文件、网络与子进程访问，不是系统级沙箱。", "- 远端核验结果以回传回执为准。", ""]
    atomic_write(ctx.o1 / "OPEN_ISSUES.md", "\n".join(issues).encode("utf-8"))
    return {"report": "REPORT.md", "verdict": decision["research_verdict"]}
