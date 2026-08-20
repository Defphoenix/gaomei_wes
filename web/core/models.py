import uuid
from datetime import timedelta
from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class UserRole(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "管理员"
        ANALYST = "analyst", "生信分析员"
        REVIEWER = "reviewer", "审核员"
        CLIENT = "client", "客户"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="wes_role")
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.CLIENT)


class Patient(models.Model):
    name = models.CharField(max_length=80, db_index=True)
    patient_no = models.CharField(max_length=80, unique=True, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.patient_no} {self.name}"


class Project(models.Model):
    class Origin(models.TextChoices):
        LOCAL = "local", "本地创建"
        CLOUD = "cloud", "云端创建"

    class Status(models.TextChoices):
        DRAFT = "draft", "草稿"
        PENDING = "pending", "待审核"
        APPROVED = "approved", "待运行"
        RUNNING = "running", "分析中"
        ANALYST_REVIEW = "analyst_review", "分析员审核"
        ADMIN_REVIEW = "admin_review", "管理员审核"
        PUBLISHED = "published", "已发布"
        FAILED = "failed", "失败"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=80, unique=True, db_index=True)
    name = models.CharField(max_length=160)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="projects")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT)
    origin = models.CharField(max_length=12, choices=Origin.choices, default=Origin.LOCAL)
    current_revision = models.PositiveIntegerField(default=0)
    sync_version = models.PositiveIntegerField(default=1)
    sync_status = models.CharField(max_length=24, default="local_only")
    archived_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="created_wes_projects")
    analyst_reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="analyst_reviewed_projects")
    admin_reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="admin_reviewed_projects")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


def default_access_expiry():
    return timezone.now() + timedelta(days=30)


class ProjectAccess(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="access_entries")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="wes_project_access")
    can_download_report = models.BooleanField(default=True)
    expires_at = models.DateTimeField(default=default_access_expiry)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("project", "user"), name="unique_project_user_access")]


class Sample(models.Model):
    class Role(models.TextChoices):
        NORMAL = "normal", "正常"
        TUMOR = "tumor", "肿瘤"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="samples")
    sample_id = models.CharField(max_length=80, db_index=True)
    role = models.CharField(max_length=12, choices=Role.choices)
    local_path = models.CharField(max_length=1024)
    received_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("project", "sample_id"), name="unique_project_sample")]


class ComputeNode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    token_hash = models.CharField(max_length=128)
    platform = models.CharField(max_length=120, blank=True)
    capabilities = models.JSONField(default=dict, blank=True)
    last_status = models.JSONField(default=dict, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    enabled = models.BooleanField(default=True)


class AnalysisJob(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "待审核"
        QUEUED = "queued", "排队中"
        CLAIMED = "claimed", "已领取"
        RUNNING = "running", "运行中"
        UPLOADING = "uploading", "保存结果"
        ANALYST_REVIEW = "analyst_review", "分析员审核"
        SUCCEEDED = "succeeded", "完成"
        FAILED = "failed", "失败"
        CANCEL_REQUESTED = "cancel_requested", "请求取消"
        PAUSE_REQUESTED = "pause_requested", "请求暂停"
        PAUSED = "paused", "已暂停"
        CANCELED = "canceled", "已取消"
        ARCHIVED = "archived", "已归档"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="jobs")
    revision = models.PositiveIntegerField()
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.SUBMITTED)
    parameters = models.JSONField(default=dict)
    config_snapshot = models.TextField(blank=True)
    config_sha256 = models.CharField(max_length=64, blank=True)
    pipeline_version = models.CharField(max_length=80, blank=True)
    resume_from_step = models.CharField(max_length=32, blank=True)
    rerun_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="reruns"
    )
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="approved_wes_jobs")
    claimed_by = models.ForeignKey(ComputeNode, null=True, blank=True, on_delete=models.SET_NULL, related_name="jobs")
    target_node = models.CharField(max_length=100, blank=True, db_index=True)
    progress_step = models.CharField(max_length=32, blank=True)
    progress_percent = models.PositiveSmallIntegerField(default=0)
    message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("project", "revision"), name="unique_project_revision_job")]


class Variant(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="variants")
    revision = models.PositiveIntegerField()
    pair_id = models.CharField(max_length=180, blank=True, db_index=True)
    tumor_sample = models.CharField(max_length=80, blank=True)
    normal_sample = models.CharField(max_length=80, blank=True)
    chrom = models.CharField(max_length=32)
    pos = models.PositiveBigIntegerField()
    ref = models.CharField(max_length=500)
    alt = models.CharField(max_length=500)
    gene = models.CharField(max_length=80, blank=True, db_index=True)
    variant_type = models.CharField(max_length=32, blank=True, db_index=True)
    transcript = models.CharField(max_length=120, blank=True)
    exon = models.CharField(max_length=80, blank=True)
    consequence = models.CharField(max_length=160, blank=True)
    hgvsc = models.CharField(max_length=300, blank=True)
    hgvsp = models.CharField(max_length=300, blank=True)
    tumor_dp = models.IntegerField(null=True, blank=True)
    tumor_alt_reads = models.IntegerField(null=True, blank=True)
    tumor_af = models.FloatField(null=True, blank=True)
    normal_dp = models.IntegerField(null=True, blank=True)
    normal_alt_reads = models.IntegerField(null=True, blank=True)
    normal_af = models.FloatField(null=True, blank=True)
    tlod = models.FloatField(null=True, blank=True)
    population_af = models.FloatField(null=True, blank=True)
    clinical_summary = models.TextField(blank=True)
    module_source = models.CharField(max_length=80, blank=True)
    reportable = models.BooleanField(default=True)
    review_status = models.CharField(max_length=24, default="pending")
    review_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_wes_variants"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    extra = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("project", "revision", "pair_id", "chrom", "pos", "ref", "alt"), name="unique_revision_variant")]
        ordering = ("chrom", "pos")


