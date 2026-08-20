# 高美 WES 流程 OncoKB 注释实现说明

## 1. 文档目的

本文描述高美 WES v3 流程如何选择 OncoKB 查询候选、调用 OncoKB REST API、保存原始响应、把 JSON 映射为 TSV 字段，以及当前真实项目的运行结果和限制。本文供生信人员、开发人员或外部 AI 助手复核实现，不作为临床用药指南。

## 2. 当前实现和版本

| 项目 | 当前值 |
|---|---|
| 流水线 | 高美 WES v3 |
| 参考基因组 | GRCh38 |
| 上游功能注释 | Ensembl VEP cache 115；ANNOVAR 2025-03-03；本地 ClinVar、gnomAD、1000G、ChinaMAP、TogoVar、dbNSFP 等 |
| OncoKB访问方式 | 获得授权的 OncoKB REST API，不是本地静态数据库 |
| API base URL | `https://www.oncokb.org` |
| API endpoint | `/api/v1/annotate/mutations/byProteinChange` |
| API endpoint版本 | `v1`（来自URL） |
| 本次API返回的数据版本 | `v7.4` |
| 客户端标识 | `gaomei-wes-oncokb-client/1.0` |
| 本次查询日期 | 2026-08-14 |
| 本次癌种模式 | `unknown` |
| OncoTree代码 | 未提供，保存为`.` |
| 治疗结论策略 | 癌种未知时禁止输出患者特异治疗结论 |

OncoKB数据版本来自每条成功响应的 `dataVersion`，不是由流程硬编码。`lastUpdate`是具体记录的更新时间，不同变异可能不同。

官方接口说明：<https://api.oncokb.org/oncokb-website/api>

## 3. 代码和结果位置

本地代码：

```text
/Users/mac/Documents/wes/test_run_workspace_v3
```

node9代码：

```text
/PUBLIC/gomics/guofenghua/project/wes_pipeline_v3
```

关键脚本：

```text
scripts/07f_annovar_merge.sh
scripts/prepare_oncokb_candidates.py
scripts/oncokb_annotate.py
```

本说明使用的真实项目：

```text
/PUBLIC/gomics/guofenghua/project/project_02_zhuguoqing/
  wes_v3_full_annotation_runs/
  SH05677_vs_SH05678_unknown_20260813_151432
```

关键输出：

```text
results/SH05677_vs_SH05678/annotation/
  SH05677_vs_SH05678.variant_interpretation.pre_oncokb.tsv
  SH05677_vs_SH05678.variant_interpretation.tsv
  SH05677_vs_SH05678.oncokb_summary.json
  oncokb_raw/*.json
```

## 4. 总体数据流

```text
Mutect2 PASS VCF（370条）
  -> 标准化主VCF（GRCh38 REF校验、多等位拆分、左对齐、最小化）
  -> VEP + ANNOVAR + EXTERNAL + KNOWLEDGE统一宽表
  -> prepare_oncokb_candidates.py
  -> variant_interpretation.pre_oncokb.tsv
  -> oncokb_annotate.py调用OncoKB API
  -> 每次请求的原始JSON写入oncokb_raw/
  -> 解析JSON并追加ONCOKB_*列
  -> variant_interpretation.tsv
  -> oncokb_summary.json
```

OncoKB不会修改VEP、ANNOVAR、ClinVar、dbNSFP等原有字段。客户端在结束时检查：行数保持不变，所有非 `ONCOKB_` 字段值保持不变；发生非预期变化时摘要状态为 `FAIL`。

## 5. OncoKB候选筛选规则

### 5.1 预候选

`REPORT_CANDIDATE_PRE_ONCOKB=true`需要同时满足：

1. `VCF_FILTER`为`PASS`、`.`或空；
2. VEP或ANNOVAR提示编码区/剪接相关后果。

当前支持的后果包括：

```text
missense_variant
stop_gained
stop_lost
start_lost
frameshift_variant
inframe_insertion
inframe_deletion
splice_acceptor
splice_donor
splice_region
protein_altering
coding_sequence_variant
```

