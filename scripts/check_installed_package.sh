#!/usr/bin/env bash
# Run from the repository root after uv build; never fetch during installation.
set -euo pipefail
repo_root="$PWD"
mkdir -p work/installed-cwd
for distribution in dist/*.whl dist/*.tar.gz; do
  package_env="$repo_root/work/package-env"
  uv venv --clear "$package_env"
  UV_PROJECT_ENVIRONMENT="$package_env" uv sync --locked --offline --no-dev --no-install-project
  uv pip install --offline --no-deps --python "$package_env/bin/python" "$distribution"
  (
    cd "$repo_root/work/installed-cwd"
    unset PYTHONPATH
    "$package_env/bin/python" -c 'from importlib.metadata import requires, version; import lxml.etree; assert version("lxml") == "6.1.1"; assert "lxml==6.1.1" in requires("open-intelligence")'
    "$package_env/bin/open-intelligence"
    "$package_env/bin/python" -m open_intelligence
    "$package_env/bin/open-intelligence" --version
    "$package_env/bin/open-intelligence" graph stats --actor installed-package-check \
      --store "$repo_root/work/installed-graph-store" > /dev/null  # loads the packaged FtM schema subset
    store="$repo_root/work/installed-store"
    rm -rf "$store"
    "$package_env/bin/open-intelligence" workspace create package-check --protection standard --actor installed-package-check --store "$store" > /dev/null
    "$package_env/bin/open-intelligence" originals import "$repo_root/fixtures/inv-001/verified-acquisition/SEC.body" \
      --workspace package-check --actor installed-package-check --store "$store" --json > "$repo_root/work/installed-import.json"
    retrieval=$("$package_env/bin/python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["retrieval_id"])' "$repo_root/work/installed-import.json")
    "$package_env/bin/open-intelligence" originals verify --workspace package-check --actor installed-package-check --store "$store"
    # the private import must not be visible from the public area
    if "$package_env/bin/open-intelligence" originals show "$retrieval" --actor installed-package-check --store "$store"; then
      exit 1
    fi
    "$package_env/bin/open-intelligence" analyze-original "$retrieval" --dry-run --json --workspace package-check \
      --actor installed-package-check --store "$store" > /dev/null
  )
done
