#!/usr/bin/env python3
"""Merge VEP VCF and ANNOVAR multianno into one source-prefixed TSV."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Sequence, Tuple

try:
    from annotation_stage1 import enrich_dbnsfp_row, summarize_dbnsfp, validate_rows
except ModuleNotFoundError:  # Support importlib-based lightweight tests.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from annotation_stage1 import enrich_dbnsfp_row, summarize_dbnsfp, validate_rows


def open_text(path: Path):
    return gzip.open(path, "rt") if path.suffix == ".gz" else path.open("rt")


def clean_chrom(value: str) -> str:
    value = value.strip()
    return value[3:] if value.lower().startswith("chr") else value


def normalize_alleles(pos: str | int, ref: str, alt: str) -> Tuple[int, str, str]:
    position = int(pos)
    ref = "" if ref in {"", ".", "-"} else ref.upper()
    alt = "" if alt in {"", ".", "-"} else alt.upper()
    if ref.startswith("<") or alt.startswith("<") or "[" in alt or "]" in alt:
        return position, ref or "-", alt or "-"
    while ref and alt and ref[-1] == alt[-1]:
        ref = ref[:-1]
        alt = alt[:-1]
    while ref and alt and ref[0] == alt[0]:
        ref = ref[1:]
        alt = alt[1:]
        position += 1
    return position, ref or "-", alt or "-"


def variant_key(chrom: str, pos: str, ref: str, alt: str) -> str:
    position, normalized_ref, normalized_alt = normalize_alleles(pos, ref, alt)
    return (
        f"GRCh38:{clean_chrom(chrom)}:{position}:"
        f"{normalized_ref}:{normalized_alt}"
    )


def annovar_variant_key(chrom: str, pos: str, ref: str, alt: str) -> str:
    position = int(pos)
    # ANNOVAR serializes VCF spanning-deletion alleles (ALT=*) as ALT=0 in
    # multianno output. Restore the VCF representation before key comparison.
    if alt == "0":
        alt = "*"
    if ref in {"", ".", "-"} and alt not in {"", ".", "-"}:
        position += 1
    return variant_key(chrom, str(position), ref, alt)


def split_info(raw: str) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for item in raw.split(";"):
        if "=" in item:
            key, value = item.split("=", 1)
            result[key] = value
        elif item:
            result[item] = "true"
    return result


def parse_format(format_keys: Sequence[str], raw: str) -> Dict[str, str]:
    values = raw.split(":")
    return dict(zip(format_keys, values))


def alt_evidence(sample: Mapping[str, str], alt_index: int) -> Dict[str, str]:
    ad = sample.get("AD", ".").split(",")
    af = sample.get("AF", ".").split(",")
    alt_reads = ad[alt_index] if alt_index < len(ad) else "."
    alt_af = af[alt_index - 1] if alt_index - 1 < len(af) else "."
    return {
        "GT": sample.get("GT", "."),
        "GQ": sample.get("GQ", "."),
        "DP": sample.get("DP", "."),
        "AD": sample.get("AD", "."),
        "ALT_reads": alt_reads,
        "AF": alt_af,
        "F1R2": sample.get("F1R2", "."),
        "F2R1": sample.get("F2R1", "."),
        "SB": sample.get("SB", "."),
    }


def parse_csq_description(header_line: str) -> List[str]:
    marker = "Format: "
    if marker not in header_line:
        return []
    fields = header_line.split(marker, 1)[1].rstrip('">\n')
    return fields.split("|")


def consequence_score(entry: Mapping[str, str]) -> Tuple[int, int, int]:
    canonical = 1 if entry.get("CANONICAL") == "YES" else 0
    mane = 1 if entry.get("MANE_SELECT") not in {"", "."} else 0
    impact = {"HIGH": 4, "MODERATE": 3, "LOW": 2, "MODIFIER": 1}.get(entry.get("IMPACT", ""), 0)
    return canonical, mane, impact


def parse_vep_vcf(
    path: Path, tumor_sample: str, normal_sample: str
) -> Tuple[List[str], Dict[str, Dict[str, str]]]:
    if not path or not path.is_file():
        return [], {}
    csq_fields: List[str] = []
    sample_names: List[str] = []
    records: Dict[str, Dict[str, str]] = {}
    with open_text(path) as handle:
        for raw in handle:
            if raw.startswith("##INFO=<ID=CSQ"):
                csq_fields = parse_csq_description(raw)
                continue
            if raw.startswith("#CHROM"):
                sample_names = raw.rstrip("\n").split("\t")[9:]
                continue
            if raw.startswith("#"):
                continue
            cols = raw.rstrip("\n").split("\t")
            if len(cols) < 8:
                continue
            chrom, pos, ident, ref, alt_raw, qual, filt, info_raw = cols[:8]
            info = split_info(info_raw)
            format_keys = cols[8].split(":") if len(cols) > 8 else []
            samples = {
                name: parse_format(format_keys, cols[9 + index])
                for index, name in enumerate(sample_names)
                if 9 + index < len(cols)
            }
            tumor = samples.get(tumor_sample, {})
            normal = samples.get(normal_sample, {})
            csq_entries = []
            for value in info.get("CSQ", "").split(","):
                if value:
                    csq_entries.append(dict(zip(csq_fields, value.split("|"))))

            for alt_index, alt in enumerate(alt_raw.split(","), start=1):
                key = variant_key(chrom, pos, ref, alt)
                allele_entries = [
                    entry for entry in csq_entries
                    if entry.get("Allele", "") in {alt, alt.lstrip("-")}
                ] or csq_entries
                selected = max(allele_entries, key=consequence_score, default={})
                row = {
                    "variant_key": key,
                    "CHROM": chrom,
                    "POS": pos,
                    "REF": ref,
                    "ALT": alt,
                    "VCF_ID": ident,
                    "VCF_QUAL": qual,
                    "VCF_FILTER": filt,
                    "VCF_TLOD": info.get("TLOD", ".").split(",")[alt_index - 1]
                    if info.get("TLOD") else ".",
                    "VCF_ROQ": info.get("ROQ", "."),
                }
                for prefix, evidence in (
                    ("TUMOR", alt_evidence(tumor, alt_index)),
                    ("NORMAL", alt_evidence(normal, alt_index)),
                ):
                    row.update({f"VCF_{prefix}_{name}": value for name, value in evidence.items()})
                wanted = [
                    "Allele", "Consequence", "IMPACT", "SYMBOL", "Gene", "Feature",
                    "Feature_type", "BIOTYPE", "EXON", "INTRON", "HGVSc", "HGVSp",
                    "Existing_variation", "CANONICAL", "MANE_SELECT", "Protein_position",
                    "Amino_acids", "Codons", "SIFT", "PolyPhen", "CLIN_SIG", "SOMATIC",
                    "PHENO", "PUBMED", "MAX_AF", "gnomADe_AF", "gnomADg_AF",
                    "VARIANT_CLASS",
                ]
                row.update({f"VEP_{name}": selected.get(name, ".") or "." for name in wanted})
                row["VEP_transcript_count"] = str(len(allele_entries))
                row["VEP_all_consequences"] = ",".join(sorted({
                    item for entry in allele_entries
                    for item in entry.get("Consequence", "").split("&") if item
                })) or "."
                row["VEP_all_transcripts"] = ",".join(dict.fromkeys(
                    entry.get("Feature", "") for entry in allele_entries if entry.get("Feature")
                )) or "."
                records[key] = row
    return csq_fields, records


def parse_master_vcf(
    path: Path, tumor_sample: str, normal_sample: str
) -> Dict[str, Dict[str, str]]:
    """Parse the standardized VCF while ignoring its optional CSQ annotation."""
    _, records = parse_vep_vcf(path, tumor_sample, normal_sample)
    return records


def find_column(fieldnames: Sequence[str], *candidates: str) -> str:
    lowered = {name.lower(): name for name in fieldnames}
    for candidate in candidates:
        if candidate.lower() in lowered:
            return lowered[candidate.lower()]
    raise ValueError(f"Missing ANNOVAR column; tried: {', '.join(candidates)}")


def parse_annovar(path: Path) -> Tuple[List[str], Dict[str, Dict[str, str]]]:
    with open_text(path) as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = reader.fieldnames or []
        chrom_col = find_column(fields, "Chr", "CHROM")
        pos_col = find_column(fields, "Start", "POS")
        ref_col = find_column(fields, "Ref", "REF")
        alt_col = find_column(fields, "Alt", "ALT")
        records: Dict[str, Dict[str, str]] = {}
        prefixed_fields = [f"ANNOVAR_{field}" for field in fields]
        for raw in reader:
            key = annovar_variant_key(
                raw[chrom_col],
                raw[pos_col],
                raw[ref_col],
                raw[alt_col],
            )
            records[key] = {
                f"ANNOVAR_{field}": (raw.get(field, ".") or ".")
                for field in fields
            }
    return prefixed_fields, records


def parse_external(path: Path) -> Tuple[List[str], Dict[str, Dict[str, str]]]:
    with path.open() as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = reader.fieldnames or []
        if "variant_key" not in fields:
            raise ValueError(f"External annotation TSV lacks variant_key: {path}")
        records = {
            row["variant_key"]: {
                field: row.get(field, ".") or "."
                for field in fields if field != "variant_key"
            }
            for row in reader
        }
    return [field for field in fields if field != "variant_key"], records


def ordered_union(rows: Iterable[Mapping[str, str]], preferred: Sequence[str]) -> List[str]:
    seen = set()
    result: List[str] = []
    for name in preferred:
        if name not in seen:
            seen.add(name)
            result.append(name)
    for row in rows:
        for name in row:
            if name not in seen:
                seen.add(name)
                result.append(name)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master-vcf", required=True, type=Path)
    parser.add_argument("--master-manifest", type=Path)
    parser.add_argument("--vep-vcf", type=Path)
    parser.add_argument("--annovar", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--sources-json", required=True, type=Path)
    parser.add_argument("--tumor-sample", default="")
    parser.add_argument("--normal-sample", default="")
    parser.add_argument("--annovar-manifest", type=Path)
    parser.add_argument("--external-tsv", type=Path, action="append")
    parser.add_argument("--vep-version", default="")
    parser.add_argument("--annovar-version", default="")
    args = parser.parse_args()

    master = parse_master_vcf(
        args.master_vcf, args.tumor_sample, args.normal_sample
    )
    vep_parse_error = ""
    try:
        csq_fields, vep = parse_vep_vcf(
            args.vep_vcf, args.tumor_sample, args.normal_sample
        )
    except Exception as exc:  # Preserve the master VCF even when VEP is malformed.
        csq_fields, vep = [], {}
        vep_parse_error = f"vep_parse_error:{type(exc).__name__}:{exc}"
    annovar_fields, annovar = parse_annovar(args.annovar)
    for key, annovar_row in list(annovar.items()):
        annovar[key] = enrich_dbnsfp_row(annovar_row, vep.get(key, {}))
    external_fields: List[str] = []
    external: Dict[str, Dict[str, str]] = {}
    external_inputs = [path for path in (args.external_tsv or []) if path.is_file()]
    for external_path in external_inputs:
        current_fields, current_rows = parse_external(external_path)
        external_fields = ordered_union([dict.fromkeys(current_fields)], external_fields + current_fields)
        for key, values in current_rows.items():
            external.setdefault(key, {}).update(values)
    # The standardized master VCF is the only candidate truth set. Every other
    # source is a left join and cannot create or remove output variants.
    master_keys = set(master)
    vep_keys = set(vep)
    annovar_keys = set(annovar)
    external_keys = set(external)
    keys = sorted(
        master_keys,
        key=lambda key: (
            key.split(":")[1],
            int(key.split(":")[2]),
            key.split(":")[3],
            key.split(":")[4],
        ),
    )
    rows: List[Dict[str, str]] = []
    for key in keys:
        row = dict(master.get(key, {"variant_key": key}))
        if key in vep:
            row.update({name: value for name, value in vep[key].items() if name.startswith("VEP_")})
            row["VEP_ANNOTATION_STATUS"] = (
                "annotated" if csq_fields and vep[key].get("VEP_Consequence", ".") not in {"", "."}
                else "empty_csq"
            )
            row["VEP_ANNOTATION_ERROR"] = "" if row["VEP_ANNOTATION_STATUS"] == "annotated" else "CSQ_empty_or_unusable"
        else:
            row["VEP_ANNOTATION_STATUS"] = "missing_from_vep"
            row["VEP_ANNOTATION_ERROR"] = vep_parse_error or (
                "vep_file_missing" if not args.vep_vcf or not args.vep_vcf.is_file()
                else "variant_not_present_in_vep_output"
            )
        row.update(annovar.get(key, {}))
        row.update(external.get(key, {}))
        row["SOURCE_VEP"] = "matched" if key in vep else "not_matched"
        row["SOURCE_ANNOVAR"] = "matched" if key in annovar else "not_matched"
        rows.append(row)

    preferred = [
        "variant_key", "CHROM", "POS", "REF", "ALT", "VCF_ID", "VCF_QUAL",
        "VCF_FILTER", "VCF_TLOD", "VCF_ROQ", "VCF_TUMOR_GT", "VCF_TUMOR_DP",
        "VCF_TUMOR_AD", "VCF_TUMOR_ALT_reads", "VCF_TUMOR_AF", "VCF_NORMAL_GT",
        "VCF_NORMAL_DP", "VCF_NORMAL_AD", "VCF_NORMAL_ALT_reads", "VCF_NORMAL_AF",
        "VEP_SYMBOL", "VEP_Consequence", "VEP_IMPACT", "VEP_Feature",
        "VEP_HGVSc", "VEP_HGVSp", "VEP_CLIN_SIG", "VEP_MAX_AF",
    ]
    fields = ordered_union(rows, preferred + annovar_fields + external_fields)
    validation = validate_rows(rows, master_keys)
    validation["warnings"].extend([
        f"vep_only_variant_keys:{len(vep_keys - master_keys)}",
        f"annovar_only_variant_keys:{len(annovar_keys - master_keys)}",
        f"external_only_variant_keys:{len(external_keys - master_keys)}",
    ])
    validation["passed"] = not validation["errors"]
    if validation["errors"]:
        numeric_details = validation.get("numeric_range_errors", [])
        detail_suffix = (
            " [" + "; ".join(numeric_details[:10]) + "]"
            if numeric_details else ""
        )
        raise SystemExit(
            "Stage-1 annotation validation failed: "
            + "; ".join(validation["errors"])
            + detail_suffix
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("wt", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, ".") for field in fields})

    sources = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "assembly": "GRCh38",
        "variant_key": "GRCh38:CHROM_without_chr:minimal_POS:minimal_REF:minimal_ALT",
        "master_vcf": {
            "input": str(args.master_vcf),
            "manifest": str(args.master_manifest) if args.master_manifest else "",
        },
        "vep": {
            "input": str(args.vep_vcf),
            "version": args.vep_version or "configured_pipeline_version",
            "csq_fields": csq_fields,
        },
        "annovar": {
            "input": str(args.annovar),
            "version": args.annovar_version or "installed_archive_version",
            "database_manifest": str(args.annovar_manifest) if args.annovar_manifest else "",
            "column_prefix": "ANNOVAR_",
        },
        "external_resources": {
            "input": [str(path) for path in external_inputs],
            "column_prefix": "EXTERNAL_",
        },
        "row_count": len(rows),
        "vep_matched": sum(1 for key in keys if key in vep),
        "annovar_matched": sum(1 for key in keys if key in annovar),
        "key_set": {
            "expected_source": "standardized_master_vcf",
            "master_keys": len(master_keys),
            "vep_keys": len(vep_keys),
            "annovar_keys": len(annovar_keys),
            "external_keys": len(external_keys),
            "output_keys": len(set(keys)),
            "vep_only_keys": len(vep_keys - master_keys),
            "annovar_only_keys": len(annovar_keys - master_keys),
            "external_only_keys": len(external_keys - master_keys),
            "output_matches_master": set(keys) == master_keys,
            "master_minus_vep_keys": sorted(master_keys - vep_keys),
            "master_minus_annovar_keys": sorted(master_keys - annovar_keys),
            "master_minus_external_keys": sorted(master_keys - external_keys),
        },
        "stage1_validation": validation,
        "dbnsfp": summarize_dbnsfp(rows),
        "vep_annotation_status_counts": dict(Counter(
            row.get("VEP_ANNOTATION_STATUS", "not_available") for row in rows
        )),
    }
    args.sources_json.write_text(json.dumps(sources, ensure_ascii=False, indent=2) + "\n")
    print(f"merged_variants={len(rows)}")
    print(f"merged_output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
