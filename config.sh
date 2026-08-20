#!/bin/bash
#===============================================================================
# config.sh - WES流程基础配置
#
# 说明: 编号分析步骤先加载本文件，再由项目 configs/*.config.sh
#       覆盖本次任务的样本、参考库、环境、输出目录和运行开关。
#
# 测试用轻量默认值请使用 config_test.sh。
#===============================================================================

PIPELINE_VERSION="${PIPELINE_VERSION:-3.0.0}"

#---------------------------------------
# 项目与样本
#---------------------------------------
PROJECT_NAME="${PROJECT_NAME:-wes_pipeline}"
PROJECT_DIR="${PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
SAMPLE_ID="${SAMPLE_ID:-sample}"
SAMPLE_TYPE="${SAMPLE_TYPE:-germline}"
ANALYSIS_MODE="${ANALYSIS_MODE:-single}"     # single / tumor_normal / multi

NORMAL_SAMPLE_ID=""
NORMAL_BAM=""
TUMOR_SAMPLE_ID="${TUMOR_SAMPLE_ID:-${SAMPLE_ID}}"
TUMOR_BAM="${TUMOR_BAM:-}"

#---------------------------------------
# 原始数据
#---------------------------------------
RAW_DATA_DIR="${RAW_DATA_DIR:-${PROJECT_DIR}/data}"
FASTQ_R1="${FASTQ_R1:-${RAW_DATA_DIR}/${SAMPLE_ID}_R1.fastq.gz}"
FASTQ_R2="${FASTQ_R2:-${RAW_DATA_DIR}/${SAMPLE_ID}_R2.fastq.gz}"

#---------------------------------------
# 参考基因组
#---------------------------------------
REFERENCE_DIR="${REFERENCE_DIR:-${PROJECT_DIR}/reference}"
REFERENCE_GENOME="${REFERENCE_GENOME:-${REFERENCE_DIR}/hg38/Homo_sapiens_assembly38.fasta}"
REFERENCE_DICT="${REFERENCE_DICT:-${REFERENCE_GENOME%.*}.dict}"
REFERENCE_BWA_INDEX="${REFERENCE_BWA_INDEX:-${REFERENCE_GENOME}}"
REFERENCE_GENOME_VERSION="hg38"

#---------------------------------------
# 数据库
#---------------------------------------
DBSNP_VCF="${DBSNP_VCF:-${REFERENCE_DIR}/dbsnp_146.hg38.vcf.gz}"
DBSNP_VCF_INDEX="${DBSNP_VCF_INDEX:-${DBSNP_VCF}.tbi}"
MILLS_VCF="${MILLS_VCF:-${REFERENCE_DIR}/Mills_and_1000G_gold_standard.indels.hg38.vcf.gz}"
KNOWN_INDELS_VCF="${KNOWN_INDELS_VCF:-${MILLS_VCF}}"
THOUSAND_G_VCF="${THOUSAND_G_VCF:-${REFERENCE_DIR}/1000G_phase1.snps.high_confidence.hg38.vcf.gz}"

#---------------------------------------
# 区间文件
#---------------------------------------
INTERVAL_FILE="${INTERVAL_FILE:-}"

#---------------------------------------
# SnpEff
#---------------------------------------
SNPEFF_DB="GRCh38.105"
SNPEFF_DATA_DIR="${PROJECT_DIR}/snpeff_db"
SNPEFF_CONFIG="${PROJECT_DIR}/snpeff_db/snpEff.config"

#---------------------------------------
# VEP
#---------------------------------------
VEP_INPUT_VCF="${VEP_INPUT_VCF:-}"         # 留空时按 CALLER_MODE 自动选择过滤VCF
VEP_CACHE_DIR="${VEP_CACHE_DIR:-${REFERENCE_DIR}/vep_cache}"
VEP_SPECIES="homo_sapiens"
VEP_ASSEMBLY="GRCh38"
VEP_CACHE_VERSION="115"
VEP_FASTA="${VEP_FASTA:-${REFERENCE_GENOME}}"

