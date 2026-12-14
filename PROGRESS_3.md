# PROGRESS_3：Dream Instruct 补充实验

本轮只新增 Dream-v0-Instruct-7B 的 MemOps V2 SFT。原始 Dream Base、Qwen Instruct 和 `PROGRESS_2.md` 不重跑、不覆盖。

## 预检

- 样本 SHA256：`617e7267472d859c0bcc051b7e1c2286147cd2ef4ffe56758d232fbdd016afff`。历史预测兼容：True。
- 模型：`/data/lxy/agent_memory/models/Dream-v0-Instruct-7B`。config SHA256：`11afc7fe7a1881e73dcd70cca6868aaaf8eb89ad45ea5fc6426c3fb82dec9340`。
- 原始 locked_config SHA256：`ee3372d42b10932863d9f64fb34285b8f5acdb306ee9e25026ed44a552b32ec8`。

## Token 审计

- 计数 {'dev': 218, 'test': 270, 'train': 2000}。过滤 0，截断 0。共同 max_new_tokens=512。最长 target 216。
- Dream Instruct dev: full max=1137，target max=216
- Dream Instruct test: full max=1137，target max=216
- Dream Instruct train: full max=1137，target max=216

## Smoke

- 门禁：`{"improved": true, "baseline": "dream_instruct_zero_shot_smoke"}`
- CONSOLIDATE: n=96 json=0.041666666666666664 schema=0.0 fact_f1=0.006944444444444444 evidence_f1=0.005208333333333333 strict_patch=None final_state=None
- EDIT: n=96 json=0.8229166666666666 schema=0.0625 fact_f1=0.7894345238095237 evidence_f1=None strict_patch=0.14583333333333334 final_state=0.375
- CONSOLIDATE: n=96 json=0.19791666666666666 schema=0.0 fact_f1=0.05464616402116402 evidence_f1=0.050645592833092834 strict_patch=None final_state=None
- EDIT: n=96 json=0.4375 schema=0.13541666666666666 fact_f1=0.8147321428571428 evidence_f1=None strict_patch=0.3020833333333333 final_state=0.3958333333333333

## 训练与锁定

- `outputs/v2_training/supplement_dream_instruct/final/seed_123`：status=complete lr=5e-05 loss=0.3469962672029854 steps=189 runtime_s=1287.7909 peak_mib=39987
- `outputs/v2_training/supplement_dream_instruct/final/seed_3407`：status=complete lr=5e-05 loss=0.3286073751471661 steps=189 runtime_s=1288.4013 peak_mib=40019
- `outputs/v2_training/supplement_dream_instruct/final/seed_42`：status=complete lr=5e-05 loss=0.35156808564902614 steps=189 runtime_s=1291.4609 peak_mib=40371
- `outputs/v2_training/supplement_dream_instruct/smoke/seed_42`：status=complete lr=5e-05 loss=0.12104677042613426 steps=120 runtime_s=310.0876 peak_mib=51323
- `outputs/v2_training/supplement_dream_instruct/tuning/lr_1e-5/seed_42`：status=complete lr=1e-05 loss=0.792193005009303 steps=189 runtime_s=1325.0877 peak_mib=52025
- `outputs/v2_training/supplement_dream_instruct/tuning/lr_2e-5/seed_42`：status=complete lr=2e-05 loss=0.5400901004750892 steps=189 runtime_s=1289.8698 peak_mib=40007
- `outputs/v2_training/supplement_dream_instruct/tuning/lr_5e-5/seed_42`：status=complete lr=5e-05 loss=0.35156808564902614 steps=189 runtime_s=1291.4609 peak_mib=40371

