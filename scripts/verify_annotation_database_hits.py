#!/usr/bin/env python3
"""Fail-closed validation for real dbNSFP, ClinVar and PGS Catalog hits."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def present(value: str | None) -> bool:
    return value not in {None, "", ".", "NA", "NR"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dbnsfp", required=True, type=Path)
    parser.add_argument("--clinvar", required=True, type=Path)
    parser.add_argument("--pgs-scores", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    dbnsfp = rows(args.dbnsfp)
    clinvar = rows(args.clinvar)
    pgs = rows(args.pgs_scores)
    db_hits = [row for row in dbnsfp if row.get("EXTERNAL_DBNSFP_STATUS") == "matched"]
    db_values = [
        key for key in (db_hits[0] if db_hits else {})
        if key.startswith("EXTERNAL_DBNSFP_")
        and key not in {"EXTERNAL_DBNSFP_STATUS", "EXTERNAL_DBNSFP_REASON", "EXTERNAL_DBNSFP_SOURCE"}
        and present(db_hits[0].get(key))
    ]
    clinvar_hits = [row for row in clinvar if present(row.get("CLNSIG"))]
    pgs_called = [
        row for row in pgs
        if row.get("interpretation_status") == "raw_score_only"
        and present(row.get("raw_score"))
        and float(row.get("call_rate") or 0) >= 0.80
    ]
    checks = {
        "dbnsfp_exact_hit": bool(db_hits),
        "dbnsfp_nonempty_prediction_fields": len(db_values) > 0,
        "clinvar_exact_hit": bool(clinvar_hits),
        "clinvar_rs671_drug_response": any(
            row.get("CHROM", "").removeprefix("chr") == "12"
            and row.get("POS") == "111803962"
            and row.get("REF") == "G"
            and row.get("ALT") == "A"
            and "drug_response" in row.get("CLNSIG", "")
            for row in clinvar_hits
        ),
        "pgs_ten_scores_loaded": len(pgs) == 10,
        "pgs_scores_actually_calculated": len(pgs_called) == 10,
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "checks": checks,
        "evidence": {
            "dbnsfp_query_rows": len(dbnsfp),
            "dbnsfp_matched_rows": len(db_hits),
            "dbnsfp_nonempty_annotation_field_count": len(db_values),
            "clinvar_rows": len(clinvar),
            "clinvar_annotated_rows": len(clinvar_hits),
            "pgs_score_rows": len(pgs),
            "pgs_calculated_rows": len(pgs_called),
            "pgs_min_call_rate": min((float(row.get("call_rate") or 0) for row in pgs), default=0),
        },
        "scope_note": (
            "ClinVar and PGS use installed source resources. dbNSFP uses exact rows extracted "
            "from the immutable 71 GB source through its byte-offset index; production full-db "
            "staging remains a separate acceptance item."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