### 5.2 正常样本支持分流

满足任一条件即视为存在正常样本支持：

```text
VCF_NORMAL_ALT_reads > 2
VCF_NORMAL_AF > 0.02
```

存在正常样本支持的编码候选：

```text
GERMLINE_REVIEW_CANDIDATE=true
SOMATIC_ONCOKB_QUERY_CANDIDATE=false
```

它不会进入普通体细胞OncoKB查询队列，但应进入胚系复核路径，不能简单从患者级分析删除。

### 5.3 体细胞查询候选

只有以下条件同时成立才设置：

```text
ONCOKB_QUERY_CANDIDATE=true
SOMATIC_ONCOKB_QUERY_CANDIDATE=true
ONCOKB_QUERY_TYPE=SNV_INDEL
```

即：GATK PASS、属于编码/剪接候选，并且正常样本支持未超过上述阈值。

### 5.4 当前需要注意的规则差异

OncoKB候选从370条GATK PASS统一注释主表生成，没有先限定为138条“VEP后人工硬过滤”通过变异。人工硬过滤使用TLOD、肿瘤/正常深度、ALT reads、AF和群体AF等更严格阈值。因此，OncoKB查询候选与最终人工硬过滤候选不是完全相同的集合。这是需要外部复核的设计点。

## 6. 请求参数如何生成

每个 `ONCOKB_QUERY_CANDIDATE=true` 的变异按以下顺序构造请求。

### 6.1 基因

优先取值：

```text
VEP_SYMBOL
-> ANNOVAR_Gene.refGene
-> gene
```

### 6.2 蛋白改变

优先取值：

```text
VEP_HGVSp
-> HGVSp
-> protein_change
```

程序去掉转录本前缀和`p.`，并把三字母氨基酸转换成单字母。例如：

```text
ENSP00000295754.5:p.Val419GlyfsTer21
-> V419Gfs*21
```

### 6.3 Consequence

取 `VEP_Consequence` 的第一个 `&` 分隔后果。例如：

```text
frameshift_variant&NMD_transcript_variant
-> frameshift_variant
```

### 6.4 癌种

如果配置了 `ONCOKB_ONCOTREE_CODE`，请求参数增加：

```text
tumorType=<OncoTree code>
```

本项目没有提供癌种，因此不发送 `tumorType`。

### 6.5 实际URL结构

```text
https://www.oncokb.org/api/v1/annotate/mutations/byProteinChange
  ?referenceGenome=GRCh38
  &hugoSymbol=TGFBR2
  &alteration=V419Gfs%2A21
  &consequence=frameshift_variant
```

请求头：

```text
Authorization: Bearer <运行时令牌>
Accept: application/json
User-Agent: gaomei-wes-oncokb-client/1.0
```

令牌只允许通过环境变量 `ONCOKB_API_TOKEN` 或权限受控的 `ONCOKB_API_TOKEN_FILE`提供，不写入结果表、Git或本文档。

## 7. 缓存、原始响应和重现性

完整URL计算SHA256后作为缓存文件名：

```text
annotation/oncokb_raw/<sha256(url)>.json
```

如果缓存存在且没有使用 `--refresh`，流程读取缓存并把状态记为`cached`。新请求成功后原始JSON原样保存，并计算文件SHA256写入结果表。

默认参数：

```text
timeout = 60秒
请求间隔 = 0.2秒
ONCOKB_FAIL_ON_ERROR = false
```

默认情况下，单个API错误会记录但不让整个WES任务失败；正式生产可设置 `ONCOKB_FAIL_ON_ERROR=true`。

## 8. 状态值解释

| 字段/值 | 意义 |
|---|---|
| `ONCOKB_QUERY_STATUS=not_run` | 不是查询候选，没有调用API |
| `not_applicable` | 是候选，但缺少基因名或蛋白改变 |
| `queried` | API调用成功并取得JSON，不等于数据库命中 |
| `cached` | 使用了同一URL以前保存的原始响应 |
| `api_error` | HTTP、网络、超时或JSON解析失败 |
| `.` | 明确表示无结果或不适用 |
| 空字符串 | 此行未进入该处理分支，字段未填充 |
| `[]` | API已返回该列表字段，但列表为空 |

