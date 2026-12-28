# MIXVAL CPU audit 01

Independent CPU auditor for `fixv3_mix_value_only_01`.

```bash
R=/data/lxy/agent_memory
J=$R/gmem_research/audits/mixval_cpu_audit_01
W=$R/.local_runs/mixval_cpu_audit_01
PY=$R/gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/.venv/bin/python
export CUDA_VISIBLE_DEVICES="" NVIDIA_VISIBLE_DEVICES=none
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=1
export HF_HOME=$W/hf TOKENIZERS_PARALLELISM=false
unset PYTHONPATH
$PY -I -B $J/src/driver.py --root $R --work $W --base 9c870f1eeee03816730c2c324057a430c650a028 preflight
```

Replay:

```bash
$PY -I -B $J/src/driver.py --root $R --work $W --base 9c870f1eeee03816730c2c324057a430c650a028 replay --case M32
$PY -I -B $J/src/driver.py --root $R --work $W --base 9c870f1eeee03816730c2c324057a430c650a028 replay-random --nonce-hex <64 hex>
$PY -I -B $J/src/driver.py --root $R --work $W --base 9c870f1eeee03816730c2c324057a430c650a028 replay-public
$PY -I -B $J/src/driver.py --root $R --work $W --base 9c870f1eeee03816730c2c324057a430c650a028 inspect-case --case M48
```
