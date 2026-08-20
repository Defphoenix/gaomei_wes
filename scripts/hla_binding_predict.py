#!/usr/bin/env python3
"""Run NetMHCpan and/or MHCflurry and write a normalized consensus table."""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Sequence, Tuple


Record = Tuple[str, str]
PredictionKey = Tuple[str, str, str]


def read_fasta(path: Path) -> List[Record]:
    records: List[Record] = []
    name = ""
    chunks: List[str] = []
    with path.open("rt") as handle:
        for raw in handle:
            line = raw.strip()
            if not line:
                continue
            if line.startswith(">"):
                if name:
                    records.append((name, "".join(chunks)))
                name = line[1:].split()[0]
                chunks = []
            else:
                chunks.append(line)
    if name:
        records.append((name, "".join(chunks)))
    return records


def parse_alleles(raw: str) -> List[str]:
    return list(dict.fromkeys(
        item.strip() for item in raw.replace(";", ",").split(",") if item.strip()
    ))


def canonical_allele(raw: str) -> str:
    value = raw.strip().upper().replace("HLA-", "")
    if "*" in value:
        locus, fields = value.split("*", 1)
    else:
        match = re.match(r"([A-Z0-9]+)(\d{2}:\d{2}(?::\d{2})?.*)", value)
        if not match:
            return raw.strip()
        locus, fields = match.groups()
    fields = ":".join(fields.split(":")[:2])
    return f"HLA-{locus}*{fields}"


def netmhcpan_allele(raw: str) -> str:
    return canonical_allele(raw).replace("*", "")


def executable_exists(command: str) -> bool:
    path = Path(command)
    return (path.is_file() and path.stat().st_mode & 0o111 != 0) or shutil.which(command) is not None


def as_float(value: str) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def simple_score(peptide: str, allele: str) -> Tuple[float, float]:
    hydrophobic = sum(1 for aa in peptide if aa in "AILMFWVY")
    aromatic = sum(1 for aa in peptide if aa in "FWY")
    length_penalty = abs(len(peptide) - 9) * 0.15
    allele_seed = (sum(ord(ch) for ch in allele) % 17) / 100.0
    score = max(
        0.01,
        min(
            0.99,
            0.12 + hydrophobic / max(len(peptide), 1) * 0.65
            + aromatic * 0.03 - length_penalty + allele_seed,
        ),
    )
    affinity_nm = max(20.0, 50000.0 / (1.0 + score * 80.0))
    return round(affinity_nm, 3), round((1.0 - score) * 5.0, 4)


def write_simple_raw(
    records: Sequence[Record], alleles: Sequence[str], output: Path
) -> Dict[PredictionKey, Dict[str, str]]:
    parsed: Dict[PredictionKey, Dict[str, str]] = {}
    with output.open("wt", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["peptide_id", "peptide", "allele", "affinity_nm", "rank"])
        for peptide_id, peptide in records:
            for allele in alleles:
                affinity, rank = simple_score(peptide, allele)
                canonical = canonical_allele(allele)
                writer.writerow([peptide_id, peptide, canonical, affinity, rank])
                parsed[(peptide_id, peptide, canonical)] = {
                    "affinity_nm": str(affinity),
                    "rank": str(rank),
                }
    return parsed


def run_mhcflurry(
    records: Sequence[Record], alleles: Sequence[str], raw_output: Path, tool: str
) -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        peptide_csv = Path(tmpdir) / "peptides.csv"
        with peptide_csv.open("wt", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["allele", "peptide", "peptide_id"])
            for peptide_id, peptide in records:
                for allele in alleles:
                    writer.writerow([canonical_allele(allele), peptide, peptide_id])
        subprocess.run(
            [tool, "--out", str(raw_output), "--output-delimiter", "\t", "--no-throw", str(peptide_csv)],
            check=True,
        )


def parse_mhcflurry(path: Path) -> Dict[PredictionKey, Dict[str, str]]:
    parsed: Dict[PredictionKey, Dict[str, str]] = {}
    with path.open("rt") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            peptide_id = row.get("peptide_id", "")
            peptide = row.get("peptide", "")
            allele = canonical_allele(row.get("allele", ""))
            if not peptide or not allele:
                continue
            parsed[(peptide_id, peptide, allele)] = {
                "affinity_nm": row.get("mhcflurry_affinity", row.get("affinity", ".")),
                "affinity_percentile": row.get(
                    "mhcflurry_affinity_percentile", row.get("affinity_percentile", ".")
                ),
                "presentation_score": row.get("mhcflurry_presentation_score", "."),
                "presentation_percentile": row.get("mhcflurry_presentation_percentile", "."),
            }
    return parsed


def run_netmhcpan(
    records: Sequence[Record], alleles: Sequence[str], raw_output: Path, tool: str
) -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        fasta = Path(tmpdir) / "peptides.fa"
        with fasta.open("wt") as handle:
            for peptide_id, peptide in records:
                handle.write(f">{peptide_id}\n{peptide}\n")
        with raw_output.open("wt") as handle:
            subprocess.run(
                [tool, "-f", str(fasta), "-a", ",".join(netmhcpan_allele(item) for item in alleles), "-BA"],
                check=True,
                stdout=handle,
            )