```json
{
  "learning_rate": 5e-05,
  "dream_steps": 256,
  "learning_rate_grid": [
    {
      "learning_rate": 1e-05,
      "macro_score": 0.16948846260772868,
      "path": "outputs/generative_v2/supplement_dream_instruct/dev/dream/lr_1e-5/seed_42"
    },
    {
      "learning_rate": 2e-05,
      "macro_score": 0.16982293954771022,
      "path": "outputs/generative_v2/supplement_dream_instruct/dev/dream/lr_2e-5/seed_42"
    },
    {
      "learning_rate": 5e-05,
      "macro_score": 0.25890378734415437,
      "path": "outputs/generative_v2/supplement_dream_instruct/dev/dream/lr_5e-5/seed_42"
    }
  ],
  "dream_steps_grid": [
    {
      "steps": 64,
      "macro_score": 0.3052629073271276,
      "path": "outputs/generative_v2/supplement_dream_instruct/dev/dream/lr_5e-5/seed_42_steps_64"
    },
    {
      "steps": 128,
      "macro_score": 0.25890378734415437,
      "path": "outputs/generative_v2/supplement_dream_instruct/dev/dream/lr_5e-5/seed_42"
    },
    {
      "steps": 256,
      "macro_score": 0.34861518651958057,
      "path": "outputs/generative_v2/supplement_dream_instruct/dev/dream/lr_5e-5/seed_42_steps_256"
    }
  ],
  "max_new_tokens": 512
}
```

## Held-out test

# Dream Instruct supplement held-out test

## dream_base_sft
### CONSOLIDATE
- fact_f1: 0.2150 ± 0.0274 (sample bootstrap 95% CI 0.1839, 0.2472)
- evidence_f1: 0.2014 ± 0.0281 (sample bootstrap 95% CI 0.1721, 0.2320)
- json_ok: 0.5259 ± 0.0196 (sample bootstrap 95% CI 0.4716, 0.5802)
- schema_ok: 0.0370 ± 0.0074 (sample bootstrap 95% CI 0.0173, 0.0617)
- unsupported_fact_rate: 0.3345 ± 0.0542 (sample bootstrap 95% CI 0.2935, 0.3760)
### EDIT
- strict_patch_exact_match: 0.3679 ± 0.0476 (sample bootstrap 95% CI 0.2988, 0.4395)
- final_state_exact_match: 0.4222 ± 0.0196 (sample bootstrap 95% CI 0.3457, 0.5037)
- json_ok: 0.7407 ± 0.0969 (sample bootstrap 95% CI 0.6889, 0.7926)
- schema_ok: 0.4370 ± 0.1233 (sample bootstrap 95% CI 0.3704, 0.5037)
- unsupported_edit_rate: 0.0121 ± 0.0090 (sample bootstrap 95% CI 0.0047, 0.0210)
- no_op_accuracy: 0.6061 ± 0.2333 (sample bootstrap 95% CI 0.4924, 0.7121)
- unchanged_fact_retention: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- stale_fact_rate: 0.3259 ± 0.0437 (sample bootstrap 95% CI 0.2617, 0.3926)

## dream_instruct_sft
### CONSOLIDATE
- fact_f1: 0.3845 ± 0.1344 (sample bootstrap 95% CI 0.3490, 0.4202)
- evidence_f1: 0.3694 ± 0.1224 (sample bootstrap 95% CI 0.3352, 0.4037)
- json_ok: 0.8543 ± 0.0113 (sample bootstrap 95% CI 0.8173, 0.8889)
- schema_ok: 0.1556 ± 0.0267 (sample bootstrap 95% CI 0.1210, 0.1901)
- unsupported_fact_rate: 0.4747 ± 0.1039 (sample bootstrap 95% CI 0.4322, 0.5157)
### EDIT
- strict_patch_exact_match: 0.2247 ± 0.0884 (sample bootstrap 95% CI 0.1728, 0.2790)
- final_state_exact_match: 0.3531 ± 0.0280 (sample bootstrap 95% CI 0.2765, 0.4321)
- json_ok: 0.3877 ± 0.3020 (sample bootstrap 95% CI 0.3457, 0.4296)
- schema_ok: 0.0691 ± 0.0700 (sample bootstrap 95% CI 0.0444, 0.0963)
- unsupported_edit_rate: 0.0332 ± 0.0337 (sample bootstrap 95% CI 0.0221, 0.0452)
- no_op_accuracy: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)
- unchanged_fact_retention: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- stale_fact_rate: 0.4481 ± 0.0525 (sample bootstrap 95% CI 0.3691, 0.5259)

## qwen_instruct_sft
### CONSOLIDATE
- fact_f1: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- evidence_f1: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- json_ok: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- schema_ok: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- unsupported_fact_rate: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)
### EDIT
- strict_patch_exact_match: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- final_state_exact_match: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- json_ok: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- schema_ok: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- unsupported_edit_rate: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)
- no_op_accuracy: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- unchanged_fact_retention: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- stale_fact_rate: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)

