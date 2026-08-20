#!/usr/bin/env python3
import importlib.util
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("external_dbnsfp", ROOT / "scripts" / "external_dbnsfp.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


class ExternalDbnsfpTest(unittest.TestCase):
    def test_schema_removes_exactly_the_23_absent_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hg38_dbnsfp47c.txt"
            fields = ["#Chr", "Start", "End", "Ref", "Alt"] + [
                "Polyphen2_HDIV_score", "Polyphen2_HDIV_rankscore", "Polyphen2_HDIV_pred",
                "Polyphen2_HVAR_score", "Polyphen2_HVAR_rankscore", "Polyphen2_HVAR_pred",
                "VEST4_score", "VEST4_rankscore", "REVEL_score", "REVEL_rankscore",
                "ClinPred_score", "ClinPred_rankscore", "ClinPred_pred",
                "AlphaMissense_score", "AlphaMissense_rankscore", "AlphaMissense_pred",
                "CADD_raw", "CADD_raw_rankscore", "CADD_phred",
                "GenoCanyon_score", "GenoCanyon_rankscore", "LINSIGHT", "LINSIGHT_rankscore",
            ]
            fields.extend(f"field_{i}" for i in range(126))
            path.write_text(" ".join(fields) + "\n", encoding="utf-8")
            doc = MODULE.schema_document(path)
            self.assertEqual(doc["original_header_field_count"], 154)
            self.assertEqual(doc["body_field_count"], 131)
            self.assertEqual(len(doc["excluded_fields"]), 23)
            self.assertEqual(len(doc["corrected_fields"]), 131)

    def test_schema_rejects_unexpected_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.txt"
            path.write_text("#Chr\tStart\tEnd\tRef\tAlt\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                MODULE.schema_document(path)

    def test_query_fixture_left_joins_exact_variant_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            database = tmp / "dbnsfp.external.txt.bgz"
            index = Path(f"{database}.tbi")
            schema = tmp / "schema.json"
            query_vcf = tmp / "query.vcf"
            output = tmp / "external.tsv"
            summary = tmp / "summary.json"

            fields = ["#Chr", "Start", "End", "Ref", "Alt"] + [
                f"field_{i}" for i in range(126)
            ]
            schema.write_text(json.dumps({
                "module": "EXTERNAL_DBNSFP",
                "schema_version": "dbNSFP47c-body-131-v1",
                "corrected_fields": fields,
            }), encoding="utf-8")
            database.write_bytes(b"fixture\n")
            index.write_bytes(b"fixture-index\n")
            query_vcf.write_text(
                "##fileformat=VCFv4.2\n"
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
                "chr1\t101\t.\tA\tC\t.\tPASS\t.\n"
                "chr1\t102\t.\tAT\tA\t.\tPASS\t.\n",
                encoding="utf-8",
            )

            source_row = ["1", "101", "101", "A", "C"] + [
                "MATCHED_VALUE" if i == 0 else "." for i in range(126)
            ]
            tabix = tmp / "tabix_fixture.sh"
            tabix.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' '" + "\t".join(fields) + "'\n"
                "printf '%s\\n' '" + "\t".join(source_row) + "'\n",
                encoding="utf-8",
            )
            tabix.chmod(tabix.stat().st_mode | stat.S_IXUSR)

            completed = subprocess.run(
                [
                    "python3", str(ROOT / "scripts" / "external_dbnsfp.py"),
                    "annotate", "--database", str(database), "--index", str(index),
                    "--schema", str(schema), "--query-vcf", str(query_vcf),
                    "--output", str(output), "--summary", str(summary),
                    "--tabix", str(tabix),
                ],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
            self.assertIn('"matched": 1', completed.stdout)
            rows = output.read_text(encoding="utf-8").splitlines()
            self.assertIn("EXTERNAL_DBNSFP_field_0", rows[0])
            self.assertIn("MATCHED_VALUE", rows[1])
            self.assertIn("not_applicable_variant_type", rows[2])


if __name__ == "__main__":
    unittest.main()
