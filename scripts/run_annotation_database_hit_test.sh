#!/bin/bash
# Real-hit integration test for installed dbNSFP, ClinVar and PGS resources.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PIPELINE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUT_DIR="${1:-/PUBLIC/gomics/guofenghua/project/wes_v2_smoke_tests/annotation_db_hits_$(date +%Y%m%d_%H%M%S)}"
MAIN_ENV="${WES_ENV_ROOT:-/PUBLIC/gomics/guofenghua/envs/wes}/big_wes_pipeline_env"
PYTHON="${MAIN_ENV}/bin/python3"
BGZIP="${MAIN_ENV}/bin/bgzip"
TABIX="${MAIN_ENV}/bin/tabix"
BCFTOOLS="${MAIN_ENV}/bin/bcftools"
DBNSFP="${DBNSFP47C_SOURCE:-/PUBLIC/gomics/guofenghua/project/wes_pipeline_v2_annotation/audit/stage1b_official_dbnsfp47c/hg38_dbnsfp47c.txt}"
DBNSFP_IDX="${DBNSFP47C_INDEX:-${DBNSFP}.idx}"
CLINVAR="${CLINVAR_VCF:-/PUBLIC/gomics/guofenghua/downloads/database/clinvar/clinvar.vcf.gz}"
PGS_ROOT="${PGS_DATABASE_ROOT:-/PUBLIC/gomics/guofenghua/downloads/database/PGS_database}"
PGS_METADATA="${PGS_METADATA_SCORES:-${PGS_ROOT}/pgs_all_metadata_scores.csv}"

mkdir -p "${OUT_DIR}"
for file in "${PYTHON}" "${BGZIP}" "${TABIX}" "${BCFTOOLS}" "${DBNSFP}" "${DBNSFP_IDX}" "${CLINVAR}" "${PGS_METADATA}"; do
    [ -e "${file}" ] || { echo "Required resource missing: ${file}" >&2; exit 1; }
done

printf '12\t111803962\tG\tA\n' > "${OUT_DIR}/targets.tsv"
"${PYTHON}" "${SCRIPT_DIR}/build_targeted_dbnsfp_fixture.py" \
    --database "${DBNSFP}" --annovar-index "${DBNSFP_IDX}" \
    --targets "${OUT_DIR}/targets.tsv" --output-prefix "${OUT_DIR}/dbnsfp47c.rs671" \
    --bgzip "${BGZIP}" --tabix "${TABIX}"

cat > "${OUT_DIR}/rs671.vcf" <<'EOF'
##fileformat=VCFv4.2
##contig=<ID=chr12>
#CHROM	POS	ID	REF	ALT	QUAL	FILTER	INFO
chr12	111803962	rs671	G	A	100	PASS	.
EOF
"${PYTHON}" "${SCRIPT_DIR}/external_dbnsfp.py" annotate \
    --database "${OUT_DIR}/dbnsfp47c.rs671.tsv.gz" \
    --index "${OUT_DIR}/dbnsfp47c.rs671.tsv.gz.tbi" \
    --schema "${OUT_DIR}/dbnsfp47c.rs671.schema.json" \
    --query-vcf "${OUT_DIR}/rs671.vcf" --output "${OUT_DIR}/dbnsfp_hits.tsv" \
    --summary "${OUT_DIR}/dbnsfp_hits.json" --tabix "${TABIX}"

printf 'CHROM\tPOS\tREF\tALT\tID\tCLNSIG\tCLNDN\tCLNREVSTAT\n' > "${OUT_DIR}/clinvar_hits.tsv"
"${BCFTOOLS}" query -r 12:111803962-111803962 \
    -i 'REF="G" && ALT="A"' \
    -f '%CHROM\t%POS\t%REF\t%ALT\t%ID\t%INFO/CLNSIG\t%INFO/CLNDN\t%INFO/CLNREVSTAT\n' \
    "${CLINVAR}" >> "${OUT_DIR}/clinvar_hits.tsv"

"${PYTHON}" "${SCRIPT_DIR}/build_educational_pgs_panel.py" \
    --scores-root "${PGS_ROOT}/scores" --metadata-scores "${PGS_METADATA}" \
    --output-dir "${OUT_DIR}/pgs_panel" --panel-version completeness-test-v1

"${PYTHON}" - "${OUT_DIR}/pgs_panel/educational_pgs_loci_v1.tsv" "${OUT_DIR}/pgs.synthetic.vcf" <<'PY'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8"), delimiter="\t"))
unique = {}
for row in rows:
    key = (row["chrom"].removeprefix("chr"), int(row["pos_grch38"]))
    unique.setdefault(key, row)
with open(sys.argv[2], "w", encoding="utf-8") as out:
    out.write("##fileformat=VCFv4.2\n##FORMAT=<ID=GT,Number=1,Type=String,Description=Genotype>\n")
    out.write("##FORMAT=<ID=DP,Number=1,Type=Integer,Description=Depth>\n")
    out.write("##FORMAT=<ID=GQ,Number=1,Type=Integer,Description=GenotypeQuality>\n")
    out.write("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tPGS_TEST\n")
    def chromosome_order(chrom):
        return int(chrom) if chrom.isdigit() else {"X": 23, "Y": 24, "MT": 25, "M": 25}.get(chrom, 1000)
    for (chrom, pos), row in sorted(unique.items(), key=lambda item: (chromosome_order(item[0][0]), item[0][1])):
        effect = row["effect_allele"].upper()
        others = [x for x in row.get("other_allele", "").replace("/", ",").split(",") if x]
        other = others[0].upper() if others else ({"A":"C", "C":"A", "G":"A", "T":"A"}[effect])
        if other == effect:
            other = {"A":"C", "C":"A", "G":"A", "T":"A"}[effect]
        out.write(f"chr{chrom}\t{pos}\t{row.get('rsid') or '.'}\t{other}\t{effect}\t100\tPASS\t.\tGT:DP:GQ\t0/1:60:99\n")
PY
"${PYTHON}" "${SCRIPT_DIR}/educational_traits_from_vcf.py" score \
    --vcf "${OUT_DIR}/pgs.synthetic.vcf" \
    --direct-traits "${PIPELINE_DIR}/resources/germline/educational_traits.tsv" \
    --pgs-loci "${OUT_DIR}/pgs_panel/educational_pgs_loci_v1.tsv" \
    --pgs-scores "${OUT_DIR}/pgs_panel/educational_pgs_scores_v1.tsv" \
    --output-dir "${OUT_DIR}/pgs_results" --sample PGS_TEST \
    --min-dp 10 --min-gq 20 --min-score-call-rate 0.80

"${PYTHON}" "${SCRIPT_DIR}/verify_annotation_database_hits.py" \
    --dbnsfp "${OUT_DIR}/dbnsfp_hits.tsv" \
    --clinvar "${OUT_DIR}/clinvar_hits.tsv" \
    --pgs-scores "${OUT_DIR}/pgs_results/PGS_TEST.educational_pgs_scores.tsv" \
    --output "${OUT_DIR}/annotation_database_hit_validation.json"

echo "Annotation database real-hit test completed: ${OUT_DIR}"
