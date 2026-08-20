#!/usr/bin/env python3
"""Create auditable germline candidate tables and a Chinese Markdown report.

This program prioritizes exact ClinVar matches and explicit local resources. It
does not assign a de-novo ACMG/AMP classification and does not turn in-silico
predictions into a clinical diagnosis.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping, Sequence


MISSING = {"", ".", "-", "NA", "N/A", "None", "null"}


def read_tsv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        return list(reader.fieldnames or []), list(reader)


def first(row: Mapping[str, str], *names: str) -> str:
    for name in names:
        value = (row.get(name) or "").strip()
        if value not in MISSING:
            return value
    return ""


def values_by_name(row: Mapping[str, str], patterns: Sequence[str]) -> list[str]:
    values: list[str] = []
    for name, value in row.items():
        upper = name.upper()
        if any(pattern in upper for pattern in patterns):
            cleaned = (value or "").strip()
            if cleaned not in MISSING and cleaned not in values:
                values.append(cleaned)
    return values


def unique_join(values: Iterable[str], sep: str = "；") -> str:
    result: list[str] = []
    for value in values:
        value = value.strip()
        if value and value not in MISSING and value not in result:
            result.append(value)
    return sep.join(result) if result else "."


def to_float(value: str) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def numeric_values(value: str) -> Iterable[float]:
    for token in re.split(r"[,|;&]", value or ""):
        number = to_float(token.strip())
        if number is not None and 0 <= number <= 1:
            yield number


def population_af(row: Mapping[str, str]) -> float | None:
    selected: list[float] = []
    direct = [
        "VEP_MAX_AF", "VEP_GNOMADE_AF", "VEP_GNOMADG_AF",
        "ANNOVAR_GNOMAD41_GENOME_AF", "ANNOVAR_GNOMAD41_EXOME_AF",
    ]
    for name in direct:
        selected.extend(numeric_values(row.get(name, "")))
    for name, value in row.items():
        upper = name.upper()
        if not upper.startswith("EXTERNAL_"):
            continue
        if not any(source in upper for source in ("GNOMAD", "CHINAMAP", "1000G", "TOGOVAR")):
            continue
        if "AF" in upper and not upper.endswith(("_VERSION", "_ASSEMBLY", "_LICENSE")):
            selected.extend(numeric_values(value))
    return max(selected) if selected else None


def row_gene(row: Mapping[str, str]) -> str:
    value = first(
        row,
        "VEP_SYMBOL",
        "ANNOVAR_Gene.refGeneWithVer",
        "ANNOVAR_Gene.refGene",
    )
    return re.split(r"[,;|/]", value)[0].strip().upper() if value else "."


def row_rsids(row: Mapping[str, str]) -> list[str]:
    raw = " ".join([
        first(row, "VCF_ID"),
        first(row, "VEP_Existing_variation"),
        first(row, "ANNOVAR_avsnp151"),
    ])
    return list(dict.fromkeys(re.findall(r"\brs\d+\b", raw, flags=re.IGNORECASE)))


def clinvar_summary(row: Mapping[str, str]) -> tuple[str, str, str]:
    significance = unique_join(values_by_name(row, ["CLNSIG", "CLIN_SIG"]))
    disease = unique_join(values_by_name(row, ["CLNDN", "DISEASE_NAME"]))
    review = unique_join(values_by_name(row, ["CLNREVSTAT", "REVIEW_STATUS"]))
    return significance, disease, review


def clinvar_is_pathogenic(significance: str) -> bool:
    normalized = significance.lower().replace(" ", "_")
    if any(term in normalized for term in ("conflict", "uncertain", "benign")):
        return False
    return "pathogenic" in normalized


def population_frequency_allows_monogenic_candidate(
    candidate: Mapping[str, str], max_population_af: float
) -> bool:
    value = to_float(candidate.get("max_population_af", ""))
    return value is None or value <= max_population_af


def genotype_dosage(gt: str) -> tuple[int | None, int | None]:
    alleles = re.split(r"[/|]", gt)
    if not alleles or any(not allele.isdigit() for allele in alleles):
        return None, None
    return sum(allele != "0" for allele in alleles), len(alleles)


def quality_summary(row: Mapping[str, str], args: argparse.Namespace) -> tuple[str, list[str]]:
    gt = first(row, "VCF_TUMOR_GT")
    dp = to_float(first(row, "VCF_TUMOR_DP"))
    gq = to_float(first(row, "VCF_TUMOR_GQ"))
    alt_reads = to_float(first(row, "VCF_TUMOR_ALT_reads"))
    af = to_float(first(row, "VCF_TUMOR_AF"))
    dosage, ploidy = genotype_dosage(gt)
    failures: list[str] = []
    if dp is not None and dp < args.min_dp:
        failures.append(f"DP<{args.min_dp}")
    if gq is not None and gq < args.min_gq:
        failures.append(f"GQ<{args.min_gq}")
    if alt_reads is not None and alt_reads < args.min_alt_reads:
        failures.append(f"ALT reads<{args.min_alt_reads}")
    if dosage == 1 and ploidy == 2 and af is not None:
        if af < args.min_het_ab or af > args.max_het_ab:
            failures.append(
                f"杂合等位基因平衡不在{args.min_het_ab:.2f}-{args.max_het_ab:.2f}"
            )
    missing = [
        name for name, value in (("DP", dp), ("GQ", gq), ("ALT reads", alt_reads))
        if value is None
    ]
    if failures:
        return "未通过", failures
    if missing:
        return "待复核", [f"缺少{','.join(missing)}"]
    return "通过", []


def load_acmg_genes(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    _, rows = read_tsv(path)
    return {(row.get("gene") or "").upper() for row in rows if row.get("gene")}


def load_gene_set(path: Path | None) -> set[str]:
    if path is None or not path.is_file():
        return set()
    return {
        line.strip().upper()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }


def load_gene_disease(path: Path | None) -> dict[str, list[dict[str, str]]]:
    if path is None or not path.is_file():
        return {}
    _, rows = read_tsv(path)
    result: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        gene = (row.get("gene") or "").upper()
        if gene:
            result.setdefault(gene, []).append(row)
    return result


def candidate_row(row: Mapping[str, str], args: argparse.Namespace) -> dict[str, str]:
    significance, disease, review = clinvar_summary(row)
    pop_af = population_af(row)
    quality, reasons = quality_summary(row, args)
    gt = first(row, "VCF_TUMOR_GT")
    return {
        "variant_key": first(row, "variant_key"),
        "gene": row_gene(row),
        "rsid": ",".join(row_rsids(row)) or ".",
        "genotype": gt or ".",
        "depth": first(row, "VCF_TUMOR_DP") or ".",
        "gq": first(row, "VCF_TUMOR_GQ") or ".",
        "alt_reads": first(row, "VCF_TUMOR_ALT_reads") or ".",
        "allele_fraction": first(row, "VCF_TUMOR_AF") or ".",
        "consequence": first(row, "VEP_Consequence", "VEP_all_consequences") or ".",
        "hgvsc": first(row, "VEP_HGVSc") or ".",
        "hgvsp": first(row, "VEP_HGVSp") or ".",
        "clinvar_significance": significance,
        "clinvar_disease": disease,
        "clinvar_review_status": review,
        "max_population_af": "." if pop_af is None else f"{pop_af:.8g}",
        "population_af_status": (
            "缺失，待复核"
            if pop_af is None
            else "高于通用阈值，需按疾病特异规则复核"
            if pop_af > args.max_population_af
            else "未超过通用候选阈值"
        ),
        "quality_status": quality,
        "quality_notes": "；".join(reasons) if reasons else ".",
        "annotation_source": "VEP+ANNOVAR+registered exact-match resources",
    }


def write_tsv(path: Path, rows: list[dict[str, str]], fields: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, ".") for field in fields})


def md_cell(value: object) -> str:
    return str(value if value not in (None, "") else ".").replace("|", "\\|").replace("\n", " ")


def md_table(rows: Sequence[Mapping[str, str]], fields: Sequence[tuple[str, str]]) -> str:
    if not rows:
        return "本节未发现满足自动筛选条件的候选结果。\n"
    lines = [
        "| " + " | ".join(label for _, label in fields) + " |",
        "| " + " | ".join("---" for _ in fields) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(md_cell(row.get(name, ".")) for name, _ in fields) + " |")
    return "\n".join(lines) + "\n"


def build_report(
    args: argparse.Namespace,
    total_rows: int,
    pathogenic: list[dict[str, str]],
    acmg: list[dict[str, str]],
    carriers: list[dict[str, str]],
    pgx: list[dict[str, str]],
    traits: list[dict[str, str]],
    vus: list[dict[str, str]],
) -> str:
    now = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    report_status = "研究/开发版，未经临床审核"
    lines = [
        f"# {args.sample} 胚系遗传分析报告",
        "",
        f"> **报告状态：{report_status}。** 本报告为自动化候选整理，不构成医学诊断、用药处方或饮酒建议。",
        "",
        "## 1. 样本与分析信息",
        "",
        "| 项目 | 内容 |",
        "| --- | --- |",
        f"| 样本编号 | {args.sample} |",
        "| 样本来源 | 配对正常样本（建议为外周血或其他非肿瘤组织） |",
        "| 参考基因组 | GRCh38 |",
        f"| 流程版本 | {args.pipeline_version} |",
        f"| 报告时间 | {now} |",
        f"| 输入高可信变异 | {total_rows} |",
        "| 注释体系 | Ensembl VEP 115、ANNOVAR、ClinVar及本地注册人群数据库 |",
        "",
        "## 2. 结论摘要",
        "",
        f"- ClinVar致病/可能致病候选：**{len(pathogenic)}**",
        f"- ACMG SF v3.3基因候选：**{len(acmg)}**",
        f"- 隐性遗传病携带者候选：**{len(carriers)}**",
        f"- ClinPGx精确rsID匹配：**{len(pgx)}**",
        f"- 趣味性状高证据位点匹配：**{len(traits)}**",
        "",
    ]
    if not args.secondary_findings_consent:
        lines.extend([
            "> 未记录受检者对次要发现的知情同意。ACMG SF候选仅供内部复核，不应发布到患者报告。",
            "",
        ])
    lines.extend([
        "## 3. 单基因病相关候选",
        "",
        md_table(pathogenic, [
            ("gene", "基因"), ("variant_key", "变异"), ("genotype", "基因型"),
            ("hgvsc", "HGVS.c"), ("hgvsp", "HGVS.p"),
            ("clinvar_significance", "ClinVar分类"),
            ("clinvar_disease", "相关疾病"), ("clinvar_review_status", "审核状态"),
            ("max_population_af", "最大人群AF"), ("population_af_status", "频率提示"),
            ("quality_status", "质量"),
        ]),
        "",
        "说明：此表只复用ClinVar既有分类，不代表本流程独立完成了ACMG/AMP致病性分类。",
        "",
        "## 4. ACMG可干预次要发现",
        "",
        md_table(acmg, [
            ("gene", "基因"), ("variant_key", "变异"), ("hgvsp", "蛋白改变"),
            ("clinvar_significance", "ClinVar分类"), ("release_status", "发布状态"),
        ]),
        "",
        "## 5. 隐性遗传病携带状态",
        "",
        md_table(carriers, [
            ("gene", "基因"), ("disease", "疾病"), ("inheritance", "遗传方式"),
            ("variant_key", "变异"), ("genotype", "基因型"),
            ("clinvar_significance", "ClinVar分类"), ("evidence", "基因-疾病证据"),
        ]),
        "",
        "携带者通常不等于患病。生育相关解释需要结合伴侣检测、家系验证和遗传咨询。",
        "",
        "## 6. 药物基因组候选",
        "",
        md_table(pgx, [
            ("gene", "基因"), ("rsid", "位点"), ("genotype", "基因型"),
            ("chemicals", "药物/化合物"), ("phenotypes", "表型"),
            ("evidence_level", "证据等级"),
        ]),
        "",
        "WES不能可靠替代复杂药物基因专用检测，例如CYP2D6拷贝数、杂合结构和完整星号等位基因分型。",
        "",
        "## 7. 遗传特征科普",
        "",
        md_table(traits, [
            ("trait_name", "特征"), ("gene", "基因"), ("rsid", "位点"),
            ("genotype", "基因型"), ("interpretation", "科普解释"),
            ("evidence_level", "证据等级"),
        ]),
        "",
        "趣味性状属于科普内容，不应与致病性结果混排，也不能据此确定安全饮酒量或生活方式。",
        "",
    ])
    if args.report_vus:
        lines.extend([
            "## 8. 意义未明变异（VUS）",
            "",
            md_table(vus, [
                ("gene", "基因"), ("variant_key", "变异"), ("hgvsc", "HGVS.c"),
                ("hgvsp", "HGVS.p"), ("clinvar_significance", "ClinVar分类"),
            ]),
            "",
            "VUS不能用于确诊、排除诊断、预测患病，也不应直接指导治疗或家系干预。",
            "",
        ])
    lines.extend([
        "## 9. 方法学限制",
        "",
        "- WES主要覆盖捕获BED内的外显子区域，不能排除BED外、深内含子和调控区变异。",
        "- 对重复扩增、复杂结构变异、部分拷贝数变异、线粒体变异及高同源区域能力有限。",
        "- 正常血液可能存在克隆性造血；肿瘤污染或样本混淆也可能影响胚系判断。",
        "- 未检出候选结果不等于没有遗传风险。",
        "- 自动注释会随ClinVar、ClinGen和人群数据库版本更新而变化。",
        "",
        "## 10. 审核与发布要求",
        "",
        "1. 核对样本身份、性别、家族史、检测目的和次要发现知情同意。",
        "2. 对拟报告变异进行IGV复核，必要时使用Sanger或其他正交方法确认。",
        "3. 按疾病特异性ClinGen规则或ACMG/AMP框架完成人工分类。",
        "4. 由具备资质的遗传学专业人员审核后，才能进入正式患者报告。",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--pipeline-version", default="1.0.0")
    parser.add_argument("--acmg-genes", type=Path)
    parser.add_argument("--acmg-biallelic-genes", type=Path)
    parser.add_argument("--traits", type=Path)
    parser.add_argument("--gene-disease", type=Path)
    parser.add_argument("--secondary-findings-consent", action="store_true")
    parser.add_argument("--report-vus", action="store_true")
    parser.add_argument("--max-population-af", type=float, default=0.01)
    parser.add_argument("--min-dp", type=int, default=10)
    parser.add_argument("--min-gq", type=int, default=20)
    parser.add_argument("--min-alt-reads", type=int, default=3)
    parser.add_argument("--min-het-ab", type=float, default=0.20)
    parser.add_argument("--max-het-ab", type=float, default=0.80)
    args = parser.parse_args()

    _, source_rows = read_tsv(args.annotations)
    acmg_genes = load_acmg_genes(args.acmg_genes or Path(""))
    acmg_biallelic = load_gene_set(args.acmg_biallelic_genes)
    gene_disease = load_gene_disease(args.gene_disease)
    candidates = [candidate_row(row, args) for row in source_rows]

    pathogenic: list[dict[str, str]] = []
    vus: list[dict[str, str]] = []
    for source, candidate in zip(source_rows, candidates):
        if (
            clinvar_is_pathogenic(candidate["clinvar_significance"])
            and candidate["quality_status"] != "未通过"
            and population_frequency_allows_monogenic_candidate(
                candidate, args.max_population_af
            )
        ):
            pathogenic.append({**candidate, "_source": source})
        if "uncertain" in candidate["clinvar_significance"].lower():
            vus.append(candidate)

    acmg: list[dict[str, str]] = []
    for row in pathogenic:
        if row["gene"] in acmg_genes:
            dosage, ploidy = genotype_dosage(row["genotype"])
            if row["gene"] in acmg_biallelic and not (
                dosage == 2 and ploidy == 2
            ):
                continue
            acmg.append({
                **{key: value for key, value in row.items() if key != "_source"},
                "release_status": (
                    "待人工审核"
                    if args.secondary_findings_consent
                    else "未取得次要发现同意，禁止发布"
                ),
            })

    carriers: list[dict[str, str]] = []
    for row in pathogenic:
        dosage, ploidy = genotype_dosage(row["genotype"])
        if dosage != 1 or ploidy != 2:
            continue
        for relation in gene_disease.get(row["gene"], []):
            if (relation.get("inheritance") or "").upper() != "AR":
                continue
            carriers.append({
                **{key: value for key, value in row.items() if key != "_source"},
                "disease": relation.get("disease", "."),
                "inheritance": "AR",
                "evidence": relation.get("evidence", "."),
                "gene_disease_source": relation.get("source", "."),
            })

    pgx: list[dict[str, str]] = []
    for source, candidate in zip(source_rows, candidates):
        if first(source, "KNOWLEDGE_CLINPGX_MATCH_TYPE") != "exact_rsid":
            continue
        pgx.append({
            **candidate,
            "clinical_variant_type": first(source, "KNOWLEDGE_CLINPGX_TYPE") or ".",
            "chemicals": first(source, "KNOWLEDGE_CLINPGX_CHEMICALS") or ".",
            "phenotypes": first(source, "KNOWLEDGE_CLINPGX_PHENOTYPES") or ".",
            "evidence_level": first(source, "KNOWLEDGE_CLINPGX_LEVEL") or ".",
        })

    trait_rows: list[dict[str, str]] = []
    if args.traits and args.traits.is_file():
        _, definitions = read_tsv(args.traits)
        by_rsid = {
            rsid.lower(): (source, candidate)
            for source, candidate in zip(source_rows, candidates)
            for rsid in row_rsids(source)
        }
        for definition in definitions:
            rsid = (definition.get("rsid") or "").lower()
            if rsid not in by_rsid:
                continue
            source, candidate = by_rsid[rsid]
            dosage, ploidy = genotype_dosage(candidate["genotype"])
            effect = (definition.get("effect_allele") or "").upper()
            ref = first(source, "REF").upper()
            alt = first(source, "ALT").upper()
            if dosage is None or ploidy is None:
                continue
            effect_dosage = dosage if effect == alt else ploidy - dosage if effect == ref else None
            if effect_dosage is None or effect_dosage == 0:
                continue
            text_field = "heterozygous_text" if effect_dosage == 1 else "homozygous_text"
            trait_rows.append({
                "trait_id": definition.get("trait_id", "."),
                "trait_name": definition.get("trait_name_zh", "."),
                "gene": definition.get("gene", candidate["gene"]),
                "rsid": definition.get("rsid", candidate["rsid"]),
                "genotype": candidate["genotype"],
                "effect_allele_dosage": str(effect_dosage),
                "interpretation": definition.get(text_field, "."),
                "evidence_level": definition.get("evidence_level", "."),
                "caution": definition.get("caution", "."),
                "source": definition.get("source", "."),
            })

    clean_pathogenic = [
        {key: value for key, value in row.items() if key != "_source"}
        for row in pathogenic
    ]
    common_fields = list(candidates[0]) if candidates else [
        "variant_key", "gene", "rsid", "genotype", "depth", "gq", "alt_reads",
        "allele_fraction", "consequence", "hgvsc", "hgvsp",
        "clinvar_significance", "clinvar_disease", "clinvar_review_status",
        "max_population_af", "quality_status", "quality_notes", "annotation_source",
    ]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_tsv(args.output_dir / f"{args.sample}.germline_all.tsv", candidates, common_fields)
    write_tsv(
        args.output_dir / f"{args.sample}.monogenic_candidates.tsv",
        clean_pathogenic,
        common_fields,
    )
    write_tsv(
        args.output_dir / f"{args.sample}.acmg_sf_candidates.tsv",
        acmg,
        common_fields + ["release_status"],
    )
    write_tsv(
        args.output_dir / f"{args.sample}.carrier_candidates.tsv",
        carriers,
        common_fields + ["disease", "inheritance", "evidence", "gene_disease_source"],
    )
    write_tsv(
        args.output_dir / f"{args.sample}.pharmacogenomics.tsv",
        pgx,
        common_fields + [
            "clinical_variant_type", "chemicals", "phenotypes", "evidence_level"
        ],
    )
    trait_fields = [
        "trait_id", "trait_name", "gene", "rsid", "genotype",
        "effect_allele_dosage", "interpretation", "evidence_level", "caution", "source",
    ]
    write_tsv(args.output_dir / f"{args.sample}.educational_traits.tsv", trait_rows, trait_fields)

    report = build_report(
        args,
        len(source_rows),
        clean_pathogenic,
        acmg,
        carriers,
        pgx,
        trait_rows,
        vus,
    )
    report_path = args.output_dir / f"{args.sample}.germline_report.md"
    report_path.write_text(report, encoding="utf-8")
    summary = {
        "sample": args.sample,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "report_status": "research_development_not_clinically_reviewed",
        "input_variants": len(source_rows),
        "pathogenic_candidates": len(pathogenic),
        "acmg_sf_candidates": len(acmg),
        "carrier_candidates": len(carriers),
        "pharmacogenomics_matches": len(pgx),
        "educational_trait_matches": len(trait_rows),
        "secondary_findings_consent": args.secondary_findings_consent,
        "resources": {
            "acmg_sf": str(args.acmg_genes or ""),
            "acmg_sf_biallelic": str(args.acmg_biallelic_genes or ""),
            "traits": str(args.traits or ""),
            "gene_disease": str(args.gene_disease or ""),
        },
    }
    (args.output_dir / f"{args.sample}.germline_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"germline_variants={len(source_rows)}")
    print(f"pathogenic_candidates={len(pathogenic)}")
    print(f"acmg_sf_candidates={len(acmg)}")
    print(f"carrier_candidates={len(carriers)}")
    print(f"report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
