#!/usr/bin/env bash
# Download the cost ledger of every earlier phase-B release (tags phase-b-*) into DIR/<tag>/.
# A release without a ledger asset gets a "missing" ledger, which blocks the next paid run
# until its spend is entered in ledger-adjustments.json (fail closed). Needs GH_TOKEN.
set -euo pipefail
dir=${1:?usage: fetch_ledgers.sh DIR}
mkdir -p "$dir"
gh api --paginate "repos/${GITHUB_REPOSITORY}/releases?per_page=100" \
  --jq '.[] | select(.tag_name | startswith("phase-b-")) | .tag_name' > "$dir/tags.txt"
while read -r tag; do
  [ -n "$tag" ] || continue
  mkdir -p "$dir/$tag"
  if ! gh release download "$tag" --repo "$GITHUB_REPOSITORY" -p budget-ledger.json -D "$dir/$tag" 2>/dev/null; then
    printf '{"format":"open-intelligence-cost-ledger/v1","ledger_id":"%s","status":"missing","spent_usd":null}\n' \
      "$tag" > "$dir/$tag/budget-ledger.json"
  fi
done < "$dir/tags.txt"
echo "$(grep -c . "$dir/tags.txt" || true) earlier phase-b release(s) with ledgers in $dir"