#---------------------------------------
# CNVkit
#---------------------------------------
CNVKIT_REFERENCE=""
CNVKIT_TARGET_BED="${CNVKIT_TARGET_BED:-${INTERVAL_FILE}}"
CNVKIT_ANTITARGET_BED=""
CNV_METHOD="auto"                         # auto/cnvkit/depth_qc；depth仅为旧别名
CNV_REQUIRE_REFERENCE=false               # true时没有matched/pooled normal reference即终止
CNVKIT_PROCESSES=2
CNV_NEUTRAL_LOW=0.75
CNV_NEUTRAL_HIGH=1.25
CNVKIT_SEGMENT_PARAMS=""
CNVKIT_CALL_PARAMS=""

#---------------------------------------
# MSIsensor-pro
#---------------------------------------
MSISENSOR2_LIST=""
MSISENSOR_MODE="auto"                     # auto/paired/tumor_only/smoke
MSISENSOR_THREADS=2
MSISENSOR_SCAN_REFERENCE=false             # true时由参考FASTA生成位点list
MSISENSOR_TUMOR_ONLY_THRESHOLD=0.1
MSI_MIN_LENGTH=10
MSI_MIN_COVERAGE=15
MSI_SMOKE_TEST=true                       # 无normal/baseline时生成可读summary，不冒充正式MSI结果
MSI_STATUS_LOW_THRESHOLD=3                # MSI score低阈值: <3% 默认判为MSS
MSI_STATUS_HIGH_THRESHOLD=20              # MSI score高阈值: >=20% 默认判为MSI-H

#---------------------------------------
# Manta
#---------------------------------------
MANTA_CONFIG=""
MANTA_THREADS=2

#---------------------------------------
# 运行环境与工具路径
# 说明:
#   1. 优先在这里配置服务器上的 conda 环境和软件路径。
#   2. 如果工具在 PATH 中，保留工具名即可；如果服务器路径不同，改成绝对路径。
#   3. ${VAR:-default} 写法允许在命令行或外层调度系统中临时覆盖。
#---------------------------------------

CONDA_BASE="${CONDA_BASE:-${HOME}/miniforge3}"
ENV_ROOT="${ENV_ROOT:-${PROJECT_DIR}/.conda_envs}"
MAIN_ENV_PREFIX="${MAIN_ENV_PREFIX:-${ENV_ROOT}/big_wes_pipeline_env}"
VEP_ENV_PREFIX="${VEP_ENV_PREFIX:-${ENV_ROOT}/wes_vep_env}"
SNPEFF_ENV_PREFIX="${SNPEFF_ENV_PREFIX:-${ENV_ROOT}/wes_snpeff_env}"
HLA_ENV_PREFIX="${HLA_ENV_PREFIX:-${ENV_ROOT}/wes_hla_env}"
HLA_TYPING_ENV_PREFIX="${HLA_TYPING_ENV_PREFIX:-${ENV_ROOT}/wes_hla_typing_env}"
CNV_ENV_PREFIX="${CNV_ENV_PREFIX:-${ENV_ROOT}/wes_cnv_env}"
SV_ENV_PREFIX="${SV_ENV_PREFIX:-${ENV_ROOT}/wes_sv_env}"

PIPELINE_EXTRA_PATHS="${PIPELINE_EXTRA_PATHS:-${MAIN_ENV_PREFIX}/bin:${VEP_ENV_PREFIX}/bin:${HLA_ENV_PREFIX}/bin:${HLA_TYPING_ENV_PREFIX}/bin:${CNV_ENV_PREFIX}/bin:${SV_ENV_PREFIX}/bin}"
export PATH="${PIPELINE_EXTRA_PATHS}:${PATH}"
export VEP_ENV="${VEP_ENV:-${VEP_ENV_PREFIX}}"
export SNPEFF_ENV="${SNPEFF_ENV:-${SNPEFF_ENV_PREFIX}}"
PIPELINE_JAVA_HOME="${PIPELINE_JAVA_HOME:-${MAIN_ENV_PREFIX}}"
export JAVA_HOME="${PIPELINE_JAVA_HOME}"
PIPELINE_LOCALE="${PIPELINE_LOCALE:-C}"
export LC_ALL="${PIPELINE_LOCALE}"
export LANG="${PIPELINE_LOCALE}"
export LC_CTYPE="${PIPELINE_LOCALE}"
MIN_DISK_GB="${MIN_DISK_GB:-100}"

