#!/bin/bash
# Build a registry for existing node9 VCF resources without copying databases.

set -euo pipefail

DATABASE_ROOT="${ANNOTATION_DATABASE_ROOT:-/PUBLIC/gomics/guofenghua/downloads/database}"
OUTPUT="${ANNOTATION_RESOURCE_REGISTRY:-/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data/annotation_resources.tsv}"
BCFTOOLS="${TOOL_BCFTOOLS:-bcftools}"

while [ $# -gt 0 ]; do
    case "$1" in
        --database-root) DATABASE_ROOT="$2"; shift 2 ;;
        --output) OUTPUT="$2"; shift 2 ;;
        --bcftools) BCFTOOLS="$2"; shift 2 ;;
        -h|--help)
            echo "Usage: bash scripts/build_node9_annotation_registry.sh [--database-root DIR] [--output TSV]"
            exit 0
            ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
done

mkdir -p "$(dirname "${OUTPUT}")"
tmp="${OUTPUT}.tmp.$$"
trap 'rm -f "${tmp}"' EXIT
printf "source\tversion\tassembly\tpath\tinfo_fields\tlicense\tstatus\n" > "${tmp}"

has_info() {
    local header="$1"
    local field="$2"
    grep -q "^##INFO=<ID=${field}," "${header}"
}

register_vcf() {
    local source="$1"
    local version="$2"
    local assembly="$3"
    local path="$4"
    local license="$5"
    shift 5
    [ -f "${path}" ] || return 0
    if [ ! -f "${path}.tbi" ] && [ ! -f "${path}.csi" ]; then
        echo "[SKIP] no tabix/CSI index: ${path}" >&2
        return 0
    fi
    local header="${tmp}.header"
    "${BCFTOOLS}" view -h "${path}" > "${header}"
    local selected=""
    local field
    for field in "$@"; do
        if has_info "${header}" "${field}"; then
            selected="${selected:+${selected},}${field}"
        fi
    done
    rm -f "${header}"
    [ -n "${selected}" ] || {
        echo "[SKIP] no requested INFO fields: ${path}" >&2
        return 0
    }
    printf "%s\t%s\t%s\t%s\t%s\t%s\tenabled\n" \
        "${source}" "${version}" "${assembly}" "${path}" "${selected}" "${license}" >> "${tmp}"
}

while IFS= read -r path; do
    register_vcf "ClinVar" "local_snapshot" "GRCh38" "${path}" "NCBI terms" \
        CLNSIG CLNDN CLNREVSTAT CLNVC ALLELEID
done < <(find "${DATABASE_ROOT}/clinvar" -type f -name '*.vcf.gz' 2>/dev/null | sort)

while IFS= read -r path; do
    register_vcf "gnomAD" "v4.1.1" "GRCh38" "${path}" "gnomAD terms" \
        AF AF_grpmax grpmax nhomalt AC AN
done < <(find "${DATABASE_ROOT}/gnomAD" -type f \( -name '*.vcf.gz' -o -name '*.vcf.bgz' \) 2>/dev/null | sort)

while IFS= read -r path; do
    register_vcf "TogoVar" "local_snapshot" "GRCh38" "${path}" "source-specific" \
        AF AC AN AF_EAS
done < <(find "${DATABASE_ROOT}/TogoVar_database" -type f -name '*.vcf.gz' 2>/dev/null | sort)

while IFS= read -r path; do
    register_vcf "1000G" "local_snapshot" "GRCh38" "${path}" "1000 Genomes terms" \
        AF EAS_AF EUR_AF AFR_AF AMR_AF SAS_AF
done < <(find "${DATABASE_ROOT}/1000G_database" -type f -name '*.vcf.gz' 2>/dev/null | sort)

while IFS= read -r path; do
    register_vcf "ChinaMAP" "phase1_v1" "GRCh38" "${path}" "source-specific" \
        AF AC AN
done < <(find "${DATABASE_ROOT}/mbiobank" -type f -name '*.vcf.gz' 2>/dev/null | sort)

mv "${tmp}" "${OUTPUT}"
trap - EXIT
echo "[READY] annotation registry: ${OUTPUT}"
awk -F '\t' 'NR>1{count[$1]++} END{for(name in count) print "[SOURCE]", name, count[name]}' "${OUTPUT}"
