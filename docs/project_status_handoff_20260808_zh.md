# GAOMEI WES 当前项目状态与技术交接总结

更新时间：2026-08-08（Asia/Shanghai）  
文档用途：提供给高级模型、生信负责人、软件开发人员或项目评审人员，作为继续规划和审查的统一上下文。  
项目属性：科研、研发和流程验证阶段；尚未达到可直接用于临床诊断或治疗决策的生产级状态。

---

## 0. 一页结论

GAOMEI WES 已经从最初的单样本 Shell 测试脚本，发展为支持肿瘤-正常配对、正常样本胚系分析、HLA分型、新抗原、CNV、MSI、TMB、多数据库注释、报告交付和内部Web任务管理的完整研发型工作流。

当前最稳定的计算主线是：

```text
Tumor FASTQ + Normal FASTQ
→ 独立预处理/BQSR BAM
→ 配对 Mutect2
→ 污染估计/方向偏倚/FilterMutectCalls
→ VEP 115
→ 可审计人工硬过滤
→ ANNOVAR + 本地数据库统一宽表
→ TMB / HLA / 新抗原 / CNVkit / MSI / 覆盖度
→ 中文报告数据和Web交付包
```

同时，正常样本可以独立进入：

```text
Normal BQSR BAM
→ HaplotypeCaller gVCF/VCF
→ VEP + ANNOVAR
→ 胚系候选/ACMG SF/携带者/ClinPGx
→ 137个固定科普位点主动分型
→ 10个冻结PGS原始加权分
```

截至本次核对，各主要部分状态如下：

| 部分 | 当前状态 | 结论 |
|---|---|---|
| FASTQ到BQSR BAM | 已通过真实配对样本验证 | 可运行，支持断点续跑和单步调试 |
| 配对Mutect2 | 已通过真实样本验证 | 肿瘤和正常只做一次配对体细胞调用 |
| 污染/方向偏倚过滤 | 代码已接入 | 依赖common variants、pileup和方向模型资源完整性 |
| VEP 115 | 已运行真实样本 | 离线cache、FASTA和assembly必须一致 |
| ANNOVAR基础注释 | 已运行真实样本 | refGeneWithVer、avsnp151、dbscSNV11可用 |
| dbscSNV11阶段1A | `PASS` | 真实168变异项目验收完成 |
| dbNSFP 4.7c阶段1B | `BLOCKED_RESOURCE_FORMAT` | 不能作为ANNOVAR protocol直接使用；外部模块代码已封装，真实staging尚待完成 |
| 阶段1整体 | `PARTIAL` | 1A完成、1B阻塞；暂不进入正式SpliceAI阶段 |
| HLA*LA | 已通过真实样本 | 输出高分辨率/G-group及binding兼容HLA-I等位基因 |
| 新抗原 | 已通过真实样本 | 支持8-15mer、完整蛋白和NetMHCpan/MHCflurry共识 |
| CNVkit | project03续跑成功 | 当前使用匹配正常样本；仍缺同平台pooled normal参考和方法学验证 |
| MSI | 有真实输出 | 位点列表和阈值仍需按panel验证 |
| TMB | 有真实输出 | project03分母未验证，只能作为开发结果 |
| 胚系/科普/PGS | 已运行真实正常样本 | 只能作为候选和科普，不能自动发布临床结论 |
| 内部门户 | node9 29080当前在线 | Django/React任务、日志和结果管理已形成基础闭环 |
| BAM/IGV服务 | 当前未部署完成 | 29180离线，BAM registry目录不存在 |
| 对外报告站 | UI和3D报告已实现 | 仍含fallback/demo数据，尚未完全接入流水线真实report.json |
| Git发布 | v1仓库存在大量未提交改动；V2不是Git仓库 | 必须先整理提交策略，才能声明正式版本 |
| V2代码同步与微型端到端测试 | `PASS`（2026-08-08） | 本地与node9代码已同步；2个模拟体细胞真值均通过FASTQ→BQSR→Mutect2→VEP→ANNOVAR→人工过滤 |

---

## 1. 代码、服务器和数据位置

### 1.1 本地代码

| 路径 | 角色 | 当前状态 |
|---|---|---|
| `/Users/mac/Documents/wes/test_run_workspace` | 原始稳定开发工作区/Git工作树 | 有Git；最近提交为`82d905b Fix manual-filter exit cleanup`，但存在大量未提交和未跟踪改动 |
| `/Users/mac/Documents/wes/test_run_workspace_v2` | 注释升级V2独立工作区 | 无`.git`；用于阶段0/1、dbNSFP、统一主VCF和注释验收开发 |
| `/Users/mac/Documents/wes/gaomei_web` | 对外官网、报告页面和云端Django/React原型 | 无独立Git状态可用；公开UI未经用户确认不得随意修改 |
| `/Users/mac/Documents/wes/test_data` | 变异比较、外部报告对照和IGV差异分析资料 | 研究/审计材料，不是正式流水线输入目录 |

### 1.2 node9服务器

