#!/usr/bin/env python3

import csv
import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "clinpgx_interpret.py"


def write_tsv(path: Path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def write_zip(path: Path, member: str, fields, rows):
    text = "\t".join(fields) + "\n"
    for row in rows:
        text += "\t".join(row.get(field, "") for field in fields) + "\n"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(member, text)
        archive.writestr("CREATED_TEST.txt", "Created for unit test.")


class ClinPgxInterpretTest(unittest.TestCase):
    def test_patient_effect_and_label(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            candidates = tmp / "sample.pharmacogenomics.tsv"
            write_tsv(candidates, [
                "variant_key", "gene", "rsid", "genotype", "clinical_variant_type",
                "chemicals", "phenotypes", "evidence_level",
            ], [{
                "variant_key": "GRCh38:chr1:100:A:G", "gene": "GENE1", "rsid": "rs123",
                "genotype": "0/1", "clinical_variant_type": "Efficacy|Toxicity",
                "chemicals": "drugA", "phenotypes": "response", "evidence_level": "1A",
            }])
            clinical = tmp / "clinicalVariants.zip"
            write_zip(clinical, "clinicalVariants.tsv", [
                "variant", "gene", "type", "level of evidence", "chemicals", "phenotypes",
            ], [{"variant": "rs123", "gene": "GENE1", "type": "Efficacy,Toxicity",
                 "level of evidence": "1A", "chemicals": "drugA", "phenotypes": "response"}])
            annotations = tmp / "variantAnnotations.zip"
            common = [
                "Variant Annotation ID", "Variant/Haplotypes", "Gene", "Drug(s)", "PMID",
                "Phenotype Category", "Sentence", "Alleles", "Is/Is Not associated",
                "Direction of effect", "Comparison Allele(s) or Genotype(s)",
            ]
            with zipfile.ZipFile(annotations, "w") as archive:
                rows = [
                    {"Variant Annotation ID": "1", "Variant/Haplotypes": "rs123", "Gene": "GENE1",
                     "Drug(s)": "drugA", "PMID": "1", "Phenotype Category": "Efficacy",
                     "Sentence": "Allele G has increased response.", "Alleles": "G",
                     "Is/Is Not associated": "Associated with", "Direction of effect": "increased",
                     "Comparison Allele(s) or Genotype(s)": "A"},
                    {"Variant Annotation ID": "2", "Variant/Haplotypes": "rs123", "Gene": "GENE1",
                     "Drug(s)": "drugA", "PMID": "2", "Phenotype Category": "Toxicity",
                     "Sentence": "Allele G is not associated with increased toxicity.", "Alleles": "G",
                     "Is/Is Not associated": "Not associated with", "Direction of effect": "increased",
                     "Comparison Allele(s) or Genotype(s)": "A"},
                ]
                text = "\t".join(common) + "\n" + "".join(
                    "\t".join(row.get(field, "") for field in common) + "\n" for row in rows
                )
                archive.writestr("var_pheno_ann.tsv", text)
                archive.writestr("var_drug_ann.tsv", "\t".join(common) + "\n")
                archive.writestr("var_fa_ann.tsv", "\t".join(common) + "\n")
                archive.writestr("CREATED_TEST.txt", "Created for unit test.")
            labels = tmp / "drugLabels.zip"
            write_zip(labels, "drugLabels.tsv", [
                "Source", "Testing Level", "Has Prescribing Info", "Has Dosing Info",
                "Has Alternate Drug", "Chemicals", "Genes",
            ], [{"Source": "FDA", "Testing Level": "Actionable PGx", "Has Prescribing Info": "yes",
                 "Has Dosing Info": "yes", "Has Alternate Drug": "", "Chemicals": "drugA",
                 "Genes": "GENE1"}])

            prefix = tmp / "SAMPLE"
            subprocess.run([
                "python3", str(SCRIPT), "--pharmacogenomics", str(candidates),
                "--clinical-variants", str(clinical), "--variant-annotations", str(annotations),
                "--drug-labels", str(labels), "--output-prefix", str(prefix), "--sample", "SAMPLE",
            ], check=True, capture_output=True, text=True)
            with (tmp / "SAMPLE.clinpgx_patient_summary.tsv").open(encoding="utf-8") as handle:
                row = next(csv.DictReader(handle, delimiter="\t"))
            self.assertIn("增加", row["efficacy_effect"])
            self.assertIn("未发现关联", row["toxicity_effect"])
            self.assertEqual(row["has_dosing_info"], "yes")
            self.assertEqual(row["patient_genotype_matched_count"], "2")
            payload = json.loads((tmp / "SAMPLE.clinpgx_summary.json").read_text())
            self.assertEqual(payload["input_candidate_count"], 1)


if __name__ == "__main__":
    unittest.main()
