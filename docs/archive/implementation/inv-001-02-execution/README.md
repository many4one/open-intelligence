# INV-001-F2 production execution

Application commit: `6e6e301556fd02cb6476e1756edde767ecc1473c`, based on main
`30a445d215720e000b003dd2caa3b5e40287e0c2`. Author/observer: Codex. Execution:
24 October 2026, starting 20:48:34 Europe/Berlin. Full context, findings, exact
Evidence, IDD observations and limits: [implementation report](../inv-001-02-sec-second-role.md).

[freeze.json](freeze.json) was written before all measured children and records
the actual commit/module hashes, source identity/version, acquisition context,
parser configuration, limits, guard and commands. Each `.stdout` is the original
unmodified production CLI stdout. [measurements.json](measurements.json) records
actual commands/PIDs, times, CPU/RSS, exits, stdout hashes, stderr and audit events.
[comparison.json](comparison.json) was generated after all nine processes ended.
The evaluator reads frozen v0.3 externally; production never receives its findings.

| Case | Exit / admitted Claims | Actual result |
| --- | --- | --- |
| [Original](original.stdout) | 0 / 2 | F1 and F2 match exact v0.3 signer/entity/role/signature date/source/quotation |
| [Fresh process](recovery.stdout) | 0 / 2 | Linked new Run; identical values/quotes; no repository document reads |
| [Default F1 mode](first-only.stdout) | 0 / 1 | Original F1 remains; no extra Claim |
| [Modified original pin](modified-old-pin.stdout) | 1 / 0 | `expected/actual content version mismatch` |
| [Negated F2, correctly rebound](negated-rebound.stdout) | 1 / 0 | `unsupported_second_role_designation` |
| [External DTD](external-dtd.stdout) | 1 / 0 | `dtd_or_entity_forbidden` |
| [Malformed XML](malformed-xml.stdout) | 1 / 0 | `malformed_xml` |
| [Missing original](missing-original.stdout) | 1 / 0 | `original not found` |
| [Denied stored read](denied-storage.stdout) | 2 / 0 | Empty stdout; stderr `Storage refused: denied` |

The external comparator checks reasons/counts, not just exits. All **9/9** checks
passed. Each positive Run uses one 14,450-byte original and one extraction/adapter;
there are zero model/API/network/paid calls. The complete raw signature quotations,
source-version bindings, grants/restrictions, Core decisions, Run/Step/Attempt
references and original capture bytes are inspectable in the positive stdout.
These are internal records for the authorized local task, not a general export API.

Observed production environment: CPython 3.12.14, lxml 6.1.1.0, libxml2 2.14.6,
Expat expat_2.8.3. Original and recovery process wall/RSS were 0.476155 s / 25,444
KiB and 0.486515 s / 25,212 KiB. CPU and Runtime resource accounting are in the
raw records. Concurrent validation and startup overhead preclude a benchmark claim.

Only originals/descriptive context persist. Recovery is fresh authorized
reprocessing, not restoration of historical Claims/Runs. Separate focused tests
exercise READ/PERSIST-only retention in a fresh process, narrowed operations,
corrupt storage, and incompatible one-role purpose. Those are test results rather
than extra cases in this nine-process experiment. The reused Python audit guard
observes ordinary execution; it is not hostile native-code isolation.

## Reproduce

Use a clean checkout of this PR, CPython 3.12.14 and uv 0.12.19. Install the locked
environment first. `uv sync --locked` may require network during provisioning;
all subsequent commands below execute offline with cached build dependencies.
The driver requires a fresh output/store directory and committed production/tests.
It verifies the unchanged original before execution and denies reference reads
inside child execution. The comparison is deliberately a separate later command.

```bash
UV_CACHE_DIR="$PWD/work/uv-cache" UV_PYTHON_DOWNLOADS=never uv sync --locked
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python docs/implementation/inv-001-02-execution/run.py --output work/inv001-f2-repeat
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python docs/implementation/inv-001-02-execution/compare.py work/inv001-f2-repeat > work/inv001-f2-repeat/comparison.json
.venv/bin/python -m pytest -q tests/test_sec_role.py tests/test_sec_second_role.py
.venv/bin/python -m pytest -q
UV_CACHE_DIR="$PWD/work/uv-cache" UV_PYTHON_DOWNLOADS=never uv build --offline
UV_CACHE_DIR="$PWD/work/uv-cache" UV_PYTHON_DOWNLOADS=never bash scripts/check_installed_package.sh
```

Compare the committed outputs directly, without producing new findings:

```bash
.venv/bin/python docs/implementation/inv-001-02-execution/compare.py
```

Actual direct production command (append storage options from the freeze to
retain; use `read-stored-sec` without `--source` for a new linked reprocessing Run):

```bash
.venv/bin/open-intelligence analyze-sec \
  --source docs/investigations/INV-001-inputs/verified-acquisition/SEC.body \
  --source-id https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/primary_doc.xml \
  --sha256 8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f \
  --byte-length 14450 --actor YOUR_LOCAL_OPERATOR --role-scope first-two
```

## Validation evidence and scope

- [Focused tests](focused.txt): **154 passed in 8.83 s** (73 retained F1 + 81 F2).
- [Full suite](full.txt): **818 passed in 174.41 s**.
- [Build](build.txt) and [installed-package checks](installed.txt): passed offline;
  both wheel and sdist produce two Core-admitted roles from outside the source tree.
- [Baseline new-test run](baseline-new-tests.txt): **81 failed in 0.90 s** because
  main lacks the requested scope API/CLI; not 81 proven baseline vulnerabilities.
- [Inventory](changed-files.txt) lists every changed path relative to main.
  [Artifact hashes](artifacts.json) bind changed source, scripts and records,
  excluding the hash inventory itself.

Baseline failure reproduction uses an isolated source archive, preserving active
branches. `PYTHONPATH` intentionally selects baseline production, while tests and
installed metadata remain in the current environment:

```bash
mkdir -p work/f2-baseline
# Frozen main baseline, not the moving main ref:
git archive 30a445d215720e000b003dd2caa3b5e40287e0c2 src | tar -x -C work/f2-baseline
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/work/f2-baseline/src" .venv/bin/python -m pytest -q --tb=line -p no:cacheprovider tests/test_sec_second_role.py
```

All historical evidence, frozen reference versions and accepted ADRs are unchanged.
Check the Draft PR's checks for its exact final head; local results do not by
themselves establish GitHub CI success. No independent human review, corroborated
business truth, current role, ownership/control, F3, general SEC interpretation
or complete economic-network coverage is claimed.
