# ADR-076: Sharing Single Claims Between Workspaces as a Controlled Live View

Status: Accepted

Decision context: Owner brief „Freigabe C2 – Umsetzung C2.1“ of 27 November 2026 (Europe/Berlin), binding decisions 1–12. Plan and acceptance criteria: [docs/c2-plan.md](../../c2-plan.md).

Acceptance reference: Explicit project-owner acceptance on 27 November 2026 (Europe/Berlin), after the final independent code review of pull request #182 at commit `16f6fbc`, „einschließlich der dokumentierten zeitlichen Sicherheitsgrenzen“ (section „The time limit of the check“). Acceptance records the architectural decision; what is implemented is stated in the table „Geltungsstatus heute“.

Historical relationship: Makes the release between workspaces of [ADR-062](0062-research-workspaces-and-purpose-bound-release.md) concrete for the knowledge layer of [ADR-068](0068-knowledge-layer-and-editorial-workplace.md), under the combination rule of [ADR-036](0036-purpose-bound-information-combination.md) and the isolation contract of [ADR-060](0060-workspace-and-tenant-isolation.md). It changes none of them.

## Context

Findings about one actor arise in several workspaces (one per legislative procedure). They are to be brought together privately, in a common library, without opening workspace boundaries and without publishing anything. ADR-062 requires an explicit, purpose-bound, revocable release that is a controlled view, not a copy. C1.4 added a research release that lets one person's view *read* several workspaces; it makes nothing usable in another workspace.

## Decision

- **The common library is an ordinary private workspace.** There is no new kind of scope.
- **Three independent authorizations.** A research release (C1.4) lets a person's view read. A **share** lets one workspace use one claim. A publication is step F. None includes another: a share opens no search, a release shares nothing.
- **A share is made in the workspace the claim belongs to** and names exactly: one claim, one evidence state of it, one target workspace, a purpose, who and when. It is stored there (`wissen.sqlite3`, table `shares`, schema version 8) with a permanent `uid`. What it names never changes; it is never deleted.
- **Only a usable claim is shared**, in its current evidence state. Several claims may be shared in one step, each as its own share with its own record, all or none. A workspace is never shared as a whole, and nothing is shared implicitly.
- **A controlled live view, never a copy.** The target reads the claim and its evidence where they are, through one function that gives the content of one share and nothing else of the sharing workspace. Nothing is stored in the target, and the read stores nothing in the sharing workspace.
- **Every read decides anew**, for each share: the share (addressed to this workspace, not revoked), the evidence state (still the one shared), the claim's usability in its own workspace (evidence, decisions, blocks there and in the public area, the sources' current permissions), the protection levels of both workspaces, and the target's own blocks. No index and no cache takes part.
- **Content is read first, the checks last.** After the content of every share is in hand, in this order: (1) the sharing workspace is asked again for each active share and must give the same; (2) the share records addressed to the workspace are read again and compared with the records the content was read under; (3) the target's own blocks and both protection levels are read again. Content that fails any of them is not in the answer. Nothing is read after (3).
- **Revocation** is recorded once in the share (who, when, why) and never taken back. A claim whose evidence state changed is shown as „to be shared again“; sharing again is a new share.
- **Protection is inherited, the strictest wins.** Both workspaces need a protection level. Sharing from a stricter workspace into a less strict one needs the operator's explicit decision that the stricter level goes with the claim; it is recorded. Whoever uses a shared claim applies the strictest of: the sharing workspace's level now, its level when it shared, the target's level. Source restrictions are those of the originals in the sharing workspace, checked there at every read.
- **Authority.** Sharing and reading a share pass excerpts of sources on and need `Operation.REFERENCE`, in addition to what the knowledge layer needs. The operator is the name given at start; it is not authentication (as for research releases, C1.4).
- **What a refusal tells.** A share that does not exist, is addressed to another workspace or cannot be read gives the same answer. A share addressed to a workspace is listed there also when it gives no content (revoked, changed, not usable now), with its purpose and the sharing workspace's name, never with the reason and never with content.
- **One set of rules** in `KnowledgeStore` (`share`, `revoke_share`, `shared_content`) and `knowledge.shared`; the command line and the Redaktion are adapters.

## The time limit of the check

A check and the output that follows it are two moments; no check can be the same moment as the output. What this design guarantees, and where it ends:

- **Guaranteed:** an answer contains the content of a share only if every check held at its own reading, and those readings are the last things the answer reads. Whatever ended the right to see a claim **before the final checks began** (revocation, new evidence state, block, deletion, rejecting decision, successor, withdrawn permission, a block in the target, a lost protection level) leaves no content in the answer. A change **during** the final checks is seen by every check that reads after it.
- **Not guaranteed, and not preventable in this design:** the final checks are several readings in a fixed order, not one atomic reading, because they read different stores (the sharing workspace's knowledge database and original stores, the public area's blocks, the share records of all workspaces, the target's blocks, two manifests) that share no transaction. A change that falls *after the reading that would see it and before the answer is given out* is not in that answer. Concretely: a block or decision in the sharing workspace after its confirming read (1); a revocation after (2); a block in the target or a change of level after (3). Each takes effect at the next read. The interval is the time of the remaining cheap readings (records, manifests, blocks: no content) plus producing the output.
- **Never taken back:** an answer already given (a page shown, a command's output) is not recalled. Revoking a share ends future reads; it does not undo what a person has already read.
- **Sharing:** the usability of the claim is re-checked under the write lock of the sharing workspace's knowledge database, so nothing stored there can change between that check and the stored share; the protection levels are re-read while both manifests are locked against a change of level, so the explicit decision to carry a stricter level is asked for the levels the share is stored under. What lies outside both (a source's current rules, the public area's blocks) is read then as well but can change immediately afterwards; a share stored in that instant gives no content, because every read checks again.

Closing the remaining interval would need one transaction over all these stores or a lock that every writer of every workspace takes; that is a change of the storage architecture (step D), not of this decision.

## Consequences

Positive: knowledge can be brought together across workspaces with full lineage, and every protection of the source keeps holding because the source is read each time. Trade-offs: every read of shared claims reads the sharing workspaces; a shared claim is unavailable while its workspace cannot be read; the target sees that a share existed after it was revoked.

## Non-Decisions

What a target workspace builds on a shared claim (its own assessments, article passages) and how that is marked when the share ends is C2.2. Collections are C2.3, local AI proposals C2.4. Users, roles and signed records are step E.
