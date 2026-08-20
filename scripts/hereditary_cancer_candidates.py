#!/usr/bin/env python3
"""Build hereditary cancer syndrome candidates from germline annotations.

The output is one variant x ClinGen gene-disease relationship per row.  It is
an auditable review queue, not an automated diagnosis or penetrance estimate.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


CANCER_PATTERN = re.compile(
    r"cancer|carcinoma|neoplasm|tumou?r|polyposis|melanoma|leukemia|lymphoma|"
    r"sarcoma|blastoma|paraganglioma|pheochromocytoma|retinoblastoma|"
    r"multiple endocrine neoplasia|li-fraumeni|von hippel|cowden|"
    r"peutz-jeghers|lynch|hamartoma|malignan",
    re.I,
)
CANCER_FALSE_POSITIVE_DISEASES = {
    "congenital hypothalamic hamartoma syndrome",
    "heart defect - tongue hamartoma - polysyndactyly syndrome",
    "malignant hyperthermia of anesthesia",
    "malignant hyperthermia, susceptibility to, 1",
    "malignant hyperthermia, susceptibility to, 5",
    "normophosphatemic familial tumoral calcinosis",
    "tumoral calcinosis, hyperphosphatemic, familial, 1",
}
HIGH_IMPACT = {
    "transcript_ablation", "splice_acceptor_variant", "splice_donor_variant",
    "stop_gained", "frameshift_variant", "stop_lost", "start_lost",
}
PATHOGENIC = re.compile(r"(^|[/_| ])likely pathogenic($|[/_| ])|(^|[/_| ])pathogenic($|[/_| ])", re.I)
BENIGN = re.compile(r"benign", re.I)
UNCERTAIN = re.compile(r"uncertain|vus", re.I)


def read_tsv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        return list(reader.fieldnames or []), list(reader)


def normalized(text: str) -> str:
    return (text or "").strip()


def present(text: str) -> bool:
    return normalized(text) not in {"", ".", "NA", "N/A", "not_matched"}


def split_values(text: str) -> list[str]:
    return [value.strip() for value in re.split(r"[|;,]", text or "") if value.strip()]


def parse_float(text: str) -> float | None:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def load_clingen(path: Path) -> tuple[dict[str, list[dict[str, str]]], str]:
    rows: dict[str, list[dict[str, str]]] = defaultdict(list)
    created = "unknown"
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        for line in handle:
            if line.startswith('"ClinGen Curation Activity Summary Report - FILE CREATED:'):
                created = line.split("FILE CREATED:", 1)[1].split('"', 1)[0].strip()
            if line.lower().startswith('"gene_symbol",'):
                header = next(csv.reader([line]))
                break
        else:
            raise ValueError(f"ClinGen header not found: {path}")
        reader = csv.DictReader(handle, fieldnames=header)
        for row in reader:
            gene = normalized(row.get("gene_symbol", "")).upper()
            disease = normalized(row.get("disease_label", ""))
            if (
                not gene
                or not CANCER_PATTERN.search(disease)
                or disease.lower() in CANCER_FALSE_POSITIVE_DISEASES
            ):
                continue
            rows[gene].append(row)
    return rows, created


def load_erepo(path: Path | None) -> dict[str, list[dict[str, str]]]:
    by_gene: dict[str, list[dict[str, str]]] = defaultdict(list)
    if not path or not path.is_file():
        return by_gene
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            if normalized(row.get("Retracted", "")).lower() == "true":
                continue
            gene = normalized(row.get("HGNC Gene Symbol", "")).upper()
            if gene:
                by_gene[gene].append(row)
    return by_gene


def load_mim2gene(path: Path | None) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = defaultdict(list)
    if not path or not path.is_file():
        return mapping
    with path.open(encoding="utf-8-sig", errors="replace") as handle:
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            mim, entry_type, _, symbol = parts[:4]
            if symbol and symbol != "-" and entry_type in {"gene", "gene/phenotype"}:
                mapping[symbol.upper()].append(mim)
    return mapping


def load_omim_diseases(genemap2: Path | None, morbidmap: Path | None) -> dict[str, list[dict[str, str]]]:
    result: dict[str, list[dict[str, str]]] = defaultdict(list)
    if morbidmap and morbidmap.is_file():
        with morbidmap.open(encoding="utf-8-sig", errors="replace") as handle:
            for line in handle:
                if not line.strip() or line.startswith("#"):
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 4:
                    continue
                phenotype, symbols, mim, cytoband = parts[:4]
                for gene in re.split(r"[, ]+", symbols):
                    if gene:
                        result[gene.upper()].append({
                            "phenotype": phenotype, "phenotype_mim": mim,
                            "cytoband": cytoband, "source": "morbidmap",
                        })
    if genemap2 and genemap2.is_file():
        header: list[str] | None = None
        with genemap2.open(encoding="utf-8-sig", errors="replace") as handle:
            for line in handle:
                if line.startswith("# Chromosome"):
                    header = line[2:].rstrip("\n").split("\t")
                    break
            if header:
                reader = csv.DictReader(handle, fieldnames=header, delimiter="\t")
                for row in reader:
                    gene = normalized(row.get("Approved Gene Symbol", "")).upper()
                    phenotypes = normalized(row.get("Phenotypes", ""))
                    if gene and phenotypes:
                        result[gene].append({
                            "phenotype": phenotypes,
                            "phenotype_mim": normalized(row.get("Mim Number", "")),
                            "cytoband": normalized(row.get("Cyto Location", "")),
                            "source": "genemap2",
                        })
    return result


def exact_erepo_matches(variant: dict[str, str], rows: list[dict[str, str]]) -> list[dict[str, str]]:
    query = {
        normalized(variant.get("hgvsc", "")), normalized(variant.get("hgvsp", "")),
        normalized(variant.get("rsid", "")),
    } - {"", "."}
    matches = []
    for row in rows:
        expressions = set(split_values(row.get("HGVS Expressions", "")))
        variation = normalized(row.get("Variation", ""))
        if variation:
            expressions.add(variation)
        if query & expressions:
            matches.append(row)
    return matches


def supported_relation(relation: dict[str, str]) -> bool:
    validity = normalized(
        relation.get("gene_disease_validity_assertion_classifications", "")
    ).lower()
    actionability = normalized(
        relation.get("actionability_assertion_classifications", "")
    ).lower()
    rejected = ("refuting", "disput", "no known disease relationship")
    if any(term in validity for term in rejected):
        return False
    return any(term in validity for term in ("definitive", "strong", "moderate")) or any(
        term in actionability for term in ("definitive", "strong")
    )


def classification(variant: dict[str, str], erepo: list[dict[str, str]]) -> tuple[str, str]:
    clinvar = normalized(variant.get("clinvar_significance", ""))
    expert = "|".join(normalized(row.get("Assertion", "")) for row in erepo)
    af = parse_float(variant.get("max_population_af", ""))
    quality = normalized(variant.get("quality_status", ""))
    if quality and quality not in {"通过", "pass", "PASS"}:
        return "not_candidate", "质量过滤未通过"
    has_pathogenic = bool(PATHOGENIC.search(clinvar) or PATHOGENIC.search(expert))
    has_benign = bool(BENIGN.search(clinvar) or BENIGN.search(expert))
    if has_pathogenic and not has_benign:
        return "authoritative_pathogenic_candidate", "ClinVar或ClinGen专家组P/LP"
    if has_pathogenic and has_benign:
        return "conflicting_classification_review", "P/LP与良性证据冲突，禁止自动报告"
    if has_benign:
        return "not_candidate", "存在良性/可能良性分类且无P/LP证据"
    if (UNCERTAIN.search(clinvar) or UNCERTAIN.search(expert)) and (af is None or af <= 0.01):
        return "vus_review_only", "VUS不得用于患癌风险判定"
    consequences = set(split_values(variant.get("consequence", "")))
    if consequences & HIGH_IMPACT and (af is None or af <= 0.001):
        return "rare_high_impact_review", "罕见高影响变异，尚需人工ACMG分类"
    return "not_candidate", "不满足候选规则"


def write_tsv(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def relation_catalog(clingen: dict[str, list[dict[str, str]]]) -> list[dict[str, str]]:
    by_disease: dict[str, list[dict[str, str]]] = defaultdict(list)
    for relations in clingen.values():
        for relation in relations:
            if supported_relation(relation):
                by_disease[normalized(relation.get("disease_label", ""))].append(relation)

    catalog: list[dict[str, str]] = []
    for disease, relations in sorted(by_disease.items(), key=lambda item: item[0].casefold()):
        genes = sorted({normalized(row.get("gene_symbol", "")).upper() for row in relations})
        values = lambda key: "|".join(sorted({
            normalized(row.get(key, "")) for row in relations if normalized(row.get(key, ""))
        })) or "."
        catalog.append({
            "clingen_disease": disease,
            "mondo_id": values("mondo_id"),
            "genes": "|".join(genes),
            "gene_count": str(len(genes)),
            "inheritance": values("mode_of_inheritance"),
            "gene_disease_validity": values("gene_disease_validity_assertion_classifications"),
            "actionability": values("actionability_assertion_classifications"),
            "relation_count": str(len(relations)),
        })
    return catalog


def patient_disease_matrix(
    sample: str,
    catalog: list[dict[str, str]],
    candidate_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    by_disease: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in candidate_rows:
        by_disease[row["clingen_disease"]].append(row)

    matrix: list[dict[str, str]] = []
    for disease in catalog:
        matches = by_disease.get(disease["clingen_disease"], [])
        statuses = {row["candidate_status"] for row in matches}
        if "authoritative_pathogenic_candidate" in statuses:
            evidence = "P/LP_candidate"
            patient_status = "检出致病/可能致病的潜在遗传疾病匹配"
            risk_text = "检出可能相关的致病/可能致病胚系变异"
        elif "conflicting_classification_review" in statuses:
            evidence = "conflicting_classification"
            patient_status = "致病性证据冲突，需人工复核"
            risk_text = "当前证据冲突，不能判定遗传风险"
        elif "vus_review_only" in statuses:
            evidence = "VUS"
            patient_status = "潜在遗传疾病匹配（VUS）"
            risk_text = "当前证据不足以判定遗传风险升高"
        elif "rare_high_impact_review" in statuses:
            evidence = "rare_high_impact_review"
            patient_status = "检出罕见高影响候选，需完成ACMG分类"
            risk_text = "当前证据不足以判定遗传风险升高"
        else:
            evidence = "no_reportable_PLP"
            patient_status = "未见明确遗传风险升高证据"
            risk_text = "本次检测未发现与该疾病相关的明确致病/可能致病胚系变异"

        matrix.append({
            "sample": sample,
            **disease,
            "patient_matching_genes": "|".join(sorted({row["gene"] for row in matches})) or ".",
            "patient_variants": "|".join(
                f'{row["gene"]} {row["hgvsc"]} {row["hgvsp"]}' for row in matches
            ) or ".",
            "patient_clinvar_classifications": "|".join(sorted({
                row["clinvar_significance"] for row in matches
            })) or ".",
            "patient_evidence_level": evidence,
            "patient_status": patient_status,
            "report_risk_text": risk_text,
            "clinical_note": (
                "不等同于已证实风险与一般人群完全相同；仍需结合家族史、覆盖范围及非SNV/indel变异"
                if not matches
                else "VUS表示临床意义未明，不能单独用于诊断、风险预测或家系筛查"
            ),
        })
    return matrix


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--germline-all", required=True, type=Path)
    parser.add_argument("--clingen-summary", required=True, type=Path)
    parser.add_argument("--clingen-erepo", type=Path)
    parser.add_argument("--mim2gene", type=Path)
    parser.add_argument("--omim-genemap2", type=Path)
    parser.add_argument("--omim-morbidmap", type=Path)
    parser.add_argument("--output-prefix", required=True, type=Path)
    parser.add_argument("--sample", required=True)
    args = parser.parse_args()

    _, variants = read_tsv(args.germline_all)
    clingen, clingen_created = load_clingen(args.clingen_summary)
    erepo = load_erepo(args.clingen_erepo)
    mim_ids = load_mim2gene(args.mim2gene)
    omim = load_omim_diseases(args.omim_genemap2, args.omim_morbidmap)
    detailed_omim_available = bool(omim)

    output: list[dict[str, str]] = []
    status_counts: dict[str, int] = defaultdict(int)
    for variant in variants:
        gene = normalized(variant.get("gene", "")).upper()
        if gene not in clingen:
            continue
        expert_matches = exact_erepo_matches(variant, erepo.get(gene, []))
        candidate_status, candidate_reason = classification(variant, expert_matches)
        if candidate_status == "not_candidate":
            continue
        for relation in clingen[gene]:
            if not supported_relation(relation):
                continue
            omim_rows = omim.get(gene, [])
            row = {
                "sample": args.sample,
                "variant_key": normalized(variant.get("variant_key", "")),
                "gene": gene,
                "rsid": normalized(variant.get("rsid", "")) or ".",
                "genotype": normalized(variant.get("genotype", "")),
                "depth": normalized(variant.get("depth", "")),
                "allele_fraction": normalized(variant.get("allele_fraction", "")),
                "consequence": normalized(variant.get("consequence", "")),
                "hgvsc": normalized(variant.get("hgvsc", "")),
                "hgvsp": normalized(variant.get("hgvsp", "")),
                "clinvar_significance": normalized(variant.get("clinvar_significance", "")),
                "clinvar_disease": normalized(variant.get("clinvar_disease", "")),
                "clinvar_review_status": normalized(variant.get("clinvar_review_status", "")),
                "gnomad_max_af": normalized(variant.get("max_population_af", "")),
                "quality_status": normalized(variant.get("quality_status", "")),
                "candidate_status": candidate_status,
                "candidate_reason": candidate_reason,
                "clingen_disease": normalized(relation.get("disease_label", "")),
                "clingen_mondo_id": normalized(relation.get("mondo_id", "")),
                "inheritance": normalized(relation.get("mode_of_inheritance", "")),
                "clingen_validity": normalized(relation.get("gene_disease_validity_assertion_classifications", "")) or ".",
                "clingen_actionability": normalized(relation.get("actionability_assertion_classifications", "")) or ".",
                "clingen_haploinsufficiency": normalized(relation.get("dosage_haploinsufficiency_assertion", "")) or ".",
                "clingen_triplosensitivity": normalized(relation.get("dosage_triplosensitivity_assertion", "")) or ".",
                "clingen_report": normalized(relation.get("gene_disease_validity_assertion_reports", "")) or normalized(relation.get("gene_url", "")),
                "clingen_expert_assertion": "|".join(sorted({normalized(x.get("Assertion", "")) for x in expert_matches if normalized(x.get("Assertion", ""))})) or ".",
                "clingen_expert_panel": "|".join(sorted({normalized(x.get("Expert Panel", "")) for x in expert_matches if normalized(x.get("Expert Panel", ""))})) or ".",
                "clingen_expert_summary": "|".join(normalized(x.get("Summary of interpretation", "")) for x in expert_matches if normalized(x.get("Summary of interpretation", ""))) or ".",
                "clingen_erepo_links": "|".join(normalized(x.get("Evidence Repo Link", "")) for x in expert_matches if normalized(x.get("Evidence Repo Link", ""))) or ".",
                "omim_gene_mim_ids": "|".join(sorted(set(mim_ids.get(gene, [])))) or ".",
                "omim_phenotypes": "|".join(sorted({x["phenotype"] for x in omim_rows})) or ".",
                "omim_phenotype_mim_ids": "|".join(sorted({x["phenotype_mim"] for x in omim_rows if x["phenotype_mim"]})) or ".",
                "omim_annotation_status": "detailed" if detailed_omim_available and omim_rows else ("not_matched" if detailed_omim_available else "identifier_mapping_only"),
                "risk_interpretation": (
                    "遗传性肿瘤易感候选，需遗传学人工复核和正交验证"
                    if candidate_status == "authoritative_pathogenic_candidate"
                    else "致病性证据冲突，禁止自动生成风险结论"
                    if candidate_status == "conflicting_classification_review"
                    else "VUS，不得用于患癌风险判定"
                    if candidate_status == "vus_review_only"
                    else "罕见高影响候选，需完成人工ACMG分类"
                ),
                "absolute_cancer_risk": "not_calculated",
                "reportability": "manual_review_required",
            }
            output.append(row)
            status_counts[candidate_status] += 1

    fields = list(output[0]) if output else [
        "sample", "variant_key", "gene", "rsid", "genotype", "depth",
        "allele_fraction", "consequence", "hgvsc", "hgvsp",
        "clinvar_significance", "clinvar_disease", "clinvar_review_status",
        "gnomad_max_af", "quality_status", "candidate_status", "candidate_reason",
        "clingen_disease", "clingen_mondo_id", "inheritance", "clingen_validity",
        "clingen_actionability", "clingen_haploinsufficiency",
        "clingen_triplosensitivity", "clingen_report",
        "clingen_expert_assertion", "clingen_expert_panel",
        "clingen_expert_summary", "clingen_erepo_links", "omim_gene_mim_ids",
        "omim_phenotypes", "omim_phenotype_mim_ids", "omim_annotation_status",
        "risk_interpretation", "absolute_cancer_risk", "reportability",
    ]
    args.output_prefix.parent.mkdir(parents=True, exist_ok=True)
    table = args.output_prefix.with_suffix(".hereditary_cancer_candidates.tsv")
    write_tsv(table, output, fields)
    catalog = relation_catalog(clingen)
    catalog_path = args.output_prefix.with_suffix(".hereditary_cancer_disease_catalog.tsv")
    catalog_fields = list(catalog[0]) if catalog else [
        "clingen_disease", "mondo_id", "genes", "gene_count", "inheritance",
        "gene_disease_validity", "actionability", "relation_count",
    ]
    write_tsv(catalog_path, catalog, catalog_fields)
    matrix = patient_disease_matrix(args.sample, catalog, output)
    matrix_path = args.output_prefix.with_suffix(".hereditary_cancer_patient_matrix.tsv")
    matrix_fields = list(matrix[0]) if matrix else [
        "sample", *catalog_fields, "patient_matching_genes", "patient_variants",
        "patient_clinvar_classifications", "patient_evidence_level",
        "patient_status", "report_risk_text", "clinical_note",
    ]
    write_tsv(matrix_path, matrix, matrix_fields)
    matrix_status_counts = defaultdict(int)
    for row in matrix:
        matrix_status_counts[row["patient_evidence_level"]] += 1
    summary = {
        "sample": args.sample,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "research_development_not_clinically_reviewed",
        "input_germline_variants": len(variants),
        "clingen_cancer_genes": len(clingen),
        "candidate_rows": len(output),
        "candidate_status_counts": dict(status_counts),
        "clingen_release": clingen_created,
        "clingen_summary": str(args.clingen_summary),
        "clingen_erepo": str(args.clingen_erepo or ""),
        "omim_mim2gene": str(args.mim2gene or ""),
        "omim_detailed_available": detailed_omim_available,
        "omim_status": "detailed" if detailed_omim_available else "identifier_mapping_only_requires_genemap2_or_morbidmap",
        "absolute_risk_status": "not_calculated",
        "high_confidence_cancer_disease_count": len(catalog),
        "patient_disease_status_counts": dict(matrix_status_counts),
        "disease_catalog": str(catalog_path),
        "patient_disease_matrix": str(matrix_path),
        "negative_risk_wording": "未见明确遗传风险升高证据",
        "classification_definitions": {
            "P": "Pathogenic，致病",
            "LP": "Likely Pathogenic，可能致病",
            "VUS": "Variant of Uncertain Significance，临床意义未明",
        },
    }
    summary_path = args.output_prefix.with_suffix(".hereditary_cancer_summary.json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"hereditary_cancer_candidate_rows={len(output)}")
    print(f"table={table}")
    print(f"disease_catalog={catalog_path}")
    print(f"patient_disease_matrix={matrix_path}")
    print(f"summary={summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
