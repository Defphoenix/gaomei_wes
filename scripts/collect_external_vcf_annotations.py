#!/usr/bin/env python3
"""Collect selected INFO fields from registered bgzip/tabix VCF resources."""

from __future__ import annotations

import argparse
import csv
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Sequence


def clean_chrom(value: str) -> str:
    return value[3:] if value.lower().startswith("chr") else value


def normalize_alleles(pos: str | int, ref: str, alt: str) -> tuple[int, str, str]:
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
    if ref in {"", ".", "-"} and alt not in {"", ".", "-"}:
        position += 1
    return variant_key(chrom, str(position), ref, alt)


def safe_prefix(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", value.strip()).strip("_").upper()


def read_variants(path: Path) -> Dict[str, Dict[str, str]]:
    variants: Dict[str, Dict[str, str]] = {}
    with path.open() as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = reader.fieldnames or []
        lower = {name.lower(): name for name in fields}
        for row in reader:
            if "variant_key" in row:
                key = row["variant_key"]
                chrom = row.get("CHROM", key.split(":")[1])
                pos = row.get("POS", key.split(":")[2])
                ref = row.get("REF", key.split(":")[3])
                alt = row.get("ALT", key.split(":")[4])
            else:
                chrom = row[lower.get("chr", lower.get("chrom", ""))]
                pos = row[lower.get("start", lower.get("pos", ""))]
                ref = row[lower["ref"]]
                alt = row[lower["alt"]]
                key = annovar_variant_key(chrom, pos, ref, alt)
            variants[key] = {
                "variant_key": key,
                "CHROM": chrom,
                "POS": pos,
                "REF": ref,
                "ALT": alt,
            }
    return variants


def read_registry(path: Path) -> List[Dict[str, str]]:
    with path.open() as handle:
        return [
            row for row in csv.DictReader(handle, delimiter="\t")
            if row.get("status", "enabled").lower() == "enabled"
        ]


def query_resource(
    bcftools: str,
    resource: Mapping[str, str],
    regions_bed: Path,
) -> Iterable[List[str]]:
    fields = [item for item in resource.get("info_fields", "").split(",") if item]
    format_string = "%CHROM\\t%POS\\t%REF\\t%ALT"
    for field in fields:
        format_string += f"\\t%INFO/{field}"
    format_string += "\\n"
    command = [
        bcftools, "query", "-R", str(regions_bed),
        "-f", format_string, resource["path"],
    ]
    result = subprocess.run(command, check=True, text=True, capture_output=True)
    for line in result.stdout.splitlines():
        columns = line.split("\t")
        if len(columns) >= 4:
            yield columns


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variants", required=True, type=Path)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--bcftools", default="bcftools")
    args = parser.parse_args()

    variants = read_variants(args.variants)
    registry = read_registry(args.registry)
    values: Dict[str, Dict[str, str]] = {key: {} for key in variants}
    source_columns: List[str] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        regions = Path(tmpdir) / "variants.bed"
        with regions.open("wt") as handle:
            seen = set()
            for row in variants.values():
                pos = int(row["POS"])
                for chrom in {row["CHROM"], clean_chrom(row["CHROM"]), f"chr{clean_chrom(row['CHROM'])}"}:
                    # ANNOVAR represents insertions/deletions without the VCF anchor
                    # base, so query a small neighborhood and match canonical alleles.
                    entry = (chrom, max(0, pos - 2), pos + 1)
                    if entry not in seen:
                        seen.add(entry)
                        handle.write(f"{entry[0]}\t{entry[1]}\t{entry[2]}\n")

        for resource in registry:
            path = Path(resource["path"])
            if not path.is_file():
                continue
            fields = [item for item in resource.get("info_fields", "").split(",") if item]
            prefix = safe_prefix(resource["source"])
            columns = [f"EXTERNAL_{prefix}_{safe_prefix(field)}" for field in fields]
            for column in columns:
                if column not in source_columns:
                    source_columns.append(column)
            try:
                rows = query_resource(args.bcftools, resource, regions)
                for columns_raw in rows:
                    chrom, pos, ref, alt_raw = columns_raw[:4]
                    annotations = columns_raw[4:]
                    for alt in alt_raw.split(","):
                        key = variant_key(chrom, pos, ref, alt)
                        if key not in values:
                            continue
                        for column, value in zip(columns, annotations):
                            if value not in {"", "."}:
                                previous = values[key].get(column, "")
                                if value not in previous.split("|"):
                                    values[key][column] = f"{previous}|{value}".strip("|")
                        values[key][f"EXTERNAL_{prefix}_VERSION"] = resource.get("version", ".")
                        values[key][f"EXTERNAL_{prefix}_ASSEMBLY"] = resource.get("assembly", ".")
                        values[key][f"EXTERNAL_{prefix}_LICENSE"] = resource.get("license", ".")
            except subprocess.CalledProcessError as exc:
                print(
                    f"warning: external resource query failed: {resource['source']} "
                    f"{resource['path']}: {exc.stderr.strip()}",
                    flush=True,
                )

    metadata_columns = sorted({
        name
        for row in values.values()
        for name in row
        if name.endswith(("_VERSION", "_ASSEMBLY", "_LICENSE"))
    })
    fieldnames = ["variant_key"] + source_columns + metadata_columns
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("wt", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        for key in variants:
            writer.writerow({
                name: key if name == "variant_key" else values[key].get(name, ".")
                for name in fieldnames
            })
    print(f"external_resources={len(registry)}")
    print(f"external_output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
