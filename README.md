# GAOMEI WES

<p align="center">
  <img src="docs/assets/wes-v1-banner.png" alt="GAOMEI WES tumor-normal analysis workflow" width="100%">
</p>

<p align="center">
  <strong>面向肿瘤-正常配对与单样本分析的可复现 WES 工作流</strong>
</p>

<p align="center">
  <a href="https://github.com/Defphoenix/gaomei_wes/releases/tag/v3.0.0"><img src="https://img.shields.io/badge/release-v3.0.0-0f766e?style=for-the-badge" alt="release v3.0.0"></a>
  <a href="https://github.com/Defphoenix/gaomei_wes/actions/workflows/code-tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/Defphoenix/gaomei_wes/code-tests.yml?branch=main&amp;style=for-the-badge&amp;label=code%20tests" alt="code tests"></a>
  <a href="#2-使用-mamba-创建环境"><img src="https://img.shields.io/badge/install-Mamba%20%7C%20Conda-44A833?style=for-the-badge&amp;logo=anaconda&amp;logoColor=white" alt="install with Mamba or Conda"></a>
  <img src="https://img.shields.io/badge/platform-Linux%20x86__64-FCC624?style=for-the-badge&amp;logo=linux&amp;logoColor=black" alt="Linux x86_64">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/GATK-4.6.2.0-6b7280?style=flat-square" alt="GATK 4.6.2.0">
  <img src="https://img.shields.io/badge/Ensembl%20VEP-115-2563eb?style=flat-square" alt="Ensembl VEP 115">
  <img src="https://img.shields.io/badge/annotation-VEP%20%2B%20ANNOVAR-0f766e?style=flat-square" alt="VEP and ANNOVAR">
  <img src="https://img.shields.io/badge/reference-GRCh38-0891b2?style=flat-square" alt="GRCh38">
  <img src="https://img.shields.io/badge/CNVkit-0.9.12-d97706?style=flat-square" alt="CNVkit 0.9.12">
  <img src="https://img.shields.io/badge/HLA-HLA*LA%20%2B%20MHCflurry%20%2B%20NetMHCpan-db2777?style=flat-square" alt="HLA-LA MHCflurry and NetMHCpan">
  <img src="https://img.shields.io/badge/use-research%20only-b91c1c?style=flat-square" alt="research use only">
</p>

<p align="center">
  <strong>中文</strong> | <a href="README_EN.md">English</a> |
  <a href="#代码阅读入口">v3.0 代码导航</a> |
  <a href="docs/install_update_zh.md">安装与升级</a> |
  <a href="docs/software_database_inventory.md">软件与数据库</a>
</p>

这是一个以 Shell/Python 实现、可在 Linux 服务器直接部署的 WES 分析项目，支持单样本
胚系检测和肿瘤-正常配对体细胞检测，并保留单步调试入口。当前版本适合研发、
benchmark 和流程验证；正式临床或工业交付前仍需完成 PoN、CNV/MSI
基线、临床知识库和队列级验证。当前已接入 Mutect2 污染/方向偏倚校正、
HLA*LA 分型和严格 VEP TMB，但仍须使用本实验体系验证。详细审计见
[流程审计与更新路线](docs/pipeline_audit_zh.md)。首次部署或升级请先看
[安装与版本更新指南](docs/install_update_zh.md)。
从全新环境开始复测请使用
[全新安装与真实配对样本复测手册](docs/clean_reinstall_revalidation_zh.md)。
当前源码版本为 `3.0.0`，变更记录见 [CHANGELOG](CHANGELOG.md)。v1.0 的历史设计与
首轮真实样本验证仍保存在 [v1.0版本说明](docs/V1.0_zh.md)。

## 代码阅读入口

这一节是给新开发者、代码审查工具和AI代码分析工具的最短导航。仓库不包含患者
FASTQ/BAM、参考基因组、VEP cache、HLA graph、大型注释数据库、模型或API密钥。
这些资源必须通过项目配置显式指向服务器路径。

| 目的 | 首先阅读 | 说明 |
|------|----------|------|
| 理解总调度 | `run_pipeline.sh` | 解析 `check/status/step/from/through/all`，加载配置并调用编号步骤 |
| 理解默认配置 | `config.sh` | 工具、数据库、阈值和模块开关的基础默认值，不应写患者密钥 |
| 创建分析项目 | `scripts/create_wes_project.sh` | 单样本或配对模式统一入口 |
| 理解配对项目 | `scripts/create_tumor_normal_project.sh` | 生成 normal、tumor、somatic 配置和项目 runner |
| 理解体细胞主链 | `scripts/06_variant_calling.sh` 至 `scripts/07f_annovar_merge.sh` | Mutect2、过滤、VEP、人工过滤、多数据库宽表和OncoKB |
| 理解胚系主链 | `scripts/07g_germline_interpretation.sh` | ClinVar/ClinGen/ClinPGx、遗传病和遗传肿瘤候选 |
| 理解新抗原 | `scripts/07d_neoantigen.sh`、`scripts/neoantigen_from_vep.py` | 8-15mer候选肽及双binding预测器 |
| 理解报告交付 | `scripts/render_gaomei_clinical_report.py`、`scripts/prepare_web_delivery.sh` | 中文PDF、JSON/TSV、mini-BAM与交付清单 |
| 理解本地门户 | `web/`、`agent/` | Django/React任务管理、Linux分析节点和文件权限边界 |
| 理解云端桥接 | `scripts/cloud_bridge.py`、`docs/cloud_bridge_zh.md` | 云端下发结构化任务，本地轮询、执行和回传状态/报告 |
| 运行代码验收 | `scripts/run_code_tests.sh` | Shell/Python语法、fixture、项目生成、注释、报告和Web契约回归 |

