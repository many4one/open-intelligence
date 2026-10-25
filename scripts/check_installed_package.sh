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
    "$package_env/bin/open-intelligence" analyze-lei --actor installed-package-check > /dev/null
    "$package_env/bin/open-intelligence" analyze-lei --actor installed-package-check --json > /dev/null
    "$package_env/bin/open-intelligence" analyze-sec --actor installed-package-check \
      --source "$repo_root/fixtures/inv-001/verified-acquisition/SEC.body" \
      --source-id SEC-installed-package-check \
      --sha256 8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f \
      --byte-length 14450 --role-scope first-two --json > "$repo_root/work/installed-sec.json"
    "$package_env/bin/python" - "$repo_root/work/installed-sec.json" <<'PY'
import json
import sys
with open(sys.argv[1]) as stream:
    result = json.load(stream)
assert result['fulfilled'] and result['definition']['role_scope'] == 'first-two'
decisions, = [a['content'] for a in result['artifacts'] if a['identity'] == result['definition']['identity'] + '/admit']
assert len(decisions) == 2 and all(d['claim'] and not d['validation']['reasons'] for d in decisions)
print('Installed SEC first-two profile: two Core-admitted Claims')
PY
    "$package_env/bin/open-intelligence" graph stats --actor installed-package-check \
      --store "$repo_root/work/installed-graph-store" > /dev/null  # loads the packaged FtM schema subset
    storage_args=(--actor installed-package-check --store "$repo_root/work/installed-original-store" --storage-operation installed-capture)
    "$package_env/bin/open-intelligence" persist-lei "${storage_args[@]}"
    "$package_env/bin/open-intelligence" read-stored-lei "${storage_args[@]}" --json > /dev/null
    if "$package_env/bin/open-intelligence" read-stored-lei "${storage_args[@]}" --deny-storage-read; then
      exit 1
    else
      test "$?" -eq 2
    fi
    "$package_env/bin/open-intelligence" delete-stored-lei "${storage_args[@]}"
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
