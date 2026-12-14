#!/usr/bin/env bash
set -euo pipefail

LOG_DIR="${HOME}/.local/state/neonforge"
LOG_FILE="${LOG_DIR}/keepalive.log"
mkdir -p "${LOG_DIR}"

TS="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
if OUT="$(curl -fsS --max-time 25 -o /dev/null -w "%{http_code} %{time_total}s" "https://neonforge-x402-node.onrender.com/health" 2>&1)"; then
  echo "${TS} OK ${OUT}" >> "${LOG_FILE}"
else
  echo "${TS} FAIL ${OUT}" >> "${LOG_FILE}"
fi

if [[ -f "${LOG_FILE}" ]]; then
  LINES="$(wc -l < "${LOG_FILE}" | tr -d ' ')"
  if [[ "${LINES}" -gt 500 ]]; then
    tail -n 500 "${LOG_FILE}" > "${LOG_FILE}.tmp" && mv "${LOG_FILE}.tmp" "${LOG_FILE}"
  fi
fi
