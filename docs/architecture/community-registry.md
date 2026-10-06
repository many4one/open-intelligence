# Community Registry / Open Intelligence Hub – v0.2

## Long-Term Goal

A Community Registry makes Intelligence Packs, forks, benchmarks, and Evaluations discoverable and comparable. The Open Intelligence Hub is a possible shared access point for them. The architecture does not yet assume a central operating model or technical Registry implementation.

Public Community Packs should be freely usable. Private Packs and commercial services remain possible future offerings. Pricing, billing, tenancy model, and technical separation are not defined here.

## Discoverable Objects

| Object | Visible information |
| --- | --- |
| Pack | Identity, task, Provenance, maintainer, licence, and available versions |
| Pack version | Referenceable version, compatibility, changes, and known limitations |
| Fork | Origin, differences, and its own Evaluations |
| Benchmark version | Tasks, data rights, criteria, and coverage |
| Evaluation Report | Tested versions, configuration, results, and limitations |
| Evaluation Board statement | Reviewers, scope, procedure, and possible withdrawal |
| Community Rating / error report | Basis in experience, context, and moderation status |

A Community Registry reference must unambiguously identify the version used. The Provenance and integrity of a published artefact must be distinguished from its domain quality.

## Publication and Comparison

Maintainers may publish a Pack without first passing a particular Evaluation Board's review. Without Evaluation, the Community Registry displays `UNVERIFIED`. Existing Evaluations and Evaluation Board statements are shown with their specific scope; an unsupported general seal of quality must be avoided.

Multiple Packs may coexist for EU funding analysis, for example with different programme coverage or domain Interpretations. A comparison shows shared benchmark results, additional coverage, conflicts, costs, and known weaknesses separately. Users should be able to make an informed choice; popularity or commercial status must not appear as domain verification.

Forks, improvements, and new error test cases are normal community contributions. Withdrawal of an Evaluation Board statement or a Pack version is documented traceably; historical analysis runs must continue to show which version they used.

## Open Governance and Protective Boundaries

Multiple Evaluation Boards may verify and disagree with supporting reasons. Moderation addresses abuse, rights violations, and misleading presentation without making a single Evaluation Board the domain gatekeeper for publication. Verification and moderation serve different purposes.

Private company or project Sources are not automatically part of a published funding Pack. Published Evaluations require appropriate data rights, sanitisation, or suitable replacement cases. A Pack must not contain credentials. Whether future private offerings will use the same Community Registry remains undecided.

## v0.2 Pack Characteristics and Voluntary Contributions

The [Intelligence Pack Model](intelligence-pack-model.md) defines one conceptual Pack model with independent visibility, executable content, open/proprietary/mixed content, Evaluation status, and requested/granted capability characteristics. These are not Pack classes or commercial tiers. A public Pack may contain executable extensions; a private Pack may be completely declarative. Proprietary content does not establish an Enterprise product. Trust depends on Provenance, permissions, Evaluation, review, and execution characteristics rather than visibility or commercial status; neither public nor private visibility automatically establishes trust.

Registry information can describe these characteristics, required and preferred AI capabilities, recommended models, configurations actually tested in Evaluation Runs, compatible configurations, and scoped Evaluation references. Recommendations and capability descriptions do not establish that a configuration was tested. Evaluation statements identify actual Pack versions, models, model versions, and configurations; they do not automatically apply to a fork, model substitution, or composition, and they do not grant execution permissions.

Private proprietary algorithms and knowledge need not be published or registered publicly. User and organisation data remain private by default. Discoveries, corrections, Pack improvements, and error cases are not automatically uploaded. A voluntary contribution follows private discovery → human review → optional contribution → sanitisation / rights check → community proposal or Evaluation test case. Sharing is always explicit and happens only after checks and authorised disclosure.

This revision introduces no paywall, licensing restriction, or business-model decision. Supporting private proprietary Packs does not define Enterprise editions or paid features; public Community Packs remain intended to be freely usable.

**OPEN QUESTION:** How will explicit contribution authorisation and rights review be recorded, and which descriptive trust characteristics should the Community Registry expose?

**OPEN QUESTION:** Paid features, Enterprise editions, commercial licensing terms, AGPL versus another licence, SaaS pricing, private Registry pricing, and support pricing remain future business/licensing decisions.

## Open Questions

- **OPEN QUESTION:** Will the Community Registry be operated centrally, as a federation, or through multiple compatible directories?
- **OPEN QUESTION:** How will namespaces, maintainer identity, artefact integrity, and persistent references work?
- **OPEN QUESTION:** Which moderation, appeal, and governance procedures prevent a publication monopoly?
- **OPEN QUESTION:** How are public usability, licence compatibility, and rights to benchmark data checked?
- **OPEN QUESTION:** What future role will private Packs and commercial services play without restricting the open community?
