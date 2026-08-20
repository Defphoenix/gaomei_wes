#!/usr/bin/env bash
set -euo pipefail

ROOT="${WES_PORTAL_ROOT:-/PUBLIC/gomics/guofenghua/project/wes_portal}"
ENV_PREFIX="${WES_PORTAL_ENV:-/PUBLIC/gomics/guofenghua/envs/wes/wes_portal_env}"
PORT="${WES_PORTAL_PORT:-29080}"
RUNTIME="$ROOT/.runtime"
MEDIA_ROOT="$ROOT/data/media"
PROJECT_ROOT="${WES_PROJECT_ROOT:-/PUBLIC/gomics/guofenghua/project/gaomei_wes_project_test}"
OUTPUT_ROOT="${PROJECT_ROOT}/projects"
BAM_REGISTRY_ROOT="${PROJECT_ROOT}/bam_links"
PIPELINE_DIR="${WES_PIPELINE_DIR:-/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3}"
REPORT_PYTHON="${WES_REPORT_PYTHON:-/PUBLIC/gomics/guofenghua/envs/wes/big_wes_pipeline_env/bin/python}"
SAMTOOLS_BIN="${WES_SAMTOOLS_BIN:-/PUBLIC/gomics/guofenghua/envs/wes/big_wes_pipeline_env/bin/samtools}"
REFERENCE_DIR="/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data"
TESTDATA_ROOT="${PROJECT_ROOT}/test_fixtures"
BACKEND_PID="$RUNTIME/backend.pid"
AGENT_PID="$RUNTIME/agent.pid"
BACKEND_LOG="$RUNTIME/backend.log"
AGENT_LOG="$RUNTIME/agent.log"
AGENT_CONFIG="$RUNTIME/agent.json"
AGENT_TOKEN="$RUNTIME/agent.token"
BOOTSTRAP_FILE="$RUNTIME/bootstrap.token"
SECRET_FILE="$RUNTIME/django.secret"

select_portal_locale() {
    local requested="${WES_PORTAL_LOCALE:-en_US.utf8}"
    local selected="C"
    local candidate

    # Reset the inherited locale before querying the host. Some SSH clients
    # forward C.UTF-8 even when that locale is not installed on the server.
    export LANG=C
    export LC_ALL=C
    export LC_CTYPE=C

    for candidate in "$requested" en_US.utf8 C.UTF-8 C.utf8 C; do
        if /usr/bin/locale -a 2>/dev/null | grep -Fxiq "$candidate"; then
            selected=$candidate
            break
        fi
    done
    export LANG="$selected"
    export LC_ALL="$selected"
    export LC_CTYPE="$selected"
}

select_portal_locale

mkdir -p "$RUNTIME" "$MEDIA_ROOT" "$OUTPUT_ROOT" "$BAM_REGISTRY_ROOT" \
    "$PROJECT_ROOT/delivery" "$PROJECT_ROOT/runtime" "$PROJECT_ROOT/audit" "$TESTDATA_ROOT"

alive() {
    local pid_file=$1
    [[ -s "$pid_file" ]] && kill -0 "$(cat "$pid_file")" 2>/dev/null
}

ensure_secret() {
    if [[ ! -s "$BOOTSTRAP_FILE" ]]; then
        "$ENV_PREFIX/bin/python" -c "import secrets; print(secrets.token_urlsafe(40))" >"$BOOTSTRAP_FILE"
        chmod 600 "$BOOTSTRAP_FILE"
    fi
    if [[ ! -s "$SECRET_FILE" ]]; then
        "$ENV_PREFIX/bin/python" -c "import secrets; print(secrets.token_urlsafe(64))" >"$SECRET_FILE"
        chmod 600 "$SECRET_FILE"
    fi
}

write_agent_config() {
    cat >"$AGENT_CONFIG" <<EOF
{
  "server_url": "http://127.0.0.1:${PORT}/api",
  "node_name": "node9-wes-executor",
  "claim_unassigned": false,
  "accepted_workflows": ["fastq_smoke", "tumor_normal"],
  "execution_scope": "node9_integrated_portal",
  "agent_token_file": "${AGENT_TOKEN}",
  "poll_interval_seconds": 2,
  "pipeline_dir": "${PIPELINE_DIR}",
  "delivery_tools_dir": "${ROOT}/delivery_tools",
  "report_python": "${REPORT_PYTHON}",
  "samtools": "${SAMTOOLS_BIN}",
  "output_root": "${OUTPUT_ROOT}",
  "bam_registry_root": "${BAM_REGISTRY_ROOT}",
  "cloud_bridge_server": "${WES_CLOUD_BRIDGE_SERVER:-https://gomics.icu}",
  "cloud_bridge_token_file": "${WES_CLOUD_BRIDGE_TOKEN_FILE:-/PUBLIC/gomics/guofenghua/project/wes_bridge/cloud.token}",
  "cloud_bridge_node_id": "node9-wes-executor",
  "allowed_data_roots": ["/PUBLIC/gomics/guofenghua"],
  "reference_profiles": {
    "grch38_wes": {
      "reference_dir": "${REFERENCE_DIR}",
      "reference_genome": "${REFERENCE_DIR}/hg38/Homo_sapiens_assembly38.fasta",
      "interval_bed": "/PUBLIC/gomics/guofenghua/hg38_WETarget.bed",
      "conda_base": "/PUBLIC/gomics/guofenghua/miniforge3",
      "env_root": "/PUBLIC/gomics/guofenghua/envs/wes"
    },
    "grch38_demo_targets": {
      "reference_dir": "${REFERENCE_DIR}",
      "reference_genome": "${REFERENCE_DIR}/hg38/Homo_sapiens_assembly38.fasta",
      "interval_bed": "${TESTDATA_ROOT}/tiny_tn/demo_targets.tp53_brca1_her2.bed",
      "conda_base": "/PUBLIC/gomics/guofenghua/miniforge3",
      "env_root": "/PUBLIC/gomics/guofenghua/envs/wes"
    }
  }
}
EOF
}

