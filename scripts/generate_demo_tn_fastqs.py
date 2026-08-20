#!/usr/bin/env python3
"""Generate tiny tumor-normal FASTQ demo datasets for WES pipeline testing.

The reads are simulated from real hg38 reference windows around TP53, BRCA1,
ERBB2/HER2 and BRAF. Tumor reads contain deterministic SNV alleles at configurable
fractions; normal reads remain reference.
"""

from __future__ import annotations

import argparse
import gzip
import random
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Target:
    gene: str
    chrom: str
    start: int
    end: int
    variant_pos: int
    fixed_alt: str = ""


@dataclass(frozen=True)
class Sample:
    sample_id: str
    role: str
    pair_id: str
    somatic_mutations: dict[str, float]
    germline_mutations: dict[str, float]


TARGETS = [
    Target("TP53", "chr17", 7673770, 7674670, 7674220),
    Target("BRCA1", "chr17", 43070500, 43071400, 43070945),
    Target("ERBB2_HER2", "chr17", 39724250, 39725150, 39724701),
    Target("BRAF", "chr7", 140752886, 140753786, 140753336),
    Target("ATP7B", "chr13", 51934348, 51935248, 51934798, "T"),
    Target("ALDH2", "chr12", 111803512, 111804412, 111803962, "A"),
]


GERMLINE_TRUTH = {"ATP7B": 0.50, "ALDH2": 0.50}
SAMPLES = [
    Sample("demo_pair01_normal", "normal", "demo_pair01", {}, GERMLINE_TRUTH),
    Sample("demo_pair01_tumor", "tumor", "demo_pair01", {"TP53": 0.35, "ERBB2_HER2": 0.28, "BRAF": 0.32}, GERMLINE_TRUTH),
    Sample("demo_pair02_normal", "normal", "demo_pair02", {}, GERMLINE_TRUTH),
    Sample("demo_pair02_tumor", "tumor", "demo_pair02", {"BRCA1": 0.40, "TP53": 0.22}, GERMLINE_TRUTH),
]


def run_text(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True)


def resolve_executable(command: str) -> str:
    path = Path(command).expanduser()
    if path.parent != Path("."):
        if not path.is_file():
            raise FileNotFoundError(f"Executable not found: {path}")
        return str(path)
    resolved = shutil.which(command)
    if not resolved:
        raise FileNotFoundError(f"Executable not found in PATH: {command}")
    return resolved


def fetch_ref(samtools: str, fasta: Path, chrom: str, start: int, end: int) -> str:
    text = run_text([samtools, "faidx", str(fasta), f"{chrom}:{start}-{end}"])
    return "".join(line.strip() for line in text.splitlines() if not line.startswith(">")).upper()


def alt_base(ref: str) -> str:
    return {"A": "T", "T": "A", "C": "G", "G": "C"}.get(ref.upper(), "A")


def reverse_complement(seq: str) -> str:
    return seq.translate(str.maketrans("ACGTNacgtn", "TGCANtgcan"))[::-1].upper()


def mutate_fragment(fragment: str, target: Target, fragment_start: int, alt: str) -> str:
    idx = target.variant_pos - fragment_start
    if 0 <= idx < len(fragment):
        fragment = fragment[:idx] + alt + fragment[idx + 1 :]
    return fragment


def paired_reads(fragment: str, read_len: int, reverse_first: bool) -> tuple[str, str]:
    if reverse_first:
        return reverse_complement(fragment[-read_len:]), fragment[:read_len]
    return fragment[:read_len], reverse_complement(fragment[-read_len:])


def write_fastq_record(handle, name: str, seq: str) -> None:
    qual = "I" * len(seq)
    handle.write(f"@{name}\n{seq}\n+\n{qual}\n")


