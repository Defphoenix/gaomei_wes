from __future__ import annotations

import hashlib
import csv
import io
import json
import mimetypes
import os
import re
import secrets
import shutil
from datetime import timedelta
from functools import wraps
from urllib.parse import quote
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.core import signing
from django.db import models, transaction
from django.db.models import Q
from django.http import FileResponse, Http404, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from .models import (
    AnalysisJob, AnalysisLink, Artifact, AuditLog, ComputeNode, JobLogChunk,
    JobStep, Patient, Project, ProjectAccess, Sample, UserRole, Variant,
)


def body_json(request):
    try:
        return json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        raise ValueError("请求内容不是有效JSON")


def role_of(user):
    if user.is_superuser:
        return UserRole.Role.ADMIN
    try:
        return user.wes_role.role
    except UserRole.DoesNotExist:
        return UserRole.Role.CLIENT


def is_staff_role(user):
    return user.is_authenticated and role_of(user) in {
        UserRole.Role.ADMIN,
        UserRole.Role.ANALYST,
        UserRole.Role.REVIEWER,
    }


def api_login_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "请先登录"}, status=401)
        return view(request, *args, **kwargs)
    return wrapped


def staff_required(view):
    @wraps(view)
    @api_login_required
    def wrapped(request, *args, **kwargs):
        if not is_staff_role(request.user):
            return JsonResponse({"error": "权限不足"}, status=403)
        return view(request, *args, **kwargs)
    return wrapped


def visible_projects(user):
    queryset = Project.objects.select_related("patient", "created_by")
    if is_staff_role(user):
        visible = queryset
    else:
        now = timezone.now()
        visible = queryset.filter(
            Q(created_by=user) | Q(access_entries__user=user, access_entries__expires_at__gt=now)
        ).distinct()
    if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
        present_ids = [
            project_id for project_id, code in visible.values_list("id", "code")
            if project_directory(code).is_dir()
        ]
        return visible.filter(id__in=present_ids)
    return visible


SAFE_PROJECT_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")


def project_directory(code):
    if not SAFE_PROJECT_CODE.fullmatch(str(code or "")):
        raise ValueError("项目编号只能包含字母、数字、点、下划线和短横线")
    root = Path(settings.WES_PROJECT_ROOT).resolve()
    return root / "projects" / str(code)


def write_project_manifest(project):
    directory = project_directory(project.code)
    directory.mkdir(parents=True, exist_ok=True)
    for child in ("data/normal", "data/tumor", "configs", "pipeline", "runs"):
        (directory / child).mkdir(parents=True, exist_ok=True)
    for sample in project.samples.all():
        source = Path(sample.local_path).expanduser()
        link = directory / "data" / sample.role / sample.sample_id
        if source.is_absolute() and source.exists() and not link.exists():
            link.symlink_to(source.resolve(), target_is_directory=source.is_dir())
    latest_job = project.jobs.exclude(status=AnalysisJob.Status.ARCHIVED).order_by("-revision").first()
    manifest = {
        "schema_version": "1.0",
        "project_id": str(project.id),
        "project_code": project.code,
        "project_name": project.name,
        "patient": {
            "name": project.patient.name,
            "patient_no": project.patient.patient_no,
        },
        "status": project.status,
        "origin": project.origin,
        "current_revision": project.current_revision,
        "latest_job": ({
            "id": str(latest_job.id),
            "revision": latest_job.revision,
            "status": latest_job.status,
            "progress_step": latest_job.progress_step,
            "progress_percent": latest_job.progress_percent,
        } if latest_job else None),
        "samples": [
            {
                "sample_id": sample.sample_id,
                "role": sample.role,
                "source_path": sample.local_path,
            }
            for sample in project.samples.order_by("role", "sample_id")
        ],
        "updated_at": timezone.now().isoformat(),
    }
    temporary = directory / ".project.json.tmp"
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(directory / "project.json")
    return directory


def project_for_user(user, project_id):
    return get_object_or_404(visible_projects(user), id=project_id)


def audit(request, action, project=None, detail=None):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip()
    AuditLog.objects.create(
        actor=request.user if request.user.is_authenticated else None,
        project=project,
        action=action,
        detail=detail or {},
        ip_address=forwarded or request.META.get("REMOTE_ADDR") or None,
    )


def project_dict(project):
    latest_job = project.jobs.exclude(status=AnalysisJob.Status.ARCHIVED).order_by("-revision").first()
    return {
        "id": str(project.id),
        "code": project.code,
        "name": project.name,
        "patient_name": project.patient.name,
        "patient_no": project.patient.patient_no,
        "status": project.status,
        "status_label": project.get_status_display(),
        "origin": project.origin,
        "sync_status": project.sync_status,
        "revision": project.current_revision,
        "archived": bool(project.archived_at),
        "updated_at": project.updated_at.isoformat(),
        "job": job_dict(latest_job) if latest_job else None,
    }


def job_dict(job):
    if not job:
        return None
    return {
        "id": str(job.id),
        "revision": job.revision,
        "status": job.status,
        "status_label": job.get_status_display(),
        "progress_step": job.progress_step,
        "progress_percent": job.progress_percent,
        "message": job.message,
        "parameters": job.parameters,
        "config_snapshot": job.config_snapshot,
        "config_sha256": job.config_sha256,
        "pipeline_version": job.pipeline_version,
        "resume_from_step": job.resume_from_step,
        "rerun_of": str(job.rerun_of_id) if job.rerun_of_id else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "target_node": job.target_node,
        "node": job.claimed_by.name if job.claimed_by_id else "",
        "updated_at": job.updated_at.isoformat(),
    }


METADATA_ONLY_KINDS = {Artifact.Kind.FASTQ_R1, Artifact.Kind.FASTQ_R2}
TEXT_PREVIEW_SUFFIXES = {
    ".sh", ".conf", ".config", ".ini", ".yaml", ".yml", ".json", ".log",
    ".txt", ".md", ".csv", ".tsv", ".vcf", ".bed", ".html", ".htm",
}


def artifact_content_type(path, download=False):
    """Use deterministic inline types so config/text files never become downloads."""
    if download:
        return mimetypes.guess_type(path)[0] or "application/octet-stream"
    name = str(path).lower()
    if name.endswith(".vcf.gz"):
        return "application/gzip"
    suffix = Path(name).suffix
    if suffix in TEXT_PREVIEW_SUFFIXES:
        if suffix in {".html", ".htm"}:
            return "text/html; charset=utf-8"
        if suffix == ".json":
            return "application/json; charset=utf-8"
        if suffix == ".csv":
            return "text/csv; charset=utf-8"
        if suffix == ".tsv":
            return "text/tab-separated-values; charset=utf-8"
        return "text/plain; charset=utf-8"
    return mimetypes.guess_type(path)[0] or "application/octet-stream"


def artifact_dict(item, user=None):
    metadata_only = item.kind in METADATA_ONLY_KINDS or not item.file
    is_staff = bool(user and is_staff_role(user))
    return {
        "id": str(item.id),
        "kind": item.kind,
        "label": item.get_kind_display(),
        "size": item.size,
        "sha256": item.sha256,
        "revision": item.revision,
        "pair_id": item.pair_id,
        "sample_id": item.sample_id,
        "filename": (
            os.path.basename(item.file.name)
            if item.file else os.path.basename(item.source_path)
        ),
        "storage_scope": item.storage_scope,
        "source_path": item.source_path if is_staff else "",
        "metadata_only": metadata_only,
        "can_view": not metadata_only,
        "can_download": is_staff and not metadata_only,
    }


CONFIG_KEY_MAP = {
    "threads": ("BWA_THREADS", "SAMTOOLS_THREADS", "GATK_THREADS", "VEP_FORK", "MOSDEPTH_THREADS"),
    "min_tumor_af": ("MANUAL_FILTER_MIN_TUMOR_AF", "TMB_MIN_AF"),
    "min_tlod": ("MANUAL_FILTER_MIN_TLOD", "TMB_MIN_TLOD"),
}
ALLOWED_CONFIG_KEYS = {
    "BWA_THREADS", "SAMTOOLS_THREADS", "GATK_THREADS", "VEP_FORK", "MOSDEPTH_THREADS",
    "MANUAL_FILTER_MIN_TUMOR_AF", "MANUAL_FILTER_MIN_TLOD", "TMB_MIN_AF", "TMB_MIN_TLOD",
    "RUN_BQSR", "RUN_HLA_TYPING", "RUN_HLA_BINDING", "RUN_NEOANTIGEN",
    "RUN_CNV", "RUN_MSI", "RUN_SV",
    "RUN_VEP", "RUN_ANNOVAR", "RUN_DBSCSNV_ANNOTATION", "RUN_EXTERNAL_DBNSFP",
    "EXTERNAL_DBNSFP_DATABASE", "EXTERNAL_DBNSFP_INDEX", "EXTERNAL_DBNSFP_SCHEMA",
    "EXTERNAL_DBNSFP_TABIX",
    "RUN_ONCOKB", "ONCOKB_ONCOTREE_CODE", "ONCOKB_API_TOKEN_FILE", "HLA_ALLELES",
}
SAFE_CONFIG_VALUE = re.compile(r"^[A-Za-z0-9_.,:/+* -]*$")


