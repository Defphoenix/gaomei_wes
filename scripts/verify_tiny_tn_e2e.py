#!/usr/bin/env python3
"""Compare synthetic tumor-normal truth variants with pipeline VCF stages."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path


def canonical_chrom(value: str) -> str:
    value = value.strip()
    return value if value.startswith("chr") else f"chr{value}"


def variant_key(chrom: str, pos: str | int, ref: str, alt: str) -> str:
    return f"GRCh38:{canonical_chrom(chrom)}:{int(pos)}:{ref.upper()}:{alt.upper()}"


def open_text(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def read_truth(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    for row in rows:
        row["variant_key"] = variant_key(row["chrom"], row["pos"], row["ref"], row["alt"])
    return rows


def read_vcf(path: Path) -> dict[str, dict[str, str]]:
    records: dict[str, dict[str, str]] = {}
    if not path.is_file() or path.stat().st_size == 0:
        return records
    samples: list[str] = []
    with open_text(path) as handle:
        for line in handle:
            if line.startswith("#CHROM"):
                samples = line.rstrip("\n").split("\t")[9:]
                continue
            if line.startswith("#") or not line.strip():
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 8:
                continue
            chrom, pos, record_id, ref, alt_field, qual, filt, info = fields[:8]
            fmt = fields[8].split(":") if len(fields) > 8 else []
            sample_values = fields[9:]
            for alt in alt_field.split(","):
                key = variant_key(chrom, pos, ref, alt)
                record = {
                    "id": record_id,
                    "filter": filt,
                    "qual": qual,
                    "info": info,
                }
                for sample, value in zip(samples, sample_values):
                    parsed = dict(zip(fmt, value.split(":")))
                    for field_name in ("DP", "AD", "AF"):
                        record[f"{sample}_{field_name}"] = parsed.get(field_name, "")
                records[key] = record
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--truth", required=True, type=Path)
    parser.add_argument("--result-dir", required=True, type=Path)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--required-stages",
        default="raw,pass,vep",
        help="Comma-separated stages in which every truth variant must be present.",
    )
    args = parser.parse_args()

    variant_dir = args.result_dir / "variants"
    annotation_dir = args.result_dir / "annotation"
    stages = {
        "raw": variant_dir / f"{args.sample}.mutect2.raw.vcf.gz",
        "filtered": variant_dir / f"{args.sample}.mutect2.filtered.vcf.gz",
        "pass": variant_dir / f"{args.sample}.mutect2.pass.vcf.gz",
        "vep": annotation_dir / f"{args.sample}.vep.vcf.gz",
        "manual": annotation_dir / f"{args.sample}.vep.manual_filtered.vcf.gz",
    }
    required = {item.strip() for item in args.required_stages.split(",") if item.strip()}
    unknown = required.difference(stages)
    if unknown:
        parser.error(f"unknown required stages: {','.join(sorted(unknown))}")

    truth_rows = read_truth(args.truth)
    stage_records = {name: read_vcf(path) for name, path in stages.items()}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    for truth in truth_rows:
        row: dict[str, object] = dict(truth)
        for stage_name, records in stage_records.items():
            record = records.get(truth["variant_key"])
            row[f"{stage_name}_present"] = bool(record)
            row[f"{stage_name}_filter"] = record.get("filter", "") if record else ""
        rows.append(row)

    stage_summary = {
        name: {
            "path": str(stages[name]),
            "file_exists": stages[name].is_file(),
            "vcf_variant_count": len(stage_records[name]),
            "truth_matched": sum(bool(row[f"{name}_present"]) for row in rows),
            "truth_total": len(rows),
        }
        for name in stages
    }
    failures = [
        f"{row['variant_key']} missing from {stage_name}"
        for row in rows
        for stage_name in required
        if not row[f"{stage_name}_present"]
    ]
    status = "PASS" if not failures else "FAIL"
    payload = {
        "status": status,
        "sample": args.sample,
        "truth_file": str(args.truth),
        "required_stages": sorted(required),
        "stage_summary": stage_summary,
        "failures": failures,
        "variants": rows,
    }

    json_path = args.output_dir / "tiny_tn_validation.json"
    tsv_path = args.output_dir / "tiny_tn_validation.tsv"
    md_path = args.output_dir / "tiny_tn_validation.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    columns = list(rows[0]) if rows else ["variant_key"]
    with tsv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# 微型肿瘤-正常WES真值验收",
        "",
        f"- 状态：`{status}`",
        f"- 样本：`{args.sample}`",
        f"- 真值数：{len(rows)}",
        f"- 必须命中阶段：{', '.join(sorted(required))}",
        "",
        "| 阶段 | VCF记录数 | 真值命中 | 文件 |",
        "|---|---:|---:|---|",
    ]
    for stage_name, summary in stage_summary.items():
        lines.append(
            f"| {stage_name} | {summary['vcf_variant_count']} | "
            f"{summary['truth_matched']}/{summary['truth_total']} | `{summary['path']}` |"
        )
    if failures:
        lines.extend(["", "## 失败项", "", *[f"- {item}" for item in failures]])
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"status={status}")
    print(f"json={json_path}")
    print(f"tsv={tsv_path}")
    print(f"markdown={md_path}")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
