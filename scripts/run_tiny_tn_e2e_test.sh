#!/bin/bash
# Reproducible node9-oriented FASTQ-to-annotation tumor-normal smoke test.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PIPELINE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORK_ROOT="${WES_TINY_TEST_ROOT:-/PUBLIC/gomics/guofenghua/project/wes_v2_smoke_tests}"
RUN_ID="tiny_tn_$(date +%Y%m%d_%H%M%S)"
REFERENCE_DIR="${WES_REFERENCE_DIR:-/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data}"
REFERENCE_GENOME=""
ENV_ROOT="${WES_ENV_ROOT:-/PUBLIC/gomics/guofenghua/envs/wes}"
SOFTWARE_ROOT="${WES_SOFTWARE_ROOT:-/PUBLIC/gomics/guofenghua/software/WES_pipline_software}"
DATABASE_ROOT="${WES_ANNOTATION_DATABASE_ROOT:-/PUBLIC/gomics/guofenghua/downloads/database}"
PAIRS_PER_TARGET=330
THREADS=2
PREPARE_ONLY=false
ENABLE_ONCOKB=false
ONCOTREE_CODE="MEL"

usage() {
    cat <<EOF
Usage: bash scripts/run_tiny_tn_e2e_test.sh [options]

Options:
  --work-root DIR          Parent directory for isolated test runs.
  --run-id ID              Unique run identifier.
  --reference-dir DIR      WES reference-data root.
  --reference-genome FA    GRCh38 FASTA; defaults to reference-dir/hg38/...
  --env-root DIR           Root containing WES Mamba prefix environments.
  --software-root DIR      ANNOVAR/NetMHCpan software root.
  --database-root DIR      Local annotation database root.
  --pairs-per-target N     Read pairs per TP53/BRCA1/ERBB2 target. Default: 330.
  --threads N              Threads for the tiny run. Default: 2.
  --enable-oncokb          Enable licensed OncoKB annotation; token must be in ONCOKB_API_TOKEN.
  --oncotree-code CODE     OncoTree code used for OncoKB. Default: MEL.
  --prepare-only           Generate FASTQs and project without running analysis.
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --work-root) WORK_ROOT="$2"; shift 2 ;;
        --run-id) RUN_ID="$2"; shift 2 ;;
        --reference-dir) REFERENCE_DIR="$2"; shift 2 ;;
        --reference-genome) REFERENCE_GENOME="$2"; shift 2 ;;
        --env-root) ENV_ROOT="$2"; shift 2 ;;
        --software-root) SOFTWARE_ROOT="$2"; shift 2 ;;
        --database-root) DATABASE_ROOT="$2"; shift 2 ;;
        --pairs-per-target) PAIRS_PER_TARGET="$2"; shift 2 ;;
        --threads) THREADS="$2"; shift 2 ;;
        --enable-oncokb) ENABLE_ONCOKB=true; shift ;;
        --oncotree-code) ONCOTREE_CODE="$2"; shift 2 ;;
        --prepare-only) PREPARE_ONLY=true; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done

case "${RUN_ID}" in
    *[!A-Za-z0-9._-]*) echo "--run-id contains unsupported characters: ${RUN_ID}" >&2; exit 1 ;;
esac
case "${PAIRS_PER_TARGET}:${THREADS}" in
    *[!0-9:]*) echo "--pairs-per-target and --threads must be positive integers" >&2; exit 1 ;;
esac
if [ "${PAIRS_PER_TARGET}" -lt 1 ] || [ "${THREADS}" -lt 1 ]; then
    echo "--pairs-per-target and --threads must be positive integers" >&2
    exit 1
fi

REFERENCE_GENOME="${REFERENCE_GENOME:-${REFERENCE_DIR}/hg38/Homo_sapiens_assembly38.fasta}"
MAIN_ENV="${ENV_ROOT}/big_wes_pipeline_env"
SAMTOOLS="${MAIN_ENV}/bin/samtools"
PYTHON="${MAIN_ENV}/bin/python3"
RUN_ROOT="${WORK_ROOT}/${RUN_ID}"
INPUT_DIR="${RUN_ROOT}/input"
PROJECT_DIR="${RUN_ROOT}/project"
LOG_DIR="${RUN_ROOT}/logs"
PAIR_ID="demo_pair01_tumor_vs_demo_pair01_normal"

