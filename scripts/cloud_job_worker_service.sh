#!/usr/bin/env bash
set -euo pipefail

PIPELINE_DIR="${WES_PIPELINE_DIR:-/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3}"
RUNTIME_DIR="${WES_BRIDGE_RUNTIME_DIR:-/PUBLIC/gomics/guofenghua/project/wes_bridge/runtime}"
TOKEN_FILE="${WES_BRIDGE_TOKEN_FILE:-/PUBLIC/gomics/guofenghua/project/wes_bridge/cloud.token}"
PORTAL_TOKEN_FILE="${WES_PORTAL_AGENT_TOKEN_FILE:-/PUBLIC/gomics/guofenghua/project/wes_portal/.runtime/agent.token}"
PORTAL_SERVER="${WES_PORTAL_SERVER:-http://127.0.0.1:29080}"
SERVER="${WES_BRIDGE_SERVER:-https://gomics.icu}"
NODE_ID="${WES_BRIDGE_NODE_ID:-node9-wes-executor}"
PID_FILE="${RUNTIME_DIR}/cloud_job_worker.pid"
LOG_FILE="${RUNTIME_DIR}/cloud_job_worker.log"

mkdir -p "$RUNTIME_DIR"

alive() {
    [[ -s "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
}

start() {
    if alive; then
        echo "Cloud job worker already running: pid $(cat "$PID_FILE")"
        return
    fi
    [[ -r "$TOKEN_FILE" ]] || { echo "Token file not readable: $TOKEN_FILE" >&2; exit 1; }
    [[ -r "$PORTAL_TOKEN_FILE" ]] || { echo "Portal token file not readable: $PORTAL_TOKEN_FILE" >&2; exit 1; }
    (
        cd "$PIPELINE_DIR"
        nohup env LC_ALL=C LANG=C python3 scripts/cloud_job_worker.py \
            --server "$SERVER" \
            --token-file "$TOKEN_FILE" \
            --node-id "$NODE_ID" \
            --pipeline-dir "$PIPELINE_DIR" \
            --portal-server "$PORTAL_SERVER" \
            --portal-token-file "$PORTAL_TOKEN_FILE" \
            --poll-seconds 5 \
            >>"$LOG_FILE" 2>&1 < /dev/null &
        echo $! >"$PID_FILE"
    )
    sleep 1
    alive || { echo "Cloud job worker failed to start; inspect $LOG_FILE" >&2; exit 1; }
    status
}

stop() {
    if alive; then
        kill "$(cat "$PID_FILE")"
        for _ in 1 2 3 4 5; do
            alive || break
            sleep 1
        done
    fi
    rm -f "$PID_FILE"
    echo "Cloud job worker stopped."
}

status() {
    if alive; then
        echo "Cloud job worker: running (pid $(cat "$PID_FILE"))"
    else
        echo "Cloud job worker: stopped"
    fi
    echo "Log: $LOG_FILE"
}

case "${1:-status}" in
    start) start ;;
    stop) stop ;;
    restart) stop; start ;;
    status) status ;;
    *) echo "Usage: $0 {start|stop|restart|status}" >&2; exit 2 ;;
esac
