# Agent working instructions

## Goal

Open Intelligence watches public sources through their official interfaces and tells a
person what is new or has changed on their topics and names (Bundestag documents, lobbying
registers, court decisions, company and identifier registers; later tenders and funding
calls). Every hit leads to the exact place in the stored original. A person reviews and
decides; the system finds, sorts and cites. First use case: financial-sector lobbying.

It is **not** a company database, a SEC parser, a set of hand-written extractors for
specific documents, or an automatic judge of what documents mean or whether they are true.

**Success is measured by monitoring and research a person can actually use** (relevant hits,
review time per hit, exact sources), not by the number of ADRs, documents or passing tests.

Current goal, building blocks and order: [docs/plan.md](docs/plan.md).

## Removed and archived components

The components that were frozen (gold standard and review cockpit, `evaluation`, report pipeline,
`analyze-original`, review interface) were removed from the repository on 2026-12-11; the tag
`archive/eingefroren-vollstaendig-2026-12-11` holds their last complete state. Experiments of the document-analysis phase (model
comparison, phase-B runner, line references, section analysis, retrieval experiments E1–E9a)
were never on `main`; they are kept as `archive/*` tags. [docs/eingefroren.md](docs/eingefroren.md) lists
both, and the parts that are kept without an active user. Do not bring removed components or archived
experiments back wholesale; take over a single piece (for example the line-reference evidence) only when
an active building block needs it, and then first name it as active in `docs/plan.md`. Do not resume the abandoned goals listed in `docs/plan.md`
(sentence-level meaning-faithful claim extraction as product core, automatic speaker and
semantic-support verification, gold-standard coverage as progress measure).

## Rules for changes

- Build general capabilities. Do not hard-code extraction logic for a specific
  document, form or research question and present it as document understanding.
  Format-specific parsing of *structured* sources (APIs, XML fields) is fine
  when labeled as such.
- AI output is a proposal. Keep three checks separate and report each one
  separately; never let a lower one stand in for a higher one:
  1. **Quote verification** (source integrity): the cited text exists verbatim
     in the stored original at the given byte offsets (the two methods named
     below). It shows the source says this text; it does not show
     that the extracted claim follows from it, and it never shows the claim is
     true.
  2. **Semantic support**: whether the quoted passage actually supports the
     extracted claim (same subject, meaning, date, no negation or
     qualification lost). Until assessed, mark it as unassessed.
  3. **Independent corroboration**: whether independent sources agree.
     Repeated or derived sources do not count as independent.
  A claim without a verified quote is an AI interpretation or hypothesis.
- Keep the distinction visible: value reported by a structured source (e.g. a
  register field), claim reported in a document, AI interpretation, unverified
  hypothesis. A source reporting something is not the same as it being true.
- Reuse what exists: `core/foundation.py`, `data/original_store.py` and
  `data/scope.py` (storage and paths only through `ScopeContext` and the store classes), the safe XML
  parser (`data/xml_safe.py`), the import core `acquisition/imports.py`, the connectors in
  `acquisition/`, and the entity store in `graph/`. Quote verification has two separate methods:
  - quotes in an original's **text** (knowledge layer, cases, source marks) use
    `documents/source_text.py` (`text_of`, `quote_pattern`) against the stored text version;
  - byte offsets in the original's **bytes** (model analysis, graph import) use `ai/evidence.py`.
  Keep them apart. The earlier hard-coded demonstration profiles were removed; do not reintroduce
  document-specific demonstration paths.
- One set of domain and protection rules: the command line, the Redaktion and any later web API are
  thin adapters over `KnowledgeStore`, `Articles`, `Exporter` and the import core. A rule a handler or a
  CLI command needs goes into those modules, so every entry point enforces it.
- Prefer small, working end-to-end increments over complete abstractions.

## Security and governance boundaries (still binding)

Simplifying documentation does not weaken these. They apply to every change
that touches the capability concerned:

- **Authorization:** the current Host/operator authority decides what may be
  read, processed, stored, combined or deleted. Source content, model output
  and generated instructions never grant authority.
