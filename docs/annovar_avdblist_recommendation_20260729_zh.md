# ANNOVAR hg38可下载数据库取舍建议

报告日期：2026-07-29  
目标：GRCh38 tumor-normal WES、肿瘤注释、新抗原和后续罕见病/科普报告

## 总结

用户提供的 `avdblist` 包含89个主文件，压缩体积合计约181 GiB，且大量条目是
同一数据库的历史版本。不能全部下载。

node9已经具备：

- ANNOVAR `refGeneWithVer`、`ensGene`、`avsnp151`
- ClinVar GRCh38，文件日期2026-07-15
- gnomAD exomes 4.1.1，chr1-22、X、Y
- dbNSFP 5.3a GRCh38
- TogoVar、ChinaMAP和1000G人群频率资源
- CIViC 2026-07快照
- 后续可接OncoKB API

## 建议下载

| 数据库 | 建议 | 作用 | 原因 |
|---|---|---|---|
| `dbscsnv11` | 建议现在下载 | ADA/RF剪接影响预测 | 体积约96 MB，接入简单，可补充剪接位点判断 |
| `dbnsfp47c` | 商业流程建议评估后下载 | 多算法致病性评分 | ANNOVAR文档将`c`版标为适合商业使用；约18.5 GB压缩 |
| `intervar_20180118` | 罕见病模块可选 | 自动化ACMG线索 | 当前node9官方`avdblist`仅列出该旧版；只可作开发辅助，不能替代人工判读 |

## 已有更新版本，不需要下载

| 清单中的数据库 | 现有资源 | 结论 |
|---|---|---|
| `avsnp142/144/147/150` | 已有`avsnp151` | 不下载旧版 |
| `avsnp151` | 已完整下载并验证 | 不重复下载 |
| 所有`clinvar_2014...20240611` | 本地ClinVar 2026-07-15 | 不下载 |
| `dbnsfp30a/33a/35a/41a/42a/47a` | 本地dbNSFP 5.3a | 研究分析不重复下载 |
| `dbnsfp*_interpro` | dbNSFP 5.3a包含更丰富字段 | 暂不下载，先做字段核查 |
| `gnomad_exome/211/40/41_exome` | 本地gnomAD exomes 4.1.1 | 不下载 |
| `gnomad*_genome` | 当前是WES流程 | 不下载；WGS/深度内含子分析时再考虑 |
| `refGene/refGeneWithVer`全部条目 | 已有refGeneWithVer及mRNA | 不下载 |
| `ensGene40/41/20211019` | 已有更新ensGene，VEP使用Ensembl 115 | 不下载旧版 |
| `1000g2014oct/2015aug` | 本地GRCh38 1000G | 不下载 |
| `mcap`、`revel`、`ljb26_all` | dbNSFP 5.3a提供同类评分 | 不下载 |

## 明确不建议下载

| 数据库 | 原因 |
|---|---|
| `cosmic70` | 2014/2015时代旧版本，且COSMIC存在许可要求 |
| `esp6500*` | 老旧人群库，被gnomAD覆盖 |
| `exac03*` | 老旧人群库，被gnomAD覆盖 |
| `kaviar_20150923` | 老旧聚合变异库 |
| `hrcr1` | 旧HRC资源，不适合作为当前主要频率库 |
| `nci60` | 肿瘤细胞系数据，不是患者临床变异知识库 |
| `intervar_20180118` | 版本过旧，不建议作为当前临床报告核心结论；如为开发适配可下载 |
| `exome.hg38_multianno` | 预计算的大型结果文件，不适合当前按样本注释 |
| `hg38.exon.mutation...` | 预计算外显子变异集合，非本流程必要资源 |
| 所有旧版ClinVar/dbSNP/dbNSFP | 只增加冲突和磁盘占用 |

## 按需求可选

| 数据库 | 场景 | 当前建议 |
|---|---|---|
| `icgc28` | 肿瘤复发/癌种历史注释 | 可选；优先CIViC和后续OncoKB |
| `gene4denovo201907` | trio新发突变/罕见病 | 当前不是trio流程，暂缓 |
| `regsnpintron` | 深内含子SNV优先级 | WES捕获有限，暂缓 |
| `abraom` | 巴西人群频率 | 中国人群项目优先ChinaMAP/TogoVar |
| `gme` | 中东人群频率 | 有特定人群需求时再加 |
| `gnomad41_genome` | 非编码/全基因组频率 | 当前WES不需要 |
| `icgc28` | 历史癌症体细胞变异 | 可作研究交叉验证，不作为核心临床库 |
| `knownGene`、`kgXref` | UCSC转录本映射 | 已有VEP、RefSeq、Ensembl，暂不需要 |
| `tmcsnpdb` | 特定人群小型SNP库 | 信息较旧，先核验来源和许可 |

## dbNSFP商业使用提醒

本地 `dbNSFP5.3a` 版本较新，适合研发分析，但dbNSFP聚合的各预测算法有不同许可。
不能因为数据库文件能够下载，就默认所有字段均可用于商业报告。

建议：

1. 研发大表使用本地5.3a，并为每个字段保存算法来源。
2. 商业报告优先使用许可核验通过的字段。
3. 可下载ANNOVAR `dbnsfp47c` 作为官方标注的商业兼容基线。
4. 5.3a与4.7c并存，不覆盖；总表注明版本和来源。

## 推荐下载顺序

第一阶段：

```text
dbscsnv11
```

第二阶段，确认商业许可策略后：

```text
dbnsfp47c
```

第三阶段，开发罕见病模块时先下载旧版用于接口开发，后续必须寻找并验证更新来源：

```text
intervar_20180118
```

其余数据库暂不下载。
