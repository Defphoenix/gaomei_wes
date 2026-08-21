#!/usr/bin/env bash
# Idempotent Cloud Agent bootstrap for the GAOMEI WES pipeline.
#
# The full genomics workflow (GATK/VEP/CNVkit/HLA*LA/Manta) is installed through
# prefix-based conda/mamba environments plus multi-GB GRCh38 reference data, which
# is out of scope for an interactive dev/CI environment. This script provisions
# the lightweight iterative development experience the repository is actually
# built around: the bash + Python code regression suite (scripts/run_code_tests.sh,
# the same command CI runs) and the standalone Python analysis tools.
#
# Base image already provides bash, git, curl and Python 3, so only the Python
# libraries used by a few analysis scripts are installed here.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT_DIR}"

echo "==> Python: $(python3 --version)"

# pandas/openpyxl back scripts/compare_variant_reports.py and scripts/hgvs_gtf_mapper.py.
# Installed to the user site so no elevated privileges are required; pip is idempotent.
echo "==> Installing Python analysis dependencies (pandas, openpyxl)"
python3 -m pip install --user --upgrade pandas openpyxl

echo "==> Verifying Python toolchain"
python3 - <<'PY'
import pandas, openpyxl
print(f"pandas {pandas.__version__}, openpyxl {openpyxl.__version__}")
PY

echo "==> Environment ready. Run 'bash scripts/run_code_tests.sh' to execute the regression suite."
