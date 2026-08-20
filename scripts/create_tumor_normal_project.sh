#!/bin/bash
# Generate a runnable tumor-normal WES project.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

TUMOR_FASTQ_SOURCE=""
NORMAL_FASTQ_SOURCE=""
OUT_DIR=""
TUMOR_ID=""
NORMAL_ID=""
PROJECT_NAME="wes_tumor_normal_project"
COPY_MODE="copy"
REFERENCE_DIR="${WES_REFERENCE_DIR:-${SOURCE_PROJECT_DIR}/reference}"
REFERENCE_GENOME=""
INTERVAL_BED=""
CONDA_BASE="${CONDA_BASE:-${HOME}/miniforge3}"
ENV_ROOT=""
SOFTWARE_ROOT="${WES_SOFTWARE_ROOT:-/PUBLIC/gomics/guofenghua/software/WES_pipline_software}"
ANNOTATION_DATABASE_ROOT="${WES_ANNOTATION_DATABASE_ROOT:-/PUBLIC/gomics/guofenghua/downloads/database}"
MAIN_ENV_PREFIX_OVERRIDE=""
VEP_ENV_PREFIX_OVERRIDE=""
SNPEFF_ENV_PREFIX_OVERRIDE=""
HLA_ENV_PREFIX_OVERRIDE=""
HLA_TYPING_ENV_PREFIX_OVERRIDE=""
CNV_ENV_PREFIX_OVERRIDE=""
SV_ENV_PREFIX_OVERRIDE=""
INCLUDE_TESTDATA=true

usage() {
    cat <<EOF
Usage: bash scripts/create_tumor_normal_project.sh --tumor-fastq-source DIR --normal-fastq-source DIR --out-dir DIR [options]

Required:
  --tumor-fastq-source DIR    Tumor paired FASTQ directory.
  --normal-fastq-source DIR   Matched normal paired FASTQ directory.
  --out-dir DIR               Target project directory.

Options:
  --tumor-id ID               Tumor sample ID. Default: inferred from tumor R1.
  --normal-id ID              Normal sample ID. Default: inferred from normal R1.
  --project-name NAME         Project name. Default: ${PROJECT_NAME}
  --copy-mode copy|link       Copy FASTQ or symlink. Default: ${COPY_MODE}
  --reference-dir DIR         Reference root. Default: ${REFERENCE_DIR}
  --reference-genome FA       Reference FASTA. Default: reference-dir/hg38/Homo_sapiens_assembly38.fasta
  --interval-bed BED          WES target BED.
  --conda-base DIR            Conda base path. Default: ${CONDA_BASE}
  --env-root DIR              Root containing all WES conda environment prefixes.
  --software-root DIR         Root containing annovar-current and netMHCpan-current.
  --annotation-database-root DIR  Root containing ClinVar, gnomAD, CIViC and other local databases.
  --main-env-prefix DIR       Full path to big_wes_pipeline_env. Overrides --env-root for main tools.
  --vep-env-prefix DIR        Full path to wes_vep_env. Overrides --env-root for VEP.
  --snpeff-env-prefix DIR     Full path to wes_snpeff_env. Overrides --env-root for SnpEff.
  --hla-env-prefix DIR        Full path to wes_hla_env. Overrides --env-root for HLA.
  --hla-typing-env-prefix DIR Full path to wes_hla_typing_env. Overrides --env-root.
  --cnv-env-prefix DIR        Full path to wes_cnv_env. Overrides --env-root for CNVkit.
  --sv-env-prefix DIR         Full path to wes_sv_env. Overrides --env-root for Manta.
  --no-testdata               Do not copy bundled testdata/demo FASTQ.
  -h, --help                  Show this help.
EOF
}

abs_path() {
    local path="$1"
    if [ -d "${path}" ]; then
        (cd "${path}" && pwd)
    else
        local dir base
        dir="$(dirname "${path}")"
        base="$(basename "${path}")"
        if [ ! -d "${dir}" ]; then
            echo "Parent directory not found for path: ${path}" >&2
            return 1
        fi
        echo "$(cd "${dir}" && pwd)/${base}"
    fi
}

require_dir() {
    local label="$1"
    local path="$2"
    if [ ! -d "${path}" ]; then
        echo "${label} directory not found: ${path}" >&2
        exit 1
    fi
}

require_file() {
    local label="$1"
    local path="$2"
    if [ ! -f "${path}" ]; then
        echo "${label} file not found: ${path}" >&2
        exit 1
    fi
}

find_r1() {
    local dir="$1"
    find "${dir}" -type f \( \
        -name '*_R1_*.fastq.gz' -o -name '*_R1.fastq.gz' -o -name '*_1.fastq.gz' -o \
        -name '*_R1_*.fq.gz' -o -name '*_R1.fq.gz' -o -name '*_1.fq.gz' \
    \) | sort | head -1
}

guess_r2() {
    local r1="$1"
    local candidate
    for candidate in \
        "${r1/_R1_/_R2_}" \
        "${r1/_R1./_R2.}" \
        "${r1/_R1/_R2}" \
        "${r1/_1.fastq.gz/_2.fastq.gz}" \
        "${r1/_1.fq.gz/_2.fq.gz}"; do
        if [ "${candidate}" != "${r1}" ] && [ -f "${candidate}" ]; then
            echo "${candidate}"
            return 0
        fi
    done
    return 1
}

infer_sample_id() {
    local r1_base="$1"
    r1_base="${r1_base%.fastq.gz}"
    r1_base="${r1_base%.fq.gz}"
    r1_base="${r1_base%%_R1_*}"
    r1_base="${r1_base%%_R1}"
    r1_base="${r1_base%%_1}"
    echo "${r1_base}"
}

