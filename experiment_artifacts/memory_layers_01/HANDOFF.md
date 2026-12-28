# MEMORY_LAYERS_01 HANDOFF

DOC=`2011a258f6f8a605e91b9f6a2296762b8f902db0`
CODE=`db4ea304aa39413e810d4067b8b5a13f3a198c58`
branch=`research/memory-layers-01`
semantic=`NOT_ASSESSED`
natural_single=`NOT_ESTIMABLE`
next_allowed=`INDEPENDENT_REVIEW_ONLY`

本文件只记录执行观察与证据范围。不含研究裁决。

## 命令与退出码

独立工作树：`/data/lxy/agent_memory_layers01`，检出 DOC。资产根：`/data/lxy/agent_memory`。工件根：`/data/lxy/agent_memory/.local_runs/memory_layers_01`。

| 阶段 | 命令 | 起止 (UTC) | 退出码 |
|---|---|---|---|
| 7.1 | `git worktree add --detach /data/lxy/agent_memory_layers01 2011a258f6f8a605e91b9f6a2296762b8f902db0` | 2026-12-28T13:07:14Z – 13:07:24Z | 0 |
| ready | `bash basediag/stage.sh ready "$W" "$A"` | 2026-12-28T13:07:30Z – 13:08:45Z | 0 |
| pilot | `bash basediag/stage.sh pilot "$W" "$A" 0 1` | 2026-12-28T13:08:58Z – 13:15:04Z | 0 |
| rest | `bash basediag/stage.sh rest "$W" "$A" 0 1` | 2026-12-28T13:15:10Z – 15:58:13Z | 0 |
| chain | `python basediag/check_chain.py "$W" final` | 交付前复跑 | 0 |

ready 末行：`plan public_replay_sha256 aa9be8b5814cbacb57074376a59d01eb6eccc4ecc7f769dcac7465fc18ee0d7f semantic NOT_ASSESSED`

pilot 末行：`pilot public_replay_sha256 2f7b2718bca91e08e1f6ea53e193fcb5bc6481ac723b16c267831166e127aff3 semantic NOT_ASSESSED`

rest 末行：`final public_replay_sha256 8843e6c09bb76eb8e9ee32f4a48194c3fb391398dca815bd5227517b8aa8df61 semantic NOT_ASSESSED`

未重跑已完成阶段。未训练，未改提示或样本，未读验证集或测试集，未启动语义评审。

## 设备映射

两张 A100-SXM4-80GB，允许共享占用。pilot 与 rest 均传入设备 `0 1`：TRI 使用 0，BASE 使用 1，二者结束后 AR 使用 0。脚本计时不含完整设备申请与释放，不用于效率结论。

| 臂 | pilot device | rest device | pilot peak_bytes | rest peak_bytes |
|---|---|---|---:|---:|
| TRI | 0 | 0 | 16762851840 | 17391133184 |
| BASE | 1 | 1 | 16595079680 | 17223361024 |
| AR | 0 | 0 | 16580924928 | 17185193984 |

## 测试

`proof/tests.log`：8 个测试方法全部 ok，0 skip；随后 1 个流程测试方法 ok，0 skip。面板盲输入与键表摘要与任务书锁定值一致。

## 数量与前向

每臂 87 请求、123 条输出位置、90 个结果文件。首批 4 请求计入 87，其余 83 未重复。

| 臂 | 请求 | 条数 | 前向 |
|---|---:|---:|---:|
| TRI | 87 | 123 | 5568 |
| BASE | 87 | 123 | 5568 |
| AR | 87 | 123 | 3560 |
| 合计 | 261 | 369 | 14696 |

扩散两臂前向合计 11136。

## 摘要

- `panel/blind.jsonl` `65005a2c94420a1b917c841766c679cf8880540438fbcb6c115f3c7b1241ce35`
- `panel/key.jsonl` `3fbd4a174aa8b8f07fa81ce60a904c5cdf7a4f3ef265c47d8f5a1a6cb6659bd8`
- `proof/assets.json` `b15bf681480de1b507312a9f64221cfee3b44499e68c4ba92be6ed6e65510ff3`
- `proof/plan.json` `2fff6946f620c69b380992226a8f6597eb1130507af7514a9227069904611517`
- `proof/pilot.json` `d42b1eef4baef25acd5079a8ec9d7babaed311b6ca9501a72a99ede60a8c1563`
- `proof/final.json` `c6deb368de5e0ff6b474027f9f06c737fb48504b946770f6dcd2efac0257fc02`
- `proof/tests.log` `096eee64fc50d6e5c7bb78cd8874879cfb2eeeea7762708eb63087c75fadb390`
- TRI 计划 `db0fba540b6a1a280ff5182540d906760d2c43aaa60014b5a3a9301e61dc4354`
- BASE 计划 `ae606a8d8102ef99cdf5d3867fa392f7661651d4f46047e850977a180a636c92`
- AR 计划 `1163114d8e026d24c2715032181e4c9ed93d6a2728db94afc4c30b3bf5ae714d`
- TRI 适配器张量摘要 `da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510`
- AR 适配器张量摘要 `427eec567d979fcb3a891d95b44a71932e304fc2e34acabcfa7fa7143a199b6d`

## 本机保留检查行

路径：`/data/lxy/agent_memory/.local_runs/memory_layers_01/rows/<arm>/<id>/<forward>.f32`

- TRI 5568
- BASE 5568
- AR 123
- 合计 11259

这些浮点行、权重和缓存未纳入本交付。

## 证据边界

独立验收覆盖任务书规定的公开回放、资产身份、计划、轨迹与已保存检查行抽查。GitHub 复核不能直接核验未上传权重或浮点行。摘要与进程回执不能证明从未发生未留痕的额外调用。`semantic=NOT_ASSESSED`。

## 异常与偏离

- 执行会话在 rest 运行期间中断；原 rest 进程继续运行并以退出码 0 结束。未重跑 ready、pilot 或 rest。
- 推理期间两张 GPU 上存在其他共享占用。
- 执行器本地日志保存在工件目录之外，未纳入本交付。
- 主工作树原有未提交改动保持原样，未切换主工作树分支。
- 阶段日志含 `torch_dtype` 弃用提示与 checkpoint 加载进度，无阶段失败。
- 未执行项：训练、语义评审、额外探针、逐条扩散生成、验证集/测试集评估。
