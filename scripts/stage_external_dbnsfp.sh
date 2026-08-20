#!/bin/bash
# Create an immutable, corrected-schema BGZF+Tabix staging copy.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
DB_ORIGINAL="${DB_ORIGINAL:-}"
STAGING_ROOT="${STAGING_ROOT:-}"
BGZIP="${BGZIP:-bgzip}"
BGZIP_THREADS="${BGZIP_THREADS:-8}"
TABIX="${TABIX:-tabix}"

if [ -z "${DB_ORIGINAL}" ] || [ -z "${STAGING_ROOT}" ]; then
    echo "Usage: DB_ORIGINAL=/path/hg38_dbnsfp47c.txt STAGING_ROOT=/path/staging bash $0" >&2
    exit 2
fi
[ -s "${DB_ORIGINAL}" ] || { echo "Missing original dbNSFP TXT: ${DB_ORIGINAL}" >&2; exit 1; }
mkdir -p "${STAGING_ROOT}"

SCHEMA="${STAGING_ROOT}/dbnsfp47c.schema.json"
CORRECTED="${STAGING_ROOT}/hg38_dbnsfp47c.external.txt.bgz"
READY_MANIFEST="${STAGING_ROOT}/production.ready.json"
TMP="${CORRECTED}.tmp.$$"
TMP_INDEX="${TMP}.tbi"
STARTED_AT="$(date -Iseconds)"

cleanup() {
    rm -f "${TMP}" "${TMP_INDEX}"
}
trap cleanup EXIT

python3 "${SCRIPT_DIR}/external_dbnsfp.py" schema \
    --database "${DB_ORIGINAL}" \
    --output "${SCHEMA}"

bgzip_args=(-c)
if [ "${BGZIP_THREADS}" -gt 1 ] && "${BGZIP}" --help 2>&1 | grep -q -- '-@'; then
    bgzip_args=(-@ "${BGZIP_THREADS}" -c)
fi
echo "[STAGE] BGZF threads: ${BGZIP_THREADS}"

python3 - "${DB_ORIGINAL}" "${SCHEMA}" <<'PY' | "${BGZIP}" "${bgzip_args[@]}" > "${TMP}"
import json
import sys

source, schema_path = sys.argv[1:]
schema = json.load(open(schema_path, encoding="utf-8"))
with open(source, "rb") as handle:
    handle.readline()
    sys.stdout.buffer.write(("\t".join(schema["corrected_fields"]) + "\n").encode())
    while True:
        block = handle.read(1024 * 1024)
        if not block:
            break
        sys.stdout.buffer.write(block)
PY

"${TABIX}" -f -s 1 -b 2 -e 3 "${TMP}"
# Publish the data and matching index only after both were built successfully.
mv "${TMP}" "${CORRECTED}"
mv "${TMP_INDEX}" "${CORRECTED}.tbi"
printf 'started_at=%s\nfinished_at=%s\nbgzip_threads=%s\noriginal=%s\ncorrected=%s\nindex=%s\n' \
    "${STARTED_AT}" "$(date -Iseconds)" \
    "${BGZIP_THREADS}" \
    "${DB_ORIGINAL}" "${CORRECTED}" "${CORRECTED}.tbi" \
    > "${STAGING_ROOT}/provenance.txt"
python3 "${SCRIPT_DIR}/finalize_external_dbnsfp_staging.py" \
    --root "${STAGING_ROOT}" \
    --source "${DB_ORIGINAL}"
trap - EXIT
echo "EXTERNAL_DBNSFP staging ready: ${CORRECTED}"