### 配置与数据的唯一来源

1. `config.sh` 提供可移植默认值。
2. 每个项目的 `configs/*.config.sh` 保存该次分析的样本、参考文件、环境和模块开关。
3. 命令行只选择配置与执行范围，不应在编号步骤里硬编码服务器路径。
4. 规范化、拆分、REF校验后的 GRCh38 VCF 是变异主集合；VEP、ANNOVAR、
   EXTERNAL_DBNSFP 和其他知识库均按 `variant_key=GRCh38:chrom:pos:ref:alt` 左连接。
5. VEP未命中的主集合变异仍保留，并记录注释状态；TMB、新抗原和患者报告各自有独立
   候选规则，不应相互代替。
6. OncoKB采用两阶段候选：先生成 `ONCOKB_QUERY_CANDIDATE`，查询并保留原始JSON后，
   再生成 `REPORT_CANDIDATE_FINAL`。Token只能来自环境变量或权限受控的服务器文件。

推荐阅读顺序：本 README → `docs/install_update_zh.md` →
`docs/V3_NODE9_MANUAL_TEST_zh.md` → `docs/current_annotation_integration_zh.md` →
`docs/current_report_capabilities_zh.md`。更完整的历史状态与风险边界见
`docs/project_status_handoff_20260808_zh.md`，其中部分状态是当日快照，以当前代码、
`VERSION` 和最新验收报告为准。

### 本地计算与云端报告门户

仓库现包含独立的 [`web/`](web/) Django服务、React内部管理端和
[`agent/`](agent/) Linux分析节点。管理端沿用高美Web登录页和Dashboard设计，但不修改或
复制公开官网路由。FASTQ、完整BAM、参考数据库和中间结果保留在本地；标准交付包包含
结构化报告、中文PDF、最终报告突变表、运行日志、配置快照和用于IGV.js复核的
tumor/normal小BAM。当前先完成本地闭环，不启用FRP。启动和扩展说明见
[`docs/local_portal_development_zh.md`](docs/local_portal_development_zh.md)，整体架构见
[`docs/web_architecture_zh.md`](docs/web_architecture_zh.md)。

当前生产注释资源、统一大表字段前缀及dbNSFP/PGS可选策略见
[多数据库注释整合说明](docs/current_annotation_integration_zh.md)。

两套突变结果需要按 HGVS 和捕获 BED 进行差异审计时，可使用
[`scripts/compare_variant_reports.py`](scripts/compare_variant_reports.py)。脚本输出逐条对齐
TSV、Excel 工作簿和中文 HTML 汇报，并明确区分“BED 外”与“因缺少基因组坐标而无法判定”。

### 真实配对样本回归状态

2026-07 已完成一组真实 WES tumor-normal 数据的端到端研发验证。该次验证推动了
以下修复，并已加入自动回归测试：BQSR BAM 完整性检查、Picard 3.4 参数兼容、
VEP cache 路径校验、MSIsensor 原始结果与生成摘要隔离、Mutect2 正式下采样参数、
CNVkit matched-normal 基线，以及可选的 bedtools 慢速交叉统计。PoN、gnomAD
AF-only resource、同平台 CNV pooled reference 和经过 panel 验证的 MSI/TMB 阈值
仍属于正式上线前必须补齐的队列资源。

## 流程总览

```mermaid
flowchart LR
    NF[Normal FASTQ] --> NP[QC / BWA / Dedup / BQSR]
    TF[Tumor FASTQ] --> TP[QC / BWA / Dedup / BQSR]
    NP --> HLA[HLA*LA typing]
    NP --> M2[Paired Mutect2]
    TP --> M2
    M2 --> VF[Contamination / Orientation / Filter]
    VF --> NV[Normalize / split / REF check / variant_key]
    NV --> VEP[VEP annotation]
    NV --> ANN[ANNOVAR annotation]
    NV --> DNS[EXTERNAL_DBNSFP query]
    VEP --> MF[Auditable manual threshold filter]
    VEP --> WIDE[Source-prefixed wide table]
    ANN --> WIDE
    DNS --> WIDE
    WIDE --> OKB[OncoKB candidate / API / raw JSON]
    OKB --> FINAL[Final report candidates]
    MF --> NEO[Neoantigen / HLA binding]
    MF --> TMB[Strict consequence TMB]
    TP --> OTHER[CNV / MSI / SV / Coverage]
    HLA --> REPORT[Chinese JSON / HTML / PDF delivery]
    NEO --> REPORT
    TMB --> REPORT
    OTHER --> REPORT
    FINAL --> REPORT
```

配对模式不会为两份 BAM 分别重复调用变异：

```text
Normal FASTQ -> Normal BQSR BAM -> HLA typing
                               -> Germline gVCF/VCF -> VEP + ANNOVAR -> 遗传病候选报告
                               -> 137个固定位置主动分型 -> 单位点科普 + 小型PGS原始分
Tumor FASTQ  -> Tumor BQSR BAM
Normal BQSR BAM + Tumor BQSR BAM -> 一次 paired Mutect2 -> 后续体细胞分析
```

生成的 `normal` 和 `tumor` 子命令由 `through 5d` 限定在预处理阶段；
`germline` 使用正常样本单独运行 HaplotypeCaller、VEP、ANNOVAR和遗传病解释，
`somatic` 则使用肿瘤与正常BAM运行配对Mutect2。肿瘤样本不会重复生成
tumor-only VCF。

### 平台与发布边界

