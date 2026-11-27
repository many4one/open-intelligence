# ADR-077: Working with Shared Claims: Dependencies, Review Binding and What Ends with a Share

Status: Proposed

Decision context: Owner brief „Freigabe C2.2 – Arbeiten mit geteilten Aussagen“ of 27 November 2026 (Europe/Berlin), architecture decisions 1–3 and the binding additional requirements. Submitted with the pull request for C2.2; it becomes Accepted with the owner's acceptance. Plan and acceptance criteria: [docs/c2-plan.md](../../c2-plan.md).

Historical relationship: Builds on [ADR-076](0076-sharing-single-claims-between-workspaces.md) (sharing single claims as a controlled live view), which stays valid unchanged, including its section „The time limit of the check“. Applies the editorial review principle of [ADR-068](0068-knowledge-layer-and-editorial-workplace.md) and the combination rule of [ADR-036](0036-purpose-bound-information-combination.md) to what a workspace builds on a claim that was shared with it.

## Context

With ADR-076 a workspace can read a claim another workspace shared with it. It could not yet build on it. Building on it creates dependencies across a workspace boundary: something stored here rests on something that lives, and can end, elsewhere.

## Decision

- **No copy of another workspace's wording.** What a workspace builds on a shared claim it writes itself. The system never creates a copy of the shared claim, its quotes or its evidence in the target workspace, and it refuses to store a passage, and to name a basis for a claim, whose text repeats the shared claim's text or one of its quotes (compared without regard to case and white space, from 20 characters on; a paraphrase is the author's responsibility and is not detected). The only thing stored about the shared claim is a reference.
- **The reference is the share, by its uid.** An article passage cites it as `[[G:<uid of the share>]]` and records it (`passages.shares`). A claim of the workspace's own names it as a basis (`claim_bases`, with the uid of the evidence state that was shared). References are explicit rows, never inferred from text, and never changed afterwards; a basis can only be ended, with who, when and why, and stays recorded.
- **One source of usability.** Whether a share may be used is the live view of ADR-076 (`knowledge.shared.standing`), asked at every use. There is no second rule and nothing kept from an earlier answer.
- **Dependencies are followed through.** share → claim of one's own on that basis → article passage → article → approval and export. A claim whose basis may not be used is not usable; a passage that cites an unusable share or claim is a problem of its version; a version with a problem is not approved and its approval does not hold; an export of it is affected.
- **A basis is not evidence.** Naming a share as the basis of a claim does not make the claim evidenced. A factual claim still needs evidence of its own; what a basis adds is a condition: without it the claim is not usable.
- **A review is bound to the share and its evidence state.** A passage review holds for the passage's text, its context, the evidence states of the claims it cites, and for every share it cites exactly this share (uid) in exactly this evidence state (uid). It lapses when the share is revoked, changed or unavailable. For a claim of one's own, the same binding holds through its bases: a review of a passage that cites such a claim records the claim's bases (share, evidence state) and lapses when one of them ends, is ended, or is replaced by another.
- **A claim with a basis can be shared onward** like any usable claim, and only while its basis may be used; the levels that go with its bases go with the new share. A chain of shares that leads back to a share already being read is no basis: that share is unavailable.
- **Sharing again is another share.** It has another uid. Nothing that named the earlier share is rebound to it, approved again or made usable again by the system; a person writes the new reference and reviews anew.
- **What ends a share ends what depends on it:** revocation, another evidence state, a block or deletion of the claim or of an original it rests on, a withdrawn or uncheckable source permission, a lost protection level, unreadable or contradictory share data. In every case: fail closed, no approval, no release.
- **What stays.** The workspace's own formulations stay as historic versions, unless a deletion duty of their own applies. They are no longer given out as approved or usable. An export already made is marked as affected; its files, wherever they went, cannot be called back.
- **Protection is inherited by everything derived.** The level that holds for a claim with a basis, a passage, a version and every way out of them is the strictest of the workspace's own level and the levels that go with the shares involved (ADR-076). Writing something in one's own words, or passing it through an intermediate object, a proposal or an adapter, does not lift it: external model processing of a version is refused unless that level allows it.
- **An export holds no content of the other workspace.** It carries the author's words and, per cited share, that it was cited, its uid and the uid of the shared evidence state. The shared claim's wording and quotes are not in it.
- **One set of rules** in `KnowledgeStore`, `Articles`, `Exporter` and `knowledge.shared`; the command line and the Redaktion are adapters.

## Time

ADR-076's time limit applies unchanged to every reading of a share. C2.2 adds these non-atomic steps, each stated with what closes it and what remains:

- **Approving a version.** The problems of the version are read (this reads other workspaces), then the approval is stored. The shares the version cites, directly and through the bases of the claims it cites, are asked once more immediately before the approval is stored, under the write lock of the target's knowledge database. Remaining: a share that ends after that last reading and before the commit. It shows at the next read: the approval no longer holds.
- **Exporting.** The preflight reads everything, the files are written, the export is recorded. The shares are asked once more immediately before the export is recorded and its folder is moved into place; an ended share stops the export and no folder remains. Remaining: the same instant after the last reading. The export is then marked affected at the next read.
- **A claim's status.** A claim with a basis asks the live view when its status is computed; the other parts of the status are read before it. Remaining: a change in this database between those readings and the answer, as for every status today.
- **Nothing recalled.** A page shown, an output printed or an export handed on stays where it went.

Closing these would need one transaction over the stores of several workspaces; that is step D ([docs/plan.md](../../plan.md)).

## Consequences

Positive: knowledge from several workspaces can be worked on in one place while every protection of its origin keeps holding, and the effect of a revocation is visible on every object that depended on the share. Trade-offs: a person rewrites and reviews again after a share is given anew; every use of something built on a share reads other workspaces; the reader of an export sees that a passage rests on a shared claim, not its evidence.

## Non-Decisions

Whether the purpose a share was given for covers the purpose an article of the target workspace is approved for: both are recorded, a person compares them; the system does not. Taking the wording of a shared claim over into the target workspace (it would be the first write across a workspace boundary and needs its own decision). Collections (C2.3), local AI proposals (C2.4). Users, roles and signed records (step E). One consistent check across stores (step D).
