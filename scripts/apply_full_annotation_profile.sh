#!/usr/bin/env bash
# Validate and enable every production annotation module for a paired project.

set -euo pipefail

GERMLINE_CONFIG=""
SOMATIC_CONFIG=""
SINGLE_CONFIG=""
REFERENCE_DIR="${REFERENCE_DIR:-/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data}"
DATABASE_ROOT="${DATABASE_ROOT:-/PUBLIC/gomics/guofenghua/downloads/database}"
SOFTWARE_ROOT="${SOFTWARE_ROOT:-/PUBLIC/gomics/guofenghua/software/WES_pipline_software}"
DBNSFP_ROOT="${DBNSFP_ROOT:-${DATABASE_ROOT}/dbNSFP47c_external}"
DBNSFP_ROOT_EXPLICIT=false
ONCOKB_TOKEN_FILE="${ONCOKB_TOKEN_FILE:-}"
ONCOTREE_CODE="${ONCOTREE_CODE:-}"
TUMOR_CONTEXT_MODE="${TUMOR_CONTEXT_MODE:-auto}"

while [ $# -gt 0 ]; do
    case "$1" in
        --single-config) SINGLE_CONFIG="$2"; shift 2 ;;
        --germline-config) GERMLINE_CONFIG="$2"; shift 2 ;;
        --somatic-config) SOMATIC_CONFIG="$2"; shift 2 ;;
        --reference-dir) REFERENCE_DIR="$2"; shift 2 ;;
        --database-root) DATABASE_ROOT="$2"; shift 2 ;;
        --software-root) SOFTWARE_ROOT="$2"; shift 2 ;;
        --dbnsfp-root) DBNSFP_ROOT="$2"; DBNSFP_ROOT_EXPLICIT=true; shift 2 ;;
        --oncokb-token-file) ONCOKB_TOKEN_FILE="$2"; shift 2 ;;
        --oncotree-code) ONCOTREE_CODE="$2"; shift 2 ;;
        --tumor-context-mode) TUMOR_CONTEXT_MODE="$2"; shift 2 ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
done

[ "$DBNSFP_ROOT_EXPLICIT" = true ] || DBNSFP_ROOT="${DATABASE_ROOT}/dbNSFP47c_external"

if [ -n "$SINGLE_CONFIG" ]; then
    [ -z "$GERMLINE_CONFIG" ] && [ -z "$SOMATIC_CONFIG" ] || {
        echo "--single-config cannot be combined with paired config options" >&2
        exit 2
    }
    [ -f "$SINGLE_CONFIG" ] || { echo "Missing single config: $SINGLE_CONFIG" >&2; exit 1; }
    GERMLINE_CONFIG="$SINGLE_CONFIG"
else
    [ -f "$GERMLINE_CONFIG" ] || { echo "Missing germline config: $GERMLINE_CONFIG" >&2; exit 1; }
    [ -f "$SOMATIC_CONFIG" ] || { echo "Missing somatic config: $SOMATIC_CONFIG" >&2; exit 1; }
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
validation_json="$(dirname "$SOMATIC_CONFIG")/full_annotation_resources.json"
bash "${SCRIPT_DIR}/validate_full_annotation_resources.sh" \
    --reference-dir "$REFERENCE_DIR" \
    --database-root "$DATABASE_ROOT" \
    --software-root "$SOFTWARE_ROOT" \
    --dbnsfp-root "$DBNSFP_ROOT" \
    --oncokb-token-file "$ONCOKB_TOKEN_FILE" \
    --oncotree-code "$ONCOTREE_CODE" \
    --tumor-context-mode "$TUMOR_CONTEXT_MODE" \
    --output-json "$validation_json"

append_common() {
    local config="$1"
    cat >> "$config" <<EOF

# Strict production annotation profile (full-annotation-v1).
RUN_VEP=true
SKIP_VEP=false
RUN_ANNOVAR=true
SKIP_ANNOVAR=false
ANNOVAR_STRICT_DATABASES=true
RUN_DBSCSNV_ANNOTATION=true
RUN_DBNSFP_ANNOTATION=false
RUN_EXTERNAL_ANNOTATION=true
ANNOTATION_RESOURCE_REGISTRY="${REFERENCE_DIR}/annotation_resources.tsv"
RUN_EXTERNAL_DBNSFP=true
EXTERNAL_DBNSFP_DATABASE="${DBNSFP_ROOT}/hg38_dbnsfp47c.external.txt.bgz"
EXTERNAL_DBNSFP_INDEX="${DBNSFP_ROOT}/hg38_dbnsfp47c.external.txt.bgz.tbi"
EXTERNAL_DBNSFP_SCHEMA="${DBNSFP_ROOT}/dbnsfp47c.schema.json"
ANNOTATION_STRICT_KEY_SET=true
RUN_KNOWLEDGE_ANNOTATION=true
ANNOTATION_DATABASE_ROOT="${DATABASE_ROOT}"
CIVIC_VCF="${DATABASE_ROOT}/civic/01-Jul-2026-civic_accepted.vcf"
DGIDB_INTERACTIONS_TSV="${DATABASE_ROOT}/dgidb/interactions.tsv"
CLINPGX_CLINICAL_VARIANTS_ZIP="${DATABASE_ROOT}/clinpgx/clinicalVariants.zip"
MIM2GENE_TSV="${DATABASE_ROOT}/mim2gene/mim2gene.txt"
EOF
}

append_common "$GERMLINE_CONFIG"
cat >> "$GERMLINE_CONFIG" <<EOF
RUN_ONCOKB=false
RUN_PGS_ANNOTATION=true
PGS_DATABASE_ROOT="${DATABASE_ROOT}/PGS_database"
PGS_METADATA_SCORES="${DATABASE_ROOT}/PGS_database/pgs_all_metadata_scores.csv"
EOF

if [ -n "$SOMATIC_CONFIG" ]; then
    append_common "$SOMATIC_CONFIG"
    cat >> "$SOMATIC_CONFIG" <<EOF
RUN_ONCOKB=true
ONCOKB_ONCOTREE_CODE="${ONCOTREE_CODE}"
ONCOKB_TUMOR_CONTEXT_MODE="${TUMOR_CONTEXT_MODE}"
ONCOKB_API_TOKEN_FILE="${ONCOKB_TOKEN_FILE}"
ONCOKB_FAIL_ON_ERROR=true
RUN_PGS_ANNOTATION=false
EOF
fi

echo "Applied full-annotation-v1 profile"
echo "  validation: ${validation_json}"
if [ -n "$SINGLE_CONFIG" ]; then
    echo "  single:     ${GERMLINE_CONFIG}"
else
    echo "  germline:   ${GERMLINE_CONFIG}"
    echo "  somatic:    ${SOMATIC_CONFIG}"
fi
