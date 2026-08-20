import csv
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/summarize_clinpgx_drugs.py"


class SummarizeClinpgxDrugsTest(unittest.TestCase):
    def test_chinese_drug_grouping(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            source = tmp / "patient.tsv"
            fields = [
                "sample", "gene", "variant_key", "rsid", "drug", "evidence_level",
                "efficacy_effect", "toxicity_effect", "evidence_conflict",
                "patient_genotype_matched_count",
            ]
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
                writer.writeheader()
                writer.writerow({
                    "sample": "S1", "gene": "DPYD", "variant_key": "GRCh38:1:1:A:G",
                    "rsid": "rs1", "drug": "fluorouracil", "evidence_level": "1A",
                    "efficacy_effect": "降低(2条)", "toxicity_effect": "增加(1条)",
                    "evidence_conflict": "no", "patient_genotype_matched_count": "3",
                })
                writer.writerows([
                    {
                        "sample": "S1", "gene": "DPYD", "variant_key": "GRCh38:1:2:C:T",
                        "rsid": "rs2", "drug": "capecitabine", "evidence_level": "1A",
                        "efficacy_effect": "增加(1条)", "toxicity_effect": "无匹配证据",
                        "evidence_conflict": "no", "patient_genotype_matched_count": "1",
                    },
                    {
                        "sample": "S1", "gene": "DPYD", "variant_key": "GRCh38:1:3:G:A",
                        "rsid": "rs3", "drug": "capecitabine", "evidence_level": "1A",
                        "efficacy_effect": "降低(1条)", "toxicity_effect": "无匹配证据",
                        "evidence_conflict": "no", "patient_genotype_matched_count": "1",
                    },
                ])
            prefix = tmp / "S1"
            subprocess.run([
                "python3", str(SCRIPT), "--patient-summary", str(source),
                "--output-prefix", str(prefix), "--sample", "S1",
            ], check=True, capture_output=True, text=True)
            with (tmp / "S1.clinpgx_oncology_drug_summary_zh.tsv").open(encoding="utf-8") as handle:
                rows = {row["drug_name_zh"]: row for row in csv.DictReader(handle, delimiter="\t")}
            self.assertEqual(rows["氟尿嘧啶"]["recommendation_group_zh"], "谨慎使用")
            self.assertEqual(rows["氟尿嘧啶"]["efficacy_direction_zh"], "降低")
            self.assertEqual(rows["氟尿嘧啶"]["toxicity_direction_zh"], "增加")
            self.assertEqual(rows["卡培他滨"]["recommendation_group_zh"], "按常规方案评估")
            self.assertEqual(rows["卡培他滨"]["efficacy_direction_zh"], "无明确结论")


if __name__ == "__main__":
    unittest.main()
