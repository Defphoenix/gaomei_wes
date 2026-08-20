#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'EOF'
Usage: prepare_web_delivery.sh --project-dir DIR --pair-id PAIR --tumor-id ID --normal-id ID
       [--variant-table TSV] [--patient-name NAME] [--patient-no NO] [--flank 500]
       [--python /path/to/python] [--samtools /path/to/samtools]

By default, the script uses the strict TMB accepted-variants table as the final
report table. Pass --variant-table to use an analyst-approved report table.
EOF
}

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
project_dir=""; pair_id=""; tumor_id=""; normal_id=""; variant_table=""
patient_name=""; patient_no=""; flank=500; threads=2; python_bin="${PYTHON_BIN:-python3}"
samtools_bin="${SAMTOOLS_BIN:-${TOOL_SAMTOOLS:-samtools}}"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --project-dir) project_dir=${2:?}; shift 2 ;;
        --pair-id) pair_id=${2:?}; shift 2 ;;
        --tumor-id) tumor_id=${2:?}; shift 2 ;;
        --normal-id) normal_id=${2:?}; shift 2 ;;
        --variant-table) variant_table=${2:?}; shift 2 ;;
        --patient-name) patient_name=${2-}; shift 2 ;;
        --patient-no) patient_no=${2-}; shift 2 ;;
        --flank) flank=${2:?}; shift 2 ;;
        --threads) threads=${2:?}; shift 2 ;;
        --python) python_bin=${2:?}; shift 2 ;;
        --samtools) samtools_bin=${2:?}; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done

[[ -n "$project_dir" && -n "$pair_id" && -n "$tumor_id" && -n "$normal_id" ]] || { usage >&2; exit 1; }
pair_result="$project_dir/results/$pair_id"
[[ -n "$variant_table" ]] || variant_table="$pair_result/tmb/${pair_id}_tmb_accepted_variants.tsv"
choose_bam() {
    local sample_id=$1
    local candidate
    for candidate in \
        "$project_dir/results/$sample_id/bqsr/${sample_id}.bqsr.bam" \
        "$project_dir/results/$sample_id/aligned/${sample_id}.dedup.bam"; do
        if [[ -s "$candidate" ]] && "$samtools_bin" quickcheck "$candidate" >/dev/null 2>&1; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

tumor_bam=$(choose_bam "$tumor_id") || {
    echo "[ERROR] No complete tumor BAM found for $tumor_id" >&2
    exit 1
}
normal_bam=$(choose_bam "$normal_id") || {
    echo "[ERROR] No complete normal BAM found for $normal_id" >&2
    exit 1
}
delivery_dir="$pair_result/web_delivery"
report_dir="$pair_result/report"
mkdir -p "$report_dir"
annotation_table="$pair_result/annotation/${pair_id}.variant_interpretation.tsv"
if [[ ! -s "$annotation_table" ]]; then
    annotation_table="$pair_result/annotation/${pair_id}.annotations_wide.tsv"
fi

"$python_bin" "$script_dir/build_web_delivery.py" \
    --variant-table "$variant_table" --output-dir "$delivery_dir" \
    --project-code "$(basename "$project_dir")" --pair-id "$pair_id" \
    --tumor-sample "$tumor_id" --normal-sample "$normal_id" \
    --patient-name "$patient_name" --patient-no "$patient_no" \
    --pipeline-version "${PIPELINE_VERSION:-3.0.0}" \
    --tmb-summary "$pair_result/tmb/${pair_id}_tmb_summary.json" \
    --manual-filter-summary "$pair_result/annotation/${pair_id}.vep.manual_filter_summary.json" \
    --hla-alleles "$project_dir/results/$normal_id/hla_typing/${normal_id}_hla_binding_alleles.txt" \
    --neoantigen-table "$pair_result/neoantigen/${pair_id}_hla_binding.tsv" \
    --annotation-table "$annotation_table" \
    --annotation-sources "$pair_result/annotation/${pair_id}.annotation_sources.json" \
    --germline-summary "$project_dir/results/$normal_id/germline/germline_interpretation/${normal_id}.germline_summary.json" \
    --germline-candidates "$project_dir/results/$normal_id/germline/germline_interpretation/${normal_id}.monogenic_candidates.tsv" \
    --educational-summary "$project_dir/results/$normal_id/germline/educational_traits/${normal_id}.educational_summary.json" \
    --educational-direct "$project_dir/results/$normal_id/germline/educational_traits/${normal_id}.educational_direct_traits.tsv" \
    --educational-pgs-scores "$project_dir/results/$normal_id/germline/educational_traits/${normal_id}.educational_pgs_scores.tsv"

if [[ $(wc -l < "$delivery_dir/${pair_id}.report_variants.tsv") -gt 1 ]]; then
    bash "$script_dir/extract_igv_bams.sh" \
        --tumor-bam "$tumor_bam" --normal-bam "$normal_bam" \
        --tumor-id "$tumor_id" --normal-id "$normal_id" \
        --loci-file "$delivery_dir/${pair_id}.report_variants.tsv" \
        --output-dir "$delivery_dir/igv" --flank "$flank" --threads "$threads" \
        --samtools "$samtools_bin"
else
    mkdir -p "$delivery_dir/igv"
    echo "No reportable variants; mini-BAM extraction skipped." > "$delivery_dir/igv/README_IGV.txt"
fi

clinical_pdf="$report_dir/${pair_id}.gaomei_wes_report.pdf"
if "$python_bin" -c 'import reportlab' >/dev/null 2>&1; then
    "$python_bin" "$script_dir/render_gaomei_clinical_report.py" \
        --report-json "$delivery_dir/${pair_id}.report.json" \
        --output "$clinical_pdf"
    cp "$clinical_pdf" "$delivery_dir/${pair_id}.report.pdf"
    cp "$delivery_dir/${pair_id}.report.json" "$report_dir/${pair_id}.report_payload.json"
elif "$python_bin" -c 'import weasyprint' >/dev/null 2>&1; then
    echo "[WARN] ReportLab unavailable; falling back to the legacy PDF template." >&2
    "$python_bin" "$script_dir/render_report_pdf.py" \
        --report-json "$delivery_dir/${pair_id}.report.json" \
        --output "$clinical_pdf"
    cp "$clinical_pdf" "$delivery_dir/${pair_id}.report.pdf"
else
    echo "[WARN] ReportLab/WeasyPrint unavailable; report JSON and IGV files were generated, but PDF was skipped." >&2
fi

"$python_bin" "$script_dir/build_delivery_manifest.py" \
    --delivery-dir "$delivery_dir" --pair-id "$pair_id" \
    --pipeline-version "${PIPELINE_VERSION:-1.0}"

echo "Web delivery ready: $delivery_dir"
[[ -s "$clinical_pdf" ]] && echo "Clinical PDF ready: $clinical_pdf"