解释OncoKB结果时必须先看 `ONCOKB_QUERY_STATUS`，再看 `ONCOKB_MATCH_SCOPE` 和三个Exist字段，不能只看某一个空值。

## 9. 匹配范围如何计算

API原始布尔值原样保存：

```text
ONCOKB_geneExist
ONCOKB_variantExist
ONCOKB_alleleExist
```

流程额外生成：

```text
alleleExist=true  -> ONCOKB_MATCH_SCOPE=allele
variantExist=true -> ONCOKB_MATCH_SCOPE=variant
geneExist=true    -> ONCOKB_MATCH_SCOPE=gene
否则              -> ONCOKB_MATCH_SCOPE=none
```

`gene`仅表示该基因被OncoKB收录，不表示当前具体变异已被收录。`variantExist=false`也不等于变异良性。

## 10. JSON到TSV列的映射

### 10.1 API返回的query对象

| JSON来源 | TSV字段 |
|---|---|
| `query`完整对象 | `ONCOKB_QUERY_JSON` |
| `query.referenceGenome` | `ONCOKB_REFERENCE_GENOME` |
| `query.hugoSymbol` | `ONCOKB_QUERY_GENE` |
| `query.alteration` | `ONCOKB_QUERY_ALTERATION` |
| `query.tumorType` | `ONCOKB_QUERY_TUMOR_TYPE` |
| `query.consequence` | `ONCOKB_QUERY_CONSEQUENCE` |

`ONCOKB_QUERY_JSON`是OncoKB响应中回显的查询对象，不是完整响应。完整响应在 `ONCOKB_RAW_RESPONSE_PATH`。

### 10.2 存在性和生物学意义

| JSON来源 | TSV字段 |
|---|---|
| `geneExist` | `ONCOKB_geneExist` |
| `variantExist` | `ONCOKB_variantExist` |
| `alleleExist` | `ONCOKB_alleleExist` |
| `oncogenic` | `ONCOKB_ONCOGENIC` |
| `hotspot` | `ONCOKB_HOTSPOT` |
| `vus` | `ONCOKB_VUS` |
| `mutationEffect.knownEffect` | `ONCOKB_MUTATION_EFFECT` |
| `mutationEffect.description` | `ONCOKB_MUTATION_EFFECT_DESCRIPTION` |
| `mutationEffect.citations` | `ONCOKB_MUTATION_EFFECT_CITATIONS_JSON` |

### 10.3 治疗证据

| JSON来源 | TSV字段 |
|---|---|
| `highestSensitiveLevel` | `ONCOKB_HIGHEST_SENSITIVE_LEVEL` |
| `highestResistanceLevel` | `ONCOKB_HIGHEST_RESISTANCE_LEVEL` |
| `highestFdaLevel` | `ONCOKB_HIGHEST_FDA_LEVEL` |
| `otherSignificantSensitiveLevels` | `ONCOKB_OTHER_SENSITIVE_LEVELS_JSON` |
| `otherSignificantResistanceLevels` | `ONCOKB_OTHER_RESISTANCE_LEVELS_JSON` |
| `treatments`完整数组 | `ONCOKB_TREATMENTS_JSON` |
| `treatments`的报告精简版 | `ONCOKB_TREATMENTS_COMPACT_JSON` |

精简治疗JSON为每条治疗保留：

```text
alterations
drugs[].drugName
level
fdaLevel
levelAssociatedCancerType.code/name/mainType
pmids
description
```

### 10.4 诊断和预后证据

