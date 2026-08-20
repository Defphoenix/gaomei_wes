#!/usr/bin/env python3
"""Trusted Linux worker for the GaoMei WES Django portal."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import re
import selectors
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import requests


STEP_ORDER = ["1", "2", "3", "4", "5", "5b", "5c", "5d", "6", "7", "7b", "7c", "7f", "7g", "7h", "7e", "7d", "8", "9", "10", "11", "12", "13"]
SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]+$")
SAFE_CONFIG_VALUE = re.compile(r"^[A-Za-z0-9_.,:/+* -]*$")
DEFAULT_CONFIG_KEYS = {
    "BWA_THREADS", "SAMTOOLS_THREADS", "GATK_THREADS", "VEP_FORK", "MOSDEPTH_THREADS",
    "MANUAL_FILTER_MIN_TUMOR_AF", "MANUAL_FILTER_MIN_TLOD", "TMB_MIN_AF", "TMB_MIN_TLOD",
    "RUN_BQSR", "RUN_HLA_TYPING", "RUN_HLA_BINDING", "RUN_NEOANTIGEN",
    "RUN_CNV", "RUN_MSI", "RUN_SV",
    "RUN_VEP", "RUN_ANNOVAR", "RUN_DBSCSNV_ANNOTATION", "RUN_EXTERNAL_DBNSFP",
    "EXTERNAL_DBNSFP_DATABASE", "EXTERNAL_DBNSFP_INDEX", "EXTERNAL_DBNSFP_SCHEMA",
    "EXTERNAL_DBNSFP_TABIX",
    "RUN_ONCOKB", "ONCOKB_ONCOTREE_CODE", "ONCOKB_API_TOKEN_FILE", "HLA_ALLELES",
}


class Agent:
    def __init__(self, config_path: Path):
        self.config_path = config_path
        self.config = json.loads(config_path.read_text(encoding="utf-8"))
        self.base = self.config["server_url"].rstrip("/")
        token_file = Path(self.config["agent_token_file"])
        self.token = os.environ.get("WES_AGENT_TOKEN", "")
        if not self.token and token_file.exists():
            self.token = token_file.read_text(encoding="utf-8").strip()
        self.session = requests.Session()
        self.stop_requested = False
        self.pause_requested = False
        self.log_sequences = {}

    def headers(self):
        return {"X-Agent-Token": self.token}

    def request(self, method: str, path: str, **kwargs):
        response = self.session.request(method, f"{self.base}/{path.lstrip('/')}", timeout=120,
                                        headers={**self.headers(), **kwargs.pop("headers", {})}, **kwargs)
        response.raise_for_status()
        return response.json()

    def register(self, bootstrap_token: str):
        capabilities = {
            "pipeline": "gaomei_wes",
            "mode": "tumor-normal",
            "claim_unassigned": bool(self.config.get("claim_unassigned", True)),
            "accepted_workflows": self.config.get(
                "accepted_workflows", ["tumor_normal", "fastq_smoke"]
            ),
            "reference_profiles": sorted(self.config.get("reference_profiles", {})),
        }
        response = self.session.post(
            f"{self.base}/agent/register/", timeout=30,
            headers={"X-Bootstrap-Token": bootstrap_token},
            json={"name": self.config["node_name"], "platform": platform.platform(),
                  "capabilities": capabilities},
        )
        response.raise_for_status()
        token = response.json()["agent_token"]
        token_path = Path(self.config["agent_token_file"])
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(token + "\n", encoding="utf-8")
        token_path.chmod(0o600)
        print(f"Agent registered. Token saved to {token_path}")

    def heartbeat(self):
        disk = shutil.disk_usage(self.config["output_root"])
        self.request("POST", "agent/heartbeat/", json={
            "hostname": platform.node(), "platform": platform.platform(),
            "disk_free_gb": round(disk.free / 1024 ** 3, 1),
            "load_average": list(os.getloadavg()) if hasattr(os, "getloadavg") else [],
            "output_root": str(Path(self.config["output_root"]).expanduser().resolve()),
            "control_server": self.base,
            "execution_scope": self.config.get("execution_scope", "trusted_compute_node"),
        })

    def allowed_path(self, raw: str) -> Path:
        path = Path(raw).expanduser().resolve()
        roots = [Path(item).expanduser().resolve() for item in self.config["allowed_data_roots"]]
        if not any(path == root or root in path.parents for root in roots):
            raise ValueError(f"Data path is outside allowed roots: {path}")
        if not path.exists():
            raise ValueError(f"Data path does not exist: {path}")
        return path

    @staticmethod
    def safe_id(value: str) -> str:
        if not SAFE_ID.fullmatch(value):
            raise ValueError(f"Unsafe identifier: {value}")
        return value

    def status(
        self, job_id: str, status: str, step: str = "", percent: int = 0,
        message: str = "", **step_fields,
    ):
        return self.request("POST", f"agent/jobs/{job_id}/status/", json={
            "status": status, "progress_step": step, "progress_percent": percent, "message": message[-5000:],
            **step_fields,
        })

    def send_log_chunks(self, job_id: str, chunks: list[dict]):
        if not chunks:
            return {}
        return self.request("POST", f"agent/jobs/{job_id}/logs/", json={"chunks": chunks})

    def emit_log(
        self, job_id: str, step: str, text: str, stream: str = "stdout",
        log_path: Path | None = None,
    ):
        sequence = self.log_sequences.get(job_id, 0) + 1
        self.log_sequences[job_id] = sequence
        self.send_log_chunks(job_id, [{
            "sequence": sequence,
            "step_code": step,
            "stream": stream,
            "text": text,
        }])
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(f"[{stream}] [{step}] {text}\n")

    def append_overrides(self, config_path: Path, job: dict):
        parameters = job.get("parameters", {})
        threads = max(1, min(64, int(parameters.get("threads", 8))))
        min_af = max(0.0, min(1.0, float(parameters.get("min_tumor_af", 0.02))))
        min_tlod = max(0.0, float(parameters.get("min_tlod", 6.3)))
        values = {
            "BWA_THREADS": threads, "SAMTOOLS_THREADS": max(1, threads // 2),
            "GATK_THREADS": max(1, threads // 2), "VEP_FORK": max(1, min(8, threads // 2)),
            "MOSDEPTH_THREADS": max(1, threads // 2),
            "MANUAL_FILTER_MIN_TUMOR_AF": min_af, "MANUAL_FILTER_MIN_TLOD": min_tlod,
            "TMB_MIN_AF": min_af, "TMB_MIN_TLOD": min_tlod,
        }
        snapshot = job.get("config_snapshot", "")
        if snapshot:
            allowed = DEFAULT_CONFIG_KEYS | set(self.config.get("allowed_config_keys", []))
            snapshot_values = {}
            for raw in snapshot.splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    raise ValueError(f"Invalid config snapshot line: {line}")
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip("\"'")
                if key not in allowed or not SAFE_CONFIG_VALUE.fullmatch(value):
                    raise ValueError(f"Config override is not allowed: {key}")
                snapshot_values[key] = value
            values.update(snapshot_values)
        with config_path.open("a", encoding="utf-8") as handle:
            handle.write("\n# Overrides approved in the WES web portal\n")
            for key, value in values.items():
                handle.write(f'{key}="{value}"\n')

    def run_command(self, job_id: str, command: list[str], cwd: Path, log_path: Path):
        log_path.parent.mkdir(parents=True, exist_ok=True)
        process = subprocess.Popen(
            command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1, start_new_session=True,
        )
        selector = selectors.DefaultSelector()
        assert process.stdout is not None and process.stderr is not None
        selector.register(process.stdout, selectors.EVENT_READ, "stdout")
        selector.register(process.stderr, selectors.EVENT_READ, "stderr")
        last_update = 0.0
        message_lines = []
        chunks = []
        sequence = self.log_sequences.get(job_id, 0)
        current_step = ""
        current_role = "normal"
        pause_pending = False
        with log_path.open("a", encoding="utf-8") as log_handle:
            log_handle.write(f"\n[AGENT] command: {' '.join(command)}\n")
            while selector.get_map():
                for key, _ in selector.select(timeout=1):
                    line = key.fileobj.readline()
                    if not line:
                        selector.unregister(key.fileobj)
                        continue
                    stream = key.data
                    target = sys.stdout if stream == "stdout" else sys.stderr
                    target.write(line)
                    target.flush()
                    log_handle.write(f"[{stream}] {line}")
                    log_handle.flush()
                    message_lines.append(line.rstrip())
                    message_lines = message_lines[-20:]
                    sequence += 1
                    self.log_sequences[job_id] = sequence
                    chunks.append({
                        "sequence": sequence, "step_code": current_step,
                        "stream": stream, "text": line.rstrip("\n"),
                    })
                    if "[1/3]" in line:
                        current_role = "normal"
                    elif "[2/3]" in line:
                        current_role = "tumor"
                    elif "[3/3]" in line:
                        current_role = "somatic"
                    match = re.search(r"运行步骤\s+([0-9]+[a-z]?)", line)
                    step = match.group(1) if match else ""
                    if step and step != current_step:
                        if pause_pending and current_step:
                            os.killpg(process.pid, signal.SIGTERM)
                            self.stop_requested = True
                            self.pause_requested = True
                            self.status(
                                job_id, "paused", current_step,
                                int(STEP_ORDER.index(current_step) / len(STEP_ORDER) * 95)
                                if current_step in STEP_ORDER else 1,
                                f"已在步骤边界暂停；下次从 {current_role}:{step} 继续",
                                resume_from_step=f"{current_role}:{step}",
                            )
                            break
                        if current_step:
                            self.status(
                                job_id, "running", current_step,
                                int((STEP_ORDER.index(current_step) + 1) / len(STEP_ORDER) * 95)
                                if current_step in STEP_ORDER else 1,
                                "\n".join(message_lines),
                                step_status="succeeded", exit_code=0,
                                step_sequence=STEP_ORDER.index(current_step) + 1
                                if current_step in STEP_ORDER else 0,
                            )
                        current_step = step
                    now = time.time()
                    if len(chunks) >= 100 or now - last_update >= 10:
                        result = self.send_log_chunks(job_id, chunks)
                        chunks = []
                        pause_pending = pause_pending or result.get("pause_requested", False)
                        if result.get("cancel_requested"):
                            os.killpg(process.pid, signal.SIGTERM)
                            self.stop_requested = True
                        percent = (
                            int((STEP_ORDER.index(current_step) + 1) / len(STEP_ORDER) * 95)
                            if current_step in STEP_ORDER else 1
                        )
                        state = self.status(
                            job_id, "running", current_step, percent, "\n".join(message_lines),
                            step_status="running",
                            step_sequence=STEP_ORDER.index(current_step) + 1
                            if current_step in STEP_ORDER else 0,
                        )
                        pause_pending = pause_pending or state.get("pause_requested", False)
                        last_update = now
                if self.stop_requested and process.poll() is not None:
                    break
            if chunks:
                self.send_log_chunks(job_id, chunks)
        exit_code = process.wait()
        if current_step and not self.pause_requested:
            self.status(
                job_id, "running" if exit_code == 0 else "failed", current_step,
                int((STEP_ORDER.index(current_step) + 1) / len(STEP_ORDER) * 95)
                if current_step in STEP_ORDER else 1,
                "\n".join(message_lines),
                step_status="succeeded" if exit_code == 0 else "failed",
                exit_code=exit_code,
                error_summary="" if exit_code == 0 else "\n".join(message_lines[-10:]),
                step_sequence=STEP_ORDER.index(current_step) + 1
                if current_step in STEP_ORDER else 0,
            )
        return exit_code

    def create_and_run_pair(
        self, job: dict, tumor: dict, normal: dict, profile: dict
    ) -> tuple[Path, str, Path, dict[str, Path]]:
        tumor_id = self.safe_id(tumor["sample_id"])
        normal_id = self.safe_id(normal["sample_id"])
        pair_id = f"{tumor_id}_vs_{normal_id}"
        project_code = self.safe_id(job["project_code"])
        project_root = Path(self.config["output_root"]).resolve() / project_code
        revision_name = f"R{int(job['revision']):03d}"
        out_dir = project_root / "runs" / revision_name / pair_id
        out_dir.parent.mkdir(parents=True, exist_ok=True)
        run_state = {
            "schema_version": "1.0",
            "project_code": project_code,
            "revision": int(job["revision"]),
            "revision_name": revision_name,
            "job_id": job["id"],
            "pair_id": pair_id,
            "status": "creating",
        }
        (out_dir.parent / "state").mkdir(parents=True, exist_ok=True)
        (out_dir.parent / "state" / "run.json").write_text(
            json.dumps(run_state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        pipeline = Path(self.config["pipeline_dir"]).resolve()
        command = [
            "bash", str(pipeline / "scripts/create_wes_project.sh"), "--mode", "tumor-normal",
            "--tumor-fastq-source", str(self.allowed_path(tumor["local_path"])),
            "--normal-fastq-source", str(self.allowed_path(normal["local_path"])),
            "--out-dir", str(out_dir), "--tumor-id", tumor_id, "--normal-id", normal_id,
            "--project-name", project_code, "--copy-mode", "link",
            "--reference-dir", profile["reference_dir"], "--reference-genome", profile["reference_genome"],
            "--interval-bed", profile["interval_bed"], "--conda-base", profile["conda_base"],
            "--env-root", profile["env_root"], "--no-testdata",
        ]
        subprocess.run(command, cwd=pipeline, check=True)
        configs = {
            "normal": out_dir / "configs" / f"{normal_id}.align.config.sh",
            "germline": out_dir / "configs" / f"{normal_id}.germline.config.sh",
            "tumor": out_dir / "configs" / f"{tumor_id}.align.config.sh",
            "somatic": out_dir / "configs" / f"{pair_id}.somatic.config.sh",
        }
        for config_path in configs.values():
            self.append_overrides(config_path, job)
        log_path = out_dir / "logs" / f"{pair_id}.agent.full.log"
        run_args = ["bash", "run_pipeline.sh", "all"]
        checkpoint = str(job.get("resume_from_step", "")).strip()
        if checkpoint:
            if ":" not in checkpoint:
                raise ValueError(
                    "Resume checkpoint must use ROLE:STEP, for example somatic:7c"
                )
            role, step = checkpoint.split(":", 1)
            if role not in {"normal", "germline", "tumor", "somatic"} or step not in STEP_ORDER:
                raise ValueError(f"Invalid resume checkpoint: {checkpoint}")
            run_args = ["bash", "run_pipeline.sh", "from", role, step]
        exit_code = self.run_command(job["id"], run_args, out_dir, log_path)
        if exit_code:
            if self.stop_requested:
                raise RuntimeError(f"WES pair paused or canceled ({exit_code}): {pair_id}")
            raise RuntimeError(f"WES pair failed ({exit_code}): {pair_id}")
        run_state["status"] = "pipeline_succeeded"
        (out_dir.parent / "state" / "run.json").write_text(
            json.dumps(run_state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        bam_registry_root = str(self.config.get("bam_registry_root", "")).strip()
        if bam_registry_root:
            samtools = str(self.config.get(
                "samtools",
                Path(profile["env_root"]) / "big_wes_pipeline_env" / "bin" / "samtools",
            ))
            subprocess.run([
                "bash", str(pipeline / "scripts" / "publish_project_bams.sh"),
                "--project-dir", str(out_dir),
                "--project-code", project_code,
                "--pair-id", pair_id,
                "--tumor-id", tumor_id,
                "--normal-id", normal_id,
                "--publish-root", bam_registry_root,
                "--samtools", samtools,
            ], cwd=pipeline, check=True)
        delivery = out_dir / "results" / pair_id / "web_delivery"
        delivery_tools = Path(
            self.config.get("delivery_tools_dir", pipeline / "scripts")
        ).resolve()
        report_python = Path(self.config.get(
            "report_python",
            Path(profile["env_root"]) / "big_wes_pipeline_env" / "bin" / "python",
        ))
        subprocess.run([
            "bash", str(delivery_tools / "prepare_web_delivery.sh"),
            "--project-dir", str(out_dir), "--pair-id", pair_id,
            "--tumor-id", tumor_id, "--normal-id", normal_id,
            "--flank", "500", "--threads", str(max(1, int(job.get("parameters", {}).get("threads", 8)) // 2)),
            "--python", str(report_python),
            "--samtools", str(self.config.get(
                "samtools",
                Path(profile["env_root"]) / "big_wes_pipeline_env" / "bin" / "samtools",
            )),
        ], cwd=pipeline, check=True)
        current_link = project_root / "current"
        temporary_link = project_root / ".current.tmp"
        if temporary_link.exists() or temporary_link.is_symlink():
            temporary_link.unlink()
        temporary_link.symlink_to(Path("runs") / revision_name)
        temporary_link.replace(current_link)
        return delivery, pair_id, log_path, configs

    def upload_file(self, job_id: str, path: Path, kind: str, sample_id: str = "", pair_id: str = ""):
        with path.open("rb") as handle:
            self.request("POST", f"agent/jobs/{job_id}/artifacts/", data={"kind": kind, "sample_id": sample_id, "pair_id": pair_id},
                         files={"file": (path.name, handle, "application/octet-stream")})

    def publish_cloud_report(self, job: dict, report_path: Path, pdf_path: Path | None, pair_id: str):
        server = str(self.config.get("cloud_bridge_server", "")).strip()
        token_file = Path(str(self.config.get("cloud_bridge_token_file", "")))
        patient_username = str(job.get("patient", {}).get("cloud_username", "")).strip()
        patient_no = str(job.get("patient", {}).get("patient_no", "")).strip()
        if not server or not token_file.is_file() or not (patient_no or patient_username):
            return {"published": False, "reason": "cloud bridge or patient number mapping not configured"}
        bridge = Path(self.config["pipeline_dir"]) / "scripts" / "cloud_bridge.py"
        upload_id = (
            f"{self.safe_id(job['project_code'])}-R{int(job['revision']):03d}-{pair_id}"
        )[:120]
        common = [
            "--server", server, "--token-file", str(token_file),
            "--node-id", str(self.config.get("cloud_bridge_node_id", "node9-wes-executor")),
        ]
        upload_command = [
            str(self.config.get("report_python", sys.executable)), str(bridge),
            "upload-report", *common,
            "--report-json", str(report_path),
            "--upload-id", upload_id,
        ]
        if patient_no:
            upload_command.extend(["--patient-no", patient_no])
        if patient_username:
            upload_command.extend(["--patient-username", patient_username])
        subprocess.run(upload_command, check=True)
        if pdf_path and pdf_path.exists():
            subprocess.run([
                str(self.config.get("report_python", sys.executable)), str(bridge),
                "upload-pdf", *common,
                "--pdf", str(pdf_path), "--upload-id", upload_id,
                "--timeout", "300",
            ], check=True)
        return {"published": True, "upload_id": upload_id, "patient_no": patient_no, "patient_username": patient_username}

    def register_file_metadata(
        self, job_id: str, path: Path, kind: str,
        sample_id: str = "", pair_id: str = "", include_sha256: bool = False,
    ):
        self.request("POST", f"agent/jobs/{job_id}/artifact-metadata/", json={
            "kind": kind,
            "sample_id": sample_id,
            "pair_id": pair_id,
            "source_path": str(path),
            "size": path.stat().st_size,
            "sha256": (
                hashlib.sha256(path.read_bytes()).hexdigest()
                if include_sha256 else ""
            ),
        })

    def process_fastq_smoke(self, job: dict):
        job_id = job["id"]
        project_code = self.safe_id(job["project_code"])
        parameters = job.get("parameters", {})
        read_pairs = max(10, min(10000, int(parameters.get("read_pairs", 100))))
        read_length = max(30, min(300, int(parameters.get("read_length", 100))))
        seed = int(parameters.get("seed", 42))
        delay = max(0.0, min(2.0, int(parameters.get("delay_ms", 350)) / 1000))
        output_dir = (
            Path(self.config["output_root"]).expanduser().resolve()
            / project_code / "runs" / f"R{int(job['revision']):03d}" / "fastq_smoke"
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        r1_path = output_dir / f"{project_code}_R1.fastq.gz"
        r2_path = output_dir / f"{project_code}_R2.fastq.gz"
        json_path = output_dir / f"{project_code}_fastq_stats.json"
        tsv_path = output_dir / f"{project_code}_fastq_stats.tsv"
        log_path = output_dir / f"{project_code}_fastq_smoke.log"
        sample_id = job.get("samples", [{}])[0].get("sample_id", project_code)

        def update(step, sequence, percent, message, status="running", exit_code=None):
            fields = {
                "step_status": status,
                "step_sequence": sequence,
                "step_name": {
                    "fq_generate": "生成模拟双端FASTQ",
                    "fq_validate": "校验FASTQ结构与配对",
                    "fq_report": "生成统计文件",
                    "delivery": "保存到门户文件区",
                }.get(step, step),
            }
            if exit_code is not None:
                fields["exit_code"] = exit_code
            self.status(job_id, "running", step, percent, message, **fields)

        update("fq_generate", 1, 5, "初始化模拟 FASTQ 生成器")
        self.emit_log(
            job_id, "fq_generate",
            f"参数: read_pairs={read_pairs}, read_length={read_length}, seed={seed}",
            log_path=log_path,
        )
        time.sleep(delay)
        rng = random.Random(seed)
        bases = "ACGT"
        gc_bases = 0
        with gzip.open(r1_path, "wt", encoding="ascii", newline="\n") as r1, \
                gzip.open(r2_path, "wt", encoding="ascii", newline="\n") as r2:
            for index in range(1, read_pairs + 1):
                read_id = f"{project_code}:{index:06d}"
                seq1 = "".join(rng.choice(bases) for _ in range(read_length))
                seq2 = "".join(rng.choice(bases) for _ in range(read_length))
                gc_bases += seq1.count("G") + seq1.count("C")
                gc_bases += seq2.count("G") + seq2.count("C")
                quality = "I" * read_length
                r1.write(f"@{read_id}/1\n{seq1}\n+\n{quality}\n")
                r2.write(f"@{read_id}/2\n{seq2}\n+\n{quality}\n")
        self.emit_log(
            job_id, "fq_generate",
            f"已写入 {read_pairs} 对 reads: {r1_path.name}, {r2_path.name}",
            log_path=log_path,
        )
        update("fq_generate", 1, 40, "模拟 FASTQ 生成完成", "succeeded", 0)
        time.sleep(delay)

        update("fq_validate", 2, 50, "正在校验四行结构、长度和双端 read ID")
        record_counts = []
        paired_ids_match = True
        ids_by_mate = []
        for path, mate in ((r1_path, "1"), (r2_path, "2")):
            ids = []
            with gzip.open(path, "rt", encoding="ascii") as handle:
                line_count = 0
                while True:
                    header = handle.readline().rstrip("\n")
                    if not header:
                        break
                    sequence = handle.readline().rstrip("\n")
                    plus = handle.readline().rstrip("\n")
                    quality = handle.readline().rstrip("\n")
                    line_count += 4
                    if (
                        not header.startswith("@") or plus != "+"
                        or len(sequence) != read_length
                        or len(quality) != read_length
                    ):
                        raise ValueError(f"{path.name} 的 FASTQ 记录结构无效")
                    ids.append(header[1:].removesuffix(f"/{mate}"))
            if line_count != read_pairs * 4:
                raise ValueError(f"{path.name} 记录数不符合预期")
            record_counts.append(line_count // 4)
            ids_by_mate.append(ids)
            self.emit_log(
                job_id, "fq_validate",
                f"{path.name}: {line_count // 4} reads，结构校验通过",
                log_path=log_path,
            )
        paired_ids_match = ids_by_mate[0] == ids_by_mate[1]
        if not paired_ids_match:
            raise ValueError("R1/R2 read ID 不匹配")
        self.emit_log(
            job_id, "fq_validate", "R1/R2 read ID 一一匹配",
            log_path=log_path,
        )
        update("fq_validate", 2, 75, "FASTQ 结构与配对校验通过", "succeeded", 0)
        time.sleep(delay)

        update("fq_report", 3, 80, "正在汇总 FASTQ 统计指标")
        total_reads = sum(record_counts)
        total_bases = total_reads * read_length
        stats = {
            "project_code": project_code,
            "workflow_type": "fastq_smoke",
            "read_pairs": read_pairs,
            "reads_total": total_reads,
            "read_length": read_length,
            "bases_total": total_bases,
            "gc_percent": round(gc_bases / total_bases * 100, 3),
            "mean_phred": 40.0,
            "paired_ids_match": paired_ids_match,
            "r1_compressed_bytes": r1_path.stat().st_size,
            "r2_compressed_bytes": r2_path.stat().st_size,
            "r1_sha256": hashlib.sha256(r1_path.read_bytes()).hexdigest(),
            "r2_sha256": hashlib.sha256(r2_path.read_bytes()).hexdigest(),
            "seed": seed,
        }
        json_path.write_text(
            json.dumps(stats, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        with tsv_path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write("metric\tvalue\n")
            for key, value in stats.items():
                handle.write(f"{key}\t{value}\n")
        self.emit_log(
            job_id, "fq_report",
            f"统计完成: {total_reads} reads, {total_bases} bases, GC={stats['gc_percent']}%",
            log_path=log_path,
        )
        update("fq_report", 3, 92, "统计 JSON/TSV 生成完成", "succeeded", 0)
        time.sleep(delay)

        self.status(
            job_id, "uploading", "delivery", 95, "正在保存测试文件到门户文件区",
            step_status="running", step_sequence=4, step_name="保存到门户文件区",
        )
        self.emit_log(job_id, "delivery", "开始保存 5 个交付文件", log_path=log_path)
        for path, kind in ((r1_path, "fastq_r1"), (r2_path, "fastq_r2")):
            self.register_file_metadata(
                job_id, path, kind, sample_id=sample_id, include_sha256=True
            )
            self.emit_log(
                job_id, "delivery",
                f"已登记（仅元数据）: {path.name}",
                log_path=log_path,
            )
        uploads = (
            (json_path, "fastq_stats_json"),
            (tsv_path, "fastq_stats_tsv"),
            (log_path, "log"),
        )
        for path, kind in uploads:
            self.upload_file(job_id, path, kind, sample_id=sample_id)
            self.emit_log(job_id, "delivery", f"已保存: {path.name}", log_path=log_path)
        self.status(
            job_id, "uploading", "delivery", 99, "交付文件保存完成",
            step_status="succeeded", step_sequence=4, step_name="保存到门户文件区",
            exit_code=0,
        )
        self.request("POST", f"agent/jobs/{job_id}/result/", json={
            "variants": [],
            "message": (
                f"FASTQ 连通测试完成：{read_pairs} 对 reads，"
                f"读长 {read_length} bp，GC {stats['gc_percent']}%"
            ),
            "result_summary": {
                "workflow_type": "fastq_smoke",
                "data_source": "由执行节点本地生成，不经过浏览器上传",
                "node_name": self.config["node_name"],
                "hostname": platform.node(),
                "output_directory": str(output_dir),
                "portal_destination": self.base,
                "cloud_sync": False,
                "read_pairs": read_pairs,
                "read_length": read_length,
                "gc_percent": stats["gc_percent"],
            },
        })

    def process_job(self, job: dict):
        if job.get("parameters", {}).get("workflow_type") == "fastq_smoke":
            self.process_fastq_smoke(job)
            return
        normal = next((item for item in job["samples"] if item["role"] == "normal"), None)
        tumors = [item for item in job["samples"] if item["role"] == "tumor"]
        if normal is None or not tumors:
            raise ValueError("Paired analysis requires one normal and at least one tumor sample")
        profile_name = job.get("parameters", {}).get("reference_profile", "grch38_wes")
        profile = self.config["reference_profiles"].get(profile_name)
        if profile is None:
            raise ValueError(f"Unknown reference profile: {profile_name}")
        all_variants = []
        self.status(job["id"], "running", "prepare", 1, "正在验证输入并创建项目")
        for index, tumor in enumerate(tumors, 1):
            delivery, pair_id, log_path, configs = self.create_and_run_pair(
                job, tumor, normal, profile
            )
            project_dir = configs["somatic"].parent.parent
            for sample, role in ((normal, "normal"), (tumor, "tumor")):
                sample_id = sample["sample_id"]
                sample_dir = project_dir / "data" / sample_id
                for mate, kind in (("R1", "fastq_r1"), ("R2", "fastq_r2")):
                    fastq = sample_dir / f"{sample_id}_{mate}.fastq.gz"
                    self.register_file_metadata(
                        job["id"], fastq, kind,
                        sample_id=sample_id, pair_id=pair_id,
                    )
            report_path = delivery / f"{pair_id}.report.json"
            payload = json.loads(report_path.read_text(encoding="utf-8"))
            all_variants.extend(payload.get("variants", []))
            self.status(job["id"], "uploading", "delivery", 96, f"上传 {pair_id} 交付文件")
            self.upload_file(job["id"], report_path, "report_json", pair_id=pair_id)
            self.upload_file(job["id"], delivery / f"{pair_id}.report_variants.tsv", "variants_tsv", pair_id=pair_id)
            manifest = delivery / "manifest.json"
            if manifest.exists():
                self.upload_file(job["id"], manifest, "delivery_manifest", pair_id=pair_id)
            self.upload_file(job["id"], log_path, "log", pair_id=pair_id)
            tumor_id = tumor["sample_id"]
            normal_id = normal["sample_id"]
            self.upload_file(
                job["id"], configs["normal"], "config_snapshot",
                sample_id=normal_id, pair_id=pair_id,
            )
            self.upload_file(
                job["id"], configs["tumor"], "config_snapshot",
                sample_id=tumor_id, pair_id=pair_id,
            )
            self.upload_file(
                job["id"], configs["germline"], "config_snapshot",
                sample_id=normal_id, pair_id=f"{pair_id}:germline",
            )
            self.upload_file(
                job["id"], configs["somatic"], "config_snapshot",
                pair_id=pair_id,
            )
            germline_dir = project_dir / "results" / normal_id / "germline"
            optional_outputs = (
                (
                    germline_dir / "germline_interpretation" / f"{normal_id}.germline_report.md",
                    "germline_report",
                ),
                (
                    germline_dir / "germline_interpretation" / f"{normal_id}.monogenic_candidates.tsv",
                    "germline_candidates",
                ),
                (
                    germline_dir / "educational_traits" / f"{normal_id}.educational_report.md",
                    "educational_report",
                ),
                (
                    germline_dir / "educational_traits" / f"{normal_id}.educational_pgs_scores.tsv",
                    "educational_scores",
                ),
            )
            for output_path, output_kind in optional_outputs:
                if output_path.exists():
                    self.upload_file(
                        job["id"], output_path, output_kind,
                        sample_id=normal_id, pair_id=pair_id,
                    )
            for sample_id, bam_kind, bai_kind in ((tumor_id, "tumor_bam", "tumor_bai"), (normal_id, "normal_bam", "normal_bai")):
                bam = delivery / "igv" / f"{sample_id}.report_loci.bam"
                if bam.exists():
                    self.upload_file(job["id"], bam, bam_kind, sample_id, pair_id)
                    self.upload_file(job["id"], Path(str(bam) + ".bai"), bai_kind, sample_id, pair_id)
            pdf_candidates = list(delivery.glob("*.report.pdf"))
            if pdf_candidates:
                self.upload_file(job["id"], pdf_candidates[0], "report_pdf", pair_id=pair_id)
            try:
                cloud_result = self.publish_cloud_report(
                    job, report_path, pdf_candidates[0] if pdf_candidates else None, pair_id
                )
                self.emit_log(
                    job["id"], "delivery",
                    f"云端报告同步: {json.dumps(cloud_result, ensure_ascii=False)}",
                    log_path=log_path,
                )
            except Exception as exc:
                self.emit_log(
                    job["id"], "delivery", f"云端报告同步失败（本地结果保留）: {exc}",
                    stream="stderr", log_path=log_path,
                )
        self.request("POST", f"agent/jobs/{job['id']}/result/", json={"variants": all_variants})

    def once(self):
        if not self.token:
            raise RuntimeError("Agent is not registered; run --register first")
        self.heartbeat()
        job = self.request("POST", "agent/claim/").get("job")
        if not job:
            return False
        self.stop_requested = False
        self.pause_requested = False
        self.log_sequences[job["id"]] = 0
        try:
            self.process_job(job)
        except Exception as exc:
            status = "paused" if self.pause_requested else "canceled" if self.stop_requested else "failed"
            self.status(job["id"], status, "", 0, str(exc))
            raise
        return True

    def loop(self):
        while True:
            try:
                worked = self.once()
            except Exception as exc:
                print(f"[ERROR] {exc}", file=sys.stderr)
                worked = False
            if not worked:
                time.sleep(max(5, int(self.config.get("poll_interval_seconds", 15))))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--bootstrap-token", default=os.environ.get("WES_AGENT_BOOTSTRAP_TOKEN", ""))
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    agent = Agent(args.config)
    if args.register:
        if not args.bootstrap_token:
            parser.error("--bootstrap-token or WES_AGENT_BOOTSTRAP_TOKEN is required")
        agent.register(args.bootstrap_token)
    elif args.once:
        agent.once()
    else:
        agent.loop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
