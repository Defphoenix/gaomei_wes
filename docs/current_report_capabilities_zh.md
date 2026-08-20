# 当前 WES 报告能力与边界

本文对应当前开发版配对肿瘤-正常 WES 流程。自动结果是分析候选，不等同于临床诊断；正式发布仍需分析员和管理员审核。

## 1. 数据链路

```mermaid
flowchart LR
    FQ["Tumor / Normal FASTQ"] --> BAM["比对、去重、BQSR BAM"]
    BAM --> SOM["配对 Mutect2"]
    BAM --> GER["Normal HaplotypeCaller"]
    BAM --> EDU["137 个固定位置主动分型"]
    SOM --> ANN["VEP + ANNOVAR + 本地知识库"]
    GER --> GANN["VEP + ANNOVAR 胚系统一总表"]
    ANN --> REP["体细胞、TMB、新抗原报告"]
    GANN --> GREP["单基因病、ACMG SF、携带者、药物基因组候选"]
    EDU --> EREP["单位点科普 + 10 个小型 PGS 原始分"]
    REP --> JSON["report.json / PDF / Web"]
    GREP --> JSON
    EREP --> JSON
```

## 2. 当前报告能展示什么

| 模块 | 当前输入 | 当前报告内容 | 发布边界 |
| --- | --- | --- | --- |
| 体细胞 SNV/Indel | Tumor-Normal Mutect2 PASS、VEP 后人工过滤、TMB严格表 | 位点、基因、HGVS、TLOD、Tumor/Normal DP/ALT/AF、群体频率、功能后果 | 仅最终审核表进入报告和小 BAM |
| 数据库注释 | VEP、ANNOVAR、ClinVar、gnomAD/1000G/TogoVar/ChinaMAP、CIViC、DGIdb、ClinPGx、OMIM 映射 | 注释值和来源列分开保存，位点级证据与基因上下文分开标记 | CIViC/DGIdb 基因关联不能直接当作用药证据 |
| TMB | 严格后果、深度、AF、TLOD、正常污染和群体 AF 规则 | 纳入/排除表、分母、mut/Mb、规则审计 | BED/CDS 分母未经方法学验证时标记为开发结果 |
| HLA 与新抗原 | Normal HLA*LA、突变肽、NetMHCpan/MHCflurry | 高分辨率 HLA、8–15mer 肽、各工具结合结果、共识强弱结合 | 结合预测不是免疫原性或疗效结论 |
| 胚系遗传 | Normal HaplotypeCaller gVCF/VCF、VEP、ANNOVAR | 胚系全表、单基因病候选、ACMG SF 候选、携带者候选、ClinPGx 候选 | P/LP/VUS 必须人工复核；ACMG SF 受知情同意控制 |
| 遗传特征科普 | Normal 最终 BAM 的固定位置主动分型 | 2 个单位点科普、10 个小型 PGS、逐位点 DP/GQ/调用状态 | 科普用途；不构成诊断、处方、营养或生活方式建议 |
| CNV/MSI/SV | CNVkit/mosdepth、MSIsensor-pro、Manta | 可保存模块结果和状态 | CNV 缺少同平台正常参考时不得宣称生产级绝对 CNV |
| QC | fastp、Picard/samtools、BQSR、mosdepth、MultiQC | 测序、比对、重复、插入片段、覆盖和 BQSR 指标 | 低质量样本需在发布前阻断或标记 |
| 证据查看 | 最终报告位点 | Tumor/Normal 两个 ±500 bp 小 BAM，双 IGV 联动 | 云端只上传小 BAM；完整 BAM 不上传公网 |

## 3. 首版遗传特征面板

