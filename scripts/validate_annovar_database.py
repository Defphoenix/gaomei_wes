#!/usr/bin/env python3
"""Preflight ANNOVAR databases before a large annotation scan."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


CORE_FIELDS = {"#Chr", "Start", "End", "Ref", "Alt"}
EXPECTED_FIELDS = {
    "dbnsfp47c": {"REVEL_score", "CADD_phred", "SIFT_score"},
    "dbscsnv11": {"dbscSNV_ADA_SCORE", "dbscSNV_RF_SCORE"},
}


def quick_check(database: Path, protocol: str) -> dict:
    report = {
        "database": str(database),
        "protocol": protocol,
        "passed": False,
        "header_fields": [],
        "data_rows_observed": 0,
        "errors": [],
    }
    try:
        with database.open("rt", encoding="utf-8", errors="replace") as handle:
            header = handle.readline().rstrip("\r\n")
            first_data = ""
            for candidate in handle:
                candidate = candidate.rstrip("\r\n")
                if candidate.strip():
                    first_data = candidate
                    break
    except OSError as exc:
        report["errors"].append(f"open_failed:{exc}")
        return report
    if header and "\t" not in header:
        report["errors"].append("header_not_tab_delimited")
    fields = header.split("\t") if "\t" in header else re.split(r"\s+", header.strip())
    report["header_fields"] = fields
    report["header_field_count"] = len(fields)
    report["data_rows_observed"] = 1 if first_data else 0
    if first_data:
        report["first_data_field_count"] = len(first_data.split("\t"))
        if report["first_data_field_count"] != report["header_field_count"]:
            report["errors"].append(
                "header_data_field_count_mismatch:"
                f"{report['header_field_count']}!={report['first_data_field_count']}"
            )
    missing_core = sorted(CORE_FIELDS - set(fields))
    if missing_core:
        report["errors"].append("missing_core_fields:" + ",".join(missing_core))
    missing_expected = sorted(EXPECTED_FIELDS.get(protocol, set()) - set(fields))
    if missing_expected:
        report["errors"].append("missing_expected_fields:" + ",".join(missing_expected))
    if not first_data:
        report["errors"].append("no_data_row_observed")
    report["passed"] = not report["errors"]
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--protocol", required=True)
    parser.add_argument("--index", type=Path)
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--annovar-home", default="")
    parser.add_argument("--annovar-version", default="not_recorded")
    parser.add_argument("--source", default="not_recorded")
    parser.add_argument("--download-command", default="not_recorded")
    parser.add_argument("--full-scan", action="store_true")
    args = parser.parse_args()

    if args.protocol == "dbnsfp47c" and args.index and args.index.is_file():
        from diagnose_dbnsfp_resource import diagnose
        from argparse import Namespace

        diagnostic_args = Namespace(
            txt=args.database,
            idx=args.index,
            output_json=args.output_json,
            annovar_home=args.annovar_home,
            annovar_version=args.annovar_version,
            source=args.source,
            download_command=args.download_command,
            txt_idx_same_download_confirmed=False,
            txt_idx_same_download_reason="Provenance not supplied to preflight.",
            sample_size=1000,
            per_chromosome=10,
            random_seed=20260807,
            full_scan=args.full_scan,
        )
        report = diagnose(diagnostic_args)
        report["preflight_mode"] = "full_schema_diagnostic" if args.full_scan else "sample_schema_diagnostic"
    else:
        report = quick_check(args.database, args.protocol)
        report["preflight_mode"] = "quick_header_and_first_data_row"

    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps({
        "passed": report.get("passed", report.get("status") == "PASS"),
        "status": report.get("status", "PASS" if report.get("passed") else "BLOCKED_RESOURCE_FORMAT"),
        "blocking_reason": report.get("blocking_reason", ""),
        "protocol": args.protocol,
        "output_json": str(args.output_json) if args.output_json else "",
    }, ensure_ascii=False))
    return 0 if report.get("passed", report.get("status") == "PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