def parse_netmhcpan(
    path: Path, records: Sequence[Record]
) -> Dict[PredictionKey, Dict[str, str]]:
    parsed: Dict[PredictionKey, Dict[str, str]] = {}
    sequence_ids: Dict[str, List[str]] = {}
    for peptide_id, peptide in records:
        sequence_ids.setdefault(peptide, []).append(peptide_id)

    header: List[str] = []
    with path.open("rt", errors="replace") as handle:
        for raw in handle:
            tokens = raw.strip().split()
            if not tokens:
                continue
            if "Pos" in tokens and "MHC" in tokens and "Peptide" in tokens:
                header = tokens
                continue
            if not header or not tokens[0].isdigit() or len(tokens) < 3:
                continue

            values = dict(zip(header, tokens))
            peptide = values.get("Peptide", tokens[2])
            allele = canonical_allele(values.get("MHC", tokens[1]))
            peptide_id = values.get("Identity", "")
            known_ids = sequence_ids.get(peptide, [])
            if known_ids and peptide_id not in known_ids:
                peptide_id = known_ids[0]
            elif not peptide_id or peptide_id in {"PEPLIST", "Sequence"}:
                peptide_id = known_ids[0] if known_ids else ""
            rank_el = values.get("%Rank_EL", values.get("Rank_EL", "."))
            rank_ba = values.get("%Rank_BA", values.get("Rank_BA", "."))
            affinity = values.get("Aff(nM)", values.get("Aff", "."))
            bind_level = values.get("BindLevel", "")
            if len(tokens) >= 2 and tokens[-2] == "<=" and tokens[-1] in {"SB", "WB"}:
                bind_level = tokens[-1]
            elif tokens[-1] in {"<=SB", "<=WB"}:
                bind_level = tokens[-1].replace("<=", "")
            parsed[(peptide_id, peptide, allele)] = {
                "score_el": values.get("Score_EL", "."),
                "rank_el": rank_el,
                "score_ba": values.get("Score_BA", "."),
                "rank_ba": rank_ba,
                "affinity_nm": affinity,
                "native_bind_level": bind_level or ".",
            }
    return parsed


def binder_class(
    affinity: float | None,
    rank: float | None,
    strong_nm: float,
    weak_nm: float,
    strong_rank: float | None = None,
    weak_rank: float | None = None,
) -> str:
    if rank is not None and strong_rank is not None and rank <= strong_rank:
        return "strong"
    if affinity is not None and affinity <= strong_nm:
        return "strong"
    if rank is not None and weak_rank is not None and rank <= weak_rank:
        return "weak"
    if affinity is not None and affinity <= weak_nm:
        return "weak"
    if affinity is None and rank is None:
        return "not_run"
    return "non_binder"


def consensus_label(netmhcpan_call: str, mhcflurry_call: str) -> str:
    if netmhcpan_call == "strong" and mhcflurry_call == "strong":
        return "both_strong"
    if netmhcpan_call == "strong":
        return "netmhcpan_only_strong"
    if mhcflurry_call == "strong":
        return "mhcflurry_only_strong"
    if "weak" in {netmhcpan_call, mhcflurry_call}:
        return "weak_supported"
    if {netmhcpan_call, mhcflurry_call} == {"not_run"}:
        return "no_production_prediction"
    if "not_run" in {netmhcpan_call, mhcflurry_call}:
        return "single_tool_non_binder"
    return "both_non_binder"