| 项目 | v3.0 状态 |
|------|-----------|
| Mamba / Conda | 官方推荐安装方式，按 prefix 创建六套隔离环境 |
| Linux x86_64 | 生产部署目标；HLA*LA 和服务器真实样本验证基于 Linux |
| macOS | 支持代码开发和小型模拟测试；HLA*LA 等 Linux 工具不保证完整运行 |
| Debian / Ubuntu | 通常可通过 Mamba 部署，但当前不是 Debian 官方软件包 |
| Galaxy / European Galaxy | 尚未提供 Galaxy tool wrapper，也未发布到 European Galaxy server |
| 临床使用 | 当前仅限科研、研发和流程验证，不可直接用于临床诊断 |

> 徽章只描述已经实现或验证的能力。等完成 Debian 打包或 Galaxy tool wrapper
> 后，再添加对应的官方安装徽章和 Galaxy server 标识。

## 分析模块 (共22步)

| 步骤 | 脚本 | 工具 | 模块 | 说明 |
|------|------|------|------|------|
| 1 | `01_fastqc.sh` | FastQC | 质控 | 原始数据质量评估 |
| 2 | `02_trim.sh` | fastp / Trimmomatic | 质控 | Adapter去除 & 低质量过滤 |
| 3 | `03_align.sh` | BWA-MEM | 比对 | 序列比对到参考基因组 |
| 4 | `04_sort_index.sh` | Samtools | 比对 | BAM排序和索引 |
| 5 | `05_mark_duplicates.sh` | Picard / Samtools | 比对 | 标记PCR重复 |
| 5b | `05b_post_align_qc.sh` | Picard, Samtools, Qualimap | QC | 插入片段大小、GC偏差、文库复杂度 |
| 5c | `05c_bqsr.sh` | GATK BQSR | 校准 | 碱基质量分数重校准 |
| 5d | `05d_hla_typing.sh` | HLA*LA | HLA | WES BAM高分辨率G-group分型，并生成binding兼容等位基因 |
| 6 | `06_variant_calling.sh` | GATK HC / Mutect2 | 变异 | SNV/InDel检测 |
| 7 | `07_variant_filter.sh` | GATK, BCFtools | 变异 | LearnReadOrientationModel、污染估计和Mutect2过滤 |
| 7b | `07b_snpeff.sh` | SnpEff, SnpSift | 注释 | 功能注释；可选叠加ClinVar/COSMIC |
| 7c | `07c_vep.sh` | Ensembl VEP | 注释 | 转录本后果、SIFT/PolyPhen、已知变异；CADD/REVEL需插件数据 |
| 7f | `07f_annovar_merge.sh` | ANNOVAR, Python | 注释 | ANNOVAR多数据库注释，并与VEP按GRCh38变异键生成来源前缀总表 |
| 7g | `07g_germline_interpretation.sh` | Python | 胚系解释 | 单基因病、ACMG SF、携带者、ClinPGx和趣味性状候选表及中文Markdown报告 |
| 7h | `07h_educational_traits.sh` | GATK + Python | 遗传特征科普 | 137个固定位置主动分型，输出单位点科普、PGS逐位点质控和原始加权分 |
| 7e | `07e_manual_filter.sh` | Python, BCFtools | 变异 | VEP后按配对证据和群体AF执行可审计人工硬过滤 |
| 7d | `07d_neoantigen.sh` | Python, MHCflurry, NetMHCpan | 新抗原 | 从VEP注释VCF生成候选肽，并输出双预测器原始结果和共识表 |
| 8 | `08_cnv.sh` | CNVkit / mosdepth | CNV | 有matched/pooled normal时运行CNVkit；否则仅输出明确标注的depth QC |
| 9 | `09_msi.sh` | MSIsensor-pro | MSI | 微卫星不稳定性检测 |
| 10 | `10_sv.sh` | Manta | SV | 结构变异 (缺失/插入/倒位/易位) |
| 11 | `11_coverage.sh` | mosdepth, bedtools | 覆盖度 | 目标区域深度统计 |
| 12 | `12_tmb.sh` | Python, VEP CSQ | TMB | 配对证据、群体频率和有效编码区严格TMB计算 |
| 13 | `13_final_summary.sh` | MultiQC | 汇总 | 综合QC报告 + 全模块汇总 |

## 项目结构

```
mutation_pipeline/
├── config.sh                     # 配置文件 (运行前必须修改!)
├── run_pipeline.sh               # 主控脚本
├── scripts/
│   ├── utils.sh                  # 公共工具函数
│   ├── 01_fastqc.sh              # FastQC质控
│   ├── 02_trim.sh                # 数据修剪
│   ├── 03_align.sh               # BWA比对
│   ├── 04_sort_index.sh          # 排序索引
│   ├── 05_mark_duplicates.sh     # 标记重复
│   ├── 05b_post_align_qc.sh     # 比对后QC
│   ├── 05c_bqsr.sh              # BQSR校准
│   ├── 05d_hla_typing.sh        # HLA*LA分型
│   ├── prepare_hlala_graph.sh    # HLA*LA graph校验、链接和prepare
│   ├── 06_variant_calling.sh     # 变异检测
│   ├── 07_variant_filter.sh      # 变异过滤
│   ├── 07b_snpeff.sh            # SnpEff注释
│   ├── 07c_vep.sh               # VEP注释
│   ├── 07f_annovar_merge.sh     # ANNOVAR注释与VEP统一总表
│   ├── merge_variant_annotations.py # 来源前缀注释合并
│   ├── prepare_annovar_databases.sh # ANNOVAR核心数据库准备
│   ├── 07e_manual_filter.sh     # VEP后人工硬过滤
│   ├── manual_filter_vep.py     # 阈值过滤与逐位点审计
│   ├── 07d_neoantigen.sh        # 新抗原候选肽
│   ├── neoantigen_from_vep.py   # VEP CSQ解析和肽段生成
│   ├── 08_cnv.sh                # CNV分析
│   ├── 09_msi.sh                # MSI检测
│   ├── 10_sv.sh                 # 结构变异
│   ├── 11_coverage.sh           # 覆盖度分析
│   ├── 12_tmb.sh                # TMB计算
│   ├── tmb_from_vep.py          # 严格VEP TMB筛选
│   └── 13_final_summary.sh      # 汇总报告
├── data/                         # 原始FASTQ数据
├── results/                      # 分析结果
│   ├── fastqc/                   # FastQC报告
│   ├── trimmed/                  # 修剪后FASTQ
│   ├── aligned/                  # BAM比对文件
│   ├── post_align_qc/            # 比对后QC指标
│   ├── bqsr/                     # BQSR校准BAM
│   ├── hla_typing/               # HLA完整分型和binding等位基因
│   ├── variants/                 # 原始变异结果
│   ├── annotation/               # 注释结果 (SnpEff/VEP)
│   ├── neoantigen/               # 新抗原候选肽和HLA预测
│   ├── cnv/                      # CNV分析结果
│   ├── sv/                       # 结构变异结果
│   ├── msi/                      # MSI检测结果
│   ├── coverage/                 # 覆盖度分析
│   ├── tmb/                      # TMB计算结果
│   ├── summary/                  # 综合报告
│   └── multiqc/                  # MultiQC报告
├── logs/                         # 运行日志
└── README.md                     # 本文件
```