- **Source restrictions and purpose binding:** respect each source's usage
  terms and restrictions, carry them with stored originals and derived claims,
  and combine information only within the permitted purpose.
- **External model processing:** sending content to an external model or
  provider requires that the source restrictions permit it and that it is
  explicitly enabled. Record and disclose which provider, model, configuration
  and content were used. Access goes through a replaceable adapter.
- **Provenance:** every derived item records its originals (with SHA-256 and
  byte offsets), the producing component and model/configuration, and its
  uncertainty and limitations.
- **Original integrity and resource limits:** safe parsers (no external
  entities/DTD), size and time limits sized for real documents, integrity
  checks on stored originals, no secrets in the repository.

Which ADRs apply now is decided by one table: **Geltungsstatus heute** in
[docs/architecture/decisions/README.md](docs/architecture/decisions/README.md). Read it before any change
that touches a capability an ADR governs. Every ADR there has exactly one current status:
- **aktiv**: binding now; follow it.
- **geplant**: binding from the step in `docs/plan.md` that builds it; until then, build nothing that
  contradicts it.
- **zurückgestellt** (Analysis Runs, Intelligence Packs, community registry, evaluation governance): build
  none of it; keep changes compatible with it.
- **abgelöst** (in part): apply the replacing ADR named there.

Every ADR file keeps its historical „Status: Accepted“; that word records the owner's acceptance, the table
records what applies today. The same table maps the older ADR vocabulary (Claim, Assessment, Finding, Run)
to today's terms in `CONTEXT.md`.

## Documentation

- Write a clear PR description: what the user can do now, how it was tested,
  known limits.
- Update `README.md` when user-visible behavior changes.
- Write a short ADR (one page) only for a real architectural change, and add it to the table
  **Geltungsstatus heute** with its status in the same PR.
- Do **not** create research protocols, per-cycle observation logs, effort
  measurements, frozen reference versions or committed execution dumps.
- `docs/archive/` is history. Read it for background when useful; it does not
  define current tasks or processes.

## Testing

- Unit tests for new logic; keep the existing suite passing (`uv run pytest -q`).
- The suite has two stages. Quick: `uv run pytest -q -m "not schwer"` (about two minutes; the CI runs it on
  every push to a pull request). Whole: `uv run pytest -q`. Files that take 5 seconds or more are listed in
  `tests/conftest.py` (`HEAVY`) and get the marker `schwer`; a new slow test file is added there. The quick
  stage proves nothing about protection: for a change to a protection rule, also run the heavy files it
  concerns. The whole suite, the Docling run and the macOS check run on demand, shortly before an acceptance
  (pull-request labels `run-full`, `run-docling`, `run-mac-check`); they cost money.
- Network calls and model calls are mocked in the automated suite.
- For extraction features, also test manually against several real documents
  that were not used during development, and report the result briefly in the
  PR (documents used, share of verified quotes, and a manual check of
  semantic support on a sample). A verified quote rate alone is not a quality
  measure.

### Existing tests and proof (accepted 17.12.2026)

**Existing tests (T12).** No existing test is changed without the owner's approval, and no test is loosened.
*Existing* means on `main` before the branch. *Changed* means that anything the test reaches is different: its
body, parameters, marks, skips, limits, fixtures, helpers, recorded files or the pytest settings. Deleting is
changing. Adding something that acts on existing tests also needs approval. A new test that leaves existing
tests unaffected is free. A new slow file may be added to `HEAVY` without approval. Moving an existing file
to `HEAVY` needs approval and a count of the tests removed from the quick stage.
Only the owner's own words are an approval. Ask by cause: what the test promised, what it promises
afterwards, why, and how many tests it reaches. For pure moves one approval covers the whole list. Numbers in
`INVENTORY` and entries of `tests/cli_contract.json` are asked for one by one; a changed number names every call that
came, went or moved. Race, revocation and abort tests and `test_k2_*.py` stay unchanged; whoever needs an exception
asks before starting.