TOOL_PYTHON="${TOOL_PYTHON:-python3}"
TOOL_FASTQC="${TOOL_FASTQC:-fastqc}"
TOOL_TRIMMOMATIC="${TOOL_TRIMMOMATIC:-trimmomatic}"
TOOL_FASTP="${TOOL_FASTP:-fastp}"
TOOL_MULTIQC="${TOOL_MULTIQC:-multiqc}"
TOOL_BWA="${TOOL_BWA:-bwa}"
TOOL_SAMTOOLS="${TOOL_SAMTOOLS:-samtools}"
TOOL_PICARD="${TOOL_PICARD:-picard}"
TOOL_BEDTOOLS="${TOOL_BEDTOOLS:-bedtools}"
TOOL_GATK="${TOOL_GATK:-gatk}"
TOOL_BCFTOOLS="${TOOL_BCFTOOLS:-bcftools}"
TOOL_BGZIP="${TOOL_BGZIP:-bgzip}"
TOOL_TABIX="${TOOL_TABIX:-tabix}"
TOOL_SNPEFF="${TOOL_SNPEFF:-${PROJECT_DIR}/scripts/run_snpeff_env.sh}"
TOOL_SNPSIFT="${TOOL_SNPSIFT:-${PROJECT_DIR}/scripts/run_snpsift_env.sh}"
TOOL_VEP="${TOOL_VEP:-${PROJECT_DIR}/scripts/run_vep_env.sh}"
ANNOVAR_HOME="${ANNOVAR_HOME:-/PUBLIC/gomics/guofenghua/software/WES_pipline_software/annovar-current}"
ANNOVAR_DB_DIR="${ANNOVAR_DB_DIR:-${ANNOVAR_HOME}/humandb}"
TOOL_ANNOVAR_TABLE="${TOOL_ANNOVAR_TABLE:-${ANNOVAR_HOME}/table_annovar.pl}"
TOOL_ANNOVAR_CONVERT="${TOOL_ANNOVAR_CONVERT:-${ANNOVAR_HOME}/convert2annovar.pl}"
TOOL_NETMHCPAN="${TOOL_NETMHCPAN:-netMHCpan}"
TOOL_MHCFLURRY="${TOOL_MHCFLURRY:-mhcflurry-predict}"
MHCFLURRY_DATA_DIR="${MHCFLURRY_DATA_DIR:-}" # 可选；为空时使用MHCflurry默认模型目录
[ -z "${MHCFLURRY_DATA_DIR}" ] || export MHCFLURRY_DATA_DIR
TOOL_HLA_LA="${TOOL_HLA_LA:-HLA-LA.pl}"
TOOL_CNVKIT="${TOOL_CNVKIT:-${PROJECT_DIR}/scripts/run_cnvkit_env.sh}"
TOOL_MANTA="${TOOL_MANTA:-configManta.py}"
TOOL_MSISENSOR2="${TOOL_MSISENSOR2:-msisensor-pro}"
TOOL_MOSDEPTH="${TOOL_MOSDEPTH:-mosdepth}"
TOOL_QUALIMAP="${TOOL_QUALIMAP:-qualimap}"

CLINVAR_VCF="${CLINVAR_VCF:-}"
COSMIC_VCF="${COSMIC_VCF:-}"

#---------------------------------------
# 分析参数 (测试用较小参数加速)
#---------------------------------------
TRIM_QUALITY=20
TRIM_MIN_LENGTH=30
TRIM_ADAPTER="AGATCGGAAGAGC"
USE_FASTP=true

BWA_THREADS=4
BWA_MEM_PARAMS="-M"
SAMTOOLS_THREADS=2

GATK_JAVA_MEM="8g"
GATK_THREADS=2
CALLER_MODE="haplotypecaller"

