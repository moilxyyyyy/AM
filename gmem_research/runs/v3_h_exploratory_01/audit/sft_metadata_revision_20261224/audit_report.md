# EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS

## SFT metadata 修订与并行训练审计

日期：2026-12-24  
范围：只修订 metadata，不重训，不启动 EXP2。  
正式 G0 哈希保持 `04f72bc448e697ce056cd4fcbdfb0b94cab51e8eb7154aa5cb932911d5782e9f`。  
正式 `configs/v3/base.yaml` 哈希保持 `e055f9afb14e0fecc90bbf54253d1bf7fa002521fea6249c0fabe0197bef984b`。

## 1. Metadata 修订

原始 `checkpoint.pt` 与 `adapter_model.safetensors` 未覆盖、未删除。  
修订 checkpoint 写在 `audit/sft_metadata_revision_20261224/revised/<arm>/checkpoint.pt`。  
各 adapter 目录新增 `provenance.json`，权重文件未改。

| 臂 | 原始 checkpoint SHA256 | 原始 adapter SHA256 | 修订 checkpoint SHA256 | 逐 tensor 比对 | 重载 |
|---|---|---|---|---|---|
| AR-V1 | `1d0984c0e405fff7cde7a5bffad40d65ca1845944a3842a445b38658cbbb5ad3` | `70a9c6995a867d9d95bb7135e228ee051b4fecf99e5002d0043786bd3fb7ea77` | `411468f70399dfce4220555e31035927d6a709355fe0848f384e4bd3c460babc` | 完全一致 | PASS |
| DLM-V1 | `cd27834a1828a0209b7f119c39c25da0c9fc06e657df821cb296dc84f9fb0825` | `da0a24b04bddad10f587307ad906510521405da3549b7c41c62b8b9e3fb517f4` | `dfca5b897f08fd3a4c30967e141499733e2df9a953de74a9f6a4b729985d18a8` | 完全一致 | PASS |
| AR-V3 | `7787d830816c6412810d081e763b92bc70fc60d43a72a8f5551ef3fd00550917` | `1f764119e12aa8b812e854d8874fba22b579a63581122e104cc9b63701fceb17` | `d50cac156970a642b4ede542fff915da48dd1e141f65fba39a0a3590adff0990` | 完全一致 | PASS |
| DLM-V3 | `e538d83740a63c6b8f1e96dc94d33d867abb32e7bb5bfc083ba6fb24f0b1ae77` | `ebb1d86dce061ff357c168d08f8e7a487831b8fd84415e3d770683c3c267607a` | `b0e149080bf41ecffee9ea6dafac4a7920a5cf55562c56742814be3228abb123` | 完全一致 | PASS |

修订后 checkpoint 新增 `metadata.banner`。adapter、optimizer、RNG、epoch、cursor、global_step 与原始 checkpoint 逐项精确一致。训练日志 SHA 未变。四臂销毁后重载及修订 checkpoint 回灌的 logits `max_abs=0.0`，greedy token mismatch 为 0。

## 2. 并行训练偏差

第 8.1 节要求依次训练四个 adapter。实际执行是：

| 臂 | 启动 | 结束 | GPU |
|---|---|---|---|
| AR-V1 | 2026-12-23T07:05:38Z | 2026-12-23T08:52:15Z | cuda:0 A100-SXM4-80GB |
| DLM-V1 | 2026-12-23T07:05:38Z | 2026-12-23T08:55:58Z | cuda:1 A100-SXM4-80GB |
| AR-V3 | 2026-12-23T08:52:15Z | 2026-12-23T10:28:40Z | cuda:0 A100-SXM4-80GB |
| DLM-V3 | 2026-12-23T08:55:58Z | 2026-12-23T10:33:08Z | cuda:1 A100-SXM4-80GB |

V1 两臂重叠约 106 分钟，V3 两臂重叠约 93 分钟。每臂独立进程、独立 GPU。训练期没有保存连续 GPU 利用率曲线。可见证据是：四臂 loss/grad 全程有限，无 OOM，step 时间中位数约 29–30 秒。并行可能影响墙钟、GPU 秒和吞吐，不能排除对非确定性 kernel 的数值影响；现有日志不能证明与依次训练 bitwise 相同。因此这是明确的第 8.1 节协议偏差，不能自行认定符合要求。

监控在 `ar_v1` 结束时报告 `bad_lr`。复核显示最后一步 cosine 学习率按设计降到 0.0，不是发散。

## 3. 裁定建议

建议采用方案 B：保留现有权重，把并行训练登记为探索性协议偏差。  
不建议把当前结果写成已完全符合第 8.1 节。  
若必须严格满足“依次训练”，只能四臂依次重训。
