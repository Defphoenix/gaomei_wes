#!/usr/bin/env python3
"""Create auditable ClinPGx evidence and patient-level drug response tables."""

from __future__ import annotations

import argparse
import csv
import json
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping, Sequence


MISSING = {"", ".", "-", "NA", "N/A", "None", "null"}
RSID_RE = re.compile(r"\brs\d+\b", re.IGNORECASE)


def clean(value: object) -> str:
    text = str(value or "").strip()
    return "" if text in MISSING else text


def read_tsv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        return list(reader.fieldnames or []), list(reader)


def write_tsv(path: Path, fields: Sequence[str], rows: Iterable[Mapping[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, ".") for field in fields})


def zip_rows(path: Path, member_suffix: str) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with zipfile.ZipFile(path) as archive:
        members = [name for name in archive.namelist() if name.endswith(member_suffix)]
        if not members:
            return []
        with archive.open(members[0]) as raw:
            lines = (line.decode("utf-8-sig", "replace") for line in raw)
            return list(csv.DictReader(lines, delimiter="\t"))


def rsids(value: str) -> set[str]:
    return {item.lower() for item in RSID_RE.findall(value or "")}


def split_terms(value: str) -> list[str]:
    result: list[str] = []
    for item in re.split(r"[|;,]", value or ""):
        normalized = re.sub(r"\s+", " ", item.strip().lower())
        if normalized and normalized not in result:
            result.append(normalized)
    return result


def display_term(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip())


def parse_variant_key(value: str) -> tuple[str, str, str, str]:
    parts = value.split(":")
    if len(parts) >= 5:
        return parts[-4], parts[-3], parts[-2].upper(), parts[-1].upper()
    return ".", ".", ".", "."


def patient_alleles(gt: str, ref: str, alt: str) -> list[str]:
    alts = alt.split(",") if alt not in MISSING else []
    lookup = [ref] + alts
    result: list[str] = []
    for token in re.split(r"[/|]", gt or ""):
        if not token.isdigit() or int(token) >= len(lookup):
            return []
        result.append(lookup[int(token)].upper())
    return result


def genotype_text(alleles: Sequence[str]) -> str:
    return "/".join(alleles) if alleles else "."


def allele_match_status(expression: str, alleles: Sequence[str]) -> str:
    """Conservatively match simple positive-strand SNV allele expressions."""
    if not expression or not alleles or any(len(item) != 1 for item in alleles):
        return "unresolved"
    if "*" in expression or "del" in expression.lower() or "ins" in expression.lower():
        return "unresolved_haplotype"
    patient = sorted(item.upper() for item in alleles)
    exact = False
    carrier = False
    for token in re.split(r"\s*\+\s*|\s+or\s+", expression, flags=re.IGNORECASE):
        token = token.strip().upper().replace("GENOTYPE", "").replace("ALLELE", "")
        token = re.sub(r"[^ACGT/]", "", token)
        if not token:
            continue
        bases = token.split("/") if "/" in token else list(token)
        if len(bases) == 2 and sorted(bases) == patient:
            exact = True
        elif len(bases) == 1 and bases[0] in patient:
            carrier = True
    if exact:
        return "exact_genotype"
    if carrier:
        return "effect_allele_carrier"
    return "not_matched"


def evidence_domain(row: Mapping[str, str]) -> str:
    category = clean(row.get("Phenotype Category")).lower()
    detail = clean(row.get("Side effect/efficacy/other")).lower()
    domains: list[str] = []
    if "efficacy" in category or "efficacy" in detail:
        domains.append("efficacy")
    if "toxicity" in category or "side effect" in detail:
        domains.append("toxicity")
    if "metabolism" in category or "pk" in category:
        domains.append("metabolism_pk")
    if "dosage" in category:
        domains.append("dosage")
    if not domains:
        domains.append("other")
    return "|".join(domains)


