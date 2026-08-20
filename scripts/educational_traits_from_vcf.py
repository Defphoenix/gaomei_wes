#!/usr/bin/env python3
"""Prepare educational-panel intervals and score high-quality germline genotypes."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def open_text(path: Path):
    return gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else path.open(encoding="utf-8")


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def normalize_chrom(value: str) -> str:
    return value[3:] if value.lower().startswith("chr") else value


def load_fai(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            contig = line.split("\t", 1)[0]
            result.setdefault(normalize_chrom(contig), contig)
    return result


def panel_positions(direct_path: Path, loci_path: Path) -> list[tuple[str, int]]:
    positions = {
        (normalize_chrom(row["chrom"]), int(row["pos_grch38"]))
        for row in read_tsv(direct_path) + read_tsv(loci_path)
        if row.get("chrom") and (row.get("pos_grch38") or "").isdigit()
    }
    return sorted(positions, key=lambda item: (int(item[0]) if item[0].isdigit() else 1000, item[0], item[1]))


def command_targets(args: argparse.Namespace) -> int:
    contigs = load_fai(args.reference_fai)
    rows = []
    for chrom, pos in panel_positions(args.direct_traits, args.pgs_loci):
        if chrom not in contigs:
            raise SystemExit(f"Panel chromosome not present in reference FAI: {chrom}")
        rows.append((contigs[chrom], pos - 1, pos))
    args.output_bed.parent.mkdir(parents=True, exist_ok=True)
    with args.output_bed.open("w", encoding="utf-8") as handle:
        for chrom, start, end in rows:
            handle.write(f"{chrom}\t{start}\t{end}\n")
    print(f"educational_target_positions={len(rows)}")
    print(f"educational_target_bed={args.output_bed}")
    return 0


def int_value(value: str) -> int | None:
    if value in {"", ".", "NA"}:
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def float_value(value: str) -> float | None:
    if value in {"", ".", "NA", "NR"}:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse_vcf(path: Path, requested_sample: str = "") -> tuple[str, dict[tuple[str, int], dict[str, object]]]:
    sample_name = ""
    calls: dict[tuple[str, int], dict[str, object]] = {}
    sample_column = -1
    with open_text(path) as handle:
        for line in handle:
            if line.startswith("##"):
                continue
            if line.startswith("#CHROM"):
                columns = line.rstrip("\n").split("\t")
                samples = columns[9:]
                if not samples:
                    raise SystemExit("Genotyped VCF has no sample column")
                if requested_sample:
                    if requested_sample not in samples:
                        raise SystemExit(f"Sample {requested_sample!r} not found in VCF: {samples}")
                    sample_column = 9 + samples.index(requested_sample)
                    sample_name = requested_sample
                else:
                    sample_column = 9
                    sample_name = samples[0]
                continue
            if line.startswith("#") or not line.strip():
                continue
            if sample_column < 0:
                raise SystemExit("VCF header is missing")
            columns = line.rstrip("\n").split("\t")
            chrom, pos = normalize_chrom(columns[0]), int(columns[1])
            ref = columns[3].upper()
            alt = [] if columns[4] in {".", "<NON_REF>"} else [
                item.upper() for item in columns[4].split(",") if item != "<NON_REF>"
            ]
            keys = columns[8].split(":")
            values = columns[sample_column].split(":")
            fmt = dict(zip(keys, values))
            ad = [int_value(item) for item in fmt.get("AD", "").split(",")]
            dp = int_value(fmt.get("DP", ""))
            if dp is None and ad and all(item is not None for item in ad):
                dp = sum(item for item in ad if item is not None)
            calls[(chrom, pos)] = {
                "chrom": chrom,
                "pos": pos,
                "ref": ref,
                "alts": alt,
                "gt": fmt.get("GT", "./."),
                "dp": dp,
                "gq": int_value(fmt.get("GQ", "")),
                "ad": ad,
                "filter": columns[6],
            }
    return sample_name, calls


def split_other(value: str) -> set[str]:
    normalized = value.replace(",", "/").replace("|", "/")
    return {item.strip().upper() for item in normalized.split("/") if item.strip()}


def evaluate_locus(
    definition: dict[str, str],
    call: dict[str, object] | None,
    min_dp: int,
    min_gq: int,
) -> dict[str, object]:
    base: dict[str, object] = {
        **definition,
        "genotype": ".",
        "depth": "",
        "gq": "",
        "effect_allele_dosage": "",
        "call_status": "not_emitted",
        "callable": False,
        "quality_note": "目标位点未在VCF中输出，通常表示无覆盖或不在捕获区域。",
    }
    if not call:
        return base
    gt = str(call["gt"])
    dp = call["dp"]
    gq = call["gq"]
    base.update({"genotype": gt, "depth": dp if dp is not None else "", "gq": gq if gq is not None else ""})
    if "." in gt:
        base.update({"call_status": "no_call", "quality_note": "基因型未成功判定。"})
        return base
    if dp is None or dp < min_dp:
        base.update({"call_status": "low_depth", "quality_note": f"DP低于{min_dp}。"})
        return base
    if gq is None or gq < min_gq:
        base.update({"call_status": "low_gq", "quality_note": f"GQ低于{min_gq}。"})
        return base

    alleles = [str(call["ref"])] + [str(item) for item in call["alts"]]
    effect = definition["effect_allele"].upper()
    known = {effect} | split_other(definition.get("other_allele", ""))
    if known and str(call["ref"]).upper() not in known:
        base.update({
            "call_status": "allele_mismatch",
            "quality_note": (
                f"VCF参考等位基因{call['ref']}与面板等位基因"
                f"{effect}/{definition.get('other_allele', '')}不一致。"
            ),
        })
        return base
    indexes = gt.replace("|", "/").split("/")
    try:
        called = [alleles[int(index)] for index in indexes]
    except (ValueError, IndexError):
        base.update({"call_status": "invalid_gt", "quality_note": "GT无法映射到VCF等位基因。"})
        return base
    dosage = sum(item.upper() == effect for item in called)
    base.update({
        "effect_allele_dosage": dosage,
        "call_status": "pass",
        "callable": True,
        "quality_note": "覆盖和基因型质量通过。",
    })
    return base


def direct_interpretation(definition: dict[str, str], result: dict[str, object]) -> str:
    if not result["callable"]:
        return "本次WES不能可靠评价该位点。"
    dosage = int(result["effect_allele_dosage"])
    if dosage == 0:
        return definition.get("reference_text", "")
    if dosage == 1:
        return definition.get("heterozygous_text", "")
    return definition.get("homozygous_text", "")


def safe_weight(value: str) -> float | None:
    parsed = float_value(value)
    return parsed if parsed is not None and math.isfinite(parsed) else None


def command_score(args: argparse.Namespace) -> int:
    direct_definitions = read_tsv(args.direct_traits)
    loci_definitions = read_tsv(args.pgs_loci)
    score_definitions = {row["score_id"]: row for row in read_tsv(args.pgs_scores)}
    sample_name, calls = parse_vcf(args.vcf, args.sample)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    direct_results = []
    for definition in direct_definitions:
        key = (normalize_chrom(definition["chrom"]), int(definition["pos_grch38"]))
        result = evaluate_locus(definition, calls.get(key), args.min_dp, args.min_gq)
        result["interpretation"] = direct_interpretation(definition, result)
        direct_results.append(result)

    locus_results = []
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for definition in loci_definitions:
        key = (normalize_chrom(definition["chrom"]), int(definition["pos_grch38"]))
        result = evaluate_locus(definition, calls.get(key), args.min_dp, args.min_gq)
        locus_results.append(result)
        grouped[definition["score_id"]].append(result)

    score_results = []
    for score_id, definition in score_definitions.items():
        rows = grouped.get(score_id, [])
        callable_rows = [row for row in rows if row["callable"]]
        call_rate = len(callable_rows) / len(rows) if rows else 0.0
        weighted = []
        missing_weight = False
        for row in callable_rows:
            weight = safe_weight(str(row.get("effect_weight", "")))
            if weight is None and str(row.get("weight_type", "")).lower() == "unweighted":
                weight = 1.0
            if weight is None:
                missing_weight = True
                continue
            weighted.append(int(row["effect_allele_dosage"]) * weight)
        raw_score = sum(weighted) if weighted and not missing_weight else None
        if call_rate < args.min_score_call_rate:
            status = "withheld_low_coverage"
            note = f"可调用率{call_rate:.1%}低于{args.min_score_call_rate:.0%}，不计算评分。"
            reported_raw_score = None
        elif missing_weight or raw_score is None:
            status = "withheld_missing_weight"
            note = "评分权重不完整，不计算评分。"
            reported_raw_score = None
        else:
            status = "raw_score_only"
            note = "仅输出原始加权分；缺少经验证的人群参考分布，不转换百分位或风险等级。"
            reported_raw_score = raw_score
        score_results.append({
            **definition,
            "panel_loci": len(rows),
            "callable_loci": len(callable_rows),
            "call_rate": round(call_rate, 6),
            "raw_score": "" if reported_raw_score is None else round(reported_raw_score, 8),
            "interpretation_status": status,
            "interpretation_note": note,
        })

    direct_fields = [
        "trait_id", "trait_name_zh", "category", "gene", "rsid", "chrom",
        "pos_grch38", "effect_allele", "other_allele", "genotype", "depth", "gq",
        "effect_allele_dosage", "call_status", "callable", "interpretation",
        "evidence_level", "display_level", "caution", "source", "source_url", "quality_note",
    ]
    locus_fields = list(loci_definitions[0]) + [
        "genotype", "depth", "gq", "effect_allele_dosage",
        "call_status", "callable", "quality_note",
    ]
    score_fields = list(next(iter(score_definitions.values()))) + [
        "panel_loci", "callable_loci", "call_rate", "raw_score",
        "interpretation_status", "interpretation_note",
    ]
    prefix = args.output_dir / sample_name
    write_tsv(Path(f"{prefix}.educational_direct_traits.tsv"), direct_results, direct_fields)
    write_tsv(Path(f"{prefix}.educational_pgs_loci.tsv"), locus_results, locus_fields)
    write_tsv(Path(f"{prefix}.educational_pgs_scores.tsv"), score_results, score_fields)

    callable_positions = {
        (row["chrom"], row["pos_grch38"])
        for row in direct_results + locus_results if row["callable"]
    }
    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sample": sample_name,
        "assembly": "GRCh38",
        "panel": {
            "direct_trait_count": len(direct_results),
            "pgs_score_count": len(score_results),
            "pgs_locus_records": len(locus_results),
            "unique_target_positions": len(panel_positions(args.direct_traits, args.pgs_loci)),
            "callable_unique_positions": len(callable_positions),
            "min_dp": args.min_dp,
            "min_gq": args.min_gq,
            "min_score_call_rate": args.min_score_call_rate,
        },
        "direct_traits": direct_results,
        "pgs_scores": score_results,
        "warnings": [
            "结果属于研究/科普用途，不构成诊断、处方、营养或生活方式建议。",
            "WES未覆盖或低质量的位点必须标记为不可评价，不能按参考基因型处理。",
            "PGS原始分不得在没有祖源匹配参考分布时转换为人群百分位或风险等级。",
        ],
    }
    Path(f"{prefix}.educational_summary.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    report = [
        f"# {sample_name} 遗传特征科普与小型PGS报告",
        "",
        "> **研究/科普版。** 不构成医学诊断、用药、营养或生活方式建议。",
        "",
        "## 面板质控",
        "",
        f"- 面板目标位置：**{payload['panel']['unique_target_positions']}**",
        f"- 达到DP/GQ要求的位置：**{payload['panel']['callable_unique_positions']}**",
        f"- 单位点科普：**{len(direct_results)}项**",
        f"- PGS Catalog小型评分：**{len(score_results)}项**",
        "",
        "## 单位点科普",
        "",
        "| 特征 | 位点 | 基因型 | DP/GQ | 状态 | 解释 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in direct_results:
        report.append(
            f"| {row['trait_name_zh']} | {row['rsid']} | {row['genotype']} | "
            f"{row['depth'] or '-'}/{row['gq'] or '-'} | {row['call_status']} | "
            f"{row['interpretation']} |"
        )
    report += [
        "",
        "## 小型PGS评分",
        "",
        "| 性状 | PGS ID | 可调用位点 | 可调用率 | 原始分 | 状态 |",
        "| --- | --- | ---: | ---: | ---: | --- |",
    ]
    for row in score_results:
        report.append(
            f"| {row['trait_name_zh']} | {row['score_id']} | "
            f"{row['callable_loci']}/{row['panel_loci']} | "
            f"{float(row['call_rate']):.1%} | {row['raw_score'] or '-'} | "
            f"{row['interpretation_status']} |"
        )
    report += [
        "",
        "## 解释限制",
        "",
        "1. WES不是全基因组芯片，许多常见非编码位点可能不在捕获区。",
        "2. 可调用率不足的评分直接停止解释，不用缺失位点补零。",
        "3. 当前仅保存原始加权分；未建立祖源匹配参考分布，不给出高/中/低风险。",
        "4. 酒精、尼古丁、BMI等行为或复杂性状受到环境和生活方式显著影响。",
    ]
    Path(f"{prefix}.educational_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"educational_summary={prefix}.educational_summary.json")
    print(f"educational_report={prefix}.educational_report.md")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    targets = subparsers.add_parser("targets")
    targets.add_argument("--direct-traits", required=True, type=Path)
    targets.add_argument("--pgs-loci", required=True, type=Path)
    targets.add_argument("--reference-fai", required=True, type=Path)
    targets.add_argument("--output-bed", required=True, type=Path)
    targets.set_defaults(func=command_targets)

    score = subparsers.add_parser("score")
    score.add_argument("--vcf", required=True, type=Path)
    score.add_argument("--direct-traits", required=True, type=Path)
    score.add_argument("--pgs-loci", required=True, type=Path)
    score.add_argument("--pgs-scores", required=True, type=Path)
    score.add_argument("--output-dir", required=True, type=Path)
    score.add_argument("--sample", default="")
    score.add_argument("--min-dp", type=int, default=10)
    score.add_argument("--min-gq", type=int, default=20)
    score.add_argument("--min-score-call-rate", type=float, default=0.8)
    score.set_defaults(func=command_score)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
