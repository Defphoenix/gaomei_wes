# OncoKB 报告候选政策 V2

本政策先固定“哪些变异允许请求 OncoKB、哪些变异禁止请求、癌种如何解析”，再开发 API 客户端。API Token 不写入代码、配置模板或 Git。

## 1. 输入层

OncoKB 的输入来自 `variant_interpretation.tsv` 的 `report_candidate=true` 候选，不直接读取全部宽表，也不把 TMB accepted 列表当作唯一输入。

## 2. 纳入规则

满足以下全部条件才进入 SNV/Indel 查询：

1. `variant_key` 存在且唯一；
2. GRCh38 坐标、REF、ALT 可以规范化；
3. 体细胞质量状态为 PASS 或等价的人工审核通过状态；
4. 变异位于编码区、已知剪接区，或属于明确的癌症热点/临床候选；
5. 变异没有被正常样本证据、群体频率或人工硬过滤规则排除；
6. 可以生成稳定的 HGVSg，或至少有 `gene + HGVSp/HGVSc` 作为查询降级信息。

CNV、SV/融合和样本级 MSI/TMB 标志物使用独立查询类型，不伪装成 SNV/Indel。

## 3. 排除规则

以下情况不请求 OncoKB，且必须记录 `ONCOKB_EXCLUSION_REASON`：

- VCF/variant_key 解析失败或多等位未拆分；
- 仅有低质量候选、未通过人工硬过滤或被正常样本支持；
- 仅有基因级知识，没有可定位的变异；
- 同一 variant_key 重复且无法确定唯一等位基因；
- 非 GRCh38 且没有完成 liftover；
- 仅为低置信度 intronic/intergenic 变异，且没有热点、剪接或临床证据；
- 仅为 TMB 计数候选，不满足患者报告候选条件。

排除不等于变异不存在；它只表示该变异不进入本次 OncoKB 查询队列。

## 4. 癌种解析规则

癌种解析顺序固定为：

1. 项目人工确认的 `ONCOTREE_CODE`；
2. 项目临床诊断映射表中的标准 OncoTree code；
3. 外部报告提供的已审核癌种映射；
4. 如果只有自由文本，进入待确认状态，不自动猜测具体癌种。

优先使用 OncoTree code，而不是把中文病理文本直接拼接到 API。无法解析时：

- 仍可进行不带癌种的基因/变异基础查询（若接口允许）；
- 治疗等级、癌种特异证据和药物推荐不得自动生成；
- 报告中显示“癌种未完成标准化，癌种特异结论待审核”。

## 5. 输出审计字段

每条候选至少保存：

`ONCOKB_QUERY_TYPE`、`ONCOKB_MATCH_SCOPE`、`ONCOKB_REFERENCE_GENOME`、`ONCOKB_ONCOTREE_CODE`、`ONCOKB_QUERY_STATUS`、`ONCOKB_EXCLUSION_REASON`、`ONCOKB_RAW_RESPONSE_PATH`、`ONCOKB_DATA_VERSION`、`ONCOKB_QUERY_TIME`。

API 原始字段 `geneExist`、`variantExist`、`alleleExist` 必须保留，不能用内部判断覆盖。

