# WES 注释升级计划 V2：执行总表

本计划根据最新审查意见修订。用户已批准阶段0和阶段1执行；当前 V2 代码已在独立目录实现，真实 dbNSFP 4.7c 接入仍需通过格式预检。

## 一、当前基线

| 项目 | 当前状态 | 说明 |
|---|---|---|
| VEP | 已接入 VEP 115 / GRCh38 | 已使用 --everything；先检查原始字段是否已经产生，再决定是否修改参数 |
| ANNOVAR refGeneWithVer | 已接入 | 负责 RefSeq 基因、转录本和外显子结构 |
| ANNOVAR avsnp151 | 已接入 | 负责 rsID |
| ANNOVAR dbscSNV11 | 文件和索引已存在，尚未作为主协议稳定验证 | 放入第一阶段，与 dbNSFP 一起验证 |
| ANNOVAR dbNSFP 4.7c | 文件约 71 GB，索引已存在，但 node9 文件头不是 Tab 分隔 | 当前最高优先级；预检失败前不允许正式扫描，版本固定为 4.7c |
| dbNSFP 5.3a | 另有文件 | 第一版不使用，避免字段和分数版本混用 |
| ClinVar/gnomAD/1000G/TogoVar/ChinaMAP | 数据已存在或已有接入 | 需要统一来源、版本、索引和精确匹配标记 |
| CIViC/DGIdb/ClinPGx/OMIM | 已有部分知识库接入 | 需要明确精确变异证据与基因级上下文 |
| PGS | 已有独立教育性面板代码 | 移到独立阶段，不阻塞主注释流程 |
| OncoKB | 尚未接入 | 纳入/排除和癌种解析规则已写入 `docs/oncokb_candidate_policy_v2_zh.md`；后续再接API |
| COSMIC/ClinGen/Orphanet/MONDO | 当前主流程未完成 | 放到后续增强阶段 |

## 二、正式执行顺序

| 阶段 | 名称 | 优先级 | 核心工作 | 主要输出 | 进入下一阶段的条件 |
|---|---|---:|---|---|---|
| 0 | 数据库、版本、代码基线审计 | 必须 | 建立资源清单、校验和、索引、许可、当前命令和字段快照 | database_manifest、字段快照、基线报告 | 所有当前资源可追溯，旧结果已保留 |
| 1A | dbscSNV11真实项目接入 | 最高 | 独立运行 ANNOVAR dbscSNV11，按适用剪接候选统计命中、空值、异常和key集合 | dbscSNV11报告、左连接总表 | 真实项目 key集合一致、数值无异常 |
| 1B | dbNSFP 4.7c资源修复与接入 | 最高 | 字节级诊断、来源核验、官方 staging 重取、转录本数组对齐 | 资源诊断、dbNSFP字段和差异报告 | 官方Tab格式预检通过后才进入真实项目 |
| 2 | VEP输出完整性审计 + SpliceAI | 高 | 检查 MANE、APPRIS、TSL、CCDS、DOMAINS 等原始字段；仅新增真正缺少的参数和插件 | VEP字段审计、SpliceAI字段 | 不重复开发，插件测试通过 |
| 3 | ClinVar完整字段增强 | 高 | 增加 Variation ID、CLNSIG、ONC、SCI、review、release和精确匹配 | ClinVar扩展字段 | 三类ClinVar证据分开，空值含义清楚 |
| 4 | 临床报告候选层 | 最高 | 在宽表后新增独立解释层，区分TMB候选、报告候选和人工审核 | variant_interpretation.tsv | 每条变异都有纳入/排除理由 |
| 5 | OncoKB临床注释 | 高 | 查询质量合格的报告候选，不限制为TMB accepted；支持SNV/Indel并预留CNV/SV/MSI | OncoKB字段、原始JSON、缓存和版本 | Token不入Git，API失败可降级，版本可追溯 |
| 6 | 患者报告提取表 | 高 | 从解释层提取患者版核心字段，不直接裁剪宽表 | report_variant_summary.tsv | 证据范围、匹配类型、限制语句齐全 |
| 7 | 文献结构化 | 高 | 聚合VEP、ClinVar、CIViC、OncoKB等 PMID，区分精确变异、蛋白、基因和药物层级 | literature.tsv/json | 不把 PMID 自动当作精确证据 |
| 8 | PGS独立研究模块 | 中 | 保留位点、权重、覆盖、祖源、harmonization和评分审计 | results/<pair>/germline/pgs/ | 不写入体细胞报告表，不自动生成风险等级 |
| 9 | 第二批增强 | 中/低 | InterPro、genomicSuperDups、LoFTEE、LOEUF、InterVar、COSMIC、ClinGen、MONDO/Orphanet | 可选增强字段 | 每个数据库单独完成许可和验证 |

## 三、阶段 1 的硬性要求

1. 不允许直接把 dbNSFP 的分号分隔值取第一个。
2. 必须根据报告转录本绑定对应的评分。
3. 无法完成转录本对应时，输出 transcript_match=false。
4. 同时保存报告转录本值和全部转录本值。
5. dbNSFP 4.7c 与 5.3a 不混用。
6. variant_key 必须唯一。
7. 合并前后变异行数不能因注释而增加。
8. 必须保留旧版结果进行差异比较。
9. 必须先用小型测试 VCF 验证，再进入真实项目。
10. 必须记录版本、assembly、路径、大小、校验和、许可和索引状态。

## 四、暂不执行

- 不把 PGS 作为主注释链路的第二优先级。
- 不只对 TMB accepted 变异调用 OncoKB。
- 不重复添加 --everything 已经覆盖的 VEP字段。
- 不把自动预测直接写成患者的“致病”或“用药”结论。
- 不在没有许可和访问确认前接入 COSMIC。

当前用户已确认阶段0/1执行。阶段2及 OncoKB API 调用仍保持未执行，直到阶段1真实注释验收通过。
