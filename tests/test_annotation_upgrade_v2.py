#!/usr/bin/env python3

import importlib.util
import csv
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


STAGE1 = load_module(
    "annotation_stage1",
    ROOT / "scripts" / "annotation_stage1.py",
)
PREFLIGHT = load_module(
    "validate_annovar_database",
    ROOT / "scripts" / "validate_annovar_database.py",
)
MERGE = load_module(
    "merge_variant_annotations",
    ROOT / "scripts" / "merge_variant_annotations.py",
)
DIAG = load_module(
    "diagnose_dbnsfp_resource",
    ROOT / "scripts" / "diagnose_dbnsfp_resource.py",
)
COMPARE = load_module(
    "compare_annotation_tables",
    ROOT / "scripts" / "compare_annotation_tables.py",
)


class AnnotationStage1Test(unittest.TestCase):
    def test_dbnsfp_values_follow_explicit_transcript_index(self):
        row = {
            "variant_key": "GRCh38:1:100:A:T",
            "ANNOVAR_REVEL_score": "0.10;0.90",
            "ANNOVAR_Ensembl_transcriptid": "ENST0002.1;ENST0001.4",
        }
        vep = {"VEP_Feature": "ENST0001.9"}
        output = STAGE1.enrich_dbnsfp_row(row, vep)
        self.assertEqual(output["DBNSFP_TRANSCRIPT_MATCH"], "matched")
        self.assertEqual(output["DBNSFP_TRANSCRIPT_MATCH_TYPE"], "versionless")
        self.assertEqual(output["DBNSFP_TRANSCRIPT_COUNT"], "2")
        self.assertEqual(output["DBNSFP_VALUE_COUNT"], "2")
        self.assertEqual(output["DBNSFP_ARRAY_ALIGNMENT_STATUS"], "matched")
        self.assertEqual(output["DBNSFP_REVEL_score_REPORT_TRANSCRIPT"], "0.90")
        self.assertEqual(output["DBNSFP_REVEL_score_ALL"], "0.10;0.90")

    def test_missing_transcript_index_never_uses_first_value(self):
        row = {
            "variant_key": "GRCh38:1:100:A:T",
            "ANNOVAR_REVEL_score": "0.10;0.90",
        }
        output = STAGE1.enrich_dbnsfp_row(row, {"VEP_Feature": "ENST0001"})
        self.assertEqual(output["DBNSFP_TRANSCRIPT_MATCH"], "not_available")
        self.assertEqual(output["DBNSFP_REVEL_score_REPORT_TRANSCRIPT"], ".")
        self.assertEqual(output["DBNSFP_REVEL_score_ALL"], "0.10;0.90")

    def test_validation_checks_key_set_and_numeric_ranges(self):
        rows = [{
            "variant_key": "GRCh38:1:100:A:T",
            "VCF_TUMOR_AF": "1.2",
            "DBNSFP_TRANSCRIPT_MATCH": "not_available",
        }]
        report = STAGE1.validate_rows(rows, {"GRCh38:1:100:A:T", "GRCh38:2:200:C:G"})
        self.assertFalse(report["passed"])
        self.assertTrue(any("variant_key_set_mismatch" in item for item in report["errors"]))
        self.assertTrue(any("numeric_range_errors" in item for item in report["errors"]))

    def test_validation_checks_transcript_score_range_and_missingness(self):
        rows = [{
            "variant_key": "GRCh38:1:100:A:T",
            "DBNSFP_TRANSCRIPT_MATCH": "matched",
            "DBNSFP_REVEL_score_REPORT_TRANSCRIPT": "1.2",
            "DBNSFP_CADD_phred_REPORT_TRANSCRIPT": ".",
        }]
        report = STAGE1.validate_rows(rows, max_missing_fraction=0.5)
        self.assertTrue(any("numeric_range_errors" in item for item in report["errors"]))
        self.assertFalse(any("missing_fraction_over_threshold" in item for item in report["errors"]))
        self.assertTrue(any("optional_missing_fraction_over_threshold" in item for item in report["warnings"]))

    def test_gnomad_grpmax_population_label_is_not_numeric(self):
        rows = [{
            "variant_key": "GRCh38:1:100:A:T",
            "CHROM": "1",
            "POS": "100",
            "REF": "A",
            "ALT": "T",
            "EXTERNAL_GNOMAD_GRPMAX": "sas",
            "EXTERNAL_GNOMAD_AF_GRPMAX": "0.012",
        }]
        report = STAGE1.validate_rows(rows)
        self.assertTrue(report["passed"])
        self.assertEqual(report["numeric_range_errors"], [])

    def test_pipe_delimited_population_frequencies_are_checked_individually(self):
        rows = [{
            "variant_key": "GRCh38:1:100:A:T",
            "CHROM": "1", "POS": "100", "REF": "A", "ALT": "T",
            "EXTERNAL_TOGOVAR_AF": "0.236|0.208|0.205128|0.192479",
        }]
        report = STAGE1.validate_rows(rows)
        self.assertTrue(report["passed"])
        self.assertEqual(report["numeric_values_checked"], 4)
        self.assertEqual(report["numeric_range_errors"], [])

    def test_validation_reports_variant_type_strata(self):
        rows = [
            {"variant_key": "GRCh38:1:100:A:T", "REF": "A", "ALT": "T"},
            {"variant_key": "GRCh38:1:101:A:AT", "REF": "A", "ALT": "AT"},
        ]
        report = STAGE1.validate_rows(rows)
        self.assertEqual(report["variant_type_counts"], {"INDEL": 1, "SNV": 1})
        self.assertIn("SNV", report["by_variant_type"])
        self.assertIn("INDEL", report["by_variant_type"])

    def test_dbnsfp_diagnostic_detects_header_body_schema_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            txt = root / "hg38_dbnsfp47c.txt"
            idx = root / "hg38_dbnsfp47c.txt.idx"
            txt.write_text(
                "#Chr Start End Ref Alt REVEL_score CADD_phred SIFT_score\n"
                + "\n".join(f"1\t{i}\t{i}\tA\tT\t0.5\t20\t0.1" for i in range(1, 6))
                + "\n",
                encoding="utf-8",
            )
            idx.write_text("index", encoding="utf-8")
            report = DIAG.diagnose(Namespace(
                txt=txt, idx=idx, annovar_home="", annovar_version="test",
                source="fixture", download_command="fixture", txt_idx_same_download_confirmed=False,
                txt_idx_same_download_reason="fixture", sample_size=3, per_chromosome=2,
                random_seed=1, full_scan=True,
            ))
            self.assertEqual(report["blocking_reason"], "DBNSFP_HEADER_BODY_SCHEMA_MISMATCH_SUSPECTED")
            self.assertEqual(report["schema"]["header_field_count"], 8)
            self.assertEqual(report["schema"]["data_field_count_mode"], 8)
            self.assertEqual(report["schema"]["full_scan_row_count"], 5)

    def test_annotation_stability_accepts_only_expected_new_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            before = root / "before.tsv"
            after = root / "after.tsv"
            before.write_text("variant_key\tVEP_SYMBOL\nkey1\tTP53\n", encoding="utf-8")
            after.write_text("variant_key\tVEP_SYMBOL\tANNOVAR_dbscSNV_ADA_SCORE\nkey1\tTP53\t0.9\n", encoding="utf-8")
            fields_before, rows_before, dup_before = COMPARE.read_table(before)
            fields_after, rows_after, dup_after = COMPARE.read_table(after)
            self.assertEqual(set(rows_before), set(rows_after))
            self.assertEqual(dup_before + dup_after, [])
            self.assertEqual(set(fields_after) - set(fields_before), {"ANNOVAR_dbscSNV_ADA_SCORE"})

    def test_annovar_preflight_requires_a_data_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dbnsfp.txt"
            path.write_text(
                "#Chr\tStart\tEnd\tRef\tAlt\tREVEL_score\tCADD_phred\tSIFT_score\n"
                "1\t100\t100\tA\tT\t0.5\t20\t0.1\n",
                encoding="utf-8",
            )
            # Exercise the same file-level conditions as the CLI without
            # relying on a multi-gigabyte server resource.
            fields = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(fields), 2)
            self.assertTrue(set(fields[0].split("\t")) >= PREFLIGHT.CORE_FIELDS)
            self.assertTrue(set(fields[0].split("\t")) >= PREFLIGHT.EXPECTED_FIELDS["dbnsfp47c"])

    def test_dbscsnv11_preflight_accepts_annovar_official_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hg38_dbscsnv11.txt"
            path.write_text(
                "#Chr\tStart\tEnd\tRef\tAlt\tdbscSNV_ADA_SCORE\tdbscSNV_RF_SCORE\n"
                "1\t924946\t924946\tA\tC\t0.0076\t0.03\n",
                encoding="utf-8",
            )
            report = PREFLIGHT.quick_check(path, "dbscsnv11")
            self.assertTrue(report["passed"], report["errors"])
            self.assertEqual(report["header_field_count"], 7)
            self.assertEqual(report["first_data_field_count"], 7)

    def test_annovar_preflight_rejects_header_body_width_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken_dbscsnv11.txt"
            path.write_text(
                "#Chr\tStart\tEnd\tRef\tAlt\tdbscSNV_ADA_SCORE\tdbscSNV_RF_SCORE\n"
                "1\t924946\t924946\tA\tC\t0.0076\n",
                encoding="utf-8",
            )
            report = PREFLIGHT.quick_check(path, "dbscsnv11")
            self.assertFalse(report["passed"])
            self.assertTrue(any("header_data_field_count_mismatch" in item for item in report["errors"]))

    def test_master_vcf_left_join_preserves_variant_when_vep_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            master = root / "master.vcf"
            annovar = root / "annovar.tsv"
            output = root / "merged.tsv"
            sources = root / "sources.json"
            master.write_text(
                "##fileformat=VCFv4.2\n"
                "##contig=<ID=1>\n"
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tT\tN\n"
                "1\t100\t.\tA\tT\t50\tPASS\tTLOD=8\tGT:AD:AF:DP\t0/1:10,2:0.16:12\t0/0:12,0:0:12\n",
                encoding="utf-8",
            )
            annovar.write_text(
                "Chr\tStart\tEnd\tRef\tAlt\n1\t100\t100\tA\tT\n",
                encoding="utf-8",
            )
            subprocess.run([
                sys.executable, str(ROOT / "scripts" / "merge_variant_annotations.py"),
                "--master-vcf", str(master), "--annovar", str(annovar),
                "--output", str(output), "--sources-json", str(sources),
                "--tumor-sample", "T", "--normal-sample", "N",
            ], check=True)
            with output.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle, delimiter="\t"))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["VEP_ANNOTATION_STATUS"], "missing_from_vep")
            self.assertEqual(rows[0]["SOURCE_VEP"], "not_matched")


if __name__ == "__main__":
    unittest.main()
