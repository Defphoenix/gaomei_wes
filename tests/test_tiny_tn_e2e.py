import csv
import gzip
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
VERIFY_SCRIPT = PROJECT_DIR / "scripts" / "verify_tiny_tn_e2e.py"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


GENERATOR = load_module(
    "generate_demo_tn_fastqs",
    PROJECT_DIR / "scripts" / "generate_demo_tn_fastqs.py",
)


class TinyTumorNormalVerificationTest(unittest.TestCase):
    def test_simulator_emits_both_template_orientations(self):
        fragment = "ACGT" * 100
        forward = GENERATOR.paired_reads(fragment, 50, False)
        reverse = GENERATOR.paired_reads(fragment, 50, True)
        self.assertEqual(forward[0], fragment[:50])
        self.assertEqual(forward[1], GENERATOR.reverse_complement(fragment[-50:]))
        self.assertEqual(reverse, (forward[1], forward[0]))

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.truth = self.root / "truth.tsv"
        with self.truth.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=[
                    "pair_id", "tumor_sample", "gene", "chrom",
                    "pos", "ref", "alt", "expected_af",
                ],
                delimiter="\t",
            )
            writer.writeheader()
            writer.writerow(
                {
                    "pair_id": "pair01",
                    "tumor_sample": "tumor",
                    "gene": "TP53",
                    "chrom": "chr17",
                    "pos": "100",
                    "ref": "A",
                    "alt": "T",
                    "expected_af": "0.35",
                }
            )
        self.result_dir = self.root / "results"
        (self.result_dir / "variants").mkdir(parents=True)
        (self.result_dir / "annotation").mkdir(parents=True)

    def tearDown(self):
        self.tempdir.cleanup()

    def write_vcf(self, relative_path: str):
        path = self.result_dir / relative_path
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            handle.write("##fileformat=VCFv4.2\n")
            handle.write(
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\ttumor\n"
            )
            handle.write(
                "chr17\t100\t.\tA\tT\t100\tPASS\tTLOD=20\t"
                "GT:AD:AF:DP\t0/1:60,40:0.4:100\n"
            )

    def run_verifier(self, required_stages: str):
        output_dir = self.root / "validation"
        result = subprocess.run(
            [
                sys.executable,
                str(VERIFY_SCRIPT),
                "--truth", str(self.truth),
                "--result-dir", str(self.result_dir),
                "--sample", "tumor",
                "--output-dir", str(output_dir),
                "--required-stages", required_stages,
            ],
            text=True,
            capture_output=True,
        )
        payload = json.loads((output_dir / "tiny_tn_validation.json").read_text())
        return result, payload

    def test_passes_when_truth_is_present_in_required_stages(self):
        for relative_path in (
            "variants/tumor.mutect2.raw.vcf.gz",
            "variants/tumor.mutect2.pass.vcf.gz",
            "annotation/tumor.vep.vcf.gz",
        ):
            self.write_vcf(relative_path)
        result, payload = self.run_verifier("raw,pass,vep")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(payload["status"], "PASS")
        self.assertEqual(payload["stage_summary"]["pass"]["truth_matched"], 1)

    def test_fails_when_truth_is_missing_from_required_stage(self):
        self.write_vcf("variants/tumor.mutect2.raw.vcf.gz")
        result, payload = self.run_verifier("raw,pass")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(payload["status"], "FAIL")
        self.assertIn("missing from pass", payload["failures"][0])


if __name__ == "__main__":
    unittest.main()
