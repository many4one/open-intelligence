#!/usr/bin/env bash
# The only path for paid phase-B requests. Run it yourself, on your own machine, with a key that
# exists nowhere in GitHub. Neither a label nor a workflow can start it; the GitHub workflow has no
# paid job.
#
#   owner_run.sh probe <reviewed-commit-sha>                       one request, < 0.01 USD
#   owner_run.sh run   <reviewed-commit-sha> <probe-release-tag>   the full comparison
#   options: --engine docker (default: Ubuntu 24.04 + poppler 24.02, the reference extraction) | host
#
# What it enforces, in this order (it stops at the first failure, before any paid request):
#  1. the checked-out commit is exactly the SHA you reviewed and the tracked files are unchanged;
#     the code that runs is exported from that commit (git archive), not from the working tree;
#  2. the frozen method (v1.1/SHA256SUMS) and this directory (owner-run/SHA256SUMS) are unchanged;
#  3. release inputs match their SHA-256; the extracted page texts match the reference hashes;
#  4. no other paid run holds the lock release phase-b-lock; every earlier ledger is closed or
#     settled in ledger-adjustments.json; the shared 10 USD limit is carried over;
#  5. run only: the given probe release passed for this same commit;
#  6. a free dry run in the same environment shows the plan and the remaining budget, and you type
#     the confirmation phrase; only then the key is asked for (hidden input, never written);
#  7. the lock and a placeholder ledger are published before the first paid request; the results,
#     the closed ledger and checksums are published afterwards (also after an error); the run stops
#     if the key appears anywhere in the results.
set -euo pipefail

REPOSITORY=many4one/open-intelligence
E7A_TAG=e7a-pdf-extraction-41468708703
E7A_SHA=53e9ae2a25be097553194b7ca74f0248d3fee3d94129577a168dae13cd4c5c24
E8A_TAG=e8a-doc-search-dc8ccd004587
E8A_SHA=61f951909c44f3e9c26725c7b7cf4efbabf59e7f3319127680d8a4b5793c4d12
V=experiments/sanierung/phase-b/v1.1
LOCK=phase-b-lock
BASE_URL=${OI_MODEL_BASE_URL:-https://api.openai.com/v1}

fail() { echo "STOP: $*" >&2; exit 2; }
usage() { fail "usage: owner_run.sh probe <commit-sha> | run <commit-sha> <probe-release-tag> [--engine docker|host]"; }

mode=${1:-}; commit=${2:-}; shift 2 2>/dev/null || usage
probe_tag=""
if [ "$mode" = run ]; then probe_tag=${1:-}; shift 1 2>/dev/null || usage; fi
engine=docker
while [ $# -gt 0 ]; do
  case "$1" in --engine) engine=${2:-}; shift 2 ;; *) usage ;; esac
done
[ "$mode" = probe ] || [ "$mode" = run ] || usage
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || fail "give the full 40-character SHA of the commit you reviewed"
if [ "$mode" = run ]; then [[ "$probe_tag" =~ ^phase-b-probe- ]] || fail "run needs the release tag of a passed probe"; fi
[ "$engine" = docker ] || [ "$engine" = host ] || usage

# 1. exactly the reviewed commit
command -v git >/dev/null || fail "git is required"
REPO=$(git rev-parse --show-toplevel 2>/dev/null) || fail "run this inside the repository"
cd "$REPO"
head=$(git rev-parse HEAD)
[ "$head" = "$commit" ] || fail "HEAD is $head, not the reviewed $commit; check out exactly the reviewed commit"
[ -z "$(git status --porcelain --untracked-files=no)" ] || fail "tracked files differ from the commit"

for tool in gh tar python3; do command -v "$tool" >/dev/null || fail "$tool is required"; done
if [ "$engine" = docker ]; then command -v docker >/dev/null || fail "docker is required (or --engine host)"
else for tool in uv pdftotext; do command -v "$tool" >/dev/null || fail "$tool is required for --engine host"; done; fi
if command -v sha256sum >/dev/null; then SHA="sha256sum"; else SHA="shasum -a 256"; fi

# 2. frozen files
(cd "$V" && $SHA -c --quiet SHA256SUMS) || fail "the frozen method v1.1 differs from SHA256SUMS"
(cd "$V/owner-run" && $SHA -c --quiet SHA256SUMS) || fail "owner-run files differ from their SHA256SUMS"
gh auth status >/dev/null 2>&1 || fail "gh is not logged in (gh auth login)"
export GITHUB_REPOSITORY=$REPOSITORY

