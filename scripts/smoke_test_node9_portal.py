#!/usr/bin/env python3
"""End-to-end smoke test for the integrated node9 WES portal."""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import sys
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

    def csrf_token(self) -> str:
        return next(
            (cookie.value for cookie in self.cookies if cookie.name == "csrftoken"),
            "",
        )

    def request(self, method: str, path: str, payload=None):
        body = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        token = self.csrf_token()
        if token:
            headers["X-CSRFToken"] = token
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with self.opener.open(request, timeout=20) as response:
                raw = response.read()
                data = json.loads(raw) if raw else {}
                return response.status, data
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                data = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                data = {"error": raw.decode("utf-8", errors="replace")}
            return exc.code, data

    def login(self, username: str, password: str):
        status, health = self.request("GET", "/api/health/")
        require(status == 200, f"health check failed: {status} {health}")
        status, result = self.request(
            "POST",
            "/api/auth/login/",
            {"username": username, "password": password},
        )
        require(status == 200, f"login failed for {username}: {status} {result}")
        return result


def require(condition: bool, message: str):
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://192.168.3.109:29080")
    parser.add_argument("--password", default="Demo123456!")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--node-name", default="node9-wes-executor")
    parser.add_argument(
        "--skip-client-policy",
        action="store_true",
        help="Skip the client artifact policy check when the database has no authorized projects.",
    )
    args = parser.parse_args()

    staff = PortalClient(args.url)
    identity = staff.login("admin", args.password)
    print(f"[OK] staff login: {identity['username']} ({identity['role']})")

    status, nodes = staff.request("GET", "/api/nodes/")
    require(status == 200, f"node list failed: {status} {nodes}")
    node = next(
        (item for item in nodes["items"] if item["name"] == args.node_name),
        None,
    )
    require(node and node["online"], f"executor is not online: {args.node_name}: {nodes}")
    print(f"[OK] executor online: {args.node_name}")

    status, job = staff.request(
        "POST",
        "/api/jobs/fastq-smoke/",
        {
            "read_pairs": 100,
            "read_length": 100,
            "seed": 42,
            "delay_ms": 25,
            "target_node": args.node_name,
        },
    )
    require(status == 201, f"job creation failed: {status} {job}")
    job_id = job["id"]
    print(f"[RUN] {job['project_code']} ({job_id})")

    deadline = time.time() + args.timeout
    while time.time() < deadline:
        status, detail = staff.request("GET", f"/api/jobs/{job_id}/")
        require(status == 200, f"job detail failed: {status} {detail}")
        if detail["status"] in {"succeeded", "failed", "canceled"}:
            break
        time.sleep(2)
    else:
        raise RuntimeError(f"job timed out after {args.timeout}s")
    require(detail["status"] == "succeeded", f"job failed: {detail}")
    print(f"[OK] job completed: {detail['message']}")

    artifacts = detail["artifacts"]
    require(len(artifacts) == 5, f"expected 5 artifacts, got {len(artifacts)}")
    fastq = [item for item in artifacts if item["kind"] in {"fastq_r1", "fastq_r2"}]
    files = [item for item in artifacts if item["kind"] not in {"fastq_r1", "fastq_r2"}]
    require(len(fastq) == 2 and len(files) == 3, f"unexpected artifacts: {artifacts}")
    require(
        all(
            item["metadata_only"]
            and not item["can_view"]
            and not item["can_download"]
            and item["storage_scope"] == "node_local"
            for item in fastq
        ),
        f"FASTQ policy failed: {fastq}",
    )
    require(
        all(item["can_view"] and item["can_download"] for item in files),
        f"staff file policy failed: {files}",
    )
    status, denied = staff.request(
        "POST",
        f"/api/artifacts/{fastq[0]['id']}/access/",
        {"download": False},
    )
    require(status == 403, f"FASTQ access should be blocked: {status} {denied}")
    print("[OK] FASTQ is metadata-only; 3 result files remain viewable/downloadable")

    if args.skip_client_policy:
        print("[SKIP] client artifact policy already covered by the Django permission tests")
        print(f"[PASS] portal smoke test: {args.url}")
        return 0

    client = PortalClient(args.url)
    identity = client.login("client", args.password)
    status, projects = client.request("GET", "/api/projects/")
    require(status == 200 and projects["items"], "client has no authorized demo project")
    project = next(
        (item for item in projects["items"] if item["code"] == "WES-DEMO-001"),
        projects["items"][0],
    )
    status, project_detail = client.request(
        "GET", f"/api/projects/{project['id']}/"
    )
    require(status == 200, f"client project read failed: {status}")
    artifact = next(
        item for item in project_detail["artifacts"] if not item["metadata_only"]
    )
    require(
        artifact["can_view"] and not artifact["can_download"],
        f"client capability policy failed: {artifact}",
    )
    view_status, _ = client.request(
        "POST",
        f"/api/artifacts/{artifact['id']}/access/",
        {"download": False},
    )
    download_status, _ = client.request(
        "POST",
        f"/api/artifacts/{artifact['id']}/access/",
        {"download": True},
    )
    require(view_status == 200, f"client view failed: {view_status}")
    require(download_status == 403, f"client download was not blocked: {download_status}")
    print("[OK] external client can view authorized results but cannot request downloads")

    print(f"[PASS] portal smoke test: {args.url}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        raise SystemExit(1)
