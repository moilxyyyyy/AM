# Cursor 代码任务｜Grok 4.7 替换 DeepSeek：G0 审核链路迁移 v1

**本文件只要求代码、配置和测试修改。研究计划、协议、README 和三个 reviewer prompt 已由研究者另行定稿；Cursor 不得修改任何 Markdown 文档或 Prompt。**

## 1. 基线与保护

- Repository：`moilxyyyyy/AM`
- Branch：`ai-review-ensemble-v1`
- Expected baseline HEAD：`71309e2e6172c335c6676033629a3fd2f17d723e`
- New run：`v3_pilot42_reaudit_grok01`
- Old run `v3_pilot42_reaudit_ai01` and all earlier runs are immutable read-only.
- Start by reporting branch, HEAD, `git status --short`; if HEAD differs, stop and report. Do not reset, rebase, commit or push.
- Do not modify the existing `private_reviews` path, directory strategy, permissions, migration or `.gitignore`. Do not spend time revisiting this topic.

## 2. Protocol constants

Implement exactly:

``` python
REVIEW_PROTOCOL = "gmem-ai-gemini-grok-chatgpt-v2"
REVIEW_MODE = "ai_gemini_grok_cursor_chatgpt_ensemble"

REVIEWERS = {
    "gemini_web": {
        "role": "primary", "round": 1,
        "prompt": "gemini_primary.md", "queue": "gemini_queue.jsonl"
    },
    "grok_cursor_ask": {
        "role": "secondary", "round": 1,
        "prompt": "grok_secondary.md", "queue": "grok_queue.jsonl"
    },
    "chatgpt_web": {
        "role": "adjudicator", "round": 2,
        "prompt": "chatgpt_adjudication.md", "queue": "queue.jsonl"
    }
}
```

Use the new reviewer prompt files supplied by the researcher. Do not edit them. Update `configs/v3/base.yaml` reviewer protocol/mode/roles for new runs, preserving every unrelated parameter and the existing `private_reviews_root` value. The old run is not to be resumed.

Grok execution metadata in manifest:

``` json
{
  "platform": "Cursor",
  "interface": "Ask",
  "model_expected": "Grok 4.7",
  "context_window": "500K Long Context",
  "submission_mode": "manual_attachment"
}
```

`allow_model_api` remains false. This is manual UI/file attachment, not an API integration.

## 3. Export changes

For each D/N/H view batch:

- `queue.jsonl`: complete ordered view queue.
- `gemini_queue.jsonl`: all rows, byte-identical to `queue.jsonl`.
- `grok_queue.jsonl`: every action row belonging to the logical batch's hash-locked 20% source groups, preserving manifest order.
- `gemini.zip`: `gemini_queue.jsonl`, `manifest.json`, `gemini_primary.md`.
- `grok.zip`: `grok_queue.jsonl`, `manifest.json`, `grok_secondary.md`.
- No active `deepseek_queue.jsonl`, `deepseek.zip` or DeepSeek manifest key in new exports.

Manifest must include the protocol/mode, reviewer roles and execution metadata, prompt SHA keyed by `gemini_web`, `grok_cursor_ask`, `chatgpt_web`, queue SHA keyed by the same IDs, `ordered_row_keys`, source-group counts, locked double-review groups, row_groups/row_index SHA and content SHA. Keep `signed_by_agent=false` and `human_signed=false`.

Do not change `row_key` formula, action schema, evidence criteria, source-group selection algorithm, 20% calculation, D/N/H isolation or row order.

## 4. Import and packet changes

Inbox files:

- `gemini.jsonl`
- `grok.jsonl`
- generated `chatgpt_packet.jsonl`
- `chatgpt.jsonl`

Import requirements:

1.  Exact protocol ID match; reject old `gmem-ai-web-ensemble-v1`.
2.  Gemini must cover every `ordered_row_key`; Grok must cover exactly the locked subset; ChatGPT must cover exactly the packet rows.
3.  Strictly validate reviewer ID, role, round, model_version, prompt SHA, queue SHA, packet SHA, unique row_key, required fields and support-path bounds.
4.  For `grok_cursor_ask`, require reviewer=`grok_cursor_ask`, role=`secondary`, round=1 and model_version exactly `Grok 4.7`. The manifest records Cursor/Ask/500K execution metadata. Do not claim this authenticates the UI model identity.
5.  Missing rows remain PENDING. UNCLEAR and CONFLICT remain their own labels; never coerce them to NO.
6.  Only after complete Gemini and Grok imports generate the anonymous ChatGPT packet.
7.  Candidate A/B ordering remains deterministic by row_key. Packet must not expose `gemini_web`, `grok_cursor_ask`, reviewer roles, model versions, submission times or other source identity. ChatGPT must independently inspect every row and provide adjudication_note.
8.  Final accepted decisions: Gemini for non-double rows; ChatGPT for double rows. Grok is retained for agreement analysis only.