| JSON来源 | TSV字段 |
|---|---|
| `highestDiagnosticImplicationLevel` | `ONCOKB_HIGHEST_DIAGNOSTIC_LEVEL` |
| `highestPrognosticImplicationLevel` | `ONCOKB_HIGHEST_PROGNOSTIC_LEVEL` |
| `diagnosticImplications` | `ONCOKB_DIAGNOSTIC_IMPLICATIONS_JSON` |
| `prognosticImplications` | `ONCOKB_PROGNOSTIC_IMPLICATIONS_JSON` |
| `diagnosticSummary` | `ONCOKB_DIAGNOSTIC_SUMMARY` |
| `prognosticSummary` | `ONCOKB_PROGNOSTIC_SUMMARY` |

### 10.5 摘要、文献和版本

| JSON来源 | TSV字段 |
|---|---|
| `geneSummary` | `ONCOKB_GENE_SUMMARY` |
| `variantSummary` | `ONCOKB_VARIANT_SUMMARY` |
| `tumorTypeSummary` | `ONCOKB_TUMOR_TYPE_SUMMARY` |
| `exon` | `ONCOKB_EXON` |
| `mutationEffect.citations` | `ONCOKB_CITATIONS` |
| `dataVersion` | `ONCOKB_dataVersion` |
| `lastUpdate` | `ONCOKB_lastUpdate` |

当前 `ONCOKB_CITATIONS` 与 `ONCOKB_MUTATION_EFFECT_CITATIONS_JSON`使用同一个 `mutationEffect.citations` 来源，并不是对治疗、诊断和预后中全部文献的重新汇总。这是可改进点。

## 11. 癌种上下文和治疗报告策略

流程定义三种模式：

| 模式 | 是否需要OncoTree代码 | 是否允许直接报告治疗证据 |
|---|---:|---:|
| `specific` | 是 | 是，但仍需人工审核 |
| `broad` | 是 | 否，只供复核 |
| `unknown` | 否 | 否，只展示生物学注释 |

`auto`配置会在提供OncoTree代码时转成`specific`，未提供时转成`unknown`。

本次结果：

```text
ONCOKB_TUMOR_CONTEXT_MODE=unknown
ONCOKB_THERAPEUTIC_REPORTING_ALLOWED=false
ONCOKB_THERAPEUTIC_EVIDENCE_STATUS=unknown_context_not_reportable
ONCOKB_EVIDENCE_CAVEAT=biological_annotation_only_no_patient_specific_therapy_claim
```

因此，即使未来某条响应包含药物，当前模式也不能把它直接表述成患者用药建议。

## 12. 本次真实项目统计

| 项目 | 数量 |
|---|---:|
| 统一注释主表 | 370 |
| `REPORT_CANDIDATE_PRE_ONCOKB=true` | 132 |
| 体细胞OncoKB查询候选 | 112 |
| 非查询候选 | 258 |
| 因缺少基因或蛋白改变不适用 | 13 |
| API成功查询 | 99 |
| API错误 | 0 |
| `MATCH_SCOPE=none` | 90 |
| `MATCH_SCOPE=gene` | 9 |
| `MATCH_SCOPE=variant` | 0 |
| `MATCH_SCOPE=allele` | 0 |
| 返回非空治疗数组 | 0 |

99个成功响应均返回 `dataVersion=v7.4`。90个变异连基因层也未命中；9个只命中OncoKB已收录基因，具体变异均未被收录。

## 13. 本次代表性结果：TGFBR2

```text
variant_key: GRCh38:3:30674105:GT:-
gene: TGFBR2
HGVSc: ENST00000295754.10:c.1256_1257del
HGVSp: ENSP00000295754.5:p.Val419GlyfsTer21
API alteration: V419Gfs*21
```

返回摘要：

```text
geneExist=true
variantExist=false
alleleExist=false
MATCH_SCOPE=gene
ONCOGENIC=Likely Oncogenic
MUTATION_EFFECT=Likely Loss-of-function
HOTSPOT=False
TREATMENTS_JSON=[]
```

该结果表示OncoKB收录TGFBR2，并按同类截短变异给出可能致癌和功能缺失的类别级解释，但没有专门收录当前精确变异，也没有返回癌种特异治疗证据。不能据此生成具体用药建议。

