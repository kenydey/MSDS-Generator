#!/usr/bin/env bash
# Idempotent Cloud Agent install for the MSDS Generator.
# Materializes Git LFS assets and installs Python dependencies into .venv.
set -euo pipefail

cd "$(dirname "$0")/.."

echo "==> [1/4] Materializing Git LFS assets (fonts, pictograms, sample PDFs)"
git lfs install --local
git lfs pull

echo "==> [2/4] Creating Python virtual environment (.venv)"
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip wheel setuptools

echo "==> [3/4] Installing optional NodeGraphQt (batch label pipeline UI)"
# Published under the module name "NodeGraphQt"; the PyPI name in requirements.txt
# (NodeGraphQt-PySide6) has no Python 3.12 wheels, so install from git instead.
if ! .venv/bin/python -c "import NodeGraphQt" >/dev/null 2>&1; then
  .venv/bin/pip install "git+https://github.com/C3RV1/NodeGraphQt-PySide6.git"
fi

echo "==> [4/4] Installing Python requirements + test runner"
# Two requirements pins cannot be satisfied on Python 3.12 and are optional:
#   - NodeGraphQt-PySide6 : installed from git above (module: NodeGraphQt)
#   - ctx-python (>=0.1.0): only pre-release alphas exist; EPA CTX fetch degrades gracefully
#   - tungsten-sds        : pins an old pdfminer.six that conflicts with pdfplumber (core)
# All three are imported behind try/except and are non-blocking for the core app + tests.
.venv/bin/pip install -r <(grep -viE 'nodegraphqt|ctx-python|tungsten' requirements.txt)
.venv/bin/pip install pytest

echo "==> Install complete."
.venv/bin/python -c "import PySide6, reportlab, docx, pdfplumber, pandas, chemicals, thermo; print('core imports OK')"
