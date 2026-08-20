#!/usr/bin/env python3
"""Create the immutable Stage-1 master VCF from a GRCh38 input VCF."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def run(command: list[str]) -> None:
    subprocess.run(command, check=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def contigs_from_header(path: Path, bcftools: str) -> list[str]:
    result = subprocess.run(
        [bcftools, "query", "-f", "%CHROM\\n", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return sorted({line.strip() for line in result.stdout.splitlines() if line.strip()})


def ref_contigs(fai: Path) -> set[str]:
    return {line.split("\t", 1)[0] for line in fai.read_text().splitlines() if line}


def make_chrom_map(contigs: list[str], reference_contigs: set[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for contig in contigs:
        if contig in reference_contigs:
            continue
        candidate = contig[3:] if contig.lower().startswith("chr") else f"chr{contig}"
        if candidate in reference_contigs:
            mapping[contig] = candidate
    return mapping


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-vcf", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--output-vcf", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--bcftools", default="bcftools")
    args = parser.parse_args()

    if not args.input_vcf.is_file():
        raise SystemExit(f"input VCF not found: {args.input_vcf}")
    if not args.reference.is_file():
        raise SystemExit(f"reference FASTA not found: {args.reference}")
    fai = Path(str(args.reference) + ".fai")
    if not fai.is_file():
        raise SystemExit(f"reference FASTA index not found: {fai}")

    args.output_vcf.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    prefix = args.output_vcf.with_suffix("")
    norm_tmp = Path(str(prefix) + ".split_leftnorm.tmp.vcf.gz")
    renamed_tmp = Path(str(prefix) + ".chrom_renamed.tmp.vcf.gz")
    map_path = Path(str(prefix) + ".chromosome_map.tsv")
    for path in (norm_tmp, renamed_tmp):
        path.unlink(missing_ok=True)
        Path(str(path) + ".tbi").unlink(missing_ok=True)

    norm_command = [
        args.bcftools, "norm", "-f", str(args.reference), "-m", "-any",
        "-c", "e", "-Oz", "-o", str(norm_tmp), str(args.input_vcf),
    ]
    run(norm_command)
    run([args.bcftools, "index", "-f", "-t", str(norm_tmp)])

    contigs = contigs_from_header(norm_tmp, args.bcftools)
    mapping = make_chrom_map(contigs, ref_contigs(fai))
    map_command: list[str] = []
    if mapping:
        map_path.write_text(
            "".join(f"{old}\t{new}\n" for old, new in sorted(mapping.items())),
            encoding="utf-8",
        )
        map_command = [
            args.bcftools, "annotate", "--rename-chrs", str(map_path),
            "-Oz", "-o", str(renamed_tmp), str(norm_tmp),
        ]
        run(map_command)
        sort_input = renamed_tmp
    else:
        map_path.write_text("", encoding="utf-8")
        sort_input = norm_tmp

    sort_command = [args.bcftools, "sort", "-Oz", "-o", str(args.output_vcf), str(sort_input)]
    run(sort_command)
    run([args.bcftools, "index", "-f", "-t", str(args.output_vcf)])

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_vcf": str(args.input_vcf),
        "output_vcf": str(args.output_vcf),
        "reference_fasta": str(args.reference),
        "reference_fasta_sha256": sha256(args.reference),
        "reference_fai": str(fai),
        "reference_contig_count": len(ref_contigs(fai)),
        "input_contigs_observed": contigs,
        "chromosome_map": mapping,
        "chromosome_map_path": str(map_path),
        "commands": {
            "bcftools_norm": norm_command,
            "bcftools_rename": map_command,
            "bcftools_sort": sort_command,
        },
        "normalization_steps": [
            "GRCh38 FASTA REF validation with bcftools norm -c e",
            "multiallelic decomposition with bcftools norm -m -any",
            "indel left-alignment and minimal representation with bcftools norm",
            "chromosome naming harmonization against FASTA .fai",
            "variant_key generation after these steps",
        ],
    }
    args.manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    norm_tmp.unlink(missing_ok=True)
    Path(str(norm_tmp) + ".tbi").unlink(missing_ok=True)
    renamed_tmp.unlink(missing_ok=True)
    Path(str(renamed_tmp) + ".tbi").unlink(missing_ok=True)
    print(json.dumps({
        "output_vcf": str(args.output_vcf),
        "reference_fasta_sha256": manifest["reference_fasta_sha256"],
        "chromosome_renames": len(mapping),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