| 路径 | 作用 |
|---|---|
| `/PUBLIC/gomics/guofenghua/project/wes_pipeline` | 服务器主流程代码基线 |
| `/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation` | 注释升级V2服务器目录 |
| `/PUBLIC/gomics/guofenghua/envs/wes` | 六套Mamba prefix环境及manifest |
| `/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data` | GRCh38、VEP cache、HLA graph、蛋白FASTA及GATK资源 |
| `/PUBLIC/gomics/guofenghua/downloads/database` | ClinVar、gnomAD、PGS、CIViC、DGIdb、ClinPGx、dbNSFP等数据库 |
| `/PUBLIC/gomics/guofenghua/software/WES_pipline_software` | ANNOVAR、NetMHCpan等手动许可软件 |
| `/PUBLIC/gomics/guofenghua/project/project_02_zhuguoqing` | SH05677/SH05678真实配对样本验证项目 |
| `/PUBLIC/gomics/guofenghua/project/project_03_huizhiqing_1200` | 266681494肿瘤-正常1200基因项目 |

### 1.3 服务器环境

推荐环境由 `scripts/create_conda_envs.sh` 使用Mamba按prefix创建：

| 环境 | 主要软件/职责 |
|---|---|
| `big_wes_pipeline_env` | Python、Java 17、GATK 4.6.2.0、Picard 3.4.0、BWA、samtools、bcftools、fastp、mosdepth、MSIsensor-pro等 |
| `wes_vep_env` | Ensembl VEP 115 |
| `wes_snpeff_env` | SnpEff/SnpSift，使用兼容Java 21 |
| `wes_hla_env` | MHCflurry及其模型 |
| `wes_hla_typing_env` | HLA*LA及图资源 |
| `wes_cnv_env` | CNVkit 0.9.12及相关依赖 |

Manta为可选旧工具环境。NetMHCpan属于需许可的独立软件，不应提交二进制和许可数据到GitHub。

服务器仍会出现：

```text
bash: warning: setlocale: LC_ALL: cannot change locale (C.UTF-8)
```

这是服务器缺少对应locale的非致命警告；当前流程通过维护环境变量规避，不要求root修改系统locale。

---

## 2. 工作流架构

```mermaid
flowchart TD
    NQ["Normal FASTQ"] --> NP["QC / Trim / BWA / Dedup / BQSR"]
    TQ["Tumor FASTQ"] --> TP["QC / Trim / BWA / Dedup / BQSR"]
    NP --> HLA["HLA*LA typing"]
    NP --> GER["HaplotypeCaller germline"]
    NP --> M2["Paired Mutect2"]
    TP --> M2
    M2 --> MF["Orientation + contamination + FilterMutectCalls"]
    MF --> VEP["VEP 115"]
    VEP --> ANN["ANNOVAR + external databases"]
    ANN --> MAN["VEP后人工阈值过滤"]
    MAN --> NEO["Neoantigen 8-15mer + HLA binding"]
    MAN --> TMB["Strict TMB"]
    TP --> CNV["CNVkit matched normal"]
    TP --> MSI["MSIsensor-pro"]
    TP --> COV["Coverage"]
    GER --> GANN["Germline VEP/ANNOVAR"]
    GANN --> GINT["ACMG SF / carrier / ClinPGx"]
    NP --> PGS["137 loci + 10 PGS"]
    HLA --> DEL["Report JSON / PDF / Web delivery"]
    NEO --> DEL
    TMB --> DEL
    CNV --> DEL
    MSI --> DEL
    GINT --> DEL
    PGS --> DEL
```

设计原则：标准化主VCF是唯一变异全集；VEP、ANNOVAR和外部数据库只能按`variant_key`左连接，不能增加、删除或替换主变异集合。

---

## 3. 运行模式

### 3.1 单样本模式

输入一对FASTQ，完成QC、比对、BQSR、HaplotypeCaller、过滤和注释。适合胚系研发、模拟数据和无配对正常样本时的探索性分析。

### 3.2 肿瘤-正常配对模式

正常和肿瘤分别预处理到BAM，然后使用一次配对Mutect2。正常样本位于VCF样本列的前后顺序不是肿瘤/正常判断依据；流程通过样本ID显式指定肿瘤和正常。

生成项目后提供：

```text
run_<tumor>_vs_<normal>.sh normal
run_<tumor>_vs_<normal>.sh tumor
run_<tumor>_vs_<normal>.sh germline
run_<tumor>_vs_<normal>.sh somatic
```

无参数执行项目runner时会按预处理、配对体细胞和后续模块运行；仍保留`step`、`through`、`from`等单步调试接口。

### 3.3 配对正常样本胚系分支

配对项目自动生成独立germline config。HaplotypeCaller输出gVCF/VCF，再运行VEP、ANNOVAR、胚系候选解释和科普位点主动分型。

### 3.4 科普/PGS分支

WES普通VCF不会输出大量纯合参考位点，因此流程使用正常样本BAM对137个固定GRCh38位置主动分型。质量门槛为默认`DP >= 10`、`GQ >= 20`；PGS调用率低于80%停止计算。

---

## 4. 22步分析模块现状

