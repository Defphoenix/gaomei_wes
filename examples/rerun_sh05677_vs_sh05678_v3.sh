#!/usr/bin/env bash
# Create a fresh SH05677 tumor / SH05678 normal WES V3 project and run it.

set -euo pipefail

SCRIPT_SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"

PIPELINE_SOURCE="${PIPELINE_SOURCE:-/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3}"
TUMOR_FASTQ_SOURCE="${TUMOR_FASTQ_SOURCE:-/PUBLIC/gomics/guofenghua/project/project_02_zhuguoqing/data/SH05677/SH05677}"
NORMAL_FASTQ_SOURCE="${NORMAL_FASTQ_SOURCE:-/PUBLIC/gomics/guofenghua/project/project_02_zhuguoqing/data/SH05678/SH05678}"
TUMOR_ID="${TUMOR_ID:-SH05677}"
NORMAL_ID="${NORMAL_ID:-SH05678}"
PAIR_ID="${TUMOR_ID}_vs_${NORMAL_ID}"
RUN_TAG="${RUN_TAG:-$(date +%Y%m%d_%H%M%S)}"
ONCOTREE_CODE="${ONCOTREE_CODE:-}"
TUMOR_CONTEXT_MODE="${TUMOR_CONTEXT_MODE:-auto}"
PROFILE_CONTEXT="$TUMOR_CONTEXT_MODE"
if [ "$PROFILE_CONTEXT" = auto ]; then
    [ -n "$ONCOTREE_CODE" ] && PROFILE_CONTEXT=specific || PROFILE_CONTEXT=unknown
fi
OUT_BASE="${OUT_BASE:-/PUBLIC/gomics/guofenghua/project/project_02_zhuguoqing/wes_v3_full_annotation_runs}"
OUT_DIR="${OUT_DIR:-${OUT_BASE}/${PAIR_ID}_${PROFILE_CONTEXT}_${RUN_TAG}}"

REFERENCE_DIR="${REFERENCE_DIR:-/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data}"
REFERENCE_GENOME="${REFERENCE_GENOME:-${REFERENCE_DIR}/hg38/Homo_sapiens_assembly38.fasta}"
INTERVAL_BED="${INTERVAL_BED:-/PUBLIC/gomics/guofenghua/hg38_WETarget.bed}"
ENV_ROOT="${ENV_ROOT:-/PUBLIC/gomics/guofenghua/envs/wes}"
CONDA_BASE="${CONDA_BASE:-/PUBLIC/gomics/guofenghua/miniforge3}"
SOFTWARE_ROOT="${SOFTWARE_ROOT:-/PUBLIC/gomics/guofenghua/software/WES_pipline_software}"
DATABASE_ROOT="${DATABASE_ROOT:-/PUBLIC/gomics/guofenghua/downloads/database}"

PATIENT_NAME="${PATIENT_NAME:-示例患者}"
PATIENT_NO="${PATIENT_NO:-SH05677}"
THREADS="${THREADS:-8}"
ONCOKB_TOKEN_FILE="${ONCOKB_TOKEN_FILE:-/PUBLIC/gomics/guofenghua/project/wes_bridge/oncokb.token}"
DBNSFP_ROOT="${DBNSFP_ROOT:-${DATABASE_ROOT}/dbNSFP47c_external}"

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

require_path() {
    local label="$1"
    local path="$2"
    [ -e "$path" ] || fail "$label not found: $path"
}

