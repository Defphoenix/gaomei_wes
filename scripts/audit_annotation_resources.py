#!/usr/bin/env python3
"""Create a reproducible local/node9 annotation resource manifest."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path, full: bool) -> str:
    if not full:
        return "not_computed"
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_row(name: str, path: Path, version: str, assembly: str,
             source: str, license_name: str, full_checksum: bool) -> dict:
    exists = path.is_file()
    index_candidates = [Path(str(path) + ".tbi"), Path(str(path) + ".csi"),
                        Path(str(path) + ".idx")]
    index = next((item for item in index_candidates if item.is_file()), None)
    return {
        "database_name": name,
        "database_version": version,
        "assembly": assembly,
        "download_date": datetime.fromtimestamp(
            path.stat().st_mtime, timezone.utc
        ).isoformat() if exists else "",
        "source": source,
        "license": license_name,
        "file_path": str(path),
        "file_size": path.stat().st_size if exists else 0,
        "checksum": sha256(path, full_checksum) if exists else "",
        "index_path": str(index) if index else "",
        "index_status": "present" if index else ("missing" if exists else "not_applicable"),
        "record_count": "",
        "enabled": "unknown",
        "annotation_method": "",
        "match_type": "unknown",
        "status": "present" if exists else "missing",
    }


def candidates(args: argparse.Namespace) -> list[dict]:
    annovar = args.annovar_home / "humandb"
    root = args.database_root
    specs = [
        ("ANNOVAR_refGeneWithVer", annovar / "hg38_refGeneWithVer.txt", "2025-03-03", "GRCh38", "ANNOVAR", "ANNOVAR terms"),
        ("ANNOVAR_avsnp151", annovar / "hg38_avsnp151.txt", "151", "GRCh38", "ANNOVAR", "ANNOVAR terms"),
        ("ANNOVAR_dbscSNV11", annovar / "hg38_dbscsnv11.txt", "1.1", "GRCh38", "ANNOVAR", "ANNOVAR terms"),
        ("ANNOVAR_dbNSFP47c", annovar / "hg38_dbnsfp47c.txt", "4.7c", "GRCh38", "ANNOVAR", "ANNOVAR terms"),
        ("ClinVar", root / "clinvar/clinvar.vcf.gz", "local_snapshot", "GRCh38", "NCBI", "NCBI terms"),
        ("1000G", root / "1000G_database/ALL.wgs.shapeit2_integrated_snvindels_v2a.GRCh38.27022019.sites.vcf.gz", "2019", "GRCh38", "1000 Genomes", "1000 Genomes terms"),
        ("ChinaMAP", root / "mbiobank/mbiobank_ChinaMAP_phase1_v1_reference_panel.sites.vcf.gz", "phase1_v1", "GRCh38", "ChinaMAP", "source-specific"),
        ("CIViC", root / "civic/01-Jul-2026-civic_accepted.vcf", "2026-07-01", "unknown", "CIViC", "CIViC terms"),
        ("DGIdb", root / "dgidb/interactions.tsv", "local_snapshot", "not_applicable", "DGIdb", "DGIdb terms"),
        ("ClinPGx", root / "clinpgx/clinicalVariants.zip", "local_snapshot", "not_applicable", "ClinPGx", "ClinPGx terms"),
        ("mim2gene", root / "mim2gene/mim2gene.txt", "local_snapshot", "not_applicable", "OMIM", "OMIM terms"),
        ("PGS Catalog", root / "PGS_database/pgs_all_metadata_scores.csv", "catalog_snapshot", "GRCh38/various", "PGS Catalog", "PGS terms"),
    ]
    rows = [
        file_row(name, path, version, assembly, source, license_name, args.full_checksum)
        for name, path, version, assembly, source, license_name in specs
    ]
    # gnomAD is stored as chromosome shards; recording only the directory would
    # hide missing shards or indexes, so emit one row per compressed VCF shard.
    gnomad_root = root / "gnomAD"
    gnomad_shards = sorted(gnomad_root.glob("*.vcf.bgz"))
    if gnomad_shards:
        rows.extend(
            file_row(
                f"gnomAD_exomes_v4.1.1_{path.stem.replace('.vcf', '')}",
                path,
                "4.1.1",
                "GRCh38",
                "gnomAD",
                "gnomAD terms",
                args.full_checksum,
            )
            for path in gnomad_shards
        )
    else:
        rows.append(file_row(
            "gnomAD_exomes_v4.1.1",
            gnomad_root / "gnomad.exomes.v4.1.1.sites.chr1.vcf.bgz",
            "4.1.1", "GRCh38", "gnomAD", "gnomAD terms", args.full_checksum,
        ))
    rows.append(file_row(
        "dbNSFP5.3a_not_used",
        root / "dbNSFP_database/dbNSFP5.3a_grch38.gz",
        "5.3a", "GRCh38", "dbNSFP", "dbNSFP terms", args.full_checksum,
    ))
    metadata = {
        "ANNOVAR_refGeneWithVer": ("true", "ANNOVAR table_annovar", "gene_level"),
        "ANNOVAR_avsnp151": ("true", "ANNOVAR table_annovar", "exact_variant"),
        "ANNOVAR_dbscSNV11": ("true", "ANNOVAR table_annovar", "exact_variant"),
        "ANNOVAR_dbNSFP47c": ("pending_preflight", "ANNOVAR table_annovar", "exact_variant"),
        "ClinVar": ("true", "bcftools region lookup", "exact_variant"),
        "1000G": ("true", "bcftools region lookup", "exact_variant"),
        "ChinaMAP": ("true", "bcftools region lookup", "exact_variant"),
        "CIViC": ("registered", "custom VCF lookup", "exact_variant"),
        "DGIdb": ("registered", "gene-level table lookup", "gene_level"),
        "ClinPGx": ("registered", "clinical variant lookup", "gene_level"),
        "mim2gene": ("registered", "gene-level table lookup", "gene_level"),
        "PGS Catalog": ("not_used", "independent PGS module", "sample_level"),
        "dbNSFP5.3a_not_used": ("not_used", "not used by policy", "not_used"),
    }
    for row in rows:
        for prefix, values in metadata.items():
            if row["database_name"] == prefix or row["database_name"].startswith(prefix + "_"):
                row["enabled"], row["annotation_method"], row["match_type"] = values
                break
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-root", type=Path,
                        default=Path(os.environ.get(
                            "ANNOTATION_DATABASE_ROOT",
                            "/PUBLIC/gomics/guofenghua/downloads/database",
                        )))
    parser.add_argument("--annovar-home", type=Path,
                        default=Path(os.environ.get(
                            "ANNOVAR_HOME",
                            "/PUBLIC/gomics/guofenghua/software/WES_pipline_software/annovar-current",
                        )))
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--full-checksum", action="store_true")
    args = parser.parse_args()

    rows = candidates(args)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    tsv = args.output_dir / "database_manifest.tsv"
    with tsv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "database_root": str(args.database_root),
        "annovar_home": str(args.annovar_home),
        "full_checksum": args.full_checksum,
        "resources": rows,
    }
    (args.output_dir / "database_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"resources={len(rows)}")
    print(f"present={sum(row['status'] == 'present' for row in rows)}")
    print(f"missing={sum(row['status'] == 'missing' for row in rows)}")
    print(f"manifest={tsv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