# Germline calling keeps a per-sample gVCF so the same normal sample can later
# participate in cohort joint genotyping without rerunning HaplotypeCaller.
RUN_GERMLINE=false
GERMLINE_INPUT_BAM=""
GERMLINE_EMIT_GVCF=true
GERMLINE_INTERVAL_PADDING=20
GERMLINE_MIN_DP=10
GERMLINE_MIN_GQ=20
GERMLINE_MIN_ALT_READS=3
GERMLINE_MIN_HET_ALLELE_BALANCE=0.20
GERMLINE_MAX_HET_ALLELE_BALANCE=0.80

PANEL_OF_NORMALS=""
GERMLINE_RESOURCE_VCF="${GERMLINE_RESOURCE_VCF:-}"
MUTECT2_CONTAMINATION_TABLE="${MUTECT2_CONTAMINATION_TABLE:-}"
MUTECT2_SEGMENTATION_TABLE="${MUTECT2_SEGMENTATION_TABLE:-}"
MUTECT2_ORIENTATION_MODEL="${MUTECT2_ORIENTATION_MODEL:-}"
MUTECT2_COMMON_VARIANTS_VCF="${MUTECT2_COMMON_VARIANTS_VCF:-}"
RUN_MUTECT2_ORIENTATION_MODEL=true        # 从Mutect2 F1R2计数学习方向偏倚模型
RUN_MUTECT2_CONTAMINATION=true            # 使用common biallelic SNP估计肿瘤/正常污染
MUTECT2_REQUIRE_AUXILIARY=false           # true时缺少F1R2/common SNP资源即终止
MUTECT2_MAX_READS_PER_ALIGNMENT_START=50  # GATK正式默认值；低于此值会损失低VAF证据
MUTECT2_INTERVAL_PADDING=100              # 调用BED两侧增加局部组装上下文；不改变TMB分母BED
MUTECT2_EXTRA_PARAMS="${MUTECT2_EXTRA_PARAMS:-}"
FILTER_MUTECT_EXTRA_PARAMS="${FILTER_MUTECT_EXTRA_PARAMS:-}"

RUN_BQSR=true                             # 正式分析默认启用；测试配置可关闭

HC_SNP_QUAL_SCORE="QD < 2.0 || FS > 60.0 || MQ < 40.0 || MQRankSum < -12.5 || ReadPosRankSum < -8.0"
HC_INDEL_QUAL_SCORE="QD < 2.0 || FS > 200.0 || ReadPosRankSum < -20.0"

RUN_SNPEFF=true
SNPEFF_EXTRA_PARAMS=""
RUN_VEP=true
VEP_PLUGINS=""
VEP_EXTRA_PARAMS=""

#---------------------------------------
# ANNOVAR与统一注释总表
# VEP和ANNOVAR读取同一个过滤后VCF；二者结果按规范化变异键合并。
#---------------------------------------
RUN_ANNOVAR=true
ANNOVAR_INPUT_VCF=""                     # 留空时按CALLER_MODE选择PASS VCF
ANNOVAR_BUILDVER="hg38"
ANNOVAR_PROTOCOLS="refGeneWithVer,avsnp151,dbscsnv11"
ANNOVAR_OPERATIONS="g,f,f"
ANNOVAR_OPTIONAL_PROTOCOLS=""
ANNOVAR_OPTIONAL_OPERATIONS=""
ANNOVAR_PROTOCOL_CONFIG="${ANNOVAR_PROTOCOL_CONFIG:-${ANNOVAR_DB_DIR}/annovar_protocols.env}"
ANNOVAR_STRICT_DATABASES=false           # false: 缺失协议会跳过；true: 任一缺失即停止
ANNOVAR_THREADS=2
ANNOTATION_RESOURCE_REGISTRY="${ANNOTATION_RESOURCE_REGISTRY:-${REFERENCE_DIR}/annotation_resources.tsv}"
RUN_EXTERNAL_ANNOTATION=true
RUN_DBNSFP_ANNOTATION=false           # 4.7c原始资源格式异常；不要作为ANNOVAR协议直接调用
RUN_DBSCSNV_ANNOTATION=true
RUN_EXTERNAL_DBNSFP=false             # 需要独立校正BGZF+Tabix staging资源后才开启
EXTERNAL_DBNSFP_DATABASE=""
EXTERNAL_DBNSFP_INDEX=""
EXTERNAL_DBNSFP_SCHEMA=""
EXTERNAL_DBNSFP_TABIX="${TOOL_TABIX:-tabix}"
ANNOTATION_STRICT_KEY_SET=true
ANNOTATION_MIN_DBSNFP_TRANSCRIPT_MATCH_RATE=0
ANNOTATION_REQUIRE_DBSNFP_TRANSCRIPT_SOURCE=false
ANNOTATION_MAX_MISSING_FRACTION=1