## 14. 为什么有JSON、空数组和not_run

JSON字段用于无损保存OncoKB的嵌套结构，例如一条治疗可能同时包含多个药物、癌种、证据等级和PMID，无法安全压成单个字符串。流程同时生成适合报告展示的标量字段和精简JSON。

```text
not_run = 未调用API
not_applicable = 缺少调用所需信息
queried + [] = API成功，但该类证据为空
queried + {...} = API成功并返回嵌套证据
. = 明确无值/不适用
```

因此 `[]` 是正确的空结果，不是解析失败。

## 15. 当前已知问题和外部复核重点

### 15.1 `REPORT_CANDIDATE_FINAL`尚未真正最终化

`prepare_oncokb_candidates.py`在API调用前把：

```text
REPORT_CANDIDATE_FINAL = REPORT_CANDIDATE_PRE_ONCOKB
REPORT_CANDIDATE_CHANGE_REASON = awaiting_oncokb_evidence
```

当前 `oncokb_annotate.py`只追加OncoKB字段，没有根据响应重新计算上述两个字段。因此本次132条仍显示`awaiting_oncokb_evidence`，尽管查询已经结束。当前不能把 `REPORT_CANDIDATE_FINAL` 当作经过OncoKB复核的真正最终临床候选。

### 15.2 查询集合没有先应用人工硬过滤

查询候选来自370条GATK PASS变异，而不是138条人工硬过滤通过变异。需要决定生产规则是：

1. 保持宽松查询，用于尽可能捕获OncoKB证据；或
2. 只查询人工硬过滤通过变异，以降低噪音和API请求量。

### 15.3 当前只支持SNV/indel蛋白改变接口

当前没有调用OncoKB的以下专用能力：

```text
CNA/扩增缺失
结构变异和融合
MSI-H
TMB-H
HGVSg或genomic change回退查询
```

缺少可用HGVSp的13个候选目前直接记为`not_applicable`，尚未尝试HGVSg/基因组坐标接口。

### 15.4 癌种未知

未提供OncoTree代码会显著限制治疗、诊断和预后解释。OncoKB的治疗证据具有癌种依赖性；基因或变异存在不能自动推出某个癌种中的药物适应证。

### 15.5 结果仍需人工审核

OncoKB结果必须结合：

```text
肿瘤病理和癌种
变异质量及IGV证据
肿瘤/正常样本关系
ClinVar、CIViC及指南证据
治疗线次和监管地区
数据库版本及许可范围
```

本文所述输出属于结构化知识库注释，不是自动处方系统。

## 16. 建议外部审查的问题

1. OncoKB查询是否应发生在人工硬过滤前还是后？
2. 正常样本ALT reads大于2或AF大于2%的分流阈值是否合理？
3. 无HGVSp时是否应回退到HGVSg或genomic change接口？
4. 如何从病理诊断稳定映射到OncoTree代码，并保留人工确认？
5. 如何根据 `geneExist/variantExist/alleleExist` 和治疗证据更新真正的 `REPORT_CANDIDATE_FINAL`？
6. 是否需要分别调用CNA、SV/融合、MSI-H和TMB-H接口？
7. `ONCOKB_CITATIONS`是否应整合治疗、诊断、预后和突变效应中的全部文献？
8. 癌种未知时，应保留哪些生物学字段进入患者报告，哪些只能进入专业附录？
9. OncoKB治疗等级在中国患者报告中如何结合NMPA、FDA、指南和临床试验状态？
10. 需要怎样的人工审核状态机，才能从自动候选变成正式发布结果？

## 17. 安全说明

- OncoKB令牌不得写入Git、TSV、JSON、日志或报告。
- 原始响应可能受OncoKB许可条款约束，不应未经授权公开发布。
- 对外报告应记录OncoKB数据版本和查询日期。
- `geneExist=true`、`variantExist=true`或治疗等级均不能替代专业临床审核。

