#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
RUNTIME="$ROOT/.runtime/server_agent_bridge"
SSH_TARGET="${WES_REMOTE_SSH_TARGET:-guofenghua@192.168.3.109}"
SSH_KEY="${WES_REMOTE_SSH_KEY:-$HOME/.ssh/codex_wes_node9_ed25519}"
LOCAL_BACKEND_PORT="${WES_PORTAL_BACKEND_PORT:-28081}"
REMOTE_TUNNEL_PORT="${WES_REMOTE_TUNNEL_PORT:-38081}"
REMOTE_AGENT_DIR="${WES_REMOTE_AGENT_DIR:-/PUBLIC/gomics/guofenghua/project/wes_web_agent}"
REMOTE_OUTPUT_ROOT="${WES_REMOTE_OUTPUT_ROOT:-/PUBLIC/gomics/guofenghua/project/wes_web_jobs}"
REMOTE_PYTHON="${WES_REMOTE_PYTHON:-/PUBLIC/gomics/guofenghua/envs/wes/big_wes_pipeline_env/bin/python}"
REMOTE_PIPELINE_DIR="${WES_REMOTE_PIPELINE_DIR:-/PUBLIC/gomics/guofenghua/project/wes_pipeline}"
BOOTSTRAP_TOKEN="${WES_AGENT_BOOTSTRAP_TOKEN:-local-fastq-smoke-bootstrap}"
CONTROL_SOCKET="${TMPDIR:-/tmp}/gaomei-wes-node9-${UID}.sock"
LOCAL_CONFIG="$RUNTIME/node9.agent.json"

mkdir -p "$RUNTIME"

SSH=(env LANG=C LC_ALL=C LC_CTYPE=C ssh -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=10)
SCP=(env LANG=C LC_ALL=C LC_CTYPE=C scp -i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=10)

check_local_portal() {
    if ! curl -fsS "http://127.0.0.1:${LOCAL_BACKEND_PORT}/api/health/" >/dev/null; then
        echo "Local WES backend is not available on port ${LOCAL_BACKEND_PORT}." >&2
        echo "Start it first: bash scripts/local_portal.sh start" >&2
        exit 1
    fi
}

tunnel_alive() {
    [[ -S "$CONTROL_SOCKET" ]] &&
        "${SSH[@]}" -S "$CONTROL_SOCKET" -O check "$SSH_TARGET" >/dev/null 2>&1
}

deploy() {
    "${SSH[@]}" "$SSH_TARGET" \
        "mkdir -p '$REMOTE_AGENT_DIR' '$REMOTE_OUTPUT_ROOT'"
    "${SCP[@]}" "$ROOT/agent/wes_agent.py" \
        "$SSH_TARGET:$REMOTE_AGENT_DIR/wes_agent.py"
    cat >"$LOCAL_CONFIG" <<EOF
{
  "server_url": "http://127.0.0.1:${REMOTE_TUNNEL_PORT}/api",
  "node_name": "node9-wes-agent",
  "claim_unassigned": false,
  "accepted_workflows": ["fastq_smoke", "tumor_normal"],
  "execution_scope": "node9_linux_server",
  "agent_token_file": "${REMOTE_AGENT_DIR}/agent.token",
  "poll_interval_seconds": 2,
  "pipeline_dir": "${REMOTE_PIPELINE_DIR}",
  "output_root": "${REMOTE_OUTPUT_ROOT}",
  "allowed_data_roots": ["/PUBLIC/gomics/guofenghua"],
  "reference_profiles": {
    "grch38_wes": {
      "reference_dir": "/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data",
      "reference_genome": "/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data/hg38/Homo_sapiens_assembly38.fasta",
      "interval_bed": "/PUBLIC/gomics/guofenghua/hg38_WETarget.bed",
      "conda_base": "/PUBLIC/gomics/guofenghua/miniforge3",
      "env_root": "/PUBLIC/gomics/guofenghua/envs/wes"
    }
  }
}
EOF
    "${SCP[@]}" "$LOCAL_CONFIG" "$SSH_TARGET:$REMOTE_AGENT_DIR/agent.json"
    echo "Server Agent files deployed to: $REMOTE_AGENT_DIR"
}

start_tunnel() {
    if tunnel_alive; then
        return
    fi
    rm -f "$CONTROL_SOCKET"
    "${SSH[@]}" -M -S "$CONTROL_SOCKET" -fnNT \
        -o ExitOnForwardFailure=yes \
        -o ServerAliveInterval=30 \
        -o ServerAliveCountMax=3 \
        -R "127.0.0.1:${REMOTE_TUNNEL_PORT}:127.0.0.1:${LOCAL_BACKEND_PORT}" \
        "$SSH_TARGET"
}

start_agent() {
    "${SSH[@]}" "$SSH_TARGET" "
        set -e
        '$REMOTE_PYTHON' '$REMOTE_AGENT_DIR/wes_agent.py' \
            --config '$REMOTE_AGENT_DIR/agent.json' \
            --register --bootstrap-token '$BOOTSTRAP_TOKEN'
        if [[ -s '$REMOTE_AGENT_DIR/agent.pid' ]] &&
           kill -0 \$(cat '$REMOTE_AGENT_DIR/agent.pid') 2>/dev/null; then
            kill \$(cat '$REMOTE_AGENT_DIR/agent.pid')
            sleep 1
        fi
        cd '$REMOTE_AGENT_DIR'
        nohup '$REMOTE_PYTHON' wes_agent.py --config agent.json \
            >> agent.log 2>&1 < /dev/null &
        echo \$! > agent.pid
    "
}

start() {
    check_local_portal
    deploy
    start_tunnel
    start_agent
    sleep 2
    status
}

stop() {
    "${SSH[@]}" "$SSH_TARGET" "
        if [[ -s '$REMOTE_AGENT_DIR/agent.pid' ]] &&
           kill -0 \$(cat '$REMOTE_AGENT_DIR/agent.pid') 2>/dev/null; then
            kill \$(cat '$REMOTE_AGENT_DIR/agent.pid')
        fi
        rm -f '$REMOTE_AGENT_DIR/agent.pid'
    " || true
    if tunnel_alive; then
        "${SSH[@]}" -S "$CONTROL_SOCKET" -O exit "$SSH_TARGET" >/dev/null
    fi
    rm -f "$CONTROL_SOCKET"
    echo "node9 WES Agent bridge stopped."
}

status() {
    if tunnel_alive; then
        echo "SSH bridge : running (node9:${REMOTE_TUNNEL_PORT} -> Mac:${LOCAL_BACKEND_PORT})"
    else
        echo "SSH bridge : stopped"
    fi
    "${SSH[@]}" "$SSH_TARGET" "
        if [[ -s '$REMOTE_AGENT_DIR/agent.pid' ]] &&
           kill -0 \$(cat '$REMOTE_AGENT_DIR/agent.pid') 2>/dev/null; then
            echo 'Server Agent: running (pid' \$(cat '$REMOTE_AGENT_DIR/agent.pid')')'
        else
            echo 'Server Agent: stopped'
        fi
        echo 'Output root : $REMOTE_OUTPUT_ROOT'
        tail -5 '$REMOTE_AGENT_DIR/agent.log' 2>/dev/null || true
    "
}

case "${1:-start}" in
    deploy) deploy ;;
    start) start ;;
    stop) stop ;;
    restart) stop; start ;;
    status) status ;;
    *) echo "Usage: $0 {deploy|start|stop|restart|status}" >&2; exit 2 ;;
esac
