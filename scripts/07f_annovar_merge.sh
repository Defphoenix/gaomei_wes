#!/bin/bash
# Run ANNOVAR on the same PASS VCF as VEP, then create one source-prefixed table.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${CONFIG_FILE:-${SCRIPT_DIR}/../config.sh}"
source "${CONFIG_FILE}"
source "${SCRIPT_DIR}/utils.sh"

resolve_input_vcf() {
    if [ -n "${ANNOVAR_INPUT_VCF:-}" ]; then
        printf "%s\n" "${ANNOVAR_INPUT_VCF}"
    elif [ "${CALLER_MODE:-}" = haplotypecaller ] || [ "${CALLER_MODE:-}" = hc ]; then
        printf "%s\n" "${DIR_VARIANTS}/${SAMPLE_ID}.pass.vcf.gz"
    else
        printf "%s\n" "${DIR_VARIANTS}/${SAMPLE_ID}.mutect2.pass.vcf.gz"
    fi
}

database_exists() {
    local protocol="$1"
    [ -f "${ANNOVAR_DB_DIR}/${ANNOVAR_BUILDVER}_${protocol}.txt" ] || \
    [ -f "${ANNOVAR_DB_DIR}/${ANNOVAR_BUILDVER}_${protocol}.txt.gz" ]
}

append_protocol_if_available() {
    local candidate="$1"
    local operation="$2"
    local existing
    IFS=',' read -r -a existing <<< "${protocols}"
    local item
    for item in "${existing[@]}"; do
        [ "${item}" = "${candidate}" ] && return 0
    done
    if database_exists "${candidate}"; then
        protocols="${protocols:+${protocols},}${candidate}"
        operations="${operations:+${operations},}${operation}"
        log_info "自动启用已安装ANNOVAR数据库: ${candidate} (${operation})"
    else
        log_info "可选ANNOVAR数据库未就绪，跳过: ${candidate}"
    fi
}