def validate_config_snapshot(config_snapshot):
    clean = []
    for number, raw in enumerate(config_snapshot.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            clean.append(raw)
            continue
        if "=" not in line:
            raise ValueError(f"Config第{number}行缺少等号")
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key not in ALLOWED_CONFIG_KEYS:
            raise ValueError(f"Config键不在允许列表: {key}")
        if not SAFE_CONFIG_VALUE.fullmatch(value):
            raise ValueError(f"Config值包含不允许的字符: {key}")
        clean.append(f'{key}="{value}"')
    return "\n".join(clean).rstrip() + "\n"


def build_config_snapshot(parameters):
    lines = ["# WES portal approved configuration snapshot"]
    threads = max(1, min(64, int(parameters.get("threads", 8))))
    for key in CONFIG_KEY_MAP["threads"]:
        value = threads if key == "BWA_THREADS" else max(1, threads // 2)
        lines.append(f'{key}="{value}"')
    for source in ("min_tumor_af", "min_tlod"):
        value = parameters.get(source, 0.02 if source == "min_tumor_af" else 6.3)
        for key in CONFIG_KEY_MAP[source]:
            lines.append(f'{key}="{value}"')
    for key in sorted(ALLOWED_CONFIG_KEYS):
        parameter_key = key.lower()
        if parameter_key in parameters:
            value = parameters[parameter_key]
            lines.append(f'{key}="{"true" if value is True else "false" if value is False else value}"')
    return "\n".join(lines) + "\n"


@ensure_csrf_cookie
def frontend(request):
    return render(request, "index.html")


@require_http_methods(["GET"])
@ensure_csrf_cookie
def health(request):
    return JsonResponse({"status": "ok", "service": "gaomei-wes-portal"})


@require_http_methods(["POST"])
def auth_login(request):
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    user = authenticate(request, username=data.get("username", ""), password=data.get("password", ""))
    if user is None or not user.is_active:
        return JsonResponse({"error": "用户名或密码错误"}, status=401)
    login(request, user)
    audit(request, "auth.login")
    return JsonResponse({
        "username": user.username,
        "display_name": user.get_full_name() or user.username,
        "role": role_of(user),
        "is_staff": is_staff_role(user),
    })


@require_http_methods(["POST"])
@api_login_required
def auth_logout(request):
    audit(request, "auth.logout")
    logout(request)
    return JsonResponse({"ok": True})


@require_http_methods(["GET"])
@api_login_required
def me(request):
    return JsonResponse({
        "username": request.user.username,
        "display_name": request.user.get_full_name() or request.user.username,
        "role": role_of(request.user),
        "is_staff": is_staff_role(request.user),
    })


@require_http_methods(["GET", "POST"])
@api_login_required
def projects(request):
    if request.method == "GET":
        query = request.GET.get("q", "").strip()
        queryset = visible_projects(request.user).filter(archived_at__isnull=True).order_by("-updated_at")
        if query:
            queryset = queryset.filter(
                Q(code__icontains=query) | Q(name__icontains=query) |
                Q(patient__name__icontains=query) | Q(patient__patient_no__icontains=query)
            )
        return JsonResponse({"items": [project_dict(item) for item in queryset[:200]]})

    if not is_staff_role(request.user):
        return JsonResponse({"error": "只有分析团队可以创建项目"}, status=403)
    try:
        data = body_json(request)
        project = create_project_record(data, request.user)
        audit(request, "project.create", project, {"samples": project.samples.count()})
        return JsonResponse(project_dict(project), status=201)
    except (KeyError, TypeError, ValueError) as exc:
        return JsonResponse({"error": str(exc)}, status=400)


PROJECT_CSV_FIELDS = (
    "project_code", "project_name", "patient_no", "patient_name", "received_at",
    "tumor_sample_id", "tumor_fastq_dir", "normal_sample_id", "normal_fastq_dir",
    "reference_profile", "interval_bed", "threads", "memory_gb", "min_tumor_af",
    "min_tlod", "run_bqsr", "run_hla_typing", "run_hla_binding", "run_neoantigen",
    "run_cnv", "run_msi", "run_sv", "auto_submit", "previous_project_code", "notes",
)


def normalize_patient_no(value):
    return str(value or "").strip().translate(str.maketrans("０１２３４５６７８９", "0123456789")).upper()


def parse_csv_bool(value, default=False):
    text = str(value or "").strip().lower()
    if not text:
        return default
    if text in {"1", "true", "yes", "y", "是"}:
        return True
    if text in {"0", "false", "no", "n", "否"}:
        return False
    raise ValueError(f"无效布尔值: {value}")


def validate_sample_path(raw_path):
    value = str(raw_path or "").strip()
    if not value:
        raise ValueError("FASTQ目录不能为空")
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError(f"FASTQ目录必须是绝对路径: {value}")
    resolved = path.resolve(strict=False)
    if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
        allowed_roots = [Path(item).resolve() for item in settings.WES_ALLOWED_DATA_ROOTS]
        if allowed_roots and not any(resolved == root or root in resolved.parents for root in allowed_roots):
            raise ValueError(f"FASTQ目录不在允许的数据根目录内: {value}")
        if not resolved.is_dir():
            raise ValueError(f"FASTQ目录不存在: {value}")
    return str(resolved)


def create_project_record(data, user, project_id=None, sync_status="local_only"):
    required = ("code", "name", "patient_name", "patient_no", "normal_sample", "tumor_samples")
    missing = [key for key in required if not data.get(key)]
    if missing:
        raise ValueError(f"缺少字段: {', '.join(missing)}")
    code = str(data["code"]).strip()
    if not SAFE_PROJECT_CODE.fullmatch(code):
        raise ValueError("项目编号只能包含字母、数字、点、下划线和短横线")
    patient_no = normalize_patient_no(data["patient_no"])
    if not patient_no:
        raise ValueError("患者编号不能为空")
    normal = data["normal_sample"]
    tumors = data["tumor_samples"]
    if not isinstance(tumors, list) or not tumors:
        raise ValueError("至少需要一个肿瘤样本")
    normal_id = str(normal.get("sample_id") or "").strip()
    tumor_ids = [str(item.get("sample_id") or "").strip() for item in tumors]
    if not normal_id or any(not value for value in tumor_ids):
        raise ValueError("正常和肿瘤样本编号不能为空")
    if normal_id in tumor_ids or len(set(tumor_ids)) != len(tumor_ids):
        raise ValueError("正常样本与肿瘤样本编号不能相同或重复")
    normal_path = validate_sample_path(normal.get("local_path"))
    tumor_paths = [validate_sample_path(item.get("local_path")) for item in tumors]
    with transaction.atomic():
        patient, _ = Patient.objects.get_or_create(
            patient_no=patient_no, defaults={"name": str(data["patient_name"]).strip()}
        )
        patient_name = str(data["patient_name"]).strip()
        if patient.name != patient_name:
            raise ValueError(f"患者编号 {patient_no} 已关联姓名 {patient.name}，请人工核对")
        cloud_username = str(data.get("cloud_patient_username") or "").strip()
        if cloud_username:
            patient.metadata = {**patient.metadata, "cloud_username": cloud_username}
            patient.save(update_fields=["metadata"])
        create_kwargs = {
            "code": code, "name": str(data["name"]).strip(), "patient": patient,
            "created_by": user, "status": Project.Status.DRAFT,
            "origin": data.get("origin", Project.Origin.LOCAL), "sync_status": sync_status,
        }
        if project_id:
            create_kwargs["id"] = project_id
        project = Project.objects.create(**create_kwargs)
        Sample.objects.create(
            project=project, sample_id=normal_id, role=Sample.Role.NORMAL,
            local_path=normal_path, received_at=normal.get("received_at") or None,
        )
        for tumor, tumor_id, tumor_path in zip(tumors, tumor_ids, tumor_paths):
            Sample.objects.create(
                project=project, sample_id=tumor_id, role=Sample.Role.TUMOR,
                local_path=tumor_path, received_at=tumor.get("received_at") or None,
            )
        for previous_id in data.get("previous_project_ids", []):
            previous = Project.objects.filter(id=previous_id).first()
            if previous and previous.id != project.id:
                AnalysisLink.objects.get_or_create(
                    project=project, previous_project=previous,
                    defaults={"created_by": user},
                )
        if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
            write_project_manifest(project)
    return project


def csv_row_to_project_payload(row):
    return {
        "code": str(row.get("project_code") or "").strip(),
        "name": str(row.get("project_name") or "").strip(),
        "patient_no": normalize_patient_no(row.get("patient_no")),
        "patient_name": str(row.get("patient_name") or "").strip(),
        "origin": Project.Origin.LOCAL,
        "normal_sample": {
            "sample_id": str(row.get("normal_sample_id") or "").strip(),
            "local_path": str(row.get("normal_fastq_dir") or "").strip(),
            "received_at": str(row.get("received_at") or "").strip() or None,
        },
        "tumor_samples": [{
            "sample_id": str(row.get("tumor_sample_id") or "").strip(),
            "local_path": str(row.get("tumor_fastq_dir") or "").strip(),
            "received_at": str(row.get("received_at") or "").strip() or None,
        }],
    }


@require_http_methods(["GET"])
@staff_required
def project_csv_template(request):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=PROJECT_CSV_FIELDS)
    writer.writeheader()
    writer.writerow({
        "project_code": "GM-WES-202608-0001", "project_name": "肿瘤配对WES",
        "patient_no": "P2026080001", "patient_name": "测试患者",
        "received_at": "2026-08-11 09:30:00", "tumor_sample_id": "T2026080001",
        "tumor_fastq_dir": "/PUBLIC/gomics/guofenghua/data/T2026080001",
        "normal_sample_id": "N2026080001",
        "normal_fastq_dir": "/PUBLIC/gomics/guofenghua/data/N2026080001",
        "reference_profile": "grch38_wes", "threads": 8, "memory_gb": 32,
        "min_tumor_af": 0.02, "min_tlod": 6.3, "run_bqsr": "true",
        "run_hla_typing": "true", "run_hla_binding": "true", "run_neoantigen": "true",
        "run_cnv": "true", "run_msi": "false", "run_sv": "false", "auto_submit": "false",
    })
    response = StreamingHttpResponse(iter([output.getvalue()]), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = "attachment; filename=gaomei_wes_project_template.csv"
    return response


@require_http_methods(["POST"])
@staff_required
def project_csv_import(request):
    upload = request.FILES.get("file")
    if not upload:
        return JsonResponse({"error": "请选择CSV文件"}, status=400)
    try:
        text = upload.read().decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text)))
    except (UnicodeDecodeError, csv.Error) as exc:
        return JsonResponse({"error": f"CSV解析失败: {exc}"}, status=400)
    if not rows:
        return JsonResponse({"error": "CSV没有数据行"}, status=400)
    if len(rows) > 500:
        return JsonResponse({"error": "单次最多导入500个项目"}, status=400)
    validate_only = str(request.POST.get("validate_only", "false")).lower() == "true"
    seen_codes = set()
    results = []
    for index, row in enumerate(rows, 2):
        code = str(row.get("project_code") or "").strip()
        try:
            if code in seen_codes:
                raise ValueError("CSV内项目编号重复")
            seen_codes.add(code)
            if Project.objects.filter(code=code).exists():
                raise ValueError("项目编号已存在")
            payload = csv_row_to_project_payload(row)
            for key in ("project_code", "project_name", "patient_no", "patient_name", "tumor_sample_id", "tumor_fastq_dir", "normal_sample_id", "normal_fastq_dir"):
                if not str(row.get(key) or "").strip():
                    raise ValueError(f"缺少字段 {key}")
            validate_sample_path(payload["normal_sample"]["local_path"])
            validate_sample_path(payload["tumor_samples"][0]["local_path"])
            if validate_only:
                results.append({"row": index, "project_code": code, "status": "valid"})
            else:
                project = create_project_record(payload, request.user)
                audit(request, "project.csv_create", project, {"row": index})
                results.append({"row": index, "project_code": code, "status": "created", "id": str(project.id)})
        except (KeyError, TypeError, ValueError) as exc:
            results.append({"row": index, "project_code": code, "status": "error", "error": str(exc)})
    return JsonResponse({
        "validate_only": validate_only, "total": len(results),
        "success": sum(item["status"] in {"valid", "created"} for item in results),
        "failed": sum(item["status"] == "error" for item in results), "items": results,
    })


