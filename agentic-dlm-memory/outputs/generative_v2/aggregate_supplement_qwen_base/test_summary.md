# Qwen Base supplement and 2x2 initialization comparison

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

## qwen_base_sft
### CONSOLIDATE
- fact_f1: 0.2179 ± 0.0731 (sample bootstrap 95% CI 0.1664, 0.2725)
- evidence_f1: 0.2179 ± 0.0731 (sample bootstrap 95% CI 0.1664, 0.2725)
- json_ok: 0.2370 ± 0.0667 (sample bootstrap 95% CI 0.1827, 0.2938)
- schema_ok: 0.2123 ± 0.0742 (sample bootstrap 95% CI 0.1605, 0.2667)
- unsupported_fact_rate: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)
### EDIT
- strict_patch_exact_match: 0.5531 ± 0.0365 (sample bootstrap 95% CI 0.4741, 0.6296)
- final_state_exact_match: 0.6049 ± 0.0434 (sample bootstrap 95% CI 0.5284, 0.6815)
- json_ok: 0.5210 ± 0.0639 (sample bootstrap 95% CI 0.4494, 0.5926)
- schema_ok: 0.4346 ± 0.0520 (sample bootstrap 95% CI 0.3630, 0.5086)
- unsupported_edit_rate: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)
- no_op_accuracy: 0.4167 ± 0.0919 (sample bootstrap 95% CI 0.2879, 0.5455)
- unchanged_fact_retention: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- stale_fact_rate: 0.3037 ± 0.0222 (sample bootstrap 95% CI 0.2321, 0.3778)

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

## qwen_base_zero_shot
- single deterministic run; no seed mean or seed standard deviation
### CONSOLIDATE
- fact_f1: 0.1266 ± 0.0000 (sample bootstrap 95% CI 0.0935, 0.1622)
- evidence_f1: 0.1308 ± 0.0000 (sample bootstrap 95% CI 0.0955, 0.1683)
- json_ok: 0.3852 ± 0.0000 (sample bootstrap 95% CI 0.3037, 0.4667)
- schema_ok: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)
- unsupported_fact_rate: 0.3127 ± 0.0000 (sample bootstrap 95% CI 0.2463, 0.3815)
### EDIT
- strict_patch_exact_match: 0.3185 ± 0.0000 (sample bootstrap 95% CI 0.2444, 0.4000)
- final_state_exact_match: 0.3259 ± 0.0000 (sample bootstrap 95% CI 0.2519, 0.4074)
- json_ok: 0.1185 ± 0.0000 (sample bootstrap 95% CI 0.0667, 0.1778)
- schema_ok: 0.0222 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0519)
- unsupported_edit_rate: 0.0056 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0167)
- no_op_accuracy: 0.0000 ± 0.0000 (sample bootstrap 95% CI 0.0000, 0.0000)
- unchanged_fact_retention: 1.0000 ± 0.0000 (sample bootstrap 95% CI 1.0000, 1.0000)
- stale_fact_rate: 0.4889 ± 0.0000 (sample bootstrap 95% CI 0.4074, 0.5704)

## qwen_base_sft_minus_qwen_instruct_sft
- CONSOLIDATE fact_f1: -0.7821 (95% CI -0.8336, -0.7275)
- CONSOLIDATE evidence_f1: -0.7821 (95% CI -0.8336, -0.7275)
- EDIT strict_patch_exact_match: -0.4469 (95% CI -0.5259, -0.3704)
- EDIT final_state_exact_match: -0.3951 (95% CI -0.4716, -0.3185)

## dream_base_sft_minus_dream_instruct_sft
- CONSOLIDATE fact_f1: -0.1695 (95% CI -0.2153, -0.1231)
- CONSOLIDATE evidence_f1: -0.1679 (95% CI -0.2115, -0.1238)
- EDIT strict_patch_exact_match: 0.1432 (95% CI 0.0938, 0.1951)
- EDIT final_state_exact_match: 0.0691 (95% CI 0.0346, 0.1086)

## qwen_base_sft_minus_dream_base_sft
- CONSOLIDATE fact_f1: 0.0029 (95% CI -0.0601, 0.0679)
- CONSOLIDATE evidence_f1: 0.0165 (95% CI -0.0452, 0.0804)
- EDIT strict_patch_exact_match: 0.1852 (95% CI 0.1160, 0.2543)
- EDIT final_state_exact_match: 0.1827 (95% CI 0.1086, 0.2593)

## qwen_instruct_sft_minus_dream_instruct_sft
- CONSOLIDATE fact_f1: 0.6155 (95% CI 0.5798, 0.6510)
- CONSOLIDATE evidence_f1: 0.6306 (95% CI 0.5963, 0.6648)
- EDIT strict_patch_exact_match: 0.7753 (95% CI 0.7210, 0.8272)
- EDIT final_state_exact_match: 0.6469 (95% CI 0.5679, 0.7235)

## qwen_base_sft_minus_qwen_base_zero_shot
- CONSOLIDATE fact_f1: 0.0913 (95% CI 0.0259, 0.1588)
- CONSOLIDATE evidence_f1: 0.0871 (95% CI 0.0198, 0.1561)
- EDIT strict_patch_exact_match: 0.2346 (95% CI 0.1704, 0.3012)
- EDIT final_state_exact_match: 0.2790 (95% CI 0.2099, 0.3506)

The 2x2 compares Dream Base, Dream Instruct, Qwen Base, and Qwen Instruct after the same MemOps V2 SFT. Seed standard deviation is variation across training seeds. Each bootstrap draw resamples the same test ids for every model, averages that track's seeds, then takes the difference. Zero-shot rows are one deterministic decode.
