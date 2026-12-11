# PROGRESS_2：MemOps V2 训练与最终评测

- 基准提交：`49d2b5d`。写这份报告时的 HEAD：`49d2b5db09120516458aa314545a956b2d238419`。
- 机器：Linux-6.8.0-60-generic-x86_64-with-glibc2.39。GPU：2 × NVIDIA A100-SXM4-80GB。
- Python 与依赖以 `agentic-dlm-memory/configs/versions.yaml` 为准。
- WandB 在线接口返回 403，训练曲线写在本地 `outputs/wandb`，模式是 offline。
- Dream 使用 masked discrete diffusion loss；Qwen 使用 causal next-token loss。随机裁短 response 的 `perbatch_cutoff` 关闭，避免静默截断 Assistant Target。

## 环境版本

```yaml
python: 3.11.18
conda_prefix: /data/lxy/conda_envs/diffusion_memory
dllm_commit: ca176752fbceec49c6b4777a2c18ae88e4eb10ed
dllm_repo: https://github.com/ZHZisZZ/dllm
dream_base: Dream-org/Dream-v0-Base-7B
dream_base_revision: 6572adb5535263e4d1a337b56942ba48b6dee2a9
dream_instruct: Dream-org/Dream-v0-Instruct-7B
ar_baseline: Qwen/Qwen2.5-7B-Instruct
embedding: BAAI/bge-m3
transformers: 4.57.0
accelerate: 1.11.0
peft: 0.17.1
datasets: 4.2.0
context_cap_tokens: 2048
model_config_max_position_embeddings: 131072
hf_endpoint: https://hf-mirror.com
gpus: [0, 1]
gpu_name: NVIDIA A100-SXM4-80GB
```

## 数据审计

- 样本数：{'dev': 218, 'test': 270, 'train': 2000}。最长 Gold Target 216 token。共同 `max_new_tokens`=512。过滤 0，截断 0。
- dream dev: full p50/p95/max=861/1120/1137，target p50/p95/max=165/206/216
- dream test: full p50/p95/max=861/1119/1137，target p50/p95/max=165/206/216
- dream train: full p50/p95/max=861/1120/1137，target p50/p95/max=165/206/216
- qwen dev: full p50/p95/max=871/1130/1147，target p50/p95/max=165/206/216
- qwen test: full p50/p95/max=871/1129/1147，target p50/p95/max=165/206/216
- qwen train: full p50/p95/max=871/1130/1147，target p50/p95/max=165/206/216

## Smoke

- 门禁：`{"dream": {"improved": true}, "qwen": {"improved": true}}`
### smoke dream_base
- CONSOLIDATE: n=96, json_ok_rate=0.0000, schema_ok_rate=0.0000, fact_f1=0.0000, evidence_f1=0.0000, unsupported_fact_rate=0.0000
- EDIT: n=96, json_ok_rate=0.1042, schema_ok_rate=0.0000, fact_f1=0.7798, strict_patch_exact_match=0.2604, final_state_exact_match=0.3333, final_active_fact_exact_match=0.3333, no_op_accuracy=0.0000, unsupported_edit_rate=0.0000, stale_fact_rate=0.5000, unchanged_fact_retention=1.0000
### smoke dream_sft
- CONSOLIDATE: n=96, json_ok_rate=0.1042, schema_ok_rate=0.0000, fact_f1=0.0508, evidence_f1=0.0457, unsupported_fact_rate=0.0586
- EDIT: n=96, json_ok_rate=0.4271, schema_ok_rate=0.1667, fact_f1=0.7798, strict_patch_exact_match=0.2708, final_state_exact_match=0.3333, final_active_fact_exact_match=0.3333, no_op_accuracy=0.5000, unsupported_edit_rate=0.0208, stale_fact_rate=0.5000, unchanged_fact_retention=1.0000
### smoke qwen_base
- CONSOLIDATE: n=96, json_ok_rate=0.8646, schema_ok_rate=0.0000, fact_f1=0.3347, evidence_f1=0.3176, unsupported_fact_rate=0.7012
- EDIT: n=96, json_ok_rate=1.0000, schema_ok_rate=0.3854, fact_f1=0.8594, strict_patch_exact_match=0.2292, final_state_exact_match=0.4583, final_active_fact_exact_match=0.4583, no_op_accuracy=0.5938, unsupported_edit_rate=0.0122, stale_fact_rate=0.3125, unchanged_fact_retention=1.0000
### smoke qwen_sft
- CONSOLIDATE: n=96, json_ok_rate=1.0000, schema_ok_rate=0.9896, fact_f1=0.9988, evidence_f1=0.9988, unsupported_fact_rate=0.0000
- EDIT: n=96, json_ok_rate=1.0000, schema_ok_rate=1.0000, fact_f1=1.0000, strict_patch_exact_match=1.0000, final_state_exact_match=1.0000, final_active_fact_exact_match=1.0000, no_op_accuracy=1.0000, unsupported_edit_rate=0.0000, stale_fact_rate=0.0000, unchanged_fact_retention=1.0000