| 步骤 | 模块 | 主要工具 | 状态和边界 |
|---|---|---|---|
| 1 | 原始FASTQ质控 | FastQC | 已使用 |
| 2 | 修剪 | fastp | 已使用 |
| 3 | 比对 | BWA-MEM | 已使用，包含read group |
| 4 | 排序索引 | samtools | 已使用 |
| 5 | 重复标记 | Picard/samtools | 已修复samtools版本参数兼容 |
| 5b | 比对后QC | Picard/samtools | 已修复Picard 3.4 `MINIMUM_PCT`参数 |
| 5c | BQSR | GATK | 已修复变量和BAM完整性问题；R图缺包为非致命 |
| 5d | HLA分型 | HLA*LA | 真实样本通过；首次graph索引耗时长，但不是每项目重复构建 |
| 6 | 变异检测 | HaplotypeCaller/Mutect2 | 单样本和配对模式分流 |
| 7 | 过滤 | GATK/bcftools | orientation、contamination和FilterMutectCalls |
| 7b | SnpEff | SnpEff/SnpSift | 可选；独立Java环境 |
| 7c | VEP | VEP 115 | 已运行真实样本 |
| 7f | 多库统一注释 | ANNOVAR/Python | 生成core/wide表；V2强化主集合和状态字段 |
| 7g | 胚系解释 | Python | ACMG SF、携带者、ClinPGx、单基因病候选 |
| 7h | 科普/PGS | GATK/Python | 137位置、10个冻结PGS |
| 7e | 人工硬过滤 | Python/bcftools | VEP后执行，逐位点保存通过/失败原因 |
| 7d | 新抗原 | Python/NetMHCpan/MHCflurry | 8-15mer和双工具共识 |
| 8 | CNV | CNVkit/mosdepth | matched normal优先；mosdepth仅能作深度QC |
| 9 | MSI | MSIsensor-pro | 有真实结果；位点列表和阈值需panel验证 |
| 10 | SV | Manta | 可选；project03最终输出未确认SV模块 |
| 11 | 覆盖度 | mosdepth/bedtools | 已修复HLA额外contig导致bedtools报错的问题 |
| 12 | TMB | Python/VEP | 严格筛选和独立分母审计 |
| 13 | 汇总 | MultiQC/文本报告 | 文本汇总可用；project03 MultiQC目录为空，仍需修复产物存在性检查 |

---

## 5. 体细胞变异过滤逻辑

### 5.1 GATK层

Mutect2输出不是最终可报告结果。流程包含或预留：

- 肿瘤/正常配对Mutect2；
- `LearnReadOrientationModel`方向偏倚模型；
- common-sites pileup；
- contamination估计；
- `FilterMutectCalls`；
- PoN和germline resource接口；
- 捕获区间padding，当前默认传播到Mutect2辅助步骤，已加入100 bp回归测试。

PoN仍需同平台正常队列构建，不能用单个正常样本代替。

### 5.2 VEP后人工候选阈值

当前开发阈值：

| 参数 | 阈值 |
|---|---:|
| TLOD | `>= 6.3` |
| Tumor DP | `>= 20` |
| Tumor ALT reads | `>= 5` |
| Tumor AF | `>= 2%` |
| Normal DP | `>= 20` |
| Normal ALT reads | `<= 2` |
| Normal AF | `<= 2%` |
| 最大群体AF | `<= 0.1%`；缺失暂按通过 |

每个条件都有独立布尔值和失败原因。该层是候选整理规则，不是致病性、分级或药物证据。

### 5.3 TMB层

TMB使用独立规则，只统计满足深度、VAF、正常样本、群体频率和VEP consequence要求的编码体细胞变异。TMB候选不能直接等同于患者报告候选。

---

## 6. 标准化主VCF和统一注释模型

V2要求先完成：

1. GRCh38 FASTA REF校验；
2. 多等位拆分；
3. indel左对齐和最小化；
4. 染色体命名统一；
5. 生成`GRCh38:chrom:pos:ref:alt`格式的`variant_key`；
6. 保存参考FASTA路径、版本和SHA256。

主VCF是唯一真值集合。注释输出分三层：

| 文件 | 作用 |
|---|---|
| `annotations_core.tsv` | VCF证据、VEP、ANNOVAR和坐标型外部数据库 |
| `annotations_wide.tsv` | core基础上追加CIViC、DGIdb、ClinPGx、mim2gene等知识上下文 |
| `variant_interpretation.tsv` | OncoKB前置候选、胚系分流和最终报告候选状态 |

字段前缀：

```text
VCF_*          原始调用和Tumor/Normal证据
VEP_*          Ensembl VEP
ANNOVAR_*      ANNOVAR协议字段
EXTERNAL_*     本地坐标/等位基因精确匹配资源
KNOWLEDGE_*    CIViC/DGIdb/ClinPGx/OMIM上下文
ONCOKB_*       预留的OncoKB查询结果
SOURCE_*       来源、版本和匹配状态
```

VEP失败或漏注释时，主变异仍保留，并记录：

```text
VEP_ANNOTATION_STATUS
VEP_ANNOTATION_ERROR
```

---

## 7. 当前数据库资源盘点

