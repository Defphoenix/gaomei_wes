#!/bin/bash
# Active genotyping for curated educational loci and small PGS panels.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${CONFIG_FILE:-${SCRIPT_DIR}/../config.sh}"
source "${CONFIG_FILE}"
source "${SCRIPT_DIR}/utils.sh"

main() {
    log_step "步骤7h: 遗传特征科普与小型PGS主动分型"

    if [ "${SKIP_EDUCATIONAL_TRAITS:-false}" = true ] || \
       [ "${RUN_EDUCATIONAL_TRAITS:-false}" = false ]; then
        log_warn "跳过遗传特征科普 (RUN_EDUCATIONAL_TRAITS=${RUN_EDUCATIONAL_TRAITS:-false})"
        return 0
    fi
    if [ "${CALLER_MODE:-}" != haplotypecaller ] && [ "${CALLER_MODE:-}" != hc ]; then
        log_warn "当前不是HaplotypeCaller模式，跳过遗传特征科普主动分型"
        return 0
    fi

    local input_bam="${EDUCATIONAL_TRAIT_INPUT_BAM:-${GERMLINE_INPUT_BAM:-}}"
    if [ -z "${input_bam}" ] || ! bam_is_complete "${input_bam}"; then
        log_error "遗传特征科普需要完整的normal BAM: ${input_bam:-未配置}"
        return 1
    fi
    if [ ! -f "${input_bam}.bai" ]; then
        run_cmd "为遗传特征输入BAM创建索引" \
            "${TOOL_SAMTOOLS}" index "${input_bam}"
    fi

    check_file "遗传特征输入BAM" "${input_bam}" || return 1
    check_file "参考基因组" "${REFERENCE_GENOME}" || return 1
    check_file "参考基因组FAI" "${REFERENCE_GENOME}.fai" || return 1
    check_file "单位点科普资源" "${EDUCATIONAL_DIRECT_TRAITS}" || return 1

    local pgs_loci="${EDUCATIONAL_PGS_LOCI}"
    local pgs_scores="${EDUCATIONAL_PGS_SCORES}"
    if [ "${RUN_PGS_ANNOTATION:-false}" = true ]; then
        if [ ! -d "${PGS_DATABASE_ROOT}" ]; then
            log_error "未找到PGS Catalog数据库目录: ${PGS_DATABASE_ROOT}"
            return 1
        fi
        check_file "PGS Catalog评分元数据" "${PGS_METADATA_SCORES}" || return 1
        local pgs_panel_dir="${DIR_EDUCATIONAL}/pgs_panel"
        mkdir -p "${pgs_panel_dir}"
        run_cmd "从PGS Catalog生成可审计的GRCh38教育性面板" \
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/build_educational_pgs_panel.py" \
            --scores-root "${PGS_DATABASE_ROOT}/scores" \
            --metadata-scores "${PGS_METADATA_SCORES}" \
            --output-dir "${pgs_panel_dir}" \
            --panel-version "${PGS_PANEL_VERSION:-educational-pgs-v1.0}"
        pgs_loci="${pgs_panel_dir}/educational_pgs_loci_v1.tsv"
        pgs_scores="${pgs_panel_dir}/educational_pgs_scores_v1.tsv"
    fi
    check_file "PGS位点资源" "${pgs_loci}" || return 1
    check_file "PGS评分定义" "${pgs_scores}" || return 1
    mkdir -p "${DIR_EDUCATIONAL}"

    local targets="${DIR_EDUCATIONAL}/${SAMPLE_ID}.educational_targets.bed"
    local raw_gvcf="${DIR_EDUCATIONAL}/${SAMPLE_ID}.educational.raw.g.vcf.gz"
    local genotyped_vcf="${DIR_EDUCATIONAL}/${SAMPLE_ID}.educational.genotyped.vcf.gz"

    run_cmd "生成遗传特征目标位点BED" \
        "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/educational_traits_from_vcf.py" targets \
        --direct-traits "${EDUCATIONAL_DIRECT_TRAITS}" \
        --pgs-loci "${pgs_loci}" \
        --reference-fai "${REFERENCE_GENOME}.fai" \
        --output-bed "${targets}"

    run_cmd "HaplotypeCaller遗传特征目标位点gVCF" \
        "${TOOL_GATK} --java-options \"-Xmx${GATK_JAVA_MEM}\" HaplotypeCaller" \
        -R "${REFERENCE_GENOME}" \
        -I "${input_bam}" \
        -O "${raw_gvcf}" \
        -ERC GVCF \
        -L "${targets}" \
        --interval-padding 0 \
        --native-pair-hmm-threads "${GATK_THREADS}"

    run_cmd "GenotypeGVCFs输出目标位点基因型" \
        "${TOOL_GATK} --java-options \"-Xmx${GATK_JAVA_MEM}\" GenotypeGVCFs" \
        -R "${REFERENCE_GENOME}" \
        -V "${raw_gvcf}" \
        -O "${genotyped_vcf}" \
        -L "${targets}" \
        --include-non-variant-sites true

    run_cmd "计算单位点科普和小型PGS原始分" \
        "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/educational_traits_from_vcf.py" score \
        --vcf "${genotyped_vcf}" \
        --direct-traits "${EDUCATIONAL_DIRECT_TRAITS}" \
        --pgs-loci "${pgs_loci}" \
        --pgs-scores "${pgs_scores}" \
        --output-dir "${DIR_EDUCATIONAL}" \
        --sample "${SAMPLE_ID}" \
        --min-dp "${EDUCATIONAL_TRAIT_MIN_DP:-10}" \
        --min-gq "${EDUCATIONAL_TRAIT_MIN_GQ:-20}" \
        --min-score-call-rate "${EDUCATIONAL_PGS_MIN_CALL_RATE:-0.80}"

    log_info "遗传特征科普完成: ${DIR_EDUCATIONAL}/${SAMPLE_ID}.educational_report.md"
    log_warn "科普和PGS结果不构成医学诊断、处方、营养或生活方式建议"
}

main "$@"
