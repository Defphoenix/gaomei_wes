# Changelog

## Unreleased

- 暂无。

## v3.0.0 - 2026-08-20

当前完整研发版。除v1.0主流程外，重点增加：

- 规范化GRCh38 VCF作为唯一变异主集合，多等位拆分、左对齐、REF校验后生成稳定
  `variant_key`；所有注释源按键左连接，不能因VEP未命中而丢失主集合变异。
- VEP 115、ANNOVAR、dbscSNV11和独立 `EXTERNAL_DBNSFP` 查询模块；dbNSFP 4.7c
  154/131字段异常通过版本化schema和独立BGZF/Tabix staging处理，不复用ANNOVAR idx。
- OncoKB两阶段候选、未知癌种模式、API缓存、原始JSON和证据字段保留；Token不进入仓库。
- ClinPGx药物标签/临床变异解释、ClinGen/ClinVar遗传肿瘤候选、胚系报告和遗传特征模块。
- 中文患者级HTML/PDF模板、结构化JSON/TSV、mini-BAM、校验清单和Web交付包。
- Django/React本地任务门户、Linux Agent、云端桥接、项目状态/日志同步和角色权限边界。
- node9完整注释profile、微型tumor-normal端到端fixture和19组代码/契约回归测试。

大型数据库、参考数据、HLA图、MHC模型、受许可工具和API密钥不随Git发布。v3.0.0
仍是科研与研发版本，不能替代临床验证、人工审核和受控知识库治理。

- 新增ANNOVAR安装、核心数据库准备和步骤7f；VEP与ANNOVAR读取同一PASS VCF，
  按规范化GRCh38变异键生成带来源前缀的统一大表和来源JSON。
- HLA binding的auto模式改为运行全部可用生产预测器；新增NetMHCpan与MHCflurry
  原始结果、标准化字段及双工具强结合共识分类。
- 新增独立 Django WES 门户、React内部管理端和 Linux WES Agent；公开官网保持冻结。
- React管理端复用高美Web登录与Dashboard视觉，接入真实项目、任务、日志、报告和双IGV数据。
- 本地与未来云端用户数据库相互独立，当前本地阶段不启用FRP。
- 新增不可变config快照和SHA256，Agent仅执行结构化参数及白名单config覆盖项。
- 新增任务暂停请求、断点继续、revision重跑、软归档和既往分析关联。
- 新增步骤时间线、stdout/stderr持久日志分块和完整本地日志文件。
- 标准交付增加`manifest.json`、`checksums.sha256`、完整日志和config快照。
- 新增患者/项目搜索、多肿瘤配对、参数审核、任务状态、两级报告审核和审计模型。
- 新增结构化 `report.json`、中文待审核PDF、最终报告突变表和IGV小BAM交付阶段。
- 小BAM按 `pair_id` 和样本编号隔离，默认截取报告位点上下游500 bp；空结果安全跳过。
- 开发存储提供10分钟短效签名URL和HTTP Range；客户项目访问默认30天。
- Mutect2和FilterMutectCalls在capture BED两侧默认增加100 bp局部组装上下文。
- 新增VEP后可审计人工硬过滤步骤7e，输出过滤VCF、逐位点TSV和参数JSON。
- 默认阈值为TLOD 6.3、tumor DP 20、tumor ALT 5、tumor AF 2%、normal DP 20、
  normal ALT 2、normal AF 2%、群体最大AF 0.1%；群体AF缺失按通过处理。
- 新抗原和TMB默认读取人工过滤后的VEP VCF；TMB继续独立执行consequence和分母筛选。

## v1.0.0 - 2026-07-17

首个完整研发版，支持单样本胚系和 tumor-normal 配对 WES。主要能力：

- 一键安装的 prefix-based mamba 环境及精确软件 manifest。
- FASTQ QC、修剪、BWA、去重、比对后 QC、BQSR 和 BAM 完整性检查。
- 配对项目中 normal/tumor 仅运行到 BQSR/HLA，Mutect2 只在 somatic 阶段运行一次。
- Mutect2 F1R2 方向偏倚模型、可选污染估计、PoN 和 AF-only germline resource。
- VEP 115 离线注释、8-15mer 新抗原、HLA*LA 分型和 MHCflurry/NetMHCpan binding。
- CNVkit matched/prebuilt normal CNV；mosdepth 无基线时仅输出 depth QC。
- MSIsensor-pro paired MSI、严格 VEP TMB、覆盖度和中文汇总报告。
- 单步、断点、状态检查和真实配对样本回归测试。

真实样本验证期间修复：

- GATK Java 17、SnpEff Java 21 环境隔离。
- Picard 3.4 `MINIMUM_PCT` 参数兼容。
- `samtools markdup` 参数兼容。
- BQSR 输出未完成时被下游提前读取的问题。
- VEP cache 生效配置和空 VCF 处理。
- MSI 解析器读取自身旧摘要导致错误 MSI-H 的问题。
- Mutect2 测试下采样值过低的问题。
- mosdepth depth-ratio 被误标为正式 CNV 的问题。
- `bedtools multicov` 在大型 WES BED 上重复且耗时的问题。

v1.0.0 仍是研发/验证版。正式临床或工业发布前需完成 PoN、gnomAD AF-only、
同平台 CNV reference、panel MSI/TMB 阈值、LOD/重复性/准确性和临床知识库验证。
