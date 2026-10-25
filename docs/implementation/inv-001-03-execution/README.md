# INV-001-F3 production execution

Application commit: `c4d4a86261d4ff29f52f108b9a3e6d0825467845`, based on main
`05433ed88178538c4bfa2089f0ceecc88033c5c6` (merged PR #32).
See the [assessment before implementation](../inv-001-03-f3-assessment.md) and
[result, human-review checklist and IDD report](../inv-001-03-sec-reported-purchase.md).

[freeze.json](freeze.json) precedes every measured child and binds the actual
source/version, acquisition record, code hashes, configuration, unchanged limits,
audit guard and commands. [measurements.json](measurements.json) contains process
timestamps/CPU/RSS/exits, output hashes, stderr and audit events. Each `.stdout`
is unmodified application stdout. [comparison.json](comparison.json) is the
post-execution comparison with frozen v0.3 F1–F3, never application input.

| Case | Exit / Claims | Result |
| --- | --- | --- |
| [Original](original.stdout) | 0 / 3 | Exact applicable F1/F2/F3 agreement |
| [Fresh process](recovery.stdout) | 0 / 3 | Same values and Evidence, linked new Run; no document fallback |
| [Default F1](first-only.stdout) | 0 / 1 | F1 preserved |
| [F1/F2](first-two.stdout) | 0 / 2 | F1/F2 preserved; retains separately scoped original |
| [F2 purpose expansion](denied-expansion.stdout) | 2 / 0 | `Storage refused: denied`; empty stdout |
| [Old pin](modified-old-pin.stdout) | 1 / 0 | `expected/actual content version mismatch` |
| [Negated rebound](negated-rebound.stdout) | 1 / 0 | `unsupported_reported_purchase` |
| [Quantity rebound](quantity-rebound.stdout) | 1 / 0 | `inconsistent_or_unsupported_purchase_context` |
| [Governance contradiction rebound](contradiction-rebound.stdout) | 1 / 0 | `inconsistent_or_unsupported_purchase_context` |
| [Ambiguous rebound](ambiguous-rebound.stdout) | 1 / 0 | `unsupported_purchase_context` |
| [External DTD](external-dtd.stdout) | 1 / 0 | `dtd_or_entity_forbidden` |
| [Malformed XML](malformed-xml.stdout) | 1 / 0 | `malformed_xml` |
| [Missing source](missing-original.stdout) | 1 / 0 | `original not found` |
| [Denied storage](denied-storage.stdout) | 2 / 0 | `Storage refused: denied`; empty stdout |

All **14/14** external checks pass. Rebound mutations have their own actual digest
and length, so interpretation rejection does not depend on old-pin mismatch.
Synthetic mutations exist only in scratch; the verified original stays unchanged.
The audit guard refuses network and document/reference reads beyond the selected
original. Recovery/denial modes permit no repository document reads. This observes
ordinary execution, not hostile-code isolation. Core decisions are independent
structural/reference/authority checks, not independent semantic verification.

Focused tests: [focused.txt](focused.txt), **234 passed in 13.66 s**.
Complete suite: [full.txt](full.txt), **898 passed in 190.97 s**. [Builds](build.txt) and
[installed wheel/sdist checks](installed.txt) passed, including actual F3 execution
from both distributions. [Initial](initial-test-failure.txt) and
[expanded](expanded-test-failures.txt) test failures remain visible; the report
explains corrected harness assumptions. See the PR's exact-head CI checks for
GitHub execution status. [Changed files](changed-files.txt) and
[artifact hashes](artifacts.json) define the final scope.

## Reproduce

Use CPython 3.12.14 and uv 0.12.19 at repository root. Provisioning may require
network; execution, comparison, tests, builds and installed checks below are offline.
In the managed environment set `UV_CACHE_DIR=/workspace/work/uv-cache` when needed;
that cache path is operational, not an analytical identity.

```bash
uv sync --locked
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python docs/implementation/inv-001-03-execution/run.py --output work/f3-repeat
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python docs/implementation/inv-001-03-execution/compare.py work/f3-repeat > work/f3-repeat/comparison.json
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q tests/test_sec_role.py tests/test_sec_second_role.py tests/test_sec_purchase.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q
uv build --offline
bash scripts/check_installed_package.sh
```

Use a new output directory for every observation. The driver refuses dirty
production/tests and writes the freeze before workers. The comparator without an
argument verifies these committed records against their frozen code/reference
hashes; changing production requires a new execution. Both scripts are finite
research observers, not a generalized evaluation or SEC framework.

The direct production command is also independently reproducible:

```bash
.venv/bin/open-intelligence analyze-sec --actor actual-local-operator \
  --source docs/investigations/INV-001-inputs/verified-acquisition/SEC.body \
  --source-id https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/primary_doc.xml \
  --sha256 8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f \
  --byte-length 14450 --role-scope first-two-and-purchase --json
```

No independent human review, corroborated transaction truth, ownership/control
conclusion or complete economic-network coverage follows from these results.