阶段0审计在node9识别到37项资源全部存在，但“文件存在”不等于“已启用或已验收”。

### 7.1 已接入/可用

| 资源 | 版本/状态 | 用途 |
|---|---|---|
| VEP cache | 115/GRCh38 | 转录本、Consequence、HGVS、蛋白改变、部分频率和PMID |
| ANNOVAR refGeneWithVer | 2025-03-03 | RefSeq结构和氨基酸改变 |
| ANNOVAR avsnp151 | 151 | rsID |
| ANNOVAR dbscSNV11 | 1.1 | ADA/RF剪接分数 |
| ClinVar | 本地snapshot | CLNSIG、疾病、review status、Allele ID等基础字段 |
| 1000 Genomes | 2019 GRCh38 | 总体和人群频率 |
| ChinaMAP | phase1_v1 | 中国人群频率 |
| CIViC | 2026-07-01 | 肿瘤知识和疗法上下文 |
| DGIdb | 本地snapshot | 基因-药物上下文 |
| ClinPGx | 本地snapshot | 胚系药物基因组学 |
| mim2gene | 本地snapshot | Gene-MIM映射 |
| gnomAD exomes | v4.1.1，chr1-22/X/Y分片存在 | AF/AC/AN等；实际registry启用和字段映射仍需验收 |
| PGS Catalog | 完整目录已下载，审计为not_used | 当前只冻结10个评分进入科普模块 |

### 7.2 代码支持但服务器资源状态仍需确认

| 资源 | 当前问题 |
|---|---|
| TogoVar | 代码和文档支持，但阶段0 node9 manifest没有对应条目，需要补资源或修正注册表 |
| SnpEff数据库 | 曾下载过，但每个新部署仍需检查对应GRCh38数据库和Java环境 |
| MSI位点列表 | 可由参考/捕获BED生成，但必须按panel单独验证 |
| CNV pooled normal reference | 当前缺少同平台多正常样本基线 |
| Mutect2 PoN | 当前缺少同平台正常队列PoN |
| TMB effective coding BED | 部分项目使用开发分母，尚未建立正式validated denominator |

### 7.3 尚未接入或受许可限制

| 资源 | 状态 |
|---|---|
| OncoKB | 候选策略和字段接口已写，API调用尚未正式启用；token不得写入代码或文档 |
| COSMIC | 缺少可合法使用的本地资源/许可 |
| ClinGen/Allele Registry | 未接入 |
| MONDO/Orphanet/HPO | 未接入完整疾病和表型体系 |
| SpliceAI | 尚未进入正式阶段2 |
| LOFTEE/gnomAD constraint | 未完成 |
| 文献解析 | 目前主要保留PMID，尚未系统展开标题、期刊、年份、DOI和证据作用 |

---

## 8. dbscSNV11与dbNSFP阶段验收

### 8.1 阶段0

状态：`PASS`。

- 资源manifest已生成；
- 记录版本、assembly、路径、大小、索引、来源和许可；
- node9审计发现37项资源存在。

### 8.2 阶段1A dbscSNV11

状态：`PASS`。

真实项目`SH05677_vs_SH05678`标准化主VCF为168个变异：

- VEP剪接候选：18；
- 真正适用的SNV：14；
- dbscSNV命中：11；
- 适用但未命中：3；
- 4个INDEL标记为`not_applicable_variant_type`；
- 新增key：0；
- 丢失key：0；
- 重复key：0；
- 非预期旧字段变化：0。

命中率分母必须使用14个真正适用SNV，不能使用全部18个候选。

### 8.3 阶段1B dbNSFP 4.7c

状态：`BLOCKED_RESOURCE_FORMAT`。正式阻塞原因：

```text
DBNSFP_HEADER_BODY_SCHEMA_MISMATCH_SUSPECTED
```

node9文件诊断：

| 检查项 | 结果 |
|---|---|
| TXT大小 | `75,732,680,296` bytes，约71GB |
| IDX大小 | `19,694,581` bytes |
| TXT SHA256 | `a06c5a3ff34b7b565f41f6612fd0866a4ddd21a525699329aec4e9ebae4570bb` |
| IDX SHA256 | `90579439cbc641919a38ebf81cc0d14c3021215671bdff57c977a47cb05174fe` |
| 表头 | 154个空白分隔字段、0个Tab |
| 正文 | 83,293,580行，全部131列、每行130个Tab |
| 抽样 | 前/中/尾3000行及25条染色体均为131列 |
| 正文列漂移 | 未发现 |
| 表头/正文差异 | 正文缺少23个分散字段 |

缺少的23列来自：

```text
Polyphen2_* (6)
VEST4_* (2)
REVEL_* (2)
ClinPred_* (3)
AlphaMissense_* (3)
CADD_* (3)
GenoCanyon_* (2)
LINSIGHT* (2)
```

删除这些表头名称后正好得到131列，并能与正文的MetaRNN、LIST-S2、DANN等数值类型对齐。这说明正文可能完整，但原始表头与正文结构不配套。

当前处理原则：