- 本版“高可信”指 **GRCh38坐标、效应等位基因、权重、PGS编号和原始文献均可追溯**，不表示每个PGS组成位点都能单独解释性状。
- 共 **138 条面板记录、137 个唯一 GRCh38 位置**。`rs1229984` 同时用于单位点解释和一个 PGS，因此记录数比唯一位置多 1。
- 2 个单位点：`ALDH2 rs671`、`ADH1B rs1229984`。
- 10 个 PGS Catalog 小型评分：糖化血红蛋白、胆固醇、尿酸、胰岛素分泌、发色、胆红素代谢、尼古丁代谢、BMI、酒精摄入行为、多不饱和脂肪酸。
- 评分位点来自冻结的 PGS Catalog 官方 scoring files，版本和文献写入资源表。
- WES 未覆盖、`DP < 10`、`GQ < 20` 或等位基因不一致时标记为不可评价。
- PGS 可调用率低于 80% 时停止评分；达到要求时也只输出原始加权分，不自动转成人群百分位或风险等级。

资源文件：

- `resources/germline/educational_traits.tsv`
- `resources/germline/educational_pgs_loci_v1.tsv`
- `resources/germline/educational_pgs_scores_v1.tsv`
- `resources/germline/educational_pgs_manifest_v1.json`

## 4. HaplotypeCaller 如何进入胚系报告

配对项目自动生成独立的 `<normal>.germline.config.sh`。正常样本预处理完成后：

1. 步骤 6 使用 HaplotypeCaller 生成单样本 gVCF，并执行 GenotypeGVCFs。
2. 步骤 7 进行胚系过滤。
3. 步骤 7c/7f 进行 VEP、ANNOVAR 与本地知识库统一注释。
4. 步骤 7g 生成遗传病、ACMG SF、携带者和药物基因组候选。
5. 步骤 7h 对科普面板主动分型，补足普通变异 VCF 不会输出纯合参考位点的问题。
6. 交付脚本把胚系和科普 JSON/TSV 合并到 `report.json`，网页和 PDF 从同一数据契约读取。
7. 新建肿瘤-正常配对项目默认在步骤13自动生成患者级中文PDF、网页JSON/TSV、完整性清单和最终报告位点IGV小BAM；输出位于 `results/<pair_id>/report/` 与 `results/<pair_id>/web_delivery/`。

自动报告由somatic配置中的以下参数控制：

- `RUN_CLINICAL_REPORT=true`：启用自动交付；
- `CLINICAL_REPORT_REQUIRED=false`：报告失败时保留已完成的生信结果并给出警告；
- `REPORT_PROJECT_DIR`：分析项目根目录；
- `REPORT_VARIANT_TABLE`：留空时使用严格TMB纳入表，也可指定人工审核后的最终突变表；
- `REPORT_PATIENT_NAME`、`REPORT_PATIENT_NO`：患者展示信息；
- `REPORT_FLANK=500`：最终报告位点小BAM的上下游范围。

## 5. BAM 发布与浏览

完整 BAM 只在内网保存：

```text
/PUBLIC/gomics/guofenghua/project/wes_bam_registry/
└── <project_code>/<pair_id>/
    ├── tumor/<tumor_id>.bam -> 正式结果 BAM
    ├── tumor/<tumor_id>.bam.bai -> 正式索引
    ├── normal/<normal_id>.bam -> 正式结果 BAM
    ├── normal/<normal_id>.bam.bai -> 正式索引
    └── bam_registry.tsv
```

`publish_project_bams.sh` 只更新软链接，不移动或删除原始 BAM。node9 内部 nginx 使用 `29180`，支持 IGV.js 所需 HTTP Range；门户后台使用 `29080`。云端仍只接收最终报告位点的 mini-BAM。

## 6. 本版仍需继续完成

1. 为 10 个 PGS 建立适合目标人群的参考分布后，才能给出经过验证的百分位。
2. 构建并验证同平台 CNV normal reference。
3. 接入受许可的 OncoKB/COSMIC 时保存 API/数据库版本和证据时间戳。
4. 报告发布前增加样本 QC 阻断规则、遗传咨询提示和电子签名流程。
5. 用真实病例对胚系候选、新抗原和科普位点逐项人工验证。
