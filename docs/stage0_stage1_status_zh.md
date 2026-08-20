# WES 注释升级 V2：阶段 0/1 执行状态

更新时间：2026-08-07

## 结论

V2 已在独立目录完成实现，并已复制到 node9：

```text
/Users/mac/Documents/wes/test_run_workspace_v2
/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation
```

旧目录和旧项目结果没有删除或覆盖。

| 阶段 | 状态 | 结论 |
|---|---|---|
| 阶段0 | `PASS` | node9 资源清单完成，37项资源存在 |
| 阶段1A dbscSNV11 | `PASS` | 旧 WES 真实项目测试通过，168个主键集合一致 |
| 阶段1B dbNSFP 4.7c | `BLOCKED_RESOURCE_FORMAT` | `DBNSFP_HEADER_BODY_SCHEMA_MISMATCH_SUSPECTED`；官方 staging 已完成全量诊断，但资源仍不可用 |
| 阶段1总体 | `PARTIAL` | 1A完成，1B资源格式未验收；暂不进入SpliceAI |

## 阶段 0：资源审计

阶段 0 已完成。审计脚本会输出：

- `database_manifest.tsv`
- `database_manifest.json`

每条资源记录路径、大小、索引、版本、来源、许可、assembly 和状态。gnomAD 分染色体 VCF 会逐个分片记录，避免只记录目录而掩盖缺失分片。

node9 当前已审计资源包括：

- ANNOVAR `refGeneWithVer`、`avsnp151`、`dbscSNV11`、`dbNSFP 4.7c`
- ClinVar、1000 Genomes、ChinaMAP
- gnomAD exomes v4.1.1 分片
- CIViC、DGIdb、ClinPGx、mim2gene、PGS Catalog
- dbNSFP 5.3a 仅登记为 `not_used`，不会与 4.7c 混用

## 阶段 1：实现和验收规则

阶段 1 已完成代码实现和小型 fixture 测试；阶段1A已完成真实 node9 WES 接入，阶段1B因dbNSFP资源格式阻塞。阶段1B的阻塞原因固定为 `DBNSFP_HEADER_BODY_SCHEMA_MISMATCH_SUSPECTED`，直到新资源完成正文列数、字段、索引和真实项目验收。

### 已实现

1. 统一 `variant_key`：`GRCh38:chrom:minimal_pos:minimal_ref:minimal_alt`。
2. 标准化、拆分、左对齐并完成 REF 校验后的主 VCF 是唯一输出变异集合；VEP、ANNOVAR 和外部资源只能按 `variant_key` 左连接，不能制造额外变异行。
3. 注释合并前后检查 `variant_key` 集合、重复键和来源专属键；VEP漏注释的主集合变异仍保留，并记录 `VEP_ANNOTATION_STATUS` 和 `VEP_ANNOTATION_ERROR`。
4. 检查 AF、MAX_AF、群体频率等数值是否为有限值且在 `[0, 1]`。
5. 按数据库、字段和Consequence统计缺失；结构必需字段缺失才失败，`ANNOTATION_MAX_MISSING_FRACTION`仅保留为描述性告警，不再作为所有字段的统一失败阈值。
6. 统计 dbNSFP `matched`、`not_matched`、`not_available` 三种转录本状态，并按配置验收匹配率。
7. dbNSFP 无法提供转录本索引时，不取第一个分号值；保留 `_ALL`，报告转录本字段写 `.`。
8. ANNOVAR 文本库预检 Tab 分隔、核心字段、候选字段、正文列数分布、染色体抽样和目标字段值范围。

### node9 的 dbNSFP 4.7c 发现

官方 ANNOVAR staging 已在独立目录完成下载和全量诊断，未覆盖正式文件。文件存在且规模完整：

```text
hg38_dbnsfp47c.txt      约 71G，约 83,293,581 行
hg38_dbnsfp47c.txt.idx  约 19M
```

全量诊断显示：第一行表头有 0 个 Tab、153 个空格、154 个字段；正文 83,293,580 行全部为 131 列、每行 130 个 Tab。开始/中部/结尾抽样以及 25 条染色体抽样均为 131 列，未发现正文列数漂移，但表头与正文不匹配，且核心字段位置和目标字段均无法通过预检。当前状态应定义为疑似表头与正文列结构不匹配，即 `DBNSFP_HEADER_BODY_SCHEMA_MISMATCH_SUSPECTED`。因此 ANNOVAR 会出现：

```text
Finished reading 0 column headers for '-dbtype dbnsfp47c'
```

V2 会在正式 ANNOVAR 扫描前拒绝该资源并输出预检 JSON，不再让 71G 文件进入注释扫描。这个问题不是内存不足，也不是文件大小本身导致；官方 staging 与当前正式文件的 TXT/IDX SHA256 完全相同，说明这次官方 ANNOVAR 下载仍返回同一结构异常资源。需要重新获得正确的 ANNOVAR Tab 分隔版 4.7c，或在确认来源格式后增加专用转换/读取方案。当前不使用 dbNSFP 5.3a 代替，避免版本混用。V2提供独立的 `scripts/stage_annovar_database.sh`，下载到 `humandb_staging/dbnsfp47c/`，先形成同批TXT/IDX，再进行切换；失败或未配对时不会覆盖正式目录。

### 阶段1B路线约束

- 路线A：官方 ANNOVAR 预处理版 `dbnsfp47c`，使用 ANNOVAR protocol 和同批新生成的 IDX。
- 路线B：dbNSFP官方原始发行版，单独命名为 `EXTERNAL_DBNSFP`，使用专用解析器和专用索引。
- 禁止把路线B的原始文件、路线A的表头或旧IDX混合使用。

## 阶段1A真实项目结果

旧项目 `SH05677_vs_SH05678` 的标准化主 VCF 为 168 个变异。已有 VEP 结果识别出 18 个剪接候选；其中14个为dbscSNV11适用的SNV，命中11个，适用但未命中3个，另有4个因等位基因类型不适用。其余变异按 `not_applicable_region`、`not_applicable_variant_type`、`source_unavailable` 和 `annotation_error` 分流；ANNOVAR合并前后 `variant_key` 集合一致。

详细文件位于本地审计目录，并已同步到 node9：

```text
/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation/audit/stage1a_dbscsnv11/
```

逐位点dbscSNV报告区分 `matched`、`not_matched`、`not_applicable_variant_type`、`not_applicable_region`、`source_unavailable` 和 `annotation_error`，命中率分母只使用真正适用的SNV剪接候选。18个VEP剪接候选中有14个SNV和4个INDEL，因此11/14才是本项目dbscSNV命中率，不能使用11/18。

全量 dbNSFP 审计文件：

```text
audit/stage1_node9_results/stage1b_dbnsfp47c/staging_diagnostic_v2_full.json
audit/stage1_node9_results/stage1b_dbnsfp47c/staging_diagnostic_v2_full.log
```

## 当前验证结果

本地和 node9 均已通过：

- Bash 语法检查
- Python 编译检查
- ANNOVAR/VEP 合并轻量测试
- HLA、CNVkit、MSI、VEP 人工过滤回归测试
- 阶段1 key 集合、数值范围、缺失比例、转录本规则测试

## 下一步

在用户确认 dbNSFP 4.7c 数据源后：

1. 修复或替换 dbNSFP 4.7c 文件格式；
2. 重新通过小型 ANNOVAR fixture；
3. 使用旧 WES 项目复制出的 VCF 做阶段1真实注释测试；
4. 对比旧版和 V2 的 `variant_key`、字段命中率和缺失率；
5. 验收后再进入阶段2：VEP完整性审计、SpliceAI和 ClinVar字段增强。