# OncoKB policy is defined before the API client is enabled. The token must be
# injected at runtime (for example via a protected environment file).
ONCOKB_REPORT_CANDIDATE_SOURCE="variant_interpretation"
ONCOKB_REQUIRE_SOMATIC_PASS=true
ONCOKB_ONCOTREE_CODE=""
ONCOKB_TUMOR_CONTEXT_MODE="auto"       # auto: 有癌种=specific，无癌种=unknown
RUN_ONCOKB=false
ONCOKB_API_BASE_URL="https://www.oncokb.org"
ONCOKB_API_TOKEN="${ONCOKB_API_TOKEN:-}" # 仅允许运行时环境变量；不要写入config
ONCOKB_API_TOKEN_FILE="${ONCOKB_API_TOKEN_FILE:-}" # 推荐权限600的服务器私有文件
ONCOKB_CACHE_DIR=""                    # 留空时使用当前结果annotation/oncokb_raw
ONCOKB_TIMEOUT=60
ONCOKB_REQUEST_DELAY=0.2
ONCOKB_FAIL_ON_ERROR=false
ONCOKB_CA_BUNDLE=""

#---------------------------------------
# 本地临床知识库
# 精确位点数据库与基因层知识库分开标记，避免将基因-药物关联误判为用药证据。
# dbNSFP 4.7c仍需单独完成完整性核验；PGS通过独立教育性面板可选接入。
#---------------------------------------
ANNOTATION_DATABASE_ROOT="${ANNOTATION_DATABASE_ROOT:-/PUBLIC/gomics/guofenghua/downloads/database}"
RUN_KNOWLEDGE_ANNOTATION=true
CIVIC_VCF="${CIVIC_VCF:-${ANNOTATION_DATABASE_ROOT}/civic/01-Jul-2026-civic_accepted.vcf}"
DGIDB_INTERACTIONS_TSV="${DGIDB_INTERACTIONS_TSV:-${ANNOTATION_DATABASE_ROOT}/dgidb/interactions.tsv}"
CLINPGX_CLINICAL_VARIANTS_ZIP="${CLINPGX_CLINICAL_VARIANTS_ZIP:-${ANNOTATION_DATABASE_ROOT}/clinpgx/clinicalVariants.zip}"
CLINPGX_VARIANT_ANNOTATIONS_ZIP="${CLINPGX_VARIANT_ANNOTATIONS_ZIP:-${ANNOTATION_DATABASE_ROOT}/clinpgx/variantAnnotations.zip}"
CLINPGX_DRUG_LABELS_ZIP="${CLINPGX_DRUG_LABELS_ZIP:-${ANNOTATION_DATABASE_ROOT}/clinpgx/drugLabels.zip}"
CLINPGX_GUIDELINE_ANNOTATIONS_ZIP="${CLINPGX_GUIDELINE_ANNOTATIONS_ZIP:-${ANNOTATION_DATABASE_ROOT}/clinpgx/guidelineAnnotations.json.zip}"
RUN_CLINPGX_INTERPRETATION=true
MIM2GENE_TSV="${MIM2GENE_TSV:-${ANNOTATION_DATABASE_ROOT}/mim2gene/mim2gene.txt}"
KNOWLEDGE_MAX_GENE_ITEMS=10
# V2阶段1已准备dbNSFP 4.7c；5.3a不与4.7c混用。
# PGS Catalog只用于生成经过审核的教育性小面板，不对全部评分文件逐样本计算。
# 开启前确认 PGS_DATABASE_ROOT 中存在面板所需的 GRCh38 harmonized 文件。
RUN_PGS_ANNOTATION=false
PGS_DATABASE_ROOT="${PGS_DATABASE_ROOT:-${ANNOTATION_DATABASE_ROOT}/PGS_database}"
PGS_METADATA_SCORES="${PGS_METADATA_SCORES:-${PGS_DATABASE_ROOT}/pgs_all_metadata_scores.csv}"
PGS_PANEL_VERSION="${PGS_PANEL_VERSION:-educational-pgs-v1.0}"

