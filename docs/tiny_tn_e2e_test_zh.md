# 微型肿瘤-正常WES端到端测试

最近一次node9完整验收：`tiny_tn_v2_20260808_03`，状态`PASS`。TP53与ERBB2/HER2两个真值均在Mutect2 raw、filtered、PASS、VEP和人工过滤层命中。

该测试使用真实GRCh38序列生成TP53、BRCA1和ERBB2/HER2三个区域的合成双端FASTQ。正常样本保持参考序列，肿瘤样本带固定比例的TP53和ERBB2突变。

测试覆盖：

```text
FASTQ -> fastp -> BWA -> sort/index -> markdup -> post-QC -> BQSR
      -> paired Mutect2 -> FilterMutectCalls -> VEP 115
      -> ANNOVAR/dbscSNV11 -> 统一宽表 -> 人工硬过滤
      -> 新抗原候选肽 -> coverage -> 最终文本汇总
```

HLA*LA、binding、CNV、MSI、SV和TMB在该微型测试中关闭，因为三段合成靶区不足以对这些模块给出有意义的结果。它们继续由独立fixture和真实样本项目验收。

## node9运行

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation

bash scripts/run_tiny_tn_e2e_test.sh \
  --run-id tiny_tn_manual_$(date +%Y%m%d_%H%M%S)
```

默认测试根目录：

```text
/PUBLIC/gomics/guofenghua/project/wes_v2_smoke_tests/<run-id>
```

只生成FASTQ、项目目录并检查配置：

```bash
bash scripts/run_tiny_tn_e2e_test.sh \
  --run-id tiny_tn_prepare_$(date +%Y%m%d_%H%M%S) \
  --prepare-only
```

脚本拒绝复用已有`run-id`，不会覆盖或删除既有测试、正式样本、参考数据和结果。

## 验收结果

真值比较文件位于：

```text
validation/tiny_tn_validation.json
validation/tiny_tn_validation.tsv
validation/tiny_tn_validation.md
```

默认要求两个肿瘤真值突变都出现在：

- Mutect2 raw VCF；
- Mutect2 PASS VCF；
- VEP注释VCF。

人工硬过滤结果同时记录，但不作为默认强制阶段，因为真实VEP群体频率注释可能使某个模拟ALT按配置阈值被合理排除。

运行日志位于测试根目录下的`logs/`，正常、肿瘤、配对分析和真值验收分别保存，不依赖终端历史。
