import gzip
import json
import tempfile
import unittest
from pathlib import Path

from wes_agent import Agent


class FakeSmokeAgent(Agent):
    def __init__(self, output_root):
        self.config = {
            "output_root": str(output_root),
            "node_name": "fake-smoke-node",
        }
        self.base = "http://127.0.0.1:28081/api"
        self.log_sequences = {}
        self.status_updates = []
        self.log_chunks = []
        self.uploads = []
        self.metadata_files = []
        self.result = None

    def status(self, job_id, status, step="", percent=0, message="", **step_fields):
        self.status_updates.append({
            "job_id": job_id, "status": status, "step": step,
            "percent": percent, "message": message, **step_fields,
        })
        return {}

    def send_log_chunks(self, job_id, chunks):
        self.log_chunks.extend(chunks)
        return {}

    def upload_file(self, job_id, path, kind, sample_id="", pair_id=""):
        self.uploads.append((kind, path, sample_id))

    def register_file_metadata(
        self, job_id, path, kind, sample_id="", pair_id="",
        include_sha256=False,
    ):
        self.metadata_files.append((kind, path, sample_id))

    def request(self, method, path, **kwargs):
        if path.endswith("/result/"):
            self.result = kwargs["json"]
        return {}


class FastqSmokeTests(unittest.TestCase):
    def test_generates_valid_paired_fastq_and_statistics(self):
        with tempfile.TemporaryDirectory() as temp:
            agent = FakeSmokeAgent(Path(temp))
            job = {
                "id": "job-1",
                "project_code": "FASTQ-SMOKE-TEST",
                "revision": 1,
                "parameters": {
                    "workflow_type": "fastq_smoke",
                    "read_pairs": 25,
                    "read_length": 75,
                    "seed": 11,
                    "delay_ms": 0,
                },
                "samples": [{"sample_id": "SMOKE-DEMO"}],
            }
            agent.process_job(job)
            output = Path(temp) / "FASTQ-SMOKE-TEST" / "r1" / "fastq_smoke"
            r1 = output / "FASTQ-SMOKE-TEST_R1.fastq.gz"
            r2 = output / "FASTQ-SMOKE-TEST_R2.fastq.gz"
            with gzip.open(r1, "rt") as handle:
                r1_lines = handle.read().splitlines()
            with gzip.open(r2, "rt") as handle:
                r2_lines = handle.read().splitlines()
            self.assertEqual(len(r1_lines), 100)
            self.assertEqual(len(r2_lines), 100)
            self.assertEqual(r1_lines[0].removesuffix("/1"), r2_lines[0].removesuffix("/2"))
            stats = json.loads(
                (output / "FASTQ-SMOKE-TEST_fastq_stats.json").read_text()
            )
            self.assertEqual(stats["read_pairs"], 25)
            self.assertEqual(stats["reads_total"], 50)
            self.assertTrue(stats["paired_ids_match"])
            self.assertEqual(
                {item[0] for item in agent.uploads},
                {"fastq_stats_json", "fastq_stats_tsv", "log"},
            )
            self.assertEqual(
                {item[0] for item in agent.metadata_files},
                {"fastq_r1", "fastq_r2"},
            )
            self.assertEqual(agent.result["variants"], [])


if __name__ == "__main__":
    unittest.main()
