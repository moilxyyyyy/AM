# MASK 回放报告（EXPLORATORY_ONLY · T2_H · S_ASSUMED · OUTPUT_REVIEW_ONLY · INNER_DEV · SINGLE_SEED · NOT_FOR_FORMAL_CLAIMS）

- 状态：`A1_PASS`；证据等级：`RUN_CONSISTENT`；INPUT_CONFIRMED：否（未保存历史输入张量）
- 曝光：2778；fixed 与独立判定器逐位一致：2778/2778
- 受影响曝光（旧输入与修复后输入不同）：1855/2778（0.6677）
- 步级监督计数链：回放 174 步，日志 174 步，不一致 0

## 不变量

- exposures: 2778
- fixed_equals_oracle: 2778
- unexpected_diff_positions: 0
- missing_diff_positions: 0
- future_leaks: 0
- active_diff_positions: 0
- rng_diff_exposures: 0
- metadata_mismatch_exposures: 0
- example_modified_exposures: 0

## 按模式

列含义：`restored_content` 为旧版遮住、修复后可见的正文 token 位置数（不含 EOS）；`restored_first_eos`、`restored_tail` 同理；`only_eos_restored_exposures` 为只恢复了 EOS 类位置的曝光数。恢复大量尾部 EOS 不等于学到了事实。

| mode | exposures | affected | content_restored_exposures | only_eos_restored_exposures | ge2_slots_content_restored | restored_content | restored_first_eos | restored_tail | active_diff | unexpected_diff | rng_diff_exposures | future_leaks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FILL | 924 | 511 | 506 | 5 | 466 | 15860 | 495 | 30930 | 0 | 0 | 0 | 0 |
| FULL | 927 | 696 | 689 | 7 | 0 | 39703 | 341 | 170920 | 0 | 0 | 0 | 0 |
| PLAN | 927 | 648 | 566 | 82 | 0 | 2640 | 280 | 24533 | 0 | 0 | 0 | 0 |
| ALL | 2778 | 1855 | 1761 | 94 | 466 | 58203 | 1116 | 226383 | 0 | 0 | 0 | 0 |

## 按模式与 serial

| mode | serial | exposures | affected | content_restored_exposures | only_eos_restored_exposures | ge2_slots_content_restored | restored_content | restored_first_eos | restored_tail | active_diff | unexpected_diff | rng_diff_exposures | future_leaks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FILL | False | 689 | 511 | 506 | 5 | 466 | 15860 | 495 | 30930 | 0 | 0 | 0 | 0 |
| FILL | True | 235 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| FULL | False | 927 | 696 | 689 | 7 | 0 | 39703 | 341 | 170920 | 0 | 0 | 0 | 0 |
| PLAN | False | 927 | 648 | 566 | 82 | 0 | 2640 | 280 | 24533 | 0 | 0 | 0 | 0 |

按 epoch × mode × 槽数 × serial 的分组见 `mask_groups.csv`。

## 见证（每类首例）

完整逐位表见 `experiment_artifacts/ab_maskfix_12/audit/witnesses.json`。下表每类最多列 12 个位置。

### FILL_joint_multi

row_id=r0589-FILL epoch=0 mode=FILL n_slots=2 serial=False current_slot=None 槽范围（绝对下标）=[[4461, 4556], [4562, 4657]]

| abs | slot | offset | role | truth | expected | old | fixed | active |
|---|---|---|---|---|---|---|---|---|
| 4470 | 0 | 9 | participating_visible | 440 | 440 | 5 | 440 | False |
| 4472 | 0 | 11 | participating_visible | 1982 | 1982 | 5 | 1982 | False |
| 4475 | 0 | 14 | participating_visible | 57687 | 57687 | 5 | 57687 | False |
| 4482 | 0 | 21 | participating_visible | 142 | 142 | 5 | 142 | False |
| 4483 | 0 | 22 | participating_visible | 61471 | 61471 | 5 | 61471 | False |
| 4487 | 0 | 26 | participating_visible | 7935 | 7935 | 5 | 7935 | False |
| 4505 | 0 | 44 | participating_visible | 2 | 2 | 5 | 2 | False |
| 4509 | 0 | 48 | participating_visible | 2 | 2 | 5 | 2 | False |
| 4516 | 0 | 55 | participating_visible | 2 | 2 | 5 | 2 | False |
| 4522 | 0 | 61 | participating_visible | 2 | 2 | 5 | 2 | False |
| 4526 | 0 | 65 | participating_visible | 2 | 2 | 5 | 2 | False |
| 4527 | 0 | 66 | participating_visible | 2 | 2 | 5 | 2 | False |

### FILL_serial

row_id=r0685-FILL epoch=0 mode=FILL n_slots=2 serial=True current_slot=0 槽范围（绝对下标）=[[3657, 3752], [3758, 3853]]

