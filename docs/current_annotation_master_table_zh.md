# 当前 WES 注释总表字段字典

本文描述当前流程实际输出的 annotations_wide.tsv。它是生信审核用的完整注释总表，不是患者最终阅读表。

## 1. 输出文件

```text
results/<pair>/annotation/<pair>.annotations_core.tsv
results/<pair>/annotation/<pair>.annotations_wide.tsv
results/<pair>/annotation/<pair>.annotation_sources.json
```

字段为空时，要结合 annotation_sources.json 判断是没有精确匹配、数据库未启用，还是该字段不适用于当前变异。

## 2. 变异和测序证据字段

| 字段 | 含义 | 主要用途 |
|---|---|---|
| variant_key | 规范化 GRCh38 变异键 | 合并不同数据库结果 |
| CHROM、POS、REF、ALT | VCF坐标和等位基因 | 基础定位 |
| VCF_ID | VCF变异ID | 追溯原始VCF |
| VCF_QUAL | VCF质量字段 | 辅助质量审计 |
| VCF_FILTER | 原始VCF过滤状态 | 查看Mutect2/GATK过滤结果 |
| VCF_TLOD | 肿瘤ALT相对于无变异模型的证据分数 | 判断肿瘤突变候选证据 |
| VCF_ROQ | VCF来源提供的相关质量字段 | 质量审计，不单独下结论 |
| VCF_TUMOR_GT | 肿瘤基因型 | 样本层面解释 |
| VCF_TUMOR_DP | 肿瘤总深度 | 覆盖和过滤 |
| VCF_TUMOR_AD | 肿瘤参考/替代等位基因深度 | 计算ALT支持 |
| VCF_TUMOR_ALT_reads | 肿瘤ALT支持reads | 硬过滤和证据评估 |
| VCF_TUMOR_AF | 肿瘤等位基因频率 | 评估VAF |
| VCF_NORMAL_GT | 正常基因型 | 判断胚系/体细胞 |
| VCF_NORMAL_DP | 正常总深度 | 判断正常样本覆盖 |
| VCF_NORMAL_AD | 正常参考/替代等位基因深度 | 判断正常ALT污染或胚系证据 |
| VCF_NORMAL_ALT_reads | 正常ALT支持reads | 体细胞过滤 |
| VCF_NORMAL_AF | 正常等位基因频率 | 体细胞过滤 |
| VCF_TUMOR_GQ、VCF_NORMAL_GQ | 样本基因型质量 | 辅助样本级判断 |
| VCF_TUMOR_F1R2、VCF_TUMOR_F2R1 | 肿瘤双方向支持 | 方向偏倚审计 |
| VCF_NORMAL_F1R2、VCF_NORMAL_F2R1 | 正常双方向支持 | 正常样本证据审计 |
| VCF_TUMOR_SB、VCF_NORMAL_SB | 链偏倚统计 | 判断正反链分布是否异常 |

## 3. VEP 字段

| 字段 | 含义 | 主要用途 |
|---|---|---|
| VEP_SYMBOL | 基因符号 | 报告核心字段 |
| VEP_Gene | Ensembl Gene ID | 精确基因追溯 |
| VEP_Feature | 转录本ID | 转录本层解释 |
| VEP_Feature_type | 转录本/调控区域类型 | 判断注释对象 |
| VEP_BIOTYPE | 转录本类型 | 例如 protein_coding |
| VEP_Consequence | 选定转录本功能后果 | 错义、无义、剪接、移码等 |
| VEP_all_consequences | 所有转录本后果汇总 | 防止只看一个转录本 |
| VEP_IMPACT | VEP功能影响等级 | HIGH、MODERATE、LOW、MODIFIER |
| VEP_HGVSc | cDNA HGVS | 核酸层规范描述 |
| VEP_HGVSp | 蛋白 HGVS | 蛋白层规范描述 |
| VEP_EXON、VEP_INTRON | 外显子/内含子编号 | 结构定位 |
| VEP_CANONICAL | 是否canonical转录本 | 主转录本筛选 |
| VEP_MANE_SELECT | MANE Select转录本 | 临床转录本优先 |
| VEP_Protein_position | 蛋白改变位置 | 新抗原和蛋白解释 |
| VEP_Amino_acids | 氨基酸改变 | 例如 Ala/Val |
| VEP_Codons | 密码子改变 | 核对编码变化 |
| VEP_VARIANT_CLASS | SNV、插入、缺失等 | 变异分类 |
| VEP_Existing_variation | 已知变异编号 | rsID等 |
| VEP_CLIN_SIG | VEP携带的临床意义 | 辅助ClinVar核对 |
| VEP_SIFT、VEP_PolyPhen | 错义功能预测 | 辅助证据 |
| VEP_MAX_AF、VEP_gnomADe_AF、VEP_gnomADg_AF | VEP缓存中的频率 | 人群频率辅助判断 |
| VEP_SOMATIC | VEP体细胞标记 | 注释来源核对 |
| VEP_PHENO | VEP表型关联标记 | 辅助查询 |
| VEP_PUBMED | PMID列表 | 文献入口，目前未展开为标题表 |
| VEP_transcript_count | 注释转录本数量 | 判断转录本复杂度 |
| VEP_all_transcripts | 所有转录本汇总 | 审核完整性 |

