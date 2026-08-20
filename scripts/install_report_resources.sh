#!/usr/bin/env bash
# Install the PDF renderer dependency and an embeddable open-source Chinese font.

set -euo pipefail

usage() {
    cat <<'EOF'
Usage: install_report_resources.sh --env-prefix DIR [--mamba PATH] [--font-url URL]
EOF
}

env_prefix=""
mamba_bin="${MAMBA_BIN:-mamba}"
font_url="${REPORT_FONT_URL:-https://deb.debian.org/debian/pool/main/f/fonts-wqy-zenhei/fonts-wqy-zenhei_0.9.45-8_all.deb}"
font_sha256="cfed2c29164ff2f133e40ed2046610b172b8618d174840936ac4ec9b6fd668e7"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --env-prefix) env_prefix=${2:?}; shift 2 ;;
        --mamba) mamba_bin=${2:?}; shift 2 ;;
        --font-url) font_url=${2:?}; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done
[[ -n "$env_prefix" ]] || { usage >&2; exit 1; }

"$mamba_bin" install -y -p "$env_prefix" -c conda-forge reportlab

font_target="$env_prefix/share/fonts/truetype/wqy/wqy-zenhei.ttc"
license_target="$env_prefix/share/licenses/wqy-zenhei/copyright"
if [[ -s "$font_target" ]]; then
    echo "[REPORT] Chinese font already installed: $font_target"
    exit 0
fi

tmp_root=$(mktemp -d "${TMPDIR:-/tmp}/gaomei_report_font.XXXXXX")
cleanup() {
    case "$tmp_root" in
        "${TMPDIR:-/tmp}"/gaomei_report_font.*) rm -rf "$tmp_root" ;;
    esac
}
trap cleanup EXIT
archive="$tmp_root/fonts-wqy-zenhei.deb"
if command -v curl >/dev/null 2>&1; then
    curl -L --fail --retry 3 -o "$archive" "$font_url"
elif command -v wget >/dev/null 2>&1; then
    wget -O "$archive" "$font_url"
else
    echo "curl or wget is required to download the report font" >&2
    exit 1
fi

if command -v sha256sum >/dev/null 2>&1; then
    actual_sha=$(sha256sum "$archive" | awk '{print $1}')
else
    actual_sha=$(shasum -a 256 "$archive" | awk '{print $1}')
fi
[[ "$actual_sha" == "$font_sha256" ]] || {
    echo "Font package SHA256 mismatch: $actual_sha" >&2
    exit 1
}

(
    cd "$tmp_root"
    ar x "$archive"
    tar -xf data.tar.xz
)
mkdir -p "$(dirname "$font_target")" "$(dirname "$license_target")"
cp "$tmp_root/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc" "$font_target"
cp "$tmp_root/usr/share/doc/fonts-wqy-zenhei/copyright" "$license_target"
echo "[REPORT] ReportLab and Chinese font ready: $font_target"
