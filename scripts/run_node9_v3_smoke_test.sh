#!/bin/bash
# Run the reproducible node9 V3 tumor-normal FASTQ smoke test.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_ID="${RUN_ID:-v3_manual_$(date +%Y%m%d_%H%M%S)}"
ONCOTREE_CODE="${ONCOTREE_CODE:-MEL}"
WORK_ROOT="${WES_V3_TEST_ROOT:-/PUBLIC/gomics/guofenghua/project/wes_v3_smoke_tests}"

# Avoid locale warnings on node9 child shells.
export LC_ALL="${PIPELINE_BOOTSTRAP_LOCALE:-C}"
export LANG="${PIPELINE_BOOTSTRAP_LOCALE:-C}"
export LC_CTYPE="${PIPELINE_BOOTSTRAP_LOCALE:-C}"

if [ -z "${ONCOKB_API_TOKEN:-}" ] && [ -z "${ONCOKB_API_TOKEN_FILE:-}" ]; then
    read -r -s -p "OncoKB token: " ONCOKB_API_TOKEN
    echo
    export ONCOKB_API_TOKEN
fi

bash "${SCRIPT_DIR}/run_tiny_tn_e2e_test.sh" \
    --work-root "${WORK_ROOT}" \
    --run-id "${RUN_ID}" \
    --pairs-per-target 330 \
    --threads 2 \
    --enable-oncokb \
    --oncotree-code "${ONCOTREE_CODE}" \
    "$@"
