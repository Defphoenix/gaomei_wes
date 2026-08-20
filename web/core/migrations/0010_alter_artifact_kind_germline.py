from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0009_alter_artifact_kind"),
    ]

    operations = [
        migrations.AlterField(
            model_name="artifact",
            name="kind",
            field=models.CharField(
                choices=[
                    ("fastq_r1", "FASTQ R1（仅元数据）"),
                    ("fastq_r2", "FASTQ R2（仅元数据）"),
                    ("fastq_stats_json", "FASTQ统计 JSON"),
                    ("fastq_stats_tsv", "FASTQ统计 TSV"),
                    ("report_json", "报告数据"),
                    ("report_pdf", "PDF报告"),
                    ("variants_tsv", "突变总表"),
                    ("germline_report", "胚系遗传报告"),
                    ("germline_candidates", "胚系候选表"),
                    ("educational_report", "遗传特征科普报告"),
                    ("educational_scores", "遗传特征评分表"),
                    ("delivery_manifest", "交付清单"),
                    ("config_snapshot", "配置快照"),
                    ("tumor_bam", "肿瘤小BAM"),
                    ("tumor_bai", "肿瘤BAM索引"),
                    ("normal_bam", "正常小BAM"),
                    ("normal_bai", "正常BAM索引"),
                    ("log", "运行日志"),
                    ("stdout_log", "标准输出日志"),
                    ("stderr_log", "标准错误日志"),
                    ("other", "其他"),
                ],
                max_length=32,
            ),
        ),
    ]
