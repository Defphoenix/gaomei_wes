# WES Pipeline V3：node9 手动验收

## 目录

```text
/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3
```

V3复用以下共享资源，不在代码目录重复保存：

```text
/PUBLIC/gomics/guofenghua/envs/wes
/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data
/PUBLIC/gomics/guofenghua/downloads/database
/PUBLIC/gomics/guofenghua/software/WES_pipline_software
```

## 一键微型FASTQ测试

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_pipeline_v3

RUN_ID="v3_manual_$(date +%Y%m%d_%H%M%S)" \
ONCOTREE_CODE=MEL \
bash scripts/run_node9_v3_smoke_test.sh
```

脚本会隐藏读取OncoKB token。token仅进入当前进程环境，不写入config、日志或结果表。

测试结果默认保存在：

```text
/PUBLIC/gomics/guofenghua/project/wes_v3_smoke_tests/<RUN_ID>
```

成功标志：

```text
Tiny tumor-normal E2E test completed
```

重点验收文件：

```text
validation/tiny_tn_validation.json
validation/oncokb_validation.json
database_validation/annotation_database_hit_validation.json
project/results/demo_pair01_tumor_vs_demo_pair01_normal/annotation/demo_pair01_tumor_vs_demo_pair01_normal.variant_interpretation.tsv
project/results/demo_pair01_tumor_vs_demo_pair01_normal/summary/demo_pair01_tumor_vs_demo_pair01_normal_final_report.txt
```

## 测试范围说明

- 覆盖正常/肿瘤FASTQ预处理、配对Mutect2、VEP、ANNOVAR、人工过滤、OncoKB、新抗原、深度型CNV、Manta、覆盖度、TMB和汇总。
- HLA分型不使用这组微型FASTQ验收，因为模拟reads不覆盖HLA区域。
- MSI需要与捕获BED匹配的位点列表，本测试默认关闭。
- TMB分母是微型测试BED，数值只能验证计算链路，不能解释为临床TMB。
- dbNSFP测试使用从71 GB不可变源文件按索引提取的真实命中记录；完整生产staging仍是独立验收项。
