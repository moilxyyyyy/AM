# 固定提交索引

链接内含完整 SHA。设计、执行、顾问结论分开取证。新方案立项前只核所依赖的原文。用于解释观察时先读[研究沿革](RESEARCH_HISTORY.md)。

| 问题 | 设计与代码 | 正式运行 | 注意 |
|---|---|---|---|
| 正文开头形成机制 | [正式任务书](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/TASK.md) · [CPU 记录](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/CPU_TESTS.txt) · [独立校验](https://github.com/moilxyyyyy/AM/blob/ad29a0254d213cb3fb7db5155273f53711d8f5a0/opening/check.py) | 尚无回执 | 仅第一阶段，210 次前向。 |
| 分层诊断 | [任务](https://github.com/moilxyyyyy/AM/blob/2ad5d1af0bcf71110359bfa645107ebcc0c6285b/basediag/CURSOR_TASK_Memory_Layered_Diagnosis_v1.0.md) · [实现](https://github.com/moilxyyyyy/AM/tree/2ad5d1af0bcf71110359bfa645107ebcc0c6285b/basediag) | [工件](https://github.com/moilxyyyyy/AM/tree/2ad5d1af0bcf71110359bfa645107ebcc0c6285b/experiment_artifacts/memory_layers_01) · [清单](https://github.com/moilxyyyyy/AM/blob/2ad5d1af0bcf71110359bfa645107ebcc0c6285b/experiment_artifacts/memory_layers_01/MANIFEST.sha256) | 同模型单题与双题的比较单位。 |
| 主题与事实辨认 | [任务](https://github.com/moilxyyyyy/AM/blob/8e82d25c7f94e4447ce9d9dbcfb5adeb9184629d/topicdiag/CURSOR_TASK_Topic_Control_Fact_Recognition_v1.0.md) · [实现](https://github.com/moilxyyyyy/AM/tree/8e82d25c7f94e4447ce9d9dbcfb5adeb9184629d/topicdiag) | [工件](https://github.com/moilxyyyyy/AM/tree/8e82d25c7f94e4447ce9d9dbcfb5adeb9184629d/experiment_artifacts/memory_topic_recognition_01) · [清单](https://github.com/moilxyyyyy/AM/blob/8e82d25c7f94e4447ce9d9dbcfb5adeb9184629d/experiment_artifacts/memory_topic_recognition_01/MANIFEST.sha256) | 识别、缺证据和自由生成分开。 |
| 长度与证据 | [任务](https://github.com/moilxyyyyy/AM/blob/5a24d9a15c7cf039d26b7ba12486727beaa5fc9f/lengthdiag/CURSOR_TASK.md) · [实现](https://github.com/moilxyyyyy/AM/tree/5a24d9a15c7cf039d26b7ba12486727beaa5fc9f/lengthdiag) | [工件](https://github.com/moilxyyyyy/AM/tree/5a24d9a15c7cf039d26b7ba12486727beaa5fc9f/experiment_artifacts/memory_length_evidence_01) · [清单](https://github.com/moilxyyyyy/AM/blob/5a24d9a15c7cf039d26b7ba12486727beaa5fc9f/experiment_artifacts/memory_length_evidence_01/MANIFEST.sha256) | 前八位禁 EOS。原始语义标签缺失，保留历史局限。 |
| 边界时点 | [任务](https://github.com/moilxyyyyy/AM/blob/04e2f22675d1adb784c47ae6cfb630dd35f437d4/boundarydiag/CURSOR_TASK.md) · [实现](https://github.com/moilxyyyyy/AM/tree/04e2f22675d1adb784c47ae6cfb630dd35f437d4/boundarydiag) | [工件](https://github.com/moilxyyyyy/AM/tree/04e2f22675d1adb784c47ae6cfb630dd35f437d4/experiment_artifacts/memory_boundary_01) · [清单](https://github.com/moilxyyyyy/AM/blob/04e2f22675d1adb784c47ae6cfb630dd35f437d4/experiment_artifacts/memory_boundary_01/MANIFEST.sha256) | 第 49 轮调度，不能把所有差异归给 EOS。 |
| 竞争 | [任务](https://github.com/moilxyyyyy/AM/blob/3573a37096bc0557261f7fdc109b7005b3950eda/competitiondiag/CURSOR_TASK_V3.md) · [实现](https://github.com/moilxyyyyy/AM/tree/3573a37096bc0557261f7fdc109b7005b3950eda/competitiondiag) | [工件](https://github.com/moilxyyyyy/AM/tree/3573a37096bc0557261f7fdc109b7005b3950eda/experiment_artifacts/memory_competition_01) · [清单](https://github.com/moilxyyyyy/AM/blob/3573a37096bc0557261f7fdc109b7005b3950eda/experiment_artifacts/memory_competition_01/MANIFEST.sha256) | 第三版面板，正式运行见 competitionrun。 |
| 证据定位 | [任务](https://github.com/moilxyyyyy/AM/blob/7516b15d6264944e0190979ad6245ce6cf5e1207/localization/TASK.md) · [实现](https://github.com/moilxyyyyy/AM/tree/7516b15d6264944e0190979ad6245ce6cf5e1207/localization) | [工件](https://github.com/moilxyyyyy/AM/tree/7516b15d6264944e0190979ad6245ce6cf5e1207/experiment_artifacts/memory_evidence_localization_01) · [清单](https://github.com/moilxyyyyy/AM/blob/7516b15d6264944e0190979ad6245ce6cf5e1207/experiment_artifacts/memory_evidence_localization_01/MANIFEST.sha256) | A/C/L 标记对照，旧 A 的 80 条历史出处。 |
| 正文生成 | [任务](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/TASK.md) · [实现](https://github.com/moilxyyyyy/AM/tree/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen) | [工件](https://github.com/moilxyyyyy/AM/tree/1a18080625491e6a42a904ce0aba30a87c94e59b/experiment_artifacts/memory_value_generation_01) · [清单](https://github.com/moilxyyyyy/AM/blob/1a18080625491e6a42a904ce0aba30a87c94e59b/experiment_artifacts/memory_value_generation_01/MANIFEST.sha256) | 设计见冻结版，运行结果、首封和终审分开。 |

## 三轮语义复审

| 轮次 | 标签首封 | 独立裁决 |
|---|---|---|
| 竞争 | [8ef92770a7](https://github.com/moilxyyyyy/AM/commit/8ef92770a780ce2bb33fa9fa21b78f91351d981a) | [fe49278f27](https://github.com/moilxyyyyy/AM/blob/fe49278f2743925058734e397ae5872beecc7f44/gmem_research/audits/memory_competition_01/advisor/MEMORY_COMPETITION_01_REVIEW.md) |
| 定位 | [b2c8f0ef33](https://github.com/moilxyyyyy/AM/commit/b2c8f0ef3335d69a582b92548a4837d26c1f2d97) | [99d1eb86ff](https://github.com/moilxyyyyy/AM/blob/99d1eb86fff1d24acb65f8b29212562e17652791/gmem_research/audits/memory_evidence_localization_01/advisor/REVIEW.md) |
| 正文 | [afedc9f8b3](https://github.com/moilxyyyyy/AM/commit/afedc9f8b3373591908028493c3c9a9e15209451) | [de68dd70fb](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/REVIEW.md) |

正文生成版本链由定位终稿、[DOC](https://github.com/moilxyyyyy/AM/commit/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef)、[TIP](https://github.com/moilxyyyyy/AM/commit/1a18080625491e6a42a904ce0aba30a87c94e59b)、[首次封存](https://github.com/moilxyyyyy/AM/commit/afedc9f8b3373591908028493c3c9a9e15209451)、[终审](https://github.com/moilxyyyyy/AM/commit/de68dd70fb038bdaff7189141a04ec22f507ccd1)组成。[复算说明](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/README.md)、[原判摘要](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/labels.sha256)及[审计文件清单](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/gmem_research/audits/memory_value_generation_01/advisor/SHA256SUMS)均按终稿读取。终稿中的 checkpoints.json 仅保留打散判读阶段的草稿记录。

## 设计前的重点原文

- 长度实验核对 [干预实现](https://github.com/moilxyyyyy/AM/blob/5a24d9a15c7cf039d26b7ba12486727beaa5fc9f/lengthdiag/engine.py)、[计分](https://github.com/moilxyyyyy/AM/blob/5a24d9a15c7cf039d26b7ba12486727beaa5fc9f/lengthdiag/score.py)。边界实验核对 [调度](https://github.com/moilxyyyyy/AM/blob/04e2f22675d1adb784c47ae6cfb630dd35f437d4/boundarydiag/pulse.py)、[配对检查](https://github.com/moilxyyyyy/AM/blob/04e2f22675d1adb784c47ae6cfb630dd35f437d4/boundarydiag/audit_boundary.py)。两目录的 REVIEW.md 均为冻结前自查，不能代替正式结果。
- 竞争实验另查 [正式运行协议](https://github.com/moilxyyyyy/AM/blob/3573a37096bc0557261f7fdc109b7005b3950eda/competitionrun/TASK.md)。panel、prep 及其版本、shared、run 只用于追查形成过程。定位准备版见 [research/memory-evidence-localization-01-ready](https://github.com/moilxyyyyy/AM/commit/96de3e86cd893c2e46b51252e66b5560b3140c17)。
- 正文生成涉及 [输入及对照](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/design.py)、[运行校验](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/audit_run.py)、[生成入口](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/blind_tri.py)、[复用解码](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/basediag/run_local.py)、[判读与计分](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/score.py)、[第二路](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/second.py)、[时间线](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/timeline.py) 与 [64 行证据表](https://github.com/moilxyyyyy/AM/blob/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef/valuegen/evidence.tsv)。只有相应问题需要时才打开。

## 早期研究与分支地图

[v3.2 研究计划](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/DLM_Generative_Memory_Research_Plan_v3.2.md) · [原任务](https://github.com/moilxyyyyy/AM/blob/de68dd70fb038bdaff7189141a04ec22f507ccd1/CURSOR_TASK_DLM_Generative_Memory_v3.2.md) · [MIX 独立复核](https://github.com/moilxyyyyy/AM/blob/df378b4b0ac05824304e609009273f422f5a1aeb/gmem_research/audits/mixval_independent_review_01/README.md)。早期运行目录按历史版本定位如下。

[ab_maskfix_12](https://github.com/moilxyyyyy/AM/tree/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/ab_maskfix_12) · [ab_maskfix_b13](https://github.com/moilxyyyyy/AM/tree/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/ab_maskfix_b13) · [fixv3_dingo_joint_01](https://github.com/moilxyyyyy/AM/tree/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/fixv3_dingo_joint_01) · [fixv3_tail19_01](https://github.com/moilxyyyyy/AM/tree/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/fixv3_tail19_01) · [fixv3_fixed_pos19_01](https://github.com/moilxyyyyy/AM/tree/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/fixv3_fixed_pos19_01) · [fixv3_p_probe19_01](https://github.com/moilxyyyyy/AM/tree/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/fixv3_p_probe19_01) · [fixv3_fo_matched_01](https://github.com/moilxyyyyy/AM/tree/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/fixv3_fo_matched_01) · [fixv3_mix_value_only_01](https://github.com/moilxyyyyy/AM/tree/0540cfcee46ace0f42913f5859aa005909ced312/gmem_research/runs/fixv3_mix_value_only_01)

下表是建库前所见分支的历史快照，供失效路径恢复与版本比对。仅用于定位，后续不要求全量刷新。新研究按轮补充上方正式入口。

| 分支 | 建库时提交 |
|---|---|
| `ai-review-ensemble-v1` | [cde6f6c43b5a](https://github.com/moilxyyyyy/AM/commit/cde6f6c43b5add626faaa051492d65bb369a4e7a) |
| `audit/memory-competition-advisor-01` | [fe49278f2743](https://github.com/moilxyyyyy/AM/commit/fe49278f2743925058734e397ae5872beecc7f44) |
| `audit/memory-evidence-localization-advisor-01` | [99d1eb86fff1](https://github.com/moilxyyyyy/AM/commit/99d1eb86fff1d24acb65f8b29212562e17652791) |
| `audit/memory-value-generation-advisor-01` | [de68dd70fb03](https://github.com/moilxyyyyy/AM/commit/de68dd70fb038bdaff7189141a04ec22f507ccd1) |
| `audit/mixval-independent-0540cf` | [df378b4b0ac0](https://github.com/moilxyyyyy/AM/commit/df378b4b0ac05824304e609009273f422f5a1aeb) |
| `docs/grok-reviewer-migration-v2` | [d2f89aa554cc](https://github.com/moilxyyyyy/AM/commit/d2f89aa554cc9986aa61a8adabf42a190c343079) |
| `docs/v3.2-corrections-2026-12-21` | [ef4ef7283c8c](https://github.com/moilxyyyyy/AM/commit/ef4ef7283c8c9a4b8938b2dd6cc4ecfec32e4996) |
| `h-explore-s-assumed-v1` | [0540cfcee46a](https://github.com/moilxyyyyy/AM/commit/0540cfcee46ace0f42913f5859aa005909ced312) |
| `llada-structured-output-verification-v1` | [d885ae7961fb](https://github.com/moilxyyyyy/AM/commit/d885ae7961fb2eea2260a01c4d97044fb8fba965) |
| `main` | [1b80571cae24](https://github.com/moilxyyyyy/AM/commit/1b80571cae24ac2fa2d80d3a3411d14a8614d2f2) |
| `research/memory-boundary-01` | [04e2f22675d1](https://github.com/moilxyyyyy/AM/commit/04e2f22675d1adb784c47ae6cfb630dd35f437d4) |
| `research/memory-competition-01-panel` | [e90973a8fd9a](https://github.com/moilxyyyyy/AM/commit/e90973a8fd9aa5514cb1e62261c4b2e7e10f3ed1) |
| `research/memory-competition-01-panel2` | [085880661bea](https://github.com/moilxyyyyy/AM/commit/085880661bea94be2ddab70dcfe8dc057d7a516f) |
| `research/memory-competition-01-panel3` | [9176be466e5a](https://github.com/moilxyyyyy/AM/commit/9176be466e5aba012090168f70ceec3b8770e26f) |
| `research/memory-competition-01-prep` | [0ec21d286d27](https://github.com/moilxyyyyy/AM/commit/0ec21d286d2776cf1243a51c4b154332fd2b120c) |
| `research/memory-competition-01-prep2` | [5cf0d192b843](https://github.com/moilxyyyyy/AM/commit/5cf0d192b84368ecdc42ea22b3d1e5b3050117a9) |
| `research/memory-competition-01-prep3` | [e95dd57c2af8](https://github.com/moilxyyyyy/AM/commit/e95dd57c2af888bfcea770049bde74026cfbb633) |
| `research/memory-competition-01-run` | [09535e7f9be4](https://github.com/moilxyyyyy/AM/commit/09535e7f9be420102bbeaeacd263ae23d4108eaf) |
| `research/memory-competition-01-shared` | [6ef1f2df840f](https://github.com/moilxyyyyy/AM/commit/6ef1f2df840fa7a3aa17764b3cf670df4d8109ed) |
| `research/memory-competition-01` | [3573a37096bc](https://github.com/moilxyyyyy/AM/commit/3573a37096bc0557261f7fdc109b7005b3950eda) |
| `research/memory-evidence-localization-01-ready` | [96de3e86cd89](https://github.com/moilxyyyyy/AM/commit/96de3e86cd893c2e46b51252e66b5560b3140c17) |
| `research/memory-evidence-localization-01` | [7516b15d6264](https://github.com/moilxyyyyy/AM/commit/7516b15d6264944e0190979ad6245ce6cf5e1207) |
| `research/memory-layers-01` | [2ad5d1af0bcf](https://github.com/moilxyyyyy/AM/commit/2ad5d1af0bcf71110359bfa645107ebcc0c6285b) |
| `research/memory-length-evidence-01` | [5a24d9a15c7c](https://github.com/moilxyyyyy/AM/commit/5a24d9a15c7cf039d26b7ba12486727beaa5fc9f) |
| `research/memory-topic-recognition-01` | [8e82d25c7f94](https://github.com/moilxyyyyy/AM/commit/8e82d25c7f94e4447ce9d9dbcfb5adeb9184629d) |
| `research/memory-value-generation-01-ready` | [89ea948940b7](https://github.com/moilxyyyyy/AM/commit/89ea948940b7bf9cb4a3aeadbd1cdc50774944ef) |
| `research/memory-value-generation-01` | [1a1808062549](https://github.com/moilxyyyyy/AM/commit/1a18080625491e6a42a904ce0aba30a87c94e59b) |
| `review/gmem-v3.2-audit-corrections` | [190f06a589ec](https://github.com/moilxyyyyy/AM/commit/190f06a589ecb9c3c243c3dc79b70e3caac934ff) |
