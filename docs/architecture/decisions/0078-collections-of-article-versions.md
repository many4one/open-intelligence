# ADR-078: Collections (Dossier, Book) as Ordered Lists of Immutable Article Versions

Status: Accepted

Decision context: Owner brief „Freigabe C2.3 – Sammlungen (Dossier, Buch)“ of 28 November 2026 (Europe/Berlin), binding clarifications 1–8, on the implementation brief presented with the completion of C2.2. Plan and acceptance criteria: [docs/c2-plan.md](../../c2-plan.md).

Acceptance reference: Explicit project-owner acceptance on 28 November 2026 (Europe/Berlin), after the third independent code review of pull request #184 at commit `15893fb`, including the documented time limits (section „Time“), the accepted limit for exports made before a protection level was recorded, and the remaining risks listed in docs/c2-plan.md.

Historical relationship: Builds on the editorial workplace of [ADR-068](0068-knowledge-layer-and-editorial-workplace.md) (articles, passage review, approval for a purpose, released export) and applies [ADR-076](0076-sharing-single-claims-between-workspaces.md) and [ADR-077](0077-working-with-shared-claims.md) unchanged to what a collection contains. Both stay valid as they are.

## Context

Articles can be written, reviewed passage by passage, approved for a purpose and exported. A dossier or a book puts several of them in an order and is handed on as one thing. That must not open a second way to approval or release next to the one every article goes through.

## Decision

- **A collection holds references, not text.** A collection is of kind `dossier` or `buch`. Each of its versions is an ordered list of references to article versions of the same workspace: the article, the number of its version, and the SHA-256 of that version. No article text is copied. A book is, for now, exactly this; parts of a book of their own (preface, several levels of structure, appendices) are a later step.
- **Versions are immutable.** Any change of title, parts or order is a new version of the collection. A version is known by a SHA-256 over kind, title and the parts in their order with their SHA-256. Nothing of a collection is changed or deleted.
- **An article appears once in a collection.** The same article can be in any number of collections.
- **No second set of rules.** A collection never has more rights than the article versions it names. Whether a part is approved, may be passed on, or may be processed is asked from `Articles` (`approval`, `problems`, `protection`) and `Exporter` (`preflight`, the final check of an export, what an export is affected by) for exactly that article version. So shares and bases (ADR-076, ADR-077), source permissions, blocks, deletions and protection levels act on a collection through its parts, with no rule of their own.
- **A later article version changes nothing by itself.** A collection keeps naming the versions it was built from. A later version of an article does not alter a collection and does not end its approval by merely existing; the collection shows that it exists. Taking it in is a new version of the collection with a new approval.
- **An approval is bound** to the collection version (and through its SHA-256 to title, order and the SHA-256 of every part) and to one purpose. It needs every part to be approved for the same purpose, with that approval holding at that moment. A further approval adds a purpose. A version can be withdrawn; a withdrawn version is not approved again. Approving, withdrawing and saving can name the version the person saw (`basis`) and are then refused if the collection is at another by that time. In the Redaktion this is binding: every form carries the version its page showed, and a request without it is refused. On the command line it is explicit: `--basis-version N` binds the command to that version; without the option the command acts on the latest version at that moment, as the article commands do.
- **Affected is computed at every relevant read.** Whether an approval holds, what stands in the way of an export, and whether an export already made still holds is read anew each time, part by part. An export that was made is recognisably affected, with the affected parts and their passages. Exported files that were handed on cannot be called back. A list of collections tells the recorded status of the latest version from whether its approvals hold now.
- **An export records the protection level it was handed on under,** per article version (for a collection: per part), as `Articles.protection` gives it. Whenever an export is looked at, that level is compared with the one that holds now: a stricter level (of this workspace, or one that goes with a cited share or a basis), or no level at all, marks the export as affected. This holds for exports of single articles as well. An export made before this rule records no level of its own; for it the levels recorded with its cited shares are compared, and no level is made up for it afterwards. The level in a manifest is the one that holds when the export is recorded: it is read when the manifest is written and once more inside the transaction that records the export, for an article and for every part of a collection; if it is another one by then, nothing is exported.
- **An export is whole or not at all.** It is written after the full export preflight of every part, into a hidden folder, and moved into place only when complete and recorded. Inside the transaction that records it, the collection's status, every part (still the version named, approved for the purpose, what its passage reviews rest on unchanged) and each part's own final export check are read once more. It contains every part as its own page in the order of the collection, an index, and one manifest with the SHA-256 of every part and file. It contains what an article export contains, so no content of another workspace.
- **The strictest protection level of the parts** holds for the collection and every way out of it; a part of which nothing may leave means nothing of the collection leaves.
- **One set of rules** in `knowledge.collections.Collections`; the command line and the Redaktion are adapters and decide nothing.

## Time

The time limits of ADR-076 and ADR-077 apply unchanged to every part. A collection adds no check of its own kind, but it repeats the existing ones for several parts one after the other:

- **Approving a collection.** The problems of every part are read (this reads other workspaces where parts rest on shares), then the approval is stored. Immediately before it is stored, under the write lock of the knowledge database, the collection (still the latest version, same status) and every part are read once more. Changes inside this database cannot happen after that reading. Remaining: a share in another workspace that ends between the reading of one part and the commit. It shows at the next read: the approval no longer holds.
- **Exporting a collection.** The preflight of the parts runs one after the other and can take long; the files are written; the export is recorded. The checks are repeated inside the recording transaction as above. Remaining: the same instant after the last reading of a part, also for a protection level made stricter in another workspace (no lock is held across workspaces before step D). The export is then marked affected at the next read.
- **Several stores.** The parts are checked against the knowledge database, the original stores, the public area and other workspaces without one common transaction. Closing this is step D ([docs/plan.md](../../plan.md)).

## Consequences

Positive: a dossier or book can be approved and handed on as one thing without any rule being weaker than for a single article, and a revocation, block or deletion anywhere below shows on the collection and on its exports. Trade-offs: approving and exporting a collection costs the sum of the checks of its parts; a collection of many parts on shares reads other workspaces often; a person updates a collection deliberately, version by version.

## Non-Decisions

Parts of a book of their own (preface, levels, appendices), parts that are not articles, an article more than once in a collection, collections across workspaces, publication (step F), users and roles (step E), one consistent check across stores (step D), local AI proposals (C2.4).

## Note of 1 January 2027

A **book project** (`knowledge.books`, [ADR-082](0082-flowing-text-with-locked-quotes.md), „Book projects“) is not a collection of the kind „Buch“. It is the outline of a book being written: planned chapters and flowing texts, without a version, a release or an export. Collections are unchanged.
