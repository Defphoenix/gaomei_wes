#!/usr/bin/env bash
# Deploy the reviewed WES update, portal, and internal BAM browser to node9.

set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
SSH_TARGET="${WES_REMOTE_SSH_TARGET:-guofenghua@192.168.3.109}"
SSH_KEY="${WES_REMOTE_SSH_KEY:-$HOME/.ssh/codex_wes_node9_ed25519}"
PIPELINE_ROOT="${WES_REMOTE_PIPELINE_ROOT:-/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3}"
PORTAL_ROOT="${WES_PORTAL_ROOT:-/PUBLIC/gomics/guofenghua/project/wes_portal}"
MAMBA="${WES_REMOTE_MAMBA:-/PUBLIC/gomics/guofenghua/miniforge3/bin/mamba}"
NGINX_ENV="${BAM_NGINX_ENV_PREFIX:-/PUBLIC/gomics/guofenghua/envs/wes/wes_browser_env}"
PROJECT_DIR="${WES_PUBLISH_PROJECT_DIR:-/PUBLIC/gomics/guofenghua/project/project_02_zhuguoqing/wes_run2}"
PROJECT_CODE="${WES_PUBLISH_PROJECT_CODE:-project_02_zhuguoqing}"
PAIR_ID="${WES_PUBLISH_PAIR_ID:-SH05677_vs_SH05678}"
TUMOR_ID="${WES_PUBLISH_TUMOR_ID:-SH05677}"
NORMAL_ID="${WES_PUBLISH_NORMAL_ID:-SH05678}"
SAMTOOLS="${WES_REMOTE_SAMTOOLS:-/PUBLIC/gomics/guofenghua/envs/wes/big_wes_pipeline_env/bin/samtools}"
NODE_BIN="${WES_NODE_BIN:-$(command -v node || true)}"
SSH=(env LANG=C LC_ALL=C LC_CTYPE=C ssh -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=10)

if [ -z "${NODE_BIN}" ] || [ ! -x "${NODE_BIN}" ]; then
    echo "Local Node.js not found. Set WES_NODE_BIN." >&2
    exit 1
fi

echo "[1/6] Deploy pipeline source"
WES_NODE_BIN="${NODE_BIN}" bash "${ROOT}/scripts/deploy_node9_pipeline_update.sh"

echo "[2/6] Deploy and restart portal on port 29080"
WES_NODE_BIN="${NODE_BIN}" bash "${ROOT}/scripts/deploy_node9_portal.sh"

echo "[3/6] Restart cloud bridge worker"
"${SSH[@]}" "${SSH_TARGET}" "
    set -e
    export LANG=C LC_ALL=C LC_CTYPE=C
    cd '${PIPELINE_ROOT}'
    bash scripts/cloud_job_worker_service.sh restart
"

echo "[4/6] Install no-root nginx environment when needed"
"${SSH[@]}" "${SSH_TARGET}" "
    set -e
    export LANG=C LC_ALL=C LC_CTYPE=C
    if [ ! -x '${NGINX_ENV}/sbin/nginx' ] && [ ! -x '${NGINX_ENV}/bin/nginx' ]; then
        '${MAMBA}' create -y -p '${NGINX_ENV}' -c conda-forge nginx
    fi
"

echo "[5/6] Publish final tumor/normal BAM symlinks and start port 29180"
"${SSH[@]}" "${SSH_TARGET}" "
    set -e
    export LANG=C LC_ALL=C LC_CTYPE=C
    cd '${PIPELINE_ROOT}'
    bash scripts/publish_project_bams.sh \
        --project-dir '${PROJECT_DIR}' \
        --project-code '${PROJECT_CODE}' \
        --pair-id '${PAIR_ID}' \
        --tumor-id '${TUMOR_ID}' \
        --normal-id '${NORMAL_ID}' \
        --samtools '${SAMTOOLS}'
    bash scripts/node9_bam_browser_service.sh restart
"

echo "[6/6] Verify portal, bridge worker, BAM service, and HTTP Range"
"${SSH[@]}" "${SSH_TARGET}" "
    set -e
    export LANG=C LC_ALL=C LC_CTYPE=C
    curl -fsS 'http://127.0.0.1:29080/api/health/' >/dev/null
    test \"\$(curl -fsS 'http://127.0.0.1:29180/healthz')\" = 'wes-bam-browser-ok'
    status=\$(curl -sS -o /dev/null -w '%{http_code}' \
        -H 'Range: bytes=0-99' \
        'http://127.0.0.1:29180/bam/${PROJECT_CODE}/${PAIR_ID}/tumor/${TUMOR_ID}.bam')
    test \"\$status\" = '206'
    cd '${PORTAL_ROOT}'
    '${PORTAL_ROOT}/scripts/node9_portal_service.sh' status
    cd '${PIPELINE_ROOT}'
    bash scripts/cloud_job_worker_service.sh status
    bash scripts/node9_bam_browser_service.sh status
    echo 'HTTP Range status: 206'
"

echo "Deployment verified."
echo "Portal: http://192.168.3.109:29080"
echo "BAM service: http://192.168.3.109:29180/healthz"
