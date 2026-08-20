# 注释数据库真实命中验收

## 目的

该测试不是只检查文件存在或命令退出码，而是要求 dbNSFP、ClinVar 和 PGS Catalog 均产生可验证的非空结果。任意一项零命中，整体测试均失败。

## 真实命中锚点

- GRCh38：`12:111803962 G>A`
- rsID：`rs671`
- 基因：`ALDH2`
- dbNSFP：从服务器不可变的 71 GB dbNSFP 4.7c 正文，通过同批 ANNOVAR 字节偏移索引抽取真实记录。
- ClinVar：`CLNSIG=drug_response`，`CLNREVSTAT=reviewed_by_expert_panel`。
- PGS：从服务器 PGS Catalog 评分文件重新构建 10 个教育性评分面板并执行评分。

## 运行

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation
bash scripts/run_annotation_database_hit_test.sh
```

可将输出目录作为第一个参数传入。最终判定文件为：

```text
annotation_database_hit_validation.json
```

## 2026-08-08 验收结果

- 总状态：`PASS`
- dbNSFP：1/1 exact `variant_key` match，113 个非空注释字段。
- ClinVar：1/1 命中，rs671 drug response 专家组评审记录存在。
- PGS Catalog：10 个评分、136 个 GRCh38 位点；10/10 评分完成，最低调用率 100%。
- node9 证据目录：`/PUBLIC/gomics/guofenghua/project/wes_v2_smoke_tests/annotation_db_hits_20260808_03`

## 范围边界

该结果证明三个注释模块能够读取真实数据库并产生真实命中。PGS 测试 VCF 是确定性高质量基因型输入，用于验证面板构建与评分逻辑。

此前的 `run_tiny_tn_e2e_test.sh` 已独立证明 FASTQ 到 Mutect2、VEP、ANNOVAR、人工过滤和新抗原流程可运行。两项测试共同构成流程与数据库的分层验收，但本测试不宣称 71 GB dbNSFP 已完成生产级全库 BGZF/Tabix staging；当前定点资源仅供测试，不能替代全库生产资源。
