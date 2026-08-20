# 患者级 WES 报告：数据库、字段与报告分层建议

更新时间：2026-08-07

## 一、推荐的报告分层

患者级报告不应直接把 `annotations_wide.tsv` 的数百列全部展示给患者。建议保留一张完整审计宽表，再生成不同用途的提取表：

| 输出 | 面向对象 | 作用 |
|---|---|---|
| `annotations_wide.tsv` | 生信、审核人员 | 保存主 VCF、VEP、ANNOVAR、外部数据库、知识库和状态字段 |
| `variant_interpretation.tsv` | 生信审核 | 记录候选进入原因、证据类型、OncoKB前置状态、胚系复核状态 |
| `report_variant_summary.tsv` | 患者报告、网页、PDF | 每条最终报告变异一行，保留可读结论和来源 |
| `germline_report.tsv` | 遗传病/遗传咨询 | 胚系候选、ClinVar/ClinGen/ACMG证据和遗传方式 |
| `pgs_traits.tsv` | 科普附录 | PGS、直接基因型特征、调用率和免责声明，不能混入体细胞结论 |
| `neoantigen_consensus.tsv` | 肿瘤免疫分析 | HLA、8-15mer、MHCflurry/NetMHCpan结果和双工具共识 |
| `qc_metrics.tsv`、`cnv.tsv`、`sv.tsv`、`msi.tsv` | 专业附录 | 测序质量、拷贝数、结构变异和 MSI 独立展示 |

## 二、目前已经接入或已有资源

| 层级 | 当前资源 | 当前用途 | 当前限制 |
|---|---|---|---|
| 基因组功能 | VEP 115 / GRCh38 cache | consequence、HGVS、转录本、蛋白改变、部分频率、PMID | cache、FASTA、assembly 必须一致 |
| RefSeq结构 | ANNOVAR refGeneWithVer | 区域、外显子功能、RefSeq氨基酸改变 | 依赖 humandb 版本 |
| rsID | ANNOVAR avsnp151 | dbSNP编号 | 精确键匹配才可使用 |
| 剪接 | dbscSNV11 | ADA/RF 分数 | 只覆盖适用剪接候选 |
| 临床 | ClinVar | CLNSIG、疾病、review status、Allele ID | 未命中不是阴性 |
| 群体频率 | gnomAD、1000 Genomes、TogoVar、ChinaMAP | 总体和人群分层 AF/AC/AN | 不单独等价于致病性 |
| 肿瘤知识 | CIViC | 变异/基因上下文、疗法、证据等级 | `gene_context_only` 不是精确变异疗效 |
| 基因-药物 | DGIdb | 基因级药物和相互作用 | 不是当前患者敏感性结论 |
| 药物基因组 | ClinPGx | 精确 rsID、药物、表型、证据等级 | 主要用于胚系 |
| 基因疾病映射 | mim2gene/OMIM | Gene-MIM 映射 | 不是完整单基因病诊断 |
| PGS | PGS Catalog 冻结面板 | 研究/科普分数 | 无祖源匹配参考时不能给百分位和风险等级 |
| HLA/免疫 | HLA*LA、MHCflurry、NetMHCpan | HLA分型和候选肽结合预测 | NetMHCpan需许可软件和模型 |
| CNV/MSI/SV | mosdepth/CNV模块、MSIsensor-pro、Manta | 独立结构和质量模块 | CNV需匹配normal/reference时才适合临床解释 |

## 三、已经有但当前没有充分利用的字段或资源

| 资源/字段 | 现状 | 应该怎样使用 |
|---|---|---|
| `VEP_PUBMED` | 只保留 PMID | 追加 literature.tsv/json，解析标题、期刊、年份、DOI和证据角色 |
| VEP 多转录本 | 已有计数和汇总 | 增加 MANE、canonical、转录本选择理由和报告转录本 |
| VCF F1R2/F2R1/SB | 已保存 | 在审核表中显示方向偏倚和 strand-bias 状态 |
| gnomAD 分人群字段 | 部分已接入 | 补充 EAS、popmax、AC、AN、nhomalt、约束指标和版本 |
| ClinVar | 已有基础字段 | 增加 Variation ID、Allele ID、CLNREVSTAT、冲突状态、疾病ID和 release |
| CIViC/DGIdb | 已有基因上下文 | 与精确变异证据分列，禁止混成“可用药”结论 |
| PGS Catalog | 资源和代码已有，默认关闭 | 仅在胚系结果和祖源/调用率条件满足时单独报告 |
| dbNSFP 4.7c | 原始资源格式异常 | 只能走 `EXTERNAL_DBNSFP` 独立 staging；默认不调用 ANNOVAR protocol |

## 四、当前仍缺少或建议优先补充的数据库

### 优先级 A：直接影响临床解释

| 数据库/服务 | 需要补充的内容 | 备注 |
|---|---|---|
| OncoKB API | 精确变异 oncogenic、癌种、治疗/耐药等级、药物、dataVersion、lastUpdate | token只放服务器私有文件；先候选后查询，失败可降级 |
| COSMIC | COSMIC ID、复发次数/频率、癌种、热点、文献 | 需要合法许可和访问方式 |
| ClinVar增强 | Variation ID、Allele ID、CLNSIG、CLNREVSTAT、CLNDN、冲突和 review 数 | 已有基础资源，但报告字段可更完整 |
| ClinGen/Allele Registry | Allele Registry ID、基因剂量、专家panel、gene-disease validity | 用于胚系和ACMG复核 |
| MONDO/Orphanet/HPO | 疾病ID、表型、遗传方式、外显率、建议复核 | 用于单基因病，不应只依靠 mim2gene |

