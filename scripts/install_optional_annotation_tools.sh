#!/usr/bin/env bash
# Install locally licensed ANNOVAR and NetMHCpan archives without root access.

set -euo pipefail

ANNOVAR_ARCHIVE="${ANNOVAR_ARCHIVE:-/PUBLIC/gomics/guofenghua/downloads/software/annovar.latest.tar.gz}"
NETMHCPAN_ARCHIVE="${NETMHCPAN_ARCHIVE:-/PUBLIC/gomics/guofenghua/downloads/software/netMHCpan-4.2estatic.Linux.tar.gz}"
INSTALL_ROOT="${INSTALL_ROOT:-/PUBLIC/gomics/guofenghua/software/WES_pipline_software}"
ANNOVAR_VERSION="${ANNOVAR_VERSION:-2025-03-03}"
NETMHCPAN_VERSION="${NETMHCPAN_VERSION:-4.2e}"
ANNOVAR_DEST="${INSTALL_ROOT}/annovar-${ANNOVAR_VERSION}"
NETMHCPAN_DEST="${INSTALL_ROOT}/netMHCpan-${NETMHCPAN_VERSION}"
STAGE="${INSTALL_ROOT}/.optional-tools-install.$$"

usage() {
    cat <<'EOF'
Usage: bash install_optional_annotation_tools.sh [options]

Options:
  --annovar-archive FILE
  --netmhcpan-archive FILE
  --install-root DIR
  --annovar-version VERSION
  --netmhcpan-version VERSION

The archives are licensed resources. This script installs them in a user-owned
server directory and never copies them into the pipeline repository.
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --annovar-archive) ANNOVAR_ARCHIVE="$2"; shift 2 ;;
        --netmhcpan-archive) NETMHCPAN_ARCHIVE="$2"; shift 2 ;;
        --install-root) INSTALL_ROOT="$2"; shift 2 ;;
        --annovar-version) ANNOVAR_VERSION="$2"; shift 2 ;;
        --netmhcpan-version) NETMHCPAN_VERSION="$2"; shift 2 ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

ANNOVAR_DEST="${INSTALL_ROOT}/annovar-${ANNOVAR_VERSION}"
NETMHCPAN_DEST="${INSTALL_ROOT}/netMHCpan-${NETMHCPAN_VERSION}"
STAGE="${INSTALL_ROOT}/.optional-tools-install.$$"

cleanup() {
    rm -rf "${STAGE}"
}
trap cleanup EXIT

require_file() {
    if [ ! -s "$1" ]; then
        echo "Required archive is missing or empty: $1" >&2
        exit 1
    fi
}

install_annovar() {
    require_file "${ANNOVAR_ARCHIVE}"
    if [ -x "${ANNOVAR_DEST}/table_annovar.pl" ] && \
       [ -x "${ANNOVAR_DEST}/annotate_variation.pl" ]; then
        echo "[SKIP] ANNOVAR already installed: ${ANNOVAR_DEST}"
    else
        mkdir -p "${STAGE}/annovar"
        tar -xzf "${ANNOVAR_ARCHIVE}" -C "${STAGE}/annovar"
        if [ ! -f "${STAGE}/annovar/annovar/table_annovar.pl" ]; then
            echo "ANNOVAR archive does not contain annovar/table_annovar.pl" >&2
            exit 1
        fi
        mv "${STAGE}/annovar/annovar" "${ANNOVAR_DEST}"
        chmod u+x \
            "${ANNOVAR_DEST}/annotate_variation.pl" \
            "${ANNOVAR_DEST}/convert2annovar.pl" \
            "${ANNOVAR_DEST}/table_annovar.pl"
        echo "[INSTALL] ANNOVAR -> ${ANNOVAR_DEST}"
    fi
    ln -sfn "${ANNOVAR_DEST}" "${INSTALL_ROOT}/annovar-current"
}

install_netmhcpan() {
    require_file "${NETMHCPAN_ARCHIVE}"
    if [ -x "${NETMHCPAN_DEST}/Linux_x86_64/bin/netMHCpan-4.2" ]; then
        echo "[SKIP] NetMHCpan already installed: ${NETMHCPAN_DEST}"
    else
        mkdir -p "${STAGE}/netmhcpan"
        tar -xzf "${NETMHCPAN_ARCHIVE}" -C "${STAGE}/netmhcpan"
        if [ ! -f "${STAGE}/netmhcpan/netMHCpan-4.2/netMHCpan" ]; then
            echo "NetMHCpan archive does not contain netMHCpan-4.2/netMHCpan" >&2
            exit 1
        fi
        mv "${STAGE}/netmhcpan/netMHCpan-4.2" "${NETMHCPAN_DEST}"
        sed -i "s|^setenv[[:space:]]\\+NMHOME[[:space:]].*|setenv NMHOME ${NETMHCPAN_DEST}|" \
            "${NETMHCPAN_DEST}/netMHCpan"
        chmod u+x \
            "${NETMHCPAN_DEST}/netMHCpan" \
            "${NETMHCPAN_DEST}/Linux_x86_64/bin/netMHCpan-4.2"
        echo "[INSTALL] NetMHCpan -> ${NETMHCPAN_DEST}"
    fi
    ln -sfn "${NETMHCPAN_DEST}" "${INSTALL_ROOT}/netMHCpan-current"
}

mkdir -p "${INSTALL_ROOT}" "${STAGE}"
install_annovar
install_netmhcpan

echo ""
echo "ANNOVAR_HOME=${INSTALL_ROOT}/annovar-current"
echo "ANNOVAR_DB_DIR=${INSTALL_ROOT}/annovar-current/humandb"
echo "NETMHCPAN_HOME=${INSTALL_ROOT}/netMHCpan-current"
echo "TOOL_NETMHCPAN=${INSTALL_ROOT}/netMHCpan-current/netMHCpan"
