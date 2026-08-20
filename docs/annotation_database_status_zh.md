# WES 注释数据库接入状态与后续缺口

本文按当前仓库代码和已生成的 annotations_wide.tsv 整理，适合提供给其他 GPT、合作方或生信同事作为项目上下文。这里区分“代码已接入”和“默认运行”，避免把可选功能误认为每个项目都已经执行。

## 1. 当前注释链路

```mermaid
flowchart LR
    VCF["Mutect2 / HaplotypeCaller VCF"] --> VEP["VEP 115 / GRCh38 cache"]
    VCF --> ANN["ANNOVAR / hg38 humandb"]
    VCF --> EXT["本地外部VCF数据库"]
    VEP --> MERGE["统一注释表"]
    ANN --> MERGE
    EXT --> MERGE
    MERGE --> KNOW["知识库补充"]
    KNOW --> WIDE["annotations_wide.tsv"]
    WIDE --> REPORT["报告提取表 / JSON / HTML / PDF"]
```

当前统一表主要由以下脚本产生：

- scripts/07c_vep.sh：VEP 功能注释。
- scripts/07f_annovar_merge.sh：ANNOVAR、VEP 和外部注释合并。
- scripts/merge_variant_annotations.py：统一字段和来源前缀。
- scripts/enrich_annotation_knowledge.py：CIViC、DGIdb、ClinPGx、mim2gene 等知识库补充。
- scripts/07h_educational_traits.sh：遗传特征科普和可选 PGS 面板，不属于体细胞注释表本身。

## 2. 数据库与工具状态

| 类别 | 数据库/工具 | 当前代码状态 | 默认是否运行 | 主要用途 | 当前限制 |
|---|---|---|---|---|---|
| 转录本功能 | Ensembl VEP 115 | 已接入 | 是 | consequence、转录本、HGVS、蛋白改变、已有变异、部分频率、PMID | 离线 cache、参考基因组和版本必须匹配 |
| 基因结构 | ANNOVAR refGeneWithVer | 已接入 | 是 | RefSeq 基因、外显子、编码区、氨基酸改变 | 依赖对应 hg38 humandb 文件 |
| rsID | ANNOVAR avsnp151 | 已接入配置/按数据库完整性启用 | 视数据库配置 | rsID、变异编号 | 缺失或未索引时会跳过 |
| 剪接预测 | ANNOVAR dbscsnv11 | 已接入 | 可选 | ADA、RF 剪接预测分数 | 只覆盖部分剪接位点 |
| 临床意义 | ClinVar 本地 VCF | 已接入 | 是 | CLNSIG、疾病、review status、Allele ID | 精确匹配失败时为空，不等于良性 |
| 群体频率 | gnomAD | 已接入 | 是 | AF、grpmax、AC、AN、N hom-alt | 不用于单独判定致病性 |
| 群体频率 | 1000 Genomes | 已接入 | 是 | 总体及分人群 AF | 样本量和人群代表性有限 |
| 东亚频率 | TogoVar | 已接入 | 是 | 东亚/日本人群 AF | 数据范围有限 |
| 中国人群频率 | ChinaMAP | 已接入接口 | 视文件完整性 | 中国人群 AF | 需要正确版本、索引和坐标核验 |
| 癌症知识 | CIViC | 已接入 | 是 | 疾病、疗法、证据等级、基因级上下文 | 多数结果是 gene_context_only，不能直接当作精确变异证据 |
| 基因-药物 | DGIdb | 已接入 | 是 | 药物、批准药物、抗肿瘤药、相互作用 | 主要是基因级关系，不等于当前突变有效 |
| 药物基因组学 | ClinPGx | 已接入 | 是 | rsID、药物、表型、证据等级 | 主要适用于胚系药物反应 |
| OMIM映射 | mim2gene | 已接入 | 是 | Gene 与 MIM 编号映射 | 当前不是完整的基因-疾病临床解释 |
| 功能预测聚合 | dbNSFP 4.7c | 有配置开关和后续接入方向 | 否 | CADD、REVEL、SIFT、PolyPhen、MetaSVM、GERP、phyloP 等 | 必须先确认文件完整性、版本和字段解析 |
| 多基因评分 | PGS Catalog | 代码已接入可选面板 | 否，默认关闭 | 10 个冻结评分、位点、权重、文献、调用率 | WES覆盖不足时只报告不可评价，不能直接给风险等级 |
| 肿瘤临床分级 | OncoKB | 已接入，默认关闭 | 否 | oncogenic、功能、热点、治疗/耐药/诊断/预后等级、癌种、药物、文献、版本、完整JSON | 需要运行时 API Token、OncoTree癌种、许可与人工复核 |
| 肿瘤复发数据库 | COSMIC | 尚未接入 | 否 | 热点、复发频率、癌种、文献 | 许可和访问方式需要单独确认 |
| 文献 | VEP/CIViC/ClinVar 中的 PMID | PMID 已保留 | 否，未展开 | 追溯变异相关研究 | 当前没有标题、期刊、年份和结构化结论表 |

