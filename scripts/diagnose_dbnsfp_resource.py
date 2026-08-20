#!/usr/bin/env python3
"""Non-mutating byte/schema diagnostic for an ANNOVAR dbNSFP resource.

The diagnostic deliberately never rewrites the source TXT or IDX.  It samples
the beginning, random middle, tail, and each chromosome, and performs one
streaming pass when full-scan mode is enabled.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


CORE_FIELDS = ["#Chr", "Start", "End", "Ref", "Alt"]
TARGET_FIELDS = ["REVEL_score", "CADD_phred", "SIFT_score"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def line_stats(data: bytes) -> dict[str, int]:
    return {
        "bytes": len(data),
        "tabs": data.count(b"\t"),
        "spaces": data.count(b" "),
        "commas": data.count(b","),
        "pipes": data.count(b"|"),
    }


def sed_l(path: Path) -> str:
    result = subprocess.run(
        ["sed", "-n", "1,2l", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def parse_header(header: str) -> tuple[list[str], str]:
    header = header.rstrip("\r\n")
    if "\t" in header:
        return header.split("\t"), "tab"
    # This is diagnostic only. Never use these whitespace tokens to rewrite a
    # production header.
    return re.split(r"\s+", header.strip()), "whitespace_only"


def data_fields(line: bytes | str) -> list[str]:
    text = line.decode("utf-8", errors="replace") if isinstance(line, bytes) else line
    return text.rstrip("\r\n").split("\t")


def first_rows(path: Path, count: int) -> list[tuple[int, str]]:
    rows: list[tuple[int, str]] = []
    with path.open("rb") as handle:
        handle.readline()
        while len(rows) < count:
            offset = handle.tell()
            raw = handle.readline()
            if not raw:
                break
            if raw.strip():
                rows.append((offset, raw.decode("utf-8", errors="replace")))
    return rows


def random_middle_rows(path: Path, count: int, seed: int) -> list[tuple[int, str]]:
    size = path.stat().st_size
    if size <= 2:
        return []
    rng = random.Random(seed)
    low = max(1, size // 5)
    high = max(low, (size * 4) // 5)
    rows: list[tuple[int, str]] = []
    seen_offsets: set[int] = set()
    with path.open("rb") as handle:
        for _ in range(count * 3):
            if len(rows) >= count:
                break
            offset = rng.randint(low, high)
            handle.seek(offset)
            if offset > 0:
                handle.readline()
            row_offset = handle.tell()
            raw = handle.readline()
            if not raw or row_offset in seen_offsets or not raw.strip():
                continue
            seen_offsets.add(row_offset)
            rows.append((row_offset, raw.decode("utf-8", errors="replace")))
    return rows


def tail_rows(path: Path, count: int, window_bytes: int = 16 * 1024 * 1024) -> list[tuple[int, str]]:
    size = path.stat().st_size
    start = max(0, size - window_bytes)
    rows: list[tuple[int, str]] = []
    with path.open("rb") as handle:
        handle.seek(start)
        if start:
            handle.readline()
        for raw in handle:
            if raw.strip():
                rows.append((handle.tell() - len(raw), raw.decode("utf-8", errors="replace")))
    return rows[-count:]


def inspect_sample(rows: list[tuple[int, str]], header_fields: list[str]) -> dict:
    distribution: Counter[str] = Counter()
    malformed = 0
    header_mismatch = 0
    for _, line in rows:
        count = len(data_fields(line))
        distribution[str(count)] += 1
        if count != distribution_mode(distribution):
            # This value is recalculated after sampling below; keep the exact
            # per-line count distribution and derive malformed there.
            pass
        if header_fields and count != len(header_fields):
            header_mismatch += 1
    mode = max(distribution.values(), default=0)
    modes = [int(key) for key, value in distribution.items() if value == mode]
    primary = min(modes) if modes else 0
    malformed = sum(value for key, value in distribution.items() if int(key) != primary)
    return {
        "sampled_row_count": len(rows),
        "field_count_distribution": dict(sorted(distribution.items(), key=lambda item: int(item[0]))),
        "data_field_count_min": min((int(key) for key in distribution), default=0),
        "data_field_count_max": max((int(key) for key in distribution), default=0),
        "data_field_count_mode": primary,
        "malformed_row_count": malformed,
        "header_field_mismatch_row_count": header_mismatch,
    }


def distribution_mode(distribution: Counter[str]) -> int:
    if not distribution:
        return 0
    return min(int(key) for key, value in distribution.items() if value == max(distribution.values()))


def full_scan(path: Path, per_chromosome: int) -> dict:
    distribution: Counter[str] = Counter()
    chromosome_rows: dict[str, list[tuple[int, int]]] = defaultdict(list)
    total = 0
    with path.open("rb") as handle:
        handle.readline()
        for raw in handle:
            if not raw.strip():
                continue
            total += 1
            fields = data_fields(raw)
            distribution[str(len(fields))] += 1
            chrom = fields[0] if fields else ""
            if len(chromosome_rows[chrom]) < per_chromosome:
                chromosome_rows[chrom].append((len(fields), handle.tell() - len(raw)))
    mode = distribution_mode(distribution)
    return {
        "full_scan": True,
        "full_scan_row_count": total,
        "row_field_count_distribution": dict(sorted(distribution.items(), key=lambda item: int(item[0]))),
        "data_field_count_min": min((int(key) for key in distribution), default=0),
        "data_field_count_max": max((int(key) for key in distribution), default=0),
        "data_field_count_mode": mode,
        "malformed_row_count": sum(value for key, value in distribution.items() if int(key) != mode),
        "chromosome_sample_count": len(chromosome_rows),
        "chromosome_samples": {
            chrom: {
                "sampled_rows": len(rows),
                "field_count_distribution": dict(Counter(str(field_count) for field_count, _ in rows)),
                "offsets": [offset for _, offset in rows],
            }
            for chrom, rows in sorted(chromosome_rows.items())
        },
    }


def target_validation(rows: list[tuple[int, str]], header_fields: list[str]) -> dict:
    result = {}
    if not header_fields or not all(field in header_fields for field in TARGET_FIELDS):
        return {
            "available": False,
            "reason": "header_not_tab_delimited_or_target_fields_unavailable",
            "fields": {},
        }
    indexes = {field: header_fields.index(field) for field in TARGET_FIELDS}
    for field, index in indexes.items():
        observed = 0
        nonnumeric = 0
        out_of_range = 0
        for _, line in rows:
            values = data_fields(line)
            if index >= len(values):
                continue
            for value in values[index].split(";"):
                value = value.strip()
                if not value or value in {"." , "NA", "N/A"}:
                    continue
                observed += 1
                try:
                    number = float(value)
                except ValueError:
                    nonnumeric += 1
                    continue
                if field in {"REVEL_score", "SIFT_score"} and not 0 <= number <= 1:
                    out_of_range += 1
        result[field] = {
            "observed_values": observed,
            "nonnumeric_values": nonnumeric,
            "out_of_range_values": out_of_range,
        }
    return {"available": True, "reason": "", "fields": result}


def diagnose(args: argparse.Namespace) -> dict:
    first_lines: list[bytes]
    with args.txt.open("rb") as handle:
        first_lines = [handle.readline(), handle.readline()]
    header = first_lines[0].decode("utf-8", errors="replace").rstrip("\r\n")
    header_fields, header_delimiter = parse_header(header)
    first = [(0, first_lines[1].decode("utf-8", errors="replace"))] if first_lines[1].strip() else []
    beginning = first_rows(args.txt, args.sample_size)
    middle = random_middle_rows(args.txt, args.sample_size, args.random_seed)
    tail = tail_rows(args.txt, args.sample_size)
    combined = beginning + middle + tail
    sampled = inspect_sample(combined, header_fields if header_delimiter == "tab" else [])
    scan = full_scan(args.txt, args.per_chromosome) if args.full_scan else {
        "full_scan": False,
        "full_scan_row_count": None,
        "row_field_count_distribution": sampled["field_count_distribution"],
        "data_field_count_min": sampled["data_field_count_min"],
        "data_field_count_max": sampled["data_field_count_max"],
        "data_field_count_mode": sampled["data_field_count_mode"],
        "malformed_row_count": sampled["malformed_row_count"],
        "chromosome_sample_count": 0,
        "chromosome_samples": {},
    }
    effective_distribution = scan["row_field_count_distribution"]
    data_mode = scan["data_field_count_mode"]
    header_core = header_fields[:5]
    core_ok = header_delimiter == "tab" and header_core == CORE_FIELDS
    target_ok = header_delimiter == "tab" and all(field in header_fields for field in TARGET_FIELDS)
    header_body_equal = bool(header_fields) and len(header_fields) == data_mode
    drift_ok = scan["malformed_row_count"] == 0
    errors: list[str] = []
    if header_delimiter != "tab":
        errors.append("header_not_tab_delimited")
    if not header_body_equal:
        errors.append("header_body_field_count_mismatch")
    if not core_ok:
        errors.append("core_field_positions_invalid")
    if not target_ok:
        errors.append("target_fields_unavailable")
    if not drift_ok:
        errors.append("systematic_data_column_count_drift")
    passed = not errors
    reason = "" if passed else "DBNSFP_HEADER_BODY_SCHEMA_MISMATCH_SUSPECTED"
    txt_stat = args.txt.stat()
    idx_stat = args.idx.stat()
    with args.txt.open("rb") as handle:
        first_500_hex = handle.read(500).hex(" ")
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if passed else "BLOCKED_RESOURCE_FORMAT",
        "blocking_reason": reason,
        "txt": {
            "path": str(args.txt),
            "size": txt_stat.st_size,
            "mtime": datetime.fromtimestamp(txt_stat.st_mtime, timezone.utc).isoformat(),
            "sha256": sha256(args.txt),
            "sed_n_l_first_two_lines": sed_l(args.txt),
            "first_two_line_stats": [line_stats(line) for line in first_lines],
            "first_500_bytes_hex": first_500_hex,
        },
        "idx": {
            "path": str(args.idx),
            "size": idx_stat.st_size,
            "mtime": datetime.fromtimestamp(idx_stat.st_mtime, timezone.utc).isoformat(),
            "sha256": sha256(args.idx),
        },
        "schema": {
            "header_delimiter": header_delimiter,
            "header_field_count": len(header_fields),
            "header_fields_first_10": header_fields[:10],
            "header_core_fields": header_core,
            "header_core_positions_ok": core_ok,
            "header_body_field_count_equal": header_body_equal,
            "data_field_count_min": scan["data_field_count_min"],
            "data_field_count_max": scan["data_field_count_max"],
            "data_field_count_mode": data_mode,
            "row_field_count_distribution": effective_distribution,
            "malformed_row_count": scan["malformed_row_count"],
            "sampled_row_count": len(combined),
            "full_scan_row_count": scan["full_scan_row_count"],
            "chromosome_sample_count": scan["chromosome_sample_count"],
            "chromosome_samples": scan["chromosome_samples"],
            "sample_plan": {
                "beginning_rows": len(beginning),
                "middle_random_rows": len(middle),
                "tail_rows": len(tail),
                "per_chromosome_rows": args.per_chromosome,
                "random_seed": args.random_seed,
                "full_scan": args.full_scan,
            },
            "target_fields_present": target_ok,
            "target_field_validation": target_validation(combined, header_fields if header_delimiter == "tab" else []),
        },
        "provenance": {
            "source": args.source,
            "download_command": args.download_command,
            "annovar_home": args.annovar_home,
            "annovar_version": args.annovar_version,
            "txt_idx_same_download_confirmed": args.txt_idx_same_download_confirmed,
            "txt_idx_same_download_reason": args.txt_idx_same_download_reason,
        },
        "safety": {
            "original_files_modified": False,
            "continuous_spaces_replaced": False,
            "header_replaced_from_other_file": False,
            "idx_reused_for_new_txt": False,
            "requires_official_annovar_tab_delimited_resource": True,
        },
        "errors": errors,
        "acceptance_conditions": {
            "header_tab_delimited": header_delimiter == "tab",
            "header_matches_data_mode": header_body_equal,
            "no_systematic_column_drift": drift_ok,
            "core_positions_correct": core_ok,
            "target_fields_present": target_ok,
            "data_types_and_ranges_checked": bool(target_validation(combined, header_fields if header_delimiter == "tab" else []).get("available")),
        },
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--txt", required=True, type=Path)
    parser.add_argument("--idx", required=True, type=Path)
    parser.add_argument("--output-json", required=True, type=Path)
    parser.add_argument("--annovar-home", default="")
    parser.add_argument("--annovar-version", default="not_recorded")
    parser.add_argument("--source", default="not_recorded_in_current_manifest")
    parser.add_argument("--download-command", default="not_recorded")
    parser.add_argument("--txt-idx-same-download-confirmed", action="store_true")
    parser.add_argument("--txt-idx-same-download-reason", default="Provenance not confirmed.")
    parser.add_argument("--sample-size", type=int, default=1000)
    parser.add_argument("--per-chromosome", type=int, default=10)
    parser.add_argument("--random-seed", type=int, default=20260807)
    parser.add_argument("--full-scan", dest="full_scan", action="store_true")
    parser.add_argument("--no-full-scan", dest="full_scan", action="store_false")
    parser.set_defaults(full_scan=True)
    args = parser.parse_args()
    if not args.txt.is_file() or not args.idx.is_file():
        raise SystemExit("both --txt and --idx must exist")
    report = diagnose(args)
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "blocking_reason": report["blocking_reason"],
        "header_field_count": report["schema"]["header_field_count"],
        "data_field_count_mode": report["schema"]["data_field_count_mode"],
        "malformed_row_count": report["schema"]["malformed_row_count"],
        "sampled_row_count": report["schema"]["sampled_row_count"],
        "full_scan_row_count": report["schema"]["full_scan_row_count"],
        "output_json": str(args.output_json),
    }, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
