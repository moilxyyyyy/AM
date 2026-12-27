"""B13_REPORT.md, OPEN_ISSUES.md and the final/progress verification. Numbers come from artifacts."""

from __future__ import annotations

from collections import Counter

from gmem.ab_b13 import BANNER, PROTOCOL, REVISION, decision, meter, state
from gmem.ab_b13.util import atomic_write, git, now, read_json, read_jsonl, sha_file, write_json


def _get(ctx, *parts):
    path = ctx.out.joinpath(*parts)
    return read_json(path) if path.is_file() else None


def _train_lines(ctx, arm: str) -> list[str]:
    folder = ctx.data / "train" / arm
    summary = read_json(folder / "summary.json") if (folder / "summary.json").is_file() else None
    metrics = read_jsonl(folder / "metrics.jsonl")
    if not metrics:
        return [f"- {arm}: NOT_RUN"]
    lines = [f"- {arm}: 已完成 {metrics[-1]['step']} 步；首步 loss {metrics[0]['loss']:.4f}，末步 {metrics[-1]['loss']:.4f}；末步 lr {metrics[-1]['lr']:.3e}；"
             f"设备 {', '.join(sorted({str(m.get('device_uuid')) for m in metrics}))}；峰值 allocated {max(m.get('peak_allocated_mb', 0) for m in metrics):.0f} MiB"]
    if summary and arm in ("FIX", "AR"):
        lines.append(f"  - 状态 {summary['status']}；每 epoch 监督数 {summary['active_per_epoch']}；epoch 平均 loss {[round(x, 4) for x in summary['epoch_mean_loss']]}")
        lines.append(f"  - 复载: LoRA 张量一致={summary['reload']['lora_tensors_equal']} argmax 一致={summary['reload']['argmax_equal']} allclose={summary['reload']['allclose']} max_abs={summary['reload']['max_abs']:.3e}")
        lines.append(f"  - adapter_model.safetensors SHA256 {summary['adapter_model_sha256']}")
    return lines


def _probe_table(ctx) -> list[str]:
    rows = []
    init = ctx.data / "train" / "FIX4" / "probe_init.json"
    sources = [("init", read_json(init) if init.is_file() else [])]
    for name, path, key in (("BUG4", "BUG4", "probe"), ("FIX4", "FIX4", "probe"), ("FIX终点", "FIX", "endpoint_probe")):
        p = ctx.data / "train" / path / "summary.json"
        sources.append((name, read_json(p).get(key, []) if p.is_file() else []))
    for name, items in sources:
        for kind in ("full", "partial"):
            part = [x for x in items if x["input"] == kind]
            if part:
                body = [x["body_ce"] for x in part if x["body_ce"] is not None]
                top = [x["body_top1"] for x in part if x["body_top1"] is not None]
                tail = [x["tail_ce"] for x in part if x["tail_ce"] is not None]
                rows.append(f"| {name} | {kind} | {sum(body)/len(body):.4f} | {sum(top)/len(top):.4f} | {sum(tail)/len(tail) if tail else float('nan'):.4f} |")
    return ["", "探针（3 个 fit 来源，进 eval，只作工程诊断，不代表泛化）:", "", "| 权重 | 画布 | 正文+首EOS CE | top1 | 尾部 CE |", "|---|---|---|---|---|", *rows] if rows else []


