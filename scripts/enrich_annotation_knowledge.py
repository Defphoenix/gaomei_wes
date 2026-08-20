#!/usr/bin/env python3
"""Add local clinical knowledge-base context to the unified variant table.

This layer deliberately separates exact variant matches from gene-level context.
Gene-level drug or disease associations must not be interpreted as evidence that
the individual variant is actionable or pathogenic.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Mapping


MISSING = {"", ".", "-", "NA", "N/A", "None"}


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


def split_genes(value: str) -> list[str]:
    genes: list[str] = []
    for token in re.split(r"[,;|/]", value):
        gene = token.strip().upper()
        if gene and gene not in genes:
            genes.append(gene)
    return genes


def row_genes(row: Mapping[str, str]) -> list[str]:
    return split_genes(first(
        row,
        "VEP_SYMBOL",
        "ANNOVAR_Gene.refGeneWithVer",
        "ANNOVAR_Gene.refGene",
        "Gene.refGeneWithVer",
        "Gene.refGene",
    ))


def row_rsids(row: Mapping[str, str]) -> set[str]:
    values = " ".join([
        first(row, "VCF_ID"),
        first(row, "VEP_Existing_variation"),
        first(row, "ANNOVAR_avsnp151"),
        first(row, "avsnp151"),
    ])
    return set(re.findall(r"\brs\d+\b", values, flags=re.IGNORECASE))


def unique_join(values: Iterable[str], limit: int = 20) -> str:
    result: list[str] = []
    for value in values:
        value = value.strip()
        if value and value not in MISSING and value not in result:
            result.append(value)
        if len(result) >= limit:
            break
    return "|".join(result) if result else "."


def split_info(raw: str) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for item in raw.split(";"):
        if "=" in item:
            key, value = item.split("=", 1)
            result[key] = value
    return result


def load_civic(path: Path, target_genes: set[str]) -> Dict[str, list[dict[str, str]]]:
    records: Dict[str, list[dict[str, str]]] = defaultdict(list)
    if not path.is_file():
        return records
    csq_fields: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for raw in handle:
            if raw.startswith("##INFO=<ID=CSQ") and "Format: " in raw:
                csq_fields = raw.split("Format: ", 1)[1].rstrip('">\n').split("|")
                continue
            if raw.startswith("#"):
                continue
            cols = raw.rstrip("\n").split("\t")
            if len(cols) < 8:
                continue
            for entry in split_info(cols[7]).get("CSQ", "").split(","):
                parsed = dict(zip(csq_fields, entry.split("|")))
                gene = parsed.get("SYMBOL", "").upper()
                if gene and gene in target_genes:
                    records[gene].append(parsed)
    return records


def load_dgidb(path: Path, target_genes: set[str]) -> Dict[str, list[dict[str, str]]]:
    records: Dict[str, list[dict[str, str]]] = defaultdict(list)
    if not path.is_file():
        return records
    with path.open(encoding="utf-8") as handle:
        data_lines = (line for line in handle if not line.startswith("#"))
        for row in csv.DictReader(data_lines, delimiter="\t"):
            gene = (row.get("gene_name") or row.get("gene_claim_name") or "").upper()
            if gene in target_genes:
                records[gene].append(dict(row))
    for gene in records:
        records[gene].sort(
            key=lambda row: float(row.get("evidence_score") or 0),
            reverse=True,
        )
    return records


def load_clinpgx(path: Path, target_rsids: set[str]) -> Dict[str, list[dict[str, str]]]:
    records: Dict[str, list[dict[str, str]]] = defaultdict(list)
    if not path.is_file() or not target_rsids:
        return records
    with zipfile.ZipFile(path) as archive:
        candidates = [name for name in archive.namelist() if name.endswith("clinicalVariants.tsv")]
        if not candidates:
            return records
        with archive.open(candidates[0]) as raw:
            lines = (line.decode("utf-8") for line in raw)
            for row in csv.DictReader(lines, delimiter="\t"):
                matched = set(re.findall(
                    r"\brs\d+\b",
                    row.get("variant", ""),
                    flags=re.IGNORECASE,
                )) & target_rsids
                for rsid in matched:
                    records[rsid.lower()].append(dict(row))
    return records


def load_mim2gene(path: Path, target_genes: set[str]) -> Dict[str, list[dict[str, str]]]:
    records: Dict[str, list[dict[str, str]]] = defaultdict(list)
    if not path.is_file():
        return records
    fields = ["mim_number", "entry_type", "entrez_gene_id", "gene_symbol", "ensembl_gene_id"]
    with path.open(encoding="utf-8") as handle:
        reader = csv.DictReader(
            (line for line in handle if not line.startswith("#")),
            delimiter="\t",
            fieldnames=fields,
        )
        for row in reader:
            gene = (row.get("gene_symbol") or "").upper()
            if gene in target_genes:
                records[gene].append(dict(row))
    return records


def civic_columns(genes: list[str], records: Mapping[str, list[dict[str, str]]]) -> Dict[str, str]:
    matched = [item for gene in genes for item in records.get(gene, [])]
    if not matched:
        return {}
    return {
        "KNOWLEDGE_CIVIC_MATCH_TYPE": "gene_context_only",
        "KNOWLEDGE_CIVIC_VARIANTS": unique_join(
            item.get("CIViC Variant Name", "") for item in matched
        ),
        "KNOWLEDGE_CIVIC_SIGNIFICANCE": unique_join(
            item.get("CIViC Entity Significance", "") for item in matched
        ),
        "KNOWLEDGE_CIVIC_DISEASES": unique_join(
            item.get("CIViC Entity Disease", "") for item in matched
        ),
        "KNOWLEDGE_CIVIC_THERAPIES": unique_join(
            item.get("CIViC Entity Therapies", "") for item in matched
        ),
        "KNOWLEDGE_CIVIC_EVIDENCE_LEVEL": unique_join(
            item.get("CIViC Evidence Level", "") for item in matched
        ),
        "KNOWLEDGE_CIVIC_URLS": unique_join(
            item.get("CIViC Variant URL", "") for item in matched
        ),
        "KNOWLEDGE_CIVIC_INTERPRETATION": (
            "该字段仅表示同一基因存在CIViC记录，不代表当前变异已获得临床证据。"
        ),
    }


def dgidb_columns(
    genes: list[str],
    records: Mapping[str, list[dict[str, str]]],
    limit: int,
) -> Dict[str, str]:
    matched = [item for gene in genes for item in records.get(gene, [])][:limit]
    if not matched:
        return {}
    return {
        "KNOWLEDGE_DGIDB_MATCH_TYPE": "gene_context_only",
        "KNOWLEDGE_DGIDB_DRUGS": unique_join(
            item.get("drug_name", "") for item in matched
        ),
        "KNOWLEDGE_DGIDB_APPROVED_DRUGS": unique_join(
            item.get("drug_name", "")
            for item in matched if item.get("drug_is_approved", "").lower() == "true"
        ),
        "KNOWLEDGE_DGIDB_ANTINEOPLASTIC_DRUGS": unique_join(
            item.get("drug_name", "")
            for item in matched if item.get("drug_is_antineoplastic", "").lower() == "true"
        ),
        "KNOWLEDGE_DGIDB_INTERACTIONS": unique_join(
            item.get("interaction_types", "") for item in matched
        ),
        "KNOWLEDGE_DGIDB_SOURCES": unique_join(
            item.get("interaction_source_db_name", "") for item in matched
        ),
        "KNOWLEDGE_DGIDB_MAX_EVIDENCE_SCORE": max(
            ((item.get("evidence_score", "0") or "0") for item in matched),
            key=lambda value: float(value),
        ),
        "KNOWLEDGE_DGIDB_INTERPRETATION": (
            "DGIdb为基因-药物知识库关联，不代表当前变异敏感、耐药或具有临床适应证。"
        ),
    }


def clinpgx_columns(
    rsids: set[str],
    records: Mapping[str, list[dict[str, str]]],
) -> Dict[str, str]:
    matched = [
        item for rsid in rsids
        for item in records.get(rsid.lower(), [])
    ]
    if not matched:
        return {}
    return {
        "KNOWLEDGE_CLINPGX_MATCH_TYPE": "exact_rsid",
        "KNOWLEDGE_CLINPGX_VARIANTS": unique_join(
            item.get("variant", "") for item in matched
        ),
        "KNOWLEDGE_CLINPGX_LEVEL": unique_join(
            item.get("level of evidence", "") for item in matched
        ),
        "KNOWLEDGE_CLINPGX_CHEMICALS": unique_join(
            item.get("chemicals", "") for item in matched
        ),
        "KNOWLEDGE_CLINPGX_PHENOTYPES": unique_join(
            item.get("phenotypes", "") for item in matched
        ),
        "KNOWLEDGE_CLINPGX_TYPE": unique_join(
            item.get("type", "") for item in matched
        ),
    }


def mim2gene_columns(
    genes: list[str],
    records: Mapping[str, list[dict[str, str]]],
) -> Dict[str, str]:
    matched = [item for gene in genes for item in records.get(gene, [])]
    if not matched:
        return {}
    return {
        "KNOWLEDGE_OMIM_GENE_IDS": unique_join(
            item.get("mim_number", "") for item in matched
        ),
        "KNOWLEDGE_OMIM_ENTRY_TYPES": unique_join(
            item.get("entry_type", "") for item in matched
        ),
        "KNOWLEDGE_OMIM_MATCH_TYPE": "gene_identifier_mapping",
        "KNOWLEDGE_OMIM_INTERPRETATION": (
            "mim2gene仅提供基因标识映射，不是基因-疾病或致病性证据表。"
        ),
    }


def resource_status(path: Path, match_type: str, note: str = "") -> dict[str, str]:
    return {
        "path": str(path),
        "status": "enabled" if path.is_file() else "missing",
        "match_type": match_type,
        "note": note,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--sources-json", required=True, type=Path)
    parser.add_argument("--civic-vcf", type=Path)
    parser.add_argument("--dgidb-interactions", type=Path)
    parser.add_argument("--clinpgx-clinical-variants", type=Path)
    parser.add_argument("--mim2gene", type=Path)
    parser.add_argument("--max-gene-items", type=int, default=10)
    args = parser.parse_args()

    fields, rows = read_tsv(args.annotations)
    target_genes = {gene for row in rows for gene in row_genes(row)}
    target_rsids = {rsid.lower() for row in rows for rsid in row_rsids(row)}

    civic_path = args.civic_vcf or Path("")
    dgidb_path = args.dgidb_interactions or Path("")
    clinpgx_path = args.clinpgx_clinical_variants or Path("")
    mim2gene_path = args.mim2gene or Path("")
    civic = load_civic(civic_path, target_genes)
    dgidb = load_dgidb(dgidb_path, target_genes)
    clinpgx = load_clinpgx(clinpgx_path, target_rsids)
    mim2gene = load_mim2gene(mim2gene_path, target_genes)

    enriched: list[dict[str, str]] = []
    knowledge_fields: list[str] = []
    for row in rows:
        genes = row_genes(row)
        rsids = row_rsids(row)
        additions: Dict[str, str] = {}
        additions.update(civic_columns(genes, civic))
        additions.update(dgidb_columns(genes, dgidb, args.max_gene_items))
        additions.update(clinpgx_columns(rsids, clinpgx))
        additions.update(mim2gene_columns(genes, mim2gene))
        for name in additions:
            if name not in knowledge_fields:
                knowledge_fields.append(name)
        enriched.append({**row, **additions})

    args.output.parent.mkdir(parents=True, exist_ok=True)
    output_fields = fields + [name for name in knowledge_fields if name not in fields]
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fields, delimiter="\t")
        writer.writeheader()
        for row in enriched:
            writer.writerow({name: row.get(name, ".") or "." for name in output_fields})

    sources: dict = {}
    if args.sources_json.is_file():
        try:
            sources = json.loads(args.sources_json.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            sources = {}
    sources["knowledge_generated_at"] = datetime.now(timezone.utc).isoformat()
    dbnsfp_enabled = any(
        name.startswith("DBNSFP_") and value not in MISSING
        for row in enriched
        for name, value in row.items()
    )
    sources["knowledge_resources"] = {
        "CIViC": resource_status(
            civic_path,
            "gene_context_only",
            "当前快照坐标组装未统一到GRCh38，仅作基因层上下文。",
        ),
        "DGIdb": resource_status(dgidb_path, "gene_context_only"),
        "ClinPGx": resource_status(clinpgx_path, "exact_rsid"),
        "mim2gene": resource_status(
            mim2gene_path,
            "gene_identifier_mapping",
            "不是基因-疾病关系表。",
        ),
        "dbNSFP_4.7c": {
            "status": "enabled" if dbnsfp_enabled else "not_observed",
            "match_type": "annotation_table",
            "note": (
                "已从ANNOVAR统一表观察到dbNSFP字段；"
                "转录本匹配状态见DBNSFP_TRANSCRIPT_MATCH。"
                if dbnsfp_enabled else
                "当前输入表未观察到dbNSFP字段。"
            ),
        },
        "PGS": {
            "status": "disabled_by_policy",
            "match_type": "not_used",
            "note": "当前WES版本暂不接入PGS。",
        },
    }
    sources["knowledge_column_prefix"] = "KNOWLEDGE_"
    sources["knowledge_enriched_rows"] = sum(
        1 for row in enriched if any(
            value not in MISSING
            for name, value in row.items()
            if name.startswith("KNOWLEDGE_")
        )
    )
    args.sources_json.write_text(
        json.dumps(sources, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"knowledge_rows={len(enriched)}")
    print(f"knowledge_enriched_rows={sources['knowledge_enriched_rows']}")
    print(f"knowledge_output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
