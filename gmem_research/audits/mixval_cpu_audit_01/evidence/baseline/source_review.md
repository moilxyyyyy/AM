# Historical source review

These notes are static readings of historical MIXVAL sources. They are not proof that a historical process executed a given branch.

- `gmem_research/src/gmem/mixval/__main__.py` `score()` writes `metrics["dL_relax"] = metrics["dL"]`, `metrics["dL_end"] = metrics["dL"]`, and `metrics["Q_VAL"] = 0` after computing the main scores. See the assignment block that follows the paired bootstrap.
- `gmem_research/src/gmem/mixval/score.py` `score_texts()` does not compute `S_native` or `Q`.
- `gmem_research/runs/fixv3_mix_value_only_01/locks/freeze.json` stores only `plan` and `status`.
- `experiment_artifacts/fixv3_mix_value_only_01/raw_seal.json` stores only `requests` and `status`.
- `gmem_research/runs/fixv3_mix_value_only_01/tests/cpu.xml` declares 32 tests.
- Historical `verify/final.json` records `status=PASS` and `engineering=SEALED`. This audit does not accept that claim.
- Old FO closeout `seal.json` lists file names only.

Historical actions after those writes cannot be reconstructed from the remaining logs. This file does not invent an AST proof of runtime behavior.