## 5. Statistics and receipts

Rename active DeepSeek statistics to:

- `gemini_grok_agree`
- `gemini_grok_disagree`
- `gemini_grok_kappa`
- `gemini_grok_kappa_name = "Gemini-Grok model-to-model agreement kappa"`
- `gemini_grok_clustered`

Update reviewer counts, required counts, model_versions, submission SHA maps and pending ledgers to `grok_cursor_ask` / `grok.jsonl`. Do not retain misleading DeepSeek aliases in new receipts. Cohen's kappa is model-to-model agreement only, not human inter-rater reliability.

`verify_imported_batch()` and G0 must accept only the new protocol and new reviewer keys. Old protocol receipts cannot contribute accepted decisions or certified source groups.

## 6. Metadata and preflight

Update `review_metadata.py` to validate:

- `grok_queue.jsonl` exists and its SHA equals `reviewer_queue_sha256.grok_cursor_ask`.
- Its ordered rows exactly equal the complete queue rows whose `row_groups[row_key]` are in the manifest's locked double-review groups.
- Full object equality, not just row_key equality.
- `row_groups.json` and `row_index.json` SHA, order, E0 cross-validation and group-lock reconstruction remain enforced.

Update `review_preflight.py` ZIP member expectations, queue filenames, prompt filenames, reviewer keys, SHA checks and report labels to Grok. Keep token count `UNAVAILABLE` if no tokenizer is available. Do not turn a file-byte measurement into a token count or claim that the preflight certifies review quality.

## 7. Tests

Update/extend tests for:

- Gemini full coverage and Grok locked-subset coverage.
- Same locked source groups reused across D/N/H.
- Grok ZIP exact member set.
- ChatGPT packet created only after Gemini and Grok complete.
- Anonymous packet excludes Grok and Gemini identities.
- Wrong Grok ID/role/round/model version rejected.
- Wrong prompt/queue/packet SHA rejected.
- Missing rows stay PENDING.
- UNCLEAR/CONFLICT not converted to NO.
- Modified/reordered/omitted Grok queue rows rejected by metadata validation.
- Old DeepSeek protocol receipts rejected by import and G0.
- Gemini–Grok kappa and group-clustered agreement correct.
- G0 thresholds exactly unchanged.

## 8. New run and reproducibility checks

After code and tests pass:

1.  Create only the new run `v3_pilot42_reaudit_grok01`.
2.  Reuse the same frozen split lock, vendor data and deterministic E0 construction. Do not resample or alter gold.
3.  Rebuild E0 in the new run and verify its structural counts and data/input hashes against `v3_pilot42_reaudit_ai01`.
4.  Export the six D/N/H view batches: `fit-pilot-60-D/N/H`, `inner-dev-D/N/H`.
5.  Compare new and old batches:
    - `ordered_row_keys` identical;
    - `double_review_groups` identical;
    - `row_groups` / `row_index` logically identical;
    - Gemini queue bytes and SHA identical;
    - new `grok_queue.jsonl` bytes and SHA equal the old `deepseek_queue.jsonl` bytes and SHA (the queue content is unchanged; only reviewer name and prompt metadata change).
6.  Run read-only preflight and `decide --gate G0`. No model results exist yet, so G0 must remain HOLD and certified counts must remain zero.
7.  Do not run actual model review, import, formal Smoke, E2F, E2V or training.

## 9. Commands and stop condition

Run:

``` bash
python -m pytest -q -m 'not gpu and not external'
python -m pytest -q -m gpu
python -m compileall -q src/gmem scripts
git diff --check
```

Report exact command outputs, modified code/config/test files, six-batch counts and hashes, preflight result, new G0 result, and any unresolved issue.

**Stop condition:** all code paths and tests use Gemini/Grok/ChatGPT for the new protocol, six queues are exported and verified, G0 correctly remains HOLD. Do not commit/push.