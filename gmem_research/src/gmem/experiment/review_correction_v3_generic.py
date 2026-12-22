"""Generic v3 Round 1 targeted correction packages and candidate merge.

Batch identity, prompt SHA, and queue SHA are read from the batch manifest.
This module does not hard-code inner-dev-N hashes, write inbox files, import a
batch, generate a ChatGPT packet, or change receipts, ledgers, G0, or G1.
Original submissions stay read-only. Merge candidates are written only to a
separate output directory.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from gmem.experiment.review import (
    REVIEW_PROTOCOL_V3,
    _index_submission,
    _validate_decision_row,
    parse_visible_text,
    sha_file,
)
from gmem.experiment.review_correction_v3 import diagnose_row, inspect_zip, load_jsonl, write_zip
from gmem.manifests import atomic_write, write_json

ROUND1_FIELDS = (
    "row_key",
    "decision",
    "reason",
    "support_paths",
    "scope",
    "dependency",
    "reviewer",
    "reviewer_role",
    "model_version",
    "prompt_sha256",
    "queue_sha256",
    "round",
    "submitted_at",
)
LOCKED_FIELDS = (
    "row_key",
    "reviewer",
    "reviewer_role",
    "model_version",
    "prompt_sha256",
    "queue_sha256",
    "round",
    "submitted_at",
)
CHANGE_FIELDS = ("decision", "reason", "scope", "dependency", "support_paths")
POLICY_SHA = "171e94515a63b8525919ff20ee504349dd39f1a234ecfeafb107d96705bffcbe"


def load_jsonl_lines(path: Path) -> list[tuple[str, dict]]:
    loaded = []
    text = Path(path).read_text(encoding="utf-8")
    for line_no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            raise ValueError(f"{path} has a blank line at {line_no}")
        loaded.append((line, json.loads(line)))
    return loaded


def write_jsonl_rows(path: Path, rows: list[dict]) -> str:
    text = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows)
    atomic_write(path, text)
    return sha_file(path)


def manifest_reviewer_shas(manifest: dict, reviewer: str) -> tuple[str, str]:
    prompt_sha = (manifest.get("prompt_sha256") or {}).get(reviewer)
    queue_sha = (manifest.get("reviewer_queue_sha256") or {}).get(reviewer)
    if not isinstance(prompt_sha, str) or not prompt_sha:
        raise ValueError(f"manifest is missing {reviewer} prompt SHA")
    if not isinstance(queue_sha, str) or not queue_sha:
        raise ValueError(f"manifest is missing {reviewer} queue SHA")
    return prompt_sha, queue_sha


def require_v3_manifest(manifest: dict, batch_id: str | None = None) -> None:
    if manifest.get("review_protocol") != REVIEW_PROTOCOL_V3:
        raise ValueError("generic v3 correction requires gmem-ai-grok-gemini-chatgpt-v3")
    if batch_id is not None and manifest.get("batch_id") != batch_id:
        raise ValueError("manifest batch_id mismatch")
    if not manifest.get("batch_id"):
        raise ValueError("manifest is missing batch_id")


def diagnose_submission(
    rows: list[dict],
    queue_rows: list[dict],
    manifest: dict,
    reviewer: str,
) -> dict:
    require_v3_manifest(manifest)
    expected = [row["row_key"] for row in queue_rows]
    if [row.get("row_key") for row in rows] != expected:
        raise ValueError("submission row_key order does not match the queue")
    queue_by_key = {row["row_key"]: row for row in queue_rows}
    expected_set = set(expected)
    failed_rows = []
    overflow_lines = []
    illegal_atoms = 0
    overflow_atoms = 0
    errors = {}
    for line_no, row in enumerate(rows, 1):
        diagnosis = diagnose_row(row, queue_by_key[row["row_key"]], manifest, expected_set, reviewer)
        if diagnosis["ok"]:
            continue
        diagnosis["submission_line"] = line_no
        diagnosis["row_key"] = row["row_key"]
        failed_rows.append(diagnosis)
        errors[diagnosis["error"]] = errors.get(diagnosis["error"], 0) + 1
        illegal_atoms += len(diagnosis["illegal_spans"])
        overflow = [
            span
            for span in diagnosis["illegal_spans"]
            if span.get("issue") == "dialogue_begin_end_out_of_range"
        ]
        if overflow:
            overflow_lines.append(line_no)
            overflow_atoms += len(overflow)
    batch_ok = False
    batch_error = None
    try:
        _index_submission(rows, expected_set, reviewer, manifest, queue_by_key)
        batch_ok = True
    except Exception as exc:
        batch_error = str(exc)
    return {
        "ok": batch_ok and not failed_rows,
        "batch_ok": batch_ok,
        "batch_error": batch_error,
        "n_rows": len(rows),
        "n_failed_rows": len(failed_rows),
        "failed_lines": [item["submission_line"] for item in failed_rows],
        "overflow_lines": overflow_lines,
        "n_illegal_atoms": illegal_atoms,
        "n_overflow_atoms": overflow_atoms,
        "errors": errors,
        "failed_rows": failed_rows,
    }


def _enrich_illegal_span(span: dict, queue_row: dict) -> dict:
    enriched = dict(span)
    ref = span.get("ref")
    blocks = parse_visible_text(queue_row.get("visible_text") or "")
    block = blocks.get(ref) if isinstance(ref, str) else None
    if block is not None:
        enriched["parsed_kind"] = block.get("kind")
        enriched["parsed_role"] = block.get("role")
        enriched["parsed_body"] = block.get("text")
        enriched["parsed_body_len"] = len(block.get("text") or "")
        submitted = span.get("submitted_span") or {}
        begin, end = submitted.get("begin"), submitted.get("end")
        text = block.get("text") or ""
        if type(begin) is int and type(end) is int and 0 <= begin < end:
            clipped_end = min(end, len(text))
            if begin < clipped_end:
                enriched["submitted_quote_clipped"] = text[begin:clipped_end]
    return enriched


def build_flagged_rows(
    rows: list[dict],
    queue_rows: list[dict],
    manifest: dict,
    reviewer: str,
) -> list[dict]:
    report = diagnose_submission(rows, queue_rows, manifest, reviewer)
    queue_by_key = {row["row_key"]: row for row in queue_rows}
    flagged = []
    for item in report["failed_rows"]:
        queue_row = queue_by_key[item["row_key"]]
        original = next(row for row in rows if row["row_key"] == item["row_key"])
        flagged.append(
            {
                "submission_line": item["submission_line"],
                "row_key": item["row_key"],
                "action_id": queue_row.get("action_id"),
                "item": queue_row.get("item"),
                "original_decision": original.get("decision"),
                "original_reason": original.get("reason"),
                "original_support_paths": original.get("support_paths"),
                "error": item["error"],
                "illegal_spans": [_enrich_illegal_span(span, queue_row) for span in item["illegal_spans"]],
                "allowed_change": "support_paths_unless_decision_no_longer_holds",
            }
        )
    return flagged


def correction_prompt_text(
    *,
    reviewer: str,
    batch_id: str,
    view: str,
    n_rows: int,
    max_lines: int,
) -> str:
    if reviewer == "grok_cursor_ask":
        title = f"# Grok 4.7（Cursor Ask）｜{batch_id} 主审证据区间纠错 Prompt"
        identity = (
            "你是本研究的 Grok 主审核模型。固定 reviewer ID=`grok_cursor_ask`，"
            "reviewer_role=`primary`，round=1。预期模型 UI 标签为 `Grok 4.7`。"
            "执行平台为 Cursor，模式为 Ask，配置为 500K Long Context。"
        )
        isolation = (
            "本次只处理我在当前独立 Cursor Chat 中手动附加的本纠错包文件。"
            "不得查看、询问、推断或迎合 Gemini/ChatGPT 的输出。"
        )
        original_prompt = "grok_primary.md"
        model_line = "`model_version` 必须为实际界面标签；若界面不是 `Grok 4.7`，停止并报告。"
        role_line = "`reviewer` 必须精确为 `grok_cursor_ask`，`reviewer_role` 必须为 `primary`。"
        prompt_sha_field = "manifest.prompt_sha256.grok_cursor_ask"
        queue_sha_field = "manifest.reviewer_queue_sha256.grok_cursor_ask"
        model_value = "Grok 4.7"
    elif reviewer == "gemini_web":
        title = f"# Gemini 网页版｜{batch_id} 双评定点纠错 Prompt"
        identity = (
            "你是本研究的 Gemini 独立复核模型。固定 reviewer ID=`gemini_web`，"
            "reviewer_role=`secondary`，round=1。"
        )
        isolation = "不得查看或询问 Grok/ChatGPT 输出，不得使用外部知识，不得访问未提供的 gold、validation 或其他视图文件。"
        original_prompt = "gemini_secondary.md"
        model_line = "`model_version` 必须保持 `original_submission.jsonl` 中的原值，不要改写成其他 UI 标签。"
        role_line = "`reviewer` 必须精确为 `gemini_web`，`reviewer_role` 必须为 `secondary`。"
        prompt_sha_field = "manifest.prompt_sha256.gemini_web"
        queue_sha_field = "manifest.reviewer_queue_sha256.gemini_web"
        model_value = "保持原值"
    else:
        raise ValueError("generic v3 Round 1 correction supports only grok_cursor_ask or gemini_web")
    return f"""{title}

