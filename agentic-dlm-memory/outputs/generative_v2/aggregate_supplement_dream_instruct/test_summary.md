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
