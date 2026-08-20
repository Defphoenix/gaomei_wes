#!/usr/bin/env python3
"""Create and approve the managed tumor-normal demonstration through portal APIs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import requests


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portal", default="http://127.0.0.1:29080/api")
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--project-code", default="GM-DEV-WES-0001")
    parser.add_argument("--fixture-root", required=True, type=Path)
    parser.add_argument("--cloud-patient-username", default="")
    parser.add_argument("--target-node", default="node9-wes-executor")
    parser.add_argument("--reuse-existing", action="store_true",
                        help="Create a new revision when the project code already exists")
    parser.add_argument(
        "--dbnsfp-fixture-root", type=Path,
        default=Path("/PUBLIC/gomics/guofenghua/project/gaomei_wes_project_test/test_resources/dbnsfp_rs671"),
    )
    args = parser.parse_args()

    fixture = args.fixture_root.resolve()
    normal = fixture / "fastq" / "demo_pair01_normal"
    tumor = fixture / "fastq" / "demo_pair01_tumor"
    bed = fixture / "demo_targets.tp53_brca1_her2.bed"
    for required in (normal, tumor, bed):
        if not required.exists():
            parser.error(f"fixture resource not found: {required}")

    dbnsfp_prefix = args.dbnsfp_fixture_root / "dbnsfp47c.rs671"
    dbnsfp_database = Path(f"{dbnsfp_prefix}.tsv.gz")
    dbnsfp_index = Path(f"{dbnsfp_database}.tbi")
    dbnsfp_schema = Path(f"{dbnsfp_prefix}.schema.json")
    for required in (dbnsfp_database, dbnsfp_index, dbnsfp_schema):
        if not required.exists():
            parser.error(f"targeted dbNSFP validation resource not found: {required}")

    session = requests.Session()
    health = session.get(f"{args.portal}/health/", timeout=30)
    health.raise_for_status()
    csrf = session.cookies.get("csrftoken", "")
    headers = {"X-CSRFToken": csrf, "Content-Type": "application/json"}
    login = session.post(
        f"{args.portal}/auth/login/",
        data=json.dumps({"username": args.username, "password": args.password}),
        headers=headers, timeout=30,
    )
    login.raise_for_status()
    csrf = session.cookies.get("csrftoken", csrf)
    headers["X-CSRFToken"] = csrf

    project_payload = {
        "code": args.project_code,
        "name": "高美WES完整流程受管演示",
        "patient_name": "模拟受检者",
        "patient_no": "GM-DEMO-PATIENT-001",
        "cloud_patient_username": args.cloud_patient_username,
        "origin": "local",
        "normal_sample": {
            "sample_id": "demo_pair01_normal", "local_path": str(normal),
        },
        "tumor_samples": [{
            "sample_id": "demo_pair01_tumor", "local_path": str(tumor),
        }],
    }
    listing = session.get(f"{args.portal}/projects/", timeout=30)
    listing.raise_for_status()
    existing = next(
        (item for item in listing.json().get("items", []) if item.get("code") == args.project_code),
        None,
    )
    if existing:
        if not args.reuse_existing:
            parser.error(
                f"project already exists: {args.project_code}; use --reuse-existing to create a revision"
            )
        detail_response = session.get(f"{args.portal}/projects/{existing['id']}/", timeout=30)
        detail_response.raise_for_status()
        project = detail_response.json()
    else:
        project_response = session.post(
            f"{args.portal}/projects/", data=json.dumps(project_payload),
            headers=headers, timeout=30,
        )
        project_response.raise_for_status()
        project = project_response.json()

    config_snapshot = "\n".join([
        '# Managed full-module synthetic validation',
        'BWA_THREADS="4"', 'SAMTOOLS_THREADS="2"', 'GATK_THREADS="2"',
        'VEP_FORK="2"', 'MOSDEPTH_THREADS="2"',
        'MANUAL_FILTER_MIN_TUMOR_AF="0.02"', 'MANUAL_FILTER_MIN_TLOD="6.3"',
        'TMB_MIN_AF="0.02"', 'TMB_MIN_TLOD="6.3"',
        'RUN_BQSR="true"', 'RUN_HLA_TYPING="false"',
        'HLA_ALLELES="HLA-A*31:01,HLA-A*33:03,HLA-B*15:01,HLA-B*58:01,HLA-C*03:02,HLA-C*15:02"',
        'RUN_HLA_BINDING="true"', 'RUN_NEOANTIGEN="true"',
        'RUN_VEP="true"', 'RUN_ANNOVAR="true"',
        'RUN_DBSCSNV_ANNOTATION="true"', 'RUN_EXTERNAL_DBNSFP="true"',
        f'EXTERNAL_DBNSFP_DATABASE="{dbnsfp_database}"',
        f'EXTERNAL_DBNSFP_INDEX="{dbnsfp_index}"',
        f'EXTERNAL_DBNSFP_SCHEMA="{dbnsfp_schema}"',
        'EXTERNAL_DBNSFP_TABIX="/PUBLIC/gomics/guofenghua/envs/wes/big_wes_pipeline_env/bin/tabix"',
        'RUN_ONCOKB="true"', 'ONCOKB_ONCOTREE_CODE="MEL"',
        'ONCOKB_API_TOKEN_FILE="/PUBLIC/gomics/guofenghua/project/wes_bridge/oncokb.token"',
        'RUN_CNV="true"', 'RUN_MSI="true"', 'RUN_SV="true"', '',
    ])
    job_payload = {
            "parameters": {
                "workflow_type": "tumor_normal",
                "reference_profile": "grch38_demo_targets",
                "threads": 4, "memory_gb": 16,
                "min_tumor_af": 0.02, "min_tlod": 6.3,
            },
            "config_snapshot": config_snapshot,
            "target_node": args.target_node,
            "pipeline_version": "wes-v3-managed-project",
        }
    if existing:
        jobs = project.get("jobs", [])
        if not jobs:
            parser.error("existing project has no job to rerun")
        job_response = session.post(
            f"{args.portal}/jobs/{jobs[0]['id']}/rerun/",
            data=json.dumps(job_payload), headers=headers, timeout=30,
        )
    else:
        job_response = session.post(
            f"{args.portal}/projects/{project['id']}/jobs/",
            data=json.dumps(job_payload), headers=headers, timeout=30,
        )
    job_response.raise_for_status()
    job = job_response.json()
    approve = session.post(
        f"{args.portal}/jobs/{job['id']}/approve/",
        data="{}", headers=headers, timeout=30,
    )
    approve.raise_for_status()
    print(json.dumps({
        "project": project,
        "job": approve.json(),
        "fixture_root": str(fixture),
        "bed": str(bed),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
