#!/usr/bin/env python3
"""Freeze a small, auditable educational PGS panel from PGS Catalog files."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path


SCORES = {
    "PGS000129": {
        "trait_name_zh": "糖化血红蛋白相关遗传评分",
        "category": "代谢指标",
        "display_level": "research",
        "caution": "不能替代血糖、糖化血红蛋白检测或糖尿病诊断。",
    },
    "PGS000192": {
        "trait_name_zh": "胆固醇水平相关遗传评分",
        "category": "血脂代谢",
        "display_level": "educational",
        "caution": "不能替代空腹血脂检测，亦不能单独指导降脂治疗。",
    },
    "PGS000755": {
        "trait_name_zh": "血尿酸水平相关遗传评分",
        "category": "代谢指标",
        "display_level": "educational",
        "caution": "尿酸受饮食、肾功能、药物和生活方式显著影响。",
    },
    "PGS000871": {
        "trait_name_zh": "胰岛素分泌相关遗传评分",
        "category": "代谢指标",
        "display_level": "research",
        "caution": "不能替代胰岛功能检查或糖尿病风险评估。",
    },
    "PGS001097": {
        "trait_name_zh": "发色相关遗传评分",
        "category": "外观特征",
        "display_level": "educational",
        "caution": "发色为多基因性状，并受年龄、染发和人群背景影响。",
    },
    "PGS000924": {
        "trait_name_zh": "胆红素代谢相关遗传评分",
        "category": "代谢指标",
        "display_level": "research",
        "caution": "不能替代肝功能与胆红素检测，也不能据此诊断代谢疾病。",
    },
    "PGS002234": {
        "trait_name_zh": "尼古丁代谢比率相关遗传评分",
        "category": "物质代谢",
        "display_level": "restricted",
        "caution": "不用于判断吸烟能力或安全量，也不替代戒烟医疗建议。",
    },
    "PGS002751": {
        "trait_name_zh": "体重指数相关遗传评分",
        "category": "体型特征",
        "display_level": "research",
        "caution": "BMI受饮食、运动、年龄和环境影响，本评分不预测个人体重。",
    },
    "PGS002826": {
        "trait_name_zh": "酒精摄入行为相关遗传评分",
        "category": "行为关联",
        "display_level": "restricted",
        "caution": "只表示来源研究中的统计关联，不能推断酒量或安全饮酒量。",
    },
    "PGS003040": {
        "trait_name_zh": "多不饱和脂肪酸水平相关遗传评分",
        "category": "营养代谢",
        "display_level": "research",
        "caution": "不能替代血液脂肪酸检测，也不直接构成膳食建议。",
    },
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def scoring_file(scores_root: Path, score_id: str) -> Path:
    matches = sorted(
        (scores_root / score_id / "ScoringFiles" / "Harmonized").glob(
            f"{score_id}_hmPOS_GRCh38.txt.gz"
        )
    )
    if len(matches) != 1:
        raise SystemExit(f"Expected one GRCh38 scoring file for {score_id}, found {len(matches)}")
    return matches[0]


def read_scoring(path: Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    metadata: dict[str, str] = {}
    data_lines: list[str] = []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#") and "=" in line:
                key, value = line.lstrip("#").rstrip("\n").split("=", 1)
                metadata[key] = value
            elif not line.startswith("#"):
                data_lines.append(line)
    return metadata, list(csv.DictReader(data_lines, delimiter="\t"))


def value(row: dict[str, str], *names: str) -> str:
    for name in names:
        item = (row.get(name) or "").strip()
        if item and item not in {"NR", "."}:
            return item
    return ""


def write_tsv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores-root", required=True, type=Path)
    parser.add_argument("--metadata-scores", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--panel-version", default="educational-pgs-v1.0")
    args = parser.parse_args()

    metadata_index = {
        row["Polygenic Score (PGS) ID"]: row
        for row in read_csv(args.metadata_scores)
    }
    score_rows: list[dict[str, object]] = []
    locus_rows: list[dict[str, object]] = []
    excluded: list[dict[str, str]] = []

    for score_id, local in SCORES.items():
        catalog = metadata_index.get(score_id)
        if not catalog:
            raise SystemExit(f"Score metadata missing: {score_id}")
        file_metadata, variants = read_scoring(scoring_file(args.scores_root, score_id))
        usable = 0
        for index, row in enumerate(variants, 1):
            chrom = value(row, "hm_chr", "chr_name")
            pos = value(row, "hm_pos", "chr_position")
            effect = value(row, "effect_allele").upper()
            if not chrom or not pos.isdigit() or not effect:
                excluded.append({
                    "score_id": score_id,
                    "source_variant": value(row, "hm_rsID", "rsID"),
                    "reason": "GRCh38 position or nucleotide effect allele unavailable",
                })
                continue
            usable += 1
            locus_rows.append({
                "panel_version": args.panel_version,
                "score_id": score_id,
                "score_variant_index": index,
                "trait_name_zh": local["trait_name_zh"],
                "category": local["category"],
                "chrom": chrom.removeprefix("chr"),
                "pos_grch38": pos,
                "rsid": value(row, "hm_rsID", "rsID"),
                "effect_allele": effect,
                "other_allele": value(row, "other_allele", "hm_inferOtherAllele").upper(),
                "effect_weight": value(row, "effect_weight"),
                "weight_type": file_metadata.get("weight_type", ""),
                "source_build": file_metadata.get("genome_build", ""),
                "harmonized_build": "GRCh38",
                "harmonization_source": value(row, "hm_source"),
                "publication_pmid": catalog.get("Publication (PMID)", ""),
                "publication_doi": catalog.get("Publication (doi)", ""),
                "display_level": local["display_level"],
                "caution": local["caution"],
            })
        expected = int(catalog["Number of Variants"])
        score_rows.append({
            "panel_version": args.panel_version,
            "score_id": score_id,
            "score_name": catalog["PGS Name"],
            "trait_reported": catalog["Reported Trait"],
            "trait_name_zh": local["trait_name_zh"],
            "mapped_trait": catalog["Mapped Trait(s) (EFO label)"],
            "mapped_trait_id": catalog["Mapped Trait(s) (EFO ID)"],
            "category": local["category"],
            "expected_variants": expected,
            "usable_grch38_loci": usable,
            "weight_type": catalog["Type of Variant Weight"],
            "development_method": catalog["PGS Development Method"],
            "publication_pmid": catalog["Publication (PMID)"],
            "publication_doi": catalog["Publication (doi)"],
            "source_ancestry": catalog["Ancestry Distribution (%) - Source of Variant Associations (GWAS)"],
            "evaluation_ancestry": catalog["Ancestry Distribution (%) - PGS Evaluation"],
            "release_date": catalog["Release Date"],
            "source_url": f"https://www.pgscatalog.org/score/{score_id}/",
            "display_level": local["display_level"],
            "caution": local["caution"],
        })

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_tsv(
        args.output_dir / "educational_pgs_scores_v1.tsv",
        score_rows,
        [
            "panel_version", "score_id", "score_name", "trait_reported", "trait_name_zh",
            "mapped_trait", "mapped_trait_id", "category", "expected_variants",
            "usable_grch38_loci", "weight_type", "development_method",
            "publication_pmid", "publication_doi", "source_ancestry",
            "evaluation_ancestry", "release_date", "source_url", "display_level", "caution",
        ],
    )
    write_tsv(
        args.output_dir / "educational_pgs_loci_v1.tsv",
        locus_rows,
        [
            "panel_version", "score_id", "score_variant_index", "trait_name_zh",
            "category", "chrom", "pos_grch38", "rsid", "effect_allele",
            "other_allele", "effect_weight", "weight_type", "source_build",
            "harmonized_build", "harmonization_source", "publication_pmid",
            "publication_doi", "display_level", "caution",
        ],
    )
    manifest = {
        "panel_version": args.panel_version,
        "source": "PGS Catalog frozen scoring files",
        "score_count": len(score_rows),
        "score_locus_count": len(locus_rows),
        "unique_grch38_position_count": len({
            (row["chrom"], row["pos_grch38"]) for row in locus_rows
        }),
        "excluded_records": excluded,
        "policy": (
            "A score is withheld when callable locus coverage is below the configured threshold. "
            "Raw scores are not converted to population percentiles without a validated ancestry-matched reference."
        ),
    }
    (args.output_dir / "educational_pgs_manifest_v1.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
