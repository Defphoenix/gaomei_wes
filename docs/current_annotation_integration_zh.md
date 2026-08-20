# 当前WES多数据库注释整合

## dbNSFP是什么

dbNSFP是面向非同义SNV及剪接相关变异的聚合数据库。它整合SIFT、
PolyPhen、REVEL、CADD等功能预测分数，以及部分群体频率和保守性信息。
它适合辅助评估错义变异，但不是生成基因名、转录本、HGVS和ClinVar结果
的必需数据库。

当前 node9 的 `dbNSFP 4.7c` 原始资源存在表头与正文列结构不一致的问题，因此设置：

```bash
RUN_DBNSFP_ANNOTATION=false
```

缺少该数据库不会阻断VEP、ANNOVAR、人工过滤、新抗原或报告生成。V2 已封装
`EXTERNAL_DBNSFP` 独立模块；只有独立 BGZF+Tabix staging 副本通过验收后，才
能在项目配置中显式开启。不能把它继续当作 ANNOVAR protocol，也不能复用旧 IDX。
详见 `docs/external_dbnsfp_module_zh.md`。

## 当前启用资源

| 层级 | 数据库 | 匹配方式 | 主要字段 |
|---|---|---|---|
| 转录本 | Ensembl VEP 115 | GRCh38变异 | consequence、HGVS、转录本、蛋白改变 |
| 基因注释 | ANNOVAR refGeneWithVer | GRCh38变异 | 基因区域、外显子功能、RefSeq HGVS |
| 变异编号 | ANNOVAR avsnp151 | GRCh38变异 | rsID |
| 剪接预测 | ANNOVAR dbscSNV 1.1 | GRCh38变异 | ADA/RF剪接预测分数 |
| 临床意义 | ClinVar | 精确坐标/等位基因 | CLNSIG、疾病、审核状态 |
| 群体频率 | gnomAD 4.1.1 | 精确坐标/等位基因 | AF、grpmax、AC、AN |
| 群体频率 | 1000 Genomes | 精确坐标/等位基因 | 总体及分人群AF |
| 东亚频率 | TogoVar | 精确坐标/等位基因 | AF、AC、AN |
| 中国人群 | ChinaMAP | 建立tabix索引后启用 | AF、AC、AN |
| 肿瘤知识 | CIViC | 当前仅基因层上下文 | 疾病、治疗、证据级别 |
| 基因药物 | DGIdb | 仅基因层上下文 | 药物、作用类型、来源 |
| 药物基因组 | ClinPGx | 精确rsID | 证据等级、药物、表型 |
| OMIM标识 | mim2gene | 基因标识映射 | MIM编号；不是疾病关系证据 |

## PGS Catalog教育性面板

node9上的PGS Catalog目录已具备本版面板所需的10个GRCh38 harmonized评分文件，
并已通过面板生成测试，共生成10个评分、136个唯一GRCh38位置。完整Catalog仍然
不是每个样本都要全部计算的注释库；流程只冻结并审计这10个评分，输出原始加权分、
调用率、版本、文献和警示信息。

在服务器项目配置中显式开启：

```bash
RUN_EDUCATIONAL_TRAITS=true
RUN_PGS_ANNOTATION=true
PGS_DATABASE_ROOT="/PUBLIC/gomics/guofenghua/downloads/database/PGS_database"
PGS_METADATA_SCORES="${PGS_DATABASE_ROOT}/pgs_all_metadata_scores.csv"
```

开启后，步骤`7h`会在样本结果目录生成`pgs_panel/`，再使用该面板进行目标位点
主动分型。PGS可调用率低于80%时不计算原始分；即使通过，也不会在没有祖源匹配
参考分布时换算成人群百分位或高/中/低风险等级。结果只用于研究/科普，不构成
诊断、处方或生活方式建议。

## 输出

步骤`7f`输出：

```text
results/<pair>/annotation/<pair>.annotations_core.tsv
results/<pair>/annotation/<pair>.annotations_wide.tsv
results/<pair>/annotation/<pair>.annotation_sources.json
```

`annotations_core.tsv`包含VEP、ANNOVAR和坐标型数据库。
`annotations_wide.tsv`在核心表基础上追加知识库上下文，是生信审核和网页报告
使用的统一大表。

字段前缀：

```text
VEP_*         Ensembl VEP
ANNOVAR_*     ANNOVAR及其humandb协议
EXTERNAL_*    精确坐标查询的本地VCF资源
KNOWLEDGE_*   CIViC、DGIdb、ClinPGx、mim2gene知识库
```

`KNOWLEDGE_CIVIC_MATCH_TYPE=gene_context_only`和
`KNOWLEDGE_DGIDB_MATCH_TYPE=gene_context_only`只表示同一基因存在相关记录，
不能直接解释为当前变异可用药或具有致病性。

## 运行

已有项目可单独重跑：

```bash
bash run_pipeline.sh --config configs/<pair>.somatic.config.sh step 7f
```

生成网页交付数据时，`prepare_web_delivery.sh`会自动读取统一注释大表及来源清单，
将注释写入`report.json`中的`variants[].annotations`和
`annotation_sources`。