- 不修改71GB原文件；
- 不把旧IDX与新TXT混用；
- 不从其他版本复制表头；
- 不给正文人工补23个点；
- 不再把该资源作为ANNOVAR `dbnsfp47c` protocol；
- 独立模块命名为`EXTERNAL_DBNSFP`；
- 生成新BGZF副本和新Tabix索引后才能启用；
- 当前正文不存在的CADD、REVEL、AlphaMissense等字段必须标记为source unavailable，不能伪造。

V2本地已新增：

```text
scripts/external_dbnsfp.py
scripts/stage_external_dbnsfp.sh
tests/test_external_dbnsfp.py
docs/external_dbnsfp_module_zh.md
```

模块fixture已通过，但真实71GB staging、随机坐标查询、168变异真实项目和转录本对齐验收仍未完成，因此阶段1B不能改为PASS。

---

## 9. HLA和新抗原

### 9.1 HLA*LA

- 输入：正常样本dedup/BQSR BAM；
- 图：`PRG_MHC_GRCh38_withIMGT`；
- 首次`prepareGraph`和BWA索引可耗时数小时并使用大量内存；
- graph和extendedReferenceGenome索引是共享参考资源，不应每项目重建；
- 保留G-group/高分辨率调用；
- 同时转换HLA-A/B/C两字段等位基因供binding工具使用；
- WES不能保证所有位点都稳定达到8位分辨率。

### 9.2 新抗原逻辑

输入为VEP人工过滤后的VCF和Ensembl 115 protein FASTA。输出：

- 变异前后完整蛋白序列；
- 变异位置、上游、改变和下游序列；
- stop gained、start lost、frameshift、inframe和missense等变异处理；
- 8、9、10、11、12、13、14、15mer独立FASTA；
- 所有跨越突变位置的候选肽；
- NetMHCpan原始结果；
- MHCflurry原始结果；
- 共识表：`both_strong`、单工具强结合、weak supported等。

结合预测不等于免疫原性、肿瘤表达或临床疗效。后续还需要RNA表达、克隆性、抗原加工和人工复核。

---

## 10. 胚系、单基因病、药物基因组和PGS

### 10.1 当前胚系输出

- 全量胚系VCF/gVCF；
- VEP/ANNOVAR统一宽表；
- 单基因病候选；
- ACMG SF候选；
- 隐性遗传病携带者候选；
- ClinPGx精确rsID候选；
- VUS内部表；
- 中文Markdown报告。

`mim2gene`只提供Gene-MIM映射，不能单独生成疾病诊断。正式单基因病解释还需要ClinVar完整字段、ClinGen、MONDO、Orphanet、HPO、遗传方式、外显率和表型匹配。

### 10.2 遗传特征科普

当前首版固定面板：

- 138条面板记录；
- 137个唯一GRCh38位置；
- 2个直接位点：`ALDH2 rs671`、`ADH1B rs1229984`；
- 10个PGS：糖化血红蛋白、胆固醇、尿酸、胰岛素分泌、发色、胆红素代谢、尼古丁代谢、BMI、酒精摄入行为、多不饱和脂肪酸。

没有祖源匹配的参考分布时，只报告原始加权分、调用率、版本和限制，不输出高/中/低风险或人群百分位。

---

## 11. 患者级报告数据架构

不建议把`annotations_wide.tsv`直接展示给患者。推荐层次：

| 输出 | 面向对象 |
|---|---|
| `annotations_wide.tsv` | 生信和审核人员的完整审计表 |
| `variant_interpretation.tsv` | 候选筛选和人工审核层 |
| `report_variant_summary.tsv` | 患者报告体细胞变异表 |
| `germline_report.tsv` | 胚系和单基因病报告表 |
| `pgs_traits.tsv` | 科普/PGS独立表 |
| `neoantigen_consensus.tsv` | HLA和新抗原表 |
| `qc_metrics.tsv` | FASTQ、BAM、覆盖和污染质量表 |
| `cnv.tsv`、`msi.tsv`、`sv.tsv`、`tmb.tsv` | 各独立生物标志物模块 |

患者最终表最少需要：基因、报告转录本、HGVSg/HGVSc/HGVSp、变异类型、Tumor/Normal证据、TLOD、VAF、群体频率、ClinVar、精确肿瘤证据、药物/耐药、癌种、证据等级、数据库版本、人工审核状态和限制。

必须区分：

```text
exact_variant
protein_change
codon
gene_level
disease_level
drug_level
prediction_only
not_matched
source_unavailable
```

CIViC或DGIdb的`gene_context_only`不能被转换成“患者可用药”。

---

## 12. Web和云端系统现状

### 12.1 内部分析门户

代码位于V2的`web/`和`agent/`：

- Django：项目、任务、配置、日志、Artifacts、报告和权限；
- React：登录、Dashboard、项目、任务、实时日志、报告和系统页面；
- Agent：Linux节点执行任务、同步日志和交付文件；
- 配置使用白名单字段，保存不可变快照和SHA256；
- 本地用户数据库与未来云端用户数据库独立。

端口规划：