@require_http_methods(["GET"])
@api_login_required
def project_detail(request, project_id):
    project = project_for_user(request.user, project_id)
    data = project_dict(project)
    data["samples"] = [{
        "sample_id": item.sample_id,
        "role": item.role,
        "role_label": item.get_role_display(),
        "local_path": item.local_path if is_staff_role(request.user) else "",
        "received_at": item.received_at.isoformat() if item.received_at else None,
    } for item in project.samples.all()]
    data["artifacts"] = [
        artifact_dict(item, request.user)
        for item in project.artifacts.filter(revision=project.current_revision)
    ]
    data["jobs"] = [job_dict(item) for item in project.jobs.order_by("-revision")]
    data["previous_analyses"] = [{
        "project_id": str(link.previous_project_id),
        "code": link.previous_project.code,
        "name": link.previous_project.name,
        "relation_type": link.relation_type,
    } for link in project.analysis_links.select_related("previous_project")]
    return JsonResponse(data)


@require_http_methods(["DELETE"])
@staff_required
def delete_project(request, project_id):
    if role_of(request.user) != UserRole.Role.ADMIN:
        return JsonResponse({"error": "只有本地管理员可以删除项目"}, status=403)
    project = get_object_or_404(Project.objects.select_related("patient"), id=project_id)
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    if data.get("confirmation") != project.code:
        return JsonResponse({"error": "请输入完整项目编号确认删除"}, status=400)
    active = project.jobs.filter(status__in={
        AnalysisJob.Status.QUEUED, AnalysisJob.Status.CLAIMED,
        AnalysisJob.Status.RUNNING, AnalysisJob.Status.UPLOADING,
        AnalysisJob.Status.PAUSE_REQUESTED,
    }).exists()
    if active:
        return JsonResponse({"error": "运行中的项目不能删除，请先取消任务"}, status=409)
    directory = project_directory(project.code)
    if directory.is_symlink():
        return JsonResponse({"error": "项目目录不能是软链接，已拒绝删除"}, status=409)
    audit(request, "project.delete", project, {
        "project_code": project.code,
        "project_directory": str(directory),
        "source_fastq_preserved": True,
    })
    if directory.exists():
        shutil.rmtree(directory)
    for artifact in project.artifacts.exclude(file=""):
        try:
            artifact.file.delete(save=False)
        except OSError:
            pass
    patient = project.patient
    project.jobs.all().delete()
    project.delete()
    if not patient.projects.exists():
        patient.delete()
    return JsonResponse({"ok": True, "project_code": data["confirmation"]})


