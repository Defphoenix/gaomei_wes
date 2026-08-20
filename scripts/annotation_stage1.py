#!/usr/bin/env python3
"""Stage-1 dbNSFP/dbscSNV helpers and validation rules."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable, Mapping


MISSING = {"", ".", "-", "NA", "N/A", "null", "None"}

DBNSFP_REPORT_FIELDS = (
    "REVEL_score",
    "CADD_raw",
    "CADD_phred",
    "AlphaMissense_score",
    "AlphaMissense_pred",
    "MetaRNN_score",
    "MetaRNN_pred",
    "BayesDel_noAF_score",
    "BayesDel_noAF_pred",
    "SIFT_score",
    "SIFT_pred",
    "Polyphen2_HDIV_score",
    "Polyphen2_HDIV_pred",
    "Polyphen2_HVAR_score",
    "Polyphen2_HVAR_pred",
    "GERP++_RS",
    "phyloP100way_vertebrate",
    "phastCons100way_vertebrate",
)

TRANSCRIPT_FIELD_HINTS = (
    "transcript",
    "refseq_mrna",
    "refseq_transcript",
)

RANGE_01_FIELDS = {
    "REVEL_score",
    "AlphaMissense_score",
    "SIFT_score",
    "Polyphen2_HDIV_score",
    "Polyphen2_HVAR_score",
    "MetaRNN_score",
    "BayesDel_noAF_score",
}


def is_missing(value: object) -> bool:
    return str(value or "").strip() in MISSING


def split_multi(value: object) -> list[str]:
    raw = str(value or "").strip()
    if is_missing(raw):
        return []
    return [item.strip() for item in raw.split(";") if item.strip()]


def split_numeric_multi(value: object) -> list[str]:
    """Split database numeric arrays while leaving their stored value untouched."""
    raw = str(value or "").strip()
    if is_missing(raw):
        return []
    return [item.strip() for item in re.split(r"[;,|]", raw) if item.strip()]


def normalize_transcript(value: object) -> str:
    text = str(value or "").strip()
    if text in MISSING:
        return ""
    return text.split(".", 1)[0]


def raw_annovar_fields(row: Mapping[str, str]) -> dict[str, str]:
    return {
        name.removeprefix("ANNOVAR_"): value
        for name, value in row.items()
        if name.startswith("ANNOVAR_")
    }


def transcript_field_names(raw_fields: Mapping[str, str]) -> list[str]:
    return [
        name for name in raw_fields
        if any(hint in name.lower() for hint in TRANSCRIPT_FIELD_HINTS)
    ]


def _transcript_indexes(
    raw_fields: Mapping[str, str],
    transcript_fields: Iterable[str],
) -> tuple[dict[str, set[int]], dict[str, set[int]], list[str]]:
    exact: dict[str, set[int]] = {}
    versionless: dict[str, set[int]] = {}
    available: list[str] = []
    for field in transcript_fields:
        for index, value in enumerate(split_multi(raw_fields.get(field, ""))):
            if value not in available:
                available.append(value)
            exact.setdefault(value, set()).add(index)
            normalized = normalize_transcript(value)
            if normalized:
                versionless.setdefault(normalized, set()).add(index)
    return exact, versionless, available


def enrich_dbnsfp_row(
    row: Mapping[str, str],
    vep_row: Mapping[str, str],
) -> dict[str, str]:
    """Add safe, transcript-aware dbNSFP columns without choosing first values."""

    enriched = dict(row)
    raw_fields = raw_annovar_fields(row)
    score_fields = [
        field for field in DBNSFP_REPORT_FIELDS
        if field in raw_fields
    ]
    tx_fields = transcript_field_names(raw_fields)
    report_transcript_raw = str(vep_row.get("VEP_Feature", "") or "").strip()
    report_transcript = normalize_transcript(report_transcript_raw)
    exact_indexes, versionless_indexes, available_transcripts = _transcript_indexes(
        raw_fields, tx_fields
    )
    exact_match_indexes = exact_indexes.get(report_transcript_raw, set())
    versionless_match_indexes = versionless_indexes.get(report_transcript, set())

    if not score_fields:
        match_status = "not_available"
        match_type = "source_unavailable"
    elif not tx_fields or not report_transcript:
        match_status = "not_available"
        match_type = "matched_no_transcript"
    elif exact_match_indexes:
        match_status = "matched"
        match_type = "exact"
    elif versionless_match_indexes:
        match_status = "matched"
        match_type = "versionless"
    else:
        match_status = "not_matched"
        match_type = "not_matched"

    transcript_count = len(available_transcripts)
    value_counts = {
        field: len(split_multi(raw_fields.get(field, "")))
        for field in score_fields
    }
    alignment_status = "not_applicable"
    if tx_fields and score_fields:
        alignment_status = (
            "matched"
            if all(count == transcript_count for count in value_counts.values())
            else "mismatch"
        )
    selected_indexes = exact_match_indexes or versionless_match_indexes

    enriched["DBNSFP_REPORT_TRANSCRIPT"] = report_transcript_raw or "."
    enriched["DBNSFP_AVAILABLE_TRANSCRIPTS"] = ";".join(available_transcripts) or "."
    enriched["DBNSFP_TRANSCRIPT_COUNT"] = str(transcript_count)
    enriched["DBNSFP_VALUE_COUNT"] = str(max(value_counts.values(), default=0))
    enriched["DBNSFP_ARRAY_ALIGNMENT_STATUS"] = alignment_status
    enriched["DBNSFP_TRANSCRIPT_MATCH_TYPE"] = match_type
    enriched["DBNSFP_TRANSCRIPT_SOURCE_FIELDS"] = ",".join(tx_fields) or "."
    enriched["DBNSFP_TRANSCRIPT_MATCH"] = match_status
    enriched["DBNSFP_SCORE_FIELDS_AVAILABLE"] = ",".join(score_fields) or "."

    for field in score_fields:
        raw_value = raw_fields.get(field, ".") or "."
        enriched[f"DBNSFP_{field}_ALL"] = raw_value
        selected_values = split_multi(raw_value)
        enriched[f"DBNSFP_{field}_VALUE_COUNT"] = str(value_counts.get(field, 0))
        if match_status == "matched":
            selected_values = [
                selected_values[index]
                for index in sorted(selected_indexes)
                if index < len(selected_values)
            ]
        else:
            selected_values = []
        enriched[f"DBNSFP_{field}_REPORT_TRANSCRIPT"] = (
            ";".join(selected_values) if selected_values else "."
        )
    return enriched


def summarize_dbnsfp(rows: Iterable[Mapping[str, str]]) -> dict:
    rows = list(rows)
    statuses = Counter(
        str(row.get("DBNSFP_TRANSCRIPT_MATCH_TYPE", "source_unavailable"))
        for row in rows
    )
    eligible = statuses["exact"] + statuses["versionless"] + statuses["not_matched"]
    match_rate = (
        (statuses["exact"] + statuses["versionless"]) / eligible
        if eligible else None
    )
    return {
        "status_counts": dict(statuses),
        "rows": sum(statuses.values()),
        "transcript_match_rate": match_rate,
        "transcript_match_rate_denominator": eligible,
        "applicable_rows": eligible,
        "score_rows": sum(
            1 for row in rows
            if any(
                name.startswith("DBNSFP_") and name.endswith("_ALL")
                and not is_missing(value)
                for name, value in row.items()
            )
        ),
        "transcript_policy": (
            "Only explicit transcript-indexed values may populate "
            "REPORT_TRANSCRIPT; otherwise retain ALL and mark unresolved."
        ),
    }


def _float(value: object) -> float | None:
    if is_missing(value):
        return None
    try:
        number = float(str(value).strip())
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def row_annotation_state(row: Mapping[str, str]) -> str:
    """Classify a row without treating an unavailable optional source as failure."""
    required = ("variant_key", "CHROM", "POS", "REF", "ALT")
    if any(is_missing(row.get(field, "")) for field in required):
        return "required"
    vep_error = str(row.get("VEP_ANNOTATION_ERROR", ""))
    if vep_error.startswith("vep_parse_error"):
        return "annotation_error"
    dbnsfp_type = str(row.get("DBNSFP_TRANSCRIPT_MATCH_TYPE", ""))
    if dbnsfp_type in {"exact", "versionless"}:
        return "matched"
    if dbnsfp_type == "not_matched":
        return "not_matched"
    if dbnsfp_type == "matched_no_transcript":
        return "matched_no_transcript"
    if dbnsfp_type == "source_unavailable":
        return "source_unavailable"
    return "not_applicable"


def variant_type(row: Mapping[str, str]) -> str:
    """Classify the normalized allele for stratified validation summaries."""
    ref = str(row.get("REF", "") or "").strip()
    alt = str(row.get("ALT", "") or "").strip()
    if not ref or not alt or is_missing(ref) or is_missing(alt):
        return "unknown"
    if len(ref) == 1 and len(alt) == 1:
        return "SNV"
    if len(ref) == len(alt):
        return "MNV"
    return "INDEL"


def consequence_group(row: Mapping[str, str]) -> str:
    """Collapse VEP consequence terms into stable reporting strata."""
    raw = str(row.get("VEP_Consequence", "") or "").strip()
    terms = [term for term in raw.replace(",", "&").split("&") if term and term not in MISSING]
    if not terms:
        return "unknown"
    if any(term.startswith("splice") for term in terms):
        return "splice"
    coding = {
        "missense_variant", "synonymous_variant", "stop_gained", "stop_lost",
        "start_lost", "frameshift_variant", "inframe_insertion",
        "inframe_deletion", "protein_altering_variant",
    }
    if any(term in coding for term in terms):
        return "coding"
    if any("intron" in term for term in terms):
        return "intronic"
    if any(term in {"intergenic_variant", "upstream_gene_variant", "downstream_gene_variant"} for term in terms):
        return "noncoding_flank"
    return "other"


def _field_source(field: str) -> str:
    if field.startswith("VEP_"):
        return "VEP"
    if field.startswith("ANNOVAR_") or field.startswith("DBNSFP_"):
        return "ANNOVAR"
    if field.startswith("EXTERNAL_"):
        return "EXTERNAL"
    if field.startswith("VCF_"):
        return "VCF"
    return "OTHER"


def summarize_missingness(rows: Iterable[Mapping[str, str]]) -> dict:
    """Report missingness by source, field and consequence group.

    This is descriptive. Database-specific applicability denominators are kept
    in their own validators (for example dbscSNV11), rather than inferred from
    one global missingness threshold.
    """
    rows = list(rows)

    def add_bucket(bucket: dict, key: str, row_subset: list[Mapping[str, str]]) -> None:
        fields = sorted({field for row in row_subset for field in row if field not in {"variant_key"}})
        result: dict[str, dict[str, float | int]] = {}
        denominator = len(row_subset)
        for field in fields:
            missing = sum(1 for row in row_subset if is_missing(row.get(field, "")))
            result[field] = {
                "rows": denominator,
                "missing": missing,
                "missing_fraction": missing / denominator if denominator else 0.0,
            }
        bucket[key] = result

    by_source: dict[str, dict] = {}
    for source in sorted({_field_source(field) for row in rows for field in row}):
        source_rows = [
            {field: value for field, value in row.items() if _field_source(field) == source}
            for row in rows
        ]
        add_bucket(by_source, source, source_rows)

    by_consequence: dict[str, dict] = {}
    groups = sorted({consequence_group(row) for row in rows})
    for group in groups:
        group_rows = [row for row in rows if consequence_group(row) == group]
        source_bucket: dict[str, dict] = {}
        for source in sorted({_field_source(field) for row in group_rows for field in row}):
            source_rows = [
                {field: value for field, value in row.items() if _field_source(field) == source}
                for row in group_rows
            ]
            add_bucket(source_bucket, source, source_rows)
        by_consequence[group] = source_bucket
    return {
        "source_field_missingness": by_source,
        "consequence_group_missingness": by_consequence,
        "note": (
            "These are descriptive denominators by source and consequence. "
            "dbscSNV/dbNSFP applicability is calculated by their dedicated validators; "
            "not_applicable and source_unavailable are not interpreted as database no-hit."
        ),
    }


def validate_rows(
    rows: list[Mapping[str, str]],
    reference_keys: set[str] | None = None,
    max_missing_fraction: float = 1.0,
    required_fields: Iterable[str] | None = None,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    keys = [str(row.get("variant_key", "")) for row in rows]
    key_counts = Counter(keys)
    duplicates = sorted(key for key, count in key_counts.items() if key and count > 1)
    required = tuple(required_fields or ("variant_key", "CHROM", "POS", "REF", "ALT"))
    missing_required = [
        field for field in required
        if any(is_missing(row.get(field, "")) for row in rows)
    ]
    if missing_required:
        errors.append("missing_required_fields:" + ",".join(missing_required))
    if duplicates:
        errors.append(f"duplicate_variant_key:{len(duplicates)}")
    key_set = set(keys)
    if reference_keys is not None:
        added = sorted(key_set - reference_keys)
        removed = sorted(reference_keys - key_set)
        if added or removed:
            errors.append(
                f"variant_key_set_mismatch:added={len(added)},removed={len(removed)}"
            )
    numeric_errors: list[str] = []
    missing_counts: Counter[str] = Counter()
    rows_by_type: dict[str, list[Mapping[str, str]]] = {}
    checked_values = 0
    for row in rows:
        rows_by_type.setdefault(variant_type(row), []).append(row)
        for field, value in row.items():
            if is_missing(value):
                missing_counts[field] += 1
                continue
            upper_field = field.upper()
            # gnomAD GRPMAX is a population label (for example "sas"), while
            # AF_GRPMAX is the corresponding numeric allele frequency.
            if upper_field.endswith("_AF") or upper_field.endswith("_AF_GRPMAX"):
                for item in split_numeric_multi(value):
                    number = _float(item)
                    if number is None or number < 0 or number > 1:
                        numeric_errors.append(f"{field}={item}")
                    checked_values += 1
            if field.startswith("DBNSFP_") and field.endswith("_REPORT_TRANSCRIPT"):
                report_field = field.removeprefix("DBNSFP_").removesuffix(
                    "_REPORT_TRANSCRIPT"
                )
                if report_field in RANGE_01_FIELDS:
                    for item in split_numeric_multi(value):
                        number = _float(item)
                        if number is None or number < 0 or number > 1:
                            numeric_errors.append(f"{field}={item}")
                        checked_values += 1
    if numeric_errors:
        errors.append(f"numeric_range_errors:{len(numeric_errors)}")
    missing_fraction = {
        field: count / len(rows) if rows else 0.0
        for field, count in missing_counts.items()
    }
    excessive_missing = sorted(
        field for field, fraction in missing_fraction.items()
        if fraction > max_missing_fraction
    )
    if excessive_missing:
        warnings.append(
            "optional_missing_fraction_over_threshold:"
            + str(len(excessive_missing))
        )
    dbnsfp = summarize_dbnsfp(rows)
    state_counts = Counter(row_annotation_state(row) for row in rows)
    type_summary: dict[str, dict] = {}
    for allele_type, typed_rows in sorted(rows_by_type.items()):
        typed_missing: Counter[str] = Counter()
        for row in typed_rows:
            for field, value in row.items():
                if is_missing(value):
                    typed_missing[field] += 1
        typed_states = Counter(row_annotation_state(row) for row in typed_rows)
        typed_dbnsfp = summarize_dbnsfp(typed_rows)
        type_summary[allele_type] = {
            "row_count": len(typed_rows),
            "annotation_state_counts": dict(typed_states),
            "missing_value_counts": dict(typed_missing),
            "missing_value_fraction": {
                field: count / len(typed_rows)
                for field, count in typed_missing.items()
            },
            "dbnsfp": typed_dbnsfp,
        }
    if dbnsfp["transcript_match_rate"] is None:
        warnings.append("dbnsfp_transcript_match_rate_not_available")
    return {
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "row_count": len(rows),
        "unique_variant_keys": len(key_set),
        "duplicate_variant_keys": duplicates,
        "numeric_values_checked": checked_values,
        "numeric_range_errors": numeric_errors[:50],
        "missing_value_counts": dict(missing_counts),
        "missing_value_fraction": missing_fraction,
        "max_missing_fraction": max_missing_fraction,
        "missing_fraction_over_threshold": excessive_missing,
        "required_fields": list(required),
        "missing_required_fields": missing_required,
        "missingness_policy": {
            "required": "missing required structure fields is an error",
            "matched": "source-specific match state",
            "not_matched": "database no-hit; not a structural failure",
            "not_applicable": "excluded from database-specific applicability denominators",
            "source_unavailable": "reported separately; not a database no-hit",
            "annotation_error": "reported separately and reviewed by source",
            "global_threshold": "descriptive warning only; never a universal failure gate",
        },
        "annotation_state_counts": dict(state_counts),
        "variant_type_counts": {
            allele_type: len(typed_rows)
            for allele_type, typed_rows in sorted(rows_by_type.items())
        },
        "by_variant_type": type_summary,
        "missingness": summarize_missingness(rows),
        "dbnsfp": dbnsfp,
    }
