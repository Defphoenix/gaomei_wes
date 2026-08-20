# ANNOVAR 与 NetMHCpan 部署和流程接入

## 1. 许可边界

- ANNOVAR 和 NetMHCpan 均不随本仓库分发，仓库只保存安装、调用和验证脚本。
- NetMHCpan 的常规 DTU 下载许可面向学术用途，商业服务上线前必须取得商业授权。
- 数据库须逐项保存版本、参考组装、发布日期、来源和许可，不能只记录文件名。

## 2. node9 安装

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_pipeline

bash scripts/install_optional_annotation_tools.sh \
  --annovar-archive /PUBLIC/gomics/guofenghua/downloads/software/annovar.latest.tar.gz \
  --netmhcpan-archive /PUBLIC/gomics/guofenghua/downloads/software/netMHCpan-4.2estatic.Linux.tar.gz \
  --install-root /PUBLIC/gomics/guofenghua/software/WES_pipline_software
```

安装后路径：

```text
/PUBLIC/gomics/guofenghua/software/WES_pipline_software/annovar-current
/PUBLIC/gomics/guofenghua/software/WES_pipline_software/netMHCpan-current
```

## 3. ANNOVAR数据库

先下载体积较小、流程必需的核心库：

```bash
bash scripts/prepare_annovar_databases.sh \
  --annovar-home /PUBLIC/gomics/guofenghua/software/WES_pipline_software/annovar-current \
  --profile core
```

| 协议 | 作用 | 操作 |
|---|---|---|
| refGeneWithVer | 带版本号RefSeq的基因区、外显子、氨基酸改变 | gene |
| avsnp151 | dbSNP rs编号 | filter |

ClinVar 必须先确认 ANNOVAR 当前提供的精确协议ID，再使用：

```bash
bash scripts/prepare_annovar_databases.sh \
  --profile clinical \
  --clinvar-id clinvar_YYYYMMDD
```

服务器已有约200 GB gnomAD、dbNSFP 5.3a、ClinVar、TogoVar、ChinaMAP等资源。
这些大库不由 core profile 重复下载；接入前应先验证GRCh38、索引、INFO字段和许可，
再制作自定义ANNOVAR协议或在统一总表阶段按变异键合并。

下载未成功结束前不会生成 `annovar_protocols.env`。步骤7f此时只使用已经验证的
`refGeneWithVer`，不会把下载中的不完整 `avsnp151` 文件误当成正式数据库。

## 4. 流程顺序

```text
Mutect2 PASS VCF
  |-- VEP 115离线注释 ----\
  `-- ANNOVAR多库注释 ----+-- annotations_wide.tsv
                                |
                                |-- 7e人工体细胞硬过滤
                                `-- 7d新抗原生成与双HLA binding预测
```

VEP不读取ANNOVAR结果，ANNOVAR也不读取VEP结果。两者读取同一个VCF，再按
`GRCh38:CHROM:POS:REF:ALT` 合并，避免字段覆盖和坐标歧义。

主要输出：

```text
results/<pair>/annotation/<pair>.annovar.hg38_multianno.txt
results/<pair>/annotation/<pair>.annotations_wide.tsv
results/<pair>/annotation/<pair>.annotation_sources.json
```

总表列使用来源前缀：

- `VCF_*`：Mutect2证据和样本深度、AD、AF。
- `VEP_*`：转录本、consequence、HGVS、群体频率等。
- `ANNOVAR_*`：refGene、dbSNP及后续接入数据库字段。
- `SOURCE_*`：该变异是否在相应来源中成功匹配。

## 5. 双HLA结合预测

```bash
RUN_HLA_BINDING="auto"
HLA_BINDING_TOOL="both"
TOOL_NETMHCPAN="/PUBLIC/gomics/guofenghua/software/WES_pipline_software/netMHCpan-current/netMHCpan"
TOOL_MHCFLURRY="/PUBLIC/gomics/guofenghua/envs/wes/wes_hla_env/bin/mhcflurry-predict"
```

`both` 要求两个工具都存在；`auto` 运行当前可用的所有生产预测器。

```text
<pair>_hla_binding.netmhcpan.raw.txt
<pair>_hla_binding.mhcflurry.raw.tsv
<pair>_hla_binding.tsv
```

| consensus_class | 含义 |
|---|---|
| both_strong | 两个工具均预测为强结合 |
| netmhcpan_only_strong | 仅NetMHCpan预测强结合 |
| mhcflurry_only_strong | 仅MHCflurry预测强结合 |
| weak_supported | 至少一个工具为弱结合，无双强结合 |
| both_non_binder | 两个工具均不支持结合 |
| single_tool_non_binder | 只运行了一个生产工具，且不支持结合 |

默认强结合阈值为亲和力不高于50 nM；NetMHCpan同时使用 `%Rank_EL <= 0.5`。
弱结合默认不高于500 nM或NetMHCpan `%Rank_EL <= 2.0`。原始预测值始终保留，
最终报告可按验证后的产品规则调整阈值。

## 6. node9现有数据库接入状态

| 资源 | 当前状态 | 接入方式 | 总表前缀 |
|---|---|---|---|
| ClinVar | 已实测 | bgzip/tabix VCF按位点查询 | `EXTERNAL_CLINVAR_*` |
| gnomAD exomes 4.1.1 | 已实测 | 24条染色体VCF按位点查询 | `EXTERNAL_GNOMAD_*` |
| TogoVar | 已注册 | 49个日本人群VCF按位点查询 | `EXTERNAL_TOGOVAR_*` |
| 1000 Genomes | 已注册 | GRCh38 VCF按位点查询 | `EXTERNAL_1000G_*` |
| ANNOVAR refGeneWithVer | 已实测 | ANNOVAR gene protocol | `ANNOVAR_*refGeneWithVer` |
| ANNOVAR avsnp151 | 已下载并通过TP53位点实测 | ANNOVAR filter protocol | `ANNOVAR_avsnp151` |
| dbNSFP 5.3a | 待专用适配 | Tabix TSV，不冒充普通VCF | 后续 `EXTERNAL_DBNSFP_*` |
| CIViC | 待规范化和组装核验 | VCF规范化、bgzip、tabix | 后续 `EXTERNAL_CIVIC_*` |
| ChinaMAP | 待组装与索引核验 | VCF规范化、索引 | 后续 `EXTERNAL_CHINAMAP_*` |
| ClinPGx / DGIdb / PGS | 待知识库层接入 | 基因/药物/评分表，不按普通变异VCF处理 | 报告知识库字段 |

资源注册表位于参考目录的 `annotation_resources.tsv`。步骤7f只读取状态为
`enabled` 的条目，并在结果中保留版本、参考组装和许可字段。
