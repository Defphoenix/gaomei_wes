#!/usr/bin/env python3
"""Create an integrity manifest for a WES web-delivery directory."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delivery-dir", required=True, type=Path)
    parser.add_argument("--pair-id", required=True)
    parser.add_argument("--pipeline-version", default="1.0")
    args = parser.parse_args()

    files = []
    for path in sorted(args.delivery_dir.rglob("*")):
        if not path.is_file() or path.name in {"manifest.json", "checksums.sha256"}:
            continue
        files.append({
            "path": str(path.relative_to(args.delivery_dir)),
            "size": path.stat().st_size,
            "sha256": sha256(path),
        })

    payload = {
        "schema_version": "1.0",
        "pair_id": args.pair_id,
        "pipeline_version": args.pipeline_version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files": files,
        "extension_points": {
            "annotation_databases": [],
            "pipeline_modules": [],
            "additional_artifacts": [],
        },
    }
    manifest = args.delivery_dir / "manifest.json"
    manifest.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    checksums = args.delivery_dir / "checksums.sha256"
    checksums.write_text(
        "".join(f"{item['sha256']}  {item['path']}\n" for item in files),
        encoding="utf-8",
    )
    print(f"manifest={manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
