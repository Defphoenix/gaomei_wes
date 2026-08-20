#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
SSH_TARGET="${WES_REMOTE_SSH_TARGET:-guofenghua@192.168.3.109}"
SSH_KEY="${WES_REMOTE_SSH_KEY:-$HOME/.ssh/codex_wes_node9_ed25519}"
REMOTE_ROOT="${WES_PORTAL_ROOT:-/PUBLIC/gomics/guofenghua/project/wes_portal}"
ENV_PREFIX="${WES_PORTAL_ENV:-/PUBLIC/gomics/guofenghua/envs/wes/wes_portal_env}"
MAMBA="${WES_REMOTE_MAMBA:-/PUBLIC/gomics/guofenghua/miniforge3/bin/mamba}"
NODE_BIN="${WES_NODE_BIN:-$(command -v node || true)}"
if [[ -z "$NODE_BIN" ]]; then
    NODE_BIN=$(find "$HOME/.nvm/versions/node" -path "*/bin/node" -type f 2>/dev/null | sort -V | tail -1)
fi
SSH=(env LANG=C LC_ALL=C LC_CTYPE=C ssh -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=10)
SCP=(env LANG=C LC_ALL=C LC_CTYPE=C scp -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=10)

if [[ -z "$NODE_BIN" || ! -x "$NODE_BIN" ]]; then
    echo "Local Node.js not found. Set WES_NODE_BIN." >&2
    exit 1
fi

(
    cd "$ROOT/web/frontend-react"
    "$NODE_BIN" node_modules/typescript/bin/tsc -b
    "$NODE_BIN" node_modules/vite/bin/vite.js build
)

timestamp=$(date +%Y%m%d_%H%M%S)
backup="$REMOTE_ROOT/.codex_backups/portal_${timestamp}"
upload_dir="$REMOTE_ROOT/.codex_uploads"
remote_archive="$upload_dir/portal_${timestamp}.tar.gz"
local_archive=$(mktemp "${TMPDIR:-/tmp}/wes_portal_update.XXXXXX.tar.gz")
trap 'rm -f "$local_archive"' EXIT

staging_dir=$(mktemp -d "${TMPDIR:-/tmp}/wes_portal_stage.XXXXXX")
trap 'rm -f "$local_archive"; rm -rf "$staging_dir"' EXIT
mkdir -p "$staging_dir/web" "$staging_dir/agent" "$staging_dir/scripts" "$staging_dir/delivery_tools"
COPYFILE_DISABLE=1 tar \
    --exclude='db.sqlite3' \
    --exclude='media' \
    --exclude='node_modules' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.DS_Store' \
    -C "$ROOT/web" -cf - . | tar -C "$staging_dir/web" -xf -
cp "$ROOT/agent/wes_agent.py" "$staging_dir/agent/wes_agent.py"
cp "$ROOT/scripts/node9_portal_service.sh" "$staging_dir/scripts/node9_portal_service.sh"
cp \
    "$ROOT/scripts/prepare_web_delivery.sh" \
    "$ROOT/scripts/build_web_delivery.py" \
    "$ROOT/scripts/extract_igv_bams.sh" \
    "$ROOT/scripts/render_gaomei_clinical_report.py" \
    "$ROOT/scripts/render_report_pdf.py" \
    "$ROOT/scripts/build_delivery_manifest.py" \
    "$ROOT/scripts/generate_demo_tn_fastqs.py" \
    "$staging_dir/delivery_tools/"
COPYFILE_DISABLE=1 tar -C "$staging_dir" -czf "$local_archive" .

"${SSH[@]}" "$SSH_TARGET" \
    "set -e
     backup='$backup'
     mkdir -p \"\$backup\" '$upload_dir' '$REMOTE_ROOT/web' '$REMOTE_ROOT/agent' '$REMOTE_ROOT/scripts' '$REMOTE_ROOT/delivery_tools'
     [[ ! -d '$REMOTE_ROOT/web' ]] || cp -a '$REMOTE_ROOT/web' \"\$backup/web\"
     [[ ! -f '$REMOTE_ROOT/agent/wes_agent.py' ]] || cp -a '$REMOTE_ROOT/agent/wes_agent.py' \"\$backup/wes_agent.py\"
     echo \"Portal backup: \$backup\""

"${SCP[@]}" "$local_archive" "$SSH_TARGET:$remote_archive"

"${SSH[@]}" "$SSH_TARGET" "
    set -e
    tar -xzf '$remote_archive' -C '$REMOTE_ROOT'
    rm -f '$remote_archive'
    chmod +x '$REMOTE_ROOT/scripts/node9_portal_service.sh' '$REMOTE_ROOT/agent/wes_agent.py' '$REMOTE_ROOT'/delivery_tools/*
    if [[ ! -x '$ENV_PREFIX/bin/python' ]]; then
        '$MAMBA' create -y -p '$ENV_PREFIX' -c conda-forge \
            python=3.11 'django>=4.2,<5' 'gunicorn>=22,<24' 'requests>=2.31,<3'
    fi
    if ! '$ENV_PREFIX/bin/python' -c 'import weasyprint' >/dev/null 2>&1; then
        '$MAMBA' install -y -p '$ENV_PREFIX' -c conda-forge weasyprint
    fi
    '$ENV_PREFIX/bin/python' -c 'import django, gunicorn, requests, weasyprint; print(django.get_version(), requests.__version__, weasyprint.__version__)'
    WES_PORTAL_ROOT='$REMOTE_ROOT' WES_PORTAL_ENV='$ENV_PREFIX' \
        '$REMOTE_ROOT/scripts/node9_portal_service.sh' restart
    if [[ -x '/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3/scripts/cloud_job_worker_service.sh' ]]; then
        cd '/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3'
        bash scripts/cloud_job_worker_service.sh restart
    fi
"

echo "node9 portal deployed: http://192.168.3.109:29080"