def artifact_upload_path(instance, filename):
    return f"projects/{instance.project.code}/r{instance.revision}/{instance.kind}/{filename}"


class Artifact(models.Model):
    class Kind(models.TextChoices):
        FASTQ_R1 = "fastq_r1", "FASTQ R1（仅元数据）"
        FASTQ_R2 = "fastq_r2", "FASTQ R2（仅元数据）"
        FASTQ_STATS_JSON = "fastq_stats_json", "FASTQ统计 JSON"
        FASTQ_STATS_TSV = "fastq_stats_tsv", "FASTQ统计 TSV"
        REPORT_JSON = "report_json", "报告数据"
        REPORT_PDF = "report_pdf", "PDF报告"
        VARIANTS_TSV = "variants_tsv", "突变总表"
        GERMLINE_REPORT = "germline_report", "胚系遗传报告"
        GERMLINE_CANDIDATES = "germline_candidates", "胚系候选表"
        EDUCATIONAL_REPORT = "educational_report", "遗传特征科普报告"
        EDUCATIONAL_SCORES = "educational_scores", "遗传特征评分表"
        DELIVERY_MANIFEST = "delivery_manifest", "交付清单"
        CONFIG_SNAPSHOT = "config_snapshot", "配置快照"
        TUMOR_BAM = "tumor_bam", "肿瘤小BAM"
        TUMOR_BAI = "tumor_bai", "肿瘤BAM索引"
        NORMAL_BAM = "normal_bam", "正常小BAM"
        NORMAL_BAI = "normal_bai", "正常BAM索引"
        LOG = "log", "运行日志"
        STDOUT_LOG = "stdout_log", "标准输出日志"
        STDERR_LOG = "stderr_log", "标准错误日志"
        OTHER = "other", "其他"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="artifacts")
    revision = models.PositiveIntegerField()
    pair_id = models.CharField(max_length=180, blank=True)
    sample_id = models.CharField(max_length=180, blank=True)
    kind = models.CharField(max_length=32, choices=Kind.choices)
    file = models.FileField(upload_to=artifact_upload_path, blank=True)
    source_path = models.CharField(max_length=2048, blank=True)
    storage_scope = models.CharField(
        max_length=20,
        choices=(("portal", "门户文件区"), ("node_local", "计算节点本地")),
        default="portal",
    )
    sha256 = models.CharField(max_length=64, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("project", "revision", "kind", "pair_id", "sample_id"), name="unique_revision_artifact_kind")]


class AuditLog(models.Model):
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_logs")
    action = models.CharField(max_length=80, db_index=True)
    detail = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)


class AnalysisLink(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="analysis_links")
    previous_project = models.ForeignKey(
        Project, on_delete=models.PROTECT, related_name="linked_from_projects"
    )
    relation_type = models.CharField(max_length=32, default="prior_analysis")
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("project", "previous_project", "relation_type"),
                name="unique_project_analysis_link",
            )
        ]


class JobStep(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "等待"
        RUNNING = "running", "运行中"
        SUCCEEDED = "succeeded", "完成"
        FAILED = "failed", "失败"
        CANCELED = "canceled", "取消"
        SKIPPED = "skipped", "跳过"

    job = models.ForeignKey(AnalysisJob, on_delete=models.CASCADE, related_name="steps")
    step_code = models.CharField(max_length=32)
    name = models.CharField(max_length=160, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    sequence = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    exit_code = models.IntegerField(null=True, blank=True)
    stdout_tail = models.TextField(blank=True)
    stderr_tail = models.TextField(blank=True)
    error_summary = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("job", "step_code"), name="unique_job_step")
        ]
        ordering = ("sequence", "id")


class JobLogChunk(models.Model):
    class Stream(models.TextChoices):
        STDOUT = "stdout", "标准输出"
        STDERR = "stderr", "标准错误"
        SYSTEM = "system", "系统"

    job = models.ForeignKey(AnalysisJob, on_delete=models.CASCADE, related_name="log_chunks")
    step_code = models.CharField(max_length=32, blank=True, db_index=True)
    sequence = models.PositiveBigIntegerField()
    stream = models.CharField(max_length=12, choices=Stream.choices, default=Stream.STDOUT)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("job", "sequence"), name="unique_job_log_sequence")
        ]
        ordering = ("sequence",)