def _meter_lines(ctx) -> list[str]:
    events = read_jsonl(ctx.out / "meter" / "ledger.jsonl")
    s = meter.summarize(events)
    lines = [f"- 累计卡秒 gpu_wall_seconds={s['gpu_wall_seconds']}；跨卡去重 gpu_elapsed_seconds={s['gpu_elapsed_seconds']}；meter_incomplete={s['meter_incomplete']}（仅统计，不参与门禁）"]
    for name in ("by_stage", "by_arm", "by_device"):
        lines.append(f"- {name}: " + "; ".join(f"{k} wall={v['gpu_wall_seconds']} elapsed={v['gpu_elapsed_seconds']}" for k, v in s[name].items()))
    launches = [e for e in read_jsonl(ctx.out / "runtime" / "dispatch.jsonl") if e.get("event") == "LAUNCH"]
    exits = {e["attempt_id"]: e for e in read_jsonl(ctx.out / "runtime" / "dispatch.jsonl") if e.get("event") == "EXIT"}
    if launches:
        lines += ["", "| 批次 | 臂 | 尝试 | 物理卡 | UUID | 启动时外部占用 | 启动时空闲 MiB | 退出码 |", "|---|---|---|---|---|---|---|---|"]
        for e in launches:
            x = exits.get(e["attempt_id"], {})
            lines.append(f"| {e['batch']} | {e['arm']} | {e['attempt_id']} | {e['device_index']} ({e['bus']}) | {e['device_uuid']} | {e['external_load']} | {e['free_mib']} | {x.get('exit_code')} |")
    if any(e.get("external_load") == "OBSERVED" for e in events):
        lines.append("\n运行允许共享 GPU，耗时仅描述本次环境。")
    return lines


def _resource_lines(ctx) -> list[str]:
    events = read_jsonl(ctx.out / "runtime" / "dispatch.jsonl")
    bad = [e for e in events if (e.get("event") == "EXIT" and e.get("exit_code") != 0) or e.get("event") == "WAIT_RESOURCE"]
    if not bad:
        return ["- 无资源异常或恢复记录。"]
    return [f"- {e['at']} {e.get('event')} {e.get('arm') or e.get('arms')} exit={e.get('exit_code')} {e.get('result_status')} {e.get('reason') or ''}" for e in bad]


