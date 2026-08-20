#!/bin/bash
# Query, inspect, and manually download ANNOVAR databases.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ANNOVAR_HOME="${ANNOVAR_HOME:-/PUBLIC/gomics/guofenghua/software/WES_pipline_software/annovar-current}"
DB_DIR="${ANNOVAR_DB_DIR:-${ANNOVAR_HOME}/humandb}"
BUILDVER="${ANNOVAR_BUILDVER:-hg38}"
LOG_DIR="${ANNOVAR_LOG_DIR:-${ROOT}/logs}"
ACTION=""
PROTOCOL=""
PATTERN=""

usage() {
    cat <<EOF
Usage:
  bash scripts/manage_annovar_databases.sh refresh-list
  bash scripts/manage_annovar_databases.sh list [PATTERN]
  bash scripts/manage_annovar_databases.sh status
  bash scripts/manage_annovar_databases.sh download PROTOCOL

Environment:
  ANNOVAR_HOME       ANNOVAR installation root.
  ANNOVAR_DB_DIR     humandb directory. Default: ANNOVAR_HOME/humandb.
  ANNOVAR_BUILDVER   Genome build. Default: hg38.
  ANNOVAR_LOG_DIR    Download log directory. Default: pipeline/logs.

Examples:
  bash scripts/manage_annovar_databases.sh list 'clinvar|dbnsfp|dbscsnv'
  bash scripts/manage_annovar_databases.sh download dbscsnv11
EOF
}

[ $# -gt 0 ] || {
    usage
    exit 1
}

ACTION="$1"
shift
case "${ACTION}" in
    refresh-list|status)
        [ $# -eq 0 ] || {
            echo "${ACTION} does not accept positional arguments" >&2
            exit 1
        }
        ;;
    list)
        PATTERN="${1:-}"
        [ $# -le 1 ] || {
            echo "list accepts at most one pattern" >&2
            exit 1
        }
        ;;
    download)
        [ $# -eq 1 ] || {
            echo "download requires exactly one protocol" >&2
            exit 1
        }
        PROTOCOL="$1"
        ;;
    -h|--help|help)
        usage
        exit 0
        ;;
    *)
        echo "Unknown action: ${ACTION}" >&2
        usage >&2
        exit 1
        ;;
esac

ANNOTATE="${ANNOVAR_HOME}/annotate_variation.pl"
AVDBLIST="${DB_DIR}/${BUILDVER}_avdblist.txt"

if [ ! -f "${ANNOTATE}" ]; then
    echo "annotate_variation.pl not found: ${ANNOTATE}" >&2
    exit 1
fi
mkdir -p "${DB_DIR}" "${LOG_DIR}"

refresh_list() {
    echo "[QUERY] Refreshing ${BUILDVER} ANNOVAR database list"
    perl "${ANNOTATE}" \
        -buildver "${BUILDVER}" \
        -downdb \
        -webfrom annovar \
        avdblist \
        "${DB_DIR}"
    echo "[READY] ${AVDBLIST}"
}

require_list() {
    if [ ! -s "${AVDBLIST}" ]; then
        refresh_list
    fi
}

list_protocols() {
    require_list
    {
        printf "protocol\tremote_file\tpublished_or_updated\tcompressed_bytes\n"
        awk -F '\t' -v build="${BUILDVER}_" '
            $1 ~ ("^" build) &&
            $1 !~ /\.idx\.gz$/ &&
            $1 !~ /Mrna.*\.fa\.gz$/ {
                protocol=$1
                sub("^" build, "", protocol)
                sub(/\.txt\.gz$/, "", protocol)
                sub(/\.fa\.gz$/, "", protocol)
                sub(/\.zip$/, "", protocol)
                print protocol "\t" $1 "\t" $2 "\t" $3
            }
        ' "${AVDBLIST}"
    } | {
        if [ -n "${PATTERN}" ]; then
            awk -F '\t' -v pattern="${PATTERN}" \
                'NR == 1 || tolower($0) ~ tolower(pattern)'
        else
            cat
        fi
    }
}

show_status() {
    require_list
    printf "file\tsize_bytes\tmodified_at\n"
    find "${DB_DIR}" -maxdepth 1 -type f \
        \( -name "${BUILDVER}_*.txt" \
        -o -name "${BUILDVER}_*.txt.idx" \
        -o -name "${BUILDVER}_*Mrna.fa" \
        -o -name "annovar_database_manifest.tsv" \
        -o -name "annovar_protocols.env" \) \
        -printf "%f\t%s\t%TY-%Tm-%TdT%TH:%TM:%TS\n" |
        sort
}

protocol_is_listed() {
    awk -F '\t' -v build="${BUILDVER}" -v protocol="${PROTOCOL}" '
        $1 == build "_" protocol ".txt.gz" ||
        $1 == build "_" protocol ".fa.gz" ||
        $1 == build "_" protocol ".zip" {
            found=1
        }
        END { exit(found ? 0 : 1) }
    ' "${AVDBLIST}"
}

download_protocol() {
    require_list
    if ! protocol_is_listed; then
        echo "Protocol is not present in ${AVDBLIST}: ${PROTOCOL}" >&2
        echo "Query exact names with:" >&2
        echo "  bash scripts/manage_annovar_databases.sh list '${PROTOCOL}'" >&2
        exit 2
    fi

    lock_dir="${DB_DIR}/.${BUILDVER}_${PROTOCOL}.download.lock"
    if ! mkdir "${lock_dir}" 2>/dev/null; then
        echo "A download lock already exists: ${lock_dir}" >&2
        echo "Check for an active annotate_variation.pl process before removing a stale lock." >&2
        exit 3
    fi
    trap 'rmdir "${lock_dir}" 2>/dev/null || true' EXIT

    timestamp="$(date '+%Y%m%d_%H%M%S')"
    log="${LOG_DIR}/annovar_${BUILDVER}_${PROTOCOL}_${timestamp}.log"
    echo "[DOWNLOAD] ${BUILDVER}_${PROTOCOL}"
    echo "[LOG] ${log}"
    perl "${ANNOTATE}" \
        -buildver "${BUILDVER}" \
        -downdb \
        -webfrom annovar \
        "${PROTOCOL}" \
        "${DB_DIR}" 2>&1 | tee "${log}"
    echo "[READY] ${BUILDVER}_${PROTOCOL}"
}

case "${ACTION}" in
    refresh-list) refresh_list ;;
    list) list_protocols ;;
    status) show_status ;;
    download) download_protocol ;;
esac