for required in "${REFERENCE_GENOME}" "${REFERENCE_GENOME}.fai" "${SAMTOOLS}" "${PYTHON}"; do
    if [ ! -e "${required}" ]; then
        echo "Required file not found: ${required}" >&2
        exit 1
    fi
done
if [ -e "${RUN_ROOT}" ]; then
    echo "Refusing to reuse an existing test directory: ${RUN_ROOT}" >&2
    echo "Choose a new --run-id; existing test data will not be deleted." >&2
    exit 1
fi
mkdir -p "${INPUT_DIR}" "${LOG_DIR}"

echo "[1/5] Generate deterministic tumor-normal FASTQs"
"${PYTHON}" "${SCRIPT_DIR}/generate_demo_tn_fastqs.py" \
    --reference "${REFERENCE_GENOME}" \
    --out-dir "${INPUT_DIR}" \
    --pair pair01 \
    --pairs-per-target "${PAIRS_PER_TARGET}" \
    --samtools "${SAMTOOLS}" \
    2>&1 | tee "${LOG_DIR}/01_generate_fastq.log"

echo "[2/5] Create a fresh V2 tumor-normal project"
bash "${SCRIPT_DIR}/create_wes_project.sh" \
    --mode tumor-normal \
    --tumor-fastq-source "${INPUT_DIR}/fastq/demo_pair01_tumor" \
    --normal-fastq-source "${INPUT_DIR}/fastq/demo_pair01_normal" \
    --out-dir "${PROJECT_DIR}" \
    --tumor-id demo_pair01_tumor \
    --normal-id demo_pair01_normal \
    --project-name "${RUN_ID}" \
    --copy-mode link \
    --reference-dir "${REFERENCE_DIR}" \
    --reference-genome "${REFERENCE_GENOME}" \
    --interval-bed "${INPUT_DIR}/demo_targets.tp53_brca1_her2.bed" \
    --env-root "${ENV_ROOT}" \
    --software-root "${SOFTWARE_ROOT}" \
    --annotation-database-root "${DATABASE_ROOT}" \
    --no-testdata \
    2>&1 | tee "${LOG_DIR}/02_create_project.log"

NORMAL_CONFIG="${PROJECT_DIR}/configs/demo_pair01_normal.align.config.sh"
TUMOR_CONFIG="${PROJECT_DIR}/configs/demo_pair01_tumor.align.config.sh"
SOMATIC_CONFIG="${PROJECT_DIR}/configs/${PAIR_ID}.somatic.config.sh"

append_preprocess_overrides() {
    local config="$1"
    cat >> "${config}" <<EOF

# Tiny tumor-normal E2E test overrides.
THREADS=${THREADS}
GATK_THREADS=${THREADS}
SAMTOOLS_THREADS=${THREADS}
FASTP_THREADS=${THREADS}
RUN_HLA_TYPING=false
SKIP_HLA_TYPING=true
HLA_TYPING_REQUIRED=false
SKIP_MULTIQC=true
MIN_DISK_GB=1
EOF
}
append_preprocess_overrides "${NORMAL_CONFIG}"
append_preprocess_overrides "${TUMOR_CONFIG}"

cat >> "${SOMATIC_CONFIG}" <<EOF

# Tiny tumor-normal E2E test overrides. Expensive/non-informative modules are
# disabled; the core FASTQ->Mutect2->VEP->ANNOVAR->manual-filter chain remains on.
THREADS=${THREADS}
GATK_THREADS=${THREADS}
SAMTOOLS_THREADS=${THREADS}
ANNOVAR_THREADS=${THREADS}
VEP_FORK=${THREADS}
RUN_VEP=true
SKIP_VEP=false
RUN_ANNOVAR=true
SKIP_ANNOVAR=false
RUN_DBSCSNV_ANNOTATION=true
RUN_DBNSFP_ANNOTATION=false
RUN_EXTERNAL_DBNSFP=false
RUN_MANUAL_FILTER=true
SKIP_MANUAL_FILTER=false
RUN_NEOANTIGEN=true
SKIP_NEOANTIGEN=false
RUN_HLA_BINDING=false
RUN_ONCOKB=${ENABLE_ONCOKB}
ONCOKB_ONCOTREE_CODE="${ONCOTREE_CODE}"
ONCOKB_FAIL_ON_ERROR=${ENABLE_ONCOKB}
RUN_CNV=true
SKIP_CNV=false
CNV_METHOD="depth"
RUN_MSI=false
SKIP_MSI=true
RUN_SV=true
SKIP_SV=false
RUN_COVERAGE=true
SKIP_COVERAGE=false
RUN_TMB=true
SKIP_TMB=false
SKIP_SUMMARY=false
SKIP_MULTIQC=true
MIN_DISK_GB=1
EOF

