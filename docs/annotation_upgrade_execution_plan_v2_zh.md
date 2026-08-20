# WES 注释升级执行计划 V2

## 1. 目标和边界

目标是把当前 WES 流程从“VEP + ANNOVAR + 本地知识库宽表”升级为：

原始 VCF
→ VEP、ANNOVAR、外部数据库统一宽表
→ variant_interpretation.tsv 临床候选解释层
→ OncoKB、CIViC、文献等临床证据
→ 患者报告提取表
→ HTML、PDF和网页交付

PGS、遗传特征科普、新抗原、CNV、SV 和 MSI 保持独立模块，不把不同证据体系混进同一张体细胞致病性表。

## 2. node9 当前资源基线

| 资源 | 当前路径或状态 | 本版处理方式 |
|---|---|---|
| ANNOVAR refGeneWithVer | annovar-current/humandb/hg38_refGeneWithVer.txt | 保留为主注释 |
| ANNOVAR avsnp151 | annovar-current/humandb/hg38_avsnp151.txt + idx | 保留为主注释 |
| ANNOVAR dbscSNV11 | annovar-current/humandb/hg38_dbscsnv11.txt + idx | 与dbNSFP一起验证 |
| ANNOVAR dbNSFP 4.7c | annovar-current/humandb/hg38_dbnsfp47c.txt + idx | 第一阶段接入，版本固定 |
| dbNSFP 5.3a | downloads/database/dbNSFP_database/dbNSFP5.3a_grch38.gz | 暂不启用 |
| PGS Catalog | downloads/database/PGS_database | 独立阶段 |
| OncoKB | 当前目录未发现本地数据库 | API模块预留 |
| COSMIC | 当前目录未发现可用资源 | 等授权或资源确认 |

这些路径和状态需要在阶段0写入机器可读的 database_manifest.tsv 或 database_manifest.json，不能只依赖人工记忆。

## 3. 阶段 0：审计、基线和可复现性冻结

### 3.1 每个数据库记录

database_name、database_version、assembly、download_date、source、license、file_path、file_size、checksum、index_path、index_status、record_count、enabled、annotation_method、match_type。

match_type 必须明确为 exact_variant、protein_change、gene_level、region_overlap、sample_level 或 not_used。

### 3.2 修改前保存

- 当前 config.sh；
- 当前 ANNOVAR protocol 配置；
- 当前 VEP完整命令；
- annotations_core.tsv 和 annotations_wide.tsv 字段头；
- 当前示例项目的记录数量；
- annotation_sources.json；
- 当前轻量测试结果；
- Git基线标签或提交号。

### 3.3 验收

- 当前正式流程不被破坏；
- 旧结果可以保留并重现；
- 每个启用数据库都能追溯；
- 所有索引可被 bcftools 或 ANNOVAR 读取；
- 输入 VCF 已完成标准化、左对齐和多等位拆分检查。

## 4. 阶段 1A：dbscSNV11真实项目接入

dbscSNV11 独立于 dbNSFP 运行。标准化主 VCF 是唯一主集合；只在 VEP `Consequence` 包含 splice 的候选中计算适用命中率，未命中不作为流程错误。输出命中数、空值数、异常值数和前后 `variant_key` 集合。

## 5. 阶段 1B：dbNSFP 4.7c 与转录本数组验收

### 4.1 ANNOVAR配置方向

目标配置方向为：

ANNOVAR_PROTOCOLS = refGeneWithVer,avsnp151,dbnsfp47c,dbscsnv11

ANNOVAR_OPERATIONS = g,f,f,f

实际顺序和 operation 必须以本地 ANNOVAR 文件格式、协议清单和小型 fixture 测试结果为准。

### 4.2 dbNSFP字段原则

不能假设字段名，也不能假设分号分隔值的第一个元素就是正确值。第一步必须从 node9 文件头动态读取字段名。

第一批候选白名单：

REVEL_score、CADD_raw、CADD_phred、AlphaMissense_score、AlphaMissense_pred、MetaRNN_score、MetaRNN_pred、BayesDel_noAF_score、BayesDel_noAF_pred、SIFT_score、SIFT_pred、Polyphen2_HDIV_score、Polyphen2_HDIV_pred、Polyphen2_HVAR_score、Polyphen2_HVAR_pred、GERP++_RS、phyloP100way_vertebrate、phastCons100way_vertebrate。