collect_outputs() {
    local output="$1"
    local final_dir="${output}/final_outputs"
    local pair_result="${output}/results/${PAIR_ID}"
    local germline_result="${output}/results/${NORMAL_ID}/germline"
    mkdir -p "$final_dir"

    link_if_present() {
        local source="$1"
        local name="$2"
        if [ -s "$source" ]; then
            ln -sfn "$source" "${final_dir}/${name}"
        fi
    }

    link_if_present "${pair_result}/annotation/${PAIR_ID}.annotations_wide.tsv" \
        "01_somatic_annotations_wide.tsv"
    link_if_present "${pair_result}/annotation/${PAIR_ID}.variant_interpretation.tsv" \
        "02_somatic_variant_interpretation.tsv"
    link_if_present "${pair_result}/annotation/${PAIR_ID}.external_dbnsfp.tsv" \
        "02a_somatic_dbnsfp_annotations.tsv"
    link_if_present "${pair_result}/annotation/${PAIR_ID}.external_dbnsfp.summary.json" \
        "02b_somatic_dbnsfp_summary.json"
    link_if_present "${pair_result}/annotation/${PAIR_ID}.oncokb_summary.json" \
        "02c_somatic_oncokb_summary.json"
    link_if_present "${pair_result}/annotation/${PAIR_ID}.annotation_sources.json" \
        "02d_somatic_annotation_sources.json"
    link_if_present "${pair_result}/annotation/${PAIR_ID}.vep.manual_filter_audit.tsv" \
        "03_somatic_manual_filter_audit.tsv"
    link_if_present "${pair_result}/tmb/${PAIR_ID}_tmb_accepted_variants.tsv" \
        "04_tmb_accepted_variants.tsv"
    link_if_present "${germline_result}/annotation/${NORMAL_ID}.annotations_wide.tsv" \
        "05_germline_annotations_wide.tsv"
    link_if_present "${germline_result}/annotation/${NORMAL_ID}.external_dbnsfp.summary.json" \
        "05a_germline_dbnsfp_summary.json"
    link_if_present "${germline_result}/germline_interpretation/${NORMAL_ID}.monogenic_candidates.tsv" \
        "06_germline_monogenic_candidates.tsv"
    link_if_present "${germline_result}/germline_interpretation/${NORMAL_ID}.pharmacogenomics.tsv" \
        "07_germline_pharmacogenomics.tsv"
    link_if_present "${germline_result}/educational_traits/${NORMAL_ID}.educational_report.md" \
        "08_educational_traits_report.md"
    link_if_present "${pair_result}/neoantigen/${PAIR_ID}_neoantigen_peptides.fa" \
        "08a_neoantigen_peptides.fa"
    link_if_present "${pair_result}/neoantigen/${PAIR_ID}_neoantigen_manifest.tsv" \
        "08b_neoantigen_manifest.tsv"
    link_if_present "${pair_result}/neoantigen/${PAIR_ID}_hla_binding.tsv" \
        "08c_hla_binding.tsv"
    link_if_present "${pair_result}/web_delivery/${PAIR_ID}.report.json" \
        "09_patient_report.json"
    link_if_present "${pair_result}/web_delivery/${PAIR_ID}.report_variants.tsv" \
        "10_report_variants.tsv"
    link_if_present "${pair_result}/web_delivery/${PAIR_ID}.report.pdf" \
        "11_gaomei_wes_report.pdf"
    link_if_present "${pair_result}/web_delivery/manifest.json" \
        "12_delivery_manifest.json"
    link_if_present "${output}/configs/full_annotation_resources.json" \
        "13_full_annotation_resources.json"

    find "$final_dir" -maxdepth 1 -type l -printf '%f\t%l\n' | sort \
        > "${final_dir}/FINAL_OUTPUTS.txt"
    echo "Final outputs: ${final_dir}"
}

run_created_project() {
    local output="$1"
    cd "$output"
    bash run_pipeline.sh full
    collect_outputs "$output"
    date -Iseconds > "${output}/logs/FULL_PIPELINE_SUCCEEDED"
}

