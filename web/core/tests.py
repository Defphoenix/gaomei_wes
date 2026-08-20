import json
import csv
import io
import tempfile
import uuid
from pathlib import Path

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from .models import (
    AnalysisJob, Artifact, ComputeNode, JobLogChunk, Patient, Project,
    ProjectAccess, Sample, UserRole, Variant,
)


class PortalFlowTests(TestCase):
    def setUp(self):
        self.analyst = User.objects.create_user("analyst", password="pw")
        self.reviewer = User.objects.create_user("reviewer", password="pw")
        self.client_user = User.objects.create_user("client", password="pw")
        UserRole.objects.create(user=self.analyst, role=UserRole.Role.ANALYST)
        UserRole.objects.create(user=self.reviewer, role=UserRole.Role.REVIEWER)
        UserRole.objects.create(user=self.client_user, role=UserRole.Role.CLIENT)
        patient = Patient.objects.create(name="张某", patient_no="P001")
        self.project = Project.objects.create(code="CASE-001", name="病例一", patient=patient, created_by=self.analyst)
        Sample.objects.create(project=self.project, sample_id="N01", role=Sample.Role.NORMAL, local_path="/data/N01")
        Sample.objects.create(project=self.project, sample_id="T01", role=Sample.Role.TUMOR, local_path="/data/T01")

    def post_json(self, client, path, data):
        return client.post(path, data=json.dumps(data), content_type="application/json")

    def test_local_frontend_origin_can_log_in_with_csrf_protection(self):
        client = Client(enforce_csrf_checks=True)
        health = client.get("/api/health/", HTTP_ORIGIN="http://127.0.0.1:28080")
        token = health.cookies["csrftoken"].value
        response = client.post(
            "/api/auth/login/",
            data=json.dumps({"username": "analyst", "password": "pw"}),
            content_type="application/json",
            HTTP_ORIGIN="http://127.0.0.1:28080",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "analyst")

    def test_client_project_isolation_and_grant(self):
        client = Client()
        client.force_login(self.client_user)
        self.assertEqual(client.get("/api/projects/").json()["items"], [])
        ProjectAccess.objects.create(project=self.project, user=self.client_user)
        self.assertEqual(len(client.get("/api/projects/").json()["items"]), 1)

    @override_settings(WES_AGENT_BOOTSTRAP_TOKEN="bootstrap")
    def test_approved_job_can_be_claimed_and_result_imported(self):
        analyst_client = Client(); analyst_client.force_login(self.analyst)
        response = self.post_json(analyst_client, f"/api/projects/{self.project.id}/jobs/", {
            "parameters": {"reference_profile": "grch38_wes", "threads": 8}
        })
        self.assertEqual(response.status_code, 201)
        job_id = response.json()["id"]

        register = self.post_json(Client(), "/api/agent/register/", {"name": "node-test"})
        self.assertEqual(register.status_code, 401)
        register = Client().post("/api/agent/register/", data=json.dumps({"name": "node-test"}),
                                 content_type="application/json", HTTP_X_BOOTSTRAP_TOKEN="bootstrap")
        token = register.json()["agent_token"]
        agent = Client(HTTP_X_AGENT_TOKEN=token)
        self.assertIsNone(agent.post("/api/agent/claim/").json()["job"])

        reviewer_client = Client(); reviewer_client.force_login(self.reviewer)
        self.assertEqual(reviewer_client.post(f"/api/jobs/{job_id}/approve/").status_code, 200)
        claimed = agent.post("/api/agent/claim/").json()["job"]
        self.assertEqual(claimed["id"], job_id)
        result = self.post_json(agent, f"/api/agent/jobs/{job_id}/result/", {"variants": [{
            "pair_id": "T01_vs_N01", "tumor_sample": "T01", "normal_sample": "N01",
            "chrom": "chr17", "pos": 7674220, "ref": "C", "alt": "T", "gene": "TP53",
        }]})
        self.assertEqual(result.status_code, 200)
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, Project.Status.ANALYST_REVIEW)
        self.assertEqual(self.project.variants.get().tumor_sample, "T01")

    def test_cancel_request_is_not_overwritten_by_running_update(self):
        node = ComputeNode.objects.create(name="node", token_hash="unused")
        job = AnalysisJob.objects.create(project=self.project, revision=1, status=AnalysisJob.Status.CANCEL_REQUESTED,
                                         claimed_by=node)
        import hashlib
        token = "agent-token"
        node.token_hash = hashlib.sha256(token.encode()).hexdigest(); node.save()
        agent = Client(HTTP_X_AGENT_TOKEN=token)
        response = self.post_json(agent, f"/api/agent/jobs/{job.id}/status/", {"status": "running"})
        self.assertTrue(response.json()["cancel_requested"])
        job.refresh_from_db()
        self.assertEqual(job.status, AnalysisJob.Status.CANCEL_REQUESTED)

    def test_targeted_job_can_only_be_claimed_by_selected_node(self):
        import hashlib
        node_a = ComputeNode.objects.create(
            name="node-a", token_hash=hashlib.sha256(b"token-a").hexdigest(),
            capabilities={"claim_unassigned": False},
        )
        node_b = ComputeNode.objects.create(
            name="node-b", token_hash=hashlib.sha256(b"token-b").hexdigest(),
            capabilities={"claim_unassigned": False},
        )
        job = AnalysisJob.objects.create(
            project=self.project, revision=1, status=AnalysisJob.Status.QUEUED,
            target_node=node_b.name,
        )
        agent_a = Client(HTTP_X_AGENT_TOKEN="token-a")
        agent_b = Client(HTTP_X_AGENT_TOKEN="token-b")
        self.assertIsNone(agent_a.post("/api/agent/claim/").json()["job"])
        claimed = agent_b.post("/api/agent/claim/").json()["job"]
        self.assertEqual(claimed["id"], str(job.id))

    def test_config_snapshot_is_validated_and_hashed(self):
        client = Client(); client.force_login(self.analyst)
        invalid = self.post_json(client, f"/api/projects/{self.project.id}/jobs/", {
            "parameters": {}, "config_snapshot": "EVIL_COMMAND=$(touch /tmp/no)\n",
        })
        self.assertEqual(invalid.status_code, 400)
        valid = self.post_json(client, f"/api/projects/{self.project.id}/jobs/", {
            "parameters": {"threads": 12, "min_tumor_af": 0.02, "min_tlod": 6.3},
            "config_snapshot": 'BWA_THREADS="12"\nRUN_BQSR="true"\n',
        })
        self.assertEqual(valid.status_code, 201)
        job = AnalysisJob.objects.get(id=valid.json()["id"])
        self.assertIn('RUN_BQSR="true"', job.config_snapshot)
        self.assertEqual(len(job.config_sha256), 64)

    def test_log_chunks_pause_rerun_and_archive(self):
        import hashlib
        node = ComputeNode.objects.create(
            name="node-log", token_hash=hashlib.sha256(b"agent-token").hexdigest()
        )
        job = AnalysisJob.objects.create(
            project=self.project, revision=1, status=AnalysisJob.Status.RUNNING,
            claimed_by=node,
        )
        agent = Client(HTTP_X_AGENT_TOKEN="agent-token")
        response = self.post_json(agent, f"/api/agent/jobs/{job.id}/logs/", {"chunks": [
            {"sequence": 1, "step_code": "7c", "stream": "stdout", "text": "VEP start"},
            {"sequence": 2, "step_code": "7c", "stream": "stderr", "text": "warning"},
        ]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(JobLogChunk.objects.filter(job=job).count(), 2)
        analyst = Client(); analyst.force_login(self.analyst)
        self.assertEqual(analyst.post(f"/api/jobs/{job.id}/pause/").status_code, 200)
        job.refresh_from_db()
        self.assertEqual(job.status, AnalysisJob.Status.PAUSE_REQUESTED)
        job.status = AnalysisJob.Status.FAILED
        job.save()
        rerun = self.post_json(analyst, f"/api/jobs/{job.id}/rerun/", {})
        self.assertEqual(rerun.status_code, 201)
        rerun_job = AnalysisJob.objects.get(id=rerun.json()["id"])
        rerun_job.status = AnalysisJob.Status.CANCELED
        rerun_job.save()
        archived = analyst.post(f"/api/jobs/{rerun_job.id}/archive/")
        self.assertEqual(archived.status_code, 200)
        rerun_job.refresh_from_db()
        self.assertEqual(rerun_job.status, AnalysisJob.Status.ARCHIVED)

    def test_report_only_returns_current_reportable_variants(self):
        self.project.current_revision = 2
        self.project.save()
        Variant.objects.create(
            project=self.project, revision=1, pair_id="old", chrom="chr1", pos=1,
            ref="A", alt="T", gene="OLD", reportable=True,
        )
        Variant.objects.create(
            project=self.project, revision=2, pair_id="new", chrom="chr2", pos=2,
            ref="G", alt="C", gene="NEW", reportable=True,
        )
        Variant.objects.create(
            project=self.project, revision=2, pair_id="new", chrom="chr3", pos=3,
            ref="A", alt="C", gene="FILTERED", reportable=False,
        )
        client = Client(); client.force_login(self.analyst)
        report = client.get(f"/api/projects/{self.project.id}/report/")
        self.assertEqual(report.status_code, 200)
        self.assertEqual([row["gene"] for row in report.json()["variants"]], ["NEW"])

    def test_fastq_smoke_job_is_created_and_queued(self):
        ComputeNode.objects.create(name="local-test-node", token_hash="unused")
        client = Client()
        client.force_login(self.analyst)
        response = self.post_json(client, "/api/jobs/fastq-smoke/", {
            "read_pairs": 100, "read_length": 100, "seed": 7,
            "target_node": "local-test-node",
        })
        self.assertEqual(response.status_code, 201)
        job = AnalysisJob.objects.get(id=response.json()["id"])
        self.assertEqual(job.status, AnalysisJob.Status.QUEUED)
        self.assertEqual(job.parameters["workflow_type"], "fastq_smoke")
        self.assertEqual(job.target_node, "local-test-node")
        self.assertEqual(job.project.samples.get().local_path.split(":", 1)[0], "generated")

    def test_clear_test_data_keeps_non_test_projects_and_users(self):
        demo_patient = Patient.objects.create(
            name="演示患者", patient_no="P-DEMO-CLEAR", metadata={"demo": True}
        )
        demo = Project.objects.create(
            code="WES-DEMO-CLEAR", name="演示",
            patient=demo_patient, created_by=self.analyst,
        )
        AnalysisJob.objects.create(
            project=demo,
            revision=1,
            status=AnalysisJob.Status.SUCCEEDED,
        )
        call_command("clear_portal_test_data", "--confirm")
        self.assertFalse(Project.objects.filter(id=demo.id).exists())
        self.assertFalse(AnalysisJob.objects.filter(project_id=demo.id).exists())
        self.assertFalse(Patient.objects.filter(id=demo_patient.id).exists())
        self.assertTrue(Project.objects.filter(id=self.project.id).exists())
        self.assertTrue(User.objects.filter(id=self.analyst.id).exists())

    @override_settings(WES_AGENT_BOOTSTRAP_TOKEN="bootstrap")
    def test_fastq_smoke_result_finishes_without_review_stage(self):
        client = Client()
        client.force_login(self.analyst)
        created = self.post_json(client, "/api/jobs/fastq-smoke/", {
            "read_pairs": 10, "read_length": 50, "target_node": "smoke-node",
        })
        self.assertEqual(created.status_code, 400)
        registration = Client().post(
            "/api/agent/register/",
            data=json.dumps({"name": "smoke-node"}),
            content_type="application/json",
            HTTP_X_BOOTSTRAP_TOKEN="bootstrap",
        ).json()
        created = self.post_json(client, "/api/jobs/fastq-smoke/", {
            "read_pairs": 10, "read_length": 50, "target_node": "smoke-node",
        }).json()
        agent = Client(HTTP_X_AGENT_TOKEN=registration["agent_token"])
        claimed = agent.post("/api/agent/claim/").json()["job"]
        result = self.post_json(agent, f"/api/agent/jobs/{claimed['id']}/result/", {
            "variants": [], "message": "FASTQ测试完成",
        })
        self.assertEqual(result.status_code, 200)
        job = AnalysisJob.objects.get(id=created["id"])
        self.assertEqual(job.status, AnalysisJob.Status.SUCCEEDED)
        self.assertEqual(job.project.status, Project.Status.PUBLISHED)
        self.assertEqual(job.message, "FASTQ测试完成")


class ArtifactRangeTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = override_settings(MEDIA_ROOT=self.temp.name, WES_ARTIFACT_URL_TTL_SECONDS=600)
        self.settings.enable()
        self.user = User.objects.create_user("analyst", password="pw")
        UserRole.objects.create(user=self.user, role=UserRole.Role.ANALYST)
        self.client_user = User.objects.create_user("external-client", password="pw")
        UserRole.objects.create(user=self.client_user, role=UserRole.Role.CLIENT)
        patient = Patient.objects.create(name="李某", patient_no="P002")
        self.project = Project.objects.create(code="CASE-002", name="病例二", patient=patient,
                                              created_by=self.user, current_revision=1)
        self.artifact = Artifact(project=self.project, revision=1, kind=Artifact.Kind.TUMOR_BAM,
                                 sample_id="T02", size=10)
        self.artifact.file.save("tiny.bam", ContentFile(b"0123456789"), save=True)
        ProjectAccess.objects.create(project=self.project, user=self.client_user)

    def tearDown(self):
        self.settings.disable(); self.temp.cleanup()

    def test_signed_artifact_supports_range(self):
        client = Client(); client.force_login(self.user)
        access = client.post(f"/api/artifacts/{self.artifact.id}/access/").json()
        from urllib.parse import urlsplit
        target = urlsplit(access["url"]).path + "?" + urlsplit(access["url"]).query
        response = client.get(target, HTTP_RANGE="bytes=2-5")
        self.assertEqual(response.status_code, 206)
        self.assertEqual(b"".join(response.streaming_content), b"2345")
        self.assertEqual(response["Content-Range"], "bytes 2-5/10")

    def test_artifact_download_sets_attachment_disposition(self):
        client = Client()
        client.force_login(self.user)
        access = client.post(
            f"/api/artifacts/{self.artifact.id}/access/",
            data=json.dumps({"download": True}),
            content_type="application/json",
        ).json()
        from urllib.parse import urlsplit
        target = urlsplit(access["url"]).path + "?" + urlsplit(access["url"]).query
        response = client.get(target)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))

    def test_external_client_can_view_but_cannot_download(self):
        client = Client()
        client.force_login(self.client_user)
        view = client.post(
            f"/api/artifacts/{self.artifact.id}/access/",
            data=json.dumps({"download": False}),
            content_type="application/json",
        )
        self.assertEqual(view.status_code, 200)
        download = client.post(
            f"/api/artifacts/{self.artifact.id}/access/",
            data=json.dumps({"download": True}),
            content_type="application/json",
        )
        self.assertEqual(download.status_code, 403)
        report = client.get(f"/api/projects/{self.project.id}/report/")
        report_artifact = report.json()["artifacts"][0]
        self.assertTrue(report_artifact["can_view"])
        self.assertFalse(report_artifact["can_download"])

    def test_fastq_is_metadata_only_for_every_role(self):
        fastq = Artifact.objects.create(
            project=self.project,
            revision=1,
            kind=Artifact.Kind.FASTQ_R1,
            source_path="/data/case_R1.fastq.gz",
            storage_scope="node_local",
            size=123456,
        )
        client = Client()
        client.force_login(self.user)
        response = client.post(
            f"/api/artifacts/{fastq.id}/access/",
            data=json.dumps({"download": False}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)


class FilesystemProjectTests(TestCase):
    def test_project_manifest_visibility_and_local_delete_preserve_fastq_source(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as source:
            source_path = Path(source)
            (source_path / "sample_R1.fastq.gz").write_bytes(b"fastq")
            admin = User.objects.create_superuser("local-admin", password="pw")
            client = Client(); client.force_login(admin)
            with override_settings(
                WES_PROJECT_ROOT=Path(root), WES_ENFORCE_PROJECT_FILESYSTEM=True,
            ):
                response = client.post(
                    "/api/projects/",
                    data=json.dumps({
                        "code": "GM-FS-001", "name": "filesystem project",
                        "patient_name": "测试", "patient_no": "P-FS-001",
                        "normal_sample": {"sample_id": "N01", "local_path": source},
                        "tumor_samples": [{"sample_id": "T01", "local_path": source}],
                    }),
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, 201)
                project_id = response.json()["id"]
                project_dir = Path(root) / "projects" / "GM-FS-001"
                self.assertTrue((project_dir / "project.json").is_file())
                self.assertEqual(len(client.get("/api/projects/").json()["items"]), 1)
                submitted = client.post(
                    f"/api/projects/{project_id}/jobs/",
                    data=json.dumps({"parameters": {"threads": 4}}),
                    content_type="application/json",
                )
                self.assertEqual(submitted.status_code, 201)
                manifest = json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["latest_job"]["revision"], 1)
                self.assertEqual(manifest["latest_job"]["status"], AnalysisJob.Status.SUBMITTED)
                AnalysisJob.objects.filter(id=submitted.json()["id"]).update(
                    status=AnalysisJob.Status.FAILED
                )
                deleted = client.delete(
                    f"/api/projects/{project_id}/delete/",
                    data=json.dumps({"confirmation": "GM-FS-001"}),
                    content_type="application/json",
                )
                self.assertEqual(deleted.status_code, 200)
                self.assertFalse(project_dir.exists())
                self.assertTrue((source_path / "sample_R1.fastq.gz").exists())
                self.assertEqual(client.get("/api/projects/").json()["items"], [])

    def test_csv_validate_and_cloud_agent_project_lifecycle(self):
        import hashlib
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as source:
            source_path = Path(source)
            (source_path / "pair_R1.fastq.gz").write_bytes(b"fastq")
            admin = User.objects.create_superuser("sync-admin", password="pw")
            node = ComputeNode.objects.create(
                name="node9-wes-executor",
                token_hash=hashlib.sha256(b"agent-token").hexdigest(),
                capabilities={"service_user": admin.username},
            )
            browser = Client(); browser.force_login(admin)
            csv_buffer = io.StringIO()
            fields = [
                "project_code", "project_name", "patient_no", "patient_name",
                "tumor_sample_id", "tumor_fastq_dir", "normal_sample_id", "normal_fastq_dir",
            ]
            writer = csv.DictWriter(csv_buffer, fieldnames=fields)
            writer.writeheader()
            writer.writerow({
                "project_code": "GM-CSV-001", "project_name": "CSV项目",
                "patient_no": "p-csv-001", "patient_name": "CSV患者",
                "tumor_sample_id": "T01", "tumor_fastq_dir": source,
                "normal_sample_id": "N01", "normal_fastq_dir": source,
            })
            with override_settings(
                WES_PROJECT_ROOT=Path(root), WES_ENFORCE_PROJECT_FILESYSTEM=True,
                WES_ALLOWED_DATA_ROOTS=[source],
            ):
                upload = ContentFile(csv_buffer.getvalue().encode("utf-8"), name="projects.csv")
                validated = browser.post(
                    "/api/projects/import/", {"file": upload, "validate_only": "true"},
                )
                self.assertEqual(validated.status_code, 200)
                self.assertEqual(validated.json()["success"], 1)
                self.assertFalse(Project.objects.filter(code="GM-CSV-001").exists())

                project_id = uuid.uuid4()
                agent = Client(HTTP_X_AGENT_TOKEN="agent-token")
                created = agent.post(
                    "/api/agent/projects/upsert/",
                    data=json.dumps({
                        "project_uuid": str(project_id), "project_code": "GM-CLOUD-AGENT-001",
                        "project_name": "云端同步项目", "patient_no": "P-AGENT-001",
                        "patient_name": "同步患者", "samples": [
                            {"sample_id": "N02", "role": "normal", "local_path": source},
                            {"sample_id": "T02", "role": "tumor", "local_path": source},
                        ],
                    }), content_type="application/json",
                )
                self.assertEqual(created.status_code, 201)
                self.assertTrue((Path(root) / "projects" / "GM-CLOUD-AGENT-001" / "project.json").is_file())
                snapshot = agent.get("/api/agent/projects/snapshot/").json()
                self.assertEqual([item["project_code"] for item in snapshot["projects"]], ["GM-CLOUD-AGENT-001"])
                run = agent.post(
                    f"/api/agent/projects/{project_id}/run/",
                    data=json.dumps({"parameters": {"threads": 2}}), content_type="application/json",
                )
                self.assertEqual(run.status_code, 201)
                self.assertEqual(AnalysisJob.objects.get(id=run.json()["id"]).status, AnalysisJob.Status.QUEUED)
                job = AnalysisJob.objects.get(id=run.json()["id"])
                JobLogChunk.objects.create(job=job, sequence=1, stream="stdout", text="queued")
                mirrored = agent.get(f"/api/agent/jobs/{job.id}/mirror/?after=0")
                self.assertEqual(mirrored.status_code, 200)
                self.assertEqual(mirrored.json()["next_after"], 1)
                self.assertEqual(mirrored.json()["logs"][0]["text"], "queued")
                canceled = agent.post(
                    f"/api/agent/jobs/{run.json()['id']}/control/",
                    data=json.dumps({"action": "cancel"}), content_type="application/json",
                )
                self.assertEqual(canceled.status_code, 200)
                self.assertEqual(AnalysisJob.objects.get(id=run.json()["id"]).status, AnalysisJob.Status.CANCELED)
                rerun = agent.post(
                    f"/api/agent/projects/{project_id}/run/",
                    data=json.dumps({"parameters": {"threads": 2, "run_hla_typing": False}}),
                    content_type="application/json",
                )
                self.assertEqual(rerun.status_code, 201)
                self.assertEqual(AnalysisJob.objects.get(id=rerun.json()["id"]).revision, 2)