### 优先级 B：功能和文献证据

| 数据库/工具 | 建议字段 |
|---|---|
| 独立可验收 dbNSFP/EXTERNAL_DBNSFP | SIFT、MetaSVM、MetaLR、BayesDel、GERP++、phyloP、phastCons、SpliceAI等实际存在字段 |
| SpliceAI | DS_AG、DS_AL、DS_DG、DS_DL、DP四类位置分数、模型版本 |
| PubMed/Europe PMC | PMID、标题、期刊、年份、DOI、精确变异匹配、证据类型、结构化摘要 |
| LOFTEE/gnomAD constraint | LoF过滤标签、LOEUF、pLI/约束版本 |
| PharmGKB/CPIC标准化 | Allele/function、药物、表型、CPIC等级、适用基因型 |

### 优先级 C：独立模块参考资源

| 模块 | 还需明确的资源 |
|---|---|
| CNV | capture-specific reference、matched normal baseline、基因级拷贝数和 purity/ploidy 方法 |
| MSI | 与 capture BED 和 hg38 适配的 MSI 位点列表、阈值验证集 |
| SV | Manta/SV证据、断点注释和基因融合资源 |
| HLA/新抗原 | HLA typing质量、HLA allele标准化、双工具结果和版本 |

## 五、建议的报告核心字段

### 1. 变异身份与标准化

```text
variant_key
assembly
CHROM POS REF ALT
normalization_status
reference_fasta_path
reference_fasta_version
reference_fasta_sha256
multiallelic_split
left_aligned
chromosome_normalized
```

### 2. 测序证据与过滤

```text
VCF_FILTER
VCF_TLOD
VCF_ROQ
VCF_TUMOR_DP
VCF_TUMOR_AD
VCF_TUMOR_ALT_reads
VCF_TUMOR_AF
VCF_NORMAL_DP
VCF_NORMAL_AD
VCF_NORMAL_ALT_reads
VCF_NORMAL_AF
VCF_TUMOR_F1R2
VCF_TUMOR_F2R1
VCF_TUMOR_SB
orientation_status
contamination_status
manual_filter_status
manual_filter_reason
```

### 3. 功能与转录本

```text
VEP_SYMBOL
VEP_Gene
VEP_Feature
VEP_Feature_version
VEP_Consequence
VEP_all_consequences
VEP_IMPACT
VEP_HGVSc
VEP_HGVSp
VEP_EXON
VEP_INTRON
VEP_CANONICAL
VEP_MANE_SELECT
VEP_MANE_PLUS_CLINICAL
VEP_Protein_position
VEP_Amino_acids
VEP_Codons
VEP_TRANSCRIPT_SELECTION_REASON
VEP_ANNOTATION_STATUS
VEP_ANNOTATION_ERROR
```

### 4. 群体、临床和肿瘤证据

```text
EXTERNAL_GNOMAD_AF
EXTERNAL_GNOMAD_POPMAX_AF
EXTERNAL_GNOMAD_EAS_AF
EXTERNAL_GNOMAD_AC
EXTERNAL_GNOMAD_AN
EXTERNAL_GNOMAD_NHOMALT
EXTERNAL_1000G_EAS_AF
EXTERNAL_TOGOVAR_AF
EXTERNAL_CHINAMAP_AF
EXTERNAL_CLINVAR_CLNSIG
EXTERNAL_CLINVAR_CLNREVSTAT
EXTERNAL_CLINVAR_ALLELEID
EXTERNAL_CLINVAR_VARIATIONID
ONCOKB_GENE_EXIST
ONCOKB_VARIANT_EXIST
ONCOKB_ALLELE_EXIST
ONCOKB_HIGHEST_SENSITIVE_LEVEL
ONCOKB_HIGHEST_RESISTANCE_LEVEL
ONCOKB_ONCOTREE_CODE
ONCOKB_DATA_VERSION
COSMIC_ID
COSMIC_CANCER_TYPE
COSMIC_RECURRENCE
```

### 5. 候选状态和来源审计

```text
REPORT_CANDIDATE_PRE_ONCOKB
ONCOKB_QUERY_CANDIDATE
ONCOKB_QUERY_CANDIDATE_REASON
REPORT_CANDIDATE_FINAL
REPORT_CANDIDATE_CHANGE_REASON
SOMATIC_ONCOKB_QUERY_CANDIDATE
GERMLINE_REVIEW_CANDIDATE
GERMLINE_REVIEW_REASON
SOURCE_VEP
SOURCE_ANNOVAR
SOURCE_CLINVAR
SOURCE_GNOMAD
SOURCE_ONCOKB
SOURCE_COSMIC
```

## 六、患者可读版的最小字段

患者页面建议只显示：基因、HGVS、变异类型、蛋白改变、检测证据摘要、群体频率、临床意义、癌种匹配、治疗/耐药证据、证据等级、来源版本、审核状态和免责声明。完整预测分数、原始 JSON、所有转录本和工具命令保留在专业附录和审计包中。

任何“药物推荐”都必须区分：精确变异证据、蛋白改变证据、基因级上下文、预测性证据和未发现证据；DGIdb 或 CIViC 的基因级命中不能直接写成“患者适用药物”。