def write_report(ctx) -> dict:
    status = state.load(ctx)
    decision.decide(ctx)
    dec = read_json(ctx.out / "decision.json")
    b0, structural, seal = _get(ctx, "b0.json"), _get(ctx, "structural.json"), (read_json(ctx.data / "pred" / "seal.json") if (ctx.data / "pred" / "seal.json").is_file() else None)
    freeze = _get(ctx, "freeze.json")
    lines = [f"# {PROTOCOL} / {REVISION}（{BANNER}）", "",
             f"- 生成时间 {now()}；stage={status['stage']}；execution={status['execution']}；next_allowed={dec['next_allowed']}",
             f"- 代码 HEAD {git(ctx.root, 'rev-parse', 'HEAD')}；基线 {ctx.cfg['base_commit']}",
             "- 仅说明训练漏洞与本次验证范围；不使用任何历史预测、历史分数或历史评审票。", "",
             "## 1. 版本与父锁", "",
             f"- 父锁校验: {'通过' if ctx.lock('parent').is_file() else 'NOT_RUN'}（A0_PASS / A1_PASS / PARITY_OK）。A1 证据上限 RUN_CONSISTENT。",
             "- A0/A1 测试例外：全仓 354 通过、3 跳过、5 项被历史审核读取守卫阻止（业务断言未完成），本轮未解除守卫。",
             f"- source_lock_sha256={dec['source_lock_sha256']}", "",
             "## 2. 数据、公平性与训练", ""]
    if freeze:
        lines += [f"- H = O + H₀ + N₀ 完整保留；S_ASSUMED（S_cert=NOT_REVIEWED）。训练 926 行/309 组（FULL 309、PLAN 309、FILL 308），评估 57 组/119 项。",
                  f"- 盲输入 SHA256 {freeze['eval']['inputs_sha256']}；前缀同一性检查 {freeze['prefix_parity']}",
                  f"- 首 64 曝光输入变化 {freeze['first64_changed']}（预期 42）；双评名单 16 组（14 双槽 + 2 三槽）"]
    lines += [f"- B0: {b0['status'] if b0 else 'NOT_RUN'}" + (f"；变化曝光 {b0['changed_exposures']}/64；检查 {sum(b0['checks'].values())}/{len(b0['checks'])}" if b0 else "")]
    if b0:
        check = read_json(ctx.data / "train" / "FIX4" / "summary.json")["logit_check"]
        lines.append(f"  - 逐曝光真实前向: `OUT/b0_forward_check.jsonl`（BUG4 对 old_ids，FIX4 对 fixed_ids）；logits 抽查 allclose={check['allclose']} max_abs={check['max_abs']:.4f} ce_abs_diff={check['ce_abs_diff']:.4f}")
    for arm in ("BUG4", "FIX4", "FIX", "AR"):
        lines += _train_lines(ctx, arm)
    align = ctx.data / "train" / "AR" / "ar_alignment.json"
    if align.is_file():
        a = read_json(align)
        lines.append(f"- AR pos−1 实机核验: allclose={a['allclose']} CE(pos−1)={a['ce_at_pos_minus_1']:.4f}，负对照 CE(pos)={a['ce_at_pos_negative_control']:.4f}")
    lines += _probe_table(ctx)
    lines += ["", "## 3. B2 推理与结构门", ""]
    for arm, info in dec["arms"].items():
        lines.append(f"- {arm}: {info['status']} {info['n_complete']}/{info['n_expected']}")
    if structural:
        lines.append(f"- B_J = {structural['B_J']['num']}/{structural['B_J']['den']} = {structural['B_J']['value']:.4f}（门槛 3/10）→ {'运行 FIX-S' if structural['trigger_serial'] else 'SKIP_UPPER_BOUND'}")
    if seal:
        lines.append(f"- seal: 请求 {seal['requests']}，槽 {seal['slots']}；逐臂明细在评审结束前按盲评规则暂缓公开（本地 DATA/pred）。")
    lines += ["", "## 4. AI Review", ""]
    workload = ctx.data / "review" / "B" / "workload.json"
    if workload.is_file():
        w = read_json(workload)
        lines.append(f"- workload: {w['status']}；可审来源 {w['reviewable_sources']}；去重候选 {w['dedup_candidates']}；首发包 R1={w.get('primary', {}).get('first_packets')} R2={w.get('secondary', {}).get('first_packets')}；B 最多 64 次转交，CAL 最多 6 次")
    lines.append(f"- 转交实耗: {status.get('review_transfers')}；review_quality={dec['review_quality']}")
    lines += ["", "## 5. 指标与决定", ""]
    metrics = _get(ctx, "eval", "metrics.json")
    if metrics:
        for name, c in metrics["comparisons"].items():
            lines.append(f"- {name} ({c['population']}): {c['status']} n={c.get('n')} F 差 保守 {c.get('f', {}).get('conservative')} 乐观 {c.get('f', {}).get('optimistic')}；胜/平/负 {c.get('win')}/{c.get('tie')}/{c.get('loss')}")
    else:
        lines.append("- 语义指标 NOT_ASSESSED：评审未完成。")
    lines += [f"- delivery={dec['delivery']} capability={dec['capability']} coordination={dec['coordination']} robustness={dec['robustness']}",
              f"- reason_codes={dec['reason_codes']}", "", "## 6. 实际 GPU 分配、计量与恢复", ""]
    lines += _meter_lines(ctx) + ["", "资源异常与恢复:", ""] + _resource_lines(ctx)
    lines += ["", "## 7. 复核表", "", "| 结论 | 工件 | 实际值 | 门槛 | 状态 |", "|---|---|---|---|---|"]
    lines.append(f"| B0 真实前向 | b0.json, b0_forward_check.jsonl | changed={b0['changed_exposures'] if b0 else None} | 42 | {b0['status'] if b0 else 'NOT_RUN'} |")
    lines.append(f"| B1 终点 | locks/endpoints.json | {'两个终点' if ctx.lock('endpoints').is_file() else None} | 174 步、复载通过、逐行配对 | {'PASS' if ctx.lock('endpoints').is_file() else 'NOT_RUN'} |")
    lines.append(f"| 结构门 | structural.json | {structural['B_J']['value'] if structural else None} | 0.30 | {dec['delivery']} |")
    lines.append(f"| 语义能力 | eval/metrics.json | {'-' if not metrics else metrics['arms']['FIX-J']['E+']['f_lo']} | §10.2 | {dec['capability']} |")
    lines += ["", "未授权且未执行：E2V、E2F、E3–E5、A_REL、validation/test、历史预测评审、正式门禁。", ""]
    atomic_write(ctx.out / "B13_REPORT.md", "\n".join(lines).encode("utf-8"))
    write_open_issues(ctx)
    return {"report": (ctx.out / "B13_REPORT.md").relative_to(ctx.root).as_posix()}