## 3. 当前已经进入统一大表的内容

统一输出位置：

```
results/<pair>/annotation/<pair>.annotations_core.tsv
results/<pair>/annotation/<pair>.annotations_wide.tsv
results/<pair>/annotation/<pair>.annotation_sources.json
```

字段前缀含义：

| 前缀 | 来源 | 含义 |
|---|---|---|
| VCF_ | Mutect2/HaplotypeCaller VCF | 测序证据、样本基因型、深度、VAF、TLOD、ROQ、链方向等 |
| VEP_ | Ensembl VEP | 转录本、功能后果、HGVS、蛋白、已有变异、预测值、PMID |
| ANNOVAR_ | ANNOVAR humandb | RefSeq、外显子功能、氨基酸改变、rsID、剪接分数 |
| EXTERNAL_ | 本地 ClinVar、gnomAD、1000G、TogoVar、ChinaMAP | 坐标/等位基因精确匹配的外部 VCF 字段 |
| KNOWLEDGE_ | CIViC、DGIdb、ClinPGx、mim2gene | 知识库补充字段，并带匹配类型或解释文字 |
| SOURCE_ | 流程审计 | 当前行由哪些主要注释来源提供 |

## 4. 当前缺少的关键能力

### 4.1 dbNSFP 完整接入

dbNSFP 是功能预测和保守性信息的聚合层，不是 VEP 基础注释的替代品。接入后建议增加 CADD、REVEL、SIFT、SIFT4G、PolyPhen2、MetaSVM、MetaLR、BayesDel、GERP++、phyloP、phastCons、SpliceAI，以及 dbNSFP 汇总的 ClinVar、gnomAD 和转录本字段。

接入前必须完成文件大小、压缩完整性、列头、版本和索引检查。预测分数只能作为 ACMG 或肿瘤解释的辅助证据，不能单独下结论。

### 4.2 OncoKB

建议在 VEP/ANNOVAR 合并之后、报告提取之前运行，仅查询进入候选报告的体细胞变异。应输出 oncogenic/likely_oncogenic、癌种特异性治疗等级、药物名称、resistance 证据、匹配类型、API版本、查询时间、证据链接和文献编号。

Token 只能放在服务器私有文件中：

```bash
ONCOKB_ENABLED=false
ONCOKB_API_TOKEN_FILE="/secure/path/oncokb.token"
ONCOKB_CACHE_DIR="\${RESULTS_DIR}/annotation/oncokb_cache"
ONCOKB_QUERY_SCOPE="report_candidates"
ONCOKB_FAIL_ON_ERROR=false
```

Token、完整响应和受限数据库内容不应提交 GitHub。

### 4.3 文献展开

当前 VEP_PUBMED 只保存 PMID。后续可以新增 annotation/literature.tsv 和 annotation/literature.json，字段包括 variant_key、gene、source、pmid、title、journal、year、doi、exact_variant_match、evidence_type、clinical_summary、source_url。

文献来源可包括 VEP、ClinVar、CIViC、OncoKB 和 COSMIC。报告展示标题、年份、期刊、链接和结构化结论即可，不直接复制整篇摘要。

## 5. 面向患者与面向生信的两层报告

不建议把 annotations_wide.tsv 的全部列直接放到患者页面。建议保留两层：

| 输出 | 使用者 | 内容 |
|---|---|---|
| annotations_wide.tsv | 生信人员、审核人员 | 全部 VCF、VEP、ANNOVAR、外部数据库和知识库字段 |
| report_variant_summary.tsv | 患者报告、网页、PDF | 基因、HGVS、功能、质量、频率、临床意义、药物、证据等级、文献摘要 |

每一条结论都应标记：精确变异证据、蛋白改变证据、基因级上下文、预测性证据，或无证据/未匹配。

## 6. 建议实施顺序

1. 完成 dbNSFP 文件核验并接入统一大表。
2. 增加文献聚合和缓存脚本。
3. 完善 PGS 面板的真实计算、版本审计和报告提取。
4. 接入 OncoKB API，并建立失败降级和缓存机制。
5. 接入 COSMIC（在许可确认后）。
6. 新增报告提取脚本，生成患者版和专业版两套表。

当前版本可以完成基础变异功能注释、群体频率、部分临床知识、胚系解释基础、PGS可选面板和新抗原分析；还不能声称已经完成 OncoKB、COSMIC、完整 dbNSFP 和文献全文级注释。