## 快速开始

推荐服务器使用方式是：`git clone` 本仓库，使用 `mamba` 按 prefix 创建环境，
之后所有项目都引用同一套环境。服务器部署、混样 benchmark、项目自动生成请看:

```text
docs/install_update_zh.md
docs/server_deployment_and_mix_test.md
```

### 1. 获取代码

```bash
git clone git@github.com:Defphoenix/gaomei_wes.git
cd gaomei_wes
```

如果服务器没有配置 GitHub SSH，也可以使用 HTTPS:

```bash
git clone https://github.com/Defphoenix/gaomei_wes.git
cd gaomei_wes
```

后续本地更新后，服务器只需要在仓库目录执行：

```bash
git pull
bash scripts/create_conda_envs.sh \
  --env-root /PUBLIC/gomics/guofenghua/envs/wes \
  --mamba-bin mamba \
  --production \
  --update-existing
```

### 2. 使用 mamba 创建环境

```bash
bash scripts/create_conda_envs.sh \
  --env-root /PUBLIC/gomics/guofenghua/envs/wes \
  --mamba-bin mamba \
  --production
```

上面的推荐命令会创建六个 prefix 环境:

```bash
big_wes_pipeline_env   # 主流程: fastqc/fastp/bwa/samtools/gatk/bcftools/mosdepth/msisensor-pro (Java 17)
wes_snpeff_env         # SnpEff/SnpSift 功能注释 (Java 21)
wes_vep_env            # VEP专用环境
wes_hla_env            # MHCflurry HLA结合预测环境，可选
wes_hla_typing_env     # HLA*LA分型环境，Linux可选
wes_cnv_env            # CNVkit正式CNV分析环境，可选
```

Manta 为归档的旧工具，Linux 服务器需要时再单独加 `--with-sv`。安装脚本会把
实际解析到的精确包版本写入 `ENV_ROOT/manifests/`，因此 YML 保存安装需求，
manifest 保存本次服务器安装的真实版本和 build。安装末尾还会自动执行
`scripts/run_code_tests.sh`，验证 Shell/Python 语法、MSI 解析回归和 HLA 解析器。

HLA*LA 软件环境不包含约 2.3GB 的 `PRG_MHC_GRCh38_withIMGT` 图压缩包。下载后运行：

```bash
bash scripts/prepare_hlala_graph.sh \
  --archive /path/to/PRG_MHC_GRCh38_withIMGT.tar.gz \
  --reference-dir /path/to/reference_data \
  --env-prefix /PUBLIC/gomics/guofenghua/envs/wes/wes_hla_typing_env
```

脚本会校验官方MD5、解压、链接到HLA*LA环境并运行 `prepareGraph`。最终目录为：

```text
reference_data/hla/PRG_MHC_GRCh38_withIMGT/
```

