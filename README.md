# open-intelligence

Developer setup for the bootstrap and MVP1-05 reusable local input datasets:
[installation, execution and testing](DEVELOPMENT.md).
See the [MVP1-05 dataset boundaries and acceptance evidence](docs/implementation/mvp1-05-reusable-inputs.md),
[MVP1-04 reusable components](docs/implementation/mvp1-04-reusable-components.md),
[MVP1-03 deterministic Run](docs/implementation/mvp1-03-deterministic-run.md),
[MVP1-02 foundation](docs/implementation/mvp1-02-deterministic-foundation.md)
and historical [bootstrap report](docs/implementation/mvp1-01-bootstrap.md).

```sh
uv sync --locked
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity"
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity" --pack assertion-inventory
uv run --locked open-intelligence analyze-fixture --actor "your-local-operator-identity" --dataset matching-years --pack assertion-inventory
```

The local fixture Run preserves the 1998 and 2001 assertions, reports a qualified
potential contradiction and exposes execution history and limitations. Use the
actual operator identity; the local test grant is not multi-user authentication.
Add `--json` to inspect mandatory Provenance. No AI or external service runs;
neither founding year is determined to be true. Startup without a command and
`--version` retain their existing behavior.

`--pack founding-year` explicitly selects the original behavior (also the fixture
command's compatibility default). `--pack assertion-inventory` selects a second
local Pack that lists the same admitted assertions with no conflict or consistency
inference. Both use the same Runtime, Core admission, current-use and resource
gates. Inventory success fulfills its own bounded mandate, not the original
contradiction task. Neither selection carries inherited Evaluation results.

Select inputs independently with `--dataset original-conflict` (the unchanged
1998/2001 default), `matching-years` (2010/2010), or `different-conflict`
(1984/1987). Both Packs process all three accepted, versioned synthetic pairs
through the same Runtime. Matching values preserve two attributed Claims and
produce no potential founding-year contradiction solely from their multiplicity;
they establish no independent support or truth. The producer accepts only the
exact bounded sentence grammar documented in the MVP1-05 report. Unknown
selections, changed bytes and incompatible bindings fail closed. Dataset
descriptions grant no permissions.

An open-source platform for investigating complex information, discovering hidden patterns, and building evidence-based intelligence from open data and private documents.

Open Intelligence combines entity resolution, knowledge graphs, document intelligence, retrieval-augmented generation (RAG), local AI models, and controlled AI agents into a modular investigation platform.

The goal is not to build another chatbot.

The goal is to build a system that can connect information, detect relationships and anomalies, generate hypotheses, and trace every important conclusion back to its underlying evidence.
What can Open Intelligence do?

Open Intelligence is designed to work with heterogeneous sources such as:

    public datasets and open government data

    corporate and ownership information

    sanctions and politically exposed person data

    leaked datasets such as the ICIJ Offshore Leaks Database

    financial and economic data

    news and web sources

    PDFs, reports, contracts and other documents

    user-provided private data

The platform can combine these sources into a common information model and use AI to investigate questions such as:

    Who owns or controls this company?

    Which entities are connected through seemingly unrelated structures?

    Are there unusual ownership, financial or transactional patterns?

    Which people, companies or jurisdictions repeatedly appear together?

    What evidence supports a particular hypothesis?

    What information is missing or contradictory?

    Which patterns deserve further investigation?

Evidence before conclusions

A central principle of Open Intelligence is provenance.

AI-generated conclusions should not exist as unsupported statements. Important findings should be traceable to the documents, datasets, entities and relationships from which they were derived.

The system should therefore distinguish between:

facts → evidence → relationships → hypotheses → conclusions

This makes the platform useful not only for exploration, but also for serious research and investigation.
Local-first and open by design

Open Intelligence is intended to be local-first.

Users should be able to run the core system on their own hardware and use their own documents and datasets without having to upload sensitive information to a central service.

External AI models, APIs and data providers can be connected when useful, but they should remain replaceable components rather than architectural dependencies.

The project aims to favour:

    open-source software

    open data

    locally executable AI models

    transparent data pipelines

    reproducible analysis

    modular architecture

    user ownership of data

A platform, not a single AI model

Open Intelligence is deliberately designed as a system of cooperating components, rather than one large model.

Possible components include:

    Entity Resolution — identifying when different records refer to the same real-world entity

    Knowledge Graph — representing entities, relationships and provenance

    Document Intelligence — extracting structured information from documents

    RAG — retrieving relevant evidence for investigation

    LLM/VLM integration — reasoning over text, images and structured information

    AI Agents — performing controlled multi-step research tasks

    Pattern Detection — identifying anomalies and unexpected relationships

    Source Verification — checking and ranking evidence

    Tool Integration — connecting databases, search engines and analytical tools

Each component should be replaceable wherever practical.
Human-controlled intelligence

Open Intelligence is not intended to create an uncontrolled autonomous agent.

AI agents should operate within explicit boundaries, with:

    limited permissions

    auditable actions

    controlled tool access

    reproducible workflows

    clear separation between observation, inference and action

The human investigator remains responsible for deciding what constitutes a meaningful finding.
The long-term vision

The long-term vision is an open investigation infrastructure that allows researchers, journalists, analysts, organisations and individuals to explore complex information landscapes without depending on a single proprietary AI platform.

Open Intelligence should make it possible to move from:

millions of disconnected records

to

entities and relationships

to

patterns and hypotheses

to

evidence-based intelligence.
Project status

Open Intelligence is currently in the architecture and research phase.

The architecture, core principles and interfaces will be designed before significant implementation begins. The project will evolve incrementally, with the architecture serving as a long-term reference for development decisions.

The project is experimental and research-oriented. It should favour understandable, testable and replaceable components over premature complexity.
License

License to be defined.