if [ "${1:-}" = "--execute-created" ]; then
    [ $# -eq 2 ] || fail "--execute-created requires OUT_DIR"
    run_created_project "$2"
    exit 0
fi

require_path "Pipeline source" "$PIPELINE_SOURCE"
require_path "Tumor FASTQ directory" "$TUMOR_FASTQ_SOURCE"
require_path "Normal FASTQ directory" "$NORMAL_FASTQ_SOURCE"
require_path "Reference FASTA" "$REFERENCE_GENOME"
require_path "Reference FASTA index" "${REFERENCE_GENOME}.fai"
require_path "Capture BED" "$INTERVAL_BED"
require_path "Main WES environment" "${ENV_ROOT}/big_wes_pipeline_env/bin/python3"

[ ! -e "$OUT_DIR" ] || fail "Output already exists; choose a new RUN_TAG or OUT_DIR: $OUT_DIR"
mkdir -p "$OUT_BASE"

echo "[1/5] Creating a fresh WES V3 full-annotation project"
bash "${PIPELINE_SOURCE}/scripts/create_wes_project.sh" \
    --mode tumor-normal \
    --tumor-fastq-source "$TUMOR_FASTQ_SOURCE" \
    --normal-fastq-source "$NORMAL_FASTQ_SOURCE" \
    --out-dir "$OUT_DIR" \
    --tumor-id "$TUMOR_ID" \
    --normal-id "$NORMAL_ID" \
    --project-name "${PAIR_ID}_V3_FULL_${PROFILE_CONTEXT}_${RUN_TAG}" \
    --copy-mode link \
    --reference-dir "$REFERENCE_DIR" \
    --reference-genome "$REFERENCE_GENOME" \
    --interval-bed "$INTERVAL_BED" \
    --conda-base "$CONDA_BASE" \
    --env-root "$ENV_ROOT" \
    --software-root "$SOFTWARE_ROOT" \
    --annotation-database-root "$DATABASE_ROOT" \
    --no-testdata

NORMAL_CONFIG="${OUT_DIR}/configs/${NORMAL_ID}.align.config.sh"
GERMLINE_CONFIG="${OUT_DIR}/configs/${NORMAL_ID}.germline.config.sh"
TUMOR_CONFIG="${OUT_DIR}/configs/${TUMOR_ID}.align.config.sh"
SOMATIC_CONFIG="${OUT_DIR}/configs/${PAIR_ID}.somatic.config.sh"

echo "[2/5] Applying patient and production-resource overrides"
for config in "$NORMAL_CONFIG" "$GERMLINE_CONFIG" "$TUMOR_CONFIG" "$SOMATIC_CONFIG"; do
    cat >> "$config" <<EOF

# Rerun resource overrides generated by $(basename "$0").
BWA_THREADS=${THREADS}
FASTP_THREADS=${THREADS}
SAMTOOLS_THREADS=$(( THREADS > 4 ? 4 : THREADS ))
GATK_THREADS=$(( THREADS > 4 ? 4 : THREADS ))
VEP_FORK=$(( THREADS > 4 ? 4 : THREADS ))
ANNOVAR_THREADS=$(( THREADS > 4 ? 4 : THREADS ))
MOSDEPTH_THREADS=$(( THREADS > 4 ? 4 : THREADS ))
EOF
done

cat >> "$NORMAL_CONFIG" <<EOF
RUN_HLA_TYPING=true
HLA_TYPING_REQUIRED=false
EOF

cat >> "$SOMATIC_CONFIG" <<EOF
REPORT_PATIENT_NAME="${PATIENT_NAME}"
REPORT_PATIENT_NO="${PATIENT_NO}"
RUN_CLINICAL_REPORT=true
RUN_CNV=true
RUN_MSI=true
RUN_NEOANTIGEN=true
RUN_HLA_BINDING=auto
EOF

echo "[3/5] Enabling the strict full-annotation profile"
bash "${PIPELINE_SOURCE}/scripts/apply_full_annotation_profile.sh" \
    --germline-config "$GERMLINE_CONFIG" \
    --somatic-config "$SOMATIC_CONFIG" \
    --reference-dir "$REFERENCE_DIR" \
    --database-root "$DATABASE_ROOT" \
    --software-root "$SOFTWARE_ROOT" \
    --dbnsfp-root "$DBNSFP_ROOT" \
    --oncokb-token-file "$ONCOKB_TOKEN_FILE" \
    --oncotree-code "$ONCOTREE_CODE" \
    --tumor-context-mode "$TUMOR_CONTEXT_MODE"

echo "[4/5] Checking all generated configs"
(cd "$OUT_DIR" && bash run_pipeline.sh check)

echo "[5/5] Starting the complete pipeline in background"
LOG_FILE="${OUT_DIR}/logs/full_pipeline_${RUN_TAG}.log"
nohup bash "$SCRIPT_SELF" --execute-created "$OUT_DIR" > "$LOG_FILE" 2>&1 < /dev/null &
PID=$!
echo "$PID" > "${OUT_DIR}/logs/full_pipeline.pid"

cat <<EOF

Submitted successfully.
  project: ${OUT_DIR}
  pid:     ${PID}
  log:     ${LOG_FILE}

Monitor:
  tail -f "${LOG_FILE}"

Check process:
  ps -fp ${PID}

After completion:
  ls -lh "${OUT_DIR}/final_outputs"
EOF