{identity} 你是 AI 模型审核者，不是人类审核员。

## 数据边界

本次不是重新审核整个 `{batch_id}` 队列。你只处理本纠错包中的 {n_rows} 条记录。本会话只能处理 view={view}。{isolation}

同时遵守附件 `submitted_at_raw_policy.md`：`submitted_at` 必须原样保留 `original_submission.jsonl` 中对应行的原始 JSON 值。不要补填时间，不要把 `null` 改成时间，也不要改写已有时间字符串。该政策优先于旧 Prompt 中要求操作者补填 UTC 的文字。

## 附件

- `correction_queue.jsonl`：待纠错行的完整原始队列记录，含 `row_key`、`task`、`view`、`action_id`、`item`、`visible_text`、`visible_hash`、`round`。
- `original_submission.jsonl`：这些行此前的原始审核结果。
- `flagged_citations.json`：此前未通过区间合法性检查的引用。
- `{original_prompt}`：原始证据审核规则。除本纠错说明外，判断标准仍以该文件为准。
- `manifest.json`：原始批次 manifest。只用于复制其中的 SHA 与身份字段。
- `submitted_at_raw_policy.md`：`submitted_at` 原始值保留规则。

## 任务

1. 逐行重新阅读完整 `visible_text`、`item` 和 `action_id`。
2. 重新确认合法的 `begin`/`end`。对话引用必须针对该 ref 去掉 `user:` / `assistant:` 角色前缀后的可见正文：0-based，end-exclusive，按 Python Unicode code point 计数。O 引用不带 begin/end。
3. 只引用当前 `visible_text` 中真实存在的 ref 和真实存在的字符区间。不得编造 ref 或区间，不得跨 turn，不得引用其他视图或其他批次。
4. **禁止**机械减去固定数字，也不得在未重新阅读原文的情况下把越界 `end` 直接改成正文长度。
5. 原则上只修改 `support_paths`。如果重新阅读后发现原 `decision` 本身也不成立，允许按正式协议重新判断 `decision`/`reason`，但必须给出新的合法路径或空路径，不得为了通过校验而编造证据。
6. `row_key`、`reviewer`、`reviewer_role`、`model_version`、`prompt_sha256`、`queue_sha256`、`round`、`submitted_at` 必须保持 `original_submission.jsonl` 中的原值。
7. 每个输入 `row_key` 恰好输出一行完整 13 字段 JSONL，保持 `correction_queue.jsonl` 顺序。不得输出其他 `row_key`，不得漏行、重复或新增。

