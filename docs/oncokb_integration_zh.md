# OncoKB API 接入与验收

## 当前状态

- 官方生产 API 鉴权：`PASS`
- node9 BRAF V600E / Melanoma 真实命中：`PASS`
- API 数据版本：`v7.4`
- 测试证据：`/PUBLIC/gomics/guofenghua/project/wes_v2_smoke_tests/oncokb_real_hit_20260809_01`

## 安全配置

Token 不得写入项目 config、代码、报告或 Git。推荐在 node9 创建权限为 `600` 的私有文件，并只在项目配置中填写路径：

```bash
chmod 600 /secure/private/oncokb.token
```

```bash
RUN_ONCOKB=true
ONCOKB_ONCOTREE_CODE="MEL"
ONCOKB_API_TOKEN_FILE="/secure/private/oncokb.token"
ONCOKB_FAIL_ON_ERROR=true
```

也可在启动任务的同一终端临时导出 `ONCOKB_API_TOKEN`。流程不会把 token 写入结果；每个查询的原始响应保存到 `annotation/oncokb_raw/`。

## 输出信息

OncoKB 注释追加到 `*.variant_interpretation.tsv`，包括：

- 查询状态、错误、癌种代码、参考版本和原始响应路径；
- `geneExist`、`variantExist`、`alleleExist` 和匹配层级；
- 致癌性、突变功能、热点和 VUS 状态；
- 最高敏感、耐药、诊断、预后和 FDA 证据等级；
- 药物或药物组合、适用癌种、证据等级、PMID和说明；
- treatments、diagnosticImplications、prognosticImplications、other significant levels等完整嵌套JSON；
- API实际查询对象，包括基因、蛋白改变、Consequence、参考版本和癌种；
- 基因、变异、癌种、诊断和预后摘要；
- `dataVersion`、`lastUpdate`、查询时间、原始响应SHA256和完整原始响应文件。

客户端进行列级保持验收：输入中所有非 `ONCOKB_` 字段及其值必须原样保留，行数必须一致。VEP、ANNOVAR、ClinVar、dbNSFP、dbscSNV、群体频率、CIViC、DGIdb、ClinPGx、OMIM和流程质控字段不会被OncoKB覆盖。

治疗证据必须结合癌种、病理、既往治疗、批准地区和当前指南人工复核。技术接入不替代 OncoKB 临床/商业使用许可。
