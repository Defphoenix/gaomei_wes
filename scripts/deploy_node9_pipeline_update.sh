#!/usr/bin/env bash
# Safely update reviewed WES source files on node9 without deleting server data.

set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
SSH_TARGET="${WES_REMOTE_SSH_TARGET:-guofenghua@192.168.3.109}"
SSH_KEY="${WES_REMOTE_SSH_KEY:-$HOME/.ssh/codex_wes_node9_ed25519}"
REMOTE_ROOT="${WES_REMOTE_PIPELINE_ROOT:-/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3}"
NODE_BIN="${WES_NODE_BIN:-$(command -v node || true)}"
if [[ -z "${NODE_BIN}" ]]; then
    NODE_BIN=$(find "$HOME/.nvm/versions/node" -path "*/bin/node" -type f 2>/dev/null | sort -V | tail -1)
fi
SSH=(env LANG=C LC_ALL=C LC_CTYPE=C ssh -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=10)
SCP=(env LANG=C LC_ALL=C LC_CTYPE=C scp -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=10)

[[ -n "${NODE_BIN}" && -x "${NODE_BIN}" ]] || {
    echo "Local Node.js not found. Set WES_NODE_BIN." >&2
    exit 1
}

(
    cd "$ROOT/web/frontend-react"
    "$NODE_BIN" node_modules/typescript/bin/tsc -b
    "$NODE_BIN" node_modules/vite/bin/vite.js build
)
bash "$ROOT/scripts/run_code_tests.sh"

timestamp=$(date +%Y%m%d_%H%M%S)
backup="$REMOTE_ROOT/.codex_backups/source_${timestamp}"
upload_dir="$REMOTE_ROOT/.codex_uploads"
remote_archive="$upload_dir/pipeline_${timestamp}.tar.gz"
local_archive=$(mktemp "${TMPDIR:-/tmp}/wes_pipeline_update.XXXXXX.tar.gz")
trap 'rm -f "$local_archive"' EXIT

(
    cd "$ROOT"
    COPYFILE_DISABLE=1 tar \
        --exclude='db.sqlite3' \
        --exclude='media' \
        --exclude='node_modules' \
        --exclude='__pycache__' \
        --exclude='*.pyc' \
        --exclude='.DS_Store' \
        -czf "$local_archive" \
        README.md config.sh run_pipeline.sh wes_env_version01.yml scripts \
        resources/germline tests testdata/germline agent web \
        docs/current_report_capabilities_zh.md \
        docs/internal_bam_browser_zh.md
)

"${SSH[@]}" "$SSH_TARGET" "
    set -e
    export LANG=C LC_ALL=C LC_CTYPE=C
    mkdir -p '$backup' '$upload_dir'
    for item in \
        README.md config.sh run_pipeline.sh wes_env_version01.yml \
        scripts \
        resources/germline tests testdata/germline agent web \
        docs/current_report_capabilities_zh.md docs/internal_bam_browser_zh.md; do
        if [[ -e '$REMOTE_ROOT/'\"\$item\" ]]; then
            mkdir -p '$backup/'\"\$(dirname \"\$item\")\"
            cp -a '$REMOTE_ROOT/'\"\$item\" '$backup/'\"\$item\"
        fi
    done
    echo 'Pipeline backup: $backup'
"

"${SCP[@]}" "$local_archive" "$SSH_TARGET:$remote_archive"

"${SSH[@]}" "$SSH_TARGET" "
    set -e
    export LANG=C LC_ALL=C LC_CTYPE=C
    tar -xzf '$remote_archive' -C '$REMOTE_ROOT'
    rm -f '$remote_archive'
    cd '$REMOTE_ROOT'
    chmod +x \
        scripts/07h_educational_traits.sh \
        scripts/educational_traits_from_vcf.py \
        scripts/build_educational_pgs_panel.py \
        scripts/publish_project_bams.sh \
        scripts/node9_bam_browser_service.sh \
        scripts/node9_portal_service.sh \
        agent/wes_agent.py
    bash -n run_pipeline.sh config.sh scripts/*.sh
    bash scripts/run_code_tests.sh
"

echo "node9 pipeline source updated without deleting remote-only files."
echo "Backup: $backup"
