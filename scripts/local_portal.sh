#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
RUNTIME="$ROOT/.runtime/local_portal"
BACKEND_PID="$RUNTIME/backend.pid"
FRONTEND_PID="$RUNTIME/frontend.pid"
AGENT_PID="$RUNTIME/agent.pid"
BACKEND_LOG="$RUNTIME/backend.log"
FRONTEND_LOG="$RUNTIME/frontend.log"
AGENT_LOG="$RUNTIME/agent.log"
AGENT_CONFIG="$RUNTIME/agent.json"
AGENT_TOKEN="$RUNTIME/agent.token"
AGENT_OUTPUT="$ROOT/.runtime/fastq_jobs"
AGENT_PYTHONPATH="$ROOT/.runtime/python_packages"
AGENT_BOOTSTRAP_TOKEN="${WES_AGENT_BOOTSTRAP_TOKEN:-local-fastq-smoke-bootstrap}"
BACKEND_HOST="${WES_PORTAL_BACKEND_HOST:-127.0.0.1}"
BACKEND_PORT="${WES_PORTAL_BACKEND_PORT:-28081}"
FRONTEND_HOST="${WES_PORTAL_FRONTEND_HOST:-127.0.0.1}"
FRONTEND_PORT="${WES_PORTAL_FRONTEND_PORT:-28080}"
PUBLIC_SITE_URL="${WES_PUBLIC_SITE_URL:-http://127.0.0.1:18080/}"
NODE_BIN="${WES_NODE_BIN:-$(command -v node || true)}"
if [[ -z "$NODE_BIN" ]]; then
    NODE_BIN=$(find "$HOME/.nvm/versions/node" -path "*/bin/node" -type f 2>/dev/null | sort -V | tail -1)
fi

mkdir -p "$RUNTIME" "$AGENT_OUTPUT"

alive() {
    local pid_file=$1
    [[ -s "$pid_file" ]] && kill -0 "$(cat "$pid_file")" 2>/dev/null
}

backend_healthy() {
    curl -fsS "http://${BACKEND_HOST}:${BACKEND_PORT}/api/health/" >/dev/null 2>&1
}

frontend_healthy() {
    curl -fsS "http://${FRONTEND_HOST}:${FRONTEND_PORT}/login" >/dev/null 2>&1
}

start() {
    python3 "$ROOT/web/manage.py" migrate
    # Initialize local roles/accounts only. Never repopulate fake patient projects
    # during an ordinary portal restart.
    python3 "$ROOT/web/manage.py" bootstrap_portal
    if [[ -z "$NODE_BIN" || ! -x "$NODE_BIN" ]]; then
        echo "Node.js executable not found. Set WES_NODE_BIN to its absolute path." >&2
        exit 1
    fi
    if ! alive "$BACKEND_PID" && ! backend_healthy; then
        (
            cd "$ROOT/web"
            nohup env WES_WEB_CSRF_TRUSTED_ORIGINS="http://${FRONTEND_HOST}:${FRONTEND_PORT}" \
                WES_AGENT_BOOTSTRAP_TOKEN="$AGENT_BOOTSTRAP_TOKEN" \
                python3 manage.py runserver "${BACKEND_HOST}:${BACKEND_PORT}" --noreload \
                >"$BACKEND_LOG" 2>&1 &
            echo $! >"$BACKEND_PID"
        )
    fi
    if ! alive "$FRONTEND_PID" && ! frontend_healthy; then
        (
            cd "$ROOT/web/frontend-react"
            nohup env VITE_API_PROXY="http://${BACKEND_HOST}:${BACKEND_PORT}" \
                VITE_PUBLIC_SITE_URL="$PUBLIC_SITE_URL" \
                "$NODE_BIN" node_modules/vite/bin/vite.js \
                --host "$FRONTEND_HOST" --port "$FRONTEND_PORT" --strictPort \
                >"$FRONTEND_LOG" 2>&1 &
            echo $! >"$FRONTEND_PID"
        )
    fi
    if ! alive "$AGENT_PID"; then
        if ! PYTHONPATH="$AGENT_PYTHONPATH" python3 -c "import requests" >/dev/null 2>&1; then
            echo "Agent dependency missing: requests" >&2
            echo "Run: python3 -m pip install --target '$AGENT_PYTHONPATH' 'requests>=2.31,<3'" >&2
            exit 1
        fi
        cat >"$AGENT_CONFIG" <<EOF
{
  "server_url": "http://${BACKEND_HOST}:${BACKEND_PORT}/api",
  "node_name": "local-fastq-smoke-agent",
  "claim_unassigned": false,
  "accepted_workflows": ["fastq_smoke"],
  "execution_scope": "local_mac",
  "agent_token_file": "${AGENT_TOKEN}",
  "poll_interval_seconds": 2,
  "pipeline_dir": "${ROOT}",
  "output_root": "${AGENT_OUTPUT}",
  "allowed_data_roots": ["${ROOT}"],
  "reference_profiles": {}
}
EOF
        for _ in {1..30}; do
            if curl -fsS "http://${BACKEND_HOST}:${BACKEND_PORT}/api/health/" >/dev/null 2>&1; then
                break
            fi
            sleep 1
        done
        PYTHONPATH="$AGENT_PYTHONPATH" python3 "$ROOT/agent/wes_agent.py" --config "$AGENT_CONFIG" \
            --register --bootstrap-token "$AGENT_BOOTSTRAP_TOKEN" >>"$AGENT_LOG" 2>&1
        (
            cd "$ROOT"
            nohup env PYTHONPATH="$AGENT_PYTHONPATH" python3 agent/wes_agent.py --config "$AGENT_CONFIG" \
                >>"$AGENT_LOG" 2>&1 &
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
    stop_one "$FRONTEND_PID"
    stop_one "$AGENT_PID"
    stop_one "$BACKEND_PID"
    echo "Local WES portal stopped."
}

status() {
    if alive "$BACKEND_PID"; then
        echo "Backend : http://${BACKEND_HOST}:${BACKEND_PORT} (pid $(cat "$BACKEND_PID"))"
    elif backend_healthy; then
        echo "Backend : http://${BACKEND_HOST}:${BACKEND_PORT} (reachable; external/stale PID file)"
    else
        echo "Backend : stopped"
    fi
    if alive "$FRONTEND_PID"; then
        echo "Frontend: http://${FRONTEND_HOST}:${FRONTEND_PORT} (pid $(cat "$FRONTEND_PID"))"
    elif frontend_healthy; then
        echo "Frontend: http://${FRONTEND_HOST}:${FRONTEND_PORT} (reachable; external/stale PID file)"
    else
        echo "Frontend: stopped"
    fi
    if alive "$AGENT_PID"; then
        echo "Agent   : running (pid $(cat "$AGENT_PID"))"
    else
        echo "Agent   : stopped"
    fi
    echo "Logs    : $RUNTIME"
}

case "${1:-start}" in
    start) start ;;
    stop) stop ;;
    restart) stop; start ;;
    status) status ;;
    *) echo "Usage: $0 {start|stop|restart|status}" >&2; exit 2 ;;
esac
