# ADR-068: Knowledge Layer, Shared Private Library and Editorial Workplace

Status: Accepted; the editorial review was made more precise on 25 November 2026 (section „Editorial review principle“)

Decision context: Owner decisions of 24 November 2026 (Europe/Berlin) on the proposal [docs/wissensplattform.md](../../wissensplattform.md) (#145) and on B1. Terms: [CONTEXT.md](../../../CONTEXT.md), section „Wissen und Redaktion“.

Historical relationship: Applies ADR-001/002/005 (no truth authority, Claims and Evidence, coexisting interpretations), ADR-016 (provenance), ADR-021 (separate assessments), ADR-040/061 (revocation, deletion), ADR-045/046 (versioned outputs, purpose-bound disclosure), ADR-062 (workspaces and purpose-bound release) and ADR-064 (public knowledge base). None is superseded. It enables, within one operator's local installation, the capabilities those records describe; multi-user operation (ADR-060) stays deferred.

## Context

Cases know which documents matter; reports say what follows from them. Between the two nothing can be reviewed on its own: statements exist only as prose in Markdown reports, their review is one line for the whole document, knowledge about an organisation cannot be joined across cases (each case is its own workspace), and drafts are versioned by copying files. Model tests showed that automatically extracted statements are not reliable enough to adopt unreviewed.

## Decision

**Objects.** Each scope gets one knowledge database (`wissen.sqlite3`, next to `cases.sqlite3`) holding knowledge entries, claims, evidence, evidence states, claim assessments, relationships, shares, articles with versions and passages, passage reviews, text proposals, comments, model runs, exports, publications and blocking records. Originals, cases, provisions and organisations are referenced by their existing identifiers, never copied. Existing tables, cases and case outputs are not changed or migrated.

**Three levels.** (1) Private cases and their originals, one workspace each as today. (2) A **shared private library**: a private workspace of its own. A case shares individual confirmed claims with it by an explicit, attributable, purpose-bound and revocable share (ADR-062), read through a controlled view, never by opening the case workspace. (3) The **public** knowledge base (ADR-064) and published articles. Sharing privately and publishing are separate decisions; neither implies the other. Related new cases may be created in one common workspace.

**Claims and checks.** A claim is immutable; a correction is a new claim that supersedes it. Its kind (register statement, source statement, fact, match, editorial assessment, hypothesis) is recorded. Quote verification (automatic), semantic support and independent corroboration (by people) stay separate. No AI output is stored as confirmed; a failed model run changes nothing.

**Stable evidence (binding).**
- An assessment names one claim and one **evidence state**: the identified set of its active evidence, their text versions, history references and check results. Adding, replacing or blocking evidence creates a new evidence state; assessments of the earlier state count as „to be reviewed again“.
- Evidence in a PDF points to a stored **text version**: the extracted text itself (with SHA-256, page map, tool, version and configuration), kept as long as evidence uses it and the original may be kept. Tool version and hash alone are not enough.
- A reference to a computed legislative history stores a stable identifier from legal designations (law, provision, version kind; no internal numbering), the SHA-256 of its inputs, the processing versions and a snapshot of the computed finding. If recomputation differs, the reference is „history changed, review again“; the snapshot stays readable.
- A claim counts as confirmed only if every person's latest assessment of its current evidence state confirms it. Disagreement makes it „disputed“; the system never chooses.

**Articles.** An article (also a dossier chapter or book chapter) is a sequence of immutable versions in Markdown with marks to claims, originals and provisions. Every **passage** is labelled (fact, source statement, hypothesis, opinion, editorial assessment, transition) and reviewed; review does not rest on marks existing. Two rules are binding:
- **Labels do not lift the duty to give evidence.** A passage that asserts a checkable fact needs evidence or an explicit „generally known“ review, whatever its label. Labelling a factual assertion as opinion, hypothesis or assessment is a review finding („relabelled factual claim“), not a way to pass review.
- **A passage review covers the text, its evidence state and its meaning-relevant context.** It records the passage's text hash, the evidence states of the claims it uses and a context hash (its section heading and the neighbouring passages it relies on). If any of these changes, the review lapses, even for unchanged text.

Release requires every passage reviewed and every used claim usable. AI revisions of sections are stored as proposals; adopting one creates a new version, nothing is overwritten. Markdown can be imported (origin and tools recorded, all passages unreviewed) and exported.

**Outputs.** Preview, approved export (local folder with manifest) and public publication (an actual upload with destination and Lobbyregister compliance evidence) are distinct records. A local export never counts as published. Before every export, publication and update, the current source rules, disclosure limits, shares and releases are re-checked; on any failure nothing is produced. A reverse index from originals to exports and publications marks affected outputs when a source is withdrawn, blocked or restricted.

**Append-only and legal deletion.** Append-only records serve editorial traceability; they never prevent a legally required blocking (content hidden everywhere) or deletion (content removed, a tombstone without protected content remains, ADR-040/061). Both propagate to dependent objects through the reverse index.

**Interface.** The editorial workplace „Redaktion“ (`open-intelligence redaktion`) is a local Starlette application with Jinja2 templates and the KERN design system, bound to 127.0.0.1, with session token, host and CSRF checks. It is not a secure multi-user application.

## Editorial review principle (precision of 25 November 2026)

Owner decision of 25 November 2026. The goal is an efficient one-person editorial desk with AI support: people judge what the AI (or a person) *made of* the sources, they do not repeat checks a machine can do. This specifies „Claims and checks“ and „Articles“ above; it weakens none of the separations of AGENTS.md (quote verification, semantic support, corroboration) and no protection, source or deletion rule.

- **Checked by the machine, not by people:**
  - the wording of a verbatim quote in its stored text version;
  - its place (character and byte offsets) and page;
  - its document;
  - the attribution of a quote or register value to its source, where it comes from the stored metadata (author or submitting organisation, title, date) and not from free text.

  A technically verified quote needs no separate human confirmation of its wording. The same holds for a value reported by a structured source and for a computed history finding, as long as they are shown in wording the system generates from them.

  Such a verbatim rendering is usable without a person's individual review **only if it adds nothing**: no further interpretation, assessment or factual assertion. It consists of the system's attribution and the verbatim quote only, and it counts as a source statement („the source says …“), never as a fact („it is so“). Any added word, a shortening that changes the sense, or a classification makes it a claim a person judges.
- **Judged by people, always and explicitly:**
  - paraphrases, summaries and interpretations;
  - conclusions and assessments;
  - every analysis across sources, whoever wrote it, model or person.

  Such a claim is not usable without a person's decision on its current evidence state, however many of its quotes are verified.
- **A verified quote is never proof of a conclusion drawn from it.** Quote verification shows that the source says the quoted words. It does not show that a claim follows from them, and it never shows that the claim is true.
- **What the reviewer sees:** for every claim to be judged, the relevant original passages directly beside it:
  - the passage with its context;
  - document title and page;
  - access to the stored text and to the original document.

  The reviewer does not need to search for them.
- **Decisions:** confirm, change (a new claim supersedes it), reject, or ask for more research (the claim stays unusable and is listed as open with the note); „uncertain“ remains.
- **Reuse without repeated review:**
  - A confirmed claim is reusable everywhere, without a new review, as long as its meaning, its evidence state and its relevant context are unchanged.
  - A passage that reproduces a confirmed claim unchanged in the same kind of context inherits its review. Implemented in C1.0d: such a passage is bound to its text, the evidence state of its own claim and its section (headings, table header). It is not bound to its neighbouring passages, because a claim taken over unchanged stands on its own evidence.
  - Changed wording, a new evidence state or a changed context make it reviewable again (the binding rules above stay).
  - Structural and explicitly non-factual passages may be reviewed together in one step. In that step:
    - Nothing is preset. Each passage needs the person's explicit decision whether it asserts a fact; without one it stays unreviewed and blocks approval. An unsupported factual assertion is therefore never released by a default, and a relabelled factual claim is still found.
    - Without an explicit decision, only a safe rule counts: an unchanged passage inheriting a valid review under the binding rules above, or a confirmed claim taken over unchanged.
    - Label, length or kind of passage (heading, opinion) is never such a rule.
- **The final editorial approval of the whole article stays required.** Before every export the machine checks all quotes, sources and rules again (unchanged).

## Amendment K3a: identity of a text version and parser diagnostics (6 December 2026, issue #198; written with schema step 16, the owner's acceptance of K3a is open)

This amendment makes „Evidence in a PDF points to a stored text version“ precise. It changes no other rule above.

- **Identity.** A text version is identified by four values together: the SHA-256 of its text, the SHA-256 of its original, the pointer into the original (empty for the whole document) and the **representation** (how the text was gained: PDF text layer, HTML text extraction, page source, plain text). Two representations of one original are two text versions, also when their text is byte for byte the same. Before schema step 16 the representation was not part of the identity, so a later representation with identical text was never stored and its absence was reported forever.
- **Shared file.** The text is stored once per content (`wissen/texte/<SHA-256>.txt`). Several text versions may point to the same file. The file is kept as long as one of them needs it and is removed with the last one (the K2 rule of ADR-080, unchanged).
- **Protection is not per representation.** A block or an erasure of one text version holds for every other text version of the same original with the same text: it is not read, listed or used either, and no further representation of an original is made while one of its text versions is blocked or erased here. An additional representation never gets around a protection decision.
- **Tool version is provenance, not identity.** Tool and tool version are recorded with every text version. A different tool version that gives the same text in the same representation is the same text version; the row made first stays as it is.
- **Existing rows.** Step 16 rebuilds the table inside the migration transaction. No existing row changes any value (id, uid, hashes, sizes, times), and no quote, offset or matching rule changes.
- **Parser diagnostics, per text version, three states that are never merged:**
  1. *read, nothing reported*: the extraction program reported nothing on standard error;
  2. *read, something reported*: counts of lines by class (Syntax Error, Internal Error, Syntax Warning, other) and the mark „possibly incomplete“. If standard error was longer than the bound or was not read to its end, the counts are lower bounds („at least N“);
  3. *not available*: no value (text versions made before step 16, and every representation that has no such program). This is never shown as „no errors“.

  Only numbers are stored. What the program wrote is never stored, shown or logged. The diagnostics are a statement of the child process, not a check result: state 1 is no proof that the text is complete (a page can be missing without any message), and state 2 does not say what or how much is missing, or that anything is. A marked text version stays stored and usable; the mark is shown where its text is read or cited and is a notice, never an obstacle, before approval and in the export manifest.
- **Failed extraction attempts are no text versions** and get no row in `text_versions`. Why no text version was made is kept in a table of its own (`text_failures`, a second part of step 16): one row for an original, a field and the representation that was tried (it is decided before anything is gained), with a reason code of a closed set, the one figure of the code, tool, tool version, time and actor. No content, no standard error, no message, no path. It is a state, not a stored object: it has no uid, the next attempt replaces it, a text version of the same key removes it in the same transaction and is never devalued by it, it is shown and written only under the limits of the original's text versions, and it goes with its original.

## Consequences

Statements, reviews and texts become individually traceable and reusable across cases without opening workspace boundaries. Reviews lapse more often (changed evidence or context), which costs review time but keeps confirmations honest. Text versions and snapshots use additional local storage. Public upload stays unavailable until Lobbyregister compliance evidence exists.

## Non-Decisions

Exact schemas and table names, the context window of a passage review, the representation of shares in the library view, Starlette and Jinja2 versions, the public upload target and the multi-user model remain open and are decided in the implementing PRs (B2–B7, step C).

## Addendum of 28 December 2026: one-time exception for the first article

The owner permits one hand-built article to be published on denkgut.eu without being a released export of the Redaktion: "Altersvorsorgedepot 2027" (`/altersvorsorgedepot-2027/`), with its evidence, reuse page, PDF, images and the necessary site pages, such as the legal notice and privacy policy.

1. The exception covers only this article and its later corrected versions. Every further article needs the Redaktion's export or a new decision.
2. The article has not passed the Redaktion's release and checks and is not presented as if it had. In their place stand the documented check of quotes, figures and facts, and the owner's explicit release of each version.
3. Blocks and source restrictions continue to apply. The site reads neither the Redaktion nor the stores or originals. A published version is never overwritten; it can be blocked and replaced by a new one.
4. The condition in ADR-068 that public upload waits for Lobbyregister compliance evidence does not apply to this article.

This exception is not a release for upload. In all other respects ADR-068 and ADR-069 apply unchanged.
