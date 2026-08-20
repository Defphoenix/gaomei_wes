#!/usr/bin/env python3
"""Secure outbound bridge client for publishing WES report JSON."""

import argparse
import json
import platform
import ssl
import sys
import uuid
import urllib.error
import urllib.request
from pathlib import Path


def read_token(path):
    token = Path(path).read_text(encoding="utf-8").strip()
    if not token:
        raise ValueError("bridge token file is empty")
    return token


def post_json(server, endpoint, token, payload, timeout=60):
    url = f"{server.rstrip('/')}/api/bridge/{endpoint.lstrip('/')}"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "X-Gaomei-Bridge-Token": token,
            "Content-Type": "application/json",
            "User-Agent": "Gaomei-WES-Bridge/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context()) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"bridge request failed: HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"bridge connection failed: {exc.reason}") from exc


def post_file(server, endpoint, token, path, timeout=300):
    path = Path(path)
    boundary = f"----GaomeiWes{uuid.uuid4().hex}"
    payload = path.read_bytes()
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        (
            'Content-Disposition: form-data; name="file"; '
            f'filename="{path.name}"\r\n'
        ).encode(),
        b"Content-Type: application/pdf\r\n\r\n",
        payload,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    request = urllib.request.Request(
        f"{server.rstrip('/')}/api/bridge/{endpoint.lstrip('/')}",
        data=body,
        headers={
            "X-Gaomei-Bridge-Token": token,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
            "User-Agent": "Gaomei-WES-Bridge/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context()) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"bridge request failed: HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"bridge connection failed: {exc.reason}") from exc


def node_payload(args):
    return {
        "node_id": args.node_id,
        "display_name": args.display_name or args.node_id,
        "software_version": args.software_version,
        "metadata": {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "python": platform.python_version(),
        },
    }


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--server", required=True, help="Cloud base URL, e.g. https://gomics.icu")
    common.add_argument("--token-file", required=True)
    common.add_argument("--node-id", default="node9-wes-executor")
    common.add_argument("--display-name", default="node9 WES executor")
    common.add_argument("--software-version", default="wes-v3")
    common.add_argument("--timeout", type=int, default=60)

    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("register", parents=[common])
    commands.add_parser("heartbeat", parents=[common])
    upload = commands.add_parser("upload-report", parents=[common])
    upload.add_argument("--report-json", required=True)
    upload.add_argument("--patient-username", default="")
    upload.add_argument("--patient-no", default="")
    upload.add_argument("--upload-id", required=True)
    pdf = commands.add_parser("upload-pdf", parents=[common])
    pdf.add_argument("--pdf", required=True)
    pdf.add_argument("--upload-id", required=True)
    return root


def main():
    args = parser().parse_args()
    token = read_token(args.token_file)
    if args.command in {"register", "heartbeat"}:
        endpoint = "register/" if args.command == "register" else "heartbeat/"
        payload = node_payload(args)
    elif args.command == "upload-report":
        report_path = Path(args.report_json)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if not isinstance(report, dict):
            raise ValueError("report JSON root must be an object")
        endpoint = "reports/import/"
        payload = {
            "upload_id": args.upload_id,
            "node_id": args.node_id,
            "patient_username": args.patient_username,
            "patient_no": args.patient_no,
            "report": report,
        }
    else:
        status, response = post_file(
            args.server, f"reports/{args.upload_id}/pdf/", token, args.pdf, args.timeout
        )
        print(json.dumps({"http_status": status, **response}, ensure_ascii=False, indent=2))
        return 0
    status, response = post_json(args.server, endpoint, token, payload, args.timeout)
    print(json.dumps({"http_status": status, **response}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