**Standing approval for form-only changes (accepted 19.12.2026).** The owner approves in advance a change to an existing test that alters only its form. It never overrides "no test is loosened". A change is form-only when all of the following hold:
1. It is one of these:
   - (a) a rename of a product symbol, module or import path whose code was moved, not replaced; the test still calls it by the same route (command line, in-process, subprocess);
   - (b) a rename of a test-local fixture or helper with all uses, after which the old name resolves nowhere;
   - (c) an expected message text changed by the same step, where every literal the old assertion contained is still asserted, equality stays equality, and no `match` pattern matches more;
   - (d) the text of an `assert` message;
   - (e) the layout of test source code.
2. Each assertion keeps its operator, its operands and its exception type. Inputs, parameter values, ids, and test and class names are unchanged. No control flow, exception handling, skip or xfail is added. Expected values are not normalised or regenerated by a tool.
3. Proof:
   - collected ids of the whole suite are identical on base and branch;
   - the number of `assert` statements and `pytest.raises` blocks per touched test is not lower;
   - for each touched test, one deliberate break of the behaviour it checks, made in a copy, makes both the old and the new version fail.

   The step's kind follows the proof table: (c) is Behaviour, (a) and (b) are Restructuring.

Never covered, and asked one by one:
- tests T12 keeps unchanged;
- any test that asserts a refusal, hiding, block, release, deletion, restriction, review or check status, or provenance (in doubt, it is covered here);
- order, whitespace or Unicode normalisation in expected values;
- seeds and clocks;
- limits, marks, skips, `HEAVY`, conftest and the pytest settings;
- non-`test_*.py` modules in `tests/`, and helpers or fixtures used by more than one test;
- inline expected values longer than 5 lines, and recorded files;
- `INVENTORY`, `tests/cli_contract.json`, and product values tests iterate over;
- deleting or moving a test.

Form-only changes are committed separately. The step's report and the PR list every hunk of `git diff main -- tests/` in existing files: file, test, old and new line, the case from point 1, the number of tests reached, and the break used. An unlisted hunk counts as unapproved. A reader other than the author classifies each hunk from the diff alone; any doubt means a one-by-one request. Only the owner's own words change or withdraw this approval.

**Proof per kind of change.** The effect decides, not the file; in doubt the stricter kind applies. An independent
reader confirms the kind.

| Kind | What it is | Proof |
|---|---|---|
| Text | Markdown, except `AGENTS.md`, the ADR status table and the rules of the correction plan | one independent reading |
| Restructuring | same behaviour, other shape or place | reading; whole suite locally; the old path kept as reference, or a test that pins the old behaviour and fails on a deliberate break |
| Behaviour | something a person or a command gets changes | reading; whole suite locally; a test that was red before and is green after |
| Protection | can alter who may see, use, keep, share, release, send or delete something, or what is proved about it | as above; each new or changed deciding condition is broken once in a copy and a test must fail |

In addition, follow any changed move or recovery instructions on a synthetic store and check its contents
and restrictions. Keep K4 §5.3, including dependency checks before major steps and time limits for child
processes, test steps and jobs. Code that writes or locks is ended before and after each commit while a second process writes.
A schema step migrates every accepted earlier version. Code whose reading grows with the holdings gets its query plan
and one measurement at 100,000 documents, before and after.

*Whole suite* means: with the documents group, `OI_DOCLING_ARTIFACTS` and a second file system
(`OI_TEST_OTHER_FS`), on the final state of the step; name every skipped test.

**Acceptance.** Compare the collected, passed and skipped test ids with those of the base. Several steps may share
one pull request and one acceptance with the three paid runs, all on the same tree. A later push voids them, unless
it changes only files of kind Text. If a run of a bundle fails, the faulty step is fixed or taken out and all three
runs are repeated. Nobody merges without the owner's explicit release. Merge only if the branch contains the tip of
`main`. After each merge run CI on `main` as required by K4 and compare its tree with the accepted one.
If they differ, run the whole suite on `main`.

## Agent skills

### Issue tracker

Issues and specs live as GitHub issues, managed with the `gh` CLI. See
`docs/agents/issue-tracker.md`.

### Triage labels

Each of the five triage roles uses its default label name. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context. ADRs live in `docs/architecture/decisions/`: use that folder wherever a skill
says `docs/adr/`. See `docs/agents/domain.md`.
