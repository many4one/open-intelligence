#!/usr/bin/env bash
# Runs once when the codespace is created: uv, the locked platform dependencies (no optional
# groups) and Streamlit 1.50.0 for the review interface only (uv.lock stays unchanged).
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pip install --user --quiet uv==0.12.19
export PATH="$HOME/.local/bin:$PATH"
# the Python version pinned in .python-version (3.12.14, as in CI); the image brings another 3.12.x.
# Installed explicitly once; automatic downloads stay off (UV_PYTHON_DOWNLOADS=never)
UV_PYTHON_DOWNLOADS=manual uv python install
uv sync --locked --no-dev
uv run --locked --no-dev --with streamlit==1.50.0 python -c "import streamlit; print('Streamlit', streamlit.__version__)"
