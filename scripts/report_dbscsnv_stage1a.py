#!/usr/bin/env python3
"""Produce a row-level dbscSNV11 applicability and stability audit."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path

from merge_variant_annotations import annovar_variant_key


MISSING = {"", ".", "NA", "N/A", "null", "None"}


def open_text(path: Path):
    return gzip.open(path, "rt") if path.suffix == ".gz" else path.open("rt")


def classify_variant(ref: str, alt: str) -> str:
    if len(ref) == 1 and len(alt) == 1:
        return "SNV"
    if len(ref) == len(alt):
        return "MNV"
    return "INDEL"


def master_records(path: Path) -> dict[str, dict[str, str]]:
    records: dict[str, dict[str, str]] = {}
    with open_text(path) as handle:
        for raw in handle:
            if raw.startswith("#"):
                continue
            columns = raw.rstrip("\n").split("\t")
            if len(columns) < 5:
                continue
            chrom, pos, _, ref, alt_raw = columns[:5]
            for alt in alt_raw.split(","):
                key = annovar_variant_key(chrom, pos, ref, alt)
                records[key] = {
                    "variant_key": key,
                    "CHROM": chrom,
                    "POS": pos,
                    "REF": ref,
                    "ALT": alt,
                    "variant_type": classify_variant(ref, alt),
                    "ref_length": str(len(ref)),
                    "alt_length": str(len(alt)),
                }
    return records


def vep_records(path: Path | None) -> dict[str, dict[str, str]]:
    if not path or not path.is_file():
        return {}
    fields: list[str] = []
    records: dict[str, dict[str, str]] = {}
    with open_text(path) as handle:
        for raw in handle:
            if raw.startswith("##INFO=<ID=CSQ") and "Format: " in raw:
                fields = raw.split("Format: ", 1)[1].rstrip('\">\n').split("|")
                continue
            if raw.startswith("#"):
                continue
            columns = raw.rstrip("\n").split("\t")
            if len(columns) < 8:
                continue
            chrom, pos, _, ref, alt_raw, _, _, info_raw = columns[:8]
            info = {
                item.split("=", 1)[0]: item.split("=", 1)[1]
                for item in info_raw.split(";") if "=" in item
            }
            entries = []
            for raw_entry in info.get("CSQ", "").split(","):
                if raw_entry:
                    values = raw_entry.split("|")
                    entries.append(dict(zip(fields, values)))
            for alt in alt_raw.split(","):
                key = annovar_variant_key(chrom, pos, ref, alt)
                allele_entries = [
                    entry for entry in entries
                    if entry.get("Allele", "") in {alt, alt.lstrip("-")}
                ] or entries
                consequences = sorted({
                    term
                    for entry in allele_entries
                    for term in entry.get("Consequence", "").split("&")
                    if term
                })
                records[key] = {
                    "VEP_Consequence": "&".join(consequences) or ".",
                    "VEP_Feature": ";".join(dict.fromkeys(
                        entry.get("Feature", "") for entry in allele_entries
                        if entry.get("Feature")
                    )) or ".",
                    "VEP_IS_SPLICE": "true" if any(
                        term.startswith("splice") for term in consequences
                    ) else "false",
                }
    return records


def find_field(fields: list[str], *hints: str) -> str | None:
    for field in fields:
        lower = field.lower()
        if all(hint.lower() in lower for hint in hints):
            return field
    return None


def is_number(value: str) -> bool:
    if value.strip() in MISSING:
        return False
    try:
        number = float(value)
    except ValueError:
        return False
    return number == number and number not in {float("inf"), float("-inf")}


def report_rows(
    master: dict[str, dict[str, str]],
    vep: dict[str, dict[str, str]],
    observed: dict[str, dict[str, str]],
    ada_field: str | None,
    rf_field: str | None,
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    def key_order(key: str) -> tuple[int, int, str, str]:
        parts = key.split(":")
        try:
            chrom = int(parts[1])
        except (ValueError, IndexError):
            chrom = 10_000
        return chrom, int(parts[2]), parts[3], parts[4]

    for key in sorted(master, key=key_order):
        base = dict(master[key])
        vep_row = vep.get(key, {})
        base.update(vep_row)
        consequence = base.get("VEP_Consequence", ".")
        is_splice = any(term.startswith("splice") for term in consequence.split("&"))
        score_row = observed.get(key)
        if not vep_row:
            status = "source_unavailable"
            reason = "VEP_annotation_unavailable"
            applicable = "false"
        elif base["variant_type"] != "SNV":
            status = "not_applicable_variant_type"
            reason = "dbscSNV11_scope_is_SNV;splice_candidate_requires_SNV_allele"
            applicable = "false"
        elif not is_splice:
            status = "not_applicable_region"
            reason = "VEP_Consequence_does_not_contain_splice"
            applicable = "false"
        else:
            applicable = "true"
            if score_row is None:
                status = "not_matched"
                reason = "applicable_splice_variant_absent_from_dbscSNV11_output"
            else:
                values = [score_row.get(ada_field or "", "."), score_row.get(rf_field or "", ".")]
                nonmissing = [value for value in values if value not in MISSING]
                if any(not is_number(value) for value in nonmissing):
                    status = "annotation_error"
                    reason = "dbscSNV_score_not_numeric"
                elif nonmissing:
                    status = "matched"
                    reason = "both_or_one_dbscSNV_score_present"
                else:
                    status = "not_matched"
                    reason = "applicable_splice_variant_has_no_dbscSNV_score"
        row = dict(base)
        row.update({
            "dbscSNV_APPLICABLE": applicable,
            "dbscSNV_ADA_SCORE": score_row.get(ada_field, ".") if score_row and ada_field else ".",
            "dbscSNV_RF_SCORE": score_row.get(rf_field, ".") if score_row and rf_field else ".",
            "dbscSNV_ANNOTATION_STATUS": status,
            "dbscSNV_NOT_APPLICABLE_OR_ERROR_REASON": reason,
        })
        rows.append(row)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--master-vcf", required=True, type=Path)
    parser.add_argument("--multianno", required=True, type=Path)
    parser.add_argument("--vep-vcf", type=Path)
    parser.add_argument("--output-json", required=True, type=Path)
    parser.add_argument("--output-md", required=True, type=Path)
    parser.add_argument("--output-tsv", type=Path)
    args = parser.parse_args()

    master = master_records(args.master_vcf)
    vep = vep_records(args.vep_vcf)
    with args.multianno.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = list(reader.fieldnames or [])
        multianno_rows = list(reader)
    chr_field = next((f for f in fields if f.lower() in {"chr", "chrom", "#chr"}), "Chr")
    start_field = find_field(fields, "start") or "Start"
    ref_field = find_field(fields, "ref") or "Ref"
    alt_field = find_field(fields, "alt") or "Alt"
    ada_field = find_field(fields, "dbscsnv", "ada") or find_field(fields, "ada")
    rf_field = find_field(fields, "dbscsnv", "rf") or find_field(fields, "rf")
    observed: dict[str, dict[str, str]] = {}
    invalid_rows = 0
    for raw in multianno_rows:
        try:
            key = annovar_variant_key(raw[chr_field], raw[start_field], raw[ref_field], raw[alt_field])
        except (KeyError, ValueError):
            invalid_rows += 1
            continue
        observed[key] = raw

    rows = report_rows(master, vep, observed, ada_field, rf_field)
    vep_splice_keys = {
        key for key, annotation in vep.items()
        if key in master and annotation.get("VEP_IS_SPLICE") == "true"
    }
    vep_splice_type_counts: dict[str, int] = {}
    for key in vep_splice_keys:
        variant_type = master[key]["variant_type"]
        vep_splice_type_counts[variant_type] = vep_splice_type_counts.get(variant_type, 0) + 1
    vep_splice_non_snv = sum(
        count for variant_type, count in vep_splice_type_counts.items()
        if variant_type != "SNV"
    )
    counts: dict[str, int] = {}
    for row in rows:
        status = row["dbscSNV_ANNOTATION_STATUS"]
        counts[status] = counts.get(status, 0) + 1
    applicable_rows = [row for row in rows if row["dbscSNV_APPLICABLE"] == "true"]
    matched = sum(row["dbscSNV_ANNOTATION_STATUS"] == "matched" for row in applicable_rows)
    null_rows = sum(row["dbscSNV_ANNOTATION_STATUS"] == "not_matched" for row in applicable_rows)
    invalid_score_rows = sum(row["dbscSNV_ANNOTATION_STATUS"] == "annotation_error" for row in applicable_rows)
    observed_keys = set(observed)
    master_keys = set(master)
    report = {
        "stage": "1A_dbscSNV11",
        "master_vcf": str(args.master_vcf),
        "multianno": str(args.multianno),
        "master_variant_count": len(master_keys),
        "annovar_variant_count": len(observed_keys),
        "vep_splice_candidates": len(vep_splice_keys),
        "vep_splice_candidate_variant_type_counts": vep_splice_type_counts,
        "vep_splice_non_snv_count": vep_splice_non_snv,
        "applicable_variants": len(applicable_rows),
        "not_applicable_variants": len(rows) - len(applicable_rows),
        "matched_rows": matched,
        "null_rows": null_rows,
        "invalid_rows": invalid_rows + invalid_score_rows,
        "score_values": sum(
            sum(value not in MISSING for value in (row["dbscSNV_ADA_SCORE"], row["dbscSNV_RF_SCORE"]))
            for row in applicable_rows
        ),
        "ada_field": ada_field or "",
        "rf_field": rf_field or "",
        "status_counts": counts,
        "key_set_equal": observed_keys == master_keys,
        "key_added_count": len(observed_keys - master_keys),
        "key_removed_count": len(master_keys - observed_keys),
        "key_added": sorted(observed_keys - master_keys)[:100],
        "key_removed": sorted(master_keys - observed_keys)[:100],
        "status": "PASS" if observed_keys == master_keys and invalid_rows == 0 and invalid_score_rows == 0 else "FAIL_VALIDATION",
        "applicability_note": "dbscSNV11适用分母仅包含VEP标记为splice且等位基因为SNV的变异；not_applicable_variant_type、not_applicable_region、source_unavailable和annotation_error不计入命中率分母。",
        "row_report": str(args.output_tsv) if args.output_tsv else "",
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.output_tsv:
        args.output_tsv.parent.mkdir(parents=True, exist_ok=True)
        fields_out = [
            "variant_key", "variant_type", "VEP_Consequence", "REF", "ALT",
            "ref_length", "alt_length", "dbscSNV_APPLICABLE", "dbscSNV_ADA_SCORE",
            "dbscSNV_RF_SCORE", "dbscSNV_ANNOTATION_STATUS",
            "dbscSNV_NOT_APPLICABLE_OR_ERROR_REASON",
        ]
        with args.output_tsv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields_out, delimiter="\t")
            writer.writeheader()
            writer.writerows({field: row.get(field, ".") for field in fields_out} for row in rows)
    applicable_display = [row for row in rows if row["dbscSNV_APPLICABLE"] == "true"]
    lines = [
        "# dbscSNV11 阶段1A真实项目逐位点验收",
        "",
        f"- 状态：`{report['status']}`",
        f"- 主VCF变异数：`{report['master_variant_count']}`",
        f"- VEP剪接候选总数：`{report['vep_splice_candidates']}`",
        f"- VEP剪接候选按变异类型：`{json.dumps(report['vep_splice_candidate_variant_type_counts'], ensure_ascii=False)}`",
        f"- 其中非SNV、不适用于dbscSNV11：`{report['vep_splice_non_snv_count']}`",
        f"- dbscSNV适用变异数：`{report['applicable_variants']}`",
        f"- 命中数：`{report['matched_rows']}`",
        f"- 未命中/空值：`{report['null_rows']}`",
        f"- 异常值：`{report['invalid_rows']}`",
        f"- 状态计数：`{json.dumps(report['status_counts'], ensure_ascii=False)}`",
        f"- key集合一致：`{report['key_set_equal']}`",
        "",
        "## 适用剪接候选逐条结果",
        "",
        "| variant_key | variant_type | VEP Consequence | REF>ALT | 适用 | ADA | RF | status | 原因 |",
        "|---|---|---|---|---|---:|---:|---|---|",
    ]
    for row in applicable_display:
        lines.append(
            f"| {row['variant_key']} | {row['variant_type']} | {row.get('VEP_Consequence', '.') } | "
            f"{row['REF']}>{row['ALT']} ({row['ref_length']}>{row['alt_length']}) | {row['dbscSNV_APPLICABLE']} | "
            f"{row['dbscSNV_ADA_SCORE']} | {row['dbscSNV_RF_SCORE']} | {row['dbscSNV_ANNOTATION_STATUS']} | "
            f"{row['dbscSNV_NOT_APPLICABLE_OR_ERROR_REASON']} |"
        )
    lines.extend([
        "",
        "## 其他主集合变异状态",
        "",
        "| 状态 | 数量 | 说明 |",
        "|---|---:|---|",
    ])
    reason_map = {}
    for row in rows:
        reason_map.setdefault(row["dbscSNV_ANNOTATION_STATUS"], row["dbscSNV_NOT_APPLICABLE_OR_ERROR_REASON"])
    for status, count in sorted(counts.items()):
        lines.append(f"| {status} | {count} | {reason_map.get(status, '')} |")
    lines.extend([
        "",
        f"逐位点TSV：`{args.output_tsv if args.output_tsv else '未指定'}`",
        f"说明：{report['applicability_note']}",
    ])
    args.output_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in (
        "status", "master_variant_count", "applicable_variants", "matched_rows",
        "null_rows", "invalid_rows", "key_set_equal", "status_counts",
        "vep_splice_candidates", "vep_splice_candidate_variant_type_counts",
    )}, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