这些只是候选名称，最终必须以 node9 的 hg38_dbnsfp47c.txt 实际表头为准。

### 4.3 转录本对齐

每个 dbNSFP 值都要记录：

- DBNSFP_<FIELD>_REPORT_TRANSCRIPT；
- DBNSFP_<FIELD>_ALL；
- DBNSFP_<FIELD>_TRANSCRIPT_MATCH。

报告转录本选择顺序：

MANE Select
→ MANE Plus Clinical
→ 疾病专用临床转录本
→ Canonical 或 APPRIS
→ protein_coding 转录本。

如果 dbNSFP 转录本无法和报告转录本对齐：

- 不静默取第一个值；
- 报告转录本字段写缺失；
- 保存所有候选值；
- 设置 transcript_match=false；
- 在解释层记录人工复核要求。

### 4.4 dbscSNV定位

dbscSNV11作为辅助剪接证据，输出 ADA 和 Random Forest 分数。后续 SpliceAI 作为主要剪接预测，dbscSNV作为交叉验证，不把两类分数混成一个“剪接致病结论”。

### 4.5 阶段1验收

- 注释前后变异行数相同；
- variant_key 唯一；
- ANNOVAR 不发生一对多行扩增；
- dbNSFP 命中、未命中、转录本未对齐三种状态可区分；
- dbscSNV字段稳定输出；
- 版本固定为 4.7c；
- 新旧宽表可以按 variant_key 进行差异比较；
- 小型测试 VCF 通过后才允许接入真实项目。

## 6. 阶段 2：VEP完整性审计与SpliceAI

当前 VEP 使用 --everything，因此不能直接把 MANE、APPRIS、TSL、CCDS 写成“尚未启用”。必须先检查原始 VEP VCF 的 INFO/CSQ头部是否包含：

MANE_SELECT、MANE_PLUS_CLINICAL、CANONICAL、APPRIS、TSL、CCDS、DOMAINS、HGVS_OFFSET。

如果 VEP 原始结果已有而宽表没有，修复重点应放在 merge_variant_annotations.py、CSQ字段解析、统一字段映射和报告转录本选择。

真正需要额外核对或新增的内容：

- transcript_version；
- gene_version；
- hgvsg；
- hgvsg_use_accession；
- xref_refseq；
- SpliceAI插件和预计算资源；
- safe 插件失败行为。

## 7. 阶段 3：ClinVar完整字段增强

ClinVar需要拆成三个逻辑层。

胚系临床意义：

CLINVAR_VARIATION_ID、CLINVAR_ALLELE_ID、CLINVAR_CLNSIG、CLINVAR_CLNREVSTAT、CLINVAR_CLNDN、CLINVAR_CLNDISDB、CLINVAR_CLNSIGCONF。

体细胞致癌性：

CLINVAR_ONC、CLINVAR_ONCREVSTAT、CLINVAR_ONCDN、CLINVAR_ONCDISDB。

体细胞临床影响：

CLINVAR_SCI、CLINVAR_SCIREVSTAT、CLINVAR_SCIDN、CLINVAR_SCIDISDB。

同时增加 CLINVAR_EXACT_MATCH、CLINVAR_RELEASE 和 CLINVAR_CONFLICT_FLAG。

不能把 CLNSIG、ONC、SCI 混在一个“临床意义”字段中。

## 8. 阶段 4：建立临床候选解释层

不能直接从 annotations_wide.tsv 裁剪出患者报告表。中间新增 variant_interpretation.tsv。

建议字段：

variant_key、quality_status、quality_exclusion_reason、somatic_status、population_frequency_status、transcript_selection_reason、functional_category、clinvar_status、oncogenicity_status、actionability_status、evidence_scope、report_candidate、report_exclusion_reason、manual_review_status、reviewer、review_date。

TMB候选和临床报告候选必须是两个独立规则：

- TMB服务于突变负荷计数；
- 报告候选服务于诊断、预后、治疗、耐药和人工审核。

