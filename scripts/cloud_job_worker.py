#!/usr/bin/env python3
"""Poll and execute allow-listed jobs from the Gaomei cloud bridge."""

import argparse
import json
import platform
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


class BridgeClient:
    def __init__(self, server, token_file, node_id, timeout=60):
        self.server = server.rstrip("/")
        self.token = Path(token_file).read_text(encoding="utf-8").strip()
        self.node_id = node_id
        self.timeout = timeout
        if not self.token:
            raise ValueError("bridge token file is empty")

    def request(self, method, endpoint, payload=None, lease=None):
        headers = {
            "X-Gaomei-Bridge-Token": self.token,
            "Content-Type": "application/json",
            "User-Agent": "Gaomei-WES-Cloud-Worker/1.0",
        }
        if lease:
            headers["X-Gaomei-Node-Id"] = self.node_id
            headers["X-Gaomei-Job-Lease"] = lease
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            f"{self.server}/api/bridge/{endpoint.lstrip('/')}",
            data=data, headers=headers, method=method,
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout, context=ssl.create_default_context()
            ) as response:
                body = response.read()
                return response.status, json.loads(body.decode("utf-8")) if body else None
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"bridge HTTP {exc.code}: {body}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"bridge connection failed: {exc.reason}") from exc

    def claim(self):
        status, body = self.request("POST", "node/jobs/claim/", {"node_id": self.node_id})
        return None if status == 204 else body

    def status(self, job_id, lease, state, percent, step, message, result=None):
        payload = {
            "status": state,
            "progress_percent": percent,
            "progress_step": step,
            "message": message,
        }
        if result is not None:
            payload["result"] = result
        return self.request("POST", f"node/jobs/{job_id}/status/", payload, lease)

    def log(self, job_id, lease, sequence, message, stream="stdout"):
        return self.request("POST", f"node/jobs/{job_id}/logs/", {
            "chunks": [{"sequence": sequence, "stream": stream, "message": message}],
        }, lease)

    def canceled(self, job_id, lease):
        _, body = self.request("GET", f"node/jobs/{job_id}/control/", lease=lease)
        return bool(body.get("cancel_requested"))

    def sync_projects(self, projects):
        return self.request("POST", "node/projects/sync/", {
            "node_id": self.node_id, "projects": projects,
        })