echo "[3/5] Validate generated configs"
(cd "${PROJECT_DIR}/pipeline" && \
    bash run_pipeline.sh --config "${NORMAL_CONFIG}" check && \
    bash run_pipeline.sh --config "${TUMOR_CONFIG}" check) \
    2>&1 | tee "${LOG_DIR}/03_preprocess_check.log"

if [ "${PREPARE_ONLY}" = true ]; then
    echo "Prepared only: ${RUN_ROOT}"
    exit 0
fi

echo "[4/5] Run normal, tumor and paired somatic analysis"
(cd "${PROJECT_DIR}" && bash run_pipeline.sh normal) \
    2>&1 | tee "${LOG_DIR}/04_normal.log"
(cd "${PROJECT_DIR}" && bash run_pipeline.sh tumor) \
    2>&1 | tee "${LOG_DIR}/05_tumor.log"
(cd "${PROJECT_DIR}/pipeline" && \
    bash run_pipeline.sh --config "${SOMATIC_CONFIG}" check) \
    2>&1 | tee "${LOG_DIR}/05b_somatic_check.log"
(cd "${PROJECT_DIR}" && bash run_pipeline.sh somatic) \
    2>&1 | tee "${LOG_DIR}/06_somatic.log"

echo "[5/5] Compare called variants with synthetic truth"
"${PYTHON}" "${SCRIPT_DIR}/verify_tiny_tn_e2e.py" \
    --truth "${INPUT_DIR}/demo_truth_mutations.tsv" \
    --result-dir "${PROJECT_DIR}/results/${PAIR_ID}" \
    --sample "${PAIR_ID}" \
    --output-dir "${RUN_ROOT}/validation" \
    --required-stages raw,pass,vep \
    2>&1 | tee "${LOG_DIR}/07_validate_truth.log"

echo "[EXTRA] Validate real dbNSFP, ClinVar and PGS database hits"
bash "${SCRIPT_DIR}/run_annotation_database_hit_test.sh" "${RUN_ROOT}/database_validation" \
    2>&1 | tee "${LOG_DIR}/08_validate_annotation_databases.log"

if [ "${ENABLE_ONCOKB}" = true ]; then
    "${PYTHON}" - "${PROJECT_DIR}/results/${PAIR_ID}/annotation/${PAIR_ID}.variant_interpretation.tsv" \
        "${RUN_ROOT}/validation/oncokb_validation.json" <<'PY'
import csv, json, sys
from pathlib import Path
source, output = map(Path, sys.argv[1:])
with source.open(encoding="utf-8", newline="") as handle:
    rows = list(csv.DictReader(handle, delimiter="\t"))
braf = [row for row in rows if row.get("VEP_SYMBOL") == "BRAF"]
matched = [row for row in braf if row.get("ONCOKB_MATCH_SCOPE") in {"allele", "variant"}]
payload = {
    "status": "PASS" if matched else "FAIL",
    "braf_rows": len(braf),
    "oncokb_matched_braf_rows": len(matched),
    "evidence": [{
        "variant_key": row.get("variant_key"),
        "oncogenic": row.get("ONCOKB_ONCOGENIC"),
        "mutation_effect": row.get("ONCOKB_MUTATION_EFFECT"),
        "highest_sensitive_level": row.get("ONCOKB_HIGHEST_SENSITIVE_LEVEL"),
        "data_version": row.get("ONCOKB_dataVersion"),
    } for row in matched],
}
output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(payload, ensure_ascii=False, indent=2))
raise SystemExit(0 if matched else 1)
PY
fi

echo "Tiny tumor-normal E2E test completed: ${RUN_ROOT}"
