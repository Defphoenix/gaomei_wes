#!/usr/bin/env python3
"""Create an explicit pre-integration projection for field stability audits."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--drop-prefix", action="append", required=True)
    args = parser.parse_args()
    with args.input.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t")
        fields = [
            field for field in (reader.fieldnames or [])
            if not any(field.startswith(prefix) for prefix in args.drop_prefix)
        ]
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=fields, delimiter="\t")
            writer.writeheader()
            for row in reader:
                writer.writerow({field: row.get(field, ".") for field in fields})
    print(f"baseline={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
