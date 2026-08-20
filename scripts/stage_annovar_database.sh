#!/bin/bash
# Download one ANNOVAR database into an isolated staging directory.
# The production humandb directory is never used as the download target.

set -euo pipefail

usage() {
    cat >&2 <<'EOF'
Usage:
  bash scripts/stage_annovar_database.sh \
    --protocol dbnsfp47c \
    --staging-root humandb_staging/dbnsfp47c \
    --annovar-home /path/to/annovar-current \
    --annovar-version 2025-03-03
EOF
}

PROTOCOL=""
STAGING_ROOT=""
ANNOVAR_HOME=""
BUILDVER="hg38"
ANNOVAR_VERSION="not_recorded"
LICENSE_INFO="ANNOVAR terms; verify current license before redistribution"

while [ "$#" -gt 0 ]; do
    case "$1" in
        --protocol) PROTOCOL="$2"; shift 2 ;;
        --staging-root) STAGING_ROOT="$2"; shift 2 ;;
        --annovar-home) ANNOVAR_HOME="$2"; shift 2 ;;
        --buildver) BUILDVER="$2"; shift 2 ;;
        --annovar-version) ANNOVAR_VERSION="$2"; shift 2 ;;
        --license) LICENSE_INFO="$2"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
    esac
done

[ -n "${PROTOCOL}" ] && [ -n "${STAGING_ROOT}" ] && [ -n "${ANNOVAR_HOME}" ] || {
    usage
    exit 2
}

ANNOTATE="${ANNOVAR_HOME}/annotate_variation.pl"
[ -f "${ANNOTATE}" ] || { echo "annotate_variation.pl not found: ${ANNOTATE}" >&2; exit 1; }

mkdir -p "${STAGING_ROOT}"
STAGING_ROOT="$(cd "${STAGING_ROOT}" && pwd)"
FINAL_DIR="${STAGING_ROOT}"
TEMP_DIR="$(mktemp -d "${STAGING_ROOT}/.download.${BUILDVER}_${PROTOCOL}.XXXXXX")"
LOG_DIR="${STAGING_ROOT}/logs"
mkdir -p "${LOG_DIR}"
START_TIME="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
STAMP="$(date -u '+%Y%m%dT%H%M%SZ')"
STDOUT_LOG="${LOG_DIR}/${BUILDVER}_${PROTOCOL}.${STAMP}.stdout.log"
STDERR_LOG="${LOG_DIR}/${BUILDVER}_${PROTOCOL}.${STAMP}.stderr.log"
COMMAND=(perl "${ANNOTATE}" -buildver "${BUILDVER}" -downdb -webfrom annovar "${PROTOCOL}" "${TEMP_DIR}")
SOURCE_URL="http://www.openbioinformatics.org/annovar/download/${BUILDVER}_${PROTOCOL}.txt.gz"

set +e
"${COMMAND[@]}" > >(tee "${STDOUT_LOG}") 2> >(tee "${STDERR_LOG}" >&2)
RC=$?
set -e
END_TIME="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"

if [ "${RC}" -ne 0 ]; then
    cat > "${STAGING_ROOT}/download_failed_${STAMP}.json" <<EOF
{
  "status": "DOWNLOAD_FAILED",
  "protocol": "${PROTOCOL}",
  "buildver": "${BUILDVER}",
  "start_time": "${START_TIME}",
  "end_time": "${END_TIME}",
  "exit_code": ${RC},
  "source_url": "${SOURCE_URL}",
  "command": $(printf '%s\n' "${COMMAND[*]}" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().strip()))'),
  "stdout_log": "${STDOUT_LOG}",
  "stderr_log": "${STDERR_LOG}",
  "temporary_directory": "${TEMP_DIR}"
}
EOF
    echo "Download failed; temporary directory retained: ${TEMP_DIR}" >&2
    exit "${RC}"
fi

TXT="${TEMP_DIR}/${BUILDVER}_${PROTOCOL}.txt"
IDX="${TEMP_DIR}/${BUILDVER}_${PROTOCOL}.txt.idx"
[ -s "${TXT}" ] && [ -s "${IDX}" ] || {
    echo "Download completed without a complete txt/idx pair; no promotion performed." >&2
    echo "Temporary directory retained: ${TEMP_DIR}" >&2
    exit 3
}

if [ -e "${FINAL_DIR}/${BUILDVER}_${PROTOCOL}.txt" ] || [ -e "${FINAL_DIR}/${BUILDVER}_${PROTOCOL}.txt.idx" ]; then
    echo "Refusing to overwrite an existing staged pair: ${FINAL_DIR}" >&2
    exit 4
fi

mv "${TXT}" "${FINAL_DIR}/${BUILDVER}_${PROTOCOL}.txt"
mv "${IDX}" "${FINAL_DIR}/${BUILDVER}_${PROTOCOL}.txt.idx"
TXT="${FINAL_DIR}/${BUILDVER}_${PROTOCOL}.txt"
IDX="${FINAL_DIR}/${BUILDVER}_${PROTOCOL}.txt.idx"
TXT_SHA256="$(sha256sum "${TXT}" | awk '{print $1}')"
IDX_SHA256="$(sha256sum "${IDX}" | awk '{print $1}')"
cat > "${FINAL_DIR}/download_metadata.json" <<EOF
{
  "status": "COMPLETE_PAIRED_STAGING",
  "protocol": "${PROTOCOL}",
  "buildver": "${BUILDVER}",
  "annovar_home": "${ANNOVAR_HOME}",
  "annovar_version": "${ANNOVAR_VERSION}",
  "license": "${LICENSE_INFO}",
  "source_url": "${SOURCE_URL}",
  "download_channel": "ANNOVAR official -webfrom annovar",
  "command": $(printf '%s\n' "${COMMAND[*]}" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().strip()))'),
  "start_time": "${START_TIME}",
  "end_time": "${END_TIME}",
  "stdout_log": "${STDOUT_LOG}",
  "stderr_log": "${STDERR_LOG}",
  "temporary_directory": "${TEMP_DIR}",
  "txt": {"path": "${TXT}", "size": $(stat -c '%s' "${TXT}"), "sha256": "${TXT_SHA256}"},
  "idx": {"path": "${IDX}", "size": $(stat -c '%s' "${IDX}"), "sha256": "${IDX_SHA256}"},
  "same_batch_pair": true,
  "idx_reused_for_new_txt": false
}
EOF
echo "Staged paired resource: ${FINAL_DIR}"