下载和图结构要求见[HLA*LA使用说明](https://hpc.nih.gov/apps/HLA-LA.html)。
图准备阶段可能需要约40GB内存。HLA*LA输出G-group/多字段结果；WES不能保证每个
样本都无歧义达到8位。流程保留完整调用，同时另存两字段HLA-I等位基因供binding工具使用。

创建完成后 source 环境辅助文件:

```bash
source /PUBLIC/gomics/guofenghua/envs/wes/env.sh
gatk --version
vep --help
bash scripts/run_snpeff_env.sh -version
```

如果需要正式使用 MHCflurry 预测 HLA binding，首次还需要下载模型:

```bash
mamba run -p /PUBLIC/gomics/guofenghua/envs/wes/wes_hla_env \
  mhcflurry-downloads fetch models_class1_presentation
```

### 3. 创建项目并运行

单样本:

```bash
bash scripts/create_wes_project.sh \
  --mode single \
  --fastq-source /path/to/sample_fastq_dir \
  --out-dir /path/to/wes_runs/sample01 \
  --sample-id sample01 \
  --reference-dir /path/to/reference_data \
  --reference-genome /path/to/reference_data/hg38/Homo_sapiens_assembly38.fasta \
  --interval-bed /path/to/reference_data/capture_targets.bed \
  --env-root /PUBLIC/gomics/guofenghua/envs/wes

cd /path/to/wes_runs/sample01
bash run_pipeline.sh
```

肿瘤-正常配对:

```bash
bash scripts/create_wes_project.sh \
  --mode tumor-normal \
  --tumor-fastq-source /path/to/tumor_fastq_dir \
  --normal-fastq-source /path/to/normal_fastq_dir \
  --out-dir /path/to/wes_runs/tumor01_vs_normal01 \
  --tumor-id tumor01 \
  --normal-id normal01 \
  --reference-dir /path/to/reference_data \
  --reference-genome /path/to/reference_data/hg38/Homo_sapiens_assembly38.fasta \
  --interval-bed /path/to/reference_data/capture_targets.bed \
  --env-root /PUBLIC/gomics/guofenghua/envs/wes

cd /path/to/wes_runs/tumor01_vs_normal01
bash run_pipeline.sh
```

## 运行模式

```bash
# 完整流程
bash run_pipeline.sh

# 列出所有步骤
bash run_pipeline.sh list

# 单步运行
bash run_pipeline.sh step 6       # 仅变异检测
bash run_pipeline.sh step 7b      # 仅SnpEff注释
bash run_pipeline.sh step 7d      # 仅新抗原候选肽
bash run_pipeline.sh step 8       # 仅CNV分析

# 从指定步骤开始
bash run_pipeline.sh from 8       # 从CNV分析开始

# 从失败步骤续跑
bash run_pipeline.sh from 7c

# 仅检查环境
bash run_pipeline.sh dry-run

# 查看关键输出
bash run_pipeline.sh status
bash run_pipeline.sh status 7d
```

## 样本模式

项目生成支持两类入口：

```bash
# 单样本 / benchmark / 混样模拟
bash scripts/create_wes_project.sh \
  --mode single \
  --fastq-source /path/to/sample_fastq \
  --out-dir /path/to/run_dir

# 标准肿瘤-正常配对分析
bash scripts/create_wes_project.sh \
  --mode tumor-normal \
  --tumor-fastq-source /path/to/tumor_fastq \
  --normal-fastq-source /path/to/normal_fastq \
  --out-dir /path/to/tumor_normal_run \
  --tumor-id TUMOR01 \
  --normal-id NORMAL01
```

单样本默认使用 `HaplotypeCaller`。肿瘤-正常配对模式会分别比对 tumor 和
normal，然后用 tumor BAM + normal BAM 运行 `Mutect2`，再用
`FilterMutectCalls` 生成 somatic PASS VCF。

## 服务器环境配置

所有主要软件入口和数据库路径都集中在 `config.sh`。换服务器时优先修改这一段：

```bash
CONDA_BASE="/path/to/conda"
MAIN_ENV_PREFIX="${CONDA_BASE}/envs/big_wes_pipeline_env"
VEP_ENV_PREFIX="/path/to/wes_vep_env"
SNPEFF_ENV_PREFIX="/path/to/wes_snpeff_env"
HLA_ENV_PREFIX="/path/to/wes_hla_env"

PIPELINE_EXTRA_PATHS="${MAIN_ENV_PREFIX}/bin:${VEP_ENV_PREFIX}/bin:${HLA_ENV_PREFIX}/bin"

TOOL_PYTHON="python3"
TOOL_BWA="bwa"
TOOL_GATK="gatk"
TOOL_BCFTOOLS="bcftools"
TOOL_VEP="${PROJECT_DIR}/scripts/run_vep_env.sh"
TOOL_MANTA="configManta.py"
```

如果服务器上的某个软件不在 PATH 中，可以直接写绝对路径：

```bash
TOOL_BWA="/share/software/bwa/0.7.17/bin/bwa"
TOOL_GATK="/share/software/gatk-4.5.0.0/gatk"
TOOL_MANTA="/share/software/manta/bin/configManta.py"
```

参考文件和数据库也放在 `config.sh`，例如：

```bash
REFERENCE_GENOME="/path/to/reference/hg38.fa"
DBSNP_VCF="/path/to/reference/dbsnp.hg38.vcf.gz"
VEP_CACHE_DIR="/path/to/reference/vep_cache"
SNPEFF_DATA_DIR="/path/to/reference/snpeff/data"
CLINVAR_VCF="/path/to/reference/clinvar.vcf.gz"
COSMIC_VCF="/path/to/reference/cosmic.vcf.gz"
NEOANTIGEN_PROTEIN_FASTA="/path/to/reference/protein.fa"
```

运行前建议先检查实际解析到的环境：

```bash
bash run_pipeline.sh check
```

## 工具清单

### 核心工具 (必需)

| 工具 | 用途 | 安装 |
|------|------|------|
| FastQC | 序列质控 | `conda install -c bioconda fastqc` |
| fastp | 数据修剪 | `conda install -c bioconda fastp` |
| BWA | 序列比对 | `conda install -c bioconda bwa` |
| Samtools | BAM操作 | `conda install -c bioconda samtools` |
| Picard | 标记重复/QC | `conda install -c bioconda picard` |
| GATK4 | 变异检测/BQSR | `conda install -c bioconda gatk4` |
| BCFtools | VCF操作 | `conda install -c bioconda bcftools` |
| BEDtools | 区间操作 | `conda install -c bioconda bedtools` |

### 注释工具

| 工具 | 用途 | 安装 |
|------|------|------|
| SnpEff/SnpSift | 功能注释 | 独立 `wes_snpeff_env.yml`（Java 21） |
| SnpSift | VCF过滤/注释 | 与SnpEff安装在同一个独立环境 |
| VEP | 功能注释 | 独立 `wes_vep_env.yml`，需要同版本离线 cache |
| HLA*LA | WES HLA分型 | 独立 `wes_hla_typing_env.yml`；图数据需单独准备 |
| MHCflurry | HLA结合预测 | `conda install -c bioconda mhcflurry`; 首次使用需下载模型 |
| netMHCpan | HLA结合预测 | DTU standalone，需按官方许可手动安装 |

### 高级分析工具

| 工具 | 用途 | 安装 |
|------|------|------|
| CNVkit | CNV分析 | `conda install -c bioconda cnvkit` |
| mosdepth | 覆盖度与探索性depth QC，不负责正式CNV calling | `conda install -c bioconda mosdepth` |
| Manta | 结构变异 | 独立 `wes_sv_env.yml`；项目已归档，仅作兼容模块 |
| MSIsensor-pro | MSI检测 | `conda install -c bioconda msisensor-pro` |
| mosdepth | 覆盖度分析 | `conda install -c bioconda mosdepth` |
| MultiQC | QC汇总 | `conda install -c bioconda multiqc` |
| Qualimap | 比对QC | `conda install -c bioconda qualimap` |

## 参考数据库

| 数据库 | 用途 | 必需 | 下载 |
|--------|------|------|------|
| hg38.fa + .fai + .dict | 参考基因组 | 是 | [GATK Bundle](https://console.cloud.google.com/storage/browser/genomics-publicldata/resources/broad) |
| dbsnp_146.hg38.vcf.gz | BQSR/注释 | 是 | 同上 |
| SnpEff GRCh38.105 | SnpEff注释 | 推荐 | `snpEff download GRCh38.105` |
| VEP cache GRCh38 | VEP注释 | 推荐 | `vep_install` |
| protein.fa | 新抗原肽段生成 | 新抗原必需 | Ensembl/GENCODE蛋白FASTA，ID需能匹配VEP的ENSP或Feature |
| target_regions.bed | 目标区域 | WES必需 | 捕获试剂盒厂商提供 |
| small_exac/common biallelic VCF | Mutect2污染估计 | 体细胞推荐 | 设置 `MUTECT2_COMMON_VARIANTS_VCF`，需要索引 |
| HLA*LA PRG graph | HLA分型 | HLA分型必需 | HLA*LA官方README，约2.3GB压缩包 |
| effective_coding.bed | TMB精确分母 | TMB推荐 | 捕获BED与CDS求交、去重合并后的版本化BED |
| MSIsensor-pro hg38 list | MSI位点 | MSI分析 | `msisensor-pro scan` 生成，或使用预构建list/baseline |

### v3.0 注释资源状态

| 资源 | 代码状态 | 运行条件与边界 |
|------|----------|----------------|
| Ensembl VEP 115 | 已接入 | 需要GRCh38 cache和匹配的Ensembl蛋白FASTA；输出转录本后果和HGVS |
| ANNOVAR 2025-03-03 | 已接入 | 协议由本地manifest控制；数据库文件不进入Git |
| ClinVar / gnomAD等坐标VCF | 已接入注册表查询 | 没有命中是正常状态；必须记录资源版本、来源和校验和 |
| dbscSNV11 | 已接入并有fixture/真实项目验收 | 仅对定义后的适用剪接候选计算命中率 |
| dbNSFP 4.7c | 已封装为 `EXTERNAL_DBNSFP` | 使用校正schema、独立BGZF和Tabix索引；不得冒充ANNOVAR protocol或复用旧idx |
| CIViC / DGIdb | 已接入本地知识扩展接口 | 受本地资源版本、许可和字段完整性约束 |
| OncoKB | 已接入API执行器 | 需要合法Token；支持明确OncoTree癌种和unknown-tumor模式；保留原始JSON与版本 |
| ClinPGx | 已接入胚系药物模块 | 需要clinicalVariants、variantAnnotations和drugLabels；自动结论仍需专业审核 |
| ClinGen / ClinVar / OMIM | 已接入遗传病和遗传肿瘤候选 | OMIM受许可约束；自动候选不等于临床诊断 |
| PGS Catalog | 可选探索模块 | 缺少祖源匹配参考分布时只报告原始分、调用率和限制，不报告人群百分位 |
| COSMIC / NCCN / CSCO | 接口或报告层预留 | 许可内容不随仓库分发，正式使用需独立授权和版本治理 |

完整注释profile使用 `scripts/apply_full_annotation_profile.sh` 写入项目配置，并用
`scripts/validate_full_annotation_resources.sh` 预检资源。API Token和许可数据库绝不能
提交到Git；推荐使用权限为 `600` 的服务器私有文件。

## 输出文件说明

| 模块 | 关键输出 | 说明 |
|------|----------|------|
| 质控 | `fastqc/*_fastqc.html` | FastQC质控报告 |
| 比对 | `aligned/*.dedup.bam` | 去重后BAM (最终分析用) |
| BQSR | `bqsr/*.bqsr.bam` | 校准后BAM |
| 比对QC | `post_align_qc/*.insert_size_metrics` | 插入片段大小 |
| 变异 | `variants/*.pass.vcf.gz` | 过滤后变异 |
| Mutect2 QC | `variants/*.contamination.table`, `*.segments.table`, `*.read-orientation-model.tar.gz` | 污染与方向偏倚模型 |
| HLA分型 | `hla_typing/*_hla_typing.tsv` | HLA*LA完整G-group/多字段调用 |
| HLA分型 | `hla_typing/*_hla_binding_alleles.txt` | HLA-I两字段binding输入 |
| SnpEff | `annotation/*.snpeff.vcf.gz` | SnpEff注释VCF |
| VEP | `annotation/*.vep.vcf.gz` | VEP注释VCF |
| 注释主集合 | `annotation/*.annotation_master.vcf.gz`、`*.annotation_master.manifest.json` | 规范化、REF校验后的唯一变异集合及参考信息 |
| ANNOVAR | `annotation/*.hg38_multianno.txt` | ANNOVAR原始多协议表，不是最终患者表 |
| 注释宽表 | `annotation/*.annotations_wide.tsv` | VEP、ANNOVAR、外部VCF、dbNSFP和本地知识库的来源前缀总表 |
| 注释审计 | `annotation/*.annotation_sources.json`、`*.stage1_validation_report.md` | 数据库版本、命中状态、key集合和字段验收 |
| OncoKB | `annotation/*.variant_interpretation.tsv` | 前置候选、API证据、胚系分流和最终报告候选状态 |
| OncoKB | `annotation/oncokb_raw/*.json`、`*.oncokb_summary.json` | 原始响应、查询上下文、数据版本和运行摘要 |
| 人工过滤 | `annotation/*.vep.manual_filtered.vcf.gz` | 通过人工阈值的VEP注释VCF；新抗原和TMB默认读取 |
| 人工过滤 | `annotation/*.vep.manual_filter_audit.tsv`, `*_summary.json` | 每项阈值判定、失败原因、参数和计数 |
| 新抗原 | `neoantigen/*_neoantigen_peptides.fa` | 所有候选新抗原肽段合并FASTA |
| 新抗原 | `neoantigen/fasta_by_mer/{8..15}mer.fa` | 按mer长度拆分的候选肽FASTA |
| 新抗原 | `neoantigen/*_variant_proteins.tsv` | 突变、ANNOVAR/VEP/HGVS、原始/突变完整蛋白和突变前中后分段 |
| 新抗原 | `neoantigen/*_neoantigen_peptides.tsv` | 每条候选肽的mer、蛋白坐标、野生型肽段和突变型肽段 |
| 新抗原 | `neoantigen/*_neoantigen_manifest.tsv` | 兼容性manifest，包含候选肽来源、突变类型和跳过原因 |
| HLA预测 | `neoantigen/*_hla_binding.tsv` | MHCflurry/NetMHCpan结合预测结果 |
| CNVkit | `cnv/*.cnr`, `*.cns`, `*.call.cns` | 仅在matched/pooled normal基线可用时生成 |
| CNV depth QC | `cnv/*.depth_qc.tsv` | 无基线时的探索性深度异常，不是正式CNV调用 |
| SV | `sv/*.diploidSV.vcf.gz` | 结构变异 |
| MSI | `msi/*_msi_summary.txt` | MSI状态 |
| 覆盖度 | `coverage/*_coverage_report.txt` | 覆盖度统计 |
| TMB | `tmb/*_tmb_result.txt`, `*_tmb_summary.json` | TMB值和可审计参数 |
| TMB | `tmb/*_tmb_accepted_variants.tsv`, `*_rejected_variants.tsv` | 纳入变异及逐条排除理由 |
| 汇总 | `summary/*_final_report.txt` | 中文文本综合报告 |
| 汇总 | `multiqc/*_report.html` | MultiQC QC报告；不是完整临床解读报告 |
| 患者交付 | `report/*.gaomei_wes_report.pdf` | A4中文WES报告草稿，发布前必须审核 |
| Web交付 | `delivery/*.report.json`、`*.report.pdf`、`*.report_variants.tsv` | 云端报告页面使用的稳定契约 |
| IGV证据 | `delivery/igv/*.bam`、`*.bai` | 仅最终报告位点的tumor/normal mini-BAM |
| 完整性 | `delivery/manifest.json`、`checksums.sha256` | 交付文件清单和SHA256校验 |

## 配置说明

### 配置优先级

编号分析脚本不直接使用项目生成器中的值。运行时按以下顺序加载：

1. `pipeline/config.sh` 提供可移植的基础默认值。
2. `configs/*.config.sh` 覆盖本次任务的样本、参考库、环境、输出和模块开关。
3. `run_pipeline.sh --config FILE` 将同一个生效配置传给每个编号步骤。

已生成的项目不会因为源仓库生成器更新而自动改写。继续旧项目时，
应更新其 `pipeline/` 脚本并核对 `configs/` 中的实际生效值。运行前使用：

```bash
bash run_pipeline.sh check
```

`check` 会打印 BQSR/HLA/VEP/新抗原/CNV/MSI/TMB 的有效开关，并检查关键参考资源。

### 检测模式

```bash
CALLER_MODE="haplotypecaller"   # 胚系突变 (单个样本)
CALLER_MODE="mutect2"           # 体细胞突变 (肿瘤样本)
```

### 配对正常样本 (体细胞分析)

```bash
NORMAL_SAMPLE_ID="normal01"
NORMAL_BAM="/path/to/normal.dedup.bam"
```

### 开关各模块

```bash
RUN_BQSR=true       # BQSR校准
RUN_SNPEFF=true     # SnpEff注释
RUN_VEP=true        # VEP注释
RUN_ANNOVAR=true    # ANNOVAR与多数据库统一注释表
RUN_GERMLINE_INTERPRETATION=true # 胚系遗传病与遗传特征候选报告
RUN_MANUAL_FILTER=true # VEP后人工硬过滤
RUN_NEOANTIGEN=true # 新抗原候选肽
RUN_HLA_TYPING=auto # graph和HLA*LA可用时自动分型
RUN_CNV=true        # CNV分析
RUN_SV=true         # 结构变异
RUN_MSI=true        # MSI检测
RUN_COVERAGE=true   # 覆盖度分析
RUN_TMB=true        # TMB计算

# CNV auto优先使用CNVkit + NORMAL_BAM/CNVKIT_REFERENCE；否则只输出depth_qc
CNV_METHOD=auto
CNV_REQUIRE_REFERENCE=false

# mosdepth已覆盖常规深度统计，两个bedtools慢速交叉步骤默认关闭
RUN_BEDTOOLS_COVERAGE=false
RUN_BEDTOOLS_MULTICOV=false
```

### Mutect2区间padding与VEP后人工过滤

```bash
# 在capture BED每个区间两侧增加100 bp作为Mutect2局部组装上下文。
# 这会扩大调用/过滤搜索区间，但不会改写原BED，也不会改变TMB分母。
MUTECT2_INTERVAL_PADDING=100

# VEP完成后执行；群体AF缺失时按通过处理。
RUN_MANUAL_FILTER=true
MANUAL_FILTER_MIN_TLOD=6.3
MANUAL_FILTER_MIN_TUMOR_DP=20
MANUAL_FILTER_MIN_TUMOR_ALT_READS=5
MANUAL_FILTER_MIN_TUMOR_AF=0.02
MANUAL_FILTER_MIN_NORMAL_DP=20
MANUAL_FILTER_MAX_NORMAL_ALT_READS=2
MANUAL_FILTER_MAX_NORMAL_AF=0.02
MANUAL_FILTER_MAX_POPULATION_AF=0.001
```

`7e` 不按基因或 consequence 排除变异，只判断技术证据和群体频率。TMB步骤随后再按
VEP consequence、有效编码区和分母规则筛选；新抗原则默认从人工过滤后的VEP VCF生成。

### 新抗原模块

```bash
# VEP和7e完成后运行。留空时优先读取 *.vep.manual_filtered.vcf.gz
NEOANTIGEN_VEP_VCF=""
NEOANTIGEN_ANNOVAR_TXT=""               # 可选: ANNOVAR multianno/exonic txt
NEOANTIGEN_PROTEIN_FASTA="${PROJECT_DIR}/reference/protein.fa"
NEOANTIGEN_PEPTIDE_LENGTHS="8-15"       # peptide mer长度；也可写 8,9,10,11
NEOANTIGEN_PEPTIDE_FLANK=30             # 保留兼容旧参数；当前全mer生成不依赖该值

# 可选: 自动HLA分型与结合预测
HLA_LA_GRAPH_DIR="/reference_data/hla/PRG_MHC_GRCh38_withIMGT"
HLA_TYPING_REQUIRED=false                 # 生产项目建议验证资源后设true
HLA_TYPING_ALLELES_FILE=""                # 配对项目自动指向normal结果
HLA_ALLELES="HLA-A*02:01,HLA-B*07:02"
RUN_HLA_BINDING="auto"
HLA_BINDING_TOOL="both"                  # both要求双工具；auto运行所有可用生产工具
TOOL_MHCFLURRY="mhcflurry-predict"
TOOL_NETMHCPAN="netMHCpan"
```

新抗原模块需求:

```text
必需:
  1. VEP注释VCF，最好包含 HGVSc/HGVSp/ENSP/Protein_position/Amino_acids
  2. protein.fa，蛋白ID需要能匹配VEP里的ENSP或Feature
  3. NEOANTIGEN_PEPTIDE_LENGTHS，例如 8-15

可选:
  1. ANNOVAR txt，用于把ANNOVAR注释合并到新抗原表
  2. HLA_ALLELES，用于HLA结合预测
  3. MHCflurry和NetMHCpan，用于双工具binding预测与共识分类
     MHCflurry首次使用需运行: mhcflurry-downloads fetch models_class1_presentation

说明:
  RUN_HLA_BINDING=auto时找不到NetMHCpan/MHCflurry会跳过；设为true时缺失即停止。
  simple模式必须显式指定，只用于流程连通性测试，不作为正式binding预测。
```

`*_hla_binding.tsv` 是统一共识表，`consensus_class` 会标记
`both_strong`、`netmhcpan_only_strong`、`mhcflurry_only_strong`、
`weak_supported` 等结果；两个工具的原始输出保存在同一目录。NetMHCpan
需按DTU许可使用，默认下载许可不允许商业用途，商业部署前必须另行取得授权。

模拟测试:

```bash
# 无需conda或参考数据的轻量代码回归
bash scripts/run_code_tests.sh

bash run_pipeline.sh --config testdata/neoantigen/config_neoantigen_test.sh step 7d
bash run_pipeline.sh --config testdata/neoantigen/config_neoantigen_test.sh status 7d

# Mutect2辅助模型命令级回归测试
bash run_pipeline.sh --config testdata/mutect2/config_mutect2_aux_test.sh step 7

# 严格VEP TMB回归测试（预期2条纳入、4条排除）
bash run_pipeline.sh --config testdata/tmb/config_tmb_test.sh step 12
```

## 报告与胚系模块文档

- [当前报告能力、数据链路和解释边界](docs/current_report_capabilities_zh.md)
- [肿瘤-正常配对WES综合报告Markdown样稿](docs/complete_wes_report_demo_zh.md)
- [胚系遗传分析Markdown样稿](docs/germline_report_demo_zh.md)
- [胚系分析模块说明](docs/germline_module_zh.md)
- [node9内部BAM软链接与IGV/nginx服务](docs/internal_bam_browser_zh.md)

## 注意事项

1. **磁盘空间**: 完整流程需要原始数据的 10-20 倍空间
2. **内存**: GATK 建议至少 16GB，可在 config 中调整 `GATK_JAVA_MEM`
3. **参考基因组版本**: 确保所有数据库使用同一版本 (hg19/hg38)
4. **区间文件**: 外显子组分析务必提供正确的捕获区域 BED 文件
5. **可选模块**: 所有高级分析模块 (CNV/SV/MSI/TMB) 均可通过配置关闭
6. **断点续跑**: 每个步骤自动检测已有结果，避免重复计算

## 日志和调试

```bash
# 查看实时日志
tail -f logs/pipeline.log

# 查看错误
grep ERROR logs/pipeline.log

# 查看某步骤耗时
grep "耗时" logs/pipeline.log
```
