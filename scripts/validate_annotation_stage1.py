#!/usr/bin/env python3
"""Validate stage-1 annotation keys, values, missingness and transcript status."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from annotation_stage1 import validate_rows


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--table", required=True, type=Path)
    parser.add_argument("--reference-table", type=Path)
    parser.add_argument("--output-json", required=True, type=Path)
    parser.add_argument("--min-transcript-match-rate", type=float, default=0.0)
    parser.add_argument("--require-transcript-source", action="store_true")
    parser.add_argument(
        "--max-missing-fraction",
        type=float,
        default=1.0,
        help="Legacy descriptive threshold; never a universal failure gate.",
    )
    parser.add_argument(
        "--required-field",
        action="append",
        default=[],
        help="Structure field that must be present; may be repeated.",
    )
    args = parser.parse_args()

    rows = read_tsv(args.table)
    reference_keys = None
    if args.reference_table:
        reference_keys = {
            row.get("variant_key", "")
            for row in read_tsv(args.reference_table)
            if row.get("variant_key")
        }
    report = validate_rows(
        rows,
        reference_keys,
        max_missing_fraction=args.max_missing_fraction,
        required_fields=args.required_field or None,
    )
    dbnsfp = report["dbnsfp"]
    match_rate = dbnsfp["transcript_match_rate"]
    if args.require_transcript_source and match_rate is None:
        report["errors"].append("dbnsfp_transcript_source_unavailable")
    elif match_rate is not None and match_rate < args.min_transcript_match_rate:
        report["errors"].append(
            "dbnsfp_transcript_match_rate_below_threshold:"
            f"{match_rate:.6f}<{args.min_transcript_match_rate:.6f}"
        )
    report["passed"] = not report["errors"]
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "passed": report["passed"],
        "rows": report["row_count"],
        "unique_keys": report["unique_variant_keys"],
        "transcript_match_rate": match_rate,
        "errors": report["errors"],
    }, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
