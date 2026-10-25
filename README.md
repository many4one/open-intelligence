# Open Intelligence

Open Intelligence is a modular, local-first, open-source intelligence and
information-analysis platform under development. Its central objective is to
turn heterogeneous public and private information into traceable Evidence,
structured Claims, relationships, hypotheses and qualified analytical results.
It is intended for developers, researchers, investigators and organizations that
need to understand how a result was produced and what its sources can establish.

The project goes beyond a generic chatbot interface: the intended system makes
source versions, analytical methods, permissions, uncertainty and human decisions
part of the analysis. A plausible answer or a citation alone cannot establish a
reliable conclusion.

**Current status:** the repository contains a tested, deterministic Python MVP
alongside the broader architecture. MVP1-01 through MVP1-08 are merged into
`main` (MVP1-08 is merged [PR #21](https://github.com/many4one/open-intelligence/pull/21)).
**MVP1-07 adds bounded inspection of six real-world GLEIF LEI-CDF 3.1 examples.**
It validates the complete pinned XML document before proposing Claims and reuses
the existing Runtime and independent Core admission. See the
[implementation report](docs/implementation/mvp1-07-lei-cdf-ingestion.md).
MVP1-08 adds bounded local original persistence, integrity checks and tested
process-interruption recovery; full Runs and Claims remain in memory.
No AI inference, current-company verification or general ingestion is performed.

The SEC profile also supports explicit `--role-scope first-two`: two dated,
source-reported corporate roles with separate original Evidence and Core
admission. Default F1 behavior remains available. See the
[F2 implementation, real-source results and limits](docs/implementation/inv-001-02-sec-second-role.md).

Explicit `--role-scope first-two-and-purchase` adds one dated, source-reported
securities purchase with its successor qualification, exact share units and
original Evidence. It has a separate purpose; retained F2 authority cannot
silently expand into it. This does not verify transaction completion, ownership
or control. See the [F3 assessment, execution and review limits](docs/implementation/inv-001-03-sec-reported-purchase.md).

The current implementation phase follows
[Investigation-Driven Development](docs/development/investigation-driven-development.md).
[Investigation 001](docs/investigations/INV-001-tether-devasini.md) defines the
first SEC-based research target. Verified originals and frozen references support
the bounded first-signature SEC role profile; cross-source identities and the
broader investigation remain unresolved. See the INV-001-01 report below.

IDD is a proposed, experimentally applied methodology. The parallel
[methodology study](docs/research/idd-methodology-study.md) examines its benefits,
limitations and trade-offs; empirical superiority has not been established.

[Quick start](#installation-and-quick-start) ·
[Current capabilities](#capabilities-and-limitations) ·
[Architecture](#architectural-principles) ·
[Documentation](#documentation-guide) ·
[Apache License 2.0](LICENSE)

## Motivation and potential applications

Investigations often span records and documents that use different identifiers,
express conflicting assertions, omit important context or have different usage
restrictions. Open Intelligence aims to preserve those differences while helping
people examine connections and build evidence-based interpretations.

Illustrative application areas include:

| Area | Questions the envisioned platform could help investigate |
| --- | --- |
| Corporate and ownership networks | Which entities are connected through ownership, control or shared participants? |
| Beneficial ownership and complex company structures | Which assertions support a proposed ownership chain, and where are its gaps or competing interpretations? |
| Sanctions-related research | Which records may refer to the same entity, and what Evidence and uncertainty accompany that assessment? |
| Financial and economic networks | Which relationships, dependencies or unusual patterns warrant further investigation? |
| Public-interest and investigative research | How can a finding be traced across public records, documents and other permitted sources? |
| Cross-document analysis | Which assertions differ, which merely repeat one another, and which apparent contradictions depend on unresolved meaning? |
| Private or organizational research | How can permitted internal information be analyzed alongside other sources without losing confidentiality or purpose restrictions? |

These are potential applications, not implemented investigation products or
claims of legal, compliance or financial decision-making capability. The Pack
model is intended to accommodate additional analytical domains without putting
domain-specific truth rules into the Core.

## Architectural principles

The accepted architecture describes the platform's responsibilities and
constraints. The current MVP implements a deliberately narrow subset.

| Principle | Meaning |
| --- | --- |
| Local-first execution and self-hosting | Fundamental operation should support independently operated installations. Locally available, authorized workflows should not depend on a central cloud service, registry or account. |
| Separate responsibilities | Data acquisition and processing, the Core information model, Runtime control and Analysis Packs have distinct responsibilities. General Intelligence is a Pack outside the Core, with no special authority. |
| Reusable components and inputs | Components and accepted datasets can serve multiple analytical tasks under explicit compatibility, version and authorization constraints. Reuse does not make an artifact newly computed or verified. |
| Evidence and mandatory Provenance | Preserve source attribution, original-version locations, actual producers and configurations, execution history and decision context. Diagnostics cannot replace mandatory analytical Provenance. |
| Truth-neutral Core | Claims are attributed assertions. Evidence connects them to source locations with a stated role. Interpretations and qualified Findings remain analytical outputs; admission does not make an assertion universally true. |
| Explicit contracts and dependencies | Required inputs, permitted partial inputs, output requirements and downstream usability must be validated against the mandate, actual versions, restrictions and resources. Technical success alone does not establish usability. |
| Separate assessment and review | Structural/reference validation, logically independent semantic assessment and human review are distinct. Unperformed assessment is not a pass; repeating a model invocation is not independent corroboration. |
| Meaningful human control | People must be able to understand significant scope, permissions, external effects and limitations, and exercise control under applicable policy. Assessments and scoped Resolutions remain attributable without overwriting analysis or disagreement. |
| Host-controlled, purpose-bound authority | The Host and its authorized policies grant actual permissions. Packs, datasets, source text and model outputs cannot grant access. Permission to read does not imply permission to combine, disclose or retain. |
| Visible uncertainty and partial work | Execution status, mandate fulfillment, coverage, evidential support and human acceptance are separate. Missing or inaccessible information cannot silently become evidence of absence. |
| Immutable analytical history | A started Run has an immutable mandate and initial definition. Material changes require a new linked Run with an attributable reason; a Retry is another Attempt of unchanged work. Historical integrity does not override current access or deletion obligations. |
| Bounded execution | Accepted resource limits, cancellation, failures and actual consumption constrain execution. A component cannot authorize its own broader scope or resources. |
| Scoped Evaluation | Evaluation identifies the actual task, inputs, versions and configuration tested. Component success does not verify an entire workflow or a different model or Pack composition; relevant changes require applicability assessment. |
| Replaceable integrations | Model and data-provider integrations should respect capability and contract boundaries. Local and optional external processing remain subject to actual authorization; external disclosure is a separate permission boundary. |

These principles follow the [accepted ADRs](docs/architecture/decisions/README.md),
including their documented supersessions and later refinements. Auditability
means reconstructing the permitted basis of a result; it does not promise exact
replay of every future model output or indefinite retention of raw content.

## Long-term system architecture

The architecture defines logical responsibilities, not a requirement to deploy
separate services or a choice of database, model provider or orchestration
framework. The following areas describe the intended complete system.

| Area | Envisioned role and boundary |
| --- | --- |
| [Source Ingestion and Document Processing](docs/architecture/source-ingestion-and-document-processing.md) | Acquire authorized documents, records, datasets, media and composite resources; preserve originals and lineage; produce usable representations with original-location mappings, coverage and processing limitations. OCR and other transformations create derivatives. |
| [Entity Resolution and Knowledge Architecture](docs/architecture/knowledge-architecture.md) | Maintain traceable identity candidates and reversible, reviewable resolution decisions. Represent Claims, Evidence and competing Interpretations; ground relationship, event and Knowledge Graph views in their supporting assertions and source context. |
| [Retrieval and RAG](docs/architecture/retrieval-and-information-access.md) | Select authorized information through compatible retrieval strategies, carrying source context and examined-scope limitations into downstream analysis. Retrieval relevance is not evidential support or truth. |
| [Analysis Packs](docs/architecture/intelligence-pack-model.md) | Supply versioned domain specifications, rules, goals and analytical capabilities under one Pack model. General and specialized Packs may produce competing attributable Interpretations without overwriting one another. |
| [Analysis Runtime and Orchestration](docs/architecture/analysis-runtime-and-orchestration.md) | Validate plans and effective contracts, execute dependency-aware work under immutable mandates, enforce policy and resources, and retain Steps, Attempts, partial outcomes and new-Run links. |
| [Local LLM/VLM integration](docs/mvp1/architecture-clarifications.md) | Provide replaceable, authorized model capabilities for suitable extraction and analytical tasks, with actual model/version/configuration attribution and validated outputs. Model or hardware choices are not fixed by the platform architecture. |
| Controlled AI agents | Propose plans, hypotheses or further work within the Runtime and Host boundaries. Generated instructions cannot authorize new access, consequential actions or unbounded execution. |
| [Human Review and Resolution](docs/architecture/human-review-and-collaboration.md) | Support target-specific review, independent contributions, disagreement, corrections and scoped workflow determinations. Review, Resolution, output release and action authority remain separate. |
| [Evaluation](docs/architecture/evaluation-system.md) | Assess components, configurations, Packs, compositions and complete workflows at their actual tested scope, retaining reference basis, methods, gaps and change impact. |
| [Registries and Community Exchange](docs/architecture/community-registry.md) | Support local references and optional discovery/exchange of Packs, benchmarks and reports. Publication, adoption, validation, activation and execution confer no interchangeable trust or permission. |
| [Security and Privacy](docs/architecture/security-privacy-and-access.md) | Apply Host-controlled access, purpose-bound combination, disclosure restrictions and revocation across original and derived information. |
| [Operations and Diagnostics](docs/architecture/operations-and-diagnostics.md) | Support independent local/offline operation, resource visibility, privacy-preserving diagnostics and controlled recovery and updates without rewriting analytical history. |

Beyond the limited implementation below, these are architectural designs rather
than available modules or integrations. Detailed interfaces, storage, isolation,
model selection, general Pack lifecycle and other mechanisms remain open. The
[architecture overview](docs/architecture/overall-architecture.md) explains the
conceptual information flow without prescribing a universal text pipeline.

## Current implementation status

The MVP establishes a small, auditable execution path before adding broader
sources or real model behavior.

| Increment | Implemented scope | Status and report |
| --- | --- | --- |
| MVP1-01 | Python packaging, installed console/module startup, configuration, diagnostics and smoke tests. Repository CI validates these foundations and later increments. | Merged; [bootstrap report](docs/implementation/mvp1-01-bootstrap.md). |
| MVP1-02 | Bounded local capture, deterministic Claim proposals, source-byte references, independent Core admission and consumer-input eligibility. | Merged; [foundation report](docs/implementation/mvp1-02-deterministic-foundation.md). |
| MVP1-03 | Minimal deterministic Analysis Run with preflight, immutable bindings, Steps/Attempts, current authorization, qualified comparison, presentation, cancellation, Retry and resource enforcement. | Merged; [Run report](docs/implementation/mvp1-03-deterministic-run.md). |
| MVP1-04 | Two explicitly selected local Analysis Packs share one bounded Runtime and producer while retaining distinct mandates and effective consumer contracts. | Merged; [reusable-components report](docs/implementation/mvp1-04-reusable-components.md). |
| MVP1-05 | Three accepted, versioned local datasets selected independently of either Pack; byte-derived assertions, matching versus differing values, and new linked Runs for material input changes. | Merged in PR #17; [Reusable-inputs report](docs/implementation/mvp1-05-reusable-inputs.md). |
| MVP1-06 | Trusted predefined compositions, deterministic dependency scheduling, validated output consumption and controlled branch failure in the existing Runtime. | Merged in PR #18; [composition report](docs/implementation/mvp1-06-controlled-composition.md). |
| MVP1-07 | Pinned official XML/XSD, six selected real-world examples, full input validation, qualified inspection and exact byte lineage. | Merged in PR #19. [LEI-CDF report](docs/implementation/mvp1-07-lei-cdf-ingestion.md). |
| MVP1-08 | Bounded local persistent originals, current authorization, integrity verification and tested process-interruption recovery. | Merged in PR #21; [local persistence report](docs/implementation/mvp1-08-local-persistence.md). |

The reports describe their own historical increment. Their statements about
then-unimplemented work must be read alongside the later reports and current
source. MVP1-06's bounded predefined compositions are available on `main`.

### How the current demonstration works

| Boundary | Current responsibility |
| --- | --- |
| Trusted dataset definitions | A fixed reviewed mapping in `runtime/local_datasets.py` identifies dataset/version, exactly two local sources, expected SHA-256 digests and lengths, locations, representation, purpose/restrictions, assumptions and compatible producer bindings. It contains no authority grants or Pack substitution mechanism. |
| Data capture | `data/local_sources.py` captures actual local bytes, checks expected versions and processing consistency, and resolves locations against those captured originals under the applicable authority. |
| Producer | `analysis/deterministic.py` derives one assertion per source from a bounded byte grammar and proposes its Evidence. Producer output and producer-reported validation cannot admit knowledge. |
| Runtime | `runtime/definition.py` and `runtime/runner.py` bind the explicit immutable definition, selected executables/configurations, inputs, contracts, authority basis and limits; the same execution path serves all accepted combinations. |
| Core admission | `core/admission.py` independently checks structure, attribution, byte-exact quotations, reference admissibility and current admission authority. Admitted Claims retain separate source attribution and unassessed semantic support. |
| Packs and effective consumer contracts | `founding-year` performs qualified year comparison; `assertion-inventory` lists admitted assertions. Eligibility for each consumer is checked separately from admission, using exact required source versions, task-specific requirements and current permitted use. |
| Presentation and Provenance | Permitted text or JSON exposes assertions, references, actual execution and limitations. Mandatory in-memory history includes configuration, policy and Run/Step/Attempt records; current presentation permission is checked separately. |

The fixture producer supports only the exact sentence `Example Company was founded in
YYYY.` followed by one LF newline, where `YYYY` is four ASCII digits from 1000
through 2999. It performs no NLP, semantic understanding or AI inference. The CLI
fixture command accepts only the reviewed dataset versions described below; the grammar is not
an arbitrary user-data ingestion interface.

Both fixture Packs require two currently usable admitted inputs. Their exploratory
contracts explicitly permit unassessed assertions for these limited tasks. A
contrasting consumer requiring established support remains refused because no
semantic assessment or human review has run. Successful inventory execution
fulfills the inventory mandate only, not the founding-year comparison mandate.

## Capabilities and limitations

| Status | Capability or responsibility | Present boundary |
| --- | --- | --- |
| Implemented and tested | Two local Packs and three accepted datasets | All six independent selections use the same deterministic Runtime. Unknown or incompatible selections fail closed. |
| Implemented and tested | Capture, proposal validation and Core admission | Source identity/version, digest/length, actual bytes, quotation locations and source-specific Claim/Evidence attribution are checked. Unsupported input produces no invented assertion. |
| Implemented and tested | Qualified comparison and inventory | Different values can produce a conditional potential contradiction; matching values retain two Claims without establishing truth or independent support. Inventory makes no conflict, consistency, support or truth assessment. |
| Implemented and tested | Execution control and local inspection | Immutable definitions, bounded Attempts/Retry, timeout, cancellation, resource accounting, supplied current-policy checks and permitted text/JSON Provenance. |
| Implemented and tested | Bounded LEI-CDF 3.1 inspection | Whole-document pinned XSD validation, six selected real-world examples, preserved field semantics/locations, independent Core admission and qualified inspection. The corpus has no meaningful same-entity cross-snapshot comparison. |
| Partially implemented | Authorization and information lifecycle | Trusted local harness grants and supplied restriction/revocation snapshots are enforced. The bounded local storage profile has seven-day read expiry and explicit authorized cleanup; production authentication, remote revocation detection, multi-user isolation and background lifecycle services remain absent. |
| Partially implemented | History and reuse | The bounded local store retains originals and descriptive capture context across processes; Run history remains in memory. Programmatic material changes create new linked definitions. There is no persistent complete Run store, cross-process Run execution enforcement or general artifact-reuse engine. |
| Architecturally specified; deferred | Semantic assessment, human review, Resolution and general Evaluation | The MVP records missing assessment and refuses stronger support requirements. It implements no general assessment/review workflow, benchmark framework, quality score or model-quality verification. |
| Architecturally specified; deferred | General ingestion and document processing | No arbitrary file loader, remote connector, PDF parser, OCR or multimodal processing is implemented. |
| Architecturally specified; deferred | Real-world Entity Resolution, Knowledge Graphs, retrieval and RAG | No identity-matching engine, graph database, Knowledge Graph implementation, embedding/vector index or retrieval service is present. |
| Architecturally specified; deferred | Model execution, agents and secure extensibility | No LLM/VLM/Ollama integration, general agent orchestration, arbitrary Pack loading, registry lifecycle or hostile-code sandbox is implemented. |
| Planned or deferred implementation | Multi-user self-hosting and user interfaces | The present application is a local CLI and Python package, with no web UI or production multi-user service. |

The synthetic limits are fixture-profile constraints, not permanent platform
limits: at most 60 seconds per Run, two sources of at most 16 KiB each, two
extraction requests and one comparison request, one Retry per request and six
adapter invocations total. Component output is capped at 16 KiB and the retained
journal at 1 MiB; external calls are zero. Linux main-thread execution with
cooperative exclusive ownership of the POSIX deadline timer is the supported
Runtime context. These are bounded harness controls, not an operating-system
memory limit or a hostile-code security boundary.

The historical [MVP1-08 report](docs/implementation/mvp1-08-local-persistence.md)
records 628 passing tests at its validated implementation head. That evidence
covers the documented bounded behavior and controls, not SEC extraction,
real-model performance, general analytical quality or production security.
Technical tests and investigative usefulness are evaluated separately.

## Installation and quick start

### Development environment

The verified development environment is **Linux, CPython 3.12.14 and uv 0.12.19**.
Package metadata requires Python `>=3.12,<3.13`; other Python 3.12 patch versions
are permitted but unverified. Other operating systems are untested, and the
analysis deadline requires the Linux/main-thread context described above.

Install the supported Python and uv versions, then run from a checkout:

```sh
git clone https://github.com/many4one/open-intelligence.git
cd open-intelligence
git switch main
python3.12 --version
uv --version
uv sync --locked
```

The merged MVP1-06 composition options are available on `main`.
`uv sync --locked` installs the project and pinned development dependencies into
`.venv` without updating the lock. Initial provisioning can require network
access; installed demonstrations and tests require no service, model, account,
database or GPU. MVP1-07 pins `lxml==6.1.1` for local XSD validation;
the synthetic profiles and CLI defaults remain unchanged.
See [DEVELOPMENT.md](DEVELOPMENT.md) for tool setup, cache settings, configuration,
installation details and distribution builds.

### Check startup and version

```sh
uv run --locked open-intelligence
uv run --locked python -m open_intelligence
uv run --locked open-intelligence --version
```

Startup prints `Open Intelligence bootstrap ready.` and emits a local JSON
diagnostic on stderr. Without an analytical command it performs no analysis.
The package version is `0.1.0`.

### Run the default demonstration

```sh
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity"
```

Replace the actor value with the actual local operator identity. It is recorded
under the explicit local CLI test-harness grant; entering an actor string is not
caller authentication.

The defaults remain `--dataset original-conflict` and `--pack founding-year`.
The result preserves the two attributed 1998 and 2001 assertions and reports a
potential contradiction conditional on the assumed same subject and same event
meaning. Neither year is selected as factually correct. Founding versus
incorporation is a possible explanation to investigate, not an observed fact.

### Select a Pack and dataset independently

| Pack | Current analytical task |
| --- | --- |
| `founding-year` | Compare the two admitted year values, preserving assumptions and support limits. Report a qualified potential contradiction for different values or a qualified matching-assertions result for equal values. |
| `assertion-inventory` | Report the actual admitted assertions and source attribution without conflict, consistency, support or truth assessment. |

| Accepted dataset, version 1 | Synthetic assertions | Expected `founding-year` behavior |
| --- | --- | --- |
| `original-conflict` | 1998 and 2001 | Qualified potential contradiction; compatibility default. |
| `matching-years` | 2010 and 2010 | Two attributed Claims; no potential founding-year contradiction solely because two assertions exist. |
| `different-conflict` | 1984 and 1987 | Qualified potential contradiction using these actual values. |

All three datasets can execute with either Pack: **six supported combinations**.
The records refer to a synthetic "Example Company", not real company information.
Matching content does not establish source independence, historical accuracy,
factual truth or established evidential support.

Compare differing and matching values with the same Pack:

```sh
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity" --dataset different-conflict --pack founding-year
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity" --dataset matching-years --pack founding-year
```

Switch to the inventory task and inspect permitted JSON Provenance:

```sh
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity" --dataset matching-years --pack assertion-inventory --json
```

Text and JSON distinguish technical execution, mandate fulfillment, processing
coverage, semantic support and human review/acceptance. JSON includes mandatory
history and source context under current local inspection permissions; it is not
an unrestricted export or publication grant.

Fixtures are repository files rather than bundled runtime package data. Run
these examples from the checkout root. When invoking the installed command from
another directory, supply `--fixture-root /absolute/path/to/open-intelligence`.
That option locates the accepted bindings; it does not discover arbitrary files.
Each CLI invocation starts an independent Run. Programmatic linked-Run APIs and
their current-authorization requirements are documented in the
[MVP1-05 report](docs/implementation/mvp1-05-reusable-inputs.md).

### Offline execution, tests and builds

Once the locked environment is provisioned, the installed entry point runs
without uv resolution or download checks:

```sh
.venv/bin/open-intelligence analyze-fixture --actor "your-local-operator-identity"
```

Run the complete locked offline test suite and build distributions:

```sh
uv run --locked --offline pytest -q
uv build
```

The [CI workflow](.github/workflows/ci.yml) checks locked installation, startup,
version output, the original demonstrations, the complete offline suite, all six
dataset/Pack and composition combinations, A/B/C demonstrations, distribution builds and installed-package checks. Actions and tool versions
are pinned. CI publishes no package or deployment. A passing check applies to
its actual tested commit and scope.

### Predefined composed analyses (MVP1-06)

Choose a reviewed analysis and one of the same three datasets:

```sh
uv run --locked --offline open-intelligence analyze-fixture --actor YOUR_LOCAL_OPERATOR --composition sequential-review --dataset original-conflict
uv run --locked --offline open-intelligence analyze-fixture --actor YOUR_LOCAL_OPERATOR --composition branched-review --dataset matching-years --json
```

`sequential-review` adds an attributed summary that consumes the comparison's
validated output. `branched-review` processes independent source branches and
compares both admitted assertions through an explicit fan-in contract. Both use
the founding-year Pack; omit `--pack` or use `--pack founding-year`. Selecting
`--pack assertion-inventory` with a composition gives an actionable error.
Omitting `--composition` preserves both existing Pack selections and defaults.

Execution is serial, deterministic and bounded by one shared Run budget. Failed
branches retain permitted history; independent work may continue, while missing
required inputs block downstream analysis. Text summarizes results and gaps;
`--json` exposes permitted dependencies, Attempts and provenance. Technical
success implies no stronger support, improved quality or human acceptance.
See the [MVP1-06 implementation report](docs/implementation/mvp1-06-controlled-composition.md).

### Official LEI-CDF examples (MVP1-07)

```sh
git switch main
uv sync --locked
uv run --locked --offline open-intelligence analyze-lei --actor YOUR_LOCAL_OPERATOR
uv run --locked --offline open-intelligence analyze-lei --actor YOUR_LOCAL_OPERATOR --json
```

The package contains the small original GLEIF archive, its unchanged Level 1 XML
member and pinned schema/import. Acquisition is user-mediated; the LEI-CDF XSD
was supplied as pasted XML. Its hash identifies the retained capture and does
not establish independently verified publisher-response byte identity or
authenticity. All 11 example records receive complete XSD
validation before six explicitly selected real-world examples are extracted.
Three fictional examples and two examples outside the selection remain identified.
The data content date is **17 November 2021**; downloading it in 2026 does not make
it a current snapshot. No raw PDF or RR/Reporting Exceptions ingestion is added.

Text shows selected entity information, distinct entity/registration statuses,
dates, original record references, failures and limits. Permitted JSON retains
field byte ranges, qualifiers, source and schema provenance, actual configuration
and Attempts. Admission is structural, with semantic support unassessed.
Different LEIs are never merged. Genuine cross-snapshot comparison for the same
LEI is **not empirically demonstrated**: the corpus has one snapshot and one
record per LEI. Synthetic comparison-helper tests do not supply that evidence
or establish independent corroboration.

This fixed profile adds no arbitrary-file import. Its separate XML ceilings are
64 KiB input, 20 records, depth 32, 10,000 elements, 64 KiB decoded text/attributes,
256 KiB conservative original-location mapping cost and 64 KiB of batch proposals.
Each proposal and analytical output stays below 16 KiB. One existing Run budget
covers validation, extraction and inspection:
three adapter invocations normally, at most six including Retries, one extraction
request, one consumer request and at most 1 MiB retained history. The entire LEI
Run has a 10-second maximum within the existing 60-second ceiling. Ordinary
execution and tests are offline. Synthetic source limits remain 16 KiB each.

### Local persistent originals (MVP1-08)

The separately authorized local profile retains exact captured originals and
descriptive capture/provenance context in one bounded SQLite store. It requires
fresh trusted local harness authority on every use. This is a single-user,
single-writer profile; actor names are not production authentication.

```sh
uv run --locked --offline open-intelligence persist-lei --actor YOUR_LOCAL_OPERATOR --store work/originals --storage-operation gleif-example-1
# The writing process has terminated. Each following command starts a new process.
uv run --locked --offline open-intelligence read-stored-lei --actor YOUR_LOCAL_OPERATOR --store work/originals --storage-operation gleif-example-1 --json
uv run --locked --offline open-intelligence read-stored-lei --actor YOUR_LOCAL_OPERATOR --store work/originals --storage-operation gleif-example-1 --deny-storage-read
# The denied read exits 2 and discloses no original or metadata.
uv run --locked --offline open-intelligence delete-stored-lei --actor YOUR_LOCAL_OPERATOR --store work/originals --storage-operation gleif-example-1
```

Reading verifies the stored version, length and SHA-256 before using the existing
LEI validation, extraction, Core admission and consumer gates in a new linked
Run. Full historical Runs and Claims are **not** persisted. The pinned package
schemas and original container are still required for this fixed application
profile; a stored XML member alone is not the original ZIP.

Readable retention is seven days; explicitly delete each operation by its expiry
or earlier when required. Incomplete operations also consume quota until explicit
cleanup. There is no background cleanup, secure-erasure or backup guarantee.
See the [storage report](docs/implementation/mvp1-08-local-persistence.md) for
failure recovery, numeric bounds, tested guarantees and limitations.

## Development direction

[Investigation-Driven Development](docs/development/investigation-driven-development.md)
is the primary implementation and validation strategy for this phase. The earlier
architecture-first phase established conceptual foundations; accepted decisions
continue to govern every increment. Select the smallest useful change from a
concrete investigation, reuse existing capabilities and compare real outputs
with independently checked original-source reference findings.

The current target is [Investigation 001 — Economic Network of Giancarlo Devasini](docs/investigations/INV-001-tether-devasini.md).
Frozen [reference v0.3](docs/investigations/INV-001-reference-v0.3.md) records native
SEC source assertions; [v0.4](docs/investigations/INV-001-reference-v0.4.md) adds
GLEIF reporting exceptions without confirming cross-source identities.
The narrow [INV-001-01 implementation](docs/implementation/inv-001-01-sec-reported-role.md)
adds `analyze-sec` and `read-stored-sec`: one first-corporate-signature reported
role, exact original Evidence, shared Runtime and independent Core admission.
Names, role, date and byte range come from the source. No ownership, current role,
independent business truth or full investigation is claimed by that first increment.
The later [F2](docs/implementation/inv-001-02-sec-second-role.md) and
[F3](docs/implementation/inv-001-03-sec-reported-purchase.md) increments add explicit
bounded scopes, preserving the distinction between filing assertions and truth.
The [PR #30 remediation](docs/implementation/inv-001-01-remediation.md) addresses
the adversarial review's restriction, context, Evidence and provenance failures.
It preserves stored restrictions and qualifies the date as a signature date;
unsupported occupation/signature context is refused within a bounded grammar.

The [architecture roadmap](docs/architecture/architecture-roadmap.md) preserves
conceptual review and unresolved questions. Complete platform implementation is
not required before a bounded investigation; architecture coverage does not
establish production readiness. Broader capabilities remain possible when an
observed investigative need or justified enabling requirement warrants them:

- Further reusable analytical components within reviewed dependency/output contracts.
- Broader accepted input formats and ingestion contracts, document processing,
  OCR and preserved original-location mappings.
- Local model integration, real-world Entity Resolution, Knowledge Graph
  integration, retrieval and RAG.
- Scoped Evaluation, semantic assessment, human review and collaboration.
- Governance, secure extension mechanisms and self-hosted multi-user capabilities.

These are development directions subject to architectural decisions, bounded
implementation scope, permissions and validation. They are not a release
schedule, a promise of a specific technology or a commitment to a cloud service.
MVP1-06 implements the bounded compositions described above; broader orchestration remains deferred.

For technical contributions or research collaboration, useful starting points
are reproducible bounded cases, contract and failure-path reviews, and proposals
that distinguish observed behavior from assumptions and future capability.
The developer guide and decision records provide the current context; tests and
reports should make their actual coverage and remaining gaps clear.

## Documentation guide

### Architecture and accepted decisions

- [Architecture index and reading guide](docs/architecture/README.md) — entry
  point for architecture v0.1–v0.10 and its responsibility boundaries.
- [Vision](docs/architecture/vision.md),
  [overall architecture](docs/architecture/overall-architecture.md) and
  [core concepts](docs/architecture/core-concepts.md) — goals, logical components
  and information semantics.
- [ADR index](docs/architecture/decisions/README.md) — accepted decisions and
  the current applicability of historical records, including supersessions.
- [Architecture roadmap](docs/architecture/architecture-roadmap.md) — conceptual
  coverage, open questions and further review.
- The [long-term architecture table](#long-term-system-architecture) links to
  the individual subsystem documents.

The [accepted storage, multimodal and deployment architecture extension](docs/architecture/storage-architecture-review.md#formal-acceptance-and-consistency-verification)
records ADR-058–061 as **Accepted** under explicit owner approval, merged in
[PR #22](https://github.com/many4one/open-intelligence/pull/22).
[MVP1-08 PR #21](https://github.com/many4one/open-intelligence/pull/21) has also
merged and remains bounded to local originals. Acceptance establishes no
production durability, cloud readiness, secure deletion or multi-user isolation.
Historical implementation reports retain their original draft/proposal context.

### MVP1 scope, contracts and evidence

- [MVP1 overview](docs/mvp1/README.md) and
  [decision records](docs/mvp1/decision-records.md) — accepted MVP1-specific
  decisions and their bounded scope.
- [First-analysis mandate](docs/mvp1/first-analysis-mandate.md) and
  [producer/consumer contracts](docs/mvp1/first-analysis-contracts.md) — the
  original task, authority, inputs, support requirements and output obligations.
- [Architecture clarifications](docs/mvp1/architecture-clarifications.md) —
  admission, layered assessment and downstream usability distinctions.
- [Implementation readiness and acceptance criteria](docs/mvp1/implementation-readiness.md)
  — the original acceptance basis, distinct from executed test evidence.
- [MVP1-01 through MVP1-08 implementation reports](#current-implementation-status)
  — links in the increment table identify actual implementation scope, tests,
  architectural consistency and remaining limitations for each increment.

### Working with the repository

- [Investigation-Driven Development](docs/development/investigation-driven-development.md)
  — principles, recurring workflow and separate technical/investigative validation.
- [IDD methodology study](docs/research/idd-methodology-study.md) — research
  questions, historical/prospective protocol, cycle observations and limitations.
- [Investigation 001](docs/investigations/INV-001-tether-devasini.md) — research
  scope, candidate sources, evidence categories, first milestone and readiness.
- [Codex working instructions](AGENTS.md) — repository-level contribution guidance.
- [DEVELOPMENT.md](DEVELOPMENT.md) — installation, commands, configuration,
  package boundaries, test execution, CI and build guidance.
- [Runtime tests](tests/test_runtime.py),
  [dataset tests](tests/test_local_datasets.py) and the
  [CI workflow](.github/workflows/ci.yml) — executable validation for the
  supported deterministic environment.
- [License](LICENSE) — the full Apache License 2.0 terms.

## License

Open Intelligence is licensed under the **[Apache License 2.0](LICENSE)**.
It permits use, modification and redistribution in source or object form,
including commercial use, subject to its terms. It also includes contributor
patent grants within the scope and termination conditions of Section 3.

When redistributing the Work or derivative works, the license requires you to:

- Give recipients a copy of the license.
- Make modified files carry prominent notices stating that you changed them.
- Retain applicable copyright, patent, trademark and attribution notices in
  distributed source-form derivative works.
- If the Work includes a `NOTICE` file, preserve its applicable attribution
  notices in a readable form as specified in Section 4.

Apache-2.0 does not require publishing all modifications. The Work is provided
on an "AS IS" basis, without warranties, subject to the license's terms and
applicable law. The linked license contains the complete permissions,
conditions and limitations.

This project license does **not** automatically grant rights to independently
licensed third-party datasets, models, services or other content. Their
applicable terms and any required permissions must be considered separately.
