#!/usr/bin/env python3
"""Create and monitor a tiny tumor-normal WES job through the portal API."""

from __future__ import annotations

import argparse
import datetime as dt
import http.cookiejar
import json
import time
import urllib.error
import urllib.request


class PortalClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies)
        )

    def request(self, method: str, path: str, payload=None):
        body = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        csrf = next(
            (cookie.value for cookie in self.cookies if cookie.name == "csrftoken"),
            "",
        )
        if csrf:
            headers["X-CSRFToken"] = csrf
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with self.opener.open(request, timeout=30) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                detail = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                detail = {"error": raw.decode("utf-8", errors="replace")}
            return exc.code, detail

    def login(self, username: str, password: str):
        status, detail = self.request("GET", "/api/health/")
        require(status == 200, f"Health check failed: {status} {detail}")
        status, detail = self.request(
            "POST",
            "/api/auth/login/",
            {"username": username, "password": password},
        )
        require(status == 200, f"Login failed: {status} {detail}")


def require(condition: bool, message: str):
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://192.168.3.109:29080")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", default="Demo123456!")
    parser.add_argument(
        "--data-root",
        default="/PUBLIC/gomics/guofenghua/project/wes_portal_testdata/tiny_tn/fastq",
    )
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--poll-seconds", type=int, default=5)
    parser.add_argument(
        "--inspect-job-id",
        help="Only inspect an existing job through the read-only portal endpoint.",
    )
    parser.add_argument(
        "--rerun-job-id",
        help="Create, approve and monitor a new revision from a completed/failed job.",
    )
    args = parser.parse_args()

    client = PortalClient(args.url)
    client.login(args.username, args.password)
    if args.inspect_job_id:
        status, detail = client.request("GET", f"/api/jobs/{args.inspect_job_id}/")
        require(status == 200, f"Job read failed: {status} {detail}")
        print(json.dumps({
            "id": detail["id"],
            "project_code": detail["project_code"],
            "status": detail["status"],
            "progress_step": detail.get("progress_step", ""),
            "progress_percent": detail.get("progress_percent", 0),
            "message": detail.get("message", ""),
            "artifacts": [
                {
                    "kind": item["kind"],
                    "filename": item["filename"],
                    "size": item["size"],
                    "metadata_only": item["metadata_only"],
                }
                for item in detail.get("artifacts", [])
            ],
            "steps": [
                {
                    "step_code": item["step_code"],
                    "status": item["status"],
                    "exit_code": item["exit_code"],
                }
                for item in detail.get("steps", [])
            ],
        }, ensure_ascii=False, indent=2))
        return 0

    if args.rerun_job_id:
        status, job = client.request(
            "POST", f"/api/jobs/{args.rerun_job_id}/rerun/", {}
        )
        require(status == 201, f"Job rerun creation failed: {status} {job}")
        job_id = job["id"]
        code = job.get("project_code", "existing-project")
        print(f"[RERUN] source={args.rerun_job_id} new={job_id}", flush=True)
    else:
        suffix = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        code = f"TINY-WES-TEST-{suffix}"
        normal_id = "demo_pair01_normal"
        tumor_id = "demo_pair01_tumor"
        status, project = client.request(
            "POST",
            "/api/projects/",
            {
                "code": code,
                "name": "TP53-ERBB2微型WES端到端测试",
                "patient_name": "微型测试患者",
                "patient_no": code,
                "origin": "local",
                "normal_sample": {
                    "sample_id": normal_id,
                    "local_path": f"{args.data_root}/{normal_id}",
                },
                "tumor_samples": [
                    {
                        "sample_id": tumor_id,
                        "local_path": f"{args.data_root}/{tumor_id}",
                    }
                ],
            },
        )
        require(status == 201, f"Project creation failed: {status} {project}")
        print(f"[PROJECT] {code} {project['id']}", flush=True)

        parameters = {
            "workflow_type": "tumor_normal",
            "reference_profile": "grch38_demo_targets",
            "threads": 4,
            "min_tumor_af": 0.02,
            "min_tlod": 6.3,
            "run_bqsr": False,
            "run_hla_typing": False,
            "run_hla_binding": False,
            "run_neoantigen": False,
            "run_cnv": False,
            "run_msi": False,
            "run_sv": False,
        }
        status, job = client.request(
            "POST",
            f"/api/projects/{project['id']}/jobs/",
            {
                "parameters": parameters,
                "pipeline_version": "node9-v3",
                "target_node": "node9-wes-executor",
            },
        )
        require(status == 201, f"Job submission failed: {status} {job}")
        job_id = job["id"]
        print(f"[SUBMITTED] {job_id}", flush=True)

    status, job = client.request("POST", f"/api/jobs/{job_id}/approve/")
    require(status == 200, f"Job approval failed: {status} {job}")
    print("[APPROVED] waiting for node9 executor", flush=True)

    terminal = {"analyst_review", "succeeded", "failed", "canceled", "paused"}
    deadline = time.time() + args.timeout
    last_state = None
    while time.time() < deadline:
        status, detail = client.request("GET", f"/api/jobs/{job_id}/")
        require(status == 200, f"Job read failed: {status} {detail}")
        state = (
            detail["status"],
            detail.get("progress_step", ""),
            detail.get("progress_percent", 0),
            detail.get("message", ""),
        )
        if state != last_state:
            print(
                f"[STATUS] {state[0]} step={state[1] or '-'} "
                f"progress={state[2]}% message={state[3][-300:]}",
                flush=True,
            )
            last_state = state
        if detail["status"] in terminal:
            break
        time.sleep(max(1, args.poll_seconds))
    else:
        raise RuntimeError(f"Timed out after {args.timeout} seconds: {job_id}")

    require(
        detail["status"] in {"analyst_review", "succeeded"},
        f"WES job did not succeed: {detail}",
    )
    print(
        f"[PASS] {code} artifacts={len(detail.get('artifacts', []))} "
        f"steps={len(detail.get('steps', []))}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