## 9. 阶段 5：OncoKB

### 8.1 查询范围

OncoKB不能只查询 TMB accepted 变异。查询对象来自 variant_interpretation.tsv 中的质量合格报告候选，包括：

- 编码区和剪接候选；
- 已知癌症相关基因；
- ClinVar 或 CIViC命中；
- 热点变异；
- 高影响 LoF；
- CNV 或 SV候选；
- MSI-H、TMB-H等样本级标志物。

### 8.2 代码接口

代码需要预留 SNV/Indel、HGVSg、CNV、SV/融合、MSI-H、TMB-H几类查询类型。

### 8.3 建议字段

ONCOKB_QUERY_TYPE、ONCOKB_REFERENCE_GENOME、ONCOKB_ONCOTREE_CODE、ONCOKB_ONCOTREE_NAME、ONCOKB_GENE_EXIST、ONCOKB_VARIANT_EXIST、ONCOKB_ALLELE_EXIST、ONCOKB_ONCOGENIC、ONCOKB_MUTATION_EFFECT、ONCOKB_HOTSPOT、ONCOKB_HIGHEST_SENSITIVE_LEVEL、ONCOKB_HIGHEST_RESISTANCE_LEVEL、ONCOKB_HIGHEST_DIAGNOSTIC_LEVEL、ONCOKB_HIGHEST_PROGNOSTIC_LEVEL、ONCOKB_HIGHEST_FDA_LEVEL、ONCOKB_TREATMENTS_JSON、ONCOKB_CITATIONS、ONCOKB_GENE_SUMMARY、ONCOKB_VARIANT_SUMMARY、ONCOKB_TUMOR_TYPE_SUMMARY、ONCOKB_DATA_VERSION、ONCOKB_LAST_UPDATE、ONCOKB_QUERY_TIME、ONCOKB_RAW_RESPONSE_PATH。

API原始字段 geneExist、variantExist、alleleExist 必须原样保留。流程自己的匹配结论另存为 ONCOKB_MATCH_SCOPE，不能只靠代码主观生成 exact、gene、protein。

缓存键至少包含 reference_genome、oncotree_code、query_type、alteration 和 api_data_version。

## 10. 阶段 6 和 7：报告表与文献

患者报告表只从 variant_interpretation.tsv 和知识库结果提取：

gene、report_transcript、HGVSg、HGVSc、HGVSp、variant_type、tumor_depth、tumor_alt_reads、tumor_vaf、normal_depth、normal_alt_reads、normal_vaf、quality_summary、population_frequency、clinvar_summary、functional_prediction_summary、splice_prediction_summary、civic_summary、oncokb_summary、drug_summary、evidence_scope、evidence_level、report_classification、review_status、limitations。

文献表需要额外记录 match_scope、review_status、automatic_or_manual、source_database_version 和 retrieval_date。

match_scope 应区分 exact_variant、protein_change、codon、gene_level、disease_level 和 drug_level。

VEP_PUBMED 只能作为文献入口，不能自动标记为 exact_variant。

## 11. 阶段 8：PGS独立模块

PGS不写入体细胞 report_variant_summary.tsv，输出位置为 results/<pair>/germline/pgs/。

除原有位点、权重、覆盖率和原始分数外，增加 genome_build、harmonization_source、strand_flip_flag、palindromic_flag、effect_allele_match、other_allele_match、missing_variant_rate、score_coverage_rate、score_license、development_ancestry 和 validation_ancestry。

在没有合适人群参考分布前，只报告原始分数、覆盖率和限制，不转换成高风险或低风险。

## 12. 最终验收顺序

1. 阶段0审计报告完成。
2. 阶段1小型测试 VCF通过。
3. 新旧结果按 variant_key 完成差异报告。
4. 检查行数、重复key、命中率、空值分布和转录本对齐。
5. 确认 dbNSFP 4.7c版本和许可来源。
6. 再进入 VEP/SpliceAI。
7. 再建立临床候选层。
8. 再接入 OncoKB。
9. 最后生成患者报告表和文献表。

在用户确认前，不执行数据库启用、真实项目重跑或 OncoKB API调用。