django_env() {
    env \
        WES_WEB_DEBUG=true \
        WES_WEB_SECRET_KEY="$(cat "$SECRET_FILE")" \
        WES_WEB_ALLOWED_HOSTS="127.0.0.1,localhost,192.168.3.109,node9" \
        WES_WEB_CSRF_TRUSTED_ORIGINS="http://192.168.3.109:${PORT},http://127.0.0.1:${PORT}" \
        WES_AGENT_BOOTSTRAP_TOKEN="$(cat "$BOOTSTRAP_FILE")" \
        WES_MEDIA_ROOT="$MEDIA_ROOT" \
        WES_PROJECT_ROOT="$PROJECT_ROOT" \
        WES_ALLOWED_DATA_ROOTS="/PUBLIC/gomics/guofenghua" \
        WES_ENFORCE_PROJECT_FILESYSTEM=true \
        WES_PORTAL_DIST_DIR="$ROOT/web/frontend-react/dist" \
        "$@"
}

init() {
    ensure_secret
    write_agent_config
    django_env "$ENV_PREFIX/bin/python" "$ROOT/web/manage.py" migrate
    django_env "$ENV_PREFIX/bin/python" "$ROOT/web/manage.py" collectstatic --noinput
    if [[ ! -f "$RUNTIME/initialized" ]]; then
        django_env "$ENV_PREFIX/bin/python" "$ROOT/web/manage.py" bootstrap_portal
        date >"$RUNTIME/initialized"
    fi
}

start() {
    init
    if ! alive "$BACKEND_PID"; then
        (
            cd "$ROOT/web"
            nohup env \
                WES_WEB_DEBUG=true \
                WES_WEB_SECRET_KEY="$(cat "$SECRET_FILE")" \
                WES_WEB_ALLOWED_HOSTS="127.0.0.1,localhost,192.168.3.109,node9" \
                WES_WEB_CSRF_TRUSTED_ORIGINS="http://192.168.3.109:${PORT},http://127.0.0.1:${PORT}" \
                WES_AGENT_BOOTSTRAP_TOKEN="$(cat "$BOOTSTRAP_FILE")" \
                WES_MEDIA_ROOT="$MEDIA_ROOT" \
                WES_PROJECT_ROOT="$PROJECT_ROOT" \
                WES_ALLOWED_DATA_ROOTS="/PUBLIC/gomics/guofenghua" \
                WES_ENFORCE_PROJECT_FILESYSTEM=true \
                WES_PORTAL_DIST_DIR="$ROOT/web/frontend-react/dist" \
                "$ENV_PREFIX/bin/gunicorn" wes_portal.wsgi:application \
                --bind "0.0.0.0:${PORT}" --workers 2 --threads 4 --timeout 120 \
                >"$BACKEND_LOG" 2>&1 < /dev/null &
            echo $! >"$BACKEND_PID"
        )
    fi
    for _ in $(seq 1 30); do
        if curl -fsS "http://127.0.0.1:${PORT}/api/health/" >/dev/null 2>&1; then
            break
        fi
        sleep 1
    done
    if ! curl -fsS "http://127.0.0.1:${PORT}/api/health/" >/dev/null 2>&1; then
        echo "Portal backend failed to start. See $BACKEND_LOG" >&2
        exit 1
    fi
    if ! alive "$AGENT_PID"; then
        if [[ ! -s "$AGENT_TOKEN" ]]; then
            "$ENV_PREFIX/bin/python" "$ROOT/agent/wes_agent.py" \
                --config "$AGENT_CONFIG" \
                --register --bootstrap-token "$(cat "$BOOTSTRAP_FILE")" \
                >>"$AGENT_LOG" 2>&1
        fi
        (
            cd "$ROOT"
            nohup "$ENV_PREFIX/bin/python" agent/wes_agent.py --config "$AGENT_CONFIG" \
                >>"$AGENT_LOG" 2>&1 < /dev/null &
            echo $! >"$AGENT_PID"
        )
    fi
    sleep 2
    status
}

stop_one() {
    local pid_file=$1
    if alive "$pid_file"; then
        kill "$(cat "$pid_file")"
    fi
    rm -f "$pid_file"
}

stop() {
    stop_one "$AGENT_PID"
    stop_one "$BACKEND_PID"
    echo "node9 WES portal stopped."
}

status() {
    if alive "$BACKEND_PID"; then
        echo "Portal  : http://192.168.3.109:${PORT} (pid $(cat "$BACKEND_PID"))"
    else
        echo "Portal  : stopped"
    fi
    if alive "$AGENT_PID"; then
        echo "Executor: running (pid $(cat "$AGENT_PID"))"
    else
        echo "Executor: stopped"
    fi
    echo "Runtime : $RUNTIME"
    echo "Media   : $MEDIA_ROOT"
    echo "Results : $OUTPUT_ROOT"
    echo "Projects: $PROJECT_ROOT"
    echo "Locale  : $LC_ALL"
}

case "${1:-start}" in
    init) init ;;
    start) start ;;
    stop) stop ;;
    restart) stop; start ;;
    status) status ;;
    *) echo "Usage: $0 {init|start|stop|restart|status}" >&2; exit 2 ;;
esac
