#!/usr/bin/env python3
"""Create pre-OncoKB candidate states without calling the OncoKB API."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path


MISSING = {"", ".", "NA", "N/A", "null", "None"}
CODING_TERMS = (
    "missense_variant", "stop_gained", "stop_lost", "start_lost",
    "frameshift_variant", "inframe_insertion", "inframe_deletion",
    "splice_acceptor", "splice_donor", "splice_region", "protein_altering",
    "coding_sequence_variant",
)


def missing(value: str) -> bool:
    return str(value or "").strip() in MISSING


def number(value: str) -> float | None:
    if missing(value):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def normal_support(row: dict[str, str]) -> bool:
    alt = number(row.get("VCF_NORMAL_ALT_reads", ""))
    af = number(row.get("VCF_NORMAL_AF", ""))
    return (alt is not None and alt > 2) or (af is not None and af > 0.02)


def quality_pass(row: dict[str, str]) -> bool:
    value = row.get("VCF_FILTER", "PASS").strip().upper()
    return value in {"PASS", ".", ""}


def coding_candidate(row: dict[str, str]) -> bool:
    consequence = row.get("VEP_Consequence", "").lower()
    if any(term in consequence for term in CODING_TERMS):
        return True
    annovar = " ".join(
        value.lower() for name, value in row.items()
        if name.startswith("ANNOVAR_") and ("Func" in name or "ExonicFunc" in name)
    )
    return any(term.replace("_variant", "") in annovar for term in CODING_TERMS)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--oncotree-code", default="")
    args = parser.parse_args()
    with args.input.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields = list(reader.fieldnames or [])
        rows = list(reader)

    added = [
        "REPORT_CANDIDATE_PRE_ONCOKB", "ONCOKB_QUERY_CANDIDATE",
        "ONCOKB_QUERY_CANDIDATE_REASON", "SOMATIC_ONCOKB_QUERY_CANDIDATE",
        "GERMLINE_REVIEW_CANDIDATE", "GERMLINE_REVIEW_REASON",
        "REPORT_CANDIDATE_FINAL", "REPORT_CANDIDATE_CHANGE_REASON",
        "ONCOKB_QUERY_TYPE", "ONCOKB_REFERENCE_GENOME", "ONCOKB_ONCOTREE_CODE",
        "ONCOKB_QUERY_STATUS", "ONCOKB_MATCH_SCOPE", "ONCOKB_RAW_RESPONSE_PATH",
        "ONCOKB_geneExist", "ONCOKB_variantExist", "ONCOKB_alleleExist",
        "ONCOKB_TREATMENTS_JSON", "ONCOKB_HIGHEST_SENSITIVE_LEVEL",
        "ONCOKB_HIGHEST_RESISTANCE_LEVEL", "ONCOKB_HIGHEST_DIAGNOSTIC_LEVEL",
        "ONCOKB_HIGHEST_PROGNOSTIC_LEVEL", "ONCOKB_HIGHEST_FDA_LEVEL",
        "ONCOKB_dataVersion", "ONCOKB_lastUpdate",
    ]
    for field in added:
        if field not in fields:
            fields.append(field)
    counts: Counter[str] = Counter()
    for row in rows:
        reasons: list[str] = []
        pre = quality_pass(row) and coding_candidate(row)
        if not quality_pass(row):
            reasons.append("quality_not_pass")
        if not coding_candidate(row):
            reasons.append("not_coding_or_splice_candidate")
        supported_by_normal = normal_support(row)
        germline = supported_by_normal and pre
        somatic = pre and not supported_by_normal
        if supported_by_normal:
            reasons.append("normal_sample_support")
        if row.get("VEP_ANNOTATION_STATUS") in {"missing_from_vep", "empty_csq"}:
            reasons.append("vep_annotation_unavailable_review_required")
        pre_value = "true" if pre else "false"
        query_value = "true" if somatic else "false"
        row["REPORT_CANDIDATE_PRE_ONCOKB"] = pre_value
        row["ONCOKB_QUERY_CANDIDATE"] = query_value
        row["ONCOKB_QUERY_CANDIDATE_REASON"] = ";".join(reasons) or "quality_and_coding_candidate"
        row["SOMATIC_ONCOKB_QUERY_CANDIDATE"] = query_value
        row["GERMLINE_REVIEW_CANDIDATE"] = "true" if germline else "false"
        row["GERMLINE_REVIEW_REASON"] = "normal_sample_support" if germline else "."
        row["REPORT_CANDIDATE_FINAL"] = pre_value
        row["REPORT_CANDIDATE_CHANGE_REASON"] = "awaiting_oncokb_evidence" if pre else ";".join(reasons)
        row["ONCOKB_QUERY_TYPE"] = "SNV_INDEL" if somatic else "not_queried"
        row["ONCOKB_REFERENCE_GENOME"] = "GRCh38"
        row["ONCOKB_ONCOTREE_CODE"] = args.oncotree_code or "."
        row["ONCOKB_QUERY_STATUS"] = "not_run"
        row["ONCOKB_MATCH_SCOPE"] = "."
        row["ONCOKB_RAW_RESPONSE_PATH"] = "."
        row["ONCOKB_geneExist"] = "."
        row["ONCOKB_variantExist"] = "."
        row["ONCOKB_alleleExist"] = "."
        row["ONCOKB_TREATMENTS_JSON"] = "."
        for field in (
            "ONCOKB_HIGHEST_SENSITIVE_LEVEL", "ONCOKB_HIGHEST_RESISTANCE_LEVEL",
            "ONCOKB_HIGHEST_DIAGNOSTIC_LEVEL", "ONCOKB_HIGHEST_PROGNOSTIC_LEVEL",
            "ONCOKB_HIGHEST_FDA_LEVEL", "ONCOKB_dataVersion", "ONCOKB_lastUpdate",
        ):
            row[field] = "."
        counts["oncokb_query_candidate" if somatic else "not_queried"] += 1
        counts["germline_review_candidate" if germline else "not_germline_review"] += 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print("\n".join([f"rows={len(rows)}"] + [f"{key}={value}" for key, value in sorted(counts.items())]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
