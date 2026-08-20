# WES胚系遗传分析模块

## 定位

本模块从配对正常样本或单样本正常组织的BQSR BAM生成胚系gVCF和VCF，
再复用VEP、ANNOVAR及本地注册数据库生成统一注释表。它与配对Mutect2
体细胞分析相互独立，不会把肿瘤突变表当成胚系结果。

## 配对项目运行

```bash
# 完整运行包含normal预处理、germline、tumor预处理和somatic分析
bash run_pipeline.sh

# 只运行正常样本的胚系支线
bash run_pipeline.sh germline

# 单步调试
bash run_pipeline.sh step germline 6
bash run_pipeline.sh step germline 7
bash run_pipeline.sh step germline 7c
bash run_pipeline.sh step germline 7f
bash run_pipeline.sh step germline 7g
```

## 主要结果

```text
results/<normal>/germline/variants/<normal>.raw.g.vcf.gz
results/<normal>/germline/variants/<normal>.pass.vcf.gz
results/<normal>/germline/annotation/<normal>.annotations_wide.tsv
results/<normal>/germline/germline_interpretation/<normal>.germline_all.tsv
results/<normal>/germline/germline_interpretation/<normal>.monogenic_candidates.tsv
results/<normal>/germline/germline_interpretation/<normal>.acmg_sf_candidates.tsv
results/<normal>/germline/germline_interpretation/<normal>.carrier_candidates.tsv
results/<normal>/germline/germline_interpretation/<normal>.pharmacogenomics.tsv
results/<normal>/germline/germline_interpretation/<normal>.educational_traits.tsv
results/<normal>/germline/germline_interpretation/<normal>.germline_report.md
```

## 发布边界

- 自动程序只复用ClinVar已有分类，不独立宣布一个变异为致病。
- ACMG SF v3.3候选在未记录知情同意时标记为禁止发布。
- 携带者判断要求配置具有遗传方式和证据等级的基因-疾病表。
- 趣味性状与疾病结果分栏，不能用于确定安全饮酒量或临床诊断。
- 正式报告前需要IGV、家系资料、疾病特异性规则及专业人员复核。
