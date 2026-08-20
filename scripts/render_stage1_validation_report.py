#!/usr/bin/env python3
"""Render the machine-readable Stage-1 evidence into an audit Markdown report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load(path: Path | None) -> dict:
    if not path or not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def bullets(items: list[str]) -> str:
    return "\n".join(f"- `{item}`" for item in items) if items else "- 无"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--validation-json", required=True, type=Path)
    parser.add_argument("--sources-json", required=True, type=Path)
    parser.add_argument("--master-manifest", type=Path)
    parser.add_argument("--dbsc-report", type=Path)
    parser.add_argument("--dbnsfp-diagnostic", type=Path)
    parser.add_argument("--database-manifest", type=Path)
    parser.add_argument("--stability-report", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    validation = load(args.validation_json)
    sources = load(args.sources_json)
    master = load(args.master_manifest)
    dbsc = load(args.dbsc_report)
    dbnsfp = load(args.dbnsfp_diagnostic)
    stability = load(args.stability_report)
    key_set = sources.get("key_set", {})
    stage = "PASS"
    blocking_reason = ""
    if dbnsfp and not dbnsfp.get("safety", {}).get("official_tab_delimited_verified", False):
        stage = "BLOCKED_RESOURCE_FORMAT"
        blocking_reason = dbnsfp.get("blocking_reason", "DBNSFP_HEADER_BODY_SCHEMA_MISMATCH_SUSPECTED")
    if validation.get("errors"):
        stage = "FAIL_VALIDATION"

    missing = validation.get("missing_value_fraction", {})
    status_counts = validation.get("dbnsfp", {}).get("status_counts", {})
    annotation_states = validation.get("annotation_state_counts", {})
    variant_type_counts = validation.get("variant_type_counts", {})
    by_variant_type = validation.get("by_variant_type", {})
    missingness = validation.get("missingness", {})
    vep_statuses = sources.get("vep_annotation_status_counts", {})
    lines = [
        "# Stage 1 注释验收报告",
        "",
        f"**阶段状态：`{stage}`**",
        f"**阶段阻塞原因：`{blocking_reason or '无'}`**",
        "",
        "本报告以标准化主 VCF 为唯一变异集合；VEP、ANNOVAR 和外部数据库均为按 `variant_key` 的左连接。",
        "",
        "## 1. 主集合和参考基因组",
        "",
        f"- 主 VCF：`{master.get('output_vcf', '未提供')}`",
        f"- 输入 VCF：`{master.get('input_vcf', '未提供')}`",
        f"- GRCh38 FASTA：`{master.get('reference_fasta', '未提供')}`",
        f"- FASTA SHA256：`{master.get('reference_fasta_sha256', '未提供')}`",
        f"- 主集合变异数：`{key_set.get('master_keys', validation.get('row_count', 0))}`",
        f"- 输出变异数：`{key_set.get('output_keys', validation.get('row_count', 0))}`",
        "- 标准化步骤：REF 校验、多等位拆分、indel 左对齐/最小化、染色体命名统一、最后生成 variant_key。",
        "",
        "## 2. variant_key 集合比较",
        "",
        f"- 主集合不在 VEP：`{len(key_set.get('master_minus_vep_keys', []))}`",
        f"- 主集合不在 ANNOVAR：`{len(key_set.get('master_minus_annovar_keys', []))}`",
        f"- 主集合未获得外部库命中：`{len(key_set.get('master_minus_external_keys', []))}`（外部库未运行时属于 `not_applicable`）",
        f"- VEP 多余键：`{key_set.get('vep_only_keys', 0)}`",
        f"- ANNOVAR 多余键：`{key_set.get('annovar_only_keys', 0)}`",
        f"- 外部库多余键：`{key_set.get('external_only_keys', 0)}`",
        "",
        "## 3. VEP状态",
        "",
        "VEP失败或漏注释不会删除主集合变异；每行由 `VEP_ANNOTATION_STATUS` 和 `VEP_ANNOTATION_ERROR` 标记。",
        f"- VEP状态计数：`{json.dumps(vep_statuses, ensure_ascii=False)}`",
        "",
        "## 4. dbscSNV11 阶段1A",
        "",
        f"- 报告：`{args.dbsc_report if args.dbsc_report else '未提供'}`",
        f"- 逐位点报告：`{dbsc.get('row_report', '未提供')}`",
        f"- 真实项目命中数：`{dbsc.get('matched_rows', '未提供')}`",
        f"- VEP剪接候选总数：`{dbsc.get('vep_splice_candidates', '未提供')}`",
        f"- VEP剪接候选按变异类型：`{json.dumps(dbsc.get('vep_splice_candidate_variant_type_counts', {}), ensure_ascii=False)}`",
        f"- VEP剪接候选中非SNV：`{dbsc.get('vep_splice_non_snv_count', '未提供')}`（不进入dbscSNV适用分母）",
        f"- 适用变异数：`{dbsc.get('applicable_variants', '未提供')}`",
        f"- 空值数：`{dbsc.get('null_rows', '未提供')}`",
        f"- 异常值数：`{dbsc.get('invalid_rows', '未提供')}`",
        f"- 合并前后 key 是否一致：`{dbsc.get('key_set_equal', '未提供')}`",
        f"- 状态计数：`{json.dumps(dbsc.get('status_counts', {}), ensure_ascii=False)}`",
        f"- 旧字段稳定性报告：`{args.stability_report if args.stability_report else '未提供'}`",
        "",
        "## 5. dbNSFP 4.7c 阶段1B",
        "",
        f"- 诊断：`{args.dbnsfp_diagnostic if args.dbnsfp_diagnostic else '未提供'}`",
        f"- 转录本状态：`{json.dumps(status_counts, ensure_ascii=False)}`",
        f"- 通用状态：`{json.dumps(annotation_states, ensure_ascii=False)}`",
        f"- 转录本匹配率（仅适用行）：`{validation.get('dbnsfp', {}).get('transcript_match_rate', '未提供')}`",
        "- 当前资源格式未验收通过时，不允许转换原文件或覆盖原文件。",
        "",
        "## 6. 状态分类和缺失率",
        "",
        "`required` 字段缺失失败；数据库未命中属于 `not_matched` 或 `source_unavailable`；`not_applicable` 不计入缺失率。",
        "",
        f"- dbNSFP 状态：`{json.dumps(status_counts, ensure_ascii=False)}`",
        f"- 缺失率：`{json.dumps(missing, ensure_ascii=False)}`",
        "",
        "### 按变异类型分层",
        "",
        f"- 变异类型计数：`{json.dumps(variant_type_counts, ensure_ascii=False)}`",
        "- 下表同时保留状态计数、dbNSFP适用行和各字段缺失率；`not_applicable` 不计入对应数据库的适用率分母。",
    ]
    for allele_type, summary in sorted(by_variant_type.items()):
        lines.extend([
            f"- `{allele_type}`：行数 `{summary.get('row_count', 0)}`；状态 `{json.dumps(summary.get('annotation_state_counts', {}), ensure_ascii=False)}`；dbNSFP `{json.dumps(summary.get('dbnsfp', {}), ensure_ascii=False)}`；缺失率 `{json.dumps(summary.get('missing_value_fraction', {}), ensure_ascii=False)}`",
        ])
    lines.extend([
        f"- 验收错误：{bullets(validation.get('errors', []))}",
        f"- 验收警告：{bullets(validation.get('warnings', []))}",
        "",
        "### 按数据库、字段和Consequence分层",
        "",
        "以下为描述性统计；dbscSNV11和dbNSFP的适用分母由各自专用验收器决定，`not_applicable`和`source_unavailable`不解释为数据库未命中。",
        f"- 按来源字段缺失率：`{json.dumps(missingness.get('source_field_missingness', {}), ensure_ascii=False)}`",
        f"- 按Consequence分组缺失率：`{json.dumps(missingness.get('consequence_group_missingness', {}), ensure_ascii=False)}`",
        "",
        "### dbscSNV接入前后旧字段稳定性",
        "",
        f"- 新增字段：`{json.dumps(stability.get('added_fields', []), ensure_ascii=False)}`",
        f"- 删除字段：`{json.dumps(stability.get('deleted_fields', []), ensure_ascii=False)}`",
        f"- 新增variant_key：`{len(stability.get('added_variant_keys', []))}`",
        f"- 丢失variant_key：`{len(stability.get('lost_variant_keys', []))}`",
        f"- 非预期旧字段变化：`{json.dumps(stability.get('non_expected_old_field_changes', {}), ensure_ascii=False)}`",
        f"- 顺序变化：`{stability.get('order_changed', '未提供')}`",
        "",
        "## 7. OncoKB候选政策",
        "",
        "OncoKB 采用两阶段：宽表 → `ONCOKB_QUERY_CANDIDATE` → 查询并保留原始JSON/证据 → `REPORT_CANDIDATE_FINAL`。",
        "正常样本支持的变异不进入普通体细胞 OncoKB 队列，但保留 `GERMLINE_REVIEW_CANDIDATE` 分流。",
        "",
        "## 8. 资源和限制",
        "",
        f"- database_manifest：`{args.database_manifest if args.database_manifest else '未提供'}`",
        "- OncoKB、COSMIC 和 SpliceAI 本轮未正式调用。",
        "- 本报告不是临床诊断结论，需由生信和临床人员审核。",
        "",
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"report={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