#---------------------------------------
# 胚系遗传病解释
# 结果仅作为自动化候选；正式临床分类必须由遗传学专业人员复核。
#---------------------------------------
RUN_GERMLINE_INTERPRETATION=false
GERMLINE_ACMG_SF_GENES="${PROJECT_DIR}/resources/germline/acmg_sf_v3.3_genes.tsv"
GERMLINE_ACMG_SF_BIALLELIC_GENES="${PROJECT_DIR}/resources/germline/acmg_sf_v3.3_biallelic_genes.txt"
GERMLINE_TRAITS_FILE="${PROJECT_DIR}/resources/germline/educational_traits.tsv"
GERMLINE_GENE_DISEASE_TSV=""             # 可选: gene,disease,inheritance,evidence,source
GERMLINE_CONSENT_SECONDARY_FINDINGS=false
GERMLINE_REPORT_VUS=false
GERMLINE_MAX_POPULATION_AF=0.01
GERMLINE_REPORT_MD=""
GERMLINE_PATHOGENIC_TERMS="pathogenic,likely_pathogenic,pathogenic/likely_pathogenic"

# ClinGen遗传肿瘤综合征候选。OMIM详细疾病注释需要合法获得的
# genemap2.txt或morbidmap.txt；只有mim2gene时仅输出MIM基因编号。
RUN_HEREDITARY_CANCER=true
CLINGEN_CURATION_SUMMARY="${CLINGEN_CURATION_SUMMARY:-${ANNOTATION_DATABASE_ROOT}/ClinGen/Clingen-Curation-Activity-Summary-Report-2026-08-18.csv}"
CLINGEN_EREPO="${CLINGEN_EREPO:-${ANNOTATION_DATABASE_ROOT}/ClinGen/erepo-tabbed.csv}"
OMIM_MIM2GENE="${OMIM_MIM2GENE:-${ANNOTATION_DATABASE_ROOT}/mim2gene/mim2gene.txt}"
OMIM_GENEMAP2="${OMIM_GENEMAP2:-${ANNOTATION_DATABASE_ROOT}/omim/genemap2.txt}"
OMIM_MORBIDMAP="${OMIM_MORBIDMAP:-${ANNOTATION_DATABASE_ROOT}/omim/morbidmap.txt}"

#---------------------------------------
# 遗传特征科普与小型PGS面板
# 对normal最终BAM的固定目标位点主动分型，不能将未覆盖位点当作参考型。
# PGS默认只输出原始加权分；没有祖源匹配参考分布时不转换百分位/风险等级。
#---------------------------------------
RUN_EDUCATIONAL_TRAITS=false
EDUCATIONAL_TRAIT_INPUT_BAM=""
EDUCATIONAL_DIRECT_TRAITS="${PROJECT_DIR}/resources/germline/educational_traits.tsv"
EDUCATIONAL_PGS_LOCI="${PROJECT_DIR}/resources/germline/educational_pgs_loci_v1.tsv"
EDUCATIONAL_PGS_SCORES="${PROJECT_DIR}/resources/germline/educational_pgs_scores_v1.tsv"
EDUCATIONAL_TRAIT_MIN_DP=10
EDUCATIONAL_TRAIT_MIN_GQ=20
EDUCATIONAL_PGS_MIN_CALL_RATE=0.80