@require_http_methods(["POST"])
@staff_required
def submit_job(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    if project.jobs.filter(status__in=(AnalysisJob.Status.SUBMITTED, AnalysisJob.Status.QUEUED,
                                      AnalysisJob.Status.CLAIMED, AnalysisJob.Status.RUNNING,
                                      AnalysisJob.Status.UPLOADING)).exists():
        return JsonResponse({"error": "项目已有未完成任务"}, status=409)
    latest_revision = project.jobs.aggregate(max_revision=models.Max("revision"))["max_revision"] or 0
    revision = max(project.current_revision, latest_revision) + 1
    parameters = data.get("parameters", {})
    target_node = str(data.get("target_node", "")).strip()
    if target_node and not ComputeNode.objects.filter(name=target_node, enabled=True).exists():
        return JsonResponse({"error": "选择的执行节点不存在或已禁用"}, status=400)
    try:
        config_snapshot = (
            validate_config_snapshot(data["config_snapshot"])
            if data.get("config_snapshot") else build_config_snapshot(parameters)
        )
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    job = AnalysisJob.objects.create(
        project=project, revision=revision, parameters=parameters,
        config_snapshot=config_snapshot,
        config_sha256=hashlib.sha256(config_snapshot.encode()).hexdigest(),
        pipeline_version=str(data.get("pipeline_version", ""))[:80],
        target_node=target_node,
        status=AnalysisJob.Status.SUBMITTED,
    )
    project.status = Project.Status.PENDING
    project.save(update_fields=["status", "updated_at"])
    if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
        write_project_manifest(project)
    audit(request, "job.submit", project, {"job": str(job.id), "revision": revision, "parameters": job.parameters})
    return JsonResponse(job_dict(job), status=201)


@require_http_methods(["POST"])
@staff_required
def approve_job(request, job_id):
    if role_of(request.user) not in {UserRole.Role.ADMIN, UserRole.Role.REVIEWER}:
        return JsonResponse({"error": "需要审核员或管理员批准"}, status=403)
    job = get_object_or_404(AnalysisJob, id=job_id)
    if job.status != AnalysisJob.Status.SUBMITTED:
        return JsonResponse({"error": "任务当前状态不能批准"}, status=409)
    job.status = AnalysisJob.Status.QUEUED
    job.approved_by = request.user
    job.save(update_fields=["status", "approved_by", "updated_at"])
    job.project.status = Project.Status.APPROVED
    job.project.save(update_fields=["status", "updated_at"])
    if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
        write_project_manifest(job.project)
    audit(request, "job.approve", job.project, {"job": str(job.id)})
    return JsonResponse(job_dict(job))


@require_http_methods(["POST"])
@staff_required
def cancel_job(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id)
    if job.status in (AnalysisJob.Status.SUCCEEDED, AnalysisJob.Status.FAILED, AnalysisJob.Status.CANCELED):
        return JsonResponse({"error": "任务已经结束"}, status=409)
    job.status = AnalysisJob.Status.CANCEL_REQUESTED
    job.save(update_fields=["status", "updated_at"])
    audit(request, "job.cancel_request", job.project, {"job": str(job.id)})
    return JsonResponse(job_dict(job))


@require_http_methods(["GET"])
@staff_required
def jobs(request):
    queryset = AnalysisJob.objects.select_related("project", "project__patient", "claimed_by")
    if request.GET.get("archived") != "1":
        queryset = queryset.exclude(status=AnalysisJob.Status.ARCHIVED)
    status_value = request.GET.get("status", "").strip()
    if status_value:
        queryset = queryset.filter(status=status_value)
    query = request.GET.get("q", "").strip()
    if query:
        queryset = queryset.filter(
            Q(project__code__icontains=query) | Q(project__name__icontains=query) |
            Q(project__patient__name__icontains=query)
        )
    return JsonResponse({"items": [{
        **job_dict(job),
        "project_id": str(job.project_id),
        "project_code": job.project.code,
        "project_name": job.project.name,
        "patient_name": job.project.patient.name,
    } for job in queryset.order_by("-created_at")[:500]]})


@require_http_methods(["POST"])
@staff_required
def create_fastq_smoke_job(request):
    try:
        data = body_json(request)
        read_pairs = int(data.get("read_pairs", 100))
        read_length = int(data.get("read_length", 100))
        seed = int(data.get("seed", 42))
        delay_ms = int(data.get("delay_ms", 350))
        target_node = str(data.get("target_node", "")).strip()
    except (ValueError, TypeError) as exc:
        return JsonResponse({"error": f"测试参数无效: {exc}"}, status=400)
    if not 10 <= read_pairs <= 10000:
        return JsonResponse({"error": "read_pairs 必须在 10 到 10000 之间"}, status=400)
    if not 30 <= read_length <= 300:
        return JsonResponse({"error": "read_length 必须在 30 到 300 之间"}, status=400)
    delay_ms = max(0, min(delay_ms, 2000))
    if not target_node:
        return JsonResponse({"error": "请选择执行节点"}, status=400)
    node = ComputeNode.objects.filter(name=target_node, enabled=True).first()
    if node is None:
        return JsonResponse({"error": "选择的执行节点不存在或已禁用"}, status=400)
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    code = f"FASTQ-SMOKE-{stamp}-{secrets.token_hex(2).upper()}"
    parameters = {
        "workflow_type": "fastq_smoke",
        "read_pairs": read_pairs,
        "read_length": read_length,
        "seed": seed,
        "delay_ms": delay_ms,
        "target_node": target_node,
    }
    config_snapshot = "\n".join([
        "# FASTQ smoke test generated by the local WES portal",
        'WORKFLOW_TYPE="fastq_smoke"',
        f'READ_PAIRS="{read_pairs}"',
        f'READ_LENGTH="{read_length}"',
        f'RANDOM_SEED="{seed}"',
        f'TARGET_NODE="{target_node}"',
        "",
    ])
    with transaction.atomic():
        patient = Patient.objects.create(name="流程连通测试", patient_no=code)
        project = Project.objects.create(
            code=code,
            name="模拟FASTQ网页连通测试",
            patient=patient,
            created_by=request.user,
            status=Project.Status.APPROVED,
            origin=Project.Origin.LOCAL,
        )
        Sample.objects.create(
            project=project,
            sample_id=f"{code}-DEMO",
            role=Sample.Role.NORMAL,
            local_path=f"generated://{code}",
        )
        job = AnalysisJob.objects.create(
            project=project,
            revision=1,
            parameters=parameters,
            config_snapshot=config_snapshot,
            config_sha256=hashlib.sha256(config_snapshot.encode()).hexdigest(),
            pipeline_version="fastq-smoke-v1",
            status=AnalysisJob.Status.QUEUED,
            target_node=target_node,
            approved_by=request.user,
            message="等待本地 Agent 领取模拟 FASTQ 任务",
        )
        if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
            write_project_manifest(project)
    audit(request, "job.fastq_smoke_create", project, {
        "job": str(job.id), "parameters": parameters,
    })
    return JsonResponse({
        **job_dict(job),
        "project_id": str(project.id),
        "project_code": project.code,
    }, status=201)


@require_http_methods(["GET"])
@staff_required
def job_detail(request, job_id):
    job = get_object_or_404(
        AnalysisJob.objects.select_related("project", "claimed_by", "rerun_of"), id=job_id
    )
    data = {
        **job_dict(job),
        "project_id": str(job.project_id),
        "project_code": job.project.code,
        "project_name": job.project.name,
        "execution": {
            "target_node": job.target_node,
            "claimed_node": job.claimed_by.name if job.claimed_by_id else "",
            "platform": job.claimed_by.platform if job.claimed_by_id else "",
            "node_status": job.claimed_by.last_status if job.claimed_by_id else {},
            "mode": "仅本地控制端与受信任计算节点",
            "cloud_sync": False,
        },
        "artifacts": [
            artifact_dict(item, request.user)
            for item in job.project.artifacts.filter(revision=job.revision)
        ],
        "steps": [{
            "step_code": step.step_code, "name": step.name,
            "status": step.status, "status_label": step.get_status_display(),
            "sequence": step.sequence,
            "started_at": step.started_at.isoformat() if step.started_at else None,
            "finished_at": step.finished_at.isoformat() if step.finished_at else None,
            "exit_code": step.exit_code, "error_summary": step.error_summary,
        } for step in job.steps.all()],
    }
    return JsonResponse(data)


@require_http_methods(["GET"])
@staff_required
def job_logs(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id)
    after = max(0, int(request.GET.get("after", 0) or 0))
    limit = min(2000, max(1, int(request.GET.get("limit", 500) or 500)))
    stream = request.GET.get("stream", "")
    rows = job.log_chunks.filter(sequence__gt=after)
    if stream in {value for value, _ in JobLogChunk.Stream.choices}:
        rows = rows.filter(stream=stream)
    items = list(rows[:limit])
    return JsonResponse({
        "items": [{
            "sequence": row.sequence, "step_code": row.step_code,
            "stream": row.stream, "text": row.text,
            "created_at": row.created_at.isoformat(),
        } for row in items],
        "next_after": items[-1].sequence if items else after,
        "job_status": job.status,
    })


@require_http_methods(["POST"])
@staff_required
def pause_job(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id)
    if job.status not in {
        AnalysisJob.Status.QUEUED, AnalysisJob.Status.CLAIMED, AnalysisJob.Status.RUNNING,
    }:
        return JsonResponse({"error": "当前状态不能暂停"}, status=409)
    job.status = (
        AnalysisJob.Status.PAUSED
        if job.status == AnalysisJob.Status.QUEUED
        else AnalysisJob.Status.PAUSE_REQUESTED
    )
    job.save(update_fields=["status", "updated_at"])
    audit(request, "job.pause_request", job.project, {"job": str(job.id)})
    return JsonResponse(job_dict(job))


@require_http_methods(["POST"])
@staff_required
def resume_job(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id)
    if job.status != AnalysisJob.Status.PAUSED:
        return JsonResponse({"error": "只有已暂停任务可以继续"}, status=409)
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    job.resume_from_step = str(data.get("resume_from_step", job.resume_from_step))[:32]
    job.status = AnalysisJob.Status.QUEUED
    job.save(update_fields=["resume_from_step", "status", "updated_at"])
    audit(request, "job.resume", job.project, {"job": str(job.id), "step": job.resume_from_step})
    return JsonResponse(job_dict(job))


@require_http_methods(["POST"])
@staff_required
def rerun_job(request, job_id):
    source = get_object_or_404(AnalysisJob.objects.select_related("project"), id=job_id)
    project = source.project
    if project.jobs.filter(status__in={
        AnalysisJob.Status.SUBMITTED, AnalysisJob.Status.QUEUED,
        AnalysisJob.Status.CLAIMED, AnalysisJob.Status.RUNNING,
        AnalysisJob.Status.UPLOADING, AnalysisJob.Status.PAUSE_REQUESTED,
    }).exists():
        return JsonResponse({"error": "项目已有活动任务"}, status=409)
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    parameters = {**source.parameters, **data.get("parameters", {})}
    try:
        config_snapshot = (
            validate_config_snapshot(data["config_snapshot"])
            if data.get("config_snapshot") else build_config_snapshot(parameters)
        )
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    revision = max(project.current_revision, source.revision) + 1
    job = AnalysisJob.objects.create(
        project=project, revision=revision, parameters=parameters,
        config_snapshot=config_snapshot,
        config_sha256=hashlib.sha256(config_snapshot.encode()).hexdigest(),
        pipeline_version=source.pipeline_version,
        resume_from_step=str(data.get("resume_from_step", ""))[:32],
        rerun_of=source, status=AnalysisJob.Status.SUBMITTED,
        target_node=str(data.get("target_node", source.target_node))[:100],
    )
    project.status = Project.Status.PENDING
    project.save(update_fields=["status", "updated_at"])
    if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
        write_project_manifest(project)
    audit(request, "job.rerun", project, {"job": str(job.id), "source": str(source.id)})
    return JsonResponse(job_dict(job), status=201)


@require_http_methods(["POST"])
@staff_required
def archive_job(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id)
    if job.status in {
        AnalysisJob.Status.QUEUED, AnalysisJob.Status.CLAIMED,
        AnalysisJob.Status.RUNNING, AnalysisJob.Status.UPLOADING,
    }:
        return JsonResponse({"error": "运行中的任务不能归档"}, status=409)
    job.status = AnalysisJob.Status.ARCHIVED
    job.archived_at = timezone.now()
    job.save(update_fields=["status", "archived_at", "updated_at"])
    audit(request, "job.archive", job.project, {"job": str(job.id)})
    return JsonResponse(job_dict(job))


@require_http_methods(["GET"])
@api_login_required
def project_variants(request, project_id):
    project = project_for_user(request.user, project_id)
    rows = project.variants.filter(revision=project.current_revision, reportable=True)
    return JsonResponse({"items": [{
        "id": item.id, "pair_id": item.pair_id, "tumor_sample": item.tumor_sample,
        "normal_sample": item.normal_sample, "chrom": item.chrom, "pos": item.pos, "ref": item.ref, "alt": item.alt,
        "gene": item.gene, "variant_type": item.variant_type,
        "transcript": item.transcript, "exon": item.exon,
        "consequence": item.consequence, "hgvsc": item.hgvsc, "hgvsp": item.hgvsp,
        "tumor_dp": item.tumor_dp, "tumor_alt_reads": item.tumor_alt_reads, "tumor_af": item.tumor_af,
        "normal_dp": item.normal_dp, "normal_alt_reads": item.normal_alt_reads, "normal_af": item.normal_af,
        "tlod": item.tlod, "population_af": item.population_af,
        "clinical_summary": item.clinical_summary,
        "module_source": item.module_source,
        "review_status": item.review_status, "review_note": item.review_note,
    } for item in rows]})


@require_http_methods(["POST"])
@staff_required
def review_variant(request, variant_id):
    variant = get_object_or_404(Variant.objects.select_related("project"), id=variant_id)
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    status_value = data.get("review_status", "reviewed")
    if status_value not in {"pending", "reviewed", "accepted", "rejected"}:
        return JsonResponse({"error": "无效审核状态"}, status=400)
    variant.review_status = status_value
    variant.review_note = str(data.get("review_note", ""))[:5000]
    variant.reviewed_by = request.user
    variant.reviewed_at = timezone.now()
    variant.save(update_fields=[
        "review_status", "review_note", "reviewed_by", "reviewed_at"
    ])
    audit(request, "variant.review", variant.project, {
        "variant": variant.id, "status": status_value,
    })
    return JsonResponse({"ok": True})


@require_http_methods(["GET"])
@api_login_required
def project_report(request, project_id):
    project = project_for_user(request.user, project_id)
    revision = project.current_revision
    variants = project.variants.filter(revision=revision, reportable=True)
    artifacts = project.artifacts.filter(revision=revision)
    delivery_payload = {}
    report_artifact = artifacts.filter(kind=Artifact.Kind.REPORT_JSON).first()
    if report_artifact and report_artifact.file:
        try:
            with report_artifact.file.open("r") as handle:
                parsed = json.load(handle)
            if isinstance(parsed, dict):
                delivery_payload = parsed
        except (OSError, json.JSONDecodeError):
            delivery_payload = {}
    return JsonResponse({
        "project": project_dict(project),
        "patient": {
            "name": project.patient.name,
            "patient_no": project.patient.patient_no,
            "metadata": project.patient.metadata,
        },
        "samples": [{
            "sample_id": sample.sample_id, "role": sample.role,
        } for sample in project.samples.all()],
        "summary": {
            "variant_count": variants.count(),
            "pair_count": variants.values("pair_id").distinct().count(),
            "artifact_count": artifacts.count(),
        },
        "analysis_summary": delivery_payload.get("summary", {}),
        "neoantigens": delivery_payload.get("neoantigens", [])[:1000],
        "germline": delivery_payload.get("germline", {}),
        "educational_traits": delivery_payload.get("educational_traits", {}),
        "report_metadata": {
            "schema_version": delivery_payload.get("schema_version", ""),
            "generated_at": delivery_payload.get("generated_at"),
        },
        "variants": [{
            "id": row.id, "pair_id": row.pair_id, "gene": row.gene,
            "chrom": row.chrom, "pos": row.pos, "ref": row.ref, "alt": row.alt,
            "variant_type": row.variant_type, "transcript": row.transcript,
            "exon": row.exon, "consequence": row.consequence,
            "hgvsc": row.hgvsc, "hgvsp": row.hgvsp,
            "tumor_dp": row.tumor_dp, "tumor_alt_reads": row.tumor_alt_reads,
            "tumor_af": row.tumor_af, "normal_dp": row.normal_dp,
            "normal_alt_reads": row.normal_alt_reads, "normal_af": row.normal_af,
            "tlod": row.tlod, "population_af": row.population_af,
            "clinical_summary": row.clinical_summary,
            "review_status": row.review_status, "review_note": row.review_note,
            "tumor_sample": row.tumor_sample, "normal_sample": row.normal_sample,
        } for row in variants],
        "artifacts": [artifact_dict(item, request.user) for item in artifacts],
    })


@require_http_methods(["GET"])
@staff_required
def nodes(request):
    now = timezone.now()
    return JsonResponse({"items": [{
        "id": str(node.id), "name": node.name, "platform": node.platform,
        "online": bool(node.last_seen_at and now - node.last_seen_at < timedelta(minutes=2)),
        "last_seen_at": node.last_seen_at.isoformat() if node.last_seen_at else None,
        "status": node.last_status, "enabled": node.enabled,
        "capabilities": node.capabilities,
    } for node in ComputeNode.objects.order_by("name")]})


@require_http_methods(["GET"])
@staff_required
def audit_logs(request):
    rows = AuditLog.objects.select_related("actor", "project")[:300]
    return JsonResponse({"items": [{
        "created_at": row.created_at.isoformat(), "action": row.action,
        "actor": row.actor.username if row.actor else "agent/system",
        "project": row.project.code if row.project else "", "detail": row.detail,
        "ip_address": row.ip_address,
    } for row in rows]})


@require_http_methods(["POST"])
@staff_required
def review_project(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    role = role_of(request.user)
    if role == UserRole.Role.ANALYST and project.status == Project.Status.ANALYST_REVIEW:
        project.analyst_reviewed_by = request.user
        project.status = Project.Status.ADMIN_REVIEW
        action = "project.analyst_review"
    elif role == UserRole.Role.ADMIN and project.status == Project.Status.ADMIN_REVIEW:
        project.admin_reviewed_by = request.user
        project.status = Project.Status.PUBLISHED
        action = "project.publish"
    else:
        return JsonResponse({"error": "当前角色或项目状态不能执行该审核"}, status=409)
    project.save(update_fields=["analyst_reviewed_by", "admin_reviewed_by", "status", "updated_at"])
    audit(request, action, project)
    return JsonResponse(project_dict(project))


def agent_auth(view):
    @wraps(view)
    @csrf_exempt
    def wrapped(request, *args, **kwargs):
        raw = request.headers.get("X-Agent-Token", "")
        digest = hashlib.sha256(raw.encode()).hexdigest() if raw else ""
        node = ComputeNode.objects.filter(token_hash=digest, enabled=True).first()
        if node is None:
            return JsonResponse({"error": "无效节点令牌"}, status=401)
        request.compute_node = node
        return view(request, *args, **kwargs)
    return wrapped


@csrf_exempt
@require_http_methods(["POST"])
def agent_register(request):
    if not settings.WES_AGENT_BOOTSTRAP_TOKEN:
        return JsonResponse({"error": "服务器未开启节点注册"}, status=503)
    if request.headers.get("X-Bootstrap-Token", "") != settings.WES_AGENT_BOOTSTRAP_TOKEN:
        return JsonResponse({"error": "注册密钥错误"}, status=401)
    try:
        data = body_json(request)
        name = data["name"].strip()
    except (ValueError, KeyError):
        return JsonResponse({"error": "缺少节点名称"}, status=400)
    raw_token = secrets.token_urlsafe(40)
    node, _ = ComputeNode.objects.update_or_create(name=name, defaults={
        "token_hash": hashlib.sha256(raw_token.encode()).hexdigest(),
        "platform": data.get("platform", ""), "capabilities": data.get("capabilities", {}), "enabled": True,
    })
    return JsonResponse({"node_id": str(node.id), "agent_token": raw_token}, status=201)


@require_http_methods(["POST"])
@agent_auth
def agent_heartbeat(request):
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    request.compute_node.last_status = data
    request.compute_node.last_seen_at = timezone.now()
    request.compute_node.save(update_fields=["last_status", "last_seen_at"])
    return JsonResponse({"ok": True, "server_time": timezone.now().isoformat()})


@require_http_methods(["GET"])
@agent_auth
def agent_project_snapshot(request):
    rows = []
    for project in Project.objects.select_related("patient").filter(archived_at__isnull=True).order_by("code"):
        if settings.WES_ENFORCE_PROJECT_FILESYSTEM and not project_directory(project.code).is_dir():
            continue
        latest = project.jobs.exclude(status=AnalysisJob.Status.ARCHIVED).order_by("-revision").first()
        rows.append({
            "project_uuid": str(project.id), "project_code": project.code,
            "project_name": project.name, "patient_no": project.patient.patient_no,
            "patient_name": project.patient.name, "origin": project.origin,
            "status": project.status, "status_label": project.get_status_display(),
            "sync_status": project.sync_status, "sync_version": project.sync_version,
            "current_revision": project.current_revision,
            "parameters": latest.parameters if latest else {},
            "samples": [{
                "sample_id": sample.sample_id, "role": sample.role,
                "local_path": sample.local_path,
                "received_at": sample.received_at.isoformat() if sample.received_at else None,
            } for sample in project.samples.order_by("role", "sample_id")],
            "latest_job": job_dict(latest) if latest else None,
            "updated_at": project.updated_at.isoformat(),
        })
    return JsonResponse({"node_name": request.compute_node.name, "projects": rows})


@require_http_methods(["POST"])
@agent_auth
def agent_cloud_project_upsert(request):
    try:
        data = body_json(request)
        project_id = data.get("project_uuid")
        existing = Project.objects.filter(id=project_id).first() if project_id else None
        if existing:
            if existing.code != data.get("project_code"):
                raise ValueError("project_uuid already belongs to another project_code")
            return JsonResponse({"id": str(existing.id), "project_code": existing.code, "idempotent": True})
        by_code = Project.objects.filter(code=data.get("project_code")).first()
        if by_code:
            raise ValueError(f"project_code belongs to another UUID: {by_code.id}")
        samples = data.get("samples") if isinstance(data.get("samples"), list) else []
        normal = next((item for item in samples if item.get("role") == "normal"), None)
        tumors = [item for item in samples if item.get("role") == "tumor"]
        payload = {
            "code": data.get("project_code"), "name": data.get("project_name"),
            "patient_no": data.get("patient_no"), "patient_name": data.get("patient_name"),
            "origin": Project.Origin.CLOUD,
            "normal_sample": normal,
            "tumor_samples": tumors,
        }
        service_user = (
            request.compute_node.capabilities.get("service_user")
            and User.objects.filter(username=request.compute_node.capabilities["service_user"]).first()
            or User.objects.filter(is_superuser=True).order_by("id").first()
            or User.objects.filter(is_staff=True).order_by("id").first()
        )
        if service_user is None:
            raise ValueError("门户没有可用于云端项目创建的服务账号")
        project = create_project_record(
            payload, service_user, project_id=project_id, sync_status="syncing",
        )
        audit(request, "cloud.project_create", project, {"node": request.compute_node.name})
        return JsonResponse({"id": str(project.id), "project_code": project.code, "idempotent": False}, status=201)
    except (KeyError, TypeError, ValueError) as exc:
        return JsonResponse({"error": str(exc)}, status=400)


@require_http_methods(["POST"])
@agent_auth
def agent_cloud_project_run(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    if project.jobs.filter(status__in={
        AnalysisJob.Status.SUBMITTED, AnalysisJob.Status.QUEUED, AnalysisJob.Status.CLAIMED,
        AnalysisJob.Status.RUNNING, AnalysisJob.Status.UPLOADING, AnalysisJob.Status.PAUSE_REQUESTED,
    }).exists():
        return JsonResponse({"error": "项目已有活动任务"}, status=409)
    try:
        data = body_json(request)
        parameters = data.get("parameters") if isinstance(data.get("parameters"), dict) else {}
        config_snapshot = build_config_snapshot(parameters)
    except (TypeError, ValueError) as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    latest_revision = project.jobs.aggregate(max_revision=models.Max("revision"))["max_revision"] or 0
    revision = max(project.current_revision, latest_revision) + 1
    job = AnalysisJob.objects.create(
        project=project, revision=revision, parameters=parameters,
        config_snapshot=config_snapshot,
        config_sha256=hashlib.sha256(config_snapshot.encode()).hexdigest(),
        pipeline_version=str(data.get("pipeline_version") or "wes-v3")[:80],
        status=AnalysisJob.Status.QUEUED, target_node=request.compute_node.name,
    )
    project.status = Project.Status.APPROVED
    project.save(update_fields=["status", "updated_at"])
    if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
        write_project_manifest(project)
    audit(request, "cloud.job_submit", project, {"job": str(job.id)})
    return JsonResponse(job_dict(job), status=201)


@require_http_methods(["POST"])
@agent_auth
def agent_project_sync_ack(request):
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    ids = data.get("project_ids") if isinstance(data.get("project_ids"), list) else []
    updated = Project.objects.filter(id__in=ids).update(sync_status="synced", sync_version=models.F("sync_version") + 1)
    return JsonResponse({"updated": updated})


@require_http_methods(["GET"])
@agent_auth
def agent_job_mirror(request, job_id):
    job = get_object_or_404(
        AnalysisJob.objects.select_related("project", "claimed_by"),
        Q(id=job_id) & (Q(target_node=request.compute_node.name) | Q(claimed_by=request.compute_node)),
    )
    try:
        after = max(0, int(request.GET.get("after", 0)))
    except ValueError:
        after = 0
    logs = list(job.log_chunks.filter(sequence__gt=after).order_by("sequence")[:1000])
    return JsonResponse({
        "job": {**job_dict(job), "project_uuid": str(job.project_id), "project_code": job.project.code},
        "logs": [{
            "sequence": row.sequence, "stream": row.stream,
            "step_code": row.step_code, "text": row.text,
        } for row in logs],
        "next_after": logs[-1].sequence if logs else after,
    })


@require_http_methods(["POST"])
@agent_auth
def agent_job_control(request, job_id):
    job = get_object_or_404(
        AnalysisJob.objects.select_related("project"),
        Q(id=job_id) & (Q(target_node=request.compute_node.name) | Q(claimed_by=request.compute_node)),
    )
    try:
        action = str(body_json(request).get("action") or "").strip().lower()
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    if action != "cancel":
        return JsonResponse({"error": "云端当前只允许请求取消任务"}, status=400)
    if job.status in {AnalysisJob.Status.SUBMITTED, AnalysisJob.Status.QUEUED}:
        job.status = AnalysisJob.Status.CANCELED
        job.finished_at = timezone.now()
    elif job.status in {
        AnalysisJob.Status.CLAIMED, AnalysisJob.Status.RUNNING,
        AnalysisJob.Status.UPLOADING, AnalysisJob.Status.PAUSE_REQUESTED,
    }:
        job.status = AnalysisJob.Status.CANCEL_REQUESTED
    elif job.status != AnalysisJob.Status.CANCEL_REQUESTED:
        return JsonResponse({"error": "当前任务状态不能取消"}, status=409)
    job.message = "云端请求取消任务"
    job.save(update_fields=["status", "finished_at", "message", "updated_at"])
    if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
        write_project_manifest(job.project)
    return JsonResponse({"ok": True, "status": job.status})


@require_http_methods(["POST"])
@agent_auth
def agent_claim(request):
    with transaction.atomic():
        jobs = AnalysisJob.objects.select_for_update(skip_locked=True).filter(
            status=AnalysisJob.Status.QUEUED,
            target_node=request.compute_node.name,
        )
        job = jobs.order_by("created_at").first()
        if job is None and request.compute_node.capabilities.get("claim_unassigned", True):
            job = AnalysisJob.objects.select_for_update(skip_locked=True).filter(
                status=AnalysisJob.Status.QUEUED,
                target_node="",
            ).order_by("created_at").first()
        if job is None:
            return JsonResponse({"job": None})
        job.status = AnalysisJob.Status.CLAIMED
        job.claimed_by = request.compute_node
        job.started_at = timezone.now()
        job.save(update_fields=["status", "claimed_by", "started_at", "updated_at"])
        job.project.status = Project.Status.RUNNING
        job.project.save(update_fields=["status", "updated_at"])
        if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
            write_project_manifest(job.project)
    samples = [{"sample_id": item.sample_id, "role": item.role, "local_path": item.local_path}
               for item in job.project.samples.all()]
    return JsonResponse({"job": {
        **job_dict(job), "project_id": str(job.project_id), "project_code": job.project.code,
        "patient": {
            "name": job.project.patient.name,
            "patient_no": job.project.patient.patient_no,
            "cloud_username": job.project.patient.metadata.get("cloud_username", ""),
        },
        "samples": samples,
    }})


@require_http_methods(["POST"])
@agent_auth
def agent_job_status(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id, claimed_by=request.compute_node)
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    requested = data.get("status", job.status)
    if job.status == AnalysisJob.Status.CANCEL_REQUESTED and requested in {
        AnalysisJob.Status.RUNNING, AnalysisJob.Status.UPLOADING,
    }:
        return JsonResponse({"ok": True, "cancel_requested": True})
    if job.status == AnalysisJob.Status.PAUSE_REQUESTED and requested == AnalysisJob.Status.RUNNING:
        return JsonResponse({"ok": True, "pause_requested": True})
    allowed = {choice for choice, _ in AnalysisJob.Status.choices}
    if requested not in allowed:
        return JsonResponse({"error": "无效任务状态"}, status=400)
    job.status = requested
    job.progress_step = str(data.get("progress_step", job.progress_step))[:32]
    job.progress_percent = max(0, min(100, int(data.get("progress_percent", job.progress_percent))))
    job.message = str(data.get("message", job.message))[-5000:]
    if data.get("resume_from_step") is not None:
        checkpoint = str(data["resume_from_step"])[:32]
        if checkpoint and not re.fullmatch(
            r"(normal|tumor|somatic):(?:[1-9][0-9]*[a-z]?)", checkpoint
        ):
            return JsonResponse({"error": "无效续跑检查点"}, status=400)
        job.resume_from_step = checkpoint
    step_code = job.progress_step
    if step_code:
        step_status = data.get("step_status")
        if step_status in {value for value, _ in JobStep.Status.choices}:
            step, _ = JobStep.objects.get_or_create(
                job=job, step_code=step_code,
                defaults={
                    "name": str(data.get("step_name", ""))[:160],
                    "sequence": int(data.get("step_sequence", 0) or 0),
                },
            )
            step.status = step_status
            if step_status == JobStep.Status.RUNNING and not step.started_at:
                step.started_at = timezone.now()
            if step_status in {
                JobStep.Status.SUCCEEDED, JobStep.Status.FAILED,
                JobStep.Status.CANCELED, JobStep.Status.SKIPPED,
            }:
                step.finished_at = timezone.now()
            if data.get("exit_code") is not None:
                step.exit_code = int(data["exit_code"])
            step.error_summary = str(data.get("error_summary", step.error_summary))[-5000:]
            step.save()
    if requested in (AnalysisJob.Status.SUCCEEDED, AnalysisJob.Status.FAILED, AnalysisJob.Status.CANCELED):
        job.finished_at = timezone.now()
    job.save()
    if requested == AnalysisJob.Status.RUNNING and job.project.status != Project.Status.RUNNING:
        job.project.status = Project.Status.RUNNING
        job.project.save(update_fields=["status", "updated_at"])
    elif requested == AnalysisJob.Status.FAILED:
        job.project.status = Project.Status.FAILED
        job.project.save(update_fields=["status", "updated_at"])
    if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
        write_project_manifest(job.project)
    return JsonResponse({
        "ok": True,
        "cancel_requested": requested == AnalysisJob.Status.CANCEL_REQUESTED,
        "pause_requested": requested == AnalysisJob.Status.PAUSE_REQUESTED,
    })


@require_http_methods(["POST"])
@agent_auth
def agent_job_logs(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id, claimed_by=request.compute_node)
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    chunks = data.get("chunks", [])
    if not isinstance(chunks, list) or len(chunks) > 500:
        return JsonResponse({"error": "chunks必须是最多500条的列表"}, status=400)
    existing = set(job.log_chunks.filter(
        sequence__in=[int(item.get("sequence", 0)) for item in chunks]
    ).values_list("sequence", flat=True))
    valid_streams = {value for value, _ in JobLogChunk.Stream.choices}
    to_create = []
    for item in chunks:
        sequence = int(item.get("sequence", 0))
        if sequence <= 0 or sequence in existing:
            continue
        stream = item.get("stream", JobLogChunk.Stream.STDOUT)
        if stream not in valid_streams:
            stream = JobLogChunk.Stream.SYSTEM
        to_create.append(JobLogChunk(
            job=job, sequence=sequence,
            step_code=str(item.get("step_code", ""))[:32],
            stream=stream, text=str(item.get("text", ""))[:20000],
        ))
    JobLogChunk.objects.bulk_create(to_create, ignore_conflicts=True)
    by_step = {}
    for chunk in to_create:
        if chunk.step_code:
            by_step.setdefault(chunk.step_code, {}).setdefault(chunk.stream, []).append(chunk.text)
    for step_code, streams in by_step.items():
        step, _ = JobStep.objects.get_or_create(job=job, step_code=step_code)
        if streams.get(JobLogChunk.Stream.STDOUT):
            step.stdout_tail = (
                step.stdout_tail + "\n" + "\n".join(streams[JobLogChunk.Stream.STDOUT])
            )[-20000:]
        if streams.get(JobLogChunk.Stream.STDERR):
            step.stderr_tail = (
                step.stderr_tail + "\n" + "\n".join(streams[JobLogChunk.Stream.STDERR])
            )[-20000:]
        step.save(update_fields=["stdout_tail", "stderr_tail", "updated_at"])
    return JsonResponse({
        "ok": True, "accepted": len(to_create),
        "cancel_requested": job.status == AnalysisJob.Status.CANCEL_REQUESTED,
        "pause_requested": job.status == AnalysisJob.Status.PAUSE_REQUESTED,
    })


@require_http_methods(["POST"])
@agent_auth
def agent_job_result(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id, claimed_by=request.compute_node)
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    variants = data.get("variants", [])
    with transaction.atomic():
        Variant.objects.filter(project=job.project, revision=job.revision).delete()
        Variant.objects.bulk_create([Variant(
            project=job.project, revision=job.revision,
            pair_id=row.get("pair_id", ""), tumor_sample=row.get("tumor_sample", ""),
            normal_sample=row.get("normal_sample", ""),
            chrom=row["chrom"], pos=int(row["pos"]), ref=row["ref"], alt=row["alt"],
            gene=row.get("gene", ""), consequence=row.get("consequence", ""),
            variant_type=row.get("variant_type", ""), transcript=row.get("transcript", ""),
            exon=row.get("exon", ""),
            hgvsc=row.get("hgvsc", ""), hgvsp=row.get("hgvsp", ""),
            tumor_dp=row.get("tumor_dp"), tumor_alt_reads=row.get("tumor_alt_reads"), tumor_af=row.get("tumor_af"),
            normal_dp=row.get("normal_dp"), normal_alt_reads=row.get("normal_alt_reads"), normal_af=row.get("normal_af"),
            tlod=row.get("tlod"), population_af=row.get("population_af"),
            clinical_summary=row.get("clinical_summary", ""),
            module_source=row.get("module_source", ""),
            reportable=bool(row.get("reportable", True)), extra=row.get("extra", {}),
        ) for row in variants])
        is_smoke = job.parameters.get("workflow_type") == "fastq_smoke"
        result_summary = data.get("result_summary", {})
        if isinstance(result_summary, dict):
            job.parameters = {**job.parameters, "result_summary": result_summary}
        job.status = (
            AnalysisJob.Status.SUCCEEDED if is_smoke
            else AnalysisJob.Status.ANALYST_REVIEW
        )
        job.progress_percent = 100
        job.progress_step = "complete"
        job.message = str(data.get(
            "message",
            "FASTQ 连通测试完成" if is_smoke else job.message,
        ))[-5000:]
        job.finished_at = timezone.now()
        job.save(update_fields=[
            "status", "progress_percent", "progress_step", "message",
            "finished_at", "parameters", "updated_at",
        ])
        project = job.project
        project.current_revision = job.revision
        project.status = (
            Project.Status.PUBLISHED if is_smoke
            else Project.Status.ANALYST_REVIEW
        )
        project.analyst_reviewed_by = None
        project.admin_reviewed_by = None
        project.save(update_fields=["current_revision", "status", "analyst_reviewed_by", "admin_reviewed_by", "updated_at"])
        if settings.WES_ENFORCE_PROJECT_FILESYSTEM:
            write_project_manifest(project)
    return JsonResponse({"ok": True, "variant_count": len(variants)})


@require_http_methods(["POST"])
@agent_auth
def agent_upload(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id, claimed_by=request.compute_node)
    uploaded = request.FILES.get("file")
    kind = request.POST.get("kind", "")
    pair_id = request.POST.get("pair_id", "")[:180]
    sample_id = request.POST.get("sample_id", "")[:180]
    valid_kinds = {choice for choice, _ in Artifact.Kind.choices}
    if uploaded is None or kind not in valid_kinds:
        return JsonResponse({"error": "需要有效的file和kind"}, status=400)
    digest = hashlib.sha256()
    for chunk in uploaded.chunks():
        digest.update(chunk)
    uploaded.seek(0)
    artifact, _ = Artifact.objects.update_or_create(
        project=job.project, revision=job.revision, kind=kind, pair_id=pair_id, sample_id=sample_id,
        defaults={"file": uploaded, "sha256": digest.hexdigest(), "size": uploaded.size},
    )
    return JsonResponse({"id": str(artifact.id), "kind": artifact.kind}, status=201)


@require_http_methods(["POST"])
@agent_auth
def agent_artifact_metadata(request, job_id):
    job = get_object_or_404(AnalysisJob, id=job_id, claimed_by=request.compute_node)
    try:
        data = body_json(request)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    kind = str(data.get("kind", ""))
    if kind not in METADATA_ONLY_KINDS:
        return JsonResponse({"error": "该文件类型不允许仅登记元数据"}, status=400)
    source_path = str(data.get("source_path", ""))[:2048]
    if not source_path:
        return JsonResponse({"error": "缺少source_path"}, status=400)
    artifact, _ = Artifact.objects.update_or_create(
        project=job.project,
        revision=job.revision,
        kind=kind,
        pair_id=str(data.get("pair_id", ""))[:180],
        sample_id=str(data.get("sample_id", ""))[:180],
        defaults={
            "file": "",
            "source_path": source_path,
            "storage_scope": "node_local",
            "sha256": str(data.get("sha256", ""))[:64],
            "size": max(0, int(data.get("size", 0) or 0)),
        },
    )
    return JsonResponse({"id": str(artifact.id), "kind": artifact.kind}, status=201)


@require_http_methods(["POST"])
@api_login_required
def artifact_access_url(request, artifact_id):
    artifact = get_object_or_404(Artifact.objects.select_related("project"), id=artifact_id)
    project_for_user(request.user, artifact.project_id)
    if request.content_type == "application/json":
        try:
            data = body_json(request)
        except ValueError as exc:
            return JsonResponse({"error": str(exc)}, status=400)
    else:
        data = {}
    download = bool(data.get("download", False))
    if artifact.kind in METADATA_ONLY_KINDS or not artifact.file:
        return JsonResponse({
            "error": "该文件仅登记元数据，不允许通过网页查看或下载",
        }, status=403)
    if download and not is_staff_role(request.user):
        return JsonResponse({"error": "外部用户只能在线查看，不能下载文件"}, status=403)
    token = signing.dumps({
        "artifact": str(artifact.id),
        "user": request.user.id,
        "download": download,
    }, salt="wes-artifact")
    audit(request, "artifact.access_url", artifact.project, {
        "artifact": str(artifact.id), "kind": artifact.kind, "download": download,
    })
    return JsonResponse({
        "url": request.build_absolute_uri(reverse("artifact-content", args=[artifact.id])) + f"?token={token}",
        "expires_in": settings.WES_ARTIFACT_URL_TTL_SECONDS,
    })


def file_chunks(handle, start, length, chunk_size=1024 * 1024):
    handle.seek(start)
    remaining = length
    try:
        while remaining > 0:
            data = handle.read(min(chunk_size, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data
    finally:
        handle.close()


@require_http_methods(["GET", "HEAD"])
def artifact_content(request, artifact_id):
    try:
        payload = signing.loads(
            request.GET.get("token", ""), salt="wes-artifact",
            max_age=settings.WES_ARTIFACT_URL_TTL_SECONDS,
        )
    except signing.BadSignature:
        return JsonResponse({"error": "链接无效或已过期"}, status=403)
    if payload.get("artifact") != str(artifact_id):
        return JsonResponse({"error": "链接与文件不匹配"}, status=403)
    artifact = get_object_or_404(Artifact, id=artifact_id)
    if artifact.kind in METADATA_ONLY_KINDS or not artifact.file:
        return JsonResponse({"error": "该文件仅登记元数据"}, status=403)
    path = artifact.file.path
    size = os.path.getsize(path)
    download = bool(payload.get("download"))
    content_type = artifact_content_type(path, download=download)
    range_header = request.headers.get("Range", "")
    if not range_header:
        response = FileResponse(open(path, "rb"), content_type=content_type)
        response["Content-Length"] = size
        response["Accept-Ranges"] = "bytes"
        disposition = "attachment" if download else "inline"
        response["Content-Disposition"] = (
            f"{disposition}; filename*=UTF-8''{quote(os.path.basename(path))}"
        )
        return response
    try:
        units, value = range_header.split("=", 1)
        start_text, end_text = value.split("-", 1)
        if units != "bytes" or "," in value:
            raise ValueError
        start = int(start_text) if start_text else 0
        end = min(int(end_text) if end_text else size - 1, size - 1)
        if start < 0 or end < start or start >= size:
            raise ValueError
    except ValueError:
        response = JsonResponse({"error": "无效Range"}, status=416)
        response["Content-Range"] = f"bytes */{size}"
        return response
    response = StreamingHttpResponse(file_chunks(open(path, "rb"), start, end - start + 1), status=206, content_type=content_type)
    response["Content-Range"] = f"bytes {start}-{end}/{size}"
    response["Content-Length"] = end - start + 1
    response["Accept-Ranges"] = "bytes"
    disposition = "attachment" if download else "inline"
    response["Content-Disposition"] = (
        f"{disposition}; filename*=UTF-8''{quote(os.path.basename(path))}"
    )
    return response
