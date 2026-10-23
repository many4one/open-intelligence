#!/usr/bin/env bash
# Run from the repository root after uv build; never fetch during installation.
set -euo pipefail
repo_root="$PWD"
mkdir -p work/installed-cwd
for distribution in dist/*.whl dist/*.tar.gz; do
  package_env="$repo_root/work/package-env"
  uv venv --clear "$package_env"
  uv pip install --offline --no-deps --python "$package_env/bin/python" "$distribution"
  (
    cd "$repo_root/work/installed-cwd"
    unset PYTHONPATH
    "$package_env/bin/open-intelligence"
    "$package_env/bin/python" -m open_intelligence
    "$package_env/bin/open-intelligence" --version
    "$package_env/bin/open-intelligence" analyze-fixture --actor installed-package-check --fixture-root "$repo_root"
    for dataset in original-conflict matching-years different-conflict; do
      for pack in founding-year assertion-inventory; do
        "$package_env/bin/open-intelligence" analyze-fixture --actor installed-package-check --fixture-root "$repo_root" --dataset "$dataset" --pack "$pack" --json > /dev/null
      done
      for composition in sequential-review branched-review; do
        "$package_env/bin/open-intelligence" analyze-fixture --actor installed-package-check --fixture-root "$repo_root" --dataset "$dataset" --composition "$composition" --json > /dev/null
      done
    done
    for scenario in A B C; do
      "$package_env/bin/python" "$repo_root/scripts/demonstrate_compositions.py" --actor installed-package-check --fixture-root "$repo_root" --scenario "$scenario" --json > /dev/null
    done
  )
done
