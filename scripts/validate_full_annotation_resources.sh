#!/usr/bin/env bash
# Fail-fast validation for the production full-annotation profile.

set -euo pipefail

REFERENCE_DIR="${REFERENCE_DIR:-/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data}"
DATABASE_ROOT="${DATABASE_ROOT:-/PUBLIC/gomics/guofenghua/downloads/database}"
SOFTWARE_ROOT="${SOFTWARE_ROOT:-/PUBLIC/gomics/guofenghua/software/WES_pipline_software}"
ANNOVAR_HOME="${ANNOVAR_HOME:-${SOFTWARE_ROOT}/annovar-2025-03-03}"
DBNSFP_ROOT="${DBNSFP_ROOT:-${DATABASE_ROOT}/dbNSFP47c_external}"
DBNSFP_ROOT_EXPLICIT=false
ONCOKB_TOKEN_FILE="${ONCOKB_TOKEN_FILE:-}"
ONCOTREE_CODE="${ONCOTREE_CODE:-}"
TUMOR_CONTEXT_MODE="${TUMOR_CONTEXT_MODE:-auto}"
OUTPUT_JSON="${OUTPUT_JSON:-}"

failures=()
checks=()

check_file() {
    local label="$1" path="$2"
    if [ -s "$path" ]; then
        checks+=("${label}|PASS|${path}")
    else
        checks+=("${label}|FAIL|${path}")
        failures+=("${label}: ${path}")
    fi
}

check_dir() {
    local label="$1" path="$2"
    if [ -d "$path" ]; then
        checks+=("${label}|PASS|${path}")
    else
        checks+=("${label}|FAIL|${path}")
        failures+=("${label}: ${path}")
    fi
}

check_registry_source() {
    local source="$1" registry="$2"
    if awk -F '\t' -v source="$source" 'NR > 1 && $1 == source && $7 == "enabled" {found=1} END {exit !found}' "$registry"; then
        checks+=("registry:${source}|PASS|${registry}")
    else
        checks+=("registry:${source}|FAIL|${registry}")
        failures+=("annotation registry has no enabled ${source} resource: ${registry}")
    fi
}

while [ $# -gt 0 ]; do
    case "$1" in
        --reference-dir) REFERENCE_DIR="$2"; shift 2 ;;
        --database-root) DATABASE_ROOT="$2"; shift 2 ;;
        --software-root) SOFTWARE_ROOT="$2"; ANNOVAR_HOME="${2}/annovar-2025-03-03"; shift 2 ;;
        --annovar-home) ANNOVAR_HOME="$2"; shift 2 ;;
        --dbnsfp-root) DBNSFP_ROOT="$2"; DBNSFP_ROOT_EXPLICIT=true; shift 2 ;;
        --oncokb-token-file) ONCOKB_TOKEN_FILE="$2"; shift 2 ;;
        --oncotree-code) ONCOTREE_CODE="$2"; shift 2 ;;
        --tumor-context-mode) TUMOR_CONTEXT_MODE="$2"; shift 2 ;;
        --output-json) OUTPUT_JSON="$2"; shift 2 ;;
        -h|--help)
            echo "Usage: bash $0 --oncotree-code CODE --oncokb-token-file FILE [resource options]"
            exit 0
            ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
done

# Keep the default staging location under a command-line DATABASE_ROOT.
[ "$DBNSFP_ROOT_EXPLICIT" = true ] || DBNSFP_ROOT="${DATABASE_ROOT}/dbNSFP47c_external"
registry="${REFERENCE_DIR}/annotation_resources.tsv"
annovar_db="${ANNOVAR_HOME}/humandb"

check_file "reference_fasta" "${REFERENCE_DIR}/hg38/Homo_sapiens_assembly38.fasta"
check_file "reference_fai" "${REFERENCE_DIR}/hg38/Homo_sapiens_assembly38.fasta.fai"
check_dir "vep_cache_115" "${REFERENCE_DIR}/vep_cache/homo_sapiens/115_GRCh38"
check_file "protein_fasta" "${REFERENCE_DIR}/protein/protein.fa"
check_file "annotation_registry" "$registry"
if [ -s "$registry" ]; then
    check_registry_source "ClinVar" "$registry"
    check_registry_source "gnomAD" "$registry"
fi