| 服务 | 端口 | 2026-08-08状态 |
|---|---:|---|
| 本机React内部管理端 | 28080 | 当前未运行 |
| 本机Django API | 28081 | 当前未运行 |
| node9内部分析门户 | 29080 | 当前在线，`/api/health/`返回`status=ok` |
| node9 BAM/nginx | 29180 | 当前连接拒绝，未启动 |
| 对外官网临时端口 | 18080 | 独立于内部分析门户，不应混用 |

### 12.2 BAM和IGV设计

目标设计是每个项目发布软链接：

```text
wes_bam_registry/<project>/<pair>/tumor/<sample>.bam
wes_bam_registry/<project>/<pair>/normal/<sample>.bam
```

内部nginx通过HTTP Range提供完整BAM；公网只上传最终报告位点的tumor/normal mini-BAM。外网客户只能在线查看，不允许下载BAM；本地生信人员可查看和下载授权范围内数据。

本次实查：预期的`/PUBLIC/gomics/guofenghua/project/wes_bam_registry`不存在，29180离线。因此该部分目前是“代码和部署模板存在，服务器未完成落地”。

### 12.3 对外高美Web

路径：`/Users/mac/Documents/wes/gaomei_web`。

已实现：

- Django报告模型和API；
- React报告详情页；
- 健康概览、专业注释、数据与质控、遗传与单基因病四个工作区；
- ECharts图表；
- 3D人体器官模型`tumor_web_0.10.glb`；
- 器官颜色、气泡、连线、hover高亮、旋转和详情；
- 报告加载动画和移动端适配。

尚未完成：

- Dashboard仍使用`sampleProjects`模拟数据；
- 没有真实`organ_risks`时使用fallback器官分值；
- 流水线`report.json`尚未完全映射到对外Django模型；
- PDF水印、下载审计、分析员审核、管理员审核和发布版本链未完成；
- 腾讯云正式部署、HTTPS、Nginx、MySQL、通知和对象存储尚未完成；
- 公开官网UI是用户已确认的设计，未经要求不得修改。

### 12.4 目标云架构

- FASTQ、完整BAM、参考数据库和计算只在Linux本地/node9；
- 云端保存结构化报告、PDF、最终突变表、图片和mini-BAM；
- 本地Agent主动通过HTTPS出站同步，不让云端直接读取内网；
- 云端支持管理员、分析员、审核员、客户角色；
- 客户只能查看被授权项目；
- 项目可关联多个客户；
- 报告发布流程：分析员审核→管理员审核→正式发布；
- 登录、查看、下载、审核和重跑均记录审计日志；
- 当前FRP方案暂未启用。

---

## 13. 真实样本验证

### 13.1 project02：SH05677 vs SH05678

用途：首个真实tumor-normal完整流程和外部报告差异审计。

已推动修复：

- Picard 3.4参数兼容；
- samtools markdup版本兼容；
- BQSR变量、BAM完整性和R绘图非致命处理；
- HLA*LA graph与索引一次性准备；
- VEP cache和输入空VCF处理；
- Mutect2 interval padding 100；
- NEDD4L边界位点漏检问题；
- HLA额外contig导致bedtools覆盖度报错；
- CNVkit matched normal；
- MSI输出陈旧文件污染；
- 外部报告差异、IGV和BLAST解释页面。

该项目也用于阶段1A真实注释验收：标准化主集合168条，dbscSNV11通过。

### 13.2 project03：266681494肿瘤-正常1200基因项目

样本：

```text
Tumor:  266681494DCFSM311T
Normal: 266681494DCFBM312N
```

原BED经过hg19→hg38 liftover，当前TMB分母使用：

```text
resources/liftover/Q1360_v1.0.0.hg38.bed
```

项目最终通过续跑完成。首次完整日志在CNV步骤因旧项目快照缺少`run_cnvkit_env.sh`失败，之后补齐并从步骤8/9续跑成功；历史失败日志保留用于审计。

关键结果：

| 指标 | 结果 |
|---|---:|
| VEP/统一注释记录 | 462 |
| 知识库增强记录 | 461/462 |
| VEP后人工过滤通过 | 243 |
| 人工过滤失败 | 219 |
| 新抗原来源记录 | 66 |
| 8-15mer候选肽 | 2,278 |
| 6个HLA-I等位基因×候选肽binding记录 | 13,668 |
| TMB纳入变异 | 76 |
| TMB排除变异 | 167 |
| TMB分母 | 2.462231 Mb |
| TMB开发结果 | 30.8663 mut/Mb |

HLA-I binding等位基因：

```text
HLA-A*24:04
HLA-A*30:01
HLA-B*13:02
HLA-B*54:01
HLA-C*01:02
HLA-C*06:02
```

已生成：配对VCF、VEP、ANNOVAR/core/wide表、人工过滤VCF与审计表、NetMHCpan/MHCflurry、新抗原FASTA、CNVkit CNR/CNS/call/VCF、MSI、覆盖度、TMB、文本汇总、正常样本胚系宽表、胚系Markdown和科普/PGS结果。

重要限制：

- `denominator_validated=False`，因此30.87 mut/Mb不能作为正式临床TMB；
- MultiQC目录在最终汇总时为空，日志虽然打印预期路径，但产物存在性未验证；
- SV结果未在本次最终目录核实；
- project03使用的是运行时项目快照，不自动获得V2之后的新代码。