#---------------------------------------
# VEP后人工体细胞硬过滤
# 群体AF依赖VEP CSQ，因此本步骤必须位于VEP注释之后。
#---------------------------------------
RUN_MANUAL_FILTER=true
MANUAL_FILTER_VEP_VCF=""                 # 留空时读取当前样本VEP VCF
MANUAL_FILTER_MIN_TLOD=6.3
MANUAL_FILTER_MIN_TUMOR_DP=20
MANUAL_FILTER_MIN_TUMOR_ALT_READS=5
MANUAL_FILTER_MIN_TUMOR_AF=0.02
MANUAL_FILTER_MIN_NORMAL_DP=20
MANUAL_FILTER_MAX_NORMAL_ALT_READS=2
MANUAL_FILTER_MAX_NORMAL_AF=0.02
MANUAL_FILTER_MAX_POPULATION_AF=0.001     # 0.10%；缺失群体AF按通过处理
MANUAL_FILTER_POPULATION_AF_FIELDS="MAX_AF,gnomADe_AF,gnomADg_AF,AF"

#---------------------------------------
# 新抗原候选肽
#---------------------------------------
RUN_HLA_TYPING="${RUN_HLA_TYPING:-auto}" # auto: 工具和graph齐全时运行；false: 关闭
SKIP_HLA_TYPING=false
HLA_TYPING_REQUIRED=false                # 生产项目可设true，缺少工具/graph时终止
HLA_TYPING_BAM=""                        # 留空时自动使用当前样本最终BAM
HLA_LA_GRAPH_DIR="${HLA_LA_GRAPH_DIR:-${PROJECT_DIR}/reference/hla/PRG_MHC_GRCh38_withIMGT}"
HLA_LA_GRAPH_NAME="PRG_MHC_GRCh38_withIMGT"
HLA_LA_INSTALL_ROOT=""                   # 留空时使用 HLA_TYPING_ENV_PREFIX/opt/hla-la
HLA_TYPING_THREADS=4
HLA_TYPING_ALLELES_FILE=""               # somatic项目通常指向normal分型结果

RUN_NEOANTIGEN=true
NEOANTIGEN_VEP_VCF=""                     # 留空时默认使用 ${DIR_ANNOTATION}/${SAMPLE_ID}.vep.vcf.gz
NEOANTIGEN_ANNOVAR_TXT=""                 # 可选: ANNOVAR multianno/exonic txt，用于合并到新抗原明细表
NEOANTIGEN_PROTEIN_FASTA="${PROJECT_DIR}/reference/protein.fa"
NEOANTIGEN_PEPTIDE_LENGTHS="8-15"         # peptide mer长度；支持 8-15 或 8,9,10,11,12,13,14,15
NEOANTIGEN_PEPTIDE_FLANK=30               # 保留兼容旧参数；当前全mer生成不依赖该值
HLA_ALLELES=""                            # 例如: HLA-A*02:01,HLA-B*07:02
RUN_HLA_BINDING=false                     # 配置HLA_ALLELES后启用；auto运行所有可用生产预测器
HLA_BINDING_TOOL="auto"                   # auto/both/netmhcpan/mhcflurry/simple
HLA_BINDING_PREDICTION_THRESHOLD_NM=500
HLA_BINDING_STRONG_THRESHOLD_NM=50
HLA_BINDING_NETMHCPAN_STRONG_RANK=0.5
HLA_BINDING_NETMHCPAN_WEAK_RANK=2.0

RUN_CNV=false                             # 测试时可关闭CNV
RUN_SV=false                              # 测试时可关闭SV
RUN_MSI=false                             # 测试时可关闭MSI
RUN_COVERAGE=true
MOSDEPTH_THREADS=2
COVERAGE_TARGETS="10,30,50,100"
RUN_BEDTOOLS_COVERAGE=false               # mosdepth已提供区域深度；需要交叉验证时开启
RUN_BEDTOOLS_MULTICOV=false               # WES BED上非常慢，默认关闭
RUN_TMB=true
TMB_VEP_VCF=""                            # 留空时使用当前样本VEP VCF
TMB_CODING_SIZE=3                         # 测试区域约3Mb
TMB_EFFECTIVE_CODING_BED=""               # 推荐: capture BED与CDS外显子求交并合并后的BED
TMB_DENOMINATOR_VALIDATED=false           # 完成panel TMB方法学验证后才可设true
TMB_MIN_QUAL=0                            # Mutect2 QUAL常为空；主要使用PASS和TLOD
TMB_MIN_TLOD=6.3
TMB_MIN_AF=0.02
TMB_MIN_TUMOR_DP=20
TMB_MIN_TUMOR_ALT_READS=5
TMB_MIN_NORMAL_DP=20
TMB_MAX_NORMAL_ALT_READS=2
TMB_MAX_NORMAL_AF=0.02
TMB_MAX_POPULATION_AF=0.001
TMB_VEP_CONSEQUENCES="missense_variant,stop_gained,stop_lost,start_lost,frameshift_variant,inframe_insertion,inframe_deletion,splice_acceptor_variant,splice_donor_variant,protein_altering_variant"
TMB_POPULATION_AF_FIELDS="MAX_AF,gnomADe_AF,gnomADg_AF,AF"

