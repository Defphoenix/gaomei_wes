#!/bin/bash
# Build germline candidate tables and a Chinese Markdown report.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${CONFIG_FILE:-${SCRIPT_DIR}/../config.sh}"
source "${CONFIG_FILE}"
source "${SCRIPT_DIR}/utils.sh"

main() {
    log_step "步骤7g: 胚系遗传病与遗传特征解释"

    if [ "${SKIP_GERMLINE_INTERPRETATION:-false}" = true ] || \
       [ "${RUN_GERMLINE_INTERPRETATION:-false}" = false ]; then
        log_warn "跳过胚系解释 (RUN_GERMLINE_INTERPRETATION=${RUN_GERMLINE_INTERPRETATION:-false})"
        return 0
    fi
    if [ "${CALLER_MODE:-}" != haplotypecaller ] && [ "${CALLER_MODE:-}" != hc ]; then
        log_warn "当前不是HaplotypeCaller模式，跳过胚系解释"
        return 0
    fi

    local annotations="${DIR_ANNOTATION}/${SAMPLE_ID}.annotations_wide.tsv"
    check_file "胚系统一注释总表" "${annotations}" || return 1
    check_file "ACMG SF v3.3基因表" "${GERMLINE_ACMG_SF_GENES}" || return 1
    check_file "ACMG SF双等位基因规则表" "${GERMLINE_ACMG_SF_BIALLELIC_GENES}" || return 1
    mkdir -p "${DIR_GERMLINE}"

    local args=(
        "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/germline_interpret.py"
        --annotations "${annotations}"
        --output-dir "${DIR_GERMLINE}"
        --sample "${SAMPLE_ID}"
        --pipeline-version "${PIPELINE_VERSION:-1.0.0}"
        --acmg-genes "${GERMLINE_ACMG_SF_GENES}"
        --acmg-biallelic-genes "${GERMLINE_ACMG_SF_BIALLELIC_GENES}"
        --traits "${GERMLINE_TRAITS_FILE}"
        --max-population-af "${GERMLINE_MAX_POPULATION_AF:-0.01}"
        --min-dp "${GERMLINE_MIN_DP:-10}"
        --min-gq "${GERMLINE_MIN_GQ:-20}"
        --min-alt-reads "${GERMLINE_MIN_ALT_READS:-3}"
        --min-het-ab "${GERMLINE_MIN_HET_ALLELE_BALANCE:-0.20}"
        --max-het-ab "${GERMLINE_MAX_HET_ALLELE_BALANCE:-0.80}"
    )
    [ -z "${GERMLINE_GENE_DISEASE_TSV:-}" ] || \
        args+=(--gene-disease "${GERMLINE_GENE_DISEASE_TSV}")
    [ "${GERMLINE_CONSENT_SECONDARY_FINDINGS:-false}" != true ] || \
        args+=(--secondary-findings-consent)
    [ "${GERMLINE_REPORT_VUS:-false}" != true ] || args+=(--report-vus)

    run_cmd "生成胚系遗传分析候选表和Markdown报告" "${args[@]}"

    if [ "${RUN_HEREDITARY_CANCER:-true}" = true ]; then
        check_file "ClinGen综合证据表" "${CLINGEN_CURATION_SUMMARY}" || return 1
        local cancer_args=(
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/hereditary_cancer_candidates.py"
            --germline-all "${DIR_GERMLINE}/${SAMPLE_ID}.germline_all.tsv"
            --clingen-summary "${CLINGEN_CURATION_SUMMARY}"
            --output-prefix "${DIR_GERMLINE}/${SAMPLE_ID}"
            --sample "${SAMPLE_ID}"
        )
        [ ! -f "${CLINGEN_EREPO:-}" ] || cancer_args+=(--clingen-erepo "${CLINGEN_EREPO}")
        [ ! -f "${OMIM_MIM2GENE:-}" ] || cancer_args+=(--mim2gene "${OMIM_MIM2GENE}")
        [ ! -f "${OMIM_GENEMAP2:-}" ] || cancer_args+=(--omim-genemap2 "${OMIM_GENEMAP2}")
        [ ! -f "${OMIM_MORBIDMAP:-}" ] || cancer_args+=(--omim-morbidmap "${OMIM_MORBIDMAP}")
        run_cmd "生成遗传性肿瘤综合征候选表" "${cancer_args[@]}"
        log_info "遗传肿瘤候选表: ${DIR_GERMLINE}/${SAMPLE_ID}.hereditary_cancer_candidates.tsv"
        log_info "高可信肿瘤疾病目录: ${DIR_GERMLINE}/${SAMPLE_ID}.hereditary_cancer_disease_catalog.tsv"
        log_info "患者肿瘤疾病匹配矩阵: ${DIR_GERMLINE}/${SAMPLE_ID}.hereditary_cancer_patient_matrix.tsv"
    fi

    local pgx_candidates="${DIR_GERMLINE}/${SAMPLE_ID}.pharmacogenomics.tsv"
    local clinpgx_clinical="${CLINPGX_CLINICAL_VARIANTS_ZIP:-${ANNOTATION_DATABASE_ROOT:-}/clinpgx/clinicalVariants.zip}"
    local clinpgx_variants="${CLINPGX_VARIANT_ANNOTATIONS_ZIP:-${ANNOTATION_DATABASE_ROOT:-}/clinpgx/variantAnnotations.zip}"
    local clinpgx_labels="${CLINPGX_DRUG_LABELS_ZIP:-${ANNOTATION_DATABASE_ROOT:-}/clinpgx/drugLabels.zip}"
    if [ "${RUN_CLINPGX_INTERPRETATION:-true}" = true ]; then
        check_file "ClinPGx药物候选表" "${pgx_candidates}" || return 1
        check_file "ClinPGx clinicalVariants" "${clinpgx_clinical}" || return 1
        check_file "ClinPGx variantAnnotations" "${clinpgx_variants}" || return 1
        check_file "ClinPGx drugLabels" "${clinpgx_labels}" || return 1
        run_cmd "生成ClinPGx患者级药效与毒性解释表" \
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/clinpgx_interpret.py" \
            --pharmacogenomics "${pgx_candidates}" \
            --clinical-variants "${clinpgx_clinical}" \
            --variant-annotations "${clinpgx_variants}" \
            --drug-labels "${clinpgx_labels}" \
            --output-prefix "${DIR_GERMLINE}/${SAMPLE_ID}" \
            --sample "${SAMPLE_ID}"
        log_info "ClinPGx患者汇总: ${DIR_GERMLINE}/${SAMPLE_ID}.clinpgx_patient_summary.tsv"
        log_info "ClinPGx证据明细: ${DIR_GERMLINE}/${SAMPLE_ID}.clinpgx_evidence.tsv"
        run_cmd "生成中文肿瘤药物药效与毒性分级表" \
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/summarize_clinpgx_drugs.py" \
            --patient-summary "${DIR_GERMLINE}/${SAMPLE_ID}.clinpgx_patient_summary.tsv" \
            --output-prefix "${DIR_GERMLINE}/${SAMPLE_ID}" \
            --sample "${SAMPLE_ID}"
        log_info "中文肿瘤药物分级表: ${DIR_GERMLINE}/${SAMPLE_ID}.clinpgx_oncology_drug_summary_zh.tsv"
    fi
    log_info "胚系Markdown报告: ${DIR_GERMLINE}/${SAMPLE_ID}.germline_report.md"
    log_warn "自动结果未经临床审核，不得直接作为诊断或患者正式报告"
}

main "$@"