---

## 14. 自动测试和验收

本地V2当前已通过：

- 所有Shell脚本`bash -n`；
- 所有Python文件语法编译；
- MSI陈旧输出回归；
- HLA*LA结果解析；
- CNVkit matched-normal命令回归；
- VEP后人工过滤阈值；
- Mutect2 100bp interval padding传播；
- Web交付JSON契约；
- 交付manifest和SHA256；
- VEP/ANNOVAR统一合并；
- NetMHCpan/MHCflurry共识；
- BAM registry软链接发布代码；
- 阶段1 variant_key、数值、缺失率和转录本验收；
- EXTERNAL_DBNSFP schema和查询fixture。

最近一次本地结果：

```text
注释升级单元测试11个全部通过
15组轻量回归全部通过
EXTERNAL_DBNSFP 3个测试全部通过
微型肿瘤-正常测试3个全部通过
```

2026-08-08同步到node9后，服务器目录
`/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation`也完成了对应服务器端回归和真实GRCh38微型配对FASTQ端到端测试。同步仅覆盖本轮显式审阅的配置、注释模块、测试和文档；被覆盖文件备份在：

```text
/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation/.codex_backups/20260808_external_dbnsfp
/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation/.codex_backups/20260808_tiny_tn_e2e
/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation/.codex_backups/20260808_project_snapshot_fix
```

微型端到端验收目录：

```text
/PUBLIC/gomics/guofenghua/project/wes_v2_smoke_tests/tiny_tn_v2_20260808_03
```

该测试每个样本包含990对150 bp模拟reads，覆盖TP53、BRCA1和ERBB2/HER2三个区域；肿瘤样本包含TP53和ERBB2/HER2两个已知SNV。最终验收结果：

| 验收层级 | VCF记录数 | 真值命中 |
|---|---:|---:|
| Mutect2 raw | 2 | 2/2 |
| FilterMutectCalls filtered | 2 | 2/2 |
| Mutect2 PASS | 2 | 2/2 |
| VEP 115 | 2 | 2/2 |
| VEP后人工硬过滤 | 2 | 2/2 |

同时完成ANNOVAR `refGeneWithVer + avsnp151 + dbscSNV11`、76项本地资源查询、统一宽表、阶段1一致性验收、覆盖度和最终汇总。新抗原模块输出92条8-15mer候选肽记录。测试过程中发现并修复：

1. 新项目快照误复制`audit/`大型运行资料；现已增加快照排除规则和回归测试。
2. dbscSNV11预检错误期待`ada_score/rf_score`；现按官方ANNOVAR字段`dbscSNV_ADA_SCORE/dbscSNV_RF_SCORE`校验，并检查表头/正文列数一致。
3. 模拟FASTQ的ALT证据原先只有单一F1R2方向，导致TP53被`orientation`过滤；现模拟双模板方向并保持目标位点信息性reads中的预期AF。

自动验收文件：

```text
/PUBLIC/gomics/guofenghua/project/wes_v2_smoke_tests/tiny_tn_v2_20260808_03/validation/tiny_tn_validation.json
/PUBLIC/gomics/guofenghua/project/wes_v2_smoke_tests/tiny_tn_v2_20260808_03/validation/tiny_tn_validation.tsv
/PUBLIC/gomics/guofenghua/project/wes_v2_smoke_tests/tiny_tn_v2_20260808_03/validation/tiny_tn_validation.md
```

服务器回归通过同样不代表71 GB dbNSFP真实资源已启用。阶段1B仍保持`BLOCKED_RESOURCE_FORMAT`，必须完成独立staging、坐标抽查、168变异真实项目、转录本数组对齐和合并一致性验收后才能改为PASS。

测试通过只表示代码级回归通过，不等于所有真实数据库、癌种和panel都完成方法学验证。

---

## 15. 当前已知问题和技术债

### P0：阻止临床/正式生产

1. 缺少同平台Mutect2 PoN。
2. 缺少正式germline common AF resource或需要确认当前资源的完整性。
3. 缺少捕获panel验证的TMB有效编码区分母和阈值。
4. 缺少同平台CNV pooled normal reference、纯度/ploidy验证和正交验证规则。
5. MSI位点和阈值尚未按panel验证。
6. OncoKB和COSMIC尚未正式接入。
7. 单基因病缺少完整ClinGen/MONDO/Orphanet/HPO和ACMG证据体系。
8. 报告尚无正式电子签名、发布审批和版本冻结。
9. 尚无系统性的样本身份核验、性别核验、交叉污染和样本交换阻断规则。

### P1：高优先级工程问题

1. dbNSFP阶段1B真实staging和查询验收未完成。
2. VEP `--everything`字段需要审计MANE Plus Clinical、APPRIS、TSL、CCDS、transcript/gene version等是否解析到宽表。
3. 需要完成ClinVar germline、somatic oncogenicity、somatic clinical impact三层拆分。
4. `report_variant_summary.tsv`尚未形成最终稳定schema。
5. OncoKB查询执行器、缓存、限流、错误恢复和原始JSON留存未完成。
6. 文献解析只到PMID入口。
7. MultiQC空目录仍可能被最终汇总写成“报告已生成”。
8. node9 29180 BAM服务和registry未落地。
9. 对外Dashboard仍包含模拟项目。
10. V2目录不是Git仓库，v1工作树又有大量未提交改动，版本治理不清晰。