## 4. ANNOVAR 字段

| 字段 | 含义 | 当前状态 |
|---|---|---|
| ANNOVAR_Chr、Start、End | ANNOVAR坐标 | 已接入 |
| ANNOVAR_Ref、Alt | ANNOVAR等位基因 | 已接入 |
| ANNOVAR_Func.refGeneWithVer | 基因区域功能 | 已接入 |
| ANNOVAR_Gene.refGeneWithVer | RefSeq基因 | 已接入 |
| ANNOVAR_GeneDetail.refGeneWithVer | 基因结构细节 | 已接入 |
| ANNOVAR_ExonicFunc.refGeneWithVer | 外显子功能 | 已接入 |
| ANNOVAR_AAChange.refGeneWithVer | RefSeq氨基酸改变 | 已接入 |
| ANNOVAR_avsnp151 | dbSNP rsID | 数据库完整时启用 |
| ANNOVAR_dbscSNV_ADA_SCORE | ADA剪接预测 | 可选数据库 |
| ANNOVAR_dbscSNV_RF_SCORE | Random Forest剪接预测 | 可选数据库 |
| ANNOVAR_Otherinfo* | ANNOVAR协议的额外列 | 必须结合协议和manifest解释 |

## 5. 外部精确匹配字段

| 字段组 | 代表字段 | 含义 |
|---|---|---|
| ClinVar | EXTERNAL_CLINVAR_CLNSIG、CLNDN、CLNREVSTAT、CLNVC、ALLELEID | 临床意义、疾病、review状态、变异类型和Allele ID |
| gnomAD | EXTERNAL_GNOMAD_AF、AF_GRPMAX、GRPMAX、AC、AN、NHOMALT | 人群频率和计数 |
| TogoVar | EXTERNAL_TOGOVAR_AF、AC、AN | 东亚/日本人群频率 |
| 1000 Genomes | EXTERNAL_1000G_AF、EAS_AF、EUR_AF、AFR_AF、AMR_AF、SAS_AF | 总体和人群分层频率 |
| ChinaMAP | EXTERNAL_CHINAMAP_AF | 中国人群频率 |
| 来源审计 | *_ASSEMBLY、*_LICENSE、*_VERSION | 参考版本、许可和数据库版本 |

空值的正确解释是“当前资源没有返回精确匹配或字段不适用”，不能直接解释为“数据库认为没有风险”。

## 6. 知识库字段

| 字段组 | 代表字段 | 解释边界 |
|---|---|---|
| CIViC | KNOWLEDGE_CIVIC_VARIANTS、SIGNIFICANCE、DISEASES、THERAPIES、EVIDENCE_LEVEL、URLS | 当前主要为基因级上下文；gene_context_only 不能当成具体突变疗效证据 |
| DGIdb | KNOWLEDGE_DGIDB_DRUGS、APPROVED_DRUGS、ANTINEOPLASTIC_DRUGS、INTERACTIONS、SOURCES | 基因-药物关系，不等于当前患者对药物敏感 |
| ClinPGx | KNOWLEDGE_CLINPGX_VARIANTS、LEVEL、CHEMICALS、PHENOTYPES、TYPE | 主要是精确rsID的胚系药物基因组学 |
| OMIM | KNOWLEDGE_OMIM_GENE_IDS、ENTRY_TYPES、MATCH_TYPE、INTERPRETATION | 当前主要为基因/MIM映射，不是完整单基因病诊断 |

## 7. 当前尚未完成的字段

| 内容 | 现状 | 后续目标 |
|---|---|---|
| dbNSFP | ANNOVAR协议默认关闭；`EXTERNAL_DBNSFP` 已封装但待独立资源验收 | 只报告资源中真实存在的功能预测和保守性字段，不补写当前正文缺失的23列 |
| OncoKB | 尚未接入 | 增加精确变异肿瘤分级、药物和证据等级 |
| COSMIC | 尚未接入 | 增加热点、复发频率、癌种和文献 |
| 文献详情 | 仅有 PMID | 新增文献TSV/JSON，补标题、期刊、年份、DOI和证据摘要 |
| 患者报告提取表 | 当前从统一表提取部分字段 | 新增 report_variant_summary.tsv，明确精确证据与基因级上下文 |

## 8. 当前实际示例

在已整理的 project03 示例中：

- 体细胞 annotations_wide.tsv：462 条注释候选记录；
- 体细胞最终TMB接受表：76 条记录；
- 胚系 annotations_wide.tsv：采用同一套 VEP、ANNOVAR、外部数据库和知识库字段；
- 胚系解释表：包含全量胚系表、药物基因组学候选和遗传特征科普输出；
- 单基因病候选表当前为空，表示本例没有达到现有候选规则的记录，不表示流程没有生成胚系结果。

## 9. 给其他 GPT 的重点说明

1. VEP 的 VEP_PUBMED 只是文献ID，不是已经完成的文献解读。
2. CIViC/DGIdb 基因级命中，不是当前变异的精确用药证据。
3. ClinVar、gnomAD 等空值，不等于阴性结论。
4. PGS 是胚系多基因评分模块，不应该混入体细胞变异的致病性列。
5. OncoKB、COSMIC、完整 dbNSFP 目前仍是后续接入项。
