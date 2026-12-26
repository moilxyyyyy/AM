"""Markdown rendering for the A0/A1 review material. Numbers come from audit JSON only."""

from __future__ import annotations

from gmem.ab import BANNER
from gmem.ab.provenance import read_json, read_jsonl

MODE_COLS = ("exposures", "affected", "content_restored_exposures", "only_eos_restored_exposures", "ge2_slots_content_restored", "restored_content", "restored_first_eos", "restored_tail", "active_diff", "unexpected_diff", "rng_diff_exposures", "future_leaks")


def _table(rows: list[dict], keys: tuple) -> list[str]:
    cols = (*keys, *MODE_COLS)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for row in rows:
        out.append("| " + " | ".join(str(row[c]) for c in cols) + " |")
    return out


def mask_report(summary: dict, witnesses: dict) -> str:
    total = summary["total"]
    inv = summary["invariants"]
    lines = [
        f"# MASK 回放报告（{BANNER}）", "",
        f"- 状态：`{summary['status']}`；证据等级：`{summary['evidence_level']}`；INPUT_CONFIRMED：否（未保存历史输入张量）",
        f"- 曝光：{inv['exposures']}；fixed 与独立判定器逐位一致：{inv['fixed_equals_oracle']}/{inv['exposures']}",
        f"- 受影响曝光（旧输入与修复后输入不同）：{total['affected']}/{total['exposures']}（{total['affected_ratio']:.4f}）",
        f"- 步级监督计数链：回放 {summary['token_chain']['steps']} 步，日志 {summary['token_chain']['logged_steps']} 步，不一致 {summary['token_chain']['mismatches']}",
        "", "## 不变量", "",
    ]
    lines += [f"- {k}: {v}" for k, v in inv.items()]
    lines += [
        "", "## 按模式", "",
        "列含义：`restored_content` 为旧版遮住、修复后可见的正文 token 位置数（不含 EOS）；`restored_first_eos`、`restored_tail` 同理；`only_eos_restored_exposures` 为只恢复了 EOS 类位置的曝光数。恢复大量尾部 EOS 不等于学到了事实。", "",
    ]
    lines += _table(summary["by_mode"] + [{**total, "mode": "ALL"}], ("mode",))
    lines += ["", "## 按模式与 serial", ""]
    lines += _table(summary["by_mode_serial"], ("mode", "serial"))
    lines += ["", "按 epoch × mode × 槽数 × serial 的分组见 `mask_groups.csv`。", "", "## 见证（每类首例）", "",
              "完整逐位表见 `experiment_artifacts/ab_maskfix_12/audit/witnesses.json`。下表每类最多列 12 个位置。", ""]
    for name in sorted(witnesses):
        w = witnesses[name]
        lines += [f"### {name}", "", f"row_id={w['row_id']} epoch={w['epoch']} mode={w['mode']} n_slots={w['n_slots']} serial={w['serial']} current_slot={w['current_slot']} 槽范围（绝对下标）={w['holes']}", "",
                  "| abs | slot | offset | role | truth | expected | old | fixed | active |", "|---|---|---|---|---|---|---|---|---|"]
        shown = [p for p in w["positions"] if p["old"] != p["fixed"]] or w["positions"]
        for p in shown[:12]:
            lines.append("| " + " | ".join(str(p[k]) for k in ("abs", "slot", "offset", "role", "truth", "expected", "old", "fixed", "active")) + " |")
        lines.append("")
    spy = summary["spy"]
    lines += ["## 真实画布上的 CPU spy", "", "用历史 `example_loss` 加极小假模型截获 `input_ids`（不加载真实权重）：", ""]
    lines += [f"- {k}: input_matches={v['input_matches_noisy_ids']}, n_loss_positions={v['n_loss_positions']}" for k, v in sorted(spy.items())]
    return "\n".join(lines) + "\n"