def write_consensus(
    records: Sequence[Record],
    alleles: Sequence[str],
    netmhcpan: Mapping[PredictionKey, Mapping[str, str]],
    mhcflurry: Mapping[PredictionKey, Mapping[str, str]],
    simple: Mapping[PredictionKey, Mapping[str, str]],
    output: Path,
    strong_nm: float,
    weak_nm: float,
    netmhcpan_strong_rank: float,
    netmhcpan_weak_rank: float,
) -> int:
    fields = [
        "peptide_id", "peptide", "mer", "allele",
        "netmhcpan_affinity_nm", "netmhcpan_rank_el", "netmhcpan_rank_ba",
        "netmhcpan_native_bind_level", "netmhcpan_binder",
        "mhcflurry_affinity_nm", "mhcflurry_affinity_percentile",
        "mhcflurry_presentation_score", "mhcflurry_presentation_percentile",
        "mhcflurry_binder", "simple_affinity_nm", "simple_rank",
        "strong_binder_tools", "weak_binder_tools", "consensus_class",
    ]
    count = 0
    with output.open("wt", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for peptide_id, peptide in records:
            for raw_allele in alleles:
                allele = canonical_allele(raw_allele)
                key = (peptide_id, peptide, allele)
                net = dict(netmhcpan.get(key, {}))
                flurry = dict(mhcflurry.get(key, {}))
                smoke = dict(simple.get(key, {}))
                net_call = binder_class(
                    as_float(net.get("affinity_nm", ".")),
                    as_float(net.get("rank_el", ".")),
                    strong_nm,
                    weak_nm,
                    netmhcpan_strong_rank,
                    netmhcpan_weak_rank,
                )
                flurry_call = binder_class(
                    as_float(flurry.get("affinity_nm", ".")),
                    as_float(flurry.get("affinity_percentile", ".")),
                    strong_nm,
                    weak_nm,
                    0.5,
                    2.0,
                )
                calls = {"NetMHCpan": net_call, "MHCflurry": flurry_call}
                writer.writerow({
                    "peptide_id": peptide_id,
                    "peptide": peptide,
                    "mer": len(peptide),
                    "allele": allele,
                    "netmhcpan_affinity_nm": net.get("affinity_nm", "."),
                    "netmhcpan_rank_el": net.get("rank_el", "."),
                    "netmhcpan_rank_ba": net.get("rank_ba", "."),
                    "netmhcpan_native_bind_level": net.get("native_bind_level", "."),
                    "netmhcpan_binder": net_call,
                    "mhcflurry_affinity_nm": flurry.get("affinity_nm", "."),
                    "mhcflurry_affinity_percentile": flurry.get("affinity_percentile", "."),
                    "mhcflurry_presentation_score": flurry.get("presentation_score", "."),
                    "mhcflurry_presentation_percentile": flurry.get("presentation_percentile", "."),
                    "mhcflurry_binder": flurry_call,
                    "simple_affinity_nm": smoke.get("affinity_nm", "."),
                    "simple_rank": smoke.get("rank", "."),
                    "strong_binder_tools": ",".join(
                        name for name, call in calls.items() if call == "strong"
                    ) or ".",
                    "weak_binder_tools": ",".join(
                        name for name, call in calls.items() if call == "weak"
                    ) or ".",
                    "consensus_class": consensus_label(net_call, flurry_call),
                })
                count += 1
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--peptides", required=True, type=Path)
    parser.add_argument("--alleles", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--tool", default="auto",
        choices=["auto", "both", "netmhcpan", "mhcflurry", "simple"],
    )
    parser.add_argument("--netmhcpan-bin", default="netMHCpan")
    parser.add_argument("--mhcflurry-bin", default="mhcflurry-predict")
    parser.add_argument("--threshold-nm", type=float, default=500.0)
    parser.add_argument("--strong-threshold-nm", type=float, default=50.0)
    parser.add_argument("--netmhcpan-strong-rank", type=float, default=0.5)
    parser.add_argument("--netmhcpan-weak-rank", type=float, default=2.0)
    args = parser.parse_args()

    records = read_fasta(args.peptides)
    alleles = parse_alleles(args.alleles)
    if not records:
        raise ValueError(f"No peptides found in FASTA: {args.peptides}")
    if not alleles:
        raise ValueError("No HLA alleles provided")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    net_available = executable_exists(args.netmhcpan_bin)
    flurry_available = executable_exists(args.mhcflurry_bin)
    selected: List[str] = []
    if args.tool == "auto":
        selected = [
            name for name, available in (
                ("netmhcpan", net_available), ("mhcflurry", flurry_available)
            ) if available
        ]
        if not selected:
            raise FileNotFoundError(
                "No production HLA predictor found. Install/configure NetMHCpan or "
                "MHCflurry, or explicitly use --tool simple for a connectivity test."
            )
    elif args.tool == "both":
        if not net_available or not flurry_available:
            raise FileNotFoundError("--tool both requires both NetMHCpan and MHCflurry")
        selected = ["netmhcpan", "mhcflurry"]
    else:
        selected = [args.tool]

    net_predictions: Dict[PredictionKey, Dict[str, str]] = {}
    flurry_predictions: Dict[PredictionKey, Dict[str, str]] = {}
    simple_predictions: Dict[PredictionKey, Dict[str, str]] = {}
    stem = args.output.with_suffix("")

    if "netmhcpan" in selected:
        if not net_available:
            raise FileNotFoundError(f"NetMHCpan not found: {args.netmhcpan_bin}")
        net_raw = Path(f"{stem}.netmhcpan.raw.txt")
        run_netmhcpan(records, alleles, net_raw, args.netmhcpan_bin)
        net_predictions = parse_netmhcpan(net_raw, records)
    if "mhcflurry" in selected:
        if not flurry_available:
            raise FileNotFoundError(f"MHCflurry not found: {args.mhcflurry_bin}")
        flurry_raw = Path(f"{stem}.mhcflurry.raw.tsv")
        run_mhcflurry(records, alleles, flurry_raw, args.mhcflurry_bin)
        flurry_predictions = parse_mhcflurry(flurry_raw)
    if "simple" in selected:
        simple_raw = Path(f"{stem}.simple.raw.tsv")
        simple_predictions = write_simple_raw(records, alleles, simple_raw)

    count = write_consensus(
        records, alleles, net_predictions, flurry_predictions, simple_predictions,
        args.output, args.strong_threshold_nm, args.threshold_nm,
        args.netmhcpan_strong_rank, args.netmhcpan_weak_rank,
    )
    print(f"binding_records={count}")
    print(f"binding_output={args.output}")
    print(f"binding_tools={','.join(selected)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
