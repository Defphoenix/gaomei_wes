#!/usr/bin/env bash
# Publish stable symlinks to final BAMs for the internal IGV/genome browser.

set -euo pipefail

usage() {
    cat <<'EOF'
Usage: publish_project_bams.sh --project-dir DIR --pair-id PAIR \
  --tumor-id ID --normal-id ID [--publish-root DIR] \
  [--project-code CODE] [--tumor-bam BAM] [--normal-bam BAM] [--samtools CMD]

Only symlinks and a manifest are created. Source BAMs and indexes are never
deleted or moved.
EOF
}

project_dir=""; project_code=""; pair_id=""; tumor_id=""; normal_id=""
publish_root="${WES_BAM_REGISTRY_ROOT:-/PUBLIC/gomics/guofenghua/project/gaomei_wes_project_test/bam_links}"
tumor_bam=""; normal_bam=""; samtools_bin="${TOOL_SAMTOOLS:-samtools}"
while [ "$#" -gt 0 ]; do
    case "$1" in
        --project-dir) project_dir=${2:?}; shift 2 ;;
        --project-code) project_code=${2:?}; shift 2 ;;
        --pair-id) pair_id=${2:?}; shift 2 ;;
        --tumor-id) tumor_id=${2:?}; shift 2 ;;
        --normal-id) normal_id=${2:?}; shift 2 ;;
        --publish-root) publish_root=${2:?}; shift 2 ;;
        --tumor-bam) tumor_bam=${2:?}; shift 2 ;;
        --normal-bam) normal_bam=${2:?}; shift 2 ;;
        --samtools) samtools_bin=${2:?}; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done

[ -n "${project_dir}" ] && [ -n "${pair_id}" ] && \
    [ -n "${tumor_id}" ] && [ -n "${normal_id}" ] || {
    usage >&2
    exit 1
}

safe_id() {
    case "$1" in
        *[!A-Za-z0-9_.-]*|"")
            echo "Unsafe identifier: $1" >&2
            return 1
            ;;
    esac
}

choose_bam() {
    local sample_id="$1"
    local candidate
    for candidate in \
        "${project_dir}/results/${sample_id}/bqsr/${sample_id}.bqsr.bam" \
        "${project_dir}/results/${sample_id}/aligned/${sample_id}.dedup.bam"; do
        if [ -s "${candidate}" ] && "${samtools_bin}" quickcheck "${candidate}" >/dev/null 2>&1; then
            printf '%s\n' "${candidate}"
            return 0
        fi
    done
    return 1
}

find_index() {
    local bam="$1"
    if [ -s "${bam}.bai" ]; then
        printf '%s\n' "${bam}.bai"
    elif [ -s "${bam%.bam}.bai" ]; then
        printf '%s\n' "${bam%.bam}.bai"
    else
        return 1
    fi
}

safe_id "${pair_id}"
safe_id "${tumor_id}"
safe_id "${normal_id}"
[ -n "${project_code}" ] || project_code=$(basename "${project_dir}")
safe_id "${project_code}"

[ -n "${tumor_bam}" ] || tumor_bam=$(choose_bam "${tumor_id}") || {
    echo "No complete tumor BAM found for ${tumor_id}" >&2
    exit 1
}
[ -n "${normal_bam}" ] || normal_bam=$(choose_bam "${normal_id}") || {
    echo "No complete normal BAM found for ${normal_id}" >&2
    exit 1
}

"${samtools_bin}" quickcheck "${tumor_bam}" "${normal_bam}"
for bam in "${tumor_bam}" "${normal_bam}"; do
    if ! find_index "${bam}" >/dev/null 2>&1; then
        echo "BAM index missing, creating: ${bam}.bai"
        "${samtools_bin}" index "${bam}"
    fi
done

registry_dir="${publish_root}/${project_code}/${pair_id}"
mkdir -p "${registry_dir}/tumor" "${registry_dir}/normal"
tumor_index=$(find_index "${tumor_bam}")
normal_index=$(find_index "${normal_bam}")

ln -sfn "${tumor_bam}" "${registry_dir}/tumor/${tumor_id}.bam"
ln -sfn "${tumor_index}" "${registry_dir}/tumor/${tumor_id}.bam.bai"
ln -sfn "${normal_bam}" "${registry_dir}/normal/${normal_id}.bam"
ln -sfn "${normal_index}" "${registry_dir}/normal/${normal_id}.bam.bai"

manifest="${registry_dir}/bam_registry.tsv"
{
    printf 'project_code\tpair_id\trole\tsample_id\tregistry_bam\tsource_bam\tsize_bytes\n'
    printf '%s\t%s\ttumor\t%s\t%s\t%s\t%s\n' \
        "${project_code}" "${pair_id}" "${tumor_id}" \
        "${registry_dir}/tumor/${tumor_id}.bam" "${tumor_bam}" \
        "$(wc -c < "${tumor_bam}" | tr -d ' ')"
    printf '%s\t%s\tnormal\t%s\t%s\t%s\t%s\n' \
        "${project_code}" "${pair_id}" "${normal_id}" \
        "${registry_dir}/normal/${normal_id}.bam" "${normal_bam}" \
        "$(wc -c < "${normal_bam}" | tr -d ' ')"
} > "${manifest}"

echo "BAM registry ready: ${registry_dir}"
echo "Manifest: ${manifest}"