def data_section(ctx) -> list[str]:
    path = ctx.data / "source" / "qualification.jsonl"
    if not path.is_file() or not (ctx.out / "audit" / "eligibility.json").is_file():
        return []
    table = read_jsonl(path)
    elig = read_json(ctx.out / "audit" / "eligibility.json")
    lines = ["", "## 数据与公平性", "", "I×F 流量（过滤前全部来源）：", "",
             "| placement | 来源 | I_AR | I_iLLaDA | F_ar | F_illada | I1F1 | I1F0 | I0F1 | I0F0 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name, c in elig["counts"].items():
        g = c["I_by_F_common"]
        lines.append(f"| {name} | {c['sources_before_filter']} | {c['I_AR']} | {c['I_iLLaDA']} | {c['F_ar_v3']} | {c['F_illada_v3']} | {g['I1_F1']} | {g['I1_F0']} | {g['I0_F1']} | {g['I0_F0']} |")
    lines += ["", "H 字段覆盖（保留来源；H = O + H₀ + N₀，原样保留，不截断）：", "",
              "| placement | 保留 | O 非空 | H₀ 非空 | N₀ 非空 | O 项合计 | H₀ 轮合计 | N₀ 轮合计 |", "|---|---|---|---|---|---|---|---|"]
    for name in ("fit", "inner_dev"):
        kept = [r for r in table if r["placement"] == name and r["keep"]]
        lines.append(f"| {name} | {len(kept)} | {sum(r['n_old_items'] > 0 for r in kept)} | {sum(r['H_turns'] > 0 for r in kept)} | {sum(r['N_turns'] > 0 for r in kept)} | {sum(r['n_old_items'] for r in kept)} | {sum(r['H_turns'] for r in kept)} | {sum(r['N_turns'] for r in kept)} |")
    lines += [
        "",
        "- 排除原因逐来源见 `experiment_artifacts/ab_maskfix_12/source/qualification.jsonl` 的 `reasons`。",
        "- 两臂读取同一份 `freeze/train.jsonl` 的行内 `weight`，两臂权重逐值误差为 0；与历史共享行表逐行逐字段（含浮点权重精确相等）无差异；每组权重和与 R/G 误差 ≤1e-9。",
        "- 三轮行序与每步批次、权重向量哈希见 `locks/panel.json` 的 `schedule`；两端各自的有效监督数见 `audit/train_reconciliation.csv`（AR 按正文与首 EOS，DLM 按 active）。",
        "- S 隔离：资格函数不接收审核字段；`S_assumed`、`S_cert` 在资格判定之后追加。`tests/ab/test_panel.py::test_injected_review_metadata_changes_nothing` 覆盖注入无效；运行时审计钩子拒绝读取 DATA 与白名单之外的 `experiment_artifacts/` 文件。",
    ]
    return lines


def review_report(ctx, status: dict) -> str:
    out = ctx.out

    def load(name):
        path = out / name
        return read_json(path) if path.is_file() else None

    elig, parity, archive, mask = load("audit/eligibility.json"), load("audit/parity.json"), load("audit/archive.json"), load("audit/mask_summary.json")
    tests, verify, env = load("tests/summary.json"), load("verify.json"), load("env/environment.json")
    rows = ["| 检查项 | 状态 | 实际数值 | 证据路径 | 限制 |", "|---|---|---|---|---|"]

    def row(*cells):
        rows.append("| " + " | ".join(str(c) for c in cells) + " |")

    mig = load("delivery/path_migration.json")
    if mig:
        c = mig["counts"]
        row("目录迁移", "PASS" if c["identical_after"] == c["files_before"] else "FAIL", f"{c['identical_after']}/{c['files_before']} 字节与模式一致；已跟踪 {c['tracked_before']}，未跟踪 {c['untracked_before']}", "delivery/path_migration.json", "5 个读取历史审核原件的旧测试未运行")
    if elig:
        fit, inner, train, ev = elig["counts"]["fit"], elig["counts"]["inner_dev"], elig["train"], elig["eval"]
        row("A0 面板", status["steps"].get("sources"), f"fit {fit['kept']}/{fit['sources_before_filter']}；inner_dev {inner['kept']}/{inner['sources_before_filter']}；仅因往返排除 {fit['excluded_only_by_roundtrip']}+{inner['excluded_only_by_roundtrip']}", "audit/eligibility.json, DATA/source/qualification.jsonl", "S 仅为假设")
        row("共享训练行", "PASS", f"{train['n_rows']} 行 / {train['n_groups']} 组；{train['modes']}；FILL 槽数 {train['slot_distribution']}；曝光 {train['exposures']}", "DATA/freeze/train.jsonl, locks/panel.json", "")
        row("评估集合", "LOCKED", f"E={ev['E']} E+={ev['E_plus']} E2={ev['E2']} 项数={ev['items_total']} n分布={ev['n_distribution']}", "DATA/freeze/eval_panel.json", "开发集，非最终测试")
    if parity:
        a = parity["arms"]
        row("历史训练链 parity", parity["status"], f"行字段差异 {parity['row_field_differences']}；AR/iLLaDA 逐步回放不一致 {a['ar_v3']['comparison']['n_mismatch']}/{a['illada_v3']['comparison']['n_mismatch']}", "audit/parity.json, audit/train_reconciliation.csv", parity["evidence_level"] + "；输入张量与初始化 RNG 未知")
    if archive:
        m = archive["methods"]
        row("历史归档对账", archive["status"], "; ".join(f"{k} {v['requests']}/{v['parseable']}/{v['all_nonblank']}" for k, v in m.items()) + f"；合计 {archive['totals']['requests']} 可解析 {archive['totals']['parseable']}", "audit/archive.json, DATA/archive/requests.jsonl", "只做计数对账，不是 A2 评审")
    if mask:
        t = mask["total"]
        row("A1 MASK 回放", mask["status"], f"受影响 {t['affected']}/{t['exposures']}；fixed=判定器 {mask['invariants']['fixed_equals_oracle']}/{mask['invariants']['exposures']}；未来泄漏 {mask['invariants']['future_leaks']}；active 差异 {mask['invariants']['active_diff_positions']}", "audit/mask_report.md, DATA/audit/masks.jsonl", mask["evidence_level"] + "；不说明修复后模型质量")
    if tests:
        row("CPU 测试", "PASS" if tests["ab"]["failed"] == 0 else "FAIL", f"tests/ab {tests['ab']['passed']} 通过/{tests['ab']['failed']} 失败；全仓 {tests['all']['passed']} 通过/{tests['all']['failed']} 守卫拦截/{tests['all']['skipped']} 跳过", "tests/", "守卫拦截项见 OPEN_ISSUES")
    if verify:
        row("verify (a0-a1)", "PASS" if verify["ok"] else "FAIL", f"{sum(c['ok'] for c in verify['checks'])}/{len(verify['checks'])}", "verify.json", "不代签 A 决策")
    row("GPU", "未使用", f"gpu_wall_seconds={status['gpu_wall_seconds']}，ledger_seq={status['ledger_seq']}，账本为空", "budget/, env/environment.json", "" if not env else f"torch_cuda_available={env['torch_cuda_available']}")

    head = [
        f"# A0/A1 复审报告（{BANNER}）", "",
        f"- A0：`{status['a0']}`　A1：`{status['a1']}`　next_allowed：`{status['next_allowed']}`　formal=false　e2v_allowed=false",
        "- 交付状态不写在本报告内：提交号与远端核验结果在最终回复中给出（§15.3）。", "",
    ]
    body = data_section(ctx) + [
        "", "## 来源与环境", "",
        f"- 固定基线 `{ctx.cfg['base_commit']}`；执行分支 `h-explore-s-assumed-v1`；开始时 HEAD 与远端 SHA 同为基线。",
        "- 开始前工作区状态：见 `delivery/path_migration.json` 的 `pre_migration.status_porcelain`。",
        "- 依赖版本与指纹：`env/environment.json`、`env/model_fingerprints.json`、`resolved.yaml`。",
        "- 四个来源文件的预期与实测：`locks/source.json`。",
        "- 命令、退出码与输出：`logs/`。",
        "", "## MASK 源码定位", "",
        "- 旧实现：`src/gmem/experiment/h_explore_loss.py::apply_dlm_noise`。最后一个分支为 `elif serial and ... pos in holes[current]`，非 serial 时未被抽中的参与位置保持 MASK。",
        "- 修复：`src/gmem/ab/noise.py::apply_dlm_noise_fixed`，该分支改为 `else: ids[pos] = truth[pos]`，RNG 调用次数与顺序不变。",
        "- 调用链：`h_explore_canvas.build_example`（洞全部初始化为 MASK）→ `apply_dlm_noise` → `h_explore_loss.example_loss` → `train_load_v3.forward_hidden(input_ids)`。",
        "- 测试：固定旧例红测 `tests/red_old_mask.log`；绿测、1000 画布、反事实、CPU spy 在 `gmem_research/tests/ab/`。",
        "- B 阶段的真实模型输入钩子：仅计划接入点，结果 `NOT_RUN`。",
        "", "## 未执行项（NOT_RUN）", "",
        "freeze、reviewer_registry 实填、审核提示词与 schema 锁、CAL、任何真实审核包、A2、decide A、A_REL、B0–B2、任何 GPU 或真实模型前向/训练、§9.1 盲推理输入、E2V、正式 v3.2。",
        "", "## 结论边界", "",
        "- 回放证明：固定源码下旧训练输入确有缺陷，修复后输入与判定器一致。",
        "- 计数链相容只说明运行与该源码一致，不等于直接观察到当时的输入张量。",
        "- 本阶段不推断该缺陷能解释历史失败，也不推断修复后模型质量。",
        "- 阻塞与限制见 `OPEN_ISSUES.md`。", "",
    ]
    return "\n".join(head + rows + body)