def patient_effect(row: Mapping[str, str], match_status: str) -> str:
    if match_status not in {"exact_genotype", "effect_allele_carrier"}:
        return "unresolved_for_patient"
    association = clean(row.get("Is/Is Not associated")).lower()
    direction = clean(row.get("Direction of effect")).lower()
    if association.startswith("not associated"):
        return "not_associated"
    if direction in {"increased", "decreased"}:
        return direction
    if association:
        return "associated_direction_unspecified"
    return "direction_unspecified"


def source_version(path: Path) -> str:
    if not path.is_file():
        return "."
    with zipfile.ZipFile(path) as archive:
        members = [name for name in archive.namelist() if Path(name).name.startswith("CREATED_")]
        if not members:
            return "."
        return archive.read(members[0]).decode("utf-8", "replace").strip()


def summarize_effect(rows: Sequence[Mapping[str, str]], domain: str) -> tuple[str, str]:
    relevant = [row for row in rows if domain in str(row.get("evidence_domain", "")).split("|")]
    if not relevant:
        return "无匹配证据", "none"
    matched = [row for row in relevant if row.get("patient_effect") != "unresolved_for_patient"]
    if not matched:
        return f"存在{len(relevant)}条研究，但患者基因型尚未匹配", "unresolved_genotype"
    counts = Counter(str(row.get("patient_effect", "")) for row in matched)
    labels = {
        "increased": "增加",
        "decreased": "降低",
        "not_associated": "未发现关联",
        "associated_direction_unspecified": "有关联但方向未说明",
        "direction_unspecified": "方向未说明",
    }
    text = "；".join(f"{labels.get(key, key)}({value}条)" for key, value in counts.items())
    directional = {key for key in counts if key in {"increased", "decreased"}}
    status = "conflicting" if len(directional) > 1 else "patient_matched"
    return text, status


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pharmacogenomics", required=True, type=Path)
    parser.add_argument("--clinical-variants", required=True, type=Path)
    parser.add_argument("--variant-annotations", required=True, type=Path)
    parser.add_argument("--drug-labels", required=True, type=Path)
    parser.add_argument("--output-prefix", required=True, type=Path)
    parser.add_argument("--sample", required=True)
    args = parser.parse_args()

    _, candidates = read_tsv(args.pharmacogenomics)
    clinical_rows = zip_rows(args.clinical_variants, "clinicalVariants.tsv")
    annotation_sets = [
        ("var_pheno_ann", zip_rows(args.variant_annotations, "var_pheno_ann.tsv")),
        ("var_drug_ann", zip_rows(args.variant_annotations, "var_drug_ann.tsv")),
        ("var_fa_ann", zip_rows(args.variant_annotations, "var_fa_ann.tsv")),
    ]
    label_rows = zip_rows(args.drug_labels, "drugLabels.tsv")

    clinical_by_rsid: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in clinical_rows:
        for rsid in rsids(row.get("variant", "")):
            clinical_by_rsid[rsid].append(row)

    annotations_by_rsid: dict[str, list[dict[str, str]]] = defaultdict(list)
    for source, rows in annotation_sets:
        for row in rows:
            item = dict(row)
            item["_source_table"] = source
            for rsid in rsids(row.get("Variant/Haplotypes", "")):
                annotations_by_rsid[rsid].append(item)

    labels_by_gene: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in label_rows:
        for gene in split_terms(row.get("Genes", "")):
            labels_by_gene[gene.upper()].append(row)

    evidence: list[dict[str, object]] = []
    candidate_index: dict[tuple[str, str], dict[str, str]] = {}
    for candidate in candidates:
        candidate_rsids = rsids(candidate.get("rsid", ""))
        chrom, pos, ref, alt = parse_variant_key(candidate.get("variant_key", ""))
        alleles = patient_alleles(candidate.get("genotype", ""), ref, alt)
        gene = clean(candidate.get("gene")).upper()
        candidate_drugs = set(split_terms(candidate.get("chemicals", "")))
        clinical_types: set[str] = set(split_terms(candidate.get("clinical_variant_type", "")))
        for rsid in candidate_rsids:
            for clinical in clinical_by_rsid.get(rsid, []):
                candidate_drugs.update(split_terms(clinical.get("chemicals", "")))
                clinical_types.update(split_terms(clinical.get("type", "")))
            candidate_with_type = dict(candidate)
            candidate_with_type["clinical_variant_type"] = (
                "|".join(sorted(clinical_types)) if clinical_types else "."
            )
            for drug in candidate_drugs or {"."}:
                candidate_index[(candidate.get("variant_key", ""), drug)] = candidate_with_type
            for annotation in annotations_by_rsid.get(rsid, []):
                annotation_drugs = set(split_terms(annotation.get("Drug(s)", "")))
                matched_drugs = annotation_drugs & candidate_drugs
                if candidate_drugs and annotation_drugs and not matched_drugs:
                    continue
                for drug in matched_drugs or annotation_drugs or candidate_drugs or {"."}:
                    match_status = allele_match_status(annotation.get("Alleles", ""), alleles)
                    evidence.append({
                        "sample": args.sample,
                        "variant_key": candidate.get("variant_key", "."),
                        "gene": gene or ".",
                        "rsid": rsid,
                        "patient_gt": candidate.get("genotype", "."),
                        "patient_ref": ref,
                        "patient_alt": alt,
                        "patient_alleles": genotype_text(alleles),
                        "drug": display_term(drug),
                        "clinical_variant_type": candidate_with_type["clinical_variant_type"],
                        "evidence_level": candidate.get("evidence_level", "."),
                        "phenotype_category": clean(annotation.get("Phenotype Category")) or ".",
                        "evidence_domain": evidence_domain(annotation),
                        "association": clean(annotation.get("Is/Is Not associated")) or ".",
                        "direction": clean(annotation.get("Direction of effect")) or ".",
                        "patient_allele_match": match_status,
                        "patient_effect": patient_effect(annotation, match_status),
                        "annotation_alleles": clean(annotation.get("Alleles")) or ".",
                        "comparison_alleles": clean(annotation.get("Comparison Allele(s) or Genotype(s)")) or ".",
                        "metabolizer_types": clean(annotation.get("Metabolizer types")) or ".",
                        "comparison_metabolizer_types": clean(annotation.get("Comparison Metabolizer types")) or ".",
                        "phenotype": clean(annotation.get("Phenotype")) or ".",
                        "population": clean(annotation.get("Population Phenotypes or diseases")) or ".",
                        "specialty_population": clean(annotation.get("Specialty Population")) or ".",
                        "sentence": clean(annotation.get("Sentence")) or ".",
                        "notes": clean(annotation.get("Notes")) or ".",
                        "pmid": clean(annotation.get("PMID")) or ".",
                        "annotation_id": clean(annotation.get("Variant Annotation ID")) or ".",
                        "source_table": annotation.get("_source_table", "."),
                    })

    evidence_fields = [
        "sample", "variant_key", "gene", "rsid", "patient_gt", "patient_ref", "patient_alt",
        "patient_alleles", "drug", "clinical_variant_type", "evidence_level",
        "phenotype_category", "evidence_domain", "association", "direction",
        "patient_allele_match", "patient_effect", "annotation_alleles", "comparison_alleles",
        "metabolizer_types", "comparison_metabolizer_types", "phenotype", "population",
        "specialty_population", "sentence", "notes", "pmid", "annotation_id", "source_table",
    ]
    evidence_path = args.output_prefix.with_suffix(".clinpgx_evidence.tsv")
    write_tsv(evidence_path, evidence_fields, evidence)

    evidence_by_key: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for row in evidence:
        evidence_by_key[(str(row["variant_key"]), str(row["drug"]).lower())].append(row)

    summaries: list[dict[str, object]] = []
    for (variant_key, drug), candidate in sorted(candidate_index.items()):
        rows = evidence_by_key.get((variant_key, drug.lower()), [])
        gene = clean(candidate.get("gene")).upper()
        labels = []
        for label in labels_by_gene.get(gene, []):
            if drug == "." or drug in split_terms(label.get("Chemicals", "")):
                labels.append(label)
        efficacy, efficacy_status = summarize_effect(rows, "efficacy")
        toxicity, toxicity_status = summarize_effect(rows, "toxicity")
        metabolism, metabolism_status = summarize_effect(rows, "metabolism_pk")
        dosage, dosage_status = summarize_effect(rows, "dosage")
        statuses = {efficacy_status, toxicity_status, metabolism_status, dosage_status}
        conflict = "yes" if "conflicting" in statuses else "no"
        genotype_resolved = sum(
            row.get("patient_allele_match") in {"exact_genotype", "effect_allele_carrier"}
            for row in rows
        )
        summaries.append({
            "sample": args.sample,
            "gene": gene or ".",
            "variant_key": variant_key,
            "rsid": candidate.get("rsid", "."),
            "patient_genotype": candidate.get("genotype", "."),
            "drug": display_term(drug),
            "clinical_variant_type": candidate.get("clinical_variant_type", "."),
            "evidence_level": candidate.get("evidence_level", "."),
            "efficacy_effect": efficacy,
            "toxicity_effect": toxicity,
            "metabolism_pk_effect": metabolism,
            "dosage_effect": dosage,
            "evidence_conflict": conflict,
            "variant_annotation_count": len(rows),
            "patient_genotype_matched_count": genotype_resolved,
            "drug_label_count": len(labels),
            "drug_label_sources": "|".join(sorted({clean(row.get("Source")) for row in labels if clean(row.get("Source"))})) or ".",
            "drug_label_testing_level": "|".join(sorted({clean(row.get("Testing Level")) for row in labels if clean(row.get("Testing Level"))})) or ".",
            "has_prescribing_info": "yes" if any(clean(row.get("Has Prescribing Info")) for row in labels) else "no",
            "has_dosing_info": "yes" if any(clean(row.get("Has Dosing Info")) for row in labels) else "no",
            "has_alternate_drug": "yes" if any(clean(row.get("Has Alternate Drug")) for row in labels) else "no",
            "pmids": "|".join(sorted({str(row.get("pmid")) for row in rows if row.get("pmid") not in MISSING})) or ".",
            "reportability": (
                "manual_review_conflicting_evidence" if conflict == "yes"
                else "manual_review_patient_genotype_matched" if genotype_resolved
                else "research_context_only_genotype_unresolved"
            ),
        })

    summary_fields = [
        "sample", "gene", "variant_key", "rsid", "patient_genotype", "drug",
        "clinical_variant_type", "evidence_level", "efficacy_effect", "toxicity_effect",
        "metabolism_pk_effect", "dosage_effect", "evidence_conflict",
        "variant_annotation_count", "patient_genotype_matched_count", "drug_label_count",
        "drug_label_sources", "drug_label_testing_level", "has_prescribing_info",
        "has_dosing_info", "has_alternate_drug", "pmids", "reportability",
    ]
    summary_path = args.output_prefix.with_suffix(".clinpgx_patient_summary.tsv")
    write_tsv(summary_path, summary_fields, summaries)

    status = Counter(str(row["reportability"]) for row in summaries)
    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sample": args.sample,
        "input_candidate_count": len(candidates),
        "evidence_row_count": len(evidence),
        "patient_drug_summary_count": len(summaries),
        "patient_genotype_matched_summary_count": sum(int(row["patient_genotype_matched_count"] > 0) for row in summaries),
        "conflicting_summary_count": sum(row["evidence_conflict"] == "yes" for row in summaries),
        "reportability_counts": dict(status),
        "resources": {
            "clinical_variants": {"path": str(args.clinical_variants), "created": source_version(args.clinical_variants)},
            "variant_annotations": {"path": str(args.variant_annotations), "created": source_version(args.variant_annotations)},
            "drug_labels": {"path": str(args.drug_labels), "created": source_version(args.drug_labels)},
        },
        "limitations": [
            "Only simple positive-strand SNV allele expressions are assigned to the patient genotype automatically.",
            "Star alleles, haplotypes, copy-number changes and ambiguous allele expressions remain unresolved.",
            "Conflicting evidence is retained and requires specialist review.",
            "This output is not a prescribing recommendation.",
        ],
    }
    json_path = args.output_prefix.with_suffix(".clinpgx_summary.json")
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
