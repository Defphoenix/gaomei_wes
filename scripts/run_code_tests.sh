#!/bin/bash
# Lightweight regression tests that do not require reference data or conda tools.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
TEST_ROOT="${TMPDIR:-/tmp}/gaomei_wes_code_tests.$$"

cleanup() {
    case "${TEST_ROOT}" in
        "${TMPDIR:-/tmp}"/gaomei_wes_code_tests.*) rm -rf "${TEST_ROOT}" ;;
    esac
}
trap cleanup EXIT
mkdir -p "${TEST_ROOT}"

echo "[1/15] Bash syntax"
bash -n "${PROJECT_DIR}/run_pipeline.sh" "${PROJECT_DIR}/config.sh" "${PROJECT_DIR}"/scripts/*.sh

echo "[2/15] Python syntax"
python3 - "${PROJECT_DIR}/scripts" "${PROJECT_DIR}/agent" "${PROJECT_DIR}/web" <<'PY'
import ast
import pathlib
import sys

for root in sys.argv[1:]:
    for path in pathlib.Path(root).rglob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
PY

echo "[3/15] MSI parser stale-output regression"
prefix="${TEST_ROOT}/SH05677_vs_SH05678_msi"
cp "${PROJECT_DIR}/testdata/msi/mock_msisensor_output.tsv" "${prefix}"
printf 'MSI score(%%): 5677\n' > "${prefix}_call_summary.txt"
printf 'sample\tmode\tmsi_status\tmsi_score_percent\nold\tpaired\tMSI-H\t5677\n' > "${prefix}_call.tsv"
python3 "${PROJECT_DIR}/scripts/msi_call_from_msisensor.py" \
    --prefix "${prefix}" \
    --sample SH05677_vs_SH05678 \
    --mode paired \
    --out "${prefix}_call.tsv" \
    --summary "${prefix}_call_summary.txt" \
    --low-threshold 3 \
    --high-threshold 20 >/dev/null
awk -F '\t' 'NR==2 && $3=="MSS" && $4>0.05 && $4<0.06 && $5==3 && $6==5425 {ok=1} END{exit !ok}' "${prefix}_call.tsv"

echo "[4/15] HLA parser"
python3 "${PROJECT_DIR}/scripts/parse_hlala_results.py" \
    --input "${PROJECT_DIR}/testdata/hla/mock_R1_bestguess_G.txt" \
    --output "${TEST_ROOT}/hla.tsv" \
    --alleles-output "${TEST_ROOT}/hla_alleles.txt" \
    --sample mock >/dev/null
test "$(wc -l < "${TEST_ROOT}/hla_alleles.txt" | tr -d ' ')" -ge 1

echo "[5/15] CNVkit matched-normal command regression"
export CNV_TEST_ROOT="${TEST_ROOT}/cnv_case"
bash "${PROJECT_DIR}/run_pipeline.sh" \
    --config "${PROJECT_DIR}/testdata/cnv/config_cnv_matched_test.sh" \
    step 8 >/dev/null
cnv_root="${CNV_TEST_ROOT}/cnv"
test -s "${cnv_root}/mock_tumor_vs_normal.cnr"
test -s "${cnv_root}/mock_tumor_vs_normal.call.cns"
grep -q '^基线类型: single_matched_normal$' "${cnv_root}/mock_tumor_vs_normal_cnv_summary.txt"
grep -q '^  gain: 1$' "${cnv_root}/mock_tumor_vs_normal_cnv_summary.txt"

echo "[6/15] VEP post-annotation manual filter thresholds"
manual_root="${TEST_ROOT}/manual_filter"
mkdir -p "${manual_root}"
python3 "${PROJECT_DIR}/scripts/manual_filter_vep.py" \
    --input-vcf "${PROJECT_DIR}/testdata/manual_filter/mock_vep_somatic.vcf" \
    --output-vcf "${manual_root}/filtered.vcf" \
    --audit-tsv "${manual_root}/audit.tsv" \
    --summary-json "${manual_root}/summary.json" \
    --tumor-sample tumor01 \
    --normal-sample normal01 \
    --min-tlod 6.3 \
    --min-tumor-dp 20 \
    --min-tumor-alt-reads 5 \
    --min-tumor-af 0.02 \
    --min-normal-dp 20 \
    --max-normal-alt-reads 2 \
    --max-normal-af 0.02 \
    --max-population-af 0.001 >/dev/null
test "$(grep -vc '^#' "${manual_root}/filtered.vcf")" -eq 2
grep -q $'chr1\t101\t' "${manual_root}/filtered.vcf"
grep -q $'chr1\t102\t' "${manual_root}/filtered.vcf"
python3 - "${manual_root}/summary.json" <<'PY'
import json
import sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
assert data["input_variants"] == 10
assert data["passed_variants"] == 2
assert data["failed_variants"] == 8
assert data["failure_reason_counts"] == {
    "tlod": 1,
    "tumor_dp": 1,
    "tumor_alt_reads": 1,
    "tumor_af": 1,
    "normal_dp": 1,
    "normal_alt_reads": 1,
    "normal_af": 1,
    "population_af": 1,
}
PY

echo "[7/15] Mutect2 interval padding propagation"
mutect_root="${TMPDIR:-/tmp}/gaomei_wes_mutect2_aux_test"
rm -rf "${mutect_root}"
bash "${PROJECT_DIR}/run_pipeline.sh" \
    --config "${PROJECT_DIR}/testdata/mutect2/config_mutect2_aux_test.sh" \
    step 7 >/dev/null
grep -q -- '--interval-padding 100' \
    "${mutect_root}/variants/mock_pair.mutect2.filtered.vcf.gz.command.txt"
rm -rf "${mutect_root}"

echo "[8/15] Web delivery report contract"
tmb_root="${TEST_ROOT}/tmb"
delivery_root="${TEST_ROOT}/delivery"
mkdir -p "${tmb_root}"
python3 "${PROJECT_DIR}/scripts/tmb_from_vep.py" \
    --vcf "${PROJECT_DIR}/testdata/tmb/mock_vep_somatic.vcf" \
    --accepted "${tmb_root}/accepted.tsv" --rejected "${tmb_root}/rejected.tsv" \
    --summary-json "${tmb_root}/summary.json" --summary-tsv "${tmb_root}/summary.tsv" \
    --tumor-sample tumor01 --normal-sample normal01 \
    --effective-coding-bed "${PROJECT_DIR}/testdata/tmb/mock_effective_coding.bed" \
    --denominator-validated true \
    --consequences missense_variant,stop_gained,frameshift_variant >/dev/null
python3 "${PROJECT_DIR}/scripts/build_web_delivery.py" \
    --variant-table "${tmb_root}/accepted.tsv" --output-dir "${delivery_root}" \
    --project-code demo --pair-id tumor01_vs_normal01 \
    --tumor-sample tumor01 --normal-sample normal01 \
    --tmb-summary "${tmb_root}/summary.json" >/dev/null
python3 - "${delivery_root}/tumor01_vs_normal01.report.json" <<'PY'
import json
import sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
assert data["schema_version"] == "1.1"
assert len(data["variants"]) == 2
assert all(row["pair_id"] == "tumor01_vs_normal01" for row in data["variants"])
assert all(row["tumor_sample"] == "tumor01" for row in data["variants"])
PY

echo "[9/15] Web delivery integrity manifest"
python3 "${PROJECT_DIR}/scripts/build_delivery_manifest.py" \
    --delivery-dir "${delivery_root}" --pair-id tumor01_vs_normal01 >/dev/null
python3 - "${delivery_root}/manifest.json" <<'PY'
import json
import sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
assert data["pair_id"] == "tumor01_vs_normal01"
assert data["files"]
assert all(len(row["sha256"]) == 64 for row in data["files"])
assert "pipeline_modules" in data["extension_points"]
PY

echo "[10/15] ANNOVAR/VEP merge and dual HLA binding consensus"
python3 "${PROJECT_DIR}/tests/test_annotation_and_binding.py" >/dev/null

echo "[11/15] Internal BAM registry symlink publication"
bam_project="${TEST_ROOT}/bam_project"
bam_registry="${TEST_ROOT}/bam_registry"
mkdir -p \
    "${bam_project}/results/TUMOR/bqsr" \
    "${bam_project}/results/NORMAL/bqsr"
printf 'BAM_TUMOR\n' > "${bam_project}/results/TUMOR/bqsr/TUMOR.bqsr.bam"
printf 'INDEX_TUMOR\n' > "${bam_project}/results/TUMOR/bqsr/TUMOR.bqsr.bam.bai"
printf 'BAM_NORMAL\n' > "${bam_project}/results/NORMAL/bqsr/NORMAL.bqsr.bam"
printf 'INDEX_NORMAL\n' > "${bam_project}/results/NORMAL/bqsr/NORMAL.bqsr.bam.bai"
mock_samtools="${TEST_ROOT}/mock_samtools.sh"
printf '#!/bin/sh\n[ "$1" = quickcheck ] && exit 0\nexit 1\n' > "${mock_samtools}"
chmod +x "${mock_samtools}"
bash "${PROJECT_DIR}/scripts/publish_project_bams.sh" \
    --project-dir "${bam_project}" --project-code PROJECT01 \
    --pair-id TUMOR_vs_NORMAL --tumor-id TUMOR --normal-id NORMAL \
    --publish-root "${bam_registry}" --samtools "${mock_samtools}" >/dev/null
test -L "${bam_registry}/PROJECT01/TUMOR_vs_NORMAL/tumor/TUMOR.bam"
test -L "${bam_registry}/PROJECT01/TUMOR_vs_NORMAL/normal/NORMAL.bam"
test -s "${bam_registry}/PROJECT01/TUMOR_vs_NORMAL/bam_registry.tsv"

echo "[12/15] Stage-1 annotation key/range/transcript validation"
python3 "${PROJECT_DIR}/tests/test_annotation_upgrade_v2.py"

echo "[13/15] EXTERNAL_DBNSFP schema and query fixture"
python3 "${PROJECT_DIR}/tests/test_external_dbnsfp.py"

echo "[14/15] Tiny tumor-normal truth verification"
python3 "${PROJECT_DIR}/tests/test_tiny_tn_e2e.py"

echo "[15/16] Manta tumor-normal command uses exactly one tumor and one normal BAM"
grep -q 'config_params="${config_params} --tumorBam=${input_bam} --normalBam=${NORMAL_BAM}"' \
    "${PROJECT_DIR}/scripts/10_sv.sh"
if grep -q 'local config_params="--bam=${input_bam}' "${PROJECT_DIR}/scripts/10_sv.sh"; then
    echo "Manta paired command still has an unconditional --bam argument" >&2
    exit 1
fi

echo "[16/16] Generated-project snapshot excludes runtime and audit data"
for creator in create_wes_project.sh create_tumor_normal_project.sh; do
    grep -q -- "--exclude 'audit/'" "${PROJECT_DIR}/scripts/${creator}"
    grep -q -- "--exclude 'web/'" "${PROJECT_DIR}/scripts/${creator}"
    grep -q -- "--exclude 'agent/'" "${PROJECT_DIR}/scripts/${creator}"
    grep -q -- "--exclude '.codex_backups/'" "${PROJECT_DIR}/scripts/${creator}"
done

echo "[17/18] Clinical PDF renderer contract"
if python3 -c 'import reportlab' >/dev/null 2>&1; then
    python3 "${PROJECT_DIR}/scripts/render_gaomei_clinical_report.py" \
        --report-json "${delivery_root}/tumor01_vs_normal01.report.json" \
        --output "${TEST_ROOT}/tumor01_vs_normal01.gaomei_wes_report.pdf" >/dev/null
    test -s "${TEST_ROOT}/tumor01_vs_normal01.gaomei_wes_report.pdf"
    head -c 4 "${TEST_ROOT}/tumor01_vs_normal01.gaomei_wes_report.pdf" | grep -q '%PDF'
else
    echo "[SKIP] reportlab is not installed in the current shell; main environment installs it."
fi

echo "[18/18] Generated paired projects enable automatic clinical delivery"
grep -q 'RUN_CLINICAL_REPORT=true' "${PROJECT_DIR}/scripts/create_tumor_normal_project.sh"
grep -q 'REPORT_PROJECT_DIR="${OUT_DIR}"' "${PROJECT_DIR}/scripts/create_tumor_normal_project.sh"
grep -q 'generate_clinical_report' "${PROJECT_DIR}/scripts/13_final_summary.sh"
grep -q 'prepare_web_delivery.sh' "${PROJECT_DIR}/scripts/13_final_summary.sh"
grep -Fq '[ -z "${REPORT_PATIENT_NAME:-}" ] || report_cmd+=(--patient-name "${REPORT_PATIENT_NAME}")' "${PROJECT_DIR}/scripts/13_final_summary.sh"
grep -Fq -- '--patient-name) patient_name=${2-}' "${PROJECT_DIR}/scripts/prepare_web_delivery.sh"
grep -q 'master_variant_count' "${PROJECT_DIR}/scripts/07f_annovar_merge.sh"
grep -q -- '--vep-vcf "${vep_vcf}"' "${PROJECT_DIR}/scripts/07f_annovar_merge.sh"
grep -q '"${master_vcf}" "${ANNOVAR_DB_DIR}"' "${PROJECT_DIR}/scripts/07f_annovar_merge.sh"
grep -q 'oncokb_candidate_args' "${PROJECT_DIR}/scripts/07f_annovar_merge.sh"
grep -q 'oncokb_candidate_args+=(--oncotree-code' "${PROJECT_DIR}/scripts/07f_annovar_merge.sh"
grep -q 'results/\$sample_id/aligned/\${sample_id}.dedup.bam' "${PROJECT_DIR}/scripts/prepare_web_delivery.sh"
grep -q -- '--samtools "\$samtools_bin"' "${PROJECT_DIR}/scripts/prepare_web_delivery.sh"
grep -q '"--samtools", samtools' "${PROJECT_DIR}/agent/wes_agent.py"

echo "[19/19] Strict full-annotation profile contract"
bash -n \
    "${PROJECT_DIR}/scripts/validate_full_annotation_resources.sh" \
    "${PROJECT_DIR}/scripts/apply_full_annotation_profile.sh" \
    "${PROJECT_DIR}/scripts/stage_external_dbnsfp.sh" \
    "${PROJECT_DIR}/examples/rerun_sh05677_vs_sh05678_v3.sh"
grep -q 'RUN_EXTERNAL_DBNSFP=true' "${PROJECT_DIR}/scripts/apply_full_annotation_profile.sh"
grep -q 'ONCOKB_FAIL_ON_ERROR=true' "${PROJECT_DIR}/scripts/apply_full_annotation_profile.sh"
grep -q -- '--single-config' "${PROJECT_DIR}/scripts/apply_full_annotation_profile.sh"
grep -q 'find -L "${dir}" -type f' "${PROJECT_DIR}/scripts/create_wes_project.sh"
grep -q 'variant_interpretation.tsv' "${PROJECT_DIR}/scripts/prepare_web_delivery.sh"
python3 -m py_compile "${PROJECT_DIR}/scripts/finalize_external_dbnsfp_staging.py"
python3 "${PROJECT_DIR}/tests/test_oncokb_context.py"
grep -q 'TUMOR_CONTEXT_MODE="${TUMOR_CONTEXT_MODE:-auto}"' \
    "${PROJECT_DIR}/examples/rerun_sh05677_vs_sh05678_v3.sh"
grep -q 'wes_v3_full_annotation_runs' \
    "${PROJECT_DIR}/examples/rerun_sh05677_vs_sh05678_v3.sh"

echo "All lightweight code tests passed."