class PortalClient:
    def __init__(self, server, token_file, timeout=60):
        self.server = server.rstrip("/")
        self.token = Path(token_file).read_text(encoding="utf-8").strip()
        self.timeout = timeout
        if not self.token:
            raise ValueError("portal agent token file is empty")

    def request(self, method, endpoint, payload=None):
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            f"{self.server}/api/{endpoint.lstrip('/')}", data=data, method=method,
            headers={
                "X-Agent-Token": self.token, "Content-Type": "application/json",
                "User-Agent": "Gaomei-WES-Cloud-Worker/1.1",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read()
                return response.status, json.loads(body.decode("utf-8")) if body else None
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"portal HTTP {exc.code}: {body}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"portal connection failed: {exc.reason}") from exc

    def snapshot(self):
        return self.request("GET", "agent/projects/snapshot/")[1]

    def create_project(self, payload):
        return self.request("POST", "agent/projects/upsert/", payload)[1]

    def run_project(self, project_uuid, parameters):
        return self.request("POST", f"agent/projects/{project_uuid}/run/", {
            "parameters": parameters, "pipeline_version": "wes-v3-cloud-bridge",
        })[1]

    def mirror_job(self, job_id, after=0):
        return self.request("GET", f"agent/jobs/{job_id}/mirror/?after={after}")[1]

    def cancel_job(self, job_id):
        return self.request("POST", f"agent/jobs/{job_id}/control/", {"action": "cancel"})[1]

    def sync_ack(self, project_ids):
        return self.request("POST", "agent/projects/sync-ack/", {"project_ids": project_ids})[1]

    def active_job(self, project_uuid):
        snapshot = self.snapshot()
        for project in snapshot.get("projects", []):
            if str(project.get("project_uuid")) != str(project_uuid):
                continue
            latest = project.get("latest_job") or {}
            if latest.get("status") in {
                "submitted", "queued", "claimed", "running", "uploading",
                "pause_requested", "cancel_requested",
            }:
                return latest
        return None


def retry_remote(action, label, attempts=12, delay=5):
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            return action()
        except RuntimeError as exc:
            last_error = exc
            print(f"TRANSIENT_RETRY {label} {attempt}/{attempts}: {exc}", file=sys.stderr, flush=True)
            time.sleep(delay)
    raise last_error


def execute_smoke(client, job, lease, pipeline_dir):
    job_id = job["id"]
    payload = job.get("payload") or {}
    duration = max(1, min(int(payload.get("duration_seconds", 3)), 30))
    root = Path(pipeline_dir).resolve()
    checks = [root, root / "run_pipeline.sh", root / "config.sh", root / "scripts"]
    sequence = 0
    started = time.time()

    steps = [
        (10, "initialize", f"任务已由 {platform.node()} 领取"),
        (35, "pipeline-root", f"检查 WES V3 根目录: {root}"),
        (65, "entrypoints", "检查主流程、配置和脚本目录"),
        (90, "security", "确认任务类型在本地白名单中，未执行任意Shell命令"),
    ]
    client.status(job_id, lease, "running", 1, "initialize", "安全烟测开始")
    for percent, step, message in steps:
        if client.canceled(job_id, lease):
            client.status(job_id, lease, "canceled", percent, step, "收到云端取消请求")
            return "canceled"
        sequence += 1
        client.log(job_id, lease, sequence, message)
        client.status(job_id, lease, "running", percent, step, message)
        time.sleep(duration / len(steps))

    missing = [str(path) for path in checks if not path.exists()]
    if missing:
        sequence += 1
        client.log(job_id, lease, sequence, f"缺失必要路径: {missing}", "stderr")
        client.status(
            job_id, lease, "failed", 100, "validation", "WES V3 文件检查失败",
            {"ok": False, "missing": missing},
        )
        return "failed"

    result = {
        "ok": True,
        "hostname": platform.node(),
        "platform": platform.platform(),
        "pipeline_dir": str(root),
        "checked_paths": [str(path) for path in checks],
        "elapsed_seconds": round(time.time() - started, 3),
        "execution_policy": "allowlisted-smoke-only",
    }
    sequence += 1
    client.log(job_id, lease, sequence, "安全烟测完成，结果已回传腾讯云")
    client.status(job_id, lease, "succeeded", 100, "complete", "安全烟测成功", result)
    return "succeeded"


def execute_project_create(client, portal, job, lease):
    job_id = job["id"]
    payload = job.get("payload") or {}
    client.status(job_id, lease, "running", 10, "validate", "正在校验云端项目并请求node9落地")
    client.log(job_id, lease, 1, f"项目编号: {payload.get('project_code', '')}")
    if client.canceled(job_id, lease):
        client.status(job_id, lease, "canceled", 10, "validate", "收到取消请求")
        return "canceled"
    result = portal.create_project(payload)
    client.log(job_id, lease, 2, f"node9项目已创建: {result.get('project_code')}")
    client.status(job_id, lease, "succeeded", 100, "complete", "node9项目目录与本地记录创建成功", result)
    return "succeeded"


def execute_tumor_normal(client, portal, job, lease):
    job_id = job["id"]
    payload = job.get("payload") or {}
    project_uuid = str(payload.get("project_uuid") or "")
    if not project_uuid:
        raise ValueError("tumor_normal command is missing project_uuid")
    attached_existing = False
    previous_result = job.get("result") if isinstance(job.get("result"), dict) else {}

    def resolve_or_submit():
        nonlocal attached_existing
        previous_local_job_id = str(previous_result.get("local_job_id") or "")
        if previous_local_job_id:
            attached_existing = True
            return {"id": previous_local_job_id}
        active_job = portal.active_job(project_uuid)
        if active_job:
            attached_existing = True
            return active_job
        return portal.run_project(project_uuid, payload.get("parameters") or {})

    submitted = retry_remote(resolve_or_submit, "resolve-or-submit-local-job")
    local_job_id = submitted["id"]
    attach_message = (
        f"已重新挂接node9活动任务: {local_job_id}"
        if attached_existing else f"node9分析任务已创建: {local_job_id}"
    )
    retry_remote(lambda: client.log(job_id, lease, 1, attach_message), "cloud-initial-log")
    retry_remote(
        lambda: client.status(
            job_id, lease, "running", 1, "queued", "已连接node9 WES执行器",
            {"local_job_id": local_job_id},
        ),
        "cloud-initial-status",
    )
    after = int(previous_result.get("mirror_after") or 0)
    cloud_sequence = max(
        int(previous_result.get("cloud_sequence") or 0),
        int(job.get("last_log_sequence") or 0),
        1,
    )
    terminal = {"succeeded", "failed", "canceled", "paused", "analyst_review"}
    cancel_forwarded = False
    transient_errors = 0
    while True:
        try:
            if client.canceled(job_id, lease) and not cancel_forwarded:
                portal.cancel_job(local_job_id)
                cloud_sequence += 1
                client.log(job_id, lease, cloud_sequence, "云端取消请求已转发给node9 WES执行器", "stderr")
                cancel_forwarded = True
            mirror = portal.mirror_job(local_job_id, after)
            for row in mirror.get("logs", []):
                cloud_sequence += 1
                client.log(job_id, lease, cloud_sequence, row.get("text", ""), row.get("stream", "stdout"))
            after = mirror.get("next_after", after)
            local = mirror["job"]
            local_status = local.get("status", "running")
            cloud_status = "running"
            if local_status in {"failed", "canceled"}:
                cloud_status = local_status
            elif local_status in {"succeeded", "analyst_review"}:
                cloud_status = "succeeded"
            client.status(
                job_id, lease, cloud_status, int(local.get("progress_percent") or 0),
                str(local.get("progress_step") or local_status),
                str(local.get("message") or local.get("status_label") or local_status),
                {
                    "local_job_id": local_job_id,
                    "local_status": local_status,
                    "mirror_after": after,
                    "cloud_sequence": cloud_sequence,
                },
            )
            transient_errors = 0
            if local_status in terminal:
                return "succeeded" if cloud_status == "succeeded" else cloud_status
        except RuntimeError as exc:
            transient_errors += 1
            print(
                f"MIRROR_RETRY {transient_errors}/30 job={job_id}: {exc}",
                file=sys.stderr, flush=True,
            )
            if transient_errors >= 30:
                raise
            time.sleep(5)
            continue
        time.sleep(3)


def sync_project_snapshot(client, portal):
    snapshot = portal.snapshot()
    projects = snapshot.get("projects", [])
    _, result = client.sync_projects(projects)
    accepted = result.get("accepted", []) if isinstance(result, dict) else []
    if accepted:
        portal.sync_ack(accepted)
    return {"sent": len(projects), "accepted": len(accepted), "conflicts": result.get("conflicts", []) if isinstance(result, dict) else []}


def run_once(args, quiet_empty=False):
    client = BridgeClient(args.server, args.token_file, args.node_id, args.timeout)
    portal = PortalClient(args.portal_server, args.portal_token_file, args.timeout)
    sync_project_snapshot(client, portal)
    claimed = client.claim()
    if not claimed:
        if not quiet_empty:
            print(json.dumps({"claimed": False}, ensure_ascii=False))
        return 0
    job = claimed["job"]
    lease = claimed["lease_token"]
    print(json.dumps({"claimed": True, "job_id": job["id"], "job_type": job["job_type"]}, ensure_ascii=False))
    try:
        handlers = {
            "smoke": lambda: execute_smoke(client, job, lease, args.pipeline_dir),
            "project_create": lambda: execute_project_create(client, portal, job, lease),
            "tumor_normal": lambda: execute_tumor_normal(client, portal, job, lease),
        }
        handler = handlers.get(job["job_type"])
        if not handler:
            client.status(job["id"], lease, "failed", 0, "policy", "任务类型不在本地白名单")
            return 2
        return 0 if handler() == "succeeded" else 1
    except Exception as exc:
        try:
            client.status(job["id"], lease, "failed", 0, "worker", str(exc))
        except Exception:
            pass
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True)
    parser.add_argument("--token-file", required=True)
    parser.add_argument("--node-id", default="node9-wes-executor")
    parser.add_argument("--pipeline-dir", required=True)
    parser.add_argument("--portal-server", default="http://127.0.0.1:29080")
    parser.add_argument("--portal-token-file", required=True)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--poll-seconds", type=int, default=10)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.once:
        return run_once(args)
    while True:
        try:
            run_once(args, quiet_empty=True)
        except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            print(f"WORKER_RETRY: {exc}", file=sys.stderr, flush=True)
        time.sleep(max(args.poll_seconds, 2))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
