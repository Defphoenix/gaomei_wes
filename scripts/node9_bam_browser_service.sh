#!/usr/bin/env bash
# Run an internal, no-root nginx instance for BAM/BAI HTTP Range access.

set -euo pipefail

action="${1:-status}"
pipeline_dir="${PIPELINE_DIR:-/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3}"
env_prefix="${BAM_NGINX_ENV_PREFIX:-/PUBLIC/gomics/guofenghua/envs/wes/wes_browser_env}"
bam_root="${WES_BAM_REGISTRY_ROOT:-/PUBLIC/gomics/guofenghua/project/gaomei_wes_project_test/bam_links}"
runtime="${BAM_NGINX_RUNTIME:-/PUBLIC/gomics/guofenghua/project/wes_bam_nginx_runtime}"
port="${BAM_NGINX_PORT:-29180}"
if [ -x "${env_prefix}/sbin/nginx" ]; then
    nginx_bin="${env_prefix}/sbin/nginx"
else
    nginx_bin="${env_prefix}/bin/nginx"
fi
template="${pipeline_dir}/web/deploy/node9-bam-nginx.conf.template"
config="${runtime}/conf/nginx.conf"

render_config() {
    mkdir -p \
        "${runtime}/conf" \
        "${runtime}/logs" \
        "${runtime}/var/log/nginx" \
        "${runtime}/var/tmp/nginx/client" \
        "${runtime}/var/tmp/nginx/proxy" \
        "${runtime}/var/tmp/nginx/fastcgi" \
        "${runtime}/var/tmp/nginx/uwsgi" \
        "${runtime}/var/tmp/nginx/scgi" \
        "${bam_root}"
    [ -x "${nginx_bin}" ] || {
        echo "nginx not installed: ${nginx_bin}" >&2
        echo "Create it with: mamba create -y -p ${env_prefix} -c conda-forge nginx" >&2
        return 1
    }
    [ -f "${template}" ] || {
        echo "nginx template missing: ${template}" >&2
        return 1
    }
    sed \
        -e "s|__PREFIX__|${runtime}|g" \
        -e "s|__BAM_ROOT__|${bam_root}|g" \
        -e "s|__PORT__|${port}|g" \
        "${template}" > "${config}"
}

case "${action}" in
    start)
        render_config
        "${nginx_bin}" -p "${runtime}/" -c "${config}"
        echo "BAM browser started: http://127.0.0.1:${port}/healthz"
        ;;
    stop)
        if [ -f "${runtime}/nginx.pid" ]; then
            "${nginx_bin}" -p "${runtime}/" -c "${config}" -s quit
            echo "BAM browser stopped"
        else
            echo "BAM browser is not running"
        fi
        ;;
    restart)
        if [ -f "${runtime}/nginx.pid" ]; then
            "${nginx_bin}" -p "${runtime}/" -c "${config}" -s quit || true
        fi
        render_config
        "${nginx_bin}" -p "${runtime}/" -c "${config}"
        echo "BAM browser restarted: http://127.0.0.1:${port}/healthz"
        ;;
    status)
        if [ -f "${runtime}/nginx.pid" ] && kill -0 "$(cat "${runtime}/nginx.pid")" 2>/dev/null; then
            echo "running pid=$(cat "${runtime}/nginx.pid") port=${port} root=${bam_root}"
        else
            echo "stopped port=${port} root=${bam_root}"
            exit 1
        fi
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|status}" >&2
        exit 1
        ;;
esac
