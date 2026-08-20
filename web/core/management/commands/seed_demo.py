import csv
import hashlib
import io
import json

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import (
    AnalysisJob, Artifact, JobLogChunk, JobStep, Patient, Project, ProjectAccess,
    Sample, UserRole, Variant,
)


DEMO_PASSWORD = "Demo123456!"


class Command(BaseCommand):
    help = "Create local users and several de-identified WES workflow examples"

    def create_users(self):
        users = {}
        for username, role, name in (
            ("admin", UserRole.Role.ADMIN, "系统管理员"),
            ("analyst", UserRole.Role.ANALYST, "生信分析员"),
            ("reviewer", UserRole.Role.REVIEWER, "报告审核员"),
            ("client", UserRole.Role.CLIENT, "演示客户"),
        ):
            user, _ = User.objects.get_or_create(username=username)
            user.first_name = name
            user.set_password(DEMO_PASSWORD)
            user.is_staff = role == UserRole.Role.ADMIN
            user.is_superuser = role == UserRole.Role.ADMIN
            user.save()
            UserRole.objects.update_or_create(user=user, defaults={"role": role})
            users[username] = user
        return users

    @staticmethod
    def config_snapshot(threads=8, min_af=0.02, min_tlod=6.3):
        return (
            "# De-identified demo config\n"
            "REFERENCE_PROFILE=\"grch38_wes\"\n"
            f"THREADS=\"{threads}\"\nMIN_TUMOR_AF=\"{min_af}\"\nMIN_TLOD=\"{min_tlod}\"\n"
        )

    def create_case(self, users, code, patient_no, patient_name, status, progress, variants):
        patient, _ = Patient.objects.update_or_create(
            patient_no=patient_no, defaults={"name": patient_name, "metadata": {"demo": True}}
        )
        project, _ = Project.objects.update_or_create(
            code=code,
            defaults={
                "name": f"{patient_name}配对WES演示项目", "patient": patient,
                "created_by": users["analyst"], "status": status,
                "current_revision": 1 if variants else 0,
                "origin": Project.Origin.LOCAL, "sync_status": "local_only",
            },
        )
        normal_id = f"{code}-N"
        tumor_id = f"{code}-T"
        Sample.objects.update_or_create(
            project=project, sample_id=normal_id,
            defaults={
                "role": Sample.Role.NORMAL, "local_path": f"/demo/fastq/{normal_id}",
                "received_at": timezone.now(), "metadata": {"demo": True},
            },
        )
        Sample.objects.update_or_create(
            project=project, sample_id=tumor_id,
            defaults={
                "role": Sample.Role.TUMOR, "local_path": f"/demo/fastq/{tumor_id}",
                "received_at": timezone.now(), "metadata": {"demo": True},
            },
        )
        config = self.config_snapshot()
        job, _ = AnalysisJob.objects.update_or_create(
            project=project, revision=1,
            defaults={
                "status": (
                    AnalysisJob.Status.ANALYST_REVIEW if variants
                    else AnalysisJob.Status.RUNNING
                ),
                "progress_step": "13" if variants else "7c",
                "progress_percent": progress,
                "message": "等待分析员审核" if variants else "正在执行 VEP 功能注释",
                "parameters": {
                    "reference_profile": "grch38_wes", "threads": 8,
                    "memory_gb": 32, "min_tumor_af": 0.02, "min_tlod": 6.3,
                },
                "config_snapshot": config,
                "config_sha256": hashlib.sha256(config.encode()).hexdigest(),
                "pipeline_version": "server-baseline-2026-07-22",
                "started_at": timezone.now(),
                "finished_at": timezone.now() if variants else None,
            },
        )
        project.variants.filter(revision=1).delete()
        for row in variants:
            Variant.objects.create(
                project=project, revision=1, pair_id=f"{tumor_id}_vs_{normal_id}",
                tumor_sample=tumor_id, normal_sample=normal_id,
                chrom=row["chrom"], pos=row["pos"], ref=row["ref"], alt=row["alt"],
                gene=row["gene"], variant_type=row["variant_type"],
                transcript=row["transcript"], exon=row["exon"],
                consequence=row["consequence"], hgvsc=row["hgvsc"], hgvsp=row["hgvsp"],
                tlod=row["tlod"], tumor_dp=row["tumor_dp"],
                tumor_alt_reads=row["tumor_alt"], tumor_af=row["tumor_af"],
                normal_dp=110, normal_alt_reads=0, normal_af=0.0,
                population_af=row.get("population_af"),
                module_source="somatic_snv_indel", reportable=True,
            )
        job.steps.all().delete()
        job.log_chunks.all().delete()
        steps = ["1", "2", "3", "4", "5", "5b", "5c", "5d", "6", "7", "7c", "7f", "7e", "7d", "13"]
        current_index = steps.index(job.progress_step)
        for index, step_code in enumerate(steps):
            step_status = (
                JobStep.Status.SUCCEEDED if index < current_index
                else JobStep.Status.RUNNING if index == current_index
                else JobStep.Status.PENDING
            )
            JobStep.objects.create(
                job=job, step_code=step_code, sequence=index + 1,
                name={"7c": "VEP 功能注释", "13": "最终汇总"}.get(step_code, f"WES 步骤 {step_code}"),
                status=step_status,
                started_at=timezone.now() if index <= current_index else None,
                finished_at=timezone.now() if index < current_index else None,
                exit_code=0 if index < current_index else None,
            )
        for sequence, text in enumerate((
            "[INFO] 检查输入FASTQ和参考文件",
            "[INFO] 正常样本与肿瘤样本预处理完成",
            f"[STEP] 运行步骤 {job.progress_step}",
            job.message,
        ), 1):
            JobLogChunk.objects.create(
                job=job, sequence=sequence, step_code=job.progress_step,
                stream=JobLogChunk.Stream.STDOUT, text=text,
            )
        if variants:
            payload = {
                "schema_version": "1.0", "project": {"code": code},
                "variants": list(project.variants.filter(revision=1).values(
                    "chrom", "pos", "ref", "alt", "gene", "hgvsc", "hgvsp", "tumor_af"
                )),
            }
            artifact, _ = Artifact.objects.get_or_create(
                project=project, revision=1, kind=Artifact.Kind.REPORT_JSON,
                pair_id=f"{tumor_id}_vs_{normal_id}", sample_id="",
            )
            artifact.file.save(
                f"{code}.report.json",
                ContentFile(json.dumps(payload, ensure_ascii=False, indent=2).encode()),
                save=True,
            )
            artifact.size = artifact.file.size
            artifact.sha256 = hashlib.sha256(artifact.file.read()).hexdigest()
            artifact.save(update_fields=["size", "sha256"])
            output = io.StringIO()
            columns = ["chrom", "pos", "ref", "alt", "gene", "hgvsc", "hgvsp", "tumor_af"]
            writer = csv.DictWriter(output, fieldnames=columns, delimiter="\t")
            writer.writeheader()
            for row in payload["variants"]:
                writer.writerow(row)
            table, _ = Artifact.objects.get_or_create(
                project=project, revision=1, kind=Artifact.Kind.VARIANTS_TSV,
                pair_id=f"{tumor_id}_vs_{normal_id}", sample_id="",
            )
            table.file.save(f"{code}.report_variants.tsv", ContentFile(output.getvalue().encode()), save=True)
            table.size = table.file.size
            table.sha256 = hashlib.sha256(table.file.read()).hexdigest()
            table.save(update_fields=["size", "sha256"])
        ProjectAccess.objects.get_or_create(project=project, user=users["client"])
        return project

    def handle(self, *args, **options):
        users = self.create_users()
        variants = [
            {
                "chrom": "chr17", "pos": 7674220, "ref": "C", "alt": "T",
                "gene": "TP53", "variant_type": "SNV", "transcript": "ENST00000269305",
                "exon": "exon7", "consequence": "missense_variant",
                "hgvsc": "c.743G>A", "hgvsp": "p.Arg248Gln",
                "tlod": 18.4, "tumor_dp": 120, "tumor_alt": 32, "tumor_af": 0.267,
            },
            {
                "chrom": "chr17", "pos": 43071077, "ref": "A", "alt": "AT",
                "gene": "BRCA1", "variant_type": "INDEL", "transcript": "ENST00000357654",
                "exon": "exon2", "consequence": "frameshift_variant",
                "hgvsc": "c.68dup", "hgvsp": "p.Glu23fs",
                "tlod": 14.2, "tumor_dp": 138, "tumor_alt": 25, "tumor_af": 0.181,
            },
            {
                "chrom": "chr17", "pos": 39723962, "ref": "G", "alt": "A",
                "gene": "ERBB2", "variant_type": "SNV", "transcript": "ENST00000269571",
                "exon": "exon20", "consequence": "missense_variant",
                "hgvsc": "c.2329G>T", "hgvsp": "p.Val777Leu",
                "tlod": 11.8, "tumor_dp": 145, "tumor_alt": 16, "tumor_af": 0.110,
            },
        ]
        self.create_case(
            users, "WES-DEMO-001", "P-DEMO-001", "演示患者甲",
            Project.Status.ANALYST_REVIEW, 100, variants,
        )
        self.create_case(
            users, "WES-DEMO-002", "P-DEMO-002", "演示患者乙",
            Project.Status.RUNNING, 58, [],
        )
        self.create_case(
            users, "WES-DEMO-003", "P-DEMO-003", "演示患者丙",
            Project.Status.PUBLISHED, 100, variants[:2],
        )
        self.stdout.write(self.style.SUCCESS(
            f"Demo ready: admin/analyst/reviewer/client, password {DEMO_PASSWORD}"
        ))
