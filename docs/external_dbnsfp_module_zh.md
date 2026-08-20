# EXTERNAL_DBNSFP 模块说明

更新时间：2026-08-07

## 结论

当前 node9 的 `hg38_dbnsfp47c.txt` 可以确认“正文结构稳定，但表头与正文不匹配”：表头为 154 个空白分隔字段，正文为 131 个 Tab 分隔字段。该资源不能直接作为 ANNOVAR `dbnsfp47c` protocol 使用。

V2 已封装独立模块 `EXTERNAL_DBNSFP`，它遵守以下边界：

1. 原始 TXT 和旧 IDX 只读，永不覆盖。
2. 先按已核实的 131 列正文 schema 生成独立 staging 副本。
3. staging 副本单独压缩、单独建立 Tabix 索引。
4. 只对标准化主 VCF 按 `variant_key` 查询并左连接。
5. 非 SNV 标记为 `not_applicable_variant_type`，数据库未命中标记为 `not_matched`，工具或结构错误标记为 `annotation_error`。
6. 预测分数只能作为辅助证据，不能单独产生致病性、药物敏感性或患者风险结论。

## 代码位置

| 文件 | 作用 |
|---|---|
| `scripts/external_dbnsfp.py` | 生成 schema sidecar，并按 `variant_key` 查询独立 BGZF+Tabix 资源 |
| `scripts/stage_external_dbnsfp.sh` | 从原始 TXT 生成不覆盖原文件的 staging 副本 |
| `scripts/07f_annovar_merge.sh` | 在统一注释步骤中按配置接入外部 TSV |
| `scripts/merge_variant_annotations.py` | 将一个或多个外部注释表左连接到主变异集合 |
| `tests/test_external_dbnsfp.py` | 131 列 schema 和异常 schema 测试 |

## 首次准备

以下命令只会向新目录写入文件；`DB_ORIGINAL` 必须指向现有只读文件：

```bash
DB_ORIGINAL=/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation/audit/stage1b_official_dbnsfp47c/hg38_dbnsfp47c.txt
STAGING_ROOT=/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation/reference/external_dbnsfp47c_staging

DB_ORIGINAL="$DB_ORIGINAL" STAGING_ROOT="$STAGING_ROOT" \
  bash scripts/stage_external_dbnsfp.sh
```

这一步需要重新写出一份压缩 staging 文件，预计占用大量磁盘和较长时间。不要在原 71GB 文件上执行 `sed -i`，也不要复制其他文件的表头或继续复用旧 IDX。

完成后应存在：

```text
dbnsfp47c.schema.json
hg38_dbnsfp47c.external.txt.bgz
hg38_dbnsfp47c.external.txt.bgz.tbi
checksums.sha256
provenance.txt
```

## 小型 fixture 验收

在真实 WES 之前，至少验证：

```bash
python3 tests/test_external_dbnsfp.py
```

真实 staging 副本的验收还应确认：

- header 为 131 个 Tab 字段；
- `#Chr/Start/End/Ref/Alt` 位于第 1-5 列；
- 抽样行均为 131 列；
- `.tbi` 是针对该 staging 文件新建的；
- 查询结果与 `variant_key` 精确匹配；
- TXT、BGZF 和 TBI 的 SHA256 都写入审计文件。

## 配置开启

默认关闭，避免未验收资源影响主流程。只有 staging 通过验收后，在项目 somatic config 中填写：

```bash
RUN_DBNSFP_ANNOTATION=false
RUN_EXTERNAL_DBNSFP=true
EXTERNAL_DBNSFP_DATABASE="/path/to/hg38_dbnsfp47c.external.txt.bgz"
EXTERNAL_DBNSFP_INDEX="/path/to/hg38_dbnsfp47c.external.txt.bgz.tbi"
EXTERNAL_DBNSFP_SCHEMA="/path/to/dbnsfp47c.schema.json"
EXTERNAL_DBNSFP_TABIX="/path/to/tabix"
```

然后运行：

```bash
bash run_pipeline.sh --config configs/<pair>.somatic.config.sh step 7f
```

输出包括：

```text
results/<pair>/annotation/<pair>.external_dbnsfp.tsv
results/<pair>/annotation/<pair>.external_dbnsfp.summary.json
results/<pair>/annotation/<pair>.annotations_wide.tsv
```

主要字段前缀为 `EXTERNAL_DBNSFP_`，包括：

```text
EXTERNAL_DBNSFP_STATUS
EXTERNAL_DBNSFP_REASON
EXTERNAL_DBNSFP_SCHEMA_VERSION
EXTERNAL_DBNSFP_SOURCE
EXTERNAL_DBNSFP_<131-column-body-field>
```

## 当前资源的字段边界

当前 131 列正文不包含以下 23 个表头字段：

```text
Polyphen2_*  VEST4_*  REVEL_*  ClinPred_*  AlphaMissense_*
CADD_*       GenoCanyon_*  LINSIGHT*
```

因此在当前资源上不能声称已经获得 CADD、REVEL、AlphaMissense、PolyPhen2、VEST4、ClinPred、GenoCanyon 或 LINSIGHT 结果。若要补齐这些字段，应获取与正文配套的官方资源，或者另外接入明确标注版本的独立数据库，不能给当前文件人为补列。

## 状态解释

| 状态 | 含义 | 报告处理 |
|---|---|---|
| `matched` | 标准化 SNV 在资源中精确命中 | 可展示预测值和来源 |
| `not_matched` | 适用变异未找到记录 | 显示未匹配，不解释为阴性 |
| `not_applicable_variant_type` | 例如 indel 不属于当前 SNV资源适用范围 | 不计入该数据库命中率分母 |
| `annotation_error` | Tabix、字段数或解析失败 | 进入技术审计，不用于临床结论 |