## dream_instruct_zero_shot
- single deterministic run; no seed mean or seed standard deviation
### CONSOLIDATE
- fact_f1: 0.0582 ± 0.0000 (sample bootstrap 95% CI 0.0367, 0.0804)
- evidence_f1: 0.0523 ± 0.0000 (sample bootstrap 95% CI 0.0327, 0.0736)
- json_ok: 0.2148 ± 0.0000 (sample bootstrap 95% CI 0.1481, 0.2889)
- schema_ok: 0.0074 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0222)
- unsupported_fact_rate: 0.1642 ± 0.0000 (sample bootstrap 95% CI 0.1111, 0.2235)
### EDIT
- strict_patch_exact_match: 0.1111 ± 0.0000 (sample bootstrap 95% CI 0.0593, 0.1630)
- final_state_exact_match: 0.3333 ± 0.0000 (sample bootstrap 95% CI 0.2593, 0.4148)
- json_ok: 0.8370 ± 0.0000 (sample bootstrap 95% CI 0.7704, 0.8963)
- schema_ok: 0.0222 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0519)
- unsupported_edit_rate: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)
- no_op_accuracy: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)
- unchanged_fact_retention: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- stale_fact_rate: 0.5037 ± 0.0000 (sample bootstrap 95% CI 0.4222, 0.5852)

## dream_instruct_sft_minus_qwen_instruct_sft
- CONSOLIDATE fact_f1: -0.6155 (95% CI -0.6510, -0.5798)
- CONSOLIDATE evidence_f1: -0.6306 (95% CI -0.6648, -0.5963)
- EDIT strict_patch_exact_match: -0.7753 (95% CI -0.8272, -0.7210)
- EDIT final_state_exact_match: -0.6469 (95% CI -0.7235, -0.5679)

## dream_instruct_sft_minus_dream_base_sft
- CONSOLIDATE fact_f1: 0.1695 (95% CI 0.1231, 0.2153)
- CONSOLIDATE evidence_f1: 0.1679 (95% CI 0.1238, 0.2115)
- EDIT strict_patch_exact_match: -0.1432 (95% CI -0.1951, -0.0938)
- EDIT final_state_exact_match: -0.0691 (95% CI -0.1086, -0.0346)

## dream_instruct_sft_minus_dream_instruct_zero_shot
- CONSOLIDATE fact_f1: 0.3263 (95% CI 0.2850, 0.3663)
- CONSOLIDATE evidence_f1: 0.3170 (95% CI 0.2758, 0.3573)
- EDIT strict_patch_exact_match: 0.1136 (95% CI 0.0568, 0.1704)
- EDIT final_state_exact_match: 0.0198 (95% CI -0.0025, 0.0420)

## dream_base_sft_minus_qwen_instruct_sft
- CONSOLIDATE fact_f1: -0.7850 (95% CI -0.8161, -0.7528)
- CONSOLIDATE evidence_f1: -0.7986 (95% CI -0.8279, -0.7680)
- EDIT strict_patch_exact_match: -0.6321 (95% CI -0.7012, -0.5605)
- EDIT final_state_exact_match: -0.5778 (95% CI -0.6543, -0.4963)

Seed mean and standard deviation are variation across training seeds. Each bootstrap draw resamples the same test ids for every model, averages the three seeds, then takes the difference. Zero-shot rows are one deterministic decode, with a sample bootstrap only.


## 结论边界

- Dream Instruct SFT 与 Qwen Instruct SFT 的起点都经过指令对齐，但预训练、后训练、Tokenizer 和生成机制仍然不同。本轮没有训练 Qwen Base。
- Dream Instruct 的 diffusion steps 在自己的开发集上选择，不复制 Dream Base 的 256 步，除非开发集分数独立选出同一值。
- 数据仍是程序模拟的 MemOps V2。配对区间同时需要看方向和是否跨过 0。
- pytest：42 passed，0 failed。命令为 `PYTHONPATH=src pytest -q`。
- WandB 以 offline 模式记录，项目 `memops-v2-dream-instruct`。在线同步此前返回 403。