stamp=$(date -u +%Y%m%dT%H%M%SZ)
tag="phase-b-$mode-$stamp-${commit:0:12}"
WORK="${OI_PHASE_B_WORK:-$HOME/oi-phase-b}/$tag"
mkdir -p "$WORK"
git archive --format=tar "$commit" | (mkdir -p "$WORK/src" && tar -x -C "$WORK/src")
echo "work directory: $WORK"

# 3. inputs
mkdir -p "$WORK/e7a" "$WORK/e8a"
gh release download "$E7A_TAG" --repo "$REPOSITORY" -p pdf-originals.tar.gz -D "$WORK/e7a"
echo "$E7A_SHA  $WORK/e7a/pdf-originals.tar.gz" | $SHA -c --quiet || fail "E7a archive digest differs"
tar -xzf "$WORK/e7a/pdf-originals.tar.gz" -C "$WORK/e7a"
gh release download "$E8A_TAG" --repo "$REPOSITORY" -p e8a-evidence.tar.gz -D "$WORK/e8a"
echo "$E8A_SHA  $WORK/e8a/e8a-evidence.tar.gz" | $SHA -c --quiet || fail "E8a archive digest differs"
tar -xzf "$WORK/e8a/e8a-evidence.tar.gz" -C "$WORK/e8a"

# 4. lock and earlier ledgers
if gh release view "$LOCK" --repo "$REPOSITORY" >/dev/null 2>&1; then
  fail "release $LOCK exists: another paid run is active or ended without cleanup. Check its ledger, then delete $LOCK yourself"
fi
(cd "$WORK/src" && bash "$V/fetch_ledgers.sh" "$WORK/prior-ledgers")

# 5. the probe gate for the full run
if [ "$mode" = run ]; then
  mkdir -p "$WORK/probe"
  gh release download "$probe_tag" --repo "$REPOSITORY" -p phase-b-results.tar.gz -D "$WORK/probe" \
    || fail "probe release $probe_tag has no results"
  tar -xzf "$WORK/probe/phase-b-results.tar.gz" -C "$WORK/probe"
  python3 - "$WORK/probe/results" "$commit" <<'PY' || fail "the probe did not pass for this commit"
import json, re, sys
d, commit = sys.argv[1], sys.argv[2]
probe = json.load(open(f"{d}/probe.json"))
context = json.load(open(f"{d}/run-context.json"))
ledger = json.load(open(f"{d}/budget-ledger.json"))
model = probe.get("reported_model") or ""
ok = (probe.get("ok") is True and context.get("source_commit") == commit and ledger.get("status") == "closed"
      and re.fullmatch(r"gpt-5\.1(-\d{4}-\d{2}-\d{2})?", model) is not None)
print(f"probe ok={probe.get('ok')} model={model} commit={context.get('source_commit')} ledger={ledger.get('status')}")
sys.exit(0 if ok else 1)
PY
fi

# the CLI, in the reference environment
cli() {
  if [ "$engine" = docker ]; then
    docker build -q -t oi-phase-b-runner --build-arg "BASE=${OI_PHASE_B_BASE:-ubuntu:24.04}" \
      -f "$WORK/src/$V/owner-run/Dockerfile" "$WORK/src/$V/owner-run" >/dev/null
    docker run --rm -e OI_MODEL_API_KEY -e OI_MODEL_BASE_URL -v "$WORK:/work" -w /work/src oi-phase-b-runner \
      bash -c 'uv sync --locked --no-dev -q && uv run --locked --no-dev open-intelligence answer "$@"' -- \
      --actor owner --run-config "$V/run-config.json" --pdf-dir /work/e7a --passages-dir /work/e8a/output \
      --prior-ledgers /work/prior-ledgers --ledger-adjustments "$V/ledger-adjustments.json" \
      --expected-page-hashes "$V/owner-run/page-text-sha256.json" --source-commit "$commit" \
      "$@"
  else
    (cd "$WORK/src" && uv sync --locked --no-dev -q && uv run --locked --no-dev open-intelligence answer \
      --actor owner --run-config "$V/run-config.json" --pdf-dir "$WORK/e7a" --passages-dir "$WORK/e8a/output" \
      --prior-ledgers "$WORK/prior-ledgers" --ledger-adjustments "$V/ledger-adjustments.json" \
      --expected-page-hashes "$V/owner-run/page-text-sha256.json" --source-commit "$commit" \
      "${@//\/work/$WORK}")
  fi
}

