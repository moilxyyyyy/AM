#!/usr/bin/env bash
# EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS
# GPU0: AR arms. GPU1: iLLaDA arms. Same seed/budget; only scheduling changes.
set -u
cd /data/lxy/agent_memory/gmem_research
unset LD_LIBRARY_PATH
export PYTHONPATH=src
PY=.venv/bin/python
CFG=configs/v3/h_exploratory.yaml
RUN=v3_h_exploratory_01
LOGDIR=runs/${RUN}/train
mkdir -p "${LOGDIR}"

run_arm() {
  local model="$1"
  local schema="$2"
  local tag="$3"
  echo "ARM ${tag} start $(date -Is)" | tee -a "${LOGDIR}/driver.log"
  if "${PY}" -m gmem.cli train --model "${model}" --schema "${schema}" --seed 42 --config "${CFG}" --run "${RUN}" >> "${LOGDIR}/${tag}.log" 2>&1; then
    echo "ARM ${tag} PASS $(date -Is)" | tee -a "${LOGDIR}/driver.log"
  else
    echo "ARM ${tag} FAIL $(date -Is)" | tee -a "${LOGDIR}/driver.log"
  fi
}

wait_pid() {
  local pid="$1"
  while kill -0 "${pid}" 2>/dev/null; do
    sleep 20
  done
}

role="${1:-}"
if [[ "${role}" == "ar_continue" ]]; then
  wait_pid "${2}"
  echo "ARM ar_v1 finished $(date -Is)" | tee -a "${LOGDIR}/driver.log"
  run_arm ar value_label_time_scope ar_v3
elif [[ "${role}" == "illada_chain" ]]; then
  run_arm illada value_only illada_v1
  run_arm illada value_label_time_scope illada_v3
elif [[ "${role}" == "report_when_done" ]]; then
  while true; do
    ready=1
    for arm in ar_v1 illada_v1 ar_v3 illada_v3; do
      status_file="${LOGDIR}/${arm}/status.json"
      if [[ ! -f "${status_file}" ]]; then
        ready=0
        break
      fi
      state="$("${PY}" -c "import json; print(json.load(open('${status_file}')).get('status',''))")"
      if [[ "${state}" == "RUNNING" || -z "${state}" ]]; then
        ready=0
        break
      fi
    done
    if [[ "${ready}" == "1" ]]; then
      break
    fi
    sleep 30
  done
  "${PY}" -m gmem.cli report --through EXP --config "${CFG}" --run "${RUN}" >> "${LOGDIR}/driver.log" 2>&1 || true
  echo "done $(date -Is)" | tee -a "${LOGDIR}/driver.log"
else
  echo "usage: $0 ar_continue <pid> | illada_chain | report_when_done" >&2
  exit 2
fi
