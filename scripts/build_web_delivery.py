#!/usr/bin/env python3
"""Build the structured cloud-delivery payload from final report variants."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path


def read_tsv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"Variant table not found: {path}")
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def number(value: str | None, integer: bool = False):
    if value in (None, "", ".", "NA", "-"):
        return None
    try:
        return int(float(value)) if integer else float(value)
    except ValueError:
        return None


def first(row: dict[str, str], *names: str) -> str:
    for name in names:
        value = row.get(name, "")
        if value not in ("", ".", "NA", "-"):
            return value
    return ""


def accepted(row: dict[str, str]) -> bool:
    status = row.get("status", row.get("decision", "accepted")).strip().lower()
    return status in {"", "accepted", "pass", "passed", "true", "1", "reportable"}


def load_optional_json(path: Path | None):
    if not path or not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def load_optional_tsv(path: Path | None) -> list[dict[str, str]]:
    if not path or not path.exists():
        return []
    return read_tsv(path)


def clean_chrom(value: str) -> str:
    value = value.strip()
    return value[3:] if value.lower().startswith("chr") else value


def normalize_alleles(pos: int, ref: str, alt: str) -> tuple[int, str, str]:
    ref = "" if ref in {"", ".", "-"} else ref.upper()
    alt = "" if alt in {"", ".", "-"} else alt.upper()
    if ref.startswith("<") or alt.startswith("<") or "[" in alt or "]" in alt:
        return pos, ref or "-", alt or "-"
    while ref and alt and ref[-1] == alt[-1]:
        ref = ref[:-1]
        alt = alt[:-1]
    while ref and alt and ref[0] == alt[0]:
        ref = ref[1:]
        alt = alt[1:]
        pos += 1
    return pos, ref or "-", alt or "-"


def variant_key(chrom: str, pos: int, ref: str, alt: str) -> str:
    position, normalized_ref, normalized_alt = normalize_alleles(pos, ref, alt)
    return (
        f"GRCh38:{clean_chrom(chrom)}:{position}:"
        f"{normalized_ref}:{normalized_alt}"
    )


def annotation_index(path: Path | None) -> dict[str, dict[str, str]]:
    if not path or not path.exists():
        return {}
    return {
        row["variant_key"]: row
        for row in read_tsv(path)
        if row.get("variant_key")
    }


def present(value: str | None) -> bool:
    return value not in (None, "", ".", "NA", "-", "N/A")


def compact_annotations(row: dict[str, str]) -> dict[str, str]:
    aliases = {
        "ClinVar": ("EXTERNAL_CLINVAR_CLNSIG", "VEP_CLIN_SIG"),
        "ClinVar_disease": ("EXTERNAL_CLINVAR_CLNDN",),
        "ClinVar_review": ("EXTERNAL_CLINVAR_CLNREVSTAT",),
        "gnomAD_AF": ("EXTERNAL_GNOMAD_AF", "VEP_gnomADe_AF", "VEP_gnomADg_AF"),
        "gnomAD_grpmax_AF": ("EXTERNAL_GNOMAD_AF_GRPMAX", "EXTERNAL_GNOMAD_AF_GRPMax"),
        "1000G_AF": ("EXTERNAL_1000G_AF",),
        "TogoVar_AF": ("EXTERNAL_TOGOVAR_AF",),
        "ChinaMAP_AF": ("EXTERNAL_CHINAMAP_AF",),
        "dbSNP": ("ANNOVAR_avsnp151", "VEP_Existing_variation"),
        "dbscSNV_ADA": ("ANNOVAR_dbscSNV_ADA_SCORE",),
        "dbscSNV_RF": ("ANNOVAR_dbscSNV_RF_SCORE",),
        "CIViC_context": ("KNOWLEDGE_CIVIC_VARIANTS",),
        "CIViC_diseases": ("KNOWLEDGE_CIVIC_DISEASES",),
        "CIViC_therapies": ("KNOWLEDGE_CIVIC_THERAPIES",),
        "DGIdb_context": ("KNOWLEDGE_DGIDB_DRUGS",),
        "DGIdb_approved": ("KNOWLEDGE_DGIDB_APPROVED_DRUGS",),
        "ClinPGx_level": ("KNOWLEDGE_CLINPGX_LEVEL",),
        "ClinPGx_chemicals": ("KNOWLEDGE_CLINPGX_CHEMICALS",),
        "OMIM_gene_ids": ("KNOWLEDGE_OMIM_GENE_IDS",),
        "OncoKB_match_scope": ("ONCOKB_MATCH_SCOPE",),
        "OncoKB_oncogenic": ("ONCOKB_ONCOGENIC",),
        "OncoKB_mutation_effect": ("ONCOKB_MUTATION_EFFECT",),
        "OncoKB_hotspot": ("ONCOKB_HOTSPOT",),
        "OncoKB_variant_summary": ("ONCOKB_VARIANT_SUMMARY",),
        "OncoKB_tumor_context_mode": ("ONCOKB_TUMOR_CONTEXT_MODE",),
        "OncoKB_therapy_reporting_allowed": ("ONCOKB_THERAPEUTIC_REPORTING_ALLOWED",),
        "OncoKB_therapy_evidence_status": ("ONCOKB_THERAPEUTIC_EVIDENCE_STATUS",),
        "OncoKB_evidence_caveat": ("ONCOKB_EVIDENCE_CAVEAT",),
        "OncoKB_data_version": ("ONCOKB_dataVersion",),
        "OncoKB_last_update": ("ONCOKB_lastUpdate",),
    }
    result: dict[str, str] = {}
    for label, candidates in aliases.items():
        value = first(row, *candidates)
        if present(value):
            result[label] = value
    for name, value in row.items():
        if name.startswith(("VEP_", "ANNOVAR_", "EXTERNAL_", "KNOWLEDGE_", "ONCOKB_")) and present(value):
            result.setdefault(name, value)
    return result


def annotation_source_list(source_manifest: dict) -> list[dict[str, str]]:
    sources: list[dict[str, str]] = []
    if source_manifest.get("vep"):
        sources.append({
            "name": "Ensembl VEP",
            "version": source_manifest["vep"].get("version", ""),
            "assembly": source_manifest.get("assembly", "GRCh38"),
            "purpose": "转录本与功能后果注释",
            "status": "已完成",
        })
    if source_manifest.get("annovar"):
        sources.append({
            "name": "ANNOVAR",
            "version": source_manifest["annovar"].get("version", ""),
            "assembly": source_manifest.get("assembly", "GRCh38"),
            "purpose": "基因、rsID与剪接预测注释",
            "status": "已完成",
        })
    for name, item in source_manifest.get("knowledge_resources", {}).items():
        status = item.get("status", "")
        sources.append({
            "name": name,
            "version": item.get("version", ""),
            "assembly": item.get("assembly", "GRCh38"),
            "purpose": item.get("match_type", ""),
            "status": {
                "enabled": "已接入",
                "missing": "文件缺失",
                "disabled_incomplete": "未完成/未启用",
                "disabled_by_policy": "暂不接入",
            }.get(status, status),
        })
    return sources


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant-table", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--project-code", required=True)
    parser.add_argument("--pair-id", required=True)
    parser.add_argument("--tumor-sample", required=True)
    parser.add_argument("--normal-sample", required=True)
    parser.add_argument("--patient-name", default="")
    parser.add_argument("--patient-no", default="")
    parser.add_argument("--pipeline-version", default="1.0")
    parser.add_argument("--tmb-summary", type=Path)
    parser.add_argument("--manual-filter-summary", type=Path)
    parser.add_argument("--hla-alleles", type=Path)
    parser.add_argument("--neoantigen-table", type=Path)
    parser.add_argument("--annotation-table", type=Path)
    parser.add_argument("--annotation-sources", type=Path)
    parser.add_argument("--germline-summary", type=Path)
    parser.add_argument("--germline-candidates", type=Path)
    parser.add_argument("--educational-summary", type=Path)
    parser.add_argument("--educational-direct", type=Path)
    parser.add_argument("--educational-pgs-scores", type=Path)
    args = parser.parse_args()

    rows = [row for row in read_tsv(args.variant_table) if accepted(row)]
    annotations = annotation_index(args.annotation_table)
    source_manifest = load_optional_json(args.annotation_sources)
    variants = []
    for row in rows:
        chrom = first(row, "chrom", "CHROM", "Chr")
        pos = number(first(row, "pos", "POS", "Start"), integer=True)
        ref = first(row, "ref", "REF")
        alt = first(row, "alt", "ALT")
        if not chrom or pos is None or not ref or not alt:
            continue
        annotation_row = annotations.get(variant_key(chrom, pos, ref, alt), {})
        variants.append({
            "pair_id": args.pair_id,
            "tumor_sample": args.tumor_sample,
            "normal_sample": args.normal_sample,
            "chrom": chrom, "pos": pos, "ref": ref, "alt": alt,
            "gene": first(
                row, "gene", "SYMBOL", "Gene.refGene",
                "VEP_SYMBOL", "ANNOVAR_Gene.refGeneWithVer",
            ) or first(annotation_row, "VEP_SYMBOL", "ANNOVAR_Gene.refGeneWithVer"),
            "variant_type": first(row, "variant_type", "Variant_Type", "TYPE"),
            "transcript": first(row, "transcript", "Feature", "Transcript"),
            "exon": first(row, "exon", "EXON", "Exon"),
            "consequence": first(row, "consequence", "Consequence", "ExonicFunc.refGene"),
            "hgvsc": first(row, "hgvsc", "HGVSc", "AAChange.refGene"),
            "hgvsp": first(row, "hgvsp", "HGVSp"),
            "tlod": number(first(row, "tlod", "TLOD")),
            "tumor_dp": number(first(row, "tumor_dp", "Tumor_DP"), integer=True),
            "tumor_alt_reads": number(first(row, "tumor_alt_reads", "Tumor_ALT"), integer=True),
            "tumor_af": number(first(row, "tumor_af", "Tumor_AF")),
            "normal_dp": number(first(row, "normal_dp", "Normal_DP"), integer=True),
            "normal_alt_reads": number(first(row, "normal_alt_reads", "Normal_ALT"), integer=True),
            "normal_af": number(first(row, "normal_af", "Normal_AF")),
            "population_af": number(first(
                row, "population_af", "MAX_AF", "gnomAD_AF", "gnomAD_genome_ALL"
            )),
            "clinical_summary": first(row, "clinical_summary", "CLIN_SIG", "ClinVar"),
            "module_source": first(row, "module_source", "source", "SOURCE") or "somatic_snv_indel",
            "reportable": True,
            "annotations": compact_annotations(annotation_row),
        })

    args.output_dir.mkdir(parents=True, exist_ok=True)
    loci_path = args.output_dir / f"{args.pair_id}.report_variants.tsv"
    columns = [
        "chrom", "pos", "ref", "alt", "gene", "variant_type", "transcript", "exon",
        "consequence", "hgvsc", "hgvsp", "tlod", "tumor_dp", "tumor_alt_reads",
        "tumor_af", "normal_dp", "normal_alt_reads", "normal_af", "population_af",
        "clinical_summary", "module_source",
    ]
    with loci_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(variants)

    hla = []
    if args.hla_alleles and args.hla_alleles.exists():
        hla = [item.strip() for item in args.hla_alleles.read_text(encoding="utf-8").replace(",", "\n").splitlines() if item.strip()]
    neoantigens = read_tsv(args.neoantigen_table) if args.neoantigen_table and args.neoantigen_table.exists() else []
    germline_summary = load_optional_json(args.germline_summary)
    germline_candidates = load_optional_tsv(args.germline_candidates)
    educational_summary = load_optional_json(args.educational_summary)
    educational_direct = load_optional_tsv(args.educational_direct)
    educational_pgs_scores = load_optional_tsv(args.educational_pgs_scores)
    payload = {
        "schema_version": "1.1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": {
            "code": args.project_code, "pair_id": args.pair_id,
            "patient_name": args.patient_name, "patient_no": args.patient_no,
            "tumor_sample": args.tumor_sample, "normal_sample": args.normal_sample,
            "assembly": "GRCh38", "pipeline_version": args.pipeline_version,
        },
        "summary": {
            "reportable_variant_count": len(variants),
            "tmb": load_optional_json(args.tmb_summary),
            "manual_filter": load_optional_json(args.manual_filter_summary),
            "hla_binding_alleles": hla,
            "neoantigen_count": len(neoantigens),
            "germline_candidate_count": len(germline_candidates),
            "educational_direct_trait_count": len(educational_direct),
            "educational_pgs_score_count": len(educational_pgs_scores),
        },
        "annotation_sources": annotation_source_list(source_manifest),
        "variants": variants,
        "neoantigens": neoantigens,
        "germline": {
            "summary": germline_summary,
            "candidates": germline_candidates,
            "release_status": "analyst_review_required",
        },
        "educational_traits": {
            "summary": educational_summary,
            "direct_traits": educational_direct,
            "pgs_scores": educational_pgs_scores,
            "release_status": "research_educational_only",
        },
        "extensions": {
            "annotation_databases": source_manifest,
            "pipeline_modules": {},
            "additional_results": {},
        },
    }
    report_path = args.output_dir / f"{args.pair_id}.report.json"
    report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"report_json={report_path}")
    print(f"report_variants={loci_path}")
    print(f"reportable_variants={len(variants)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