| abs | slot | offset | role | truth | expected | old | fixed | active |
|---|---|---|---|---|---|---|---|---|
| 3657 | 0 | 0 | participating_visible | 7257 | 7257 | 7257 | 7257 | False |
| 3658 | 0 | 1 | participating_visible | 9003 | 9003 | 9003 | 9003 | False |
| 3659 | 0 | 2 | participating_masked | 48101 | 5 | 5 | 5 | True |
| 3660 | 0 | 3 | participating_masked | 44149 | 5 | 5 | 5 | True |
| 3661 | 0 | 4 | participating_masked | 21717 | 5 | 5 | 5 | True |
| 3662 | 0 | 5 | participating_masked | 30666 | 5 | 5 | 5 | True |
| 3663 | 0 | 6 | participating_masked | 16524 | 5 | 5 | 5 | True |
| 3664 | 0 | 7 | participating_masked | 672 | 5 | 5 | 5 | True |
| 3665 | 0 | 8 | participating_masked | 3078 | 5 | 5 | 5 | True |
| 3666 | 0 | 9 | participating_masked | 7533 | 5 | 5 | 5 | True |
| 3667 | 0 | 10 | participating_masked | 63652 | 5 | 5 | 5 | True |
| 3668 | 0 | 11 | participating_masked | 9122 | 5 | 5 | 5 | True |

### FILL_single

row_id=r0053-FILL epoch=0 mode=FILL n_slots=1 serial=False current_slot=None 槽范围（绝对下标）=[[3281, 3376]]

| abs | slot | offset | role | truth | expected | old | fixed | active |
|---|---|---|---|---|---|---|---|---|
| 3370 | 0 | 89 | participating_visible | 2 | 2 | 5 | 2 | False |

### FULL

row_id=r0456-FULL epoch=0 mode=FULL n_slots=1 serial=False current_slot=None 槽范围（绝对下标）=[[2502, 3141]]

| abs | slot | offset | role | truth | expected | old | fixed | active |
|---|---|---|---|---|---|---|---|---|
| 2507 | 0 | 5 | participating_visible | 4564 | 4564 | 5 | 4564 | False |
| 2512 | 0 | 10 | participating_visible | 190 | 190 | 5 | 190 | False |
| 2515 | 0 | 13 | participating_visible | 142 | 142 | 5 | 142 | False |
| 2517 | 0 | 15 | participating_visible | 110379 | 110379 | 5 | 110379 | False |
| 2521 | 0 | 19 | participating_visible | 31364 | 31364 | 5 | 31364 | False |
| 2534 | 0 | 32 | participating_visible | 520 | 520 | 5 | 520 | False |
| 2543 | 0 | 41 | participating_visible | 65574 | 65574 | 5 | 65574 | False |
| 2568 | 0 | 66 | participating_visible | 31364 | 31364 | 5 | 31364 | False |
| 2570 | 0 | 68 | participating_visible | 73711 | 73711 | 5 | 73711 | False |
| 2573 | 0 | 71 | participating_visible | 124308 | 124308 | 5 | 124308 | False |
| 2575 | 0 | 73 | participating_visible | 47379 | 47379 | 5 | 47379 | False |
| 2577 | 0 | 75 | participating_visible | 28706 | 28706 | 5 | 28706 | False |

### PLAN

row_id=r0028-PLAN epoch=0 mode=PLAN n_slots=1 serial=False current_slot=None 槽范围（绝对下标）=[[2442, 2537]]

| abs | slot | offset | role | truth | expected | old | fixed | active |
|---|---|---|---|---|---|---|---|---|
| 2442 | 0 | 0 | participating_visible | 13059 | 13059 | 5 | 13059 | False |
| 2443 | 0 | 1 | participating_visible | 19575 | 19575 | 5 | 19575 | False |
| 2447 | 0 | 5 | participating_visible | 205 | 205 | 5 | 205 | False |
| 2449 | 0 | 7 | participating_visible | 145 | 145 | 5 | 145 | False |
| 2452 | 0 | 10 | participating_visible | 2 | 2 | 5 | 2 | False |
| 2455 | 0 | 13 | participating_visible | 2 | 2 | 5 | 2 | False |
| 2456 | 0 | 14 | participating_visible | 2 | 2 | 5 | 2 | False |
| 2459 | 0 | 17 | participating_visible | 2 | 2 | 5 | 2 | False |
| 2462 | 0 | 20 | participating_visible | 2 | 2 | 5 | 2 | False |
| 2464 | 0 | 22 | participating_visible | 2 | 2 | 5 | 2 | False |
| 2467 | 0 | 25 | participating_visible | 2 | 2 | 5 | 2 | False |
| 2468 | 0 | 26 | participating_visible | 2 | 2 | 5 | 2 | False |

## 真实画布上的 CPU spy

用历史 `example_loss` 加极小假模型截获 `input_ids`（不加载真实权重）：

- FILL_joint_multi: input_matches=True, n_loss_positions=158
- FILL_serial: input_matches=True, n_loss_positions=65
- FILL_single: input_matches=True, n_loss_positions=95
- FULL: input_matches=True, n_loss_positions=541
- PLAN: input_matches=True, n_loss_positions=42