## 训练

- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/final/dream/seed_123`：status=complete，seed=123，lr=2e-05，steps=189，train_loss=0.2708175430695216，runtime_s=1296.6669，trainable=40370176，checkpoint=`/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/final/dream/seed_123/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/final/dream/seed_3407`：status=complete，seed=3407，lr=2e-05，steps=189，train_loss=0.2452257411189811，runtime_s=1294.8029，trainable=40370176，checkpoint=`/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/final/dream/seed_3407/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/final/dream/seed_42`：status=complete，seed=42，lr=2e-05，steps=189，train_loss=0.26308347576509705，runtime_s=1290.3614，trainable=40370176，checkpoint=`/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/dream/lr_2e-5/seed_42/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/final/qwen/seed_123`：status=complete，seed=123，lr=5e-05，steps=189，train_loss=0.025769999142515685，runtime_s=777.577，trainable=40370176，checkpoint=`outputs/v2_training/final/qwen/seed_123/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/final/qwen/seed_3407`：status=complete，seed=3407，lr=5e-05，steps=189，train_loss=0.026581615020173588，runtime_s=770.4773，trainable=40370176，checkpoint=`outputs/v2_training/final/qwen/seed_3407/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/final/qwen/seed_42`：status=complete，seed=42，lr=5e-05，steps=189，train_loss=0.026467475155614827，runtime_s=772.9051，trainable=40370176，checkpoint=`outputs/v2_training/tuning/qwen/lr_5e-5/seed_42/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/smoke/dream/seed_42`：status=complete，seed=42，lr=5e-05，steps=120，train_loss=0.06420220149060091，runtime_s=310.6766，trainable=40370176，checkpoint=`/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/smoke/dream/seed_42/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/smoke/qwen/seed_42`：status=complete，seed=42，lr=5e-05，steps=120，train_loss=0.04363568647725818，runtime_s=174.6448，trainable=40370176，checkpoint=`outputs/v2_training/smoke/qwen/seed_42/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/dream/lr_1e-5/seed_42`：status=complete，seed=42，lr=1e-05，steps=189，train_loss=0.3735803422473726，runtime_s=1292.0448，trainable=40370176，checkpoint=`/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/dream/lr_1e-5/seed_42/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/dream/lr_2e-5/seed_42`：status=complete，seed=42，lr=2e-05，steps=189，train_loss=0.26308347576509705，runtime_s=1290.3614，trainable=40370176，checkpoint=`/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/dream/lr_2e-5/seed_42/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/dream/lr_5e-5/seed_42`：status=complete，seed=42，lr=5e-05，steps=189，train_loss=0.16243080380890104，runtime_s=1289.3788，trainable=40370176，checkpoint=`/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/dream/lr_5e-5/seed_42/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/qwen/lr_1e-5/seed_42`：status=complete，seed=42，lr=1e-05，steps=189，train_loss=0.08075017127252761，runtime_s=775.4013，trainable=40370176，checkpoint=`outputs/v2_training/tuning/qwen/lr_1e-5/seed_42/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/qwen/lr_2e-5/seed_42`：status=complete，seed=42，lr=2e-05，steps=189，train_loss=0.04632633649029587，runtime_s=775.8027，trainable=40370176，checkpoint=`outputs/v2_training/tuning/qwen/lr_2e-5/seed_42/checkpoint-final`
- `/data/lxy/agent_memory/agentic-dlm-memory/outputs/v2_training/tuning/qwen/lr_5e-5/seed_42`：status=complete，seed=42，lr=5e-05，steps=189，train_loss=0.026467475155614827，runtime_s=772.9051，trainable=40370176，checkpoint=`outputs/v2_training/tuning/qwen/lr_5e-5/seed_42/checkpoint-final`

## Dev 锁定

```json
{
  "dataset_version": "memops-v2.0",
  "samples_sha256": "617e7267472d859c0bcc051b7e1c2286147cd2ef4ffe56758d232fbdd016afff",
  "git_commit": "49d2b5db09120516458aa314545a956b2d238419",
  "dream_model_path": "/data/lxy/agent_memory/models/Dream-v0-Base-7B",
  "qwen_model_path": "/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct",
  "dream_learning_rate": 2e-05,
  "qwen_learning_rate": 5e-05,
  "lora": {
    "r": 16,
    "alpha": 32,
    "dropout": 0.05,
    "target_modules": "all-linear"
  },
  "epochs": 3,
  "per_device_train_batch_size": 2,
  "gradient_accumulation_steps": 8,
  "num_gpus": 2,
  "effective_batch_size": 32,
  "max_length": 2048,
  "dream_steps": 256,
  "max_new_tokens": 512,
  "temperature": 0.0,
  "alg": "entropy",
  "qwen_decode": "greedy",
  "seeds": [
    42,
    123,
    3407
  ],
  "selection_seed": 42,
  "dream_steps_grid": [
    {
      "steps": 128,
      "macro_score": 0.23661900026578925,
      "path": "outputs/generative_v2/dev/dream/lr_2e-5/seed_42"
    },
    {
      "steps": 64,
      "macro_score": 0.182280779872523,
      "path": "outputs/generative_v2/dev/dream/lr_2e-5/seed_42_steps_64"
    },
    {
      "steps": 256,
      "macro_score": 0.3097717405967541,
      "path": "outputs/generative_v2/dev/dream/lr_2e-5/seed_42_steps_256"
    }
  ],
  "learning_rate_grid": {
    "dream": [
      {
        "learning_rate": 1e-05,
        "macro_score": 0.18306210863550315
      },
      {
        "learning_rate": 2e-05,
        "macro_score": 0.23661900026578925
      },
      {
        "learning_rate": 5e-05,
        "macro_score": 0.2139823097391905
      }
    ],
    "qwen": [
      {
        "learning_rate": 1e-05,
        "macro_score": 0.8415301441677588
      },
      {
        "learning_rate": 2e-05,
        "macro_score": 0.9846730741226155
      },
      {
        "learning_rate": 5e-05,
        "macro_score": 1.0
      }
    ]
  },
  "locked_at": "2026-12-11T07:13:32.915742+00:00"
}
```

Dream Dev guardrails:
```json
{
  "path": "outputs/generative_v2/dev/dream/lr_2e-5/seed_42",
  "macro_score": 0.23661900026578925,
  "consolidation_score": 0.1567242390636886,
  "editing_score": 0.3165137614678899,
  "guardrails": {
    "consolidation_json_valid_rate": 0.41284403669724773,
    "consolidation_schema_pass_rate": 0.0,
    "unsupported_fact_rate": 0.3080577679201532,
    "editing_json_valid_rate": 0.48623853211009177,
    "editing_schema_pass_rate": 0.1743119266055046,
    "unsupported_edit_rate": 0.0030581039755351682,
    "no_op_accuracy": 0.5,
    "unchanged_fact_retention": 1.0,
    "stale_fact_rate": 0.5045871559633027,
    "efficiency": {
      "mean_seconds": 18.611510852061258,
      "mean_generated_tokens": 185.1559633027523,
      "tokens_per_second": 9.948464945942092,
      "peak_gpu_memory_bytes": 54263593984
    }
  }
}
```

Qwen Dev guardrails:
```json
{
  "path": "outputs/generative_v2/dev/qwen/lr_5e-5/seed_42",
  "macro_score": 1.0,
  "consolidation_score": 1.0,
  "editing_score": 1.0,
  "guardrails": {
    "consolidation_json_valid_rate": 1.0,
    "consolidation_schema_pass_rate": 1.0,
    "unsupported_fact_rate": 0.0,
    "editing_json_valid_rate": 1.0,
    "editing_schema_pass_rate": 1.0,
    "unsupported_edit_rate": 0.0,
    "no_op_accuracy": 1.0,
    "unchanged_fact_retention": 1.0,
    "stale_fact_rate": 0.0,
    "efficiency": {
      "mean_seconds": 0.6991185124860986,
      "mean_generated_tokens": 194.8165137614679,
      "tokens_per_second": 278.66021322864293,
      "peak_gpu_memory_bytes": 20304337408
    }
  }
}
```

## Held-out test

# MemOps V2 held-out test summary

## dream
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

## qwen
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

## Dream minus Qwen
- CONSOLIDATE fact_f1: -0.7850 (95% CI -0.8161, -0.7528)
- CONSOLIDATE evidence_f1: -0.7986 (95% CI -0.8279, -0.7680)
- EDIT strict_patch_exact_match: -0.6321 (95% CI -0.7012, -0.5605)
- EDIT final_state_exact_match: -0.5778 (95% CI -0.6543, -0.4963)

Seed mean and standard deviation describe variation across the three training seeds. The bootstrap interval resamples test examples with the same indices for both models, then averages the three seeds. It is not a confidence interval over a pooled 3x dataset.


## 结论边界

- 这是同一份 MemOps V2 下游数据上的方案比较。Dream 起点是 Base，Qwen 起点是 Instruct，不能当成纯架构因果实验。
- Diffusion steps 和 Qwen 的逐步解码不是同一种计算量。延迟和 token 数在各评测的 metrics 里。
- 数据是程序状态模拟器生成的。Test 表现只说明这个合成分布，不说明真实用户长期记忆。
- 若 Test 汇总不存在，或置信区间同时覆盖明显正差和负差，就不能声称 DLM 优于 AR。
