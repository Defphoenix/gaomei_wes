from django.contrib import admin
from .models import (
    AnalysisJob, AnalysisLink, Artifact, AuditLog, ComputeNode, JobLogChunk,
    JobStep, Patient, Project, ProjectAccess, Sample, UserRole, Variant,
)


for model in (
    UserRole, Patient, Project, ProjectAccess, Sample, ComputeNode, AnalysisJob,
    JobStep, JobLogChunk, AnalysisLink, Variant, Artifact, AuditLog,
):
    admin.site.register(model)
