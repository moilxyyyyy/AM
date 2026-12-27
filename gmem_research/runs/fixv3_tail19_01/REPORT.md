# FIXV3_TAIL19_01

EXPLORATORY_ONLY · POST_HOC_SELECTION · H_ONLY · S_ASSUMED · INNER_DEV · ORACLE_PLAN · SINGLE_ENDPOINT · NO_AI_REVIEW · REPORT_ONLY

- 工程状态待 verify final 绑定；研究判断草案 **CROSS_SLOT_VALUE_SENSITIVE**
- B13 维持 WAIT_CHANNEL、B_J=7/57、STOP_DELIVERY。DINGO 维持既有封存结论。semantic=NOT_ASSESSED，coordination=NOT_ESTIMABLE，next_allowed=REPORT_ONLY。

## CPU 勘误主表

- AR: [119, 57, 57, 119, 117, 115, 53, 115, 53]
- CLOSE: [98, 44, 44, 92, 89, 85, 37, 85, 37]
- CLOSE_REGEX: [89, 39, 39, 81, 78, 75, 33, 75, 33]
- FIX-J: [30, 7, 7, 14, 13, 13, 6, 13, 6]
- FIX-J+DINGO: [119, 57, 48, 102, 98, 96, 42, 96, 42]

## 干预读数

- 槽0 {'CHANGE': 13, 'GAIN': 2, 'LOSS': 1, 'SAME': 1, 'UNKNOWN': 2}
- 槽1 {'CHANGE': 14, 'GAIN': 1, 'LOSS': 0, 'SAME': 0, 'UNKNOWN': 4}
- C1=14 R1=14 L1=1 C0=13 R0=14 L0=3
- body_changed_0=17 body_changed_1=16 pure_swap_in_C1=0
- 阈值附表 {'4': 'CROSS_SLOT_VALUE_SENSITIVE', '5': 'CROSS_SLOT_VALUE_SENSITIVE', '6': 'CROSS_SLOT_VALUE_SENSITIVE'}

局限：事后选定来源；单次干预；无语义判定；不能把路径敏感性写成 DINGO 收益比例；不能断言 padding 是根因。

