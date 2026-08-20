#!/usr/bin/env python3
"""Finalize an already indexed EXTERNAL_DBNSFP staging directory."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args()

    schema = args.root / "dbnsfp47c.schema.json"
    database = args.root / "hg38_dbnsfp47c.external.txt.bgz"
    index = Path(f"{database}.tbi")
    for path in (args.source, schema, database, index):
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"required file missing or empty: {path}")

    checksums_path = args.root / "checksums.sha256"
    existing = {}
    if checksums_path.is_file():
        for raw in checksums_path.read_text(encoding="utf-8").splitlines():
            fields = raw.split(maxsplit=1)
            if len(fields) == 2:
                existing[str(Path(fields[1]).resolve())] = fields[0]
    db_digest = existing.get(str(database.resolve())) or sha256(database)
    index_digest = existing.get(str(index.resolve())) or sha256(index)

    doc = json.loads(schema.read_text(encoding="utf-8"))
    doc.update({
        "status": "PRODUCTION_READY",
        "staged_database": str(database),
        "staged_index": str(index),
        "production_ready_at": datetime.now(timezone.utc).isoformat(),
    })
    schema.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    schema_digest = sha256(schema)
    checksums_path.write_text(
        f"{schema_digest}  {schema}\n{db_digest}  {database}\n{index_digest}  {index}\n",
        encoding="utf-8",
    )

    manifest = {
        "module": "EXTERNAL_DBNSFP",
        "status": "PRODUCTION_READY",
        "assembly": "GRCh38",
        "schema_version": doc["schema_version"],
        "ready_at": datetime.now(timezone.utc).isoformat(),
        "source": {"path": str(args.source), "size": args.source.stat().st_size},
        "database": {"path": str(database), "size": database.stat().st_size, "sha256": db_digest},
        "index": {"path": str(index), "size": index.stat().st_size, "sha256": index_digest},
        "schema": {"path": str(schema), "sha256": schema_digest},
        "checksums": str(checksums_path),
    }
    ready = args.root / "production.ready.json"
    temporary = args.root / ".production.ready.json.tmp"
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(ready)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

