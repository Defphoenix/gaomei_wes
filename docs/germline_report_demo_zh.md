# DEMO_GERMLINE_SAMPLE 胚系遗传分析报告

> **报告状态：研究/开发版，未经临床审核。** 本报告为自动化候选整理，不构成医学诊断、用药处方或饮酒建议。

## 1. 样本与分析信息

| 项目 | 内容 |
| --- | --- |
| 样本编号 | DEMO_GERMLINE_SAMPLE |
| 样本来源 | 配对正常样本（建议为外周血或其他非肿瘤组织） |
| 参考基因组 | GRCh38 |
| 流程版本 | 1.1.0-dev |
| 报告时间 | 2026-07-30 09:20:24 CST |
| 输入高可信变异 | 6 |
| 注释体系 | Ensembl VEP 115、ANNOVAR、ClinVar及本地注册人群数据库 |

## 2. 结论摘要

- ClinVar致病/可能致病候选：**2**
- ACMG SF v3.3基因候选：**1**
- 隐性遗传病携带者候选：**1**
- ClinPGx精确rsID匹配：**2**
- 趣味性状高证据位点匹配：**2**

> 未记录受检者对次要发现的知情同意。ACMG SF候选仅供内部复核，不应发布到患者报告。

## 3. 单基因病相关候选

| 基因 | 变异 | 基因型 | HGVS.c | HGVS.p | ClinVar分类 | 相关疾病 | 审核状态 | 最大人群AF | 频率提示 | 质量 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BRCA1 | DEMO:BRCA1:1 | 0/1 | NM_DEMO.1:c.68_69del | NP_DEMO.1:p.Glu23ValfsTer17 | pathogenic；Pathogenic | BRCA1-related_cancer_predisposition | reviewed_by_expert_panel | 1e-05 | 未超过通用候选阈值 | 通过 |
| ATP7B | DEMO:ATP7B:1 | 0/1 | NM_DEMO.2:c.2333G>T | NP_DEMO.2:p.Arg778Leu | likely_pathogenic；Likely_pathogenic | Wilson_disease | criteria_provided_multiple_submitters_no_conflicts | 0.0002 | 未超过通用候选阈值 | 通过 |


说明：此表只复用ClinVar既有分类，不代表本流程独立完成了ACMG/AMP致病性分类。

## 4. ACMG可干预次要发现

| 基因 | 变异 | 蛋白改变 | ClinVar分类 | 发布状态 |
| --- | --- | --- | --- | --- |
| BRCA1 | DEMO:BRCA1:1 | NP_DEMO.1:p.Glu23ValfsTer17 | pathogenic；Pathogenic | 未取得次要发现同意，禁止发布 |


## 5. 隐性遗传病携带状态

| 基因 | 疾病 | 遗传方式 | 变异 | 基因型 | ClinVar分类 | 基因-疾病证据 |
| --- | --- | --- | --- | --- | --- | --- |
| ATP7B | Wilson病 | AR | DEMO:ATP7B:1 | 0/1 | likely_pathogenic；Likely_pathogenic | Definitive |


携带者通常不等于患病。生育相关解释需要结合伴侣检测、家系验证和遗传咨询。

## 6. 药物基因组候选

| 基因 | 位点 | 基因型 | 药物/化合物 | 表型 | 证据等级 |
| --- | --- | --- | --- | --- | --- |
| ALDH2 | rs671 | 0/1 | ethanol | alcohol_metabolism | 2A |
| ADH1B | rs1229984 | 1/1 | ethanol | alcohol_metabolism | 2B |


WES不能可靠替代复杂药物基因专用检测，例如CYP2D6拷贝数、杂合结构和完整星号等位基因分型。

## 7. 遗传特征科普

| 特征 | 基因 | 位点 | 基因型 | 科普解释 | 证据等级 |
| --- | --- | --- | --- | --- | --- |
| 酒精代谢相关特征（乙醛代谢） | ALDH2 | rs671 | 0/1 | 携带一个ALDH2功能降低相关等位基因，饮酒后乙醛清除能力可能下降。 | 高 |
| 酒精代谢相关特征（乙醇氧化） | ADH1B | rs1229984 | 1/1 | 携带两个ADH1B较快乙醇氧化相关等位基因，乙醇转化为乙醛的速度很可能较快。 | 中高 |


趣味性状属于科普内容，不应与致病性结果混排，也不能据此确定安全饮酒量或生活方式。

## 8. 意义未明变异（VUS）

| 基因 | 变异 | HGVS.c | HGVS.p | ClinVar分类 |
| --- | --- | --- | --- | --- |
| KCNQ1 | DEMO:KCNQ1:1 | NM_DEMO.5:c.100C>G | NP_DEMO.5:p.Arg34Gly | uncertain_significance；Uncertain_significance |


VUS不能用于确诊、排除诊断、预测患病，也不应直接指导治疗或家系干预。

## 9. 方法学限制

- WES主要覆盖捕获BED内的外显子区域，不能排除BED外、深内含子和调控区变异。
- 对重复扩增、复杂结构变异、部分拷贝数变异、线粒体变异及高同源区域能力有限。
- 正常血液可能存在克隆性造血；肿瘤污染或样本混淆也可能影响胚系判断。
- 未检出候选结果不等于没有遗传风险。
- 自动注释会随ClinVar、ClinGen和人群数据库版本更新而变化。

## 10. 审核与发布要求

1. 核对样本身份、性别、家族史、检测目的和次要发现知情同意。
2. 对拟报告变异进行IGV复核，必要时使用Sanger或其他正交方法确认。
3. 按疾病特异性ClinGen规则或ACMG/AMP框架完成人工分类。
4. 由具备资质的遗传学专业人员审核后，才能进入正式患者报告。
