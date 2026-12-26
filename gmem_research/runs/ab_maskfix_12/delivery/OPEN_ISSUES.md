# OPEN ISSUES（A0/A1）

EXPLORATORY_ONLY · T2_H · S_ASSUMED · OUTPUT_REVIEW_ONLY · INNER_DEV · SINGLE_SEED · NOT_FOR_FORMAL_CLAIMS

## 已确认

1. 历史 `apply_dlm_noise` 在非 serial 曝光中从不把未抽中的参与位置恢复为真值。2543 次非 serial 曝光，旧版洞内输入全部为 MASK（100%），其中 1855 次与修复后输入不同（其余 688 次为实际全遮）。
2. serial 分支（235 次）旧新输入完全一致，原本就是对的。
3. loss 位置（active）旧新一致，所以旧训练日志里的监督计数看不出这个缺陷。

## 已修复（仅源码层面，未训练）

- `gmem.ab.noise.apply_dlm_noise_fixed`，相对原函数只改一个分支。历史函数文件未改。

## 未解决 / 证据不足

| 项 | 状态 | 影响 |
|---|---|---|
| 历史逐曝光输入张量 | 未保存 | 历史归因最高只到 RUN_CONSISTENT，不能写 INPUT_CONFIRMED |
| 训练时源码 | 运行时未提交（SwanLab 记录 HEAD=cde6f6c），首次提交 d272942 | 源码身份靠唯一版本、配置哈希、174 步计数链间接佐证 |
| 原训练命令行 | 未单独保存 | 由 driver.log、SwanLab 配置快照、调度脚本联合佐证 |
| 旧 AR / iLLaDA 的 LoRA 初始化 RNG | 训练入口未设 torch 种子 | 未知；不能由数据 seed 反推 |
| 该缺陷能解释多少历史失败 | 未检验 | 需要另行授权的 B 阶段短对照与续训 |
| 修复后模型质量 | 未知 | 本阶段无任何真实模型前向 |

## 未运行的测试

全仓测试 354 通过、3 跳过、5 失败。5 项失败全部是读取守卫拦截：它们要解析历史审核原件（`test_v3_review_correction*.py`），本轮按“不解析旧票”记为 **NOT_RUN**，迁移前基线同样被拦截。因此这 5 项对新路径的兼容性没有直接验证；只验证了文件字节与模式未变、路径字符串已更新。3 项跳过中 2 项需要 CUDA，1 项前置条件已不存在。

## 采用的解释（请复审者确认）

1. 任务书写“核实 origin 的 push 目标为 moilxyyyyy/AM”。本仓库 `origin` 实际指向 Gitee `ur-lab/Agent-Memory`，`moilxyyyyy/AM` 是 `github` 远端。本轮推送到 `github`，未改 git 配置，未推 Gitee。
2. §9.1 的盲推理输入、§4.1 的 16 组双评名单、§1.2 的 `methods.json` 虽有“A0 生成/冻结”措辞，但位于本轮授权范围之外，未生成（NOT_RUN）。
3. 提示词与 JSON schema（§5）、训练/推理/评分模块未实现（NOT_RUN）。
4. `OUT/locks` 本轮只有 source、panel、parity、budget（及过渡文件 source.pending）；review、methods 属后续阶段。
5. 迁移时只有旧树存在，没有发生两树合并；清单脚本遇到新树已存在会拒绝运行，而不是自动合并。
6. 归档对账中“可解析”按归档 `valid` + V3 三元组 + `apply_plan` 成功判定。

## 本轮对既有文件的改动（仅路径兼容）

| 文件 | 基线 SHA256 | 现 SHA256 |
|---|---|---|
| configs/v3/base.yaml（正式配置） | e055f9afb14e0fecc90bbf54253d1bf7fa002521fea6249c0fabe0197bef984b | de2ccbab9e15f322db57d16c77d0ac060eaf194bc0a21eda1e534cc5827c3b6a |
| configs/v3/h_exploratory.yaml | 7e64e61f62cdb6a3057de603e4a2e5da348f2bde23f230580ef7b84396a281d8 | 7105d873a01b0105d6de4b1fdb257e92c63ba121c89149abe24d2a51a08813de |
| experiment/h_explore_eval.py | 405aca03b2cfa418473be9060bfb26438d13430eb3eff4b2905c7823d87a3c5d | 410daafafbb89443d43a8750e3a200bc3b60c977ef6a7a27685dd7ea563d4987 |
| experiment/private_root.py | a2840c4408458551bead375daae2349798da298a922394ab8c4bb2a8deeb835d | 066a1273dbda12f426cd675260906e49016ea812d698851df6c3520327c8c0f8 |

历史锁里记录的是基线哈希；对照旧哈希时应从固定提交取原件。`base.yaml` 哈希变化意味着以后正式 `decide` 会记录新值，这一点需要研究者知悉。

## 需要研究者决定

- 工作区里 `DLM_Generative_Memory_H_Exploratory_Track_Progress_20261224.md` 在本轮开始前就处于删除状态。本轮未提交这个删除，远端保留该文件。
- `Save_temporarily/` 下 4 个未跟踪的 G0 审核中间文件不在 §15.3 规定的并集内（不属于迁移树、相关历史运行树、本轮 DATA/OUT、代码文档），本轮未纳入。如需归档请指示。