### P2：产品化与体验

1. 云端Django和本地Django的数据模型/迁移策略尚未统一。
2. 客户项目授权、30天链接有效期、水印和下载审计未完成。
3. 企业微信/短信/邮件通知未实现。
4. PDF排版、Logo、审核人、签名和报告编号尚需正式模板。
5. 3D器官分数没有经过医学定义，当前只能称为“证据关注度”，不能称疾病风险概率。
6. PGS缺少祖源匹配参考分布。

---

## 16. 推荐的下一阶段顺序

### 阶段1：完成EXTERNAL_DBNSFP真实验收

```text
只读原始TXT
→ 生成131列schema sidecar
→ 流式生成独立BGZF副本
→ 新建Tabix索引
→ 格式/随机坐标fixture
→ 168变异真实项目
→ 字段范围和转录本匹配
→ variant_key及旧字段稳定性
→ 阶段1B PASS/PARTIAL结论
```

### 阶段2：VEP完整性审计和SpliceAI

- 先确认VEP原始CSQ已有但宽表遗漏的字段；
- 再接SpliceAI；
- 不把dbscSNV和SpliceAI合成一个黑盒分数。

### 阶段3：ClinVar增强

拆分胚系临床意义、体细胞致癌性和体细胞临床影响，增加release和冲突状态。

### 阶段4：临床候选解释层

稳定`variant_interpretation.tsv`，区分TMB候选、OncoKB查询候选、胚系复核候选和最终报告候选。

### 阶段5：OncoKB

使用运行时私有token、OncoTree癌种、缓存和raw JSON。查询后再决定`REPORT_CANDIDATE_FINAL`，避免循环依赖。

### 阶段6：患者报告表和文献表

建立固定schema、证据范围、版本和人工审核状态，再接HTML/PDF/云端页面。

### 阶段7：服务器和云端闭环

- 部署29180和BAM registry；
- 用project03生成真实report.json和mini-BAM；
- 替换Dashboard模拟数据；
- 实现分析员/管理员审核；
- 最后接腾讯云HTTPS主动同步。

---

## 17. 希望高级模型重点审查的问题

1. 当前154/131列dbNSFP推断和`EXTERNAL_DBNSFP`路线是否足够安全，是否建议直接放弃4.7c并采用官方5.3a专用解析器。
2. 患者级体细胞报告候选的质量、功能、癌种和证据规则应该如何分层，避免TMB规则替代临床报告规则。
3. ClinVar、CIViC、OncoKB、COSMIC、DGIdb之间如何定义`match_scope`和证据优先级。
4. VEP报告转录本的优先级是否应固定为MANE Select→MANE Plus Clinical→疾病专用转录本→canonical/APPRIS。
5. WES胚系单基因病如何建立ACMG证据计算和人工复核边界。
6. PGS在缺少祖源匹配参考分布时，报告中允许展示到什么程度。
7. 3D器官“证据关注度”应该如何由真实结果生成，避免误导为患病概率。
8. project03的TMB分母和1200基因panel应该如何建立验证方案。
9. CNVkit matched normal与pooled normal reference的正式验证设计。
10. 在不上传FASTQ和完整BAM的条件下，本地Agent与腾讯云Django的最小安全数据契约。

---

## 18. 关键文档索引

```text
docs/stage0_stage1_status_zh.md
docs/external_dbnsfp_module_zh.md
docs/patient_wes_annotation_inventory_zh.md
docs/current_annotation_master_table_zh.md
docs/current_annotation_master_schema.tsv
docs/current_report_capabilities_zh.md
docs/annotation_database_status_zh.md
docs/annotation_upgrade_execution_plan_v2_zh.md
docs/oncokb_candidate_policy_v2_zh.md
docs/web_architecture_zh.md
docs/local_portal_development_zh.md
docs/node9_portal_deployment_zh.md
docs/internal_bam_browser_zh.md
docs/complete_wes_report_demo_zh.md
```

审计结果：

```text
audit/stage1_node9_results/stage0/database_manifest.tsv
audit/stage1_node9_results/stage0/database_manifest.json
audit/stage1_node9_results/stage1a_dbscsnv11/
audit/stage1_node9_results/stage1b_dbnsfp47c/
```

---

## 19. 最终状态声明

当前项目可以完成研发用途的真实配对WES主流程，并已经在两组真实项目上经历大量错误修复和续跑验证。它已经具备成为稳定平台的主体结构，但“代码能跑通”与“临床生产级”之间仍存在PoN、panel验证、CNV/MSI/TMB基线、数据库许可、临床证据体系、报告审核和版本治理等关键差距。

最准确的定位是：

> 一个已经具备真实样本端到端能力、注释和报告架构较完整、可继续产品化的WES研发平台；不是已经完成临床验证的诊断系统。
