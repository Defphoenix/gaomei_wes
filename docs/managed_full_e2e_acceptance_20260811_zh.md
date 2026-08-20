# 受管 WES 全链路 R003 验收记录

## 1. 验收范围

- 项目代码：`GM-DEV-WES-0001`
- 运行修订：`R003`
- node9 项目根目录：`/PUBLIC/gomics/guofenghua/project/gaomei_wes_project_test`
- 分析目录：`projects/GM-DEV-WES-0001/runs/R003/demo_pair01_tumor_vs_demo_pair01_normal`
- 模式：配对肿瘤-正常样本
- 参考组装：GRCh38
- 测试数据：合成 FASTQ，normal/tumor 各 121,980 对 reads

## 2. 端到端结果

| 模块 | 状态 | 验收结果 |
| --- | --- | --- |
| FASTQ 软链接与项目修订目录 | PASS | 输入未复制；运行保存在 `runs/R003` |
| fastp、BWA、排序、去重复、BQSR | PASS | normal 与 tumor 均生成完整 BQSR BAM |
| 胚系 HaplotypeCaller | PASS | 检出 ATP7B、ALDH2 两个预置真值 |
| 配对 Mutect2 | PASS | TP53、ERBB2、BRAF 三个预置真值均进入 PASS VCF |
| 方向偏倚模型 | PASS | 生成并用于 FilterMutectCalls |
| VEP 115 | PASS | 三个体细胞变异完成离线注释 |
| ANNOVAR | PASS | `refGeneWithVer`、`avsnp151`、`dbscsnv11` 执行成功 |
| 标准化主变异集合 | PASS | REF 校验、多等位拆分、左对齐后生成 variant_key；3 入 3 出 |
| EXTERNAL_DBNSFP | TEST PASS | 胚系 rs671 命中真实 dbNSFP 记录；当前仅为定点测试资源 |
| ClinVar/TogoVar/ClinPGx | PASS | ATP7B 命中 Wilson 病致病记录；rs671 命中药物反应、人群频率和 PGx |
| OncoKB | PASS | 体细胞 2 条候选查询，2 条达到 allele match，API 错误 0 |
| 人工硬过滤 | PASS | 3 条输入全部通过既定测序证据阈值 |
| 新抗原候选肽 | PASS | 2 个蛋白改变记录，生成 184 条 8-15mer 肽 |
| NetMHCpan + MHCflurry | PASS | 输出 1,104 个肽-HLA组合及双工具共识分类 |
| CNVkit matched-normal | PASS | 完成 reference、CNR、CNS、call、SEG 和 VCF |
| 覆盖度 | PASS | 目标区平均深度约 200x |
| TMB | DEVELOPMENT PASS | 2 条纳入；测试 BED 仅 0.005406 Mb，数值不可作临床解释 |
| 胚系解释 | PASS | ATP7B 单基因病候选 1 条；rs671 仅进入 PGx/科普，不再误归入单基因病 |
| PGS/遗传特征 | PASS WITH LIMITATION | rs671 可解释；其余 PGS 因 WES 位点覆盖不足被正确停止解释 |
| JSON/PDF/IGV mini-BAM | PASS | 生成 10 页 PDF、报告 JSON、最终变异表及两个 mini-BAM |
| BAM 内网服务 | PASS | node9 `29180` 健康检查通过，Range 请求返回 HTTP 206 |
| 云端同步、修订与患者下载 | PASS | 报告 ID 6；revision 1/2 哈希审计齐全；患者可见；PDF 下载哈希与 node9 一致 |

## 3. 本轮修复

1. TogoVar 多值频率字段允许 `|`、`;`、`,` 分隔，并逐值进行数值范围验证。
2. 空患者姓名/编号不再使患者级报告生成脚本返回非零状态。
3. BAM 服务默认根目录统一为 `gaomei_wes_project_test/bam_links`。
4. Nginx 独立环境及运行时缓存目录补齐，IGV 所需 HTTP Range 已验证。
5. 胚系单基因病候选增加最大人群频率门槛；常见 rs671 保留原始注释，但分流到 PGx/科普。
6. 云端桥接增加同一 node、患者、upload_id 的报告修订能力及 payload SHA256 审计记录。

云端 revision 2 最终状态：

- 报告 ID：`6`
- 状态：`released`
- 最终报告变异：`2`
- 胚系单基因病候选：`1`（ATP7B）
- 药物基因组匹配：`1`（ALDH2 rs671）
- PDF SHA256：`0578a2c615e565f34987d99bd126536145833a9a648488393b006841c3c94ec6`

## 4. 尚未达到生产完整状态的部分

| 缺口 | 当前状态 | 正式使用前要求 |
| --- | --- | --- |
| Mutect2 污染估计 | 未运行 | 配置并索引 `small_exac_common_3.hg38.vcf.gz` 或等价 validated common-sites 资源 |
| MSI | smoke / NOT_RUN | 针对捕获 BED 生成并验证 MSIsensor 位点列表 |
| SV/Manta | 本次跳过 | 在覆盖适合的真实数据上执行并建立阳性/阴性质控 |
| 全量 dbNSFP 4.7c | 未生产接入 | 当前真实命中来自定点测试 staging；需完成 71 GB 资源的正确 schema/index 生产化 |
| HLA typing | 本次使用固定等位基因 | 合成靶向 reads 不适合 HLA*LA；真实 WES 应使用正常样本 BAM 自动分型 |
| TMB 分母 | 未验证 | 使用 panel/WES 有效可评估编码区，而不是本次 6 区域测试 BED |
| CNV | 研发结果 | 增加同平台正常队列、纯度/倍性评估和方法学验证 |
| PGS | 大部分 withheld | WES 不覆盖多数常见非编码位点；不得用缺失位点补零 |
| MultiQC | 未形成完整 HTML | 检查模块输入命名与 MultiQC 采集配置 |

## 5. 关键交付路径

```text
results/demo_pair01_tumor_vs_demo_pair01_normal/web_delivery/
  demo_pair01_tumor_vs_demo_pair01_normal.report.json
  demo_pair01_tumor_vs_demo_pair01_normal.report.pdf
  demo_pair01_tumor_vs_demo_pair01_normal.report_variants.tsv
  manifest.json
  checksums.sha256
  igv/
    demo_pair01_tumor.report_loci.bam(.bai)
    demo_pair01_normal.report_loci.bam(.bai)
```

内网完整 BAM 地址前缀：

```text
http://192.168.3.109:29180/bam/GM-DEV-WES-0001/
```

## 6. 验收结论

R003 已证明从配对 FASTQ、胚系与体细胞检测、多源注释、OncoKB、新抗原、CNV、TMB，到患者级 JSON/PDF、IGV mini-BAM 和云端患者下载的主链路可以贯通。

该结论属于研发端到端验收，不等同于临床方法学验证。上表中的污染估计、MSI、SV、全量 dbNSFP、TMB 分母、CNV 队列及报告审核要求必须在正式发布前逐项关闭。