main() {
    log_step "步骤7f: ANNOVAR注释与VEP统一总表"

    ANNOVAR_BUILDVER="${ANNOVAR_BUILDVER:-hg38}"

    if [ "${SKIP_ANNOVAR:-true}" = true ] || [ "${RUN_ANNOVAR:-false}" = false ]; then
        log_warn "跳过ANNOVAR注释 (SKIP_ANNOVAR=${SKIP_ANNOVAR:-true}, RUN_ANNOVAR=${RUN_ANNOVAR:-false})"
        return 0
    fi

    local input_vcf
    input_vcf=$(resolve_input_vcf)
    local vep_vcf="${DIR_ANNOTATION}/${SAMPLE_ID}.vep.vcf.gz"
    local master_vcf="${DIR_ANNOTATION}/${SAMPLE_ID}.annotation_master.vcf.gz"
    local master_manifest="${DIR_ANNOTATION}/${SAMPLE_ID}.annotation_master.manifest.json"
    check_file "ANNOVAR输入VCF" "${input_vcf}" || return 1
    check_file "table_annovar.pl" "${TOOL_ANNOVAR_TABLE}" || return 1
    check_tool "Python3" "${TOOL_PYTHON:-python3}" || return 1
    [ -d "${ANNOVAR_DB_DIR}" ] || {
        log_error "ANNOVAR数据库目录不存在: ${ANNOVAR_DB_DIR}"
        return 1
    }
    mkdir -p "${DIR_ANNOTATION}"

    run_cmd "生成标准化主VCF（REF校验/拆分/左对齐/染色体统一）" \
        "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/standardize_annotation_vcf.py" \
        --input-vcf "${input_vcf}" \
        --reference "${REFERENCE_GENOME}" \
        --output-vcf "${master_vcf}" \
        --manifest "${master_manifest}" \
        --bcftools "${TOOL_BCFTOOLS:-bcftools}"
    check_file "标准化主VCF" "${master_vcf}" || return 1
    check_file "标准化主VCF索引" "${master_vcf}.tbi" || return 1
    if [ ! -s "${vep_vcf}" ]; then
        log_warn "VEP输出不存在或为空；保留主VCF，所有变异将标记 VEP_ANNOTATION_STATUS=missing_from_vep"
    fi

    local protocols="${ANNOVAR_PROTOCOLS:-refGeneWithVer}"
    local operations="${ANNOVAR_OPERATIONS:-g}"
    if [ -s "${ANNOVAR_PROTOCOL_CONFIG:-}" ]; then
        source "${ANNOVAR_PROTOCOL_CONFIG}"
        protocols="${ANNOVAR_PROTOCOLS}"
        operations="${ANNOVAR_OPERATIONS}"
        log_info "使用数据库准备脚本生成的ANNOVAR协议: ${ANNOVAR_PROTOCOL_CONFIG}"
    fi
    # Stage 1 resources are enabled explicitly after loading the legacy
    # protocol manifest, so an old manifest cannot silently hide dbNSFP/dbscSNV.
    if [ "${RUN_DBNSFP_ANNOTATION:-false}" = true ]; then
        append_protocol_if_available "dbnsfp47c" "f"
    fi
    if [ "${RUN_DBSCSNV_ANNOTATION:-false}" = true ]; then
        append_protocol_if_available "dbscsnv11" "f"
    fi
    local optional_protocols="${ANNOVAR_OPTIONAL_PROTOCOLS:-dbscsnv11}"
    local optional_operations="${ANNOVAR_OPTIONAL_OPERATIONS:-f}"
    local optional_protocol_items optional_operation_items
    IFS=',' read -r -a optional_protocol_items <<< "${optional_protocols}"
    IFS=',' read -r -a optional_operation_items <<< "${optional_operations}"
    if [ "${#optional_protocol_items[@]}" -ne "${#optional_operation_items[@]}" ]; then
        log_error "ANNOVAR_OPTIONAL_PROTOCOLS与ANNOVAR_OPTIONAL_OPERATIONS数量不一致"
        return 1
    fi
    local optional_index
    for optional_index in "${!optional_protocol_items[@]}"; do
        append_protocol_if_available \
            "${optional_protocol_items[$optional_index]}" \
            "${optional_operation_items[$optional_index]}"
    done

    local resolved_protocols=""
    local resolved_operations=""
    local protocol operation
    local index=1
    IFS=',' read -r -a protocol_items <<< "${protocols}"
    IFS=',' read -r -a operation_items <<< "${operations}"
    if [ "${#protocol_items[@]}" -ne "${#operation_items[@]}" ]; then
        log_error "ANNOVAR_PROTOCOLS与ANNOVAR_OPERATIONS数量不一致"
        return 1
    fi
    for protocol in "${protocol_items[@]}"; do
        operation="${operation_items[$((index - 1))]}"
        if database_exists "${protocol}"; then
            resolved_protocols="${resolved_protocols:+${resolved_protocols},}${protocol}"
            resolved_operations="${resolved_operations:+${resolved_operations},}${operation}"
        elif [ "${ANNOVAR_STRICT_DATABASES:-false}" = true ]; then
            log_error "ANNOVAR数据库缺失: ${ANNOVAR_BUILDVER}_${protocol}"
            return 1
        else
            log_warn "跳过未安装的ANNOVAR协议: ${protocol}"
        fi
        index=$((index + 1))
    done
    if [ -z "${resolved_protocols}" ]; then
        log_error "没有可用的ANNOVAR数据库协议"
        return 1
    fi

    local preflight_index=0
    IFS=',' read -r -a resolved_protocol_items <<< "${resolved_protocols}"
    for protocol in "${resolved_protocol_items[@]}"; do
        case "${protocol}" in
            dbnsfp47c|dbscsnv11)
                local db_path="${ANNOVAR_DB_DIR}/${ANNOVAR_BUILDVER}_${protocol}.txt"
                local db_preflight="${DIR_ANNOTATION}/${SAMPLE_ID}.${protocol}.preflight.json"
                local preflight_args=(
                    "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/validate_annovar_database.py"
                    --database "${db_path}"
                    --protocol "${protocol}"
                    --output-json "${db_preflight}"
                    --annovar-version "2025-03-03"
                )
                [ -f "${db_path}.idx" ] && preflight_args+=(--index "${db_path}.idx")
                run_cmd "ANNOVAR数据库预检 ${protocol}" "${preflight_args[@]}"
                ;;
        esac
        preflight_index=$((preflight_index + 1))
    done

    local prefix="${DIR_ANNOTATION}/${SAMPLE_ID}.annovar"
    local multianno="${prefix}.${ANNOVAR_BUILDVER}_multianno.txt"
    local merged_core="${DIR_ANNOTATION}/${SAMPLE_ID}.annotations_core.tsv"
    local merged="${DIR_ANNOTATION}/${SAMPLE_ID}.annotations_wide.tsv"
    local sources="${DIR_ANNOTATION}/${SAMPLE_ID}.annotation_sources.json"
    local external_tsv="${DIR_ANNOTATION}/${SAMPLE_ID}.external_annotations.tsv"
    local external_dbnsfp_tsv="${DIR_ANNOTATION}/${SAMPLE_ID}.external_dbnsfp.tsv"
    local external_inputs=()
    local validation_json="${DIR_ANNOTATION}/${SAMPLE_ID}.annotation_stage1_validation.json"

    local master_variant_count
    master_variant_count=$(
        "${TOOL_BCFTOOLS:-bcftools}" view -H "${master_vcf}" 2>/dev/null | \
            awk 'END {print NR + 0}'
    )
    if [ "${master_variant_count}" -eq 0 ]; then
        log_warn "标准化主VCF没有变异；生成结构化ANNOVAR空表并继续后续空结果流程"
        printf 'Chr\tStart\tEnd\tRef\tAlt\tOtherinfo\n' > "${multianno}"
    else
        run_cmd "ANNOVAR多数据库注释" \
            perl "${TOOL_ANNOVAR_TABLE}" \
            "${master_vcf}" "${ANNOVAR_DB_DIR}" \
            -buildver "${ANNOVAR_BUILDVER:-hg38}" \
            -out "${prefix}" \
            -remove \
            -protocol "${resolved_protocols}" \
            -operation "${resolved_operations}" \
            -nastring . \
            -vcfinput \
            -polish \
            -thread "${ANNOVAR_THREADS:-2}"
    fi

    check_file "ANNOVAR multianno表" "${multianno}" || return 1

    local dbsc_report_json="${DIR_ANNOTATION}/${SAMPLE_ID}.dbscsnv11.stage1a.json"
    local dbsc_report_md="${DIR_ANNOTATION}/${SAMPLE_ID}.dbscsnv11.stage1a.md"
    local dbsc_report_tsv="${DIR_ANNOTATION}/${SAMPLE_ID}.dbscsnv11.stage1a.tsv"
    if [[ ",${resolved_protocols}," == *",dbscsnv11,"* ]]; then
        run_cmd "生成dbscSNV11逐位点阶段1A报告" \
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/report_dbscsnv_stage1a.py" \
            --master-vcf "${master_vcf}" \
            --multianno "${multianno}" \
            --vep-vcf "${vep_vcf}" \
            --output-json "${dbsc_report_json}" \
            --output-md "${dbsc_report_md}" \
            --output-tsv "${dbsc_report_tsv}"
    fi

    local merge_args=(
        "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/merge_variant_annotations.py"
        --master-vcf "${master_vcf}"
        --master-manifest "${master_manifest}"
        --annovar "${multianno}"
        --output "${merged_core}"
        --sources-json "${sources}"
        --tumor-sample "${TUMOR_SAMPLE_ID:-${SAMPLE_ID}}"
        --vep-version "${VEP_CACHE_VERSION:-}"
        --annovar-version "2025-03-03"
    )
    [ -s "${vep_vcf}" ] && merge_args+=(--vep-vcf "${vep_vcf}")
    # Germline projects have no matched normal; omit the option entirely so
    # argparse does not receive a flag without a value.
    if [ -n "${NORMAL_SAMPLE_ID:-}" ]; then
        merge_args+=(--normal-sample "${NORMAL_SAMPLE_ID}")
    fi
    if [ "${RUN_EXTERNAL_ANNOTATION:-true}" = true ] && \
       [ -s "${ANNOTATION_RESOURCE_REGISTRY:-}" ]; then
        run_cmd "查询已注册的本地注释数据库" \
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/collect_external_vcf_annotations.py" \
            --variants "${multianno}" \
            --registry "${ANNOTATION_RESOURCE_REGISTRY}" \
            --output "${external_tsv}" \
            --bcftools "${TOOL_BCFTOOLS:-bcftools}"
        external_inputs+=("${external_tsv}")
    else
        log_warn "没有可用的外部注释资源注册表，暂不合并gnomAD/ClinVar等本地库"
    fi
    if [ "${RUN_EXTERNAL_DBNSFP:-false}" = true ]; then
        check_file "EXTERNAL_DBNSFP数据库" "${EXTERNAL_DBNSFP_DATABASE:-}" || return 1
        check_file "EXTERNAL_DBNSFP索引" "${EXTERNAL_DBNSFP_INDEX:-}" || return 1
        check_file "EXTERNAL_DBNSFP schema" "${EXTERNAL_DBNSFP_SCHEMA:-}" || return 1
        run_cmd "EXTERNAL_DBNSFP按variant_key查询" \
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/external_dbnsfp.py" annotate \
            --database "${EXTERNAL_DBNSFP_DATABASE}" \
            --index "${EXTERNAL_DBNSFP_INDEX}" \
            --schema "${EXTERNAL_DBNSFP_SCHEMA}" \
            --query-vcf "${master_vcf}" \
            --output "${external_dbnsfp_tsv}" \
            --summary "${DIR_ANNOTATION}/${SAMPLE_ID}.external_dbnsfp.summary.json" \
            --tabix "${EXTERNAL_DBNSFP_TABIX:-tabix}"
        external_inputs+=("${external_dbnsfp_tsv}")
    fi
    for external_input in "${external_inputs[@]}"; do
        merge_args+=(--external-tsv "${external_input}")
    done
    if [ -s "${ANNOVAR_DATABASE_MANIFEST:-}" ]; then
        merge_args+=(--annovar-manifest "${ANNOVAR_DATABASE_MANIFEST}")
    elif [ -s "${ANNOVAR_DB_DIR}/annovar_database_manifest.tsv" ]; then
        merge_args+=(--annovar-manifest "${ANNOVAR_DB_DIR}/annovar_database_manifest.tsv")
    fi
    run_cmd "合并VEP、ANNOVAR与坐标型数据库注释" "${merge_args[@]}"

    if [ -s "${merged_core}" ]; then
        local validation_args=(
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/validate_annotation_stage1.py"
            --table "${merged_core}"
            --output-json "${validation_json}"
            --min-transcript-match-rate "${ANNOTATION_MIN_DBSNFP_TRANSCRIPT_MATCH_RATE:-0}"
            --max-missing-fraction "${ANNOTATION_MAX_MISSING_FRACTION:-1}"
        )
        if [ "${ANNOTATION_REQUIRE_DBSNFP_TRANSCRIPT_SOURCE:-false}" = true ]; then
            validation_args+=(--require-transcript-source)
        fi
        run_cmd "阶段1注释验收" \
            "${validation_args[@]}"
    fi

    if [ "${RUN_KNOWLEDGE_ANNOTATION:-true}" = true ]; then
        local knowledge_args=(
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/enrich_annotation_knowledge.py"
            --annotations "${merged_core}"
            --output "${merged}"
            --sources-json "${sources}"
            --max-gene-items "${KNOWLEDGE_MAX_GENE_ITEMS:-10}"
        )
        [ -n "${CIVIC_VCF:-}" ] && knowledge_args+=(--civic-vcf "${CIVIC_VCF}")
        [ -n "${DGIDB_INTERACTIONS_TSV:-}" ] && \
            knowledge_args+=(--dgidb-interactions "${DGIDB_INTERACTIONS_TSV}")
        [ -n "${CLINPGX_CLINICAL_VARIANTS_ZIP:-}" ] && \
            knowledge_args+=(--clinpgx-clinical-variants "${CLINPGX_CLINICAL_VARIANTS_ZIP}")
        [ -n "${MIM2GENE_TSV:-}" ] && knowledge_args+=(--mim2gene "${MIM2GENE_TSV}")
        run_cmd "合并本地临床知识库上下文" "${knowledge_args[@]}"
    else
        cp -f "${merged_core}" "${merged}"
        log_warn "本地临床知识库合并已关闭，统一总表仅包含VEP/ANNOVAR/坐标型资源"
    fi

    local interpretation="${DIR_ANNOTATION}/${SAMPLE_ID}.variant_interpretation.tsv"
    local interpretation_pre="${DIR_ANNOTATION}/${SAMPLE_ID}.variant_interpretation.pre_oncokb.tsv"
    local oncokb_candidate_args=(
        "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/prepare_oncokb_candidates.py"
        --input "${merged}"
        --output "${interpretation_pre}"
    )
    if [ -n "${ONCOKB_ONCOTREE_CODE:-}" ]; then
        oncokb_candidate_args+=(--oncotree-code "${ONCOKB_ONCOTREE_CODE}")
    fi
    run_cmd "生成OncoKB前置候选与胚系分流表" \
        "${oncokb_candidate_args[@]}"

    if [ "${RUN_ONCOKB:-false}" = true ]; then
        local tumor_context_mode="${ONCOKB_TUMOR_CONTEXT_MODE:-auto}"
        if [ "${tumor_context_mode}" = auto ]; then
            if [ -n "${ONCOKB_ONCOTREE_CODE:-}" ]; then
                tumor_context_mode=specific
            else
                tumor_context_mode=unknown
            fi
        fi
        local oncokb_args=(
            "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/oncokb_annotate.py"
            --input "${interpretation_pre}"
            --output "${interpretation}"
            --raw-dir "${ONCOKB_CACHE_DIR:-${DIR_ANNOTATION}/oncokb_raw}"
            --summary "${DIR_ANNOTATION}/${SAMPLE_ID}.oncokb_summary.json"
            --tumor-context-mode "${tumor_context_mode}"
            --base-url "${ONCOKB_API_BASE_URL:-https://www.oncokb.org}"
            --timeout "${ONCOKB_TIMEOUT:-60}"
            --delay "${ONCOKB_REQUEST_DELAY:-0.2}"
        )
        [ -n "${ONCOKB_ONCOTREE_CODE:-}" ] && \
            oncokb_args+=(--oncotree-code "${ONCOKB_ONCOTREE_CODE}")
        [ -n "${ONCOKB_API_TOKEN_FILE:-}" ] && oncokb_args+=(--token-file "${ONCOKB_API_TOKEN_FILE}")
        [ -n "${ONCOKB_CA_BUNDLE:-}" ] && oncokb_args+=(--ca-bundle "${ONCOKB_CA_BUNDLE}")
        [ "${ONCOKB_FAIL_ON_ERROR:-false}" = true ] && oncokb_args+=(--fail-on-api-error)
        run_cmd "OncoKB临床证据注释" "${oncokb_args[@]}"
    else
        cp -f "${interpretation_pre}" "${interpretation}"
        log_warn "OncoKB API未启用；设置RUN_ONCOKB=true、癌种代码和私有token后运行"
    fi

    local stage1_report="${DIR_ANNOTATION}/${SAMPLE_ID}.stage1_validation_report.md"
    local dbnsfp_diagnostic="${DBNSFP_DIAGNOSTIC_JSON:-${DIR_ANNOTATION}/${SAMPLE_ID}.dbnsfp_diagnostic.json}"
    local report_args=(
        "${TOOL_PYTHON:-python3}" "${SCRIPT_DIR}/render_stage1_validation_report.py"
        --validation-json "${validation_json}"
        --sources-json "${sources}"
        --master-manifest "${master_manifest}"
        --output "${stage1_report}"
    )
    [ -s "${dbnsfp_diagnostic}" ] && report_args+=(--dbnsfp-diagnostic "${dbnsfp_diagnostic}")
    [ -s "${dbsc_report_json}" ] && report_args+=(--dbsc-report "${dbsc_report_json}")
    [ -s "${ANNOVAR_DATABASE_MANIFEST:-}" ] && report_args+=(--database-manifest "${ANNOVAR_DATABASE_MANIFEST}")
    run_cmd "生成阶段1注释验收报告" "${report_args[@]}"

    log_info "ANNOVAR与统一注释完成"
    log_info "ANNOVAR表: ${multianno}"
    log_info "核心注释表: ${merged_core}"
    log_info "统一注释总表: ${merged}"
    log_info "OncoKB前置候选/胚系分流表: ${interpretation}"
    log_info "阶段1验收报告: ${stage1_report}"
    log_info "注释来源清单: ${sources}"
}

main "$@"