copy_pipeline_code() {
    local target_pipeline="$1"
    mkdir -p "${target_pipeline}"

    if command -v rsync >/dev/null 2>&1; then
        local testdata_args=""
        if [ "${INCLUDE_TESTDATA}" != true ]; then
            testdata_args="--exclude testdata/"
        fi
        rsync -a \
            --exclude '.git/' \
            --exclude '.codex_backups/' \
            --exclude '.DS_Store' \
            --exclude 'audit/' \
            --exclude 'results/' \
            --exclude 'logs/' \
            --exclude 'cache/' \
            --exclude '.runtime/' \
            --exclude 'web/' \
            --exclude 'agent/' \
            --exclude 'tests/' \
            --exclude '__pycache__/' \
            --exclude '*.pyc' \
            --exclude 'tmp_*/' \
            ${testdata_args} \
            "${SOURCE_PROJECT_DIR}/" "${target_pipeline}/"
    else
        cp "${SOURCE_PROJECT_DIR}/run_pipeline.sh" "${target_pipeline}/"
        cp "${SOURCE_PROJECT_DIR}/config.sh" "${target_pipeline}/"
        cp "${SOURCE_PROJECT_DIR}/README.md" "${target_pipeline}/"
        [ ! -f "${SOURCE_PROJECT_DIR}/README_EN.md" ] || cp "${SOURCE_PROJECT_DIR}/README_EN.md" "${target_pipeline}/"
        cp "${SOURCE_PROJECT_DIR}"/*.yml "${target_pipeline}/"
        cp -R "${SOURCE_PROJECT_DIR}/scripts" "${target_pipeline}/"
        cp -R "${SOURCE_PROJECT_DIR}/docs" "${target_pipeline}/"
        if [ "${INCLUDE_TESTDATA}" = true ]; then
            cp -R "${SOURCE_PROJECT_DIR}/testdata" "${target_pipeline}/"
        fi
    fi
}

while [ $# -gt 0 ]; do
    case "$1" in
        --tumor-fastq-source) TUMOR_FASTQ_SOURCE="$2"; shift 2 ;;
        --normal-fastq-source) NORMAL_FASTQ_SOURCE="$2"; shift 2 ;;
        --out-dir) OUT_DIR="$2"; shift 2 ;;
        --tumor-id) TUMOR_ID="$2"; shift 2 ;;
        --normal-id) NORMAL_ID="$2"; shift 2 ;;
        --project-name) PROJECT_NAME="$2"; shift 2 ;;
        --copy-mode) COPY_MODE="$2"; shift 2 ;;
        --reference-dir) REFERENCE_DIR="$2"; shift 2 ;;
        --reference-genome) REFERENCE_GENOME="$2"; shift 2 ;;
        --interval-bed) INTERVAL_BED="$2"; shift 2 ;;
        --conda-base) CONDA_BASE="$2"; shift 2 ;;
        --env-root) ENV_ROOT="$2"; shift 2 ;;
        --software-root) SOFTWARE_ROOT="$2"; shift 2 ;;
        --annotation-database-root) ANNOTATION_DATABASE_ROOT="$2"; shift 2 ;;
        --main-env-prefix) MAIN_ENV_PREFIX_OVERRIDE="$2"; shift 2 ;;
        --vep-env-prefix) VEP_ENV_PREFIX_OVERRIDE="$2"; shift 2 ;;
        --snpeff-env-prefix) SNPEFF_ENV_PREFIX_OVERRIDE="$2"; shift 2 ;;
        --hla-env-prefix) HLA_ENV_PREFIX_OVERRIDE="$2"; shift 2 ;;
        --hla-typing-env-prefix) HLA_TYPING_ENV_PREFIX_OVERRIDE="$2"; shift 2 ;;
        --cnv-env-prefix) CNV_ENV_PREFIX_OVERRIDE="$2"; shift 2 ;;
        --sv-env-prefix) SV_ENV_PREFIX_OVERRIDE="$2"; shift 2 ;;
        --no-testdata) INCLUDE_TESTDATA=false; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
    esac
done

if [ -z "${TUMOR_FASTQ_SOURCE}" ] || [ -z "${NORMAL_FASTQ_SOURCE}" ] || [ -z "${OUT_DIR}" ]; then
    usage >&2
    exit 1
fi

if [ "${COPY_MODE}" != "copy" ] && [ "${COPY_MODE}" != "link" ]; then
    echo "--copy-mode must be copy or link" >&2
    exit 1
fi

TUMOR_FASTQ_SOURCE="$(abs_path "${TUMOR_FASTQ_SOURCE}")"
NORMAL_FASTQ_SOURCE="$(abs_path "${NORMAL_FASTQ_SOURCE}")"
OUT_DIR="$(mkdir -p "${OUT_DIR}" && abs_path "${OUT_DIR}")"
REFERENCE_DIR="$(abs_path "${REFERENCE_DIR}")"
require_dir "Tumor FASTQ source" "${TUMOR_FASTQ_SOURCE}"
require_dir "Normal FASTQ source" "${NORMAL_FASTQ_SOURCE}"
require_dir "Reference root" "${REFERENCE_DIR}"

if [ -z "${REFERENCE_GENOME}" ]; then
    REFERENCE_GENOME="${REFERENCE_DIR}/hg38/Homo_sapiens_assembly38.fasta"
else
    REFERENCE_GENOME="$(abs_path "${REFERENCE_GENOME}")"
fi
require_file "Reference genome" "${REFERENCE_GENOME}"
if [ -n "${INTERVAL_BED}" ]; then
    INTERVAL_BED="$(abs_path "${INTERVAL_BED}")"
    require_file "Interval BED" "${INTERVAL_BED}"
fi

TUMOR_R1="$(find_r1 "${TUMOR_FASTQ_SOURCE}")"
NORMAL_R1="$(find_r1 "${NORMAL_FASTQ_SOURCE}")"
[ -n "${TUMOR_R1}" ] || { echo "No tumor R1 FASTQ found: ${TUMOR_FASTQ_SOURCE}" >&2; exit 1; }
[ -n "${NORMAL_R1}" ] || { echo "No normal R1 FASTQ found: ${NORMAL_FASTQ_SOURCE}" >&2; exit 1; }
TUMOR_R2="$(guess_r2 "${TUMOR_R1}")"
NORMAL_R2="$(guess_r2 "${NORMAL_R1}")"

[ -n "${TUMOR_ID}" ] || TUMOR_ID="$(infer_sample_id "$(basename "${TUMOR_R1}")")"
[ -n "${NORMAL_ID}" ] || NORMAL_ID="$(infer_sample_id "$(basename "${NORMAL_R1}")")"

PAIR_ID="${TUMOR_ID}_vs_${NORMAL_ID}"
PIPELINE_DIR="${OUT_DIR}/pipeline"
CONFIG_DIR="${OUT_DIR}/configs"
TUMOR_DATA_DIR="${OUT_DIR}/data/${TUMOR_ID}"
NORMAL_DATA_DIR="${OUT_DIR}/data/${NORMAL_ID}"
TUMOR_RESULT_DIR="${OUT_DIR}/results/${TUMOR_ID}"
NORMAL_RESULT_DIR="${OUT_DIR}/results/${NORMAL_ID}"
GERMLINE_RESULT_DIR="${NORMAL_RESULT_DIR}/germline"
SOMATIC_RESULT_DIR="${OUT_DIR}/results/${PAIR_ID}"
mkdir -p "${CONFIG_DIR}" "${TUMOR_DATA_DIR}" "${NORMAL_DATA_DIR}" "${TUMOR_RESULT_DIR}" "${NORMAL_RESULT_DIR}" "${GERMLINE_RESULT_DIR}" "${SOMATIC_RESULT_DIR}" "${OUT_DIR}/logs"

copy_pipeline_code "${PIPELINE_DIR}"

TUMOR_TARGET_R1="${TUMOR_DATA_DIR}/${TUMOR_ID}_R1.fastq.gz"
TUMOR_TARGET_R2="${TUMOR_DATA_DIR}/${TUMOR_ID}_R2.fastq.gz"
NORMAL_TARGET_R1="${NORMAL_DATA_DIR}/${NORMAL_ID}_R1.fastq.gz"
NORMAL_TARGET_R2="${NORMAL_DATA_DIR}/${NORMAL_ID}_R2.fastq.gz"

if [ "${COPY_MODE}" = "link" ]; then
    ln -sf "${TUMOR_R1}" "${TUMOR_TARGET_R1}"
    ln -sf "${TUMOR_R2}" "${TUMOR_TARGET_R2}"
    ln -sf "${NORMAL_R1}" "${NORMAL_TARGET_R1}"
    ln -sf "${NORMAL_R2}" "${NORMAL_TARGET_R2}"
else
    cp "${TUMOR_R1}" "${TUMOR_TARGET_R1}"
    cp "${TUMOR_R2}" "${TUMOR_TARGET_R2}"
    cp "${NORMAL_R1}" "${NORMAL_TARGET_R1}"
    cp "${NORMAL_R2}" "${NORMAL_TARGET_R2}"
fi

if [ -n "${ENV_ROOT}" ]; then
    MAIN_ENV_PREFIX="${ENV_ROOT}/big_wes_pipeline_env"
    VEP_ENV_PREFIX="${ENV_ROOT}/wes_vep_env"
    SNPEFF_ENV_PREFIX="${ENV_ROOT}/wes_snpeff_env"
    HLA_ENV_PREFIX="${ENV_ROOT}/wes_hla_env"
    HLA_TYPING_ENV_PREFIX="${ENV_ROOT}/wes_hla_typing_env"
    CNV_ENV_PREFIX="${ENV_ROOT}/wes_cnv_env"
    SV_ENV_PREFIX="${ENV_ROOT}/wes_sv_env"
else
    MAIN_ENV_PREFIX="${CONDA_BASE}/envs/big_wes_pipeline_env"
    VEP_ENV_PREFIX="${OUT_DIR}/.conda_envs/wes_vep_env"
    SNPEFF_ENV_PREFIX="${OUT_DIR}/.conda_envs/wes_snpeff_env"
    HLA_ENV_PREFIX="${OUT_DIR}/.conda_envs/wes_hla_env"
    HLA_TYPING_ENV_PREFIX="${OUT_DIR}/.conda_envs/wes_hla_typing_env"
    CNV_ENV_PREFIX="${OUT_DIR}/.conda_envs/wes_cnv_env"
    SV_ENV_PREFIX="${OUT_DIR}/.conda_envs/wes_sv_env"
fi
MAIN_ENV_PREFIX="${MAIN_ENV_PREFIX_OVERRIDE:-${MAIN_ENV_PREFIX}}"
VEP_ENV_PREFIX="${VEP_ENV_PREFIX_OVERRIDE:-${VEP_ENV_PREFIX}}"
SNPEFF_ENV_PREFIX="${SNPEFF_ENV_PREFIX_OVERRIDE:-${SNPEFF_ENV_PREFIX}}"
HLA_ENV_PREFIX="${HLA_ENV_PREFIX_OVERRIDE:-${HLA_ENV_PREFIX}}"
HLA_TYPING_ENV_PREFIX="${HLA_TYPING_ENV_PREFIX_OVERRIDE:-${HLA_TYPING_ENV_PREFIX}}"
CNV_ENV_PREFIX="${CNV_ENV_PREFIX_OVERRIDE:-${CNV_ENV_PREFIX}}"
SV_ENV_PREFIX="${SV_ENV_PREFIX_OVERRIDE:-${SV_ENV_PREFIX}}"

MUTECT2_COMMON_VCF="${REFERENCE_DIR}/mutect2/small_exac_common_3.hg38.vcf.gz"
MUTECT2_AUX_REQUIRED=false
if [ -f "${MUTECT2_COMMON_VCF}" ] && { [ -f "${MUTECT2_COMMON_VCF}.tbi" ] || [ -f "${MUTECT2_COMMON_VCF}.idx" ]; }; then
    MUTECT2_AUX_REQUIRED=true
else
    echo "[WARN] Mutect2 contamination resource not found or unindexed: ${MUTECT2_COMMON_VCF}" >&2
    echo "       Project will retain orientation modeling but skip contamination estimation until configured." >&2
fi

MUTECT2_GERMLINE_VCF=""
for candidate in \
    "${REFERENCE_DIR}/mutect2/af-only-gnomad.hg38.vcf.gz" \
    "${REFERENCE_DIR}/mutect2/somatic-hg38_af-only-gnomad.hg38.vcf.gz"; do
    if [ -f "${candidate}" ] && { [ -f "${candidate}.tbi" ] || [ -f "${candidate}.idx" ]; }; then
        MUTECT2_GERMLINE_VCF="${candidate}"
        break
    fi
done
if [ -z "${MUTECT2_GERMLINE_VCF}" ]; then
    echo "[WARN] Mutect2 AF-only germline resource not found under ${REFERENCE_DIR}/mutect2" >&2
fi

MUTECT2_PON_VCF=""
for candidate in \
    "${REFERENCE_DIR}/mutect2/1000g_pon.hg38.vcf.gz" \
    "${REFERENCE_DIR}/mutect2/somatic-hg38_1000g_pon.hg38.vcf.gz"; do
    if [ -f "${candidate}" ] && { [ -f "${candidate}.tbi" ] || [ -f "${candidate}.idx" ]; }; then
        MUTECT2_PON_VCF="${candidate}"
        break
    fi
done
if [ -z "${MUTECT2_PON_VCF}" ]; then
    echo "[WARN] Mutect2 panel-of-normals not found under ${REFERENCE_DIR}/mutect2" >&2
fi

MSISENSOR_LIST=""
for candidate in \
    "${REFERENCE_DIR}/msi/hg38.capture.list" \
    "${REFERENCE_DIR}/msisensor/hg38.list"; do
    if [ -f "${candidate}" ]; then
        MSISENSOR_LIST="${candidate}"
        break
    fi
done
if [ -z "${MSISENSOR_LIST}" ]; then
    echo "[WARN] Capture-compatible MSIsensor list not found; MSI will produce a smoke result until configured." >&2
fi

TMB_CODING_BED="${REFERENCE_DIR}/tmb/effective_coding_regions.bed"
TMB_DENOMINATOR_VALIDATED=true
if [ ! -f "${TMB_CODING_BED}" ]; then
    TMB_CODING_BED="${INTERVAL_BED}"
    TMB_DENOMINATOR_VALIDATED=false
    echo "[WARN] Validated TMB coding BED not found: ${REFERENCE_DIR}/tmb/effective_coding_regions.bed" >&2
    echo "       Capture BED will be used as an unvalidated development denominator." >&2
fi

write_common_config() {
    local sample_id="$1"
    local sample_type="$2"
    local r1="$3"
    local r2="$4"
    local result_dir="$5"
    local config_file="$6"
    local run_hla_typing="false"
    if [ "${sample_type}" = "normal" ]; then
        run_hla_typing="auto"
    fi

    cat > "${config_file}" <<EOF
#!/bin/bash
# Auto-generated tumor-normal config.

PIPELINE_DIR="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")/../pipeline" && pwd)"
source "\${PIPELINE_DIR}/config.sh"

PROJECT_NAME="${PROJECT_NAME}"
PROJECT_DIR="\${PIPELINE_DIR}"
ANALYSIS_MODE="tumor_normal"
SAMPLE_ID="${sample_id}"
SAMPLE_TYPE="${sample_type}"

CONDA_BASE="${CONDA_BASE}"
MAIN_ENV_PREFIX="${MAIN_ENV_PREFIX}"
VEP_ENV_PREFIX="${VEP_ENV_PREFIX}"
SNPEFF_ENV_PREFIX="${SNPEFF_ENV_PREFIX}"
HLA_ENV_PREFIX="${HLA_ENV_PREFIX}"
HLA_TYPING_ENV_PREFIX="${HLA_TYPING_ENV_PREFIX}"
CNV_ENV_PREFIX="${CNV_ENV_PREFIX}"
SV_ENV_PREFIX="${SV_ENV_PREFIX}"
PIPELINE_EXTRA_PATHS="\${MAIN_ENV_PREFIX}/bin:\${VEP_ENV_PREFIX}/bin:\${HLA_ENV_PREFIX}/bin:\${HLA_TYPING_ENV_PREFIX}/bin:\${CNV_ENV_PREFIX}/bin:\${SV_ENV_PREFIX}/bin"
export PATH="\${PIPELINE_EXTRA_PATHS}:\${PATH}"
export VEP_ENV="\${VEP_ENV_PREFIX}"
export SNPEFF_ENV="\${SNPEFF_ENV_PREFIX}"
PIPELINE_JAVA_HOME="\${MAIN_ENV_PREFIX}"
export JAVA_HOME="\${PIPELINE_JAVA_HOME}"

RAW_DATA_DIR="$(dirname "${r1}")"
FASTQ_R1="${r1}"
FASTQ_R2="${r2}"

REFERENCE_DIR="${REFERENCE_DIR}"
REFERENCE_GENOME="${REFERENCE_GENOME}"
REFERENCE_DICT="${REFERENCE_GENOME%.fasta}.dict"
REFERENCE_BWA_INDEX="\${REFERENCE_GENOME}"
REFERENCE_GENOME_VERSION="hg38"
DBSNP_VCF="${REFERENCE_DIR}/dbsnp_146.hg38.vcf.gz"
DBSNP_VCF_INDEX="\${DBSNP_VCF}.tbi"
MILLS_VCF="${REFERENCE_DIR}/Mills_and_1000G_gold_standard.indels.hg38.vcf.gz"
KNOWN_INDELS_VCF="\${MILLS_VCF}"
THOUSAND_G_VCF="${REFERENCE_DIR}/1000G_phase1.snps.high_confidence.hg38.vcf.gz"
VEP_CACHE_DIR="${REFERENCE_DIR}/vep_cache"
ANNOVAR_HOME="${SOFTWARE_ROOT}/annovar-current"
ANNOVAR_DB_DIR="\${ANNOVAR_HOME}/humandb"
TOOL_ANNOVAR_TABLE="\${ANNOVAR_HOME}/table_annovar.pl"
ANNOVAR_PROTOCOL_CONFIG="\${ANNOVAR_DB_DIR}/annovar_protocols.env"
ANNOTATION_RESOURCE_REGISTRY="${REFERENCE_DIR}/annotation_resources.tsv"
ANNOTATION_DATABASE_ROOT="${ANNOTATION_DATABASE_ROOT}"
RUN_KNOWLEDGE_ANNOTATION=true
CIVIC_VCF="\${ANNOTATION_DATABASE_ROOT}/civic/01-Jul-2026-civic_accepted.vcf"
DGIDB_INTERACTIONS_TSV="\${ANNOTATION_DATABASE_ROOT}/dgidb/interactions.tsv"
CLINPGX_CLINICAL_VARIANTS_ZIP="\${ANNOTATION_DATABASE_ROOT}/clinpgx/clinicalVariants.zip"
MIM2GENE_TSV="\${ANNOTATION_DATABASE_ROOT}/mim2gene/mim2gene.txt"
RUN_DBNSFP_ANNOTATION=false
RUN_DBSCSNV_ANNOTATION=true
RUN_EXTERNAL_DBNSFP=false
EXTERNAL_DBNSFP_DATABASE=""
EXTERNAL_DBNSFP_INDEX=""
EXTERNAL_DBNSFP_SCHEMA=""
EXTERNAL_DBNSFP_TABIX="\${TOOL_TABIX:-tabix}"
ANNOTATION_STRICT_KEY_SET=true
ANNOTATION_MIN_DBSNFP_TRANSCRIPT_MATCH_RATE=0
ANNOTATION_REQUIRE_DBSNFP_TRANSCRIPT_SOURCE=false
ANNOTATION_MAX_MISSING_FRACTION=1
ONCOKB_REPORT_CANDIDATE_SOURCE="variant_interpretation"
ONCOKB_REQUIRE_SOMATIC_PASS=true
ONCOKB_ONCOTREE_CODE=""
RUN_ONCOKB=false
ONCOKB_API_BASE_URL="https://www.oncokb.org"
ONCOKB_API_TOKEN="\${ONCOKB_API_TOKEN:-}"
ONCOKB_API_TOKEN_FILE="\${ONCOKB_API_TOKEN_FILE:-}"
ONCOKB_CACHE_DIR=""
ONCOKB_TIMEOUT=60
ONCOKB_REQUEST_DELAY=0.2
ONCOKB_FAIL_ON_ERROR=false
ONCOKB_CA_BUNDLE=""
RUN_PGS_ANNOTATION=false
PGS_DATABASE_ROOT="\${ANNOTATION_DATABASE_ROOT}/PGS_database"
PGS_METADATA_SCORES="\${PGS_DATABASE_ROOT}/pgs_all_metadata_scores.csv"
PGS_PANEL_VERSION="educational-pgs-v1.0"
TOOL_NETMHCPAN="${SOFTWARE_ROOT}/netMHCpan-current/netMHCpan"
MUTECT2_COMMON_VARIANTS_VCF="${MUTECT2_COMMON_VCF}"
RUN_MUTECT2_ORIENTATION_MODEL=true
RUN_MUTECT2_CONTAMINATION=true
MUTECT2_REQUIRE_AUXILIARY="${MUTECT2_AUX_REQUIRED}"
MUTECT2_MAX_READS_PER_ALIGNMENT_START=50
MUTECT2_INTERVAL_PADDING=100
VEP_FASTA="\${REFERENCE_GENOME}"
NEOANTIGEN_ANNOVAR_TXT=""
NEOANTIGEN_PROTEIN_FASTA="${REFERENCE_DIR}/protein/protein.fa"
NEOANTIGEN_PEPTIDE_LENGTHS="8-15"
RUN_HLA_TYPING="${run_hla_typing}"
HLA_TYPING_REQUIRED=false
HLA_LA_GRAPH_DIR="${REFERENCE_DIR}/hla/PRG_MHC_GRCh38_withIMGT"
INTERVAL_FILE="${INTERVAL_BED}"
CNVKIT_TARGET_BED="${INTERVAL_BED}"
TMB_EFFECTIVE_CODING_BED="${TMB_CODING_BED}"
TMB_DENOMINATOR_VALIDATED="${TMB_DENOMINATOR_VALIDATED}"

RESULT_DIR="${result_dir}"
DIR_FASTQC="\${RESULT_DIR}/fastqc"
DIR_TRIMMED="\${RESULT_DIR}/trimmed"
DIR_ALIGNED="\${RESULT_DIR}/aligned"
DIR_POSTQC="\${RESULT_DIR}/post_align_qc"
DIR_BQSR="\${RESULT_DIR}/bqsr"
DIR_VARIANTS="\${RESULT_DIR}/variants"
DIR_ANNOTATION="\${RESULT_DIR}/annotation"
DIR_CNV="\${RESULT_DIR}/cnv"
DIR_SV="\${RESULT_DIR}/sv"
DIR_MSI="\${RESULT_DIR}/msi"
DIR_COVERAGE="\${RESULT_DIR}/coverage"
DIR_TMB="\${RESULT_DIR}/tmb"
DIR_NEOANTIGEN="\${RESULT_DIR}/neoantigen"
DIR_HLA_TYPING="\${RESULT_DIR}/hla_typing"
DIR_GERMLINE="\${RESULT_DIR}/germline_interpretation"
DIR_EDUCATIONAL="\${RESULT_DIR}/educational_traits"
DIR_SUMMARY="\${RESULT_DIR}/summary"
DIR_MULTIQC="\${RESULT_DIR}/multiqc"
DIR_LOGS="${OUT_DIR}/logs"

RUN_BQSR=true
RUN_SNPEFF=false
RUN_VEP=false
RUN_ANNOVAR=false
RUN_NEOANTIGEN=false
RUN_CNV=false
RUN_SV=false
RUN_MSI=false
RUN_COVERAGE=true
RUN_TMB=false
RUN_EDUCATIONAL_TRAITS=false

SKIP_BQSR=false
SKIP_VARIANT_CALLING=true
SKIP_VARIANT_FILTER=true
SKIP_SNPEFF=true
SKIP_VEP=true
SKIP_ANNOVAR=true
SKIP_NEOANTIGEN=true
SKIP_CNV=true
SKIP_SV=true
SKIP_MSI=true
SKIP_MULTIQC=true
SKIP_GERMLINE_INTERPRETATION=true
SKIP_EDUCATIONAL_TRAITS=true
MIN_DISK_GB=1
EOF
}

TUMOR_CONFIG="${CONFIG_DIR}/${TUMOR_ID}.align.config.sh"
NORMAL_CONFIG="${CONFIG_DIR}/${NORMAL_ID}.align.config.sh"
GERMLINE_CONFIG="${CONFIG_DIR}/${NORMAL_ID}.germline.config.sh"
SOMATIC_CONFIG="${CONFIG_DIR}/${PAIR_ID}.somatic.config.sh"
write_common_config "${TUMOR_ID}" "tumor" "${TUMOR_TARGET_R1}" "${TUMOR_TARGET_R2}" "${TUMOR_RESULT_DIR}" "${TUMOR_CONFIG}"
write_common_config "${NORMAL_ID}" "normal" "${NORMAL_TARGET_R1}" "${NORMAL_TARGET_R2}" "${NORMAL_RESULT_DIR}" "${NORMAL_CONFIG}"

cat > "${GERMLINE_CONFIG}" <<EOF
#!/bin/bash
# Auto-generated matched-normal germline config.

source "${NORMAL_CONFIG}"

ANALYSIS_MODE="germline"
SAMPLE_ID="${NORMAL_ID}"
SAMPLE_TYPE="germline"
GERMLINE_SAMPLE_ID="${NORMAL_ID}"
TUMOR_SAMPLE_ID="${NORMAL_ID}"
NORMAL_SAMPLE_ID=""
TUMOR_BAM=""

NORMAL_BQSR_BAM="${NORMAL_RESULT_DIR}/bqsr/${NORMAL_ID}.bqsr.bam"
NORMAL_DEDUP_BAM="${NORMAL_RESULT_DIR}/aligned/${NORMAL_ID}.dedup.bam"
if [ -s "\${NORMAL_BQSR_BAM}" ] && "\${TOOL_SAMTOOLS:-samtools}" quickcheck "\${NORMAL_BQSR_BAM}" >/dev/null 2>&1; then
    GERMLINE_INPUT_BAM="\${NORMAL_BQSR_BAM}"
else
    GERMLINE_INPUT_BAM="\${NORMAL_DEDUP_BAM}"
fi

RESULT_DIR="${GERMLINE_RESULT_DIR}"
DIR_FASTQC="\${RESULT_DIR}/fastqc"
DIR_TRIMMED="\${RESULT_DIR}/trimmed"
DIR_ALIGNED="\${RESULT_DIR}/aligned"
DIR_POSTQC="\${RESULT_DIR}/post_align_qc"
DIR_BQSR="\${RESULT_DIR}/bqsr"
DIR_VARIANTS="\${RESULT_DIR}/variants"
DIR_ANNOTATION="\${RESULT_DIR}/annotation"
DIR_CNV="\${RESULT_DIR}/cnv"
DIR_SV="\${RESULT_DIR}/sv"
DIR_MSI="\${RESULT_DIR}/msi"
DIR_COVERAGE="\${RESULT_DIR}/coverage"
DIR_TMB="\${RESULT_DIR}/tmb"
DIR_NEOANTIGEN="\${RESULT_DIR}/neoantigen"
DIR_HLA_TYPING="\${RESULT_DIR}/hla_typing"
DIR_GERMLINE="\${RESULT_DIR}/germline_interpretation"
DIR_EDUCATIONAL="\${RESULT_DIR}/educational_traits"
DIR_SUMMARY="\${RESULT_DIR}/summary"
DIR_MULTIQC="\${RESULT_DIR}/multiqc"

CALLER_MODE="haplotypecaller"
RUN_GERMLINE=true
GERMLINE_EMIT_GVCF=true
GERMLINE_INTERVAL_PADDING=20
GERMLINE_MIN_DP=10
GERMLINE_MIN_GQ=20
GERMLINE_MIN_ALT_READS=3
GERMLINE_MIN_HET_ALLELE_BALANCE=0.20
GERMLINE_MAX_HET_ALLELE_BALANCE=0.80

RUN_BQSR=false
RUN_SNPEFF=false
RUN_VEP=true
RUN_ANNOVAR=true
RUN_GERMLINE_INTERPRETATION=true
RUN_EDUCATIONAL_TRAITS=true
RUN_MANUAL_FILTER=false
RUN_NEOANTIGEN=false
RUN_HLA_TYPING=false
RUN_CNV=false
RUN_SV=false
RUN_MSI=false
RUN_COVERAGE=false
RUN_TMB=false

GERMLINE_ACMG_SF_GENES="\${PIPELINE_DIR}/resources/germline/acmg_sf_v3.3_genes.tsv"
GERMLINE_ACMG_SF_BIALLELIC_GENES="\${PIPELINE_DIR}/resources/germline/acmg_sf_v3.3_biallelic_genes.txt"
GERMLINE_TRAITS_FILE="\${PIPELINE_DIR}/resources/germline/educational_traits.tsv"
GERMLINE_GENE_DISEASE_TSV="${REFERENCE_DIR}/germline/gene_disease.tsv"
GERMLINE_CONSENT_SECONDARY_FINDINGS=false
GERMLINE_REPORT_VUS=false
GERMLINE_MAX_POPULATION_AF=0.01
EDUCATIONAL_TRAIT_INPUT_BAM="\${GERMLINE_INPUT_BAM}"
EDUCATIONAL_DIRECT_TRAITS="\${PIPELINE_DIR}/resources/germline/educational_traits.tsv"
EDUCATIONAL_PGS_LOCI="\${PIPELINE_DIR}/resources/germline/educational_pgs_loci_v1.tsv"
EDUCATIONAL_PGS_SCORES="\${PIPELINE_DIR}/resources/germline/educational_pgs_scores_v1.tsv"
EDUCATIONAL_TRAIT_MIN_DP=10
EDUCATIONAL_TRAIT_MIN_GQ=20
EDUCATIONAL_PGS_MIN_CALL_RATE=0.80

SKIP_FASTQC=true
SKIP_TRIM=true
SKIP_ALIGN=true
SKIP_SORT=true
SKIP_MARKDUP=true
SKIP_POSTQC=true
SKIP_BQSR=true
SKIP_VARIANT_CALLING=false
SKIP_VARIANT_FILTER=false
SKIP_SNPEFF=true
SKIP_VEP=false
SKIP_ANNOVAR=false
SKIP_GERMLINE_INTERPRETATION=false
SKIP_EDUCATIONAL_TRAITS=false
SKIP_MANUAL_FILTER=true
SKIP_NEOANTIGEN=true
SKIP_CNV=true
SKIP_SV=true
SKIP_MSI=true
SKIP_COVERAGE=true
SKIP_TMB=true
SKIP_SUMMARY=true
SKIP_MULTIQC=true
EOF

cat > "${SOMATIC_CONFIG}" <<EOF
#!/bin/bash
# Auto-generated tumor-normal somatic config.

PIPELINE_DIR="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")/../pipeline" && pwd)"
source "\${PIPELINE_DIR}/config.sh"

PROJECT_NAME="${PROJECT_NAME}"
PROJECT_DIR="\${PIPELINE_DIR}"
ANALYSIS_MODE="tumor_normal"
SAMPLE_ID="${PAIR_ID}"
SAMPLE_TYPE="tumor"
TUMOR_SAMPLE_ID="${TUMOR_ID}"
NORMAL_SAMPLE_ID="${NORMAL_ID}"

CONDA_BASE="${CONDA_BASE}"
MAIN_ENV_PREFIX="${MAIN_ENV_PREFIX}"
VEP_ENV_PREFIX="${VEP_ENV_PREFIX}"
SNPEFF_ENV_PREFIX="${SNPEFF_ENV_PREFIX}"
HLA_ENV_PREFIX="${HLA_ENV_PREFIX}"
HLA_TYPING_ENV_PREFIX="${HLA_TYPING_ENV_PREFIX}"
CNV_ENV_PREFIX="${CNV_ENV_PREFIX}"
SV_ENV_PREFIX="${SV_ENV_PREFIX}"
PIPELINE_EXTRA_PATHS="\${MAIN_ENV_PREFIX}/bin:\${VEP_ENV_PREFIX}/bin:\${HLA_ENV_PREFIX}/bin:\${HLA_TYPING_ENV_PREFIX}/bin:\${CNV_ENV_PREFIX}/bin:\${SV_ENV_PREFIX}/bin"
export PATH="\${PIPELINE_EXTRA_PATHS}:\${PATH}"
export VEP_ENV="\${VEP_ENV_PREFIX}"
export SNPEFF_ENV="\${SNPEFF_ENV_PREFIX}"
PIPELINE_JAVA_HOME="\${MAIN_ENV_PREFIX}"
export JAVA_HOME="\${PIPELINE_JAVA_HOME}"

TUMOR_BQSR_BAM="${TUMOR_RESULT_DIR}/bqsr/${TUMOR_ID}.bqsr.bam"
NORMAL_BQSR_BAM="${NORMAL_RESULT_DIR}/bqsr/${NORMAL_ID}.bqsr.bam"
TUMOR_DEDUP_BAM="${TUMOR_RESULT_DIR}/aligned/${TUMOR_ID}.dedup.bam"
NORMAL_DEDUP_BAM="${NORMAL_RESULT_DIR}/aligned/${NORMAL_ID}.dedup.bam"
if [ -s "\${TUMOR_BQSR_BAM}" ] && "\${TOOL_SAMTOOLS:-samtools}" quickcheck "\${TUMOR_BQSR_BAM}" >/dev/null 2>&1; then
    TUMOR_BAM="\${TUMOR_BQSR_BAM}"
else
    TUMOR_BAM="\${TUMOR_DEDUP_BAM}"
fi
if [ -s "\${NORMAL_BQSR_BAM}" ] && "\${TOOL_SAMTOOLS:-samtools}" quickcheck "\${NORMAL_BQSR_BAM}" >/dev/null 2>&1; then
    NORMAL_BAM="\${NORMAL_BQSR_BAM}"
else
    NORMAL_BAM="\${NORMAL_DEDUP_BAM}"
fi
FASTQ_R1="${TUMOR_TARGET_R1}"
FASTQ_R2="${TUMOR_TARGET_R2}"

REFERENCE_DIR="${REFERENCE_DIR}"
REFERENCE_GENOME="${REFERENCE_GENOME}"
REFERENCE_DICT="${REFERENCE_GENOME%.fasta}.dict"
REFERENCE_BWA_INDEX="\${REFERENCE_GENOME}"
REFERENCE_GENOME_VERSION="hg38"
DBSNP_VCF="${REFERENCE_DIR}/dbsnp_146.hg38.vcf.gz"
DBSNP_VCF_INDEX="\${DBSNP_VCF}.tbi"
MILLS_VCF="${REFERENCE_DIR}/Mills_and_1000G_gold_standard.indels.hg38.vcf.gz"
KNOWN_INDELS_VCF="\${MILLS_VCF}"
THOUSAND_G_VCF="${REFERENCE_DIR}/1000G_phase1.snps.high_confidence.hg38.vcf.gz"
GERMLINE_RESOURCE_VCF="${MUTECT2_GERMLINE_VCF}"
PANEL_OF_NORMALS="${MUTECT2_PON_VCF}"
VEP_CACHE_DIR="${REFERENCE_DIR}/vep_cache"
ANNOVAR_HOME="${SOFTWARE_ROOT}/annovar-current"
ANNOVAR_DB_DIR="\${ANNOVAR_HOME}/humandb"
TOOL_ANNOVAR_TABLE="\${ANNOVAR_HOME}/table_annovar.pl"
ANNOVAR_PROTOCOL_CONFIG="\${ANNOVAR_DB_DIR}/annovar_protocols.env"
ANNOTATION_RESOURCE_REGISTRY="${REFERENCE_DIR}/annotation_resources.tsv"
ANNOTATION_DATABASE_ROOT="${ANNOTATION_DATABASE_ROOT}"
RUN_KNOWLEDGE_ANNOTATION=true
CIVIC_VCF="\${ANNOTATION_DATABASE_ROOT}/civic/01-Jul-2026-civic_accepted.vcf"
DGIDB_INTERACTIONS_TSV="\${ANNOTATION_DATABASE_ROOT}/dgidb/interactions.tsv"
CLINPGX_CLINICAL_VARIANTS_ZIP="\${ANNOTATION_DATABASE_ROOT}/clinpgx/clinicalVariants.zip"
MIM2GENE_TSV="\${ANNOTATION_DATABASE_ROOT}/mim2gene/mim2gene.txt"
RUN_DBNSFP_ANNOTATION=false
RUN_DBSCSNV_ANNOTATION=true
RUN_EXTERNAL_DBNSFP=false
EXTERNAL_DBNSFP_DATABASE=""
EXTERNAL_DBNSFP_INDEX=""
EXTERNAL_DBNSFP_SCHEMA=""
EXTERNAL_DBNSFP_TABIX="\${TOOL_TABIX:-tabix}"
ANNOTATION_STRICT_KEY_SET=true
ANNOTATION_MIN_DBSNFP_TRANSCRIPT_MATCH_RATE=0
ANNOTATION_REQUIRE_DBSNFP_TRANSCRIPT_SOURCE=false
ANNOTATION_MAX_MISSING_FRACTION=1
ONCOKB_REPORT_CANDIDATE_SOURCE="variant_interpretation"
ONCOKB_REQUIRE_SOMATIC_PASS=true
ONCOKB_ONCOTREE_CODE=""
RUN_ONCOKB=false
ONCOKB_API_BASE_URL="https://www.oncokb.org"
ONCOKB_API_TOKEN="\${ONCOKB_API_TOKEN:-}"
ONCOKB_API_TOKEN_FILE="\${ONCOKB_API_TOKEN_FILE:-}"
ONCOKB_CACHE_DIR=""
ONCOKB_TIMEOUT=60
ONCOKB_REQUEST_DELAY=0.2
ONCOKB_FAIL_ON_ERROR=false
ONCOKB_CA_BUNDLE=""
RUN_PGS_ANNOTATION=false
PGS_DATABASE_ROOT="\${ANNOTATION_DATABASE_ROOT}/PGS_database"
PGS_METADATA_SCORES="\${PGS_DATABASE_ROOT}/pgs_all_metadata_scores.csv"
PGS_PANEL_VERSION="educational-pgs-v1.0"
TOOL_NETMHCPAN="${SOFTWARE_ROOT}/netMHCpan-current/netMHCpan"
MUTECT2_COMMON_VARIANTS_VCF="${MUTECT2_COMMON_VCF}"
RUN_MUTECT2_ORIENTATION_MODEL=true
RUN_MUTECT2_CONTAMINATION=true
MUTECT2_REQUIRE_AUXILIARY="${MUTECT2_AUX_REQUIRED}"
MUTECT2_MAX_READS_PER_ALIGNMENT_START=50
MUTECT2_INTERVAL_PADDING=100
VEP_FASTA="\${REFERENCE_GENOME}"
MANUAL_FILTER_MIN_TLOD=6.3
MANUAL_FILTER_MIN_TUMOR_DP=20
MANUAL_FILTER_MIN_TUMOR_ALT_READS=5
MANUAL_FILTER_MIN_TUMOR_AF=0.02
MANUAL_FILTER_MIN_NORMAL_DP=20
MANUAL_FILTER_MAX_NORMAL_ALT_READS=2
MANUAL_FILTER_MAX_NORMAL_AF=0.02
MANUAL_FILTER_MAX_POPULATION_AF=0.001
MANUAL_FILTER_POPULATION_AF_FIELDS="MAX_AF,gnomADe_AF,gnomADg_AF,AF"
NEOANTIGEN_ANNOVAR_TXT=""
NEOANTIGEN_PROTEIN_FASTA="${REFERENCE_DIR}/protein/protein.fa"
NEOANTIGEN_PEPTIDE_LENGTHS="8-15"
RUN_HLA_TYPING=false
HLA_LA_GRAPH_DIR="${REFERENCE_DIR}/hla/PRG_MHC_GRCh38_withIMGT"
HLA_TYPING_ALLELES_FILE="${NORMAL_RESULT_DIR}/hla_typing/${NORMAL_ID}_hla_binding_alleles.txt"
MSISENSOR2_LIST="${MSISENSOR_LIST}"
MSISENSOR_SCAN_REFERENCE=false
MSI_SMOKE_TEST=true
INTERVAL_FILE="${INTERVAL_BED}"
CNVKIT_TARGET_BED="${INTERVAL_BED}"
CNV_METHOD="auto"
CNV_REQUIRE_REFERENCE=false
RUN_BEDTOOLS_COVERAGE=false
RUN_BEDTOOLS_MULTICOV=false
TMB_EFFECTIVE_CODING_BED="${TMB_CODING_BED}"
TMB_DENOMINATOR_VALIDATED="${TMB_DENOMINATOR_VALIDATED}"

RESULT_DIR="${SOMATIC_RESULT_DIR}"
DIR_FASTQC="\${RESULT_DIR}/fastqc"
DIR_TRIMMED="\${RESULT_DIR}/trimmed"
DIR_ALIGNED="\${RESULT_DIR}/aligned"
DIR_POSTQC="\${RESULT_DIR}/post_align_qc"
DIR_BQSR="\${RESULT_DIR}/bqsr"
DIR_VARIANTS="\${RESULT_DIR}/variants"
DIR_ANNOTATION="\${RESULT_DIR}/annotation"
DIR_CNV="\${RESULT_DIR}/cnv"
DIR_SV="\${RESULT_DIR}/sv"
DIR_MSI="\${RESULT_DIR}/msi"
DIR_COVERAGE="\${RESULT_DIR}/coverage"
DIR_TMB="\${RESULT_DIR}/tmb"
DIR_NEOANTIGEN="\${RESULT_DIR}/neoantigen"
DIR_HLA_TYPING="\${RESULT_DIR}/hla_typing"
DIR_GERMLINE="\${RESULT_DIR}/germline_interpretation"
DIR_EDUCATIONAL="\${RESULT_DIR}/educational_traits"
DIR_SUMMARY="\${RESULT_DIR}/summary"
DIR_MULTIQC="\${RESULT_DIR}/multiqc"
DIR_LOGS="${OUT_DIR}/logs"

CALLER_MODE="mutect2"
RUN_BQSR=false
RUN_SNPEFF=false
RUN_VEP=true
RUN_ANNOVAR=true
RUN_MANUAL_FILTER=true
RUN_NEOANTIGEN=true
RUN_HLA_BINDING="auto"
HLA_BINDING_TOOL="both"
RUN_CNV=true
RUN_SV=false
RUN_MSI=true
RUN_COVERAGE=true
RUN_TMB=true
RUN_GERMLINE_INTERPRETATION=false
GERMLINE_REPORT_MD="${GERMLINE_RESULT_DIR}/germline_interpretation/${NORMAL_ID}.germline_report.md"
GERMLINE_SUMMARY_JSON="${GERMLINE_RESULT_DIR}/germline_interpretation/${NORMAL_ID}.germline_summary.json"
EDUCATIONAL_SUMMARY_JSON="${GERMLINE_RESULT_DIR}/educational_traits/${NORMAL_ID}.educational_summary.json"
EDUCATIONAL_REPORT_MD="${GERMLINE_RESULT_DIR}/educational_traits/${NORMAL_ID}.educational_report.md"
RUN_EDUCATIONAL_TRAITS=false

# 患者级临床PDF、网页数据包和IGV小BAM。患者信息可在运行前填写。
RUN_CLINICAL_REPORT=true
CLINICAL_REPORT_REQUIRED=false
REPORT_PROJECT_DIR="${OUT_DIR}"
REPORT_VARIANT_TABLE=""
REPORT_PATIENT_NAME=""
REPORT_PATIENT_NO=""
REPORT_FLANK=500
REPORT_PYTHON="${MAIN_ENV_PREFIX}/bin/python"

SKIP_FASTQC=true
SKIP_TRIM=true
SKIP_ALIGN=true
SKIP_SORT=true
SKIP_MARKDUP=true
SKIP_POSTQC=true
SKIP_BQSR=true
SKIP_VARIANT_CALLING=false
SKIP_VARIANT_FILTER=false
SKIP_SNPEFF=true
SKIP_VEP=false
SKIP_ANNOVAR=false
SKIP_MANUAL_FILTER=false
SKIP_NEOANTIGEN=false
SKIP_CNV=false
SKIP_SV=true
SKIP_MSI=false
SKIP_COVERAGE=false
SKIP_MULTIQC=true
SKIP_GERMLINE_INTERPRETATION=true
SKIP_EDUCATIONAL_TRAITS=true
MIN_DISK_GB=1
EOF

RUNNER="${OUT_DIR}/run_${PAIR_ID}.sh"
cat > "${RUNNER}" <<EOF
#!/bin/bash
set -euo pipefail
cd "${PIPELINE_DIR}"

usage() {
    cat <<USAGE
Usage: bash \$(basename "\$0") [all|all-core|normal|germline|normal5|tumor|tumor5|somatic|somatic-core|from-normal5|from-tumor|from-tumor5|from-somatic|from-somatic-core]

  all            Run normal alignment, germline analysis, tumor alignment, then full somatic steps.
  all-core       Run normal alignment, tumor alignment, then core somatic steps.
  normal         Run normal preprocessing only: steps 1-5d; no variant calling.
  germline       Call, annotate and interpret germline variants from matched normal.
  normal5        Re-run normal step 5 only.
  tumor          Run tumor preprocessing only: steps 1-5d; no variant calling.
  tumor5         Re-run tumor step 5 only.
  somatic        Run full somatic steps only: Mutect2/filter/VEP/manual-filter/neoantigen/CNV/MSI/coverage/TMB/summary.
  somatic-core   Run core somatic steps only: Mutect2/filter/coverage.
  from-normal5   Re-run normal step 5, then tumor alignment and full somatic steps.
  from-tumor     Run tumor alignment and full somatic steps.
  from-tumor5    Re-run tumor step 5, then full somatic steps.
  from-somatic   Same as somatic.
  from-somatic-core Same as somatic-core.
USAGE
}

run_normal_all() {
    echo "[1/4] Normal FASTQ-to-BQSR preprocessing and HLA typing: ${NORMAL_ID}"
    echo "      Somatic calling remains reserved for the paired stage."
    bash run_pipeline.sh --config "${NORMAL_CONFIG}" through 5d
}

run_germline() {
    echo "[2/4] Matched-normal germline analysis: ${NORMAL_ID}"
    bash run_pipeline.sh --config "${GERMLINE_CONFIG}" check
    bash run_pipeline.sh --config "${GERMLINE_CONFIG}" step 6
    bash run_pipeline.sh --config "${GERMLINE_CONFIG}" step 7
    bash run_pipeline.sh --config "${GERMLINE_CONFIG}" step 7c
    bash run_pipeline.sh --config "${GERMLINE_CONFIG}" step 7f
    bash run_pipeline.sh --config "${GERMLINE_CONFIG}" step 7g
    bash run_pipeline.sh --config "${GERMLINE_CONFIG}" step 7h
}

run_normal_step5() {
    echo "[resume] Normal step 5: ${NORMAL_ID}"
    bash run_pipeline.sh --config "${NORMAL_CONFIG}" step 5
}

run_tumor_all() {
    echo "[3/4] Tumor FASTQ-to-BQSR preprocessing: ${TUMOR_ID}"
    echo "      Variant calling is reserved for the paired somatic stage."
    bash run_pipeline.sh --config "${TUMOR_CONFIG}" through 5d
}

run_tumor_step5() {
    echo "[resume] Tumor step 5: ${TUMOR_ID}"
    bash run_pipeline.sh --config "${TUMOR_CONFIG}" step 5
}

run_somatic() {
    echo "[4/4] Full somatic analysis: ${PAIR_ID}"
    bash run_pipeline.sh --config "${SOMATIC_CONFIG}" from 6
}

run_somatic_core() {
    echo "[3/3] Core somatic analysis: ${PAIR_ID}"
    bash run_pipeline.sh --config "${SOMATIC_CONFIG}" check
    bash run_pipeline.sh --config "${SOMATIC_CONFIG}" step 6
    bash run_pipeline.sh --config "${SOMATIC_CONFIG}" step 7
    bash run_pipeline.sh --config "${SOMATIC_CONFIG}" step 11
}

case "\${1:-all}" in
    all)
        run_normal_all
        run_germline
        run_tumor_all
        run_somatic
        ;;
    all-core)
        run_normal_all
        run_tumor_all
        run_somatic_core
        ;;
    normal)
        run_normal_all
        ;;
    germline)
        run_germline
        ;;
    normal5)
        run_normal_step5
        ;;
    tumor)
        run_tumor_all
        ;;
    tumor5)
        run_tumor_step5
        ;;
    somatic|from-somatic)
        run_somatic
        ;;
    somatic-core|from-somatic-core)
        run_somatic_core
        ;;
    from-normal5)
        run_normal_step5
        run_germline
        run_tumor_all
        run_somatic
        ;;
    from-tumor)
        run_tumor_all
        run_somatic
        ;;
    from-tumor5)
        run_tumor_step5
        run_somatic
        ;;
    --help|-h|help)
        usage
        ;;
    *)
        echo "Unknown mode: \$1" >&2
        usage >&2
        exit 1
        ;;
esac
EOF
chmod +x "${RUNNER}"

PROJECT_RUNNER="${OUT_DIR}/run_pipeline.sh"
cat > "${PROJECT_RUNNER}" <<EOF
#!/bin/bash
set -euo pipefail

PROJECT_DIR="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")" && pwd)"
PIPELINE_DIR="${PIPELINE_DIR}"
NORMAL_CONFIG="${NORMAL_CONFIG}"
GERMLINE_CONFIG="${GERMLINE_CONFIG}"
TUMOR_CONFIG="${TUMOR_CONFIG}"
SOMATIC_CONFIG="${SOMATIC_CONFIG}"
PAIR_RUNNER="${RUNNER}"

usage() {
    cat <<USAGE
Usage: bash run_pipeline.sh [all-core|all|full|normal|germline|tumor|somatic-core|somatic|check|status|list|step ROLE N|through ROLE N|from ROLE N]

Default:
  bash run_pipeline.sh              Run full: normal + germline + tumor + paired somatic analysis.

Project modes:
  all-core                          Run normal, tumor, then core somatic analysis.
  all | full                        Run normal, tumor, then full somatic analysis.
  normal                            Run normal FASTQ to BQSR/HLA only; no variant calling.
  germline                          Run matched-normal germline calling and interpretation.
  tumor                             Run tumor FASTQ to BQSR only; no variant calling.
  somatic-core                      Run Mutect2/filter/coverage only.
  somatic                           Run full somatic analysis only.

Debug modes:
  check                             Check normal, germline, tumor and somatic configs.
  status [ROLE]                     Show status for normal/germline/tumor/somatic.
  list                              List internal pipeline steps.
  step normal 4                     Run one normal step.
  step germline 7g                  Rebuild germline interpretation/report only.
  step germline 7h                  Rebuild educational-locus genotypes and report only.
  step tumor 5                      Run one tumor step.
  step somatic 6                    Run one somatic step.
  through normal 5d                Run normal preprocessing through HLA typing.
  from normal 4                     Continue normal from step 4.
  from tumor 4                      Continue tumor from step 4.
  from somatic 6                    Continue somatic from step 6.
USAGE
}

config_for_role() {
    case "\$1" in
        normal) echo "\${NORMAL_CONFIG}" ;;
        germline) echo "\${GERMLINE_CONFIG}" ;;
        tumor) echo "\${TUMOR_CONFIG}" ;;
        somatic|pair) echo "\${SOMATIC_CONFIG}" ;;
        *) echo "Unknown role: \$1" >&2; return 1 ;;
    esac
}

run_internal() {
    local config="\$1"
    shift
    (cd "\${PIPELINE_DIR}" && bash run_pipeline.sh --config "\${config}" "\$@")
}

case "\${1:-all}" in
    all-core|core)
        bash "\${PAIR_RUNNER}" all-core
        ;;
    all|full)
        bash "\${PAIR_RUNNER}" all
        ;;
    normal|germline|tumor|somatic|somatic-core)
        bash "\${PAIR_RUNNER}" "\$1"
        ;;
    check)
        run_internal "\${NORMAL_CONFIG}" check
        run_internal "\${GERMLINE_CONFIG}" check
        run_internal "\${TUMOR_CONFIG}" check
        run_internal "\${SOMATIC_CONFIG}" check
        ;;
    status)
        role="\${2:-somatic}"
        config="\$(config_for_role "\${role}")"
        run_internal "\${config}" status
        ;;
    list)
        run_internal "\${SOMATIC_CONFIG}" list
        ;;
    step|through|from)
        action="\$1"
        role="\${2:-}"
        step_id="\${3:-}"
        if [ -z "\${role}" ] || [ -z "\${step_id}" ]; then
            usage >&2
            exit 1
        fi
        config="\$(config_for_role "\${role}")"
        run_internal "\${config}" "\${action}" "\${step_id}"
        ;;
    --help|-h|help)
        usage
        ;;
    *)
        echo "Unknown mode: \$1" >&2
        usage >&2
        exit 1
        ;;
esac
EOF
chmod +x "${PROJECT_RUNNER}"

cat > "${OUT_DIR}/README_RUN_${PAIR_ID}.md" <<EOF
# ${PAIR_ID} tumor-normal WES run

- Tumor config: ${TUMOR_CONFIG}
- Normal config: ${NORMAL_CONFIG}
- Germline config: ${GERMLINE_CONFIG}
- Somatic config: ${SOMATIC_CONFIG}
- Runner: ${RUNNER}
- Project runner: ${PROJECT_RUNNER}

Run:

\`\`\`bash
cd "${OUT_DIR}"
bash run_pipeline.sh
\`\`\`

Execution model:

\`\`\`text
normal FASTQ -> normal BQSR BAM -> HLA typing + germline gVCF/VCF/annotation
tumor FASTQ  -> tumor BQSR BAM
normal BQSR BAM + tumor BQSR BAM -> one paired Mutect2/somatic analysis
\`\`\`

The tumor preprocessing stage does not create an independent tumor-only VCF.
The matched normal has a separate HaplotypeCaller germline branch, while
somatic calling is still performed once with both BAMs.

Core test run:

\`\`\`bash
cd "${OUT_DIR}"
bash run_pipeline.sh all-core
\`\`\`

Full somatic run:

\`\`\`bash
cd "${OUT_DIR}"
bash run_pipeline.sh full
\`\`\`

Single-step debug:

\`\`\`bash
cd "${OUT_DIR}"
bash run_pipeline.sh step normal 4
bash run_pipeline.sh germline
bash run_pipeline.sh step tumor 5
bash run_pipeline.sh step somatic 6
\`\`\`

Somatic outputs:

\`\`\`text
${SOMATIC_RESULT_DIR}/variants/${PAIR_ID}.mutect2.filtered.vcf.gz
${SOMATIC_RESULT_DIR}/variants/${PAIR_ID}.mutect2.pass.vcf.gz
${SOMATIC_RESULT_DIR}/annotation/${PAIR_ID}.vep.vcf.gz
${SOMATIC_RESULT_DIR}/annotation/${PAIR_ID}.vep.manual_filtered.vcf.gz
${SOMATIC_RESULT_DIR}/annotation/${PAIR_ID}.vep.manual_filter_audit.tsv
\`\`\`

Germline outputs:

\`\`\`text
${GERMLINE_RESULT_DIR}/variants/${NORMAL_ID}.raw.g.vcf.gz
${GERMLINE_RESULT_DIR}/variants/${NORMAL_ID}.pass.vcf.gz
${GERMLINE_RESULT_DIR}/annotation/${NORMAL_ID}.annotations_wide.tsv
${GERMLINE_RESULT_DIR}/germline_interpretation/${NORMAL_ID}.germline_report.md
${GERMLINE_RESULT_DIR}/educational_traits/${NORMAL_ID}.educational_summary.json
${GERMLINE_RESULT_DIR}/educational_traits/${NORMAL_ID}.educational_report.md
\`\`\`
EOF

echo "Tumor-normal project generated:"
echo "  out_dir: ${OUT_DIR}"
echo "  pair: ${PAIR_ID}"
echo "  tumor_config: ${TUMOR_CONFIG}"
echo "  normal_config: ${NORMAL_CONFIG}"
echo "  germline_config: ${GERMLINE_CONFIG}"
echo "  somatic_config: ${SOMATIC_CONFIG}"
echo "  runner: ${RUNNER}"
echo "  project_runner: ${PROJECT_RUNNER}"
