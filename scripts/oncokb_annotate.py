#!/usr/bin/env python3
"""Annotate selected somatic variants with the licensed OncoKB REST API."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


AA3 = {
    "Ala":"A", "Arg":"R", "Asn":"N", "Asp":"D", "Cys":"C", "Gln":"Q",
    "Glu":"E", "Gly":"G", "His":"H", "Ile":"I", "Leu":"L", "Lys":"K",
    "Met":"M", "Phe":"F", "Pro":"P", "Ser":"S", "Thr":"T", "Trp":"W",
    "Tyr":"Y", "Val":"V", "Ter":"*", "Stop":"*",
}
MISSING = {"", ".", "NA", "N/A", "null", "None"}


def therapeutic_policy(mode: str) -> tuple[bool, str, str]:
    if mode == "specific":
        return True, "tumor_specific_reportable", "."
    if mode == "broad":
        return False, "broad_context_review_only", "broad_tumor_context_requires_subtype_review"
    return False, "unknown_context_not_reportable", "biological_annotation_only_no_patient_specific_therapy_claim"


def first(row: dict[str, str], *names: str) -> str:
    for name in names:
        value = str(row.get(name, "")).strip()
        if value not in MISSING:
            return value
    return ""


def protein_change(value: str) -> str:
    value = value.split(":")[-1].removeprefix("p.")
    return re.sub(r"Ala|Arg|Asn|Asp|Cys|Gln|Glu|Gly|His|Ile|Leu|Lys|Met|Phe|Pro|Ser|Thr|Trp|Tyr|Val|Ter|Stop",
                  lambda match: AA3[match.group(0)], value)


def token(args: argparse.Namespace) -> str:
    value = os.environ.get(args.token_env, "").strip()
    if not value and args.token_file:
        value = args.token_file.read_text(encoding="utf-8").strip()
    if not value:
        raise SystemExit(f"OncoKB token missing: set {args.token_env} or --token-file")
    return value


def request_json(args, bearer: str, row: dict[str, str]) -> tuple[dict, str, str]:
    gene = first(row, "VEP_SYMBOL", "ANNOVAR_Gene.refGene", "gene")
    alteration = protein_change(first(row, "VEP_HGVSp", "HGVSp", "protein_change"))
    if not gene or not alteration:
        return {}, "not_applicable", "missing_gene_or_protein_change"
    params = {
        "referenceGenome": "GRCh38", "hugoSymbol": gene, "alteration": alteration,
    }
    if args.oncotree_code:
        params["tumorType"] = args.oncotree_code
    consequence = first(row, "VEP_Consequence", "consequence").split("&")[0]
    if consequence:
        params["consequence"] = consequence
    url = f"{args.base_url.rstrip('/')}/api/v1/annotate/mutations/byProteinChange?{urllib.parse.urlencode(params)}"
    cache_key = hashlib.sha256(url.encode()).hexdigest()
    raw_path = args.raw_dir / f"{cache_key}.json"
    if raw_path.is_file() and not args.refresh:
        return json.loads(raw_path.read_text(encoding="utf-8")), "cached", str(raw_path)
    request = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {bearer}", "Accept": "application/json",
        "User-Agent": "gaomei-wes-oncokb-client/1.0",
    })
    try:
        context = ssl.create_default_context(cafile=str(args.ca_bundle) if args.ca_bundle else None)
        with urllib.request.urlopen(request, timeout=args.timeout, context=context) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        return {}, "api_error", f"http_{exc.code}:{body}"
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {}, "api_error", f"request_error:{exc}"
    raw_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    time.sleep(args.delay)
    return payload, "queried", str(raw_path)


def compact_treatments(items: list[dict]) -> list[dict]:
    result = []
    for item in items or []:
        cancer = item.get("levelAssociatedCancerType") or {}
        result.append({
            "alterations": item.get("alterations", []),
            "drugs": [drug.get("drugName") for drug in item.get("drugs", [])],
            "level": item.get("level"), "fdaLevel": item.get("fdaLevel"),
            "cancerTypeCode": cancer.get("code"), "cancerTypeName": cancer.get("name"),
            "cancerMainType": (cancer.get("mainType") or {}).get("name"),
            "pmids": item.get("pmids", []), "description": item.get("description", ""),
        })
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--raw-dir", required=True, type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    parser.add_argument("--oncotree-code", default="")
    parser.add_argument(
        "--tumor-context-mode", choices=("specific", "broad", "unknown"), default="unknown"
    )
    parser.add_argument("--base-url", default="https://www.oncokb.org")
    parser.add_argument("--token-env", default="ONCOKB_API_TOKEN")
    parser.add_argument("--token-file", type=Path)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--ca-bundle", type=Path)
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--fail-on-api-error", action="store_true")
    args = parser.parse_args()
    bearer = token(args)
    args.raw_dir.mkdir(parents=True, exist_ok=True)
    with args.input.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields, rows = list(reader.fieldnames or []), list(reader)
    input_fields = list(fields)
    original_rows = [dict(row) for row in rows]
    added = [
        "ONCOKB_QUERY_STATUS", "ONCOKB_QUERY_ERROR", "ONCOKB_MATCH_SCOPE",
        "ONCOKB_QUERY_JSON", "ONCOKB_REFERENCE_GENOME", "ONCOKB_QUERY_GENE",
        "ONCOKB_QUERY_ALTERATION", "ONCOKB_QUERY_TUMOR_TYPE", "ONCOKB_QUERY_CONSEQUENCE",
        "ONCOKB_TUMOR_CONTEXT_MODE", "ONCOKB_THERAPEUTIC_REPORTING_ALLOWED",
        "ONCOKB_THERAPEUTIC_EVIDENCE_STATUS", "ONCOKB_EVIDENCE_CAVEAT",
        "ONCOKB_geneExist", "ONCOKB_variantExist", "ONCOKB_alleleExist",
        "ONCOKB_ONCOGENIC", "ONCOKB_MUTATION_EFFECT", "ONCOKB_HOTSPOT", "ONCOKB_VUS",
        "ONCOKB_MUTATION_EFFECT_DESCRIPTION", "ONCOKB_MUTATION_EFFECT_CITATIONS_JSON",
        "ONCOKB_HIGHEST_SENSITIVE_LEVEL", "ONCOKB_HIGHEST_RESISTANCE_LEVEL",
        "ONCOKB_HIGHEST_DIAGNOSTIC_LEVEL", "ONCOKB_HIGHEST_PROGNOSTIC_LEVEL",
        "ONCOKB_HIGHEST_FDA_LEVEL", "ONCOKB_OTHER_SENSITIVE_LEVELS_JSON",
        "ONCOKB_OTHER_RESISTANCE_LEVELS_JSON", "ONCOKB_TREATMENTS_JSON",
        "ONCOKB_TREATMENTS_COMPACT_JSON", "ONCOKB_DIAGNOSTIC_IMPLICATIONS_JSON",
        "ONCOKB_PROGNOSTIC_IMPLICATIONS_JSON", "ONCOKB_CITATIONS",
        "ONCOKB_GENE_SUMMARY", "ONCOKB_VARIANT_SUMMARY", "ONCOKB_TUMOR_TYPE_SUMMARY",
        "ONCOKB_DIAGNOSTIC_SUMMARY", "ONCOKB_PROGNOSTIC_SUMMARY",
        "ONCOKB_EXON", "ONCOKB_dataVersion", "ONCOKB_lastUpdate", "ONCOKB_QUERY_TIME",
        "ONCOKB_RAW_RESPONSE_PATH", "ONCOKB_RAW_RESPONSE_SHA256",
    ]
    for field in added:
        if field not in fields:
            fields.append(field)
    counts: Counter[str] = Counter()
    errors = 0
    if args.tumor_context_mode in {"specific", "broad"} and not args.oncotree_code:
        raise SystemExit(f"--tumor-context-mode {args.tumor_context_mode} requires --oncotree-code")
    if args.tumor_context_mode == "unknown" and args.oncotree_code:
        raise SystemExit("--tumor-context-mode unknown must not include --oncotree-code")
    therapeutic_reporting_allowed, therapeutic_status, evidence_caveat = therapeutic_policy(
        args.tumor_context_mode
    )
    for row in rows:
        if row.get("ONCOKB_QUERY_CANDIDATE", "").lower() != "true":
            counts["not_candidate"] += 1
            continue
        payload, status, detail = request_json(args, bearer, row)
        row["ONCOKB_QUERY_STATUS"] = status
        row["ONCOKB_QUERY_TIME"] = datetime.now(timezone.utc).isoformat()
        row["ONCOKB_TUMOR_CONTEXT_MODE"] = args.tumor_context_mode
        row["ONCOKB_THERAPEUTIC_REPORTING_ALLOWED"] = str(therapeutic_reporting_allowed).lower()
        row["ONCOKB_THERAPEUTIC_EVIDENCE_STATUS"] = therapeutic_status
        row["ONCOKB_EVIDENCE_CAVEAT"] = evidence_caveat
        if status in {"api_error", "not_applicable"}:
            row["ONCOKB_QUERY_ERROR"] = detail
            errors += status == "api_error"
            counts[status] += 1
            continue
        row["ONCOKB_RAW_RESPONSE_PATH"] = detail
        row["ONCOKB_RAW_RESPONSE_SHA256"] = hashlib.sha256(Path(detail).read_bytes()).hexdigest()
        gene, variant, allele = payload.get("geneExist"), payload.get("variantExist"), payload.get("alleleExist")
        row["ONCOKB_geneExist"], row["ONCOKB_variantExist"], row["ONCOKB_alleleExist"] = str(gene).lower(), str(variant).lower(), str(allele).lower()
        row["ONCOKB_MATCH_SCOPE"] = "allele" if allele else "variant" if variant else "gene" if gene else "none"
        effect = payload.get("mutationEffect") or {}
        citations = effect.get("citations") or {}
        query = payload.get("query") or {}
        full_treatments = payload.get("treatments") or []
        treatments = compact_treatments(full_treatments)
        values = {
            "ONCOKB_QUERY_JSON": json.dumps(query, ensure_ascii=False),
            "ONCOKB_REFERENCE_GENOME": query.get("referenceGenome"),
            "ONCOKB_QUERY_GENE": query.get("hugoSymbol"),
            "ONCOKB_QUERY_ALTERATION": query.get("alteration"),
            "ONCOKB_QUERY_TUMOR_TYPE": query.get("tumorType"),
            "ONCOKB_QUERY_CONSEQUENCE": query.get("consequence"),
            "ONCOKB_ONCOGENIC": payload.get("oncogenic"), "ONCOKB_MUTATION_EFFECT": effect.get("knownEffect"),
            "ONCOKB_HOTSPOT": payload.get("hotspot"), "ONCOKB_VUS": payload.get("vus"),
            "ONCOKB_MUTATION_EFFECT_DESCRIPTION": effect.get("description"),
            "ONCOKB_MUTATION_EFFECT_CITATIONS_JSON": json.dumps(citations, ensure_ascii=False),
            "ONCOKB_HIGHEST_SENSITIVE_LEVEL": payload.get("highestSensitiveLevel"),
            "ONCOKB_HIGHEST_RESISTANCE_LEVEL": payload.get("highestResistanceLevel"),
            "ONCOKB_HIGHEST_DIAGNOSTIC_LEVEL": payload.get("highestDiagnosticImplicationLevel"),
            "ONCOKB_HIGHEST_PROGNOSTIC_LEVEL": payload.get("highestPrognosticImplicationLevel"),
            "ONCOKB_HIGHEST_FDA_LEVEL": payload.get("highestFdaLevel"),
            "ONCOKB_OTHER_SENSITIVE_LEVELS_JSON": json.dumps(payload.get("otherSignificantSensitiveLevels") or [], ensure_ascii=False),
            "ONCOKB_OTHER_RESISTANCE_LEVELS_JSON": json.dumps(payload.get("otherSignificantResistanceLevels") or [], ensure_ascii=False),
            "ONCOKB_TREATMENTS_JSON": json.dumps(full_treatments, ensure_ascii=False),
            "ONCOKB_TREATMENTS_COMPACT_JSON": json.dumps(treatments, ensure_ascii=False),
            "ONCOKB_DIAGNOSTIC_IMPLICATIONS_JSON": json.dumps(payload.get("diagnosticImplications") or [], ensure_ascii=False),
            "ONCOKB_PROGNOSTIC_IMPLICATIONS_JSON": json.dumps(payload.get("prognosticImplications") or [], ensure_ascii=False),
            "ONCOKB_CITATIONS": json.dumps(citations, ensure_ascii=False),
            "ONCOKB_GENE_SUMMARY": payload.get("geneSummary"), "ONCOKB_VARIANT_SUMMARY": payload.get("variantSummary"),
            "ONCOKB_TUMOR_TYPE_SUMMARY": payload.get("tumorTypeSummary"),
            "ONCOKB_DIAGNOSTIC_SUMMARY": payload.get("diagnosticSummary"),
            "ONCOKB_PROGNOSTIC_SUMMARY": payload.get("prognosticSummary"),
            "ONCOKB_EXON": payload.get("exon"),
            "ONCOKB_dataVersion": payload.get("dataVersion"), "ONCOKB_lastUpdate": payload.get("lastUpdate"),
        }
        row.update({key: "." if value is None or value == "" else str(value) for key, value in values.items()})
        counts[status] += 1
        counts[f"match_{row['ONCOKB_MATCH_SCOPE']}"] += 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    preservation_fields = [field for field in input_fields if not field.startswith("ONCOKB_")]
    preservation_errors = sum(
        before.get(field, "") != after.get(field, "")
        for before, after in zip(original_rows, rows)
        for field in preservation_fields
    )
    summary = {
        "status": "FAIL" if (errors and args.fail_on_api_error) or preservation_errors else "PASS",
        "rows": len(rows), "counts": dict(counts), "api_error_count": errors,
        "oncotree_code": args.oncotree_code, "output": str(args.output),
        "tumor_context_mode": args.tumor_context_mode,
        "therapeutic_reporting_allowed": therapeutic_reporting_allowed,
        "input_field_count": len(input_fields), "output_field_count": len(fields),
        "preserved_non_oncokb_field_count": len(preservation_fields),
        "non_oncokb_value_change_count": preservation_errors,
        "row_count_preserved": len(original_rows) == len(rows),
    }
    args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if summary["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