def simulate_sample(
    sample: Sample,
    fasta: Path,
    out_dir: Path,
    targets: list[Target],
    pairs_per_target: int,
    background_pairs_per_target: int,
    read_len: int,
    insert_size: int,
    seed: int,
    samtools: str,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    rng = random.Random(seed)
    sample_dir = out_dir / sample.sample_id
    sample_dir.mkdir(parents=True, exist_ok=True)
    r1_path = sample_dir / f"{sample.sample_id}_R1.fastq.gz"
    r2_path = sample_dir / f"{sample.sample_id}_R2.fastq.gz"
    truth_rows: list[dict[str, str]] = []
    germline_rows: list[dict[str, str]] = []

    target_refs = {t.gene: fetch_ref(samtools, fasta, t.chrom, t.start, t.end) for t in targets}

    with gzip.open(r1_path, "wt") as r1, gzip.open(r2_path, "wt") as r2:
        read_index = 1
        for target in targets:
            ref_window = target_refs[target.gene]
            ref_at_variant = ref_window[target.variant_pos - target.start]
            alt = target.fixed_alt or alt_base(ref_at_variant)
            allele_fraction = sample.somatic_mutations.get(
                target.gene, sample.germline_mutations.get(target.gene, 0.0)
            )
            alt_pairs = int(round(pairs_per_target * allele_fraction))

            if target.gene in sample.somatic_mutations:
                truth_rows.append(
                    {
                        "pair_id": sample.pair_id,
                        "tumor_sample": sample.sample_id,
                        "gene": target.gene,
                        "chrom": target.chrom,
                        "pos": str(target.variant_pos),
                        "ref": ref_at_variant,
                        "alt": alt,
                        "expected_af": f"{allele_fraction:.2f}",
                    }
                )
            if sample.role == "normal" and target.gene in sample.germline_mutations:
                germline_rows.append({
                    "pair_id": sample.pair_id,
                    "normal_sample": sample.sample_id,
                    "gene": target.gene,
                    "chrom": target.chrom,
                    "pos": str(target.variant_pos),
                    "ref": ref_at_variant,
                    "alt": alt,
                    "expected_af": f"{allele_fraction:.2f}",
                    "expected_interpretation": (
                        "ClinVar_Pathogenic_Wilson_disease"
                        if target.gene == "ATP7B" else "pharmacogenomic_educational_trait"
                    ),
                })

            max_offset = len(ref_window) - insert_size
            for pair_i in range(pairs_per_target):
                # Every fragment spans the truth position. Varying its offset
                # distributes the allele between R1 and R2 while preserving the
                # requested AF among reads that are informative at the site.
                center = target.variant_pos - target.start - insert_size // 2
                offset = max(0, min(max_offset, center + rng.randint(-100, 100)))

                fragment_start = target.start + offset
                fragment = ref_window[offset : offset + insert_size]
                carries_alt = pair_i < alt_pairs
                if carries_alt:
                    fragment = mutate_fragment(fragment, target, fragment_start, alt)

                # Real paired-end libraries contain templates in both read
                # orientations. Alternating them prevents an artificial
                # F1R2-only signal in Mutect2's orientation-bias model.
                r1_seq, r2_seq = paired_reads(fragment, read_len, pair_i % 2 == 1)
                read_name = (
                    f"{sample.sample_id}_{target.gene}_{read_index}_"
                    f"{'ALT' if carries_alt else 'REF'}"
                )
                write_fastq_record(r1, f"{read_name}/1", r1_seq)
                write_fastq_record(r2, f"{read_name}/2", r2_seq)
                read_index += 1

            for pair_i in range(background_pairs_per_target):
                offset = rng.randint(0, max_offset)
                fragment = ref_window[offset : offset + insert_size]
                r1_seq, r2_seq = paired_reads(fragment, read_len, pair_i % 2 == 1)
                read_name = f"{sample.sample_id}_{target.gene}_BG_{read_index}"
                write_fastq_record(r1, f"{read_name}/1", r1_seq)
                write_fastq_record(r2, f"{read_name}/2", r2_seq)
                read_index += 1

    return truth_rows, germline_rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--pairs-per-target", type=int, default=330)
    parser.add_argument("--background-pairs-per-target", type=int, default=5000)
    parser.add_argument("--read-len", type=int, default=150)
    parser.add_argument("--insert-size", type=int, default=300)
    parser.add_argument("--seed", type=int, default=20260713)
    parser.add_argument(
        "--pair",
        choices=("pair01", "pair02", "all"),
        default="all",
        help="Generate one selected tumor-normal pair or both pairs.",
    )
    parser.add_argument("--samtools", default="samtools")
    args = parser.parse_args()

    if args.read_len <= 0 or args.insert_size <= 0 or args.pairs_per_target <= 0:
        parser.error("read length, insert size and pairs per target must be positive")
    if args.read_len > args.insert_size:
        parser.error("read length cannot exceed insert size")
    samtools = resolve_executable(args.samtools)
    if not args.reference.is_file():
        parser.error(f"reference FASTA not found: {args.reference}")
    if not Path(f"{args.reference}.fai").is_file():
        parser.error(f"reference FASTA index not found: {args.reference}.fai")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    fastq_dir = args.out_dir / "fastq"
    fastq_dir.mkdir(parents=True, exist_ok=True)

    bed_path = args.out_dir / "demo_targets.tp53_brca1_her2.bed"
    with bed_path.open("w") as bed:
        for target in sorted(TARGETS, key=lambda item: (item.chrom, item.start)):
            bed.write(f"{target.chrom}\t{target.start - 1}\t{target.end}\t{target.gene}\n")

    selected_samples = [
        sample
        for sample in SAMPLES
        if args.pair == "all" or sample.pair_id == f"demo_{args.pair}"
    ]
    truth_rows: list[dict[str, str]] = []
    germline_rows: list[dict[str, str]] = []
    for i, sample in enumerate(selected_samples):
        somatic_truth, sample_germline = simulate_sample(
                sample,
                args.reference,
                fastq_dir,
                TARGETS,
                args.pairs_per_target,
                args.background_pairs_per_target,
                args.read_len,
                args.insert_size,
                args.seed + i,
                samtools,
            )
        truth_rows.extend(somatic_truth)
        germline_rows.extend(sample_germline)

    truth_path = args.out_dir / "demo_truth_mutations.tsv"
    with truth_path.open("w") as truth:
        cols = ["pair_id", "tumor_sample", "gene", "chrom", "pos", "ref", "alt", "expected_af"]
        truth.write("\t".join(cols) + "\n")
        for row in truth_rows:
            truth.write("\t".join(row[c] for c in cols) + "\n")

    germline_truth_path = args.out_dir / "demo_truth_germline.tsv"
    with germline_truth_path.open("w") as truth:
        cols = [
            "pair_id", "normal_sample", "gene", "chrom", "pos", "ref", "alt",
            "expected_af", "expected_interpretation",
        ]
        truth.write("\t".join(cols) + "\n")
        for row in germline_rows:
            truth.write("\t".join(row[c] for c in cols) + "\n")

    readme = args.out_dir / "README_demo_data.md"
    readme.write_text(
        "\n".join(
            [
                "# Synthetic tumor-normal WES demo data",
                "",
                "Generated samples:",
                *[
                    f"- {sample.sample_id} ({sample.role})"
                    for sample in selected_samples
                ],
                "",
                "Target genes: TP53, BRCA1, ERBB2/HER2, BRAF, ATP7B and ALDH2.",
                f"BED: {bed_path}",
                f"Truth TSV: {truth_path}",
                f"Germline truth TSV: {germline_truth_path}",
                "",
                "These FASTQs are synthetic and are intended only for pipeline demonstration.",
            ]
        )
        + "\n"
    )

    print(f"FASTQ directory: {fastq_dir}")
    print(f"BED: {bed_path}")
    print(f"Truth: {truth_path}")
    print(f"Germline truth: {germline_truth_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
