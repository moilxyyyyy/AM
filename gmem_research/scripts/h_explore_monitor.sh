#!/usr/bin/env bash
# EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS
set -u
cd /data/lxy/agent_memory/gmem_research
RUN=runs/v3_h_exploratory_01
LOGDIR=${RUN}/train
MON=${LOGDIR}/monitor.log
STALL_SEC=600
mkdir -p "${LOGDIR}"

status_of() {
  local arm="$1"
  local f="${LOGDIR}/${arm}/status.json"
  if [[ ! -f "${f}" ]]; then
    echo "MISSING"
    return
  fi
  python3 -c "import json; print(json.load(open('${f}')).get('status',''))"
}

health_of() {
  local arm="$1"
  python3 - <<PY
import json, math
from pathlib import Path
arm = "${arm}"
p = Path("${LOGDIR}") / arm / "metrics.jsonl"
if not p.is_file() or p.stat().st_size == 0:
    print("NO_METRICS")
    raise SystemExit
rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
issues = []
losses = [r.get("loss") for r in rows]
grads = [r.get("grad_norm") for r in rows]
lrs = [r.get("lr") for r in rows]
steps = [r.get("step_seconds") for r in rows]
if any(x is None or not math.isfinite(float(x)) for x in losses):
    issues.append("nonfinite_loss")
if any(x is None or not math.isfinite(float(x)) for x in grads):
    issues.append("nonfinite_grad")
if any(x is None or not math.isfinite(float(x)) or float(x) < 0 for x in lrs):
    issues.append("bad_lr")
# Cosine schedule reaches 0 on the final update; that is expected.
if any(float(x) == 0 for x in lrs[:-1]):
    issues.append("lr_zero_before_end")
if any(float(x) > 5e-5 + 1e-12 for x in lrs if x is not None):
    issues.append("lr_above_budget")
if losses and float(losses[-1]) <= 0:
    issues.append("nonpositive_loss")
# Early warmup can fluctuate; after 8 steps, a 2x jump over recent median is unhealthy.
if len(losses) >= 8:
    recent = sorted(float(x) for x in losses[-8:])
    median = recent[len(recent)//2]
    if median > 0 and float(losses[-1]) > 2.0 * median:
        issues.append(f"loss_spike:{losses[-1]:.3f}>{2*median:.3f}")
    if float(losses[-1]) > float(losses[0]) * 1.25:
        issues.append("loss_not_improving")
grad_cap = 20.0 if arm.startswith("ar_") else 120.0
if grads and float(grads[-1]) > grad_cap:
    issues.append(f"grad_explode:{grads[-1]:.2f}")
if len(steps) >= 4:
    recent_steps = [float(x) for x in steps[-4:] if x is not None]
    if recent_steps and max(recent_steps) > 180:
        issues.append("step_too_slow")
peak = max(float(r.get("peak_reserved_mb") or 0) for r in rows)
if peak > 78000:
    issues.append(f"memory_near_oom:{peak:.0f}")
print("OK" if not issues else "UNHEALTHY:" + ",".join(issues))
PY
}

last_step() {
  local arm="$1"
  local f="${LOGDIR}/${arm}/metrics.jsonl"
  if [[ ! -f "${f}" || ! -s "${f}" ]]; then
    echo "0 0"
    return
  fi
  python3 - <<PY
import json, os, time
from pathlib import Path
p=Path("${f}")
rows=[json.loads(l) for l in p.read_text().splitlines() if l.strip()]
last=rows[-1]
age=time.time()-p.stat().st_mtime
print(last.get("global_step",0), int(age), round(float(last.get("loss",0)),4), last.get("epoch",0))
PY
}

echo "monitor start $(date -Is)" | tee -a "${MON}"
while true; do
  now=$(date -Is)
  line="${now}"
  problem=""
  done_n=0
  for arm in ar_v1 illada_v1 ar_v3 illada_v3; do
    st=$(status_of "${arm}")
    read -r step age loss epoch <<<"$(last_step "${arm}")"
    health="NA"
    if [[ "${st}" == "RUNNING" || "${st}" == "PASS" ]]; then
      health=$(health_of "${arm}")
    fi
    line="${line} | ${arm}:${st}:e${epoch}:s${step}:loss${loss}:age${age}s:${health}"
    if [[ "${health}" == UNHEALTHY:* ]]; then
      problem="${health} ${arm}"
    fi
    if [[ "${st}" == "PASS" || "${st}" == "BLOCKED" ]]; then
      done_n=$((done_n+1))
    fi
    if [[ "${st}" == "BLOCKED" ]]; then
      problem="BLOCKED ${arm}"
    fi
    if [[ "${st}" == "RUNNING" && "${age}" -gt "${STALL_SEC}" && "${step}" != "0" ]]; then
      problem="STALL ${arm} age=${age}s"
    fi
    if [[ "${st}" == "RUNNING" && "${step}" == "0" && "${age}" -gt 900 ]]; then
      problem="NO_STEP ${arm}"
    fi
  done
  # V1 finished but V3 never started.
  for pair in "ar_v1 ar_v3" "illada_v1 illada_v3"; do
    set -- ${pair}
    s1=$(status_of "$1")
    s3=$(status_of "$2")
    if [[ "${s1}" == "PASS" && "${s3}" == "MISSING" ]]; then
      # allow a short handoff window
      if ! pgrep -f "gmem.cli train --model ${1%%_*}" >/dev/null 2>&1; then
        sleep 20
        s3=$(status_of "$2")
        if [[ "${s3}" == "MISSING" ]]; then
          problem="V3_NOT_STARTED $2"
        fi
      fi
    fi
  done
  echo "${line}" | tee -a "${MON}"
  if [[ -n "${problem}" ]]; then
    echo "ALERT ${problem}" | tee -a "${MON}"
    exit 1
  fi
  if [[ "${done_n}" -eq 4 ]]; then
    echo "ALL_ARMS_TERMINAL $(date -Is)" | tee -a "${MON}"
    # wait briefly for report
    for i in 1 2 3 4 5 6; do
      if [[ -f "${RUN}/report/exploratory.json" ]]; then
        echo "REPORT_READY $(date -Is)" | tee -a "${MON}"
        exit 0
      fi
      sleep 10
    done
    echo "REPORT_MISSING $(date -Is)" | tee -a "${MON}"
    exit 0
  fi
  sleep 60
done
