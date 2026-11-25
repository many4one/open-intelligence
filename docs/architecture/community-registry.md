# Community Registry and Exchange – Architecture v0.10

> **Konzeptdokument der Architekturrevisionen v0.1–v0.10, kein Umsetzungsstand.** Was davon heute gilt,
> steht in der Tabelle [Geltungsstatus heute](decisions/README.md#geltungsstatus-heute-stand-25112026); was
> gebaut ist und als Nächstes kommt, in [docs/plan.md](../plan.md). Begriffe von heute: [CONTEXT.md](../../CONTEXT.md).

## Long-Term Goal

A Community Registry makes Intelligence Packs, forks, benchmarks, and Evaluations discoverable and comparable in their actual scope. The Open Intelligence Hub is a possible shared access point, not a mandatory central service or authority. Architecture v0.10 establishes a local-first model supporting independent installations and optional compatible Registries; federation remains architecturally possible without becoming required.

Public Community Packs should be freely usable. Private Packs and commercial services remain possible future offerings. Pricing, billing, tenancy model, and technical separation are not defined here.

This document applies [ADR-052 through ADR-054](decisions/README.md#architecture-v010-evaluation-community-exchange-and-operations), extending the existing open Community model and plural Evaluation Boards. [Security, Privacy, and Access](security-privacy-and-access.md) remains the shared authority reference; publication, exchange, adoption and execution create no alternative permission model. The approach remains **breadth before detailed design; simple for humans, precise internally**. These are logical responsibilities, not requirements for separate services or a Registry implementation.

| Accepted owner decision | Accepted ADR | Conceptual scope |
| --- | --- | --- |
| 4C — Local-First Community Registries | [ADR-052](decisions/0052-local-first-community-registry-architecture.md) | Independent local references and optional compatible exchange |
| 5B — Separation of Publication, Adoption and Execution Trust | [ADR-053](decisions/0053-publication-adoption-and-execution-trust-boundaries.md) | Distinct discoverability, adoption, validation, activation and execution responsibilities |
| 6B — Independent Community Feedback, Evaluation and Moderation | [ADR-054](decisions/0054-community-feedback-and-moderation-governance.md) | Attributable feedback, scoped Evaluation and separate moderation/challenge responsibilities |

## Responsibilities and Inputs and Outputs by Role

| Responsibility | Relevant inputs | Conceptual result | Authority boundary |
| --- | --- | --- | --- |
| Maintainer / authorized publisher | Artifact/version, origin, rights, changes and permitted publication context | Attributable publication, correction, fork or withdrawal information | Publication requires its actual disclosure rights and does not confer execution trust |
| Local installation / adopting actor | Locally available content, Registry references, intended task and requirements | Explicit local adoption choices and meaningful local references | Local availability or installation does not grant activation or execution authority |
| Registry discovery and exchange | Permitted artifact references, versions, Evaluation information and community contributions | Contextual discovery, comparison and exchange information | Visibility, origin and integrity do not establish quality, compatibility or grants |
| Host / validation and execution responsibilities | Actual version/configuration, requirements, current permissions, restrictions and resources | Compatibility/admissibility assessment and permitted activation/execution or visible limitations | Actual operations remain Host-authorized; no Registry, Board or Pack can grant capabilities |
| Evaluator / Evaluation Board | Identified tested configuration, benchmark/reference basis, results and limitations | Separately attributable Evaluation Report or scoped Board statement | Statements do not transfer to untested configurations or control all publication |
| Community contributor / feedback participant | Experience, error context, proposed improvement and permitted evidence | Attributable feedback or reviewed contribution proposal | Participation does not authorize sharing private data, inputs or discoveries |
| Moderation / challenge responsibility | Community conduct or presentation concern, applicable rights, permitted context and responses | Attributable moderation context, correction, dispute or appeal | Moderation is distinct from analytical truth and formal verification; exact procedures remain open |

One actor may fulfill several responsibilities when authorized. These roles select no universal institution, role hierarchy, identity representation or approval count.

## Local and Connected Availability

An installation may maintain its own Pack and Evaluation references and use locally available, permitted content without continuous access to a central Registry, a Hub, federation, or an online community account. Multiple compatible Registries can make references available; one public Hub can exist without becoming mandatory. [Independent operation](operations-and-diagnostics.md) remains possible for workflows with the necessary local data, models, resources and authorized capabilities. A workflow that actually requires a remote source, Registry information or other unavailable connected dependency must expose that limitation.

Users should understand the distinction between content actually available locally, information known through a Registry reference, and a capability requiring connectivity. A discoverable reference is not proof that the artifact, private supporting Evidence, current notice or external service is locally available. Offline knowledge of Registry status may be limited or historical; it cannot be silently presented as current verification or used to bypass applicable current authorization. No synchronization or freshness mechanism is selected.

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

A Community Registry reference must unambiguously identify the artifact/version used and preserve meaningful origin and Provenance; a mutable listing alone cannot replace the reference to the actual version. The Provenance and integrity of a published artefact must be distinguished from domain quality, compatibility and permitted execution. Exact namespace and reference mechanisms remain open.

## Publication and Comparison

Maintainers may publish a Pack without first passing a particular Evaluation Board's review. Without Evaluation, the Community Registry displays `UNVERIFIED`. Existing Evaluations and Evaluation Board statements are shown with their specific scope; an unsupported general seal of quality must be avoided.

Multiple Packs may coexist for EU funding analysis, for example with different programme coverage or domain Interpretations. A comparison shows shared benchmark results, additional coverage, conflicts, costs, and known weaknesses separately. Users should be able to make an informed choice; popularity or commercial status must not appear as domain verification.

Forks, improvements, and reviewed error test cases can be community contributions. Withdrawal of an Evaluation Board statement or a Pack version, supersession and updated Registry information remain representable and attributable. Earlier Runs retain the actual version and context used without silent replacement by a later listing or update, to the extent access and retention permit. Historical integrity does not authorize retention against applicable deletion requirements or imply continued access to withdrawn content under ADR-040.

## Publication, Adoption and Execution Trust

[ADR-053](decisions/0053-publication-adoption-and-execution-trust-boundaries.md) distinguishes these concerns without prescribing a mandatory installation sequence:

| Concern | Meaning and limitation |
| --- | --- |
| Publication | Makes an artifact available within its authorized publication context; it does not establish quality or permission for every recipient |
| Discovery | Exposes permitted references and context; discoverability does not establish safety, compatibility, Evaluation quality or execution authority |
| Adoption / installation | Makes a chosen artifact available to a local installation; it does not automatically authorize activation or execution |
| Provenance / integrity | Identifies origin/version and relevant integrity context; it is distinct from analytical correctness and trustworthy behavior |
| Compatibility validation | Assesses applicable requirements for the intended context; compatibility is not proof of domain quality |
| Evaluation | Assesses the actual tested task/configuration/reference basis; its status is not a capability grant |
| Activation / execution | Uses applicable validated capabilities under actual Host grants, current restrictions, mandate, contracts and resources |

Executable extensions receive no privileged trust through popularity, publication, commercial visibility, human authorship or AI generation. Public and private Packs remain one conceptual Pack model. Unevaluated Packs may be discoverable and usable with a visible `UNVERIFIED` designation where actual Host policy permits; no specific Board becomes a mandatory publication gatekeeper.

Versions, forks and updates remain attributable and distinguishable. Adoption of an update cannot silently substitute a selected Pack or configuration in a started Run. Material changes to analytical meaning or the accepted mandate follow ADR-024 with a new linked Run; permitted compatible adaptation remains under ADR-025. Unmet compatibility or capability requirements and relevant failures remain visible, including resulting partial or blocked work. The detailed loading, validation, activation and dependency mechanisms remain open.

Conceptually, authorized actors inspect permitted Registry/local references, distinguish publication and scoped Evaluation information from actual local availability, choose whether to adopt an identified artifact, and apply applicable validation and Host-authorized use. A locally authored or private artifact need not be publicly published to enter this process. These are responsibility relationships, not a universal technical pipeline. Any actual external publication or exchange also respects the [output disclosure and action boundaries](outputs-and-external-actions.md); neither a discovery request nor a contribution proposal authorizes transmission.

## Open Governance and Protective Boundaries

Multiple Evaluation Boards may verify and disagree with supporting reasons. Moderation addresses abuse, rights violations, and misleading presentation without making a single Evaluation Board the domain gatekeeper for publication. Verification and moderation serve different purposes.

Community Ratings express attributable experience and feedback in their actual context. Popularity, reviews, downloads and commercial visibility do not establish analytical verification. [Evaluation Reports](evaluation-system.md) retain their tested task, benchmark/reference basis, versions and configuration; Board statements retain separate authorship, scope, reasoning and limitations. Results using disputed or different reference bases are not silently interchangeable or directly comparable. Independent Human Review, scoped workflow Resolution, community experience and formal Evaluation retain their different responsibilities.

Moderation addresses abuse, misleading presentation, rights violations and other applicable community conduct concerns; it does not automatically determine scientific or analytical truth. The architecture supports understandable challenges, corrections, disputes or appeals concerning community information and moderation. Relevant feedback history, changes and moderation context remain attributable and available only as permitted; disagreement does not itself justify erasing competing Packs or Board judgements. No rating formula, moderation threshold, appeal procedure or Registry governing institution is selected.

Private company or project Sources are not automatically part of a published funding Pack. Published Evaluations require appropriate data rights, sanitisation, or suitable replacement cases. A Pack must not contain credentials. Whether future private offerings will use the same Community Registry remains undecided.

## v0.2 Pack Characteristics and Voluntary Contributions

The [Intelligence Pack Model](intelligence-pack-model.md) defines one conceptual Pack model with independent visibility, executable content, open/proprietary/mixed content, Evaluation status, and requested/granted capability characteristics. These are not Pack classes or commercial tiers. A public Pack may contain executable extensions; a private Pack may be completely declarative. Proprietary content does not establish an Enterprise product. Trust depends on Provenance, permissions, Evaluation, review, and execution characteristics rather than visibility or commercial status; neither public nor private visibility automatically establishes trust.

Registry information can describe these characteristics, required and preferred AI capabilities, recommended models, configurations actually tested in Evaluation Runs, compatible configurations, and scoped Evaluation references. Recommendations and capability descriptions do not establish that a configuration was tested. Evaluation statements identify actual Pack versions, models, model versions, and configurations; they do not automatically apply to a fork, model substitution, or composition, and they do not grant execution permissions.

Private proprietary algorithms and knowledge need not be published or registered publicly. User and organisation data remain private by default. Registry synchronization or publication does not automatically upload private Packs, data, discoveries, user activity or Evaluation inputs. Discoveries, corrections, Pack improvements and error cases become contributions only through explicit authorization, relevant review, sanitisation and rights checks. The existing private discovery → human review → optional contribution → sanitisation / rights check → community proposal or Evaluation test case relationship describes responsibilities, not a mandatory workflow implementation. Sharing occurs only after permitted disclosure; sanitisation or anonymization alone grants no publication right.

Error reports or diagnostic context may inform a future Pack version or reviewed benchmark case without automatically becoming public test data. Publication/exchange respects existing licensing context, confidentiality and source/derived restrictions, including indirect inferences, protected Evidence, identities and metadata. Invitations, moderation reasons, counts and references can also reveal protected information. Review, Registry visibility, exchange and permitted audit context follow current access, disclosure, revocation, retention and deletion requirements under ADR-035/036/040. Permissible historical accountability does not authorize retained private payloads or hidden copies after deletion.

This revision introduces no paywall, licensing restriction, or business-model decision. Supporting private proprietary Packs does not define Enterprise editions or paid features; public Community Packs remain intended to be freely usable.

**OPEN QUESTION:** How will explicit contribution authorization, rights/review context and descriptive trust information be represented and enforced? ADR-052 through ADR-054 establish the conceptual exchange, trust and voluntary-contribution boundaries; detailed representations and procedures remain open.

**OPEN QUESTION:** Paid features, Enterprise editions, commercial licensing terms, AGPL versus another licence, SaaS pricing, private Registry pricing, and support pricing remain future business/licensing decisions.

## Hypothetical Examples

These examples illustrate the accepted boundaries without choosing a Registry product, protocol or community policy.

### Example D: Local Registry and Voluntary Community Contribution

A self-hosted installation uses locally available EU funding Packs and permitted Evaluation references while offline. Its necessary models, data, resources and capabilities are local and authorized. It needs no public Hub or community account. A missing connected Registry notice or remote data source remains an explicit limitation rather than a claim that the remote state is current or the full workflow succeeded.

Later, the user chooses to inspect a public Registry and sees an updated Pack reference with its own version and scoped Evaluation context. This inspection neither uploads private work nor adopts or activates the update. The user separately proposes a useful correction from local experience. Explicit contribution authorization, relevant review, sanitisation and rights checks determine the permitted representation before sharing. Private applicant records, prompts, discoveries and Evaluation inputs are not automatically sent with the proposal. Any actual transmission remains subject to current disclosure and action authority.

### Example E: Published but Unverified Pack

A community maintainer publishes a funding Pack without formal verification. Authorized publication and discovery can proceed while `UNVERIFIED` remains visible; no particular Evaluation Board is required to approve publication. Popularity and a favorable Community Rating do not become analytical verification.

An interested user separately considers local adoption and the exact version's compatibility and requirements. Installation grants no capability. Actual activation/execution depends on applicable Host policy, current restrictions, contracts and resources; a denied or unmet requirement stays visible. If execution is permitted, its outputs remain attributable and uncertain where appropriate rather than becoming verified through use. A future fork, model change or composed configuration does not inherit verification, and adopting an update cannot silently change a started Run's mandate.

## Limitations and Open Questions

v0.10 establishes these community responsibilities while leaving the full platform-wide completeness and contradiction review outstanding. Pack Lifecycle and AI Components still require remaining cross-component review and detailed contracts. No Registry architecture here declares the platform ready for implementation or selects an MVP, development stack or implementation roadmap.

- **OPEN QUESTION:** Which optional Registry topologies, synchronization/federation protocols, transport formats and operator arrangements will realize the local-first model? ADR-052 accepts independent local use and optional compatible Registries, not a mandatory central Hub, online account or federation.
- **OPEN QUESTION:** How will namespaces, maintainer identity, artefact integrity, and persistent references work?
- **OPEN QUESTION:** Which moderation, challenge/appeal and governance procedures, rating/reputation formulas, thresholds or voting algorithms realize ADR-054 without conflating moderation, experience and Evaluation? No Registry governing institution is selected.
- **OPEN QUESTION:** How are public usability, licence compatibility, and rights to benchmark data checked?
- **OPEN QUESTION:** What future role will private Packs and commercial services play without restricting the open community?
- **OPEN QUESTION:** Pack artifact formats, signatures/integrity and validation mechanisms, installation/activation/dependency resolution, compatibility algorithms, isolation/sandboxing, and exact identity/authorization/policy enforcement. ADR-053 clarifies trust responsibilities without selecting mechanisms.
- **OPEN QUESTION:** Detailed contribution, feedback, withdrawal/supersession, reference-dispute and Board governance representations; retention/audit/deletion/revocation implementation; domain-specific regulatory requirements, schemas, APIs, hardware, runtime, storage, database and infrastructure choices. Existing privacy and historical-accountability responsibilities remain binding.