本包共 {n_rows} 行。每次最多输出 {max_lines} 行 JSONL。若本包超过 {max_lines} 行，输出前 {max_lines} 行后停止，等待操作者发送“继续下一段”；下一段从紧接的下一条记录开始。不得重置顺序。

## 输出

只返回 JSONL，不要 Markdown、标题、解释或代码围栏。

每行格式必须与原始导入契约兼容：

``` json
{{"row_key":"原值","decision":"YES|NO|UNCLEAR|CONFLICT","reason":"允许的 reason code","support_paths":[],"scope":"personal|project|unknown","dependency":"linked|independent_same_subject|unrelated|unknown","reviewer":"原值","reviewer_role":"原值","model_version":"{model_value}","prompt_sha256":"复制 {prompt_sha_field}","queue_sha256":"复制 {queue_sha_field}","round":1,"submitted_at":"保持 original_submission.jsonl 中的原值"}}
```

硬性约束：

- {role_line}
- {model_line}
- `round` 必须仍为 `1`。
- `prompt_sha256` 必须复制原始 `{prompt_sha_field}`，不要填写本纠错 Prompt 的 SHA。
- `queue_sha256` 必须复制原始 `{queue_sha_field}`。
- `support_paths` 必须使用正式对象格式。
- 不要添加 signature 或其他新字段。
"""


def build_round1_correction_package(
    *,
    original_submission: Path,
    queue_path: Path,
    batch_manifest: Path,
    original_prompt: Path,
    policy_path: Path,
    output_dir: Path,
    reviewer: str,
    expected_original_sha: str | None = None,
) -> dict:
    original_submission = Path(original_submission)
    queue_path = Path(queue_path)
    batch_manifest = Path(batch_manifest)
    output_dir = Path(output_dir)
    if output_dir.resolve() == original_submission.resolve().parent:
        raise ValueError("correction package output directory must be separate from the original submission")
    if "inbox" in output_dir.resolve().parts:
        raise ValueError("correction package must not write into the formal inbox")
    original_sha = sha_file(original_submission)
    if expected_original_sha and original_sha != expected_original_sha:
        raise ValueError("original submission SHA mismatch")
    manifest = json.loads(batch_manifest.read_text(encoding="utf-8"))
    require_v3_manifest(manifest)
    prompt_sha, queue_sha = manifest_reviewer_shas(manifest, reviewer)
    if sha_file(original_prompt) != prompt_sha:
        raise ValueError("original prompt SHA does not match the manifest")
    if sha_file(queue_path) != queue_sha:
        raise ValueError("queue SHA does not match the manifest")
    if sha_file(policy_path) != POLICY_SHA:
        raise ValueError("submitted_at policy SHA mismatch")

    original_loaded = load_jsonl_lines(original_submission)
    queue_rows = load_jsonl(queue_path)
    original_rows = [row for _line, row in original_loaded]
    flagged = build_flagged_rows(original_rows, queue_rows, manifest, reviewer)
    if not flagged:
        raise ValueError("no illegal rows found for a correction package")
    flagged_keys = [item["row_key"] for item in flagged]
    queue_by_key = {row["row_key"]: row for row in queue_rows}
    original_by_key = {row["row_key"]: row for row in original_rows}
    correction_queue = [queue_by_key[key] for key in flagged_keys]
    original_subset = [original_by_key[key] for key in flagged_keys]

    output_dir.mkdir(parents=True, exist_ok=True)
    prompt_name = (
        "grok_primary_span_correction.md" if reviewer == "grok_cursor_ask" else "gemini_secondary_correction.md"
    )
    zip_name = (
        "grok_primary_correction.zip" if reviewer == "grok_cursor_ask" else "gemini_secondary_correction.zip"
    )
    original_prompt_name = "grok_primary.md" if reviewer == "grok_cursor_ask" else "gemini_secondary.md"
    max_lines = 10 if reviewer == "grok_cursor_ask" else 20
    prompt_text = correction_prompt_text(
        reviewer=reviewer,
        batch_id=manifest["batch_id"],
        view=manifest["view"],
        n_rows=len(flagged_keys),
        max_lines=max_lines,
    )
    (output_dir / prompt_name).write_text(prompt_text, encoding="utf-8")
    (output_dir / original_prompt_name).write_bytes(Path(original_prompt).read_bytes())
    (output_dir / "submitted_at_raw_policy.md").write_bytes(Path(policy_path).read_bytes())
    (output_dir / "manifest.json").write_bytes(batch_manifest.read_bytes())
    write_jsonl_rows(output_dir / "correction_queue.jsonl", correction_queue)
    write_jsonl_rows(output_dir / "original_submission.jsonl", original_subset)
    write_json(output_dir / "flagged_citations.json", flagged)

    package = {
        "batch_id": manifest["batch_id"],
        "correction_prompt_file": prompt_name,
        "correction_prompt_sha256": sha_file(output_dir / prompt_name),
        "correction_queue_sha256": sha_file(output_dir / "correction_queue.jsonl"),
        "flagged_citations_sha256": sha_file(output_dir / "flagged_citations.json"),
        "human_signed": False,
        "import_prompt_sha256_must_remain": prompt_sha,
        "import_queue_sha256_must_remain": queue_sha,
        "import_round_must_remain": 1,
        "manifest_sha256": sha_file(output_dir / "manifest.json"),
        "n_illegal_atoms": sum(len(item["illegal_spans"]) for item in flagged),
        "n_rows": len(flagged_keys),
        "note": "Correction prompt SHA is for audit only. Returned records that may later be merged must keep the original prompt_sha256, queue_sha256, round=1, and the original submitted_at. Reviewers must independently re-read each flagged row; this package does not authorize mechanical span edits.",
        "original_complete_submission_sha256": original_sha,
        "original_prompt_file": original_prompt_name,
        "original_prompt_sha256": prompt_sha,
        "original_queue_sha256": queue_sha,
        "package_original_submission_sha256": sha_file(output_dir / "original_submission.jsonl"),
        "purpose": "targeted_round1_correction",
        "review_protocol": manifest["review_protocol"],
        "reviewer": reviewer,
        "reviewer_role": "primary" if reviewer == "grok_cursor_ask" else "secondary",
        "row_keys": flagged_keys,
        "run": "v3_pilot42_reaudit_grok01",
        "signed_by_agent": False,
        "submitted_at_policy_file": "submitted_at_raw_policy.md",
        "submitted_at_policy_sha256": POLICY_SHA,
        "view": manifest["view"],
    }
    write_json(output_dir / "package_manifest.json", package)
    members = {
        prompt_name: (output_dir / prompt_name).read_bytes(),
        original_prompt_name: (output_dir / original_prompt_name).read_bytes(),
        "correction_queue.jsonl": (output_dir / "correction_queue.jsonl").read_bytes(),
        "original_submission.jsonl": (output_dir / "original_submission.jsonl").read_bytes(),
        "flagged_citations.json": (output_dir / "flagged_citations.json").read_bytes(),
        "manifest.json": (output_dir / "manifest.json").read_bytes(),
        "package_manifest.json": (output_dir / "package_manifest.json").read_bytes(),
        "submitted_at_raw_policy.md": (output_dir / "submitted_at_raw_policy.md").read_bytes(),
    }
    zip_path = output_dir / zip_name
    write_zip(zip_path, members)
    disk = {name: output_dir / name for name in members}
    zip_report = inspect_zip(zip_path, list(members), disk)
    if not zip_report["ok"]:
        raise ValueError("correction ZIP inspection failed")
    if sha_file(original_submission) != original_sha:
        raise ValueError("original submission changed while building the correction package")
    package["zip_file"] = zip_name
    package["zip_sha256"] = sha_file(zip_path)
    package["zip_members"] = list(members)
    return package


def validate_round1_correction_return(
    correction_rows: list[dict],
    allowed_keys: list[str],
    original_by_key: dict[str, dict],
    queue_by_key: dict[str, dict],
    manifest: dict,
    reviewer: str,
    correction_prompt_sha: str | None = None,
) -> None:
    if [row.get("row_key") for row in correction_rows] != list(allowed_keys):
        raise ValueError("correction return row_key order mismatch")
    prompt_sha, queue_sha = manifest_reviewer_shas(manifest, reviewer)
    for row in correction_rows:
        missing = [field for field in ROUND1_FIELDS if field not in row]
        extra = [field for field in row if field not in ROUND1_FIELDS]
        if missing or extra or len(row) != 13:
            raise ValueError("correction row must contain exactly 13 fields")
        original = original_by_key[row["row_key"]]
        for field in LOCKED_FIELDS:
            if row.get(field) != original.get(field):
                raise ValueError(f"correction row changed locked field {field}")
        if correction_prompt_sha and row.get("prompt_sha256") == correction_prompt_sha:
            raise ValueError("correction prompt SHA must not replace the formal prompt SHA")
        if row.get("prompt_sha256") != prompt_sha or row.get("queue_sha256") != queue_sha:
            raise ValueError("correction row prompt/queue SHA mismatch")
        _validate_decision_row(row, set(allowed_keys), reviewer, manifest, queue_by_key)


def merge_round1_correction_rows(
    original_rows: list[dict],
    correction_rows: list[dict],
    allowed_keys: list[str],
    queue_by_key: dict[str, dict],
    manifest: dict,
    reviewer: str,
    original_lines: list[str] | None = None,
    correction_lines: list[str] | None = None,
    correction_prompt_sha: str | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    original_by_key = {row["row_key"]: row for row in original_rows}
    validate_round1_correction_return(
        correction_rows,
        allowed_keys,
        original_by_key,
        queue_by_key,
        manifest,
        reviewer,
        correction_prompt_sha=correction_prompt_sha,
    )
    correction_by_key = {row["row_key"]: row for row in correction_rows}
    if original_lines is not None and len(original_lines) != len(original_rows):
        raise ValueError("original line count does not match parsed rows")
    if correction_lines is not None and len(correction_lines) != len(correction_rows):
        raise ValueError("correction line count does not match parsed rows")
    correction_line_by_key = {}
    if correction_lines is not None:
        correction_line_by_key = {row["row_key"]: line for line, row in zip(correction_lines, correction_rows)}
    merged_rows = []
    merged_lines = []
    diffs = []
    allowed = set(allowed_keys)
    for index, row in enumerate(original_rows):
        key = row["row_key"]
        if key in allowed:
            revised = correction_by_key[key]
            merged_rows.append(revised)
            if correction_lines is not None:
                merged_lines.append(correction_line_by_key[key])
            else:
                merged_lines.append(json.dumps(revised, ensure_ascii=False, separators=(",", ":")))
            changed = {
                field: {"original": row.get(field), "revised": revised.get(field)}
                for field in CHANGE_FIELDS
                if row.get(field) != revised.get(field)
            }
            diffs.append(
                {
                    "row_key": key,
                    "changed_fields": changed,
                    "decision_changed": row.get("decision") != revised.get("decision"),
                    "reason_changed": row.get("reason") != revised.get("reason"),
                    "submitted_at": revised.get("submitted_at"),
                }
            )
        else:
            merged_rows.append(row)
            if original_lines is not None:
                merged_lines.append(original_lines[index])
            else:
                merged_lines.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
    if [row["row_key"] for row in merged_rows] != [row["row_key"] for row in original_rows]:
        raise ValueError("merged candidate changed original row order")
    _index_submission(merged_rows, {row["row_key"] for row in original_rows}, reviewer, manifest, queue_by_key)
    return merged_rows, merged_lines, diffs


def write_merge_candidate(
    *,
    original_submission: Path,
    correction_return: Path,
    allowed_keys: list[str],
    queue_path: Path,
    batch_manifest: Path,
    output_dir: Path,
    reviewer: str,
    correction_prompt_sha: str | None = None,
) -> dict:
    output_dir = Path(output_dir)
    if "inbox" in output_dir.resolve().parts:
        raise ValueError("correction merge must not write into the formal inbox")
    original_sha = sha_file(original_submission)
    correction_sha = sha_file(correction_return)
    original_loaded = load_jsonl_lines(original_submission)
    correction_loaded = load_jsonl_lines(correction_return)
    manifest = json.loads(Path(batch_manifest).read_text(encoding="utf-8"))
    queue_rows = load_jsonl(queue_path)
    merged_rows, merged_lines, diffs = merge_round1_correction_rows(
        [row for _line, row in original_loaded],
        [row for _line, row in correction_loaded],
        allowed_keys,
        {row["row_key"]: row for row in queue_rows},
        manifest,
        reviewer,
        original_lines=[line for line, _row in original_loaded],
        correction_lines=[line for line, _row in correction_loaded],
        correction_prompt_sha=correction_prompt_sha,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    candidate = output_dir / f"{reviewer}_{manifest['batch_id']}_round1_candidate.jsonl"
    atomic_write(candidate, "\n".join(merged_lines) + "\n")
    if sha_file(original_submission) != original_sha or sha_file(correction_return) != correction_sha:
        raise ValueError("original or correction return changed during merge")
    audit = {
        "batch_id": manifest["batch_id"],
        "reviewer": reviewer,
        "original_submission_sha256": original_sha,
        "correction_return_sha256": correction_sha,
        "candidate_sha256": sha_file(candidate),
        "n_original_rows": len(original_loaded),
        "n_correction_rows": len(correction_loaded),
        "revised_row_keys": list(allowed_keys),
        "field_diffs": diffs,
        "decision_changed_rows": [item["row_key"] for item in diffs if item["decision_changed"]],
        "inbox_written": False,
        "imported": False,
    }
    write_json(output_dir / "merge_audit.json", audit)
    return audit
