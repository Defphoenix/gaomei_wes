import csv
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/hereditary_cancer_candidates.py"


class HereditaryCancerCandidatesTest(unittest.TestCase):
    def test_pathogenic_and_vus_are_separated(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            germline = tmp / "germline.tsv"
            with germline.open("w", newline="", encoding="utf-8") as handle:
                fields = [
                    "variant_key", "gene", "rsid", "genotype", "depth",
                    "allele_fraction", "consequence", "hgvsc", "hgvsp",
                    "clinvar_significance", "clinvar_disease",
                    "clinvar_review_status", "max_population_af", "quality_status",
                ]
                writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
                writer.writeheader()
                writer.writerows([
                    {
                        "variant_key": "GRCh38:17:1:A:G", "gene": "BRCA1",
                        "rsid": "rsTest1", "genotype": "0/1", "depth": "80",
                        "allele_fraction": "0.49", "consequence": "stop_gained",
                        "hgvsc": "NM_TEST.1:c.1A>G", "hgvsp": "p.Lys1Ter",
                        "clinvar_significance": "Pathogenic",
                        "clinvar_disease": "Hereditary breast ovarian cancer",
                        "clinvar_review_status": "expert_panel",
                        "max_population_af": "0.00001", "quality_status": "通过",
                    },
                    {
                        "variant_key": "GRCh38:17:2:C:T", "gene": "BRCA1",
                        "rsid": "rsTest2", "genotype": "0/1", "depth": "70",
                        "allele_fraction": "0.5", "consequence": "missense_variant",
                        "hgvsc": "NM_TEST.1:c.2C>T", "hgvsp": "p.Ala2Val",
                        "clinvar_significance": "Uncertain_significance",
                        "clinvar_disease": "Hereditary breast ovarian cancer",
                        "clinvar_review_status": "criteria_provided",
                        "max_population_af": "0.00002", "quality_status": "通过",
                    },
                    {
                        "variant_key": "GRCh38:17:3:G:A", "gene": "BRCA1",
                        "rsid": "rsCommonBenign", "genotype": "1/1", "depth": "90",
                        "allele_fraction": "1", "consequence": "missense_variant",
                        "hgvsc": "NM_TEST.1:c.3G>A", "hgvsp": "p.Gly3Asp",
                        "clinvar_significance": "Benign&Uncertain_significance",
                        "clinvar_disease": "Hereditary breast ovarian cancer",
                        "clinvar_review_status": "multiple_submitters",
                        "max_population_af": "1", "quality_status": "通过",
                    },
                ])
            clingen = tmp / "clingen.csv"
            clingen.write_text(
                '"ClinGen Curation Activity Summary Report - FILE CREATED: 2026-08-18"\n'
                '"gene_symbol","hgnc_id","gene_url","disease_label","mondo_id","disease_url","mode_of_inheritance","dosage_haploinsufficiency_assertion","dosage_triplosensitivity_assertion","dosage_report","dosage_group","gene_disease_validity_assertion_classifications","gene_disease_validity_assertion_reports","gene_disease_validity_gceps","actionability_assertion_classifications","actionability_assertion_reports","actionability_groups"\n'
                '"BRCA1","HGNC:1100","gene-url","hereditary breast ovarian cancer","MONDO:0011450","disease-url","Autosomal dominant inheritance","3 - Sufficient Evidence","0 - No Evidence","dosage-url","Dosage","definitive evidence (2025)","validity-url","Hereditary Cancer","Definitive Actionability","action-url","Adult"\n',
                encoding="utf-8",
            )
            mim = tmp / "mim2gene.txt"
            mim.write_text("672\tgene\t672\tBRCA1\tENSG00000012048\n", encoding="utf-8")
            prefix = tmp / "S1"
            subprocess.run([
                "python3", str(SCRIPT), "--germline-all", str(germline),
                "--clingen-summary", str(clingen), "--mim2gene", str(mim),
                "--output-prefix", str(prefix), "--sample", "S1",
            ], check=True, capture_output=True, text=True)
            table = tmp / "S1.hereditary_cancer_candidates.tsv"
            with table.open(encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle, delimiter="\t"))
            self.assertEqual(len(rows), 2)
            by_rsid = {row["rsid"]: row for row in rows}
            self.assertEqual(by_rsid["rsTest1"]["candidate_status"], "authoritative_pathogenic_candidate")
            self.assertEqual(by_rsid["rsTest2"]["candidate_status"], "vus_review_only")
            self.assertEqual(by_rsid["rsTest1"]["omim_gene_mim_ids"], "672")
            self.assertEqual(by_rsid["rsTest1"]["absolute_cancer_risk"], "not_calculated")
            summary = json.loads((tmp / "S1.hereditary_cancer_summary.json").read_text())
            self.assertEqual(summary["candidate_rows"], 2)
            self.assertFalse(summary["omim_detailed_available"])
            self.assertEqual(summary["high_confidence_cancer_disease_count"], 1)
            with (tmp / "S1.hereditary_cancer_disease_catalog.tsv").open(encoding="utf-8") as handle:
                catalog = list(csv.DictReader(handle, delimiter="\t"))
            self.assertEqual(len(catalog), 1)
            with (tmp / "S1.hereditary_cancer_patient_matrix.tsv").open(encoding="utf-8") as handle:
                matrix = list(csv.DictReader(handle, delimiter="\t"))
            self.assertEqual(len(matrix), 1)
            self.assertEqual(matrix[0]["patient_evidence_level"], "P/LP_candidate")
            self.assertEqual(matrix[0]["patient_status"], "检出致病/可能致病的潜在遗传疾病匹配")


if __name__ == "__main__":
    unittest.main()