#---------------------------------------
# 患者级临床报告与网页交付包
#---------------------------------------
RUN_CLINICAL_REPORT=false                 # 配对项目生成器会为somatic配置启用
CLINICAL_REPORT_REQUIRED=false            # true时报告生成失败会使步骤13失败
REPORT_PROJECT_DIR=""                     # 分析项目根目录，不是其中的pipeline目录
REPORT_VARIANT_TABLE=""                   # 留空时使用严格TMB纳入表
REPORT_PATIENT_NAME=""
REPORT_PATIENT_NO=""
REPORT_FLANK=500                          # IGV小BAM位点上下游长度(bp)
REPORT_PYTHON=""                         # 留空时优先使用主环境python

#---------------------------------------
# 输出目录
#---------------------------------------
RESULT_DIR="${PROJECT_DIR}/results"
DIR_FASTQC="${RESULT_DIR}/fastqc"
DIR_TRIMMED="${RESULT_DIR}/trimmed"
DIR_ALIGNED="${RESULT_DIR}/aligned"
DIR_POSTQC="${RESULT_DIR}/post_align_qc"
DIR_BQSR="${RESULT_DIR}/bqsr"
DIR_VARIANTS="${RESULT_DIR}/variants"
DIR_ANNOTATION="${RESULT_DIR}/annotation"
DIR_CNV="${RESULT_DIR}/cnv"
DIR_SV="${RESULT_DIR}/sv"
DIR_MSI="${RESULT_DIR}/msi"
DIR_COVERAGE="${RESULT_DIR}/coverage"
DIR_TMB="${RESULT_DIR}/tmb"
DIR_NEOANTIGEN="${RESULT_DIR}/neoantigen"
DIR_HLA_TYPING="${RESULT_DIR}/hla_typing"
DIR_GERMLINE="${RESULT_DIR}/germline_interpretation"
DIR_EDUCATIONAL="${RESULT_DIR}/educational_traits"
DIR_SUMMARY="${RESULT_DIR}/summary"
DIR_MULTIQC="${RESULT_DIR}/multiqc"
DIR_LOGS="${PROJECT_DIR}/logs"

#---------------------------------------
# 运行控制 (测试模式: 关闭不需要的模块)
#---------------------------------------
SKIP_FASTQC=false
SKIP_TRIM=false
SKIP_ALIGN=false
SKIP_SORT=false
SKIP_MARKDUP=false
SKIP_POSTQC=false
SKIP_BQSR=false                           # 正式分析默认执行BQSR
SKIP_VARIANT_CALLING=false
SKIP_VARIANT_FILTER=false
SKIP_SNPEFF=true                          # 测试先跳过注释
SKIP_VEP=true                             # 测试先跳过注释
SKIP_ANNOVAR=true                         # 测试先跳过ANNOVAR；正式somatic项目启用
SKIP_MANUAL_FILTER=false                  # 仅Mutect2且VEP启用时执行
SKIP_NEOANTIGEN=true                      # 默认跳过；VEP完成后可单步运行 step 7d
SKIP_CNV=true                             # 测试跳过CNV
SKIP_SV=true                              # 测试跳过SV
SKIP_MSI=true                             # 测试跳过MSI
SKIP_COVERAGE=false
SKIP_TMB=false
SKIP_GERMLINE_INTERPRETATION=false
SKIP_EDUCATIONAL_TRAITS=false
SKIP_SUMMARY=false
SKIP_MULTIQC=true                         # 测试跳过MultiQC