# 6. free dry run, then confirmation, then the key
cli --mode dry-run --out /work/dry-run
python3 - "$WORK/dry-run" "$mode" <<'PY'
import json, sys
d, mode = sys.argv[1], sys.argv[2]
plan, ctx = json.load(open(f"{d}/plan.json")), json.load(open(f"{d}/run-context.json"))
ledger = json.load(open(f"{d}/budget-ledger.json"))
limit, prior = ledger["total_limit_usd"], ctx["prior_ledgers"]["spent_usd"]
worst = plan["calls"][0]["worst_case_usd"] if mode == "probe" else plan["worst_case_usd"]
print(f"model {ctx['run_config']['content']['model']['name']}; limit {limit} USD; earlier runs {prior} USD; "
      f"remaining {limit - prior:.4f} USD")
print(f"this {mode}: {1 if mode == 'probe' else plan['requests']} request(s), worst case {worst:.4f} USD"
      + ("" if mode == "probe" else f", rough realistic {plan['realistic_usd']:.4f} USD; the ledger stops before the limit"))
PY
phrase="$(echo "$mode" | tr '[:lower:]' '[:upper:]') ${commit:0:12}"
printf 'Type "%s" to send paid requests: ' "$phrase"
read -r answer
[ "$answer" = "$phrase" ] || fail "not confirmed; nothing was sent"
printf 'OpenAI API key of the phase-B project (hidden): '
read -rs OI_MODEL_API_KEY; echo
[ -n "$OI_MODEL_API_KEY" ] || fail "no key; nothing was sent"
export OI_MODEL_API_KEY OI_MODEL_BASE_URL="$BASE_URL"

# 7. lock, placeholder ledger, paid requests, publication
lock_created=no
cleanup() {
  if [ "$lock_created" = yes ]; then gh release delete "$LOCK" --repo "$REPOSITORY" --cleanup-tag -y >/dev/null 2>&1 || \
    echo "WARNING: could not delete $LOCK; delete it after checking the ledger" >&2; fi
  unset OI_MODEL_API_KEY
}
trap cleanup EXIT
gh release create "$LOCK" --repo "$REPOSITORY" --prerelease --target "$commit" --title "Phase B lock ($tag)" \
  --notes "Held by $tag. A paid phase-B run is active. If this release outlives its run, check that run's ledger before deleting it." \
  >/dev/null || fail "could not create the lock $LOCK (another run may have taken it)"
lock_created=yes
mkdir -p "$WORK/placeholder"
python3 -c 'import json,sys; json.dump({"format":"open-intelligence-cost-ledger/v1","ledger_id":sys.argv[1],"status":"open","spent_usd":None,"note":"placeholder published before the first paid request; replaced when the run closes"}, open(sys.argv[2],"w"))' \
  "$tag" "$WORK/placeholder/budget-ledger.json"
gh release create "$tag" --repo "$REPOSITORY" --prerelease --target "$commit" --title "Phase B $mode $stamp" \
  --notes "Method $V at $commit, started by the owner with owner_run.sh ($mode). Placeholder ledger until the run closes; if it stays open, enter the spend from the provider's usage page in ledger-adjustments.json before any later paid run." \
  "$WORK/placeholder/budget-ledger.json" >/dev/null || fail "could not create release $tag; nothing was sent"

set +e
cli --mode "$mode" --allow-external --ledger-id "$tag" --out /work/results 2>&1 | tee "$WORK/answer.log"
status=${PIPESTATUS[0]}
set -e

mkdir -p "$WORK/results"
cp "$WORK/answer.log" "$WORK/results/answer.log"
if grep -rqF -- "$OI_MODEL_API_KEY" "$WORK/results"; then
  # never publish a file that contains the key; the ledger alone is published if it is clean
  if [ -f "$WORK/results/budget-ledger.json" ] && ! grep -qF -- "$OI_MODEL_API_KEY" "$WORK/results/budget-ledger.json"; then
    gh release upload "$tag" --repo "$REPOSITORY" --clobber "$WORK/results/budget-ledger.json"
  fi
  unset OI_MODEL_API_KEY
  fail "the key was found in the results; only the ledger was published. Revoke the key now"
fi
unset OI_MODEL_API_KEY
(cd "$WORK/results" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 $SHA > SHA256SUMS)
tar -C "$WORK" -czf "$WORK/phase-b-results.tar.gz" results
(cd "$WORK" && $SHA phase-b-results.tar.gz > PHASE-B-SHA256SUMS)
assets=("$WORK/phase-b-results.tar.gz" "$WORK/PHASE-B-SHA256SUMS")
[ -f "$WORK/results/budget-ledger.json" ] && assets+=("$WORK/results/budget-ledger.json")
gh release upload "$tag" --repo "$REPOSITORY" --clobber "${assets[@]}"
echo "published: https://github.com/$REPOSITORY/releases/tag/$tag (exit $status)"
exit "$status"
