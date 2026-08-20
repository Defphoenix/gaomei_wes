#!/usr/bin/env python3
"""Prepare and query the known 4.7c external dbNSFP resource.

The ANNOVAR 4.7c file on node9 has a 154-field whitespace header and
131-field tab-delimited body. This module keeps the original file immutable,
records the explicit 131-field schema, and queries only a separately staged
BGZF+Tabix copy.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

try:
    from merge_variant_annotations import annovar_variant_key
except ModuleNotFoundError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from merge_variant_annotations import annovar_variant_key


EXCLUDED_PREFIXES = (
    "Polyphen2_",
    "VEST4_",
    "REVEL_",
    "ClinPred_",
    "AlphaMissense_",
    "CADD_",
    "GenoCanyon_",
    "LINSIGHT",
)
CORE_FIELDS = {"#Chr", "Chr", "CHROM", "Start", "End", "Ref", "Alt"}


def read_header(path: Path) -> list[str]:
    with path.open("rt", encoding="utf-8", errors="replace") as handle:
        line = handle.readline()
    if not line:
        raise ValueError(f"empty dbNSFP file: {path}")
    return line.rstrip("\r\n").split()


def corrected_fields(original: Iterable[str]) -> tuple[list[str], list[str]]:
    original_fields = list(original)
    removed = [field for field in original_fields if field.startswith(EXCLUDED_PREFIXES)]
    kept = [field for field in original_fields if not field.startswith(EXCLUDED_PREFIXES)]
    if len(original_fields) != 154 or len(kept) != 131 or len(removed) != 23:
        raise ValueError(
            "unexpected dbNSFP 4.7c schema: "
            f"original={len(original_fields)}, kept={len(kept)}, removed={len(removed)}"
        )
    return kept, removed


def schema_document(database: Path) -> dict:
    original = read_header(database)
    kept, removed = corrected_fields(original)
    return {
        "module": "EXTERNAL_DBNSFP",
        "schema_version": "dbNSFP47c-body-131-v1",
        "assembly": "GRCh38",
        "database_path": str(database),
        "header_delimiter": "whitespace",
        "body_delimiter": "tab",
        "original_header_field_count": len(original),
        "body_field_count": 131,
        "excluded_fields": removed,
        "corrected_fields": kept,
        "core_fields": ["#Chr", "Start", "End", "Ref", "Alt"],
        "source_fields_present": [field for field in kept if field not in CORE_FIELDS],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "SCHEMA_VALIDATED_ONLY",
        "note": "Do not use as ANNOVAR protocol; query a separately staged BGZF+Tabix copy.",
    }


def parse_vcf(path: Path) -> list[dict[str, str]]:
    rows: dict[str, dict[str, str]] = {}
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            if raw.startswith("#"):
                continue
            fields = raw.rstrip("\n").split("\t")
            if len(fields) < 5:
                continue
            chrom, pos, _, ref, alts = fields[:5]
            for alt in alts.split(","):
                key = annovar_variant_key(chrom, pos, ref, alt)
                rows[key] = {
                    "variant_key": key,
                    "CHROM": chrom,
                    "POS": pos,
                    "REF": ref,
                    "ALT": alt,
                }
    return list(rows.values())


def query_tabix(
    database: Path,
    tabix: str,
    row: dict[str, str],
    fields: list[str],
) -> tuple[str, list[str] | None, str]:
    if len(row["REF"]) != 1 or len(row["ALT"]) != 1:
        return "not_applicable_variant_type", None, "dbNSFP47c_body_is_SNV_oriented"
    region = f"{row['CHROM'].removeprefix('chr')}:{row['POS']}-{row['POS']}"
    try:
        result = subprocess.run(
            [tabix, "-h", str(database), region],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        return "annotation_error", None, f"tabix_not_executable:{exc}"
    if result.returncode not in (0, 1):
        return "annotation_error", None, f"tabix_exit_{result.returncode}:{result.stderr.strip()}"
    matches: list[list[str]] = []
    for raw in result.stdout.splitlines():
        if not raw or raw.startswith("#"):
            continue
        values = raw.split("\t")
        if len(values) != len(fields):
            return "annotation_error", None, f"body_field_count={len(values)}_expected={len(fields)}"
        candidate_key = annovar_variant_key(values[0], values[1], values[3], values[4])
        if candidate_key == row["variant_key"]:
            matches.append(values)
    if not matches:
        return "not_matched", None, "variant_key_not_found_in_external_dbnsfp"
    if len(matches) > 1:
        return "annotation_error", None, f"duplicate_source_rows={len(matches)}"
    return "matched", matches[0], "exact_variant_key"


def annotate(args: argparse.Namespace) -> int:
    schema = json.loads(args.schema.read_text(encoding="utf-8"))
    fields = schema["corrected_fields"]
    if len(fields) != 131:
        raise SystemExit("EXTERNAL_DBNSFP schema must contain exactly 131 fields")
    if not args.database.is_file() or not args.index.is_file():
        raise SystemExit("EXTERNAL_DBNSFP requires a separately staged database and .tbi index")
    queries = parse_vcf(args.query_vcf)
    output_fields = [
        "variant_key",
        "EXTERNAL_DBNSFP_STATUS",
        "EXTERNAL_DBNSFP_REASON",
        "EXTERNAL_DBNSFP_SCHEMA_VERSION",
        "EXTERNAL_DBNSFP_SOURCE",
    ] + [
        f"EXTERNAL_DBNSFP_{field}"
        for field in fields
        if field not in CORE_FIELDS
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    status_counts: Counter[str] = Counter()
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fields, delimiter="\t")
        writer.writeheader()
        for query in queries:
            status, values, reason = query_tabix(args.database, args.tabix, query, fields)
            status_counts[status] += 1
            out = {
                "variant_key": query["variant_key"],
                "EXTERNAL_DBNSFP_STATUS": status,
                "EXTERNAL_DBNSFP_REASON": reason,
                "EXTERNAL_DBNSFP_SCHEMA_VERSION": schema["schema_version"],
                "EXTERNAL_DBNSFP_SOURCE": str(args.database),
            }
            if values is not None:
                out.update({
                    f"EXTERNAL_DBNSFP_{field}": value
                    for field, value in zip(fields, values)
                    if field not in CORE_FIELDS
                })
            writer.writerow({field: out.get(field, ".") for field in output_fields})
    summary = {
        "module": "EXTERNAL_DBNSFP",
        "schema": str(args.schema),
        "database": str(args.database),
        "index": str(args.index),
        "query_vcf": str(args.query_vcf),
        "output": str(args.output),
        "query_count": len(queries),
        "status_counts": dict(status_counts),
        "status": "PASS" if not status_counts.get("annotation_error") else "FAIL",
    }
    if args.summary:
        args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["status"] == "PASS" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    schema_parser = subparsers.add_parser("schema")
    schema_parser.add_argument("--database", required=True, type=Path)
    schema_parser.add_argument("--output", required=True, type=Path)
    annotate_parser = subparsers.add_parser("annotate")
    annotate_parser.add_argument("--database", required=True, type=Path)
    annotate_parser.add_argument("--index", required=True, type=Path)
    annotate_parser.add_argument("--schema", required=True, type=Path)
    annotate_parser.add_argument("--query-vcf", required=True, type=Path)
    annotate_parser.add_argument("--output", required=True, type=Path)
    annotate_parser.add_argument("--summary", type=Path)
    annotate_parser.add_argument("--tabix", default="tabix")
    args = parser.parse_args()
    if args.command == "schema":
        document = schema_document(args.database)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": document["status"], "field_count": 131, "removed_count": 23}, ensure_ascii=False))
        return 0
    return annotate(args)


if __name__ == "__main__":
    raise SystemExit(main())
