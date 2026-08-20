#!/usr/bin/env python3
"""Extract real dbNSFP rows through the ANNOVAR byte-offset index.

The output is a small, test-only BGZF resource. It proves exact database hits
without modifying or pretending to stage the complete 71 GB source database.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from external_dbnsfp import corrected_fields, read_header


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_targets(path: Path) -> list[tuple[str, int, str, str]]:
    targets = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw or raw.startswith("#"):
            continue
        chrom, pos, ref, alt = raw.split("\t")[:4]
        targets.append((chrom.removeprefix("chr"), int(pos), ref.upper(), alt.upper()))
    if not targets:
        raise SystemExit("No target variants supplied")
    return targets


def load_index(path: Path) -> dict[tuple[str, int], tuple[int, int]]:
    result = {}
    with path.open(encoding="utf-8") as handle:
        for raw in handle:
            if raw.startswith("#"):
                continue
            fields = raw.split()
            if len(fields) >= 4:
                result[(fields[0].removeprefix("chr"), int(fields[1]))] = (
                    int(fields[2]), int(fields[3])
                )
    return result


def extract(database: Path, intervals, targets, expected_fields: int) -> list[str]:
    wanted = set(targets)
    rows: dict[tuple[str, int, str, str], str] = {}
    with database.open("rb") as handle:
        for chrom, pos, ref, alt in targets:
            key = (chrom, (pos // 100) * 100)
            if key not in intervals:
                continue
            start, end = intervals[key]
            handle.seek(start)
            payload = handle.read(end - start).decode("utf-8", errors="strict")
            for raw in payload.splitlines():
                values = raw.split("\t")
                if len(values) != expected_fields:
                    continue
                row_key = (values[0].removeprefix("chr"), int(values[1]), values[3], values[4])
                if row_key in wanted:
                    rows[row_key] = raw
    missing = sorted(wanted - set(rows))
    if missing:
        raise SystemExit(f"Target dbNSFP rows not found: {missing}")
    return [rows[target] for target in targets]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--annovar-index", required=True, type=Path)
    parser.add_argument("--targets", required=True, type=Path,
                        help="Tab-separated chrom, pos, ref, alt without a header")
    parser.add_argument("--output-prefix", required=True, type=Path)
    parser.add_argument("--bgzip", default="bgzip")
    parser.add_argument("--tabix", default="tabix")
    args = parser.parse_args()

    fields, removed = corrected_fields(read_header(args.database))
    targets = load_targets(args.targets)
    rows = extract(args.database, load_index(args.annovar_index), targets, len(fields))
    args.output_prefix.parent.mkdir(parents=True, exist_ok=True)
    plain = Path(f"{args.output_prefix}.tsv")
    bgzf = Path(f"{args.output_prefix}.tsv.gz")
    schema = Path(f"{args.output_prefix}.schema.json")
    manifest = Path(f"{args.output_prefix}.manifest.json")
    plain.write_text("\t".join(fields) + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    with bgzf.open("wb") as output:
        subprocess.run([args.bgzip, "-c", str(plain)], check=True, stdout=output)
    subprocess.run([args.tabix, "-f", "-s", "1", "-b", "2", "-e", "3", str(bgzf)], check=True)
    schema_payload = {
        "module": "EXTERNAL_DBNSFP",
        "schema_version": "dbNSFP47c-body-131-v1",
        "assembly": "GRCh38",
        "corrected_fields": fields,
        "excluded_fields": removed,
        "status": "TEST_ONLY_TARGETED_STAGING",
        "source_database": str(args.database),
    }
    schema.write_text(json.dumps(schema_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    payload = {
        "status": "PASS",
        "scope": "TEST_ONLY_TARGETED_STAGING",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_database": str(args.database),
        "source_index": str(args.annovar_index),
        "target_count": len(targets),
        "extracted_row_count": len(rows),
        "targets": [f"GRCh38:{c}:{p}:{r}:{a}" for c, p, r, a in targets],
        "outputs": {
            "database": str(bgzf), "index": f"{bgzf}.tbi", "schema": str(schema)
        },
        "sha256": {
            "database": sha256(bgzf), "index": sha256(Path(f"{bgzf}.tbi")), "schema": sha256(schema)
        },
        "warning": "This targeted fixture validates real source records; it is not a production full-dbNSFP staging resource.",
    }
    manifest.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
