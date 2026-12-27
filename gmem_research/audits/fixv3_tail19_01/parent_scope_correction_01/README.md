# parent_scope_correction_01

独立补充验收。不修改冻结源码，不重跑推理，不改写原始 `status.json`、`commands.jsonl`、`parent_before.json`、`parent_after.json`。

```bash
cd /data/lxy/agent_memory/gmem_research
CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 \
  runs/v3_h_exploratory_01/dingo_hfill_v1/.venv/bin/python -m pytest -q -p no:cacheprovider \
  audits/fixv3_tail19_01/parent_scope_correction_01/test_correction.py
CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  runs/v3_h_exploratory_01/dingo_hfill_v1/.venv/bin/python \
  audits/fixv3_tail19_01/parent_scope_correction_01/correct.py
```

`correct.py` 只在本目录写补充验收输出。交付由同目录 `deliver.py` 在 `supplemental_verify_final.json` 为 PASS 后执行。