check_file "annovar_table" "${ANNOVAR_HOME}/table_annovar.pl"
check_file "annovar_refGeneWithVer" "${annovar_db}/hg38_refGeneWithVer.txt"
check_file "annovar_avsnp151" "${annovar_db}/hg38_avsnp151.txt"
check_file "annovar_dbscsnv11" "${annovar_db}/hg38_dbscsnv11.txt"
check_file "dbnsfp_database" "${DBNSFP_ROOT}/hg38_dbnsfp47c.external.txt.bgz"
check_file "dbnsfp_index" "${DBNSFP_ROOT}/hg38_dbnsfp47c.external.txt.bgz.tbi"
check_file "dbnsfp_schema" "${DBNSFP_ROOT}/dbnsfp47c.schema.json"
check_file "dbnsfp_checksums" "${DBNSFP_ROOT}/checksums.sha256"
check_file "dbnsfp_production_ready" "${DBNSFP_ROOT}/production.ready.json"

check_file "civic" "${DATABASE_ROOT}/civic/01-Jul-2026-civic_accepted.vcf"
check_file "dgidb" "${DATABASE_ROOT}/dgidb/interactions.tsv"
check_file "clinpgx" "${DATABASE_ROOT}/clinpgx/clinicalVariants.zip"
check_file "mim2gene" "${DATABASE_ROOT}/mim2gene/mim2gene.txt"
check_file "pgs_metadata" "${DATABASE_ROOT}/PGS_database/pgs_all_metadata_scores.csv"
check_dir "pgs_scores" "${DATABASE_ROOT}/PGS_database/scores"

if [ "$TUMOR_CONTEXT_MODE" = auto ]; then
    [ -n "$ONCOTREE_CODE" ] && TUMOR_CONTEXT_MODE=specific || TUMOR_CONTEXT_MODE=unknown
fi
case "$TUMOR_CONTEXT_MODE" in
specific|broad)
    if [ -z "$ONCOTREE_CODE" ]; then
        checks+=("oncotree_code|FAIL|required for ${TUMOR_CONTEXT_MODE}")
        failures+=("OncoTree cancer type code is required for ${TUMOR_CONTEXT_MODE} mode")
    else
        checks+=("oncotree_code|PASS|${ONCOTREE_CODE}")
    fi
    ;;
unknown)
    if [ -n "$ONCOTREE_CODE" ]; then
        checks+=("oncotree_code|FAIL|must be empty in unknown mode")
        failures+=("OncoTree code must be empty in unknown mode")
    else
        checks+=("oncotree_code|PASS|unknown/not supplied")
    fi
    ;;
*)
    checks+=("tumor_context_mode|FAIL|${TUMOR_CONTEXT_MODE}")
    failures+=("invalid tumor context mode: ${TUMOR_CONTEXT_MODE}")
    ;;
esac
if [ "$TUMOR_CONTEXT_MODE" = specific ]; then
    checks+=("therapeutic_reporting|PASS|tumor-specific evidence enabled")
elif [ "$TUMOR_CONTEXT_MODE" = broad ]; then
    checks+=("therapeutic_reporting|PASS|review-only until subtype confirmed")
else
    checks+=("therapeutic_reporting|PASS|disabled; biological annotation only")
fi
if [ -z "$ONCOKB_TOKEN_FILE" ]; then
    checks+=("oncokb_token|FAIL|not configured")
    failures+=("OncoKB token file is required")
else
    check_file "oncokb_token" "$ONCOKB_TOKEN_FILE"
fi

status=PASS
[ "${#failures[@]}" -eq 0 ] || status=FAIL
printf '%-30s %-6s %s\n' "RESOURCE" "STATUS" "PATH/DETAIL"
for item in "${checks[@]}"; do
    IFS='|' read -r label item_status detail <<< "$item"
    printf '%-30s %-6s %s\n' "$label" "$item_status" "$detail"
done

if [ -n "$OUTPUT_JSON" ]; then
    mkdir -p "$(dirname "$OUTPUT_JSON")"
    CHECK_ROWS="$(printf '%s\n' "${checks[@]}")" \
    FAILURE_ROWS="$(printf '%s\n' "${failures[@]:-}")" \
    STATUS="$status" OUTPUT_JSON="$OUTPUT_JSON" python3 - <<'PY'
import json, os
checks = []
for raw in os.environ.get("CHECK_ROWS", "").splitlines():
    if not raw:
        continue
    label, status, detail = raw.split("|", 2)
    checks.append({"resource": label, "status": status, "detail": detail})
doc = {
    "profile": "full-annotation-v1",
    "status": os.environ["STATUS"],
    "checks": checks,
    "failures": [x for x in os.environ.get("FAILURE_ROWS", "").splitlines() if x],
}
with open(os.environ["OUTPUT_JSON"], "w", encoding="utf-8") as handle:
    json.dump(doc, handle, ensure_ascii=False, indent=2)
    handle.write("\n")
PY
fi

if [ "$status" != PASS ]; then
    printf '\nFull annotation resource validation failed:\n' >&2
    printf '  - %s\n' "${failures[@]}" >&2
    exit 1
fi
echo "Full annotation resources: PASS"