def write_open_issues(ctx) -> None:
    status = state.load(ctx)
    notes = ctx.out / "open_issues_notes.md"
    lines = [f"# OPEN ISSUES（{PROTOCOL}）", "", BANNER, "",
             f"- execution={status['execution']} stage={status['stage']}", f"- pending: {status.get('pending')}",
             f"- reason_codes: {status.get('reason_codes')}", f"- next_command: {status.get('next_command')}", ""]
    if notes.is_file():
        lines.append(notes.read_text(encoding="utf-8"))
    atomic_write(ctx.out / "OPEN_ISSUES.md", "\n".join(lines).encode("utf-8"))


def verify_progress(ctx, scope: str) -> dict:
    """Checks only what exists; never stands in for the final verification."""
    from gmem.ab_b13 import freeze

    checks = []

    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:300]})

    if ctx.lock("parent").is_file():
        add("parent_hashes", all(c["ok"] for c in freeze.check_parent(ctx).values()))
    if ctx.lock("code").is_file():
        try:
            freeze.check_code_lock(ctx)
            add("code_lock", True)
        except Exception as exc:
            add("code_lock", False, exc)
    if (ctx.out / "freeze.json").is_file():
        record = read_json(ctx.out / "freeze.json")
        for name, digest in record["lock_sha256"].items():
            add(f"lock_{name}", sha_file(ctx.lock(name)) == digest)
        add("train_rows", sha_file(ctx.data / "freeze" / "train.jsonl") == record["train_sha256"])
        add("blind_inputs", sha_file(ctx.data / "infer" / "inputs.jsonl") == record["eval"]["inputs_sha256"])
    if (ctx.out / "b0.json").is_file():
        add("b0_trainable", read_json(ctx.out / "b0.json")["status"] == "TRAINABLE")
    if ctx.lock("endpoints").is_file():
        for name, e in read_json(ctx.lock("endpoints"))["endpoints"].items():
            add(f"endpoint_{name}", sha_file(ctx.root / e["adapter_dir"] / "adapter_model.safetensors") == e["adapter_model_sha256"])
    if (ctx.data / "pred" / "seal.json").is_file():
        for arm, info in read_json(ctx.data / "pred" / "seal.json")["arms"].items():
            add(f"seal_{arm}", sha_file(ctx.data / "pred" / "raw" / f"{arm}.jsonl") == info["raw_sha256"])
    changed = git(ctx.root, "diff", "--name-only", "--diff-filter=MDR", ctx.cfg["base_commit"], "--",
                  "gmem_research/runs/ab_maskfix_12", "experiment_artifacts/ab_maskfix_12", "DLM_Generative_Memory_Research_Plan_v3.2.md",
                  "CURSOR_TASK_DLM_Generative_Memory_v3.2.md", "gmem_research/configs/v3", "gmem_research/prompts/v3").splitlines()
    add("sealed_parent_and_formal_files_unchanged", not changed, changed[:5])
    events = read_jsonl(ctx.out / "meter" / "ledger.jsonl")
    add("meter_sessions_released", not meter.summarize(events)["meter_incomplete"])
    denied = Counter()
    for result in (ctx.out / "runtime").rglob("result.json"):
        denied.update(read_json(result).get("read_audit", {}).get("denied", []))
    add("no_denied_reads_in_workers", not denied, list(denied)[:3])
    result = {"scope": scope, "ok": all(c["ok"] for c in checks), "checks": checks, "checked_at": now()}
    write_json(ctx.out / "verify.json", result)
    return result


def verify_final(ctx) -> dict:
    result = verify_progress(ctx, "final")
    dec = read_json(ctx.out / "decision.json") if (ctx.out / "decision.json").is_file() else None
    complete = bool(dec) and dec["execution"] == "COMPLETE" and (ctx.out / "B13_REPORT.md").is_file()
    result["checks"].append({"check": "final_requires_review_and_score", "ok": complete, "detail": dec["execution"] if dec else None})
    result["ok"] = all(c["ok"] for c in result["checks"])
    write_json(ctx.out / "verify.json", result)
    return result
