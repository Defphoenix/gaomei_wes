import shutil
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from core.models import AnalysisJob, AnalysisLink, Artifact, AuditLog, Patient, Project


TEST_PREFIXES = ("WES-DEMO-", "FASTQ-SMOKE-", "TINY-WES-TEST-")


class Command(BaseCommand):
    help = "Delete only known portal demo/smoke projects and their generated files"

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true")
        parser.add_argument("--output-root", type=Path)

    def handle(self, *args, **options):
        if not options["confirm"]:
            raise CommandError("Refusing to delete without --confirm")

        projects = list(
            Project.objects.filter(
                code__startswith=TEST_PREFIXES[0]
            )
        )
        for prefix in TEST_PREFIXES[1:]:
            projects.extend(Project.objects.filter(code__startswith=prefix))
        projects = list({project.id: project for project in projects}.values())
        codes = [project.code for project in projects]

        with transaction.atomic():
            artifacts = Artifact.objects.filter(project__in=projects)
            for artifact in artifacts:
                if artifact.file:
                    artifact.file.delete(save=False)
            AnalysisLink.objects.filter(
                Q(project__in=projects) | Q(previous_project__in=projects)
            ).delete()
            AuditLog.objects.filter(project__in=projects).delete()
            AnalysisJob.objects.filter(project__in=projects).delete()
            Project.objects.filter(id__in=[project.id for project in projects]).delete()
            Patient.objects.filter(projects__isnull=True).filter(
                Q(metadata__demo=True)
                | Q(patient_no__startswith="P-DEMO-")
                | Q(patient_no__startswith="FASTQ-SMOKE-")
                | Q(patient_no__startswith="TINY-WES-TEST-")
            ).delete()

        output_root = options.get("output_root")
        if output_root:
            output_root = output_root.expanduser().resolve()
            if not output_root.is_dir():
                raise CommandError(f"Output root does not exist: {output_root}")
            for code in codes:
                if code.startswith(TEST_PREFIXES):
                    path = (output_root / code).resolve()
                    if path.parent == output_root and path.is_dir():
                        shutil.rmtree(path)

        self.stdout.write(self.style.SUCCESS(
            f"Deleted {len(codes)} test projects: {', '.join(codes) or 'none'}"
        ))
