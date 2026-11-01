# Lobbyregister: attribution, third-party rights, privacy and source lifecycle

**Status:** Implementation requirements / owner-supplied communication, 2026-10-28. **NOT IMPLEMENTED.**
**Scope:** The German Bundestag's Lobbyregister (`lobbyregister`), from its API / JSON downloads / linked PDFs, across acquisition, originals, extraction, embedding, graph, AI analysis, reports, Streamlit and GitHub exports.
**Owner input:** Reply from the registerführende Stelle, shared 2026-10-28. This document synthesizes its content for engineering purposes; it is **not a formal legal opinion or an explicit authorization to reuse all contents**.

Companion work:
- PR #53: persistent embeddings and sanitized GitHub experiment exchange; apply these restrictions to every experiment/export.
- PR #51: owner-confirmed gold vs provisional/reviewer candidates; sources must remain auditable within authorization.
- PR #52: Streamlit review UI; show statuses and citation, never expose withdrawn/unauthorized originals.
- ADR-040: revocation affects original *and all derived representations*. The existence of an immutable original does not override lawful deletion/withdrawal obligations.

## 1. Source attribution — recommended display, not incorrectly described as legally mandatory

The registerführende Stelle says no binding form of citation is currently prescribed but **asks** for:

> Quelle: Lobbyregister für die Interessenvertretung gegenüber dem Deutschen Bundestag und der Bundesregierung, https://www.lobbyregister.bundestag.de, abgerufen am TT.MM.JJJJ.

For an individual entry, add:
- **Registernummer** (for example `R001234`).
- **Eintragsstand**, taking the current authoritative entry's version and last-update or validity date; do not confuse these with the fetch timestamp.
- **Abrufdatum** from actual retrieval event, formatted `DD.MM.YYYY`. Use a known time zone (Europe/Berlin for UI display, timestamp UTC stored); never fabricate the date. Specify date of access of the cited version rather than report-generation date.
- **Exact source URL** and document/statement identifier when an individual PDF is cited.
- **Transformation disclosure** e.g. `Auswertung/Zuordnung/Klassifikation durch Open Intelligence; keine amtliche Aussage`, if derived.

Proposed rendered example (fictional IDs/dates; illustrative only):

`Quelle: Lobbyregister für die Interessenvertretung gegenüber dem Deutschen Bundestag und der Bundesregierung, https://www.lobbyregister.bundestag.de, abgerufen am 28.10.2026. Registernummer R001234, Eintragsstand Version 3, letzte Aktualisierung 01.09.2026. Auswertung durch Open Intelligence (nicht amtlich).`

Handle incomplete metadata without inventing it: display `Eintragsstand nicht verfügbar` rather than guessing. Keep a structured `citation` object with provider ID, entry number, entry version, last-update date, original/retrieval identifiers, source URL, retrieved_at, statement ID and transformation method; render it consistently in CLI/JSON, exports, reports and Streamlit. Test that date, version and registration number are correct and not conflated.

## 2. Responsibility for content and reliability — must travel with data

The interest representatives enter/update the contents and upload documents **on their own responsibility** (LobbyRG §4(2) and §4(3)); the register office does not guarantee correctness/completeness of entries or derived data. Treat each register item as **self-reported source assertion**, not an official factual finding, government verification or independently established truth.

Source/field metadata must include a human-readable disclaimer such as:

> Die Angaben im Lobbyregister werden von den Interessenvertreterinnen und Interessenvertretern selbst eingetragen. Die Verantwortung für den Inhalt ihrer jeweiligen Registereinträge liegt gemäß § 4 Absatz 3 Satz 2 Lobbyregistergesetz allein bei ihnen. Die registerführende Stelle gewährleistet nicht die Richtigkeit oder Vollständigkeit der Angaben oder daraus abgeleiteter Daten.

Show in source inventory, original detail, document viewer and derived reports; concise in table rows with discoverable full text. Do not merge separately sourced identities/claims into factual conclusions without independent attribution.

## 3. Rights are per item / per action, not a blanket public-domain licence

Important distinction from the communication:
- The Bundestag says it **does not assert database-producer rights** (§§87a ff. UrhG) or copyright in a database work (§4 UrhG) for the register.
- This is **not** a blanket copyright licence over statements, opinions, reports, uploaded PDFs and third-party materials. API/JSON availability does not itself grant permissions, consent or a contractual reuse right. Uploaded statements are **not automatically official works** (§5 UrhG).
- Copyright, privacy and possibly other third-party rights need assessment **for the actual intended use** (private analysis, internal indexing/embeddings, quotation, full-text redistribution, commercial publishing, training, etc.).

Implementation requirement: implement a **separate policy layer** for source provenance, attachment content class and allowed actions. Existing `public_restrictions()` / `Operation.EXTERNAL_PROCESS` is too broad for this purpose when blindly applied to all Lobbyregister material. **Do not change it to a different one-size-fits-all blanket policy without reviewing migration and legitimate uses.** Source permissions must be combined with permission checks at retrieval, processing, external processing, publishing and export time.

Initial conservative defaults to propose to the owner/legal reviewer:
- Structured register fields: eligible for local research subject to documented personal-data/legal-basis review, source attribution and currency checks; never assumed independently verified.
- Third-party PDFs (especially `statement`, `annual-report`, `code-of-conduct`, perhaps `registerentry-pdf`): **not automatically redistributable** to GitHub or to third parties; local processing and external AI calls must be separately classified for purpose/rights/privacy. Prefer link + metadata + narrow lawful excerpt only when independently assessed.
- No embedding vectors, extracted full texts, original PDF bytes or private personal data in automatic GitHub experiment export, even if the repository is private. No automatic third-party training.
- A rights review decision has provenance and is reversible. `unknown` must not silently become `allowed`. Avoid treating an API key as evidence of usage rights.
- The exact legal basis for user/operator processing is a human/legal decision, not determinable by software from the fact of public availability.

## 4. Personal data: importer becomes independently responsible

Both structured fields and allegedly anonymized uploaded statements may still contain personal data. Publicly displayed data is not automatically free of GDPR / state-law duties for a separate copy or new publication.

Build a local **purpose, legal-basis and retention assessment record** (human reviewed; no fabricated default) before wider collection or publication; apply data minimization, access limits, redaction, purpose limitation and deletion/restriction handling. Where the legal basis is unclear, **block broad public/full-text export and automatic external AI transfer**, provide actionable review status. Restrict logs/error reports, search snippets, analytics and embeddings as well as raw sources. GDPR rights handling and lawful deletion/retention need a dedicated decision; this text is not that decision.

## 5. Dynamic register: deletion, delisting, protection and historical reproducibility

Critical current limitation:
- `src/open_intelligence/acquisition/lobbyregister.py` currently discovers and acquires specific entries and published versions.
- `src/open_intelligence/acquisition/collect.py` skips previously stored parts with unchanged version marker and otherwise adds new originals. It does **not** do a complete, validated reconciliation of a whole public register.
- `src/open_intelligence/data/original_store.py` says it has no automatic expiry. A later API lookup or incremental collection alone will not detect entries or fields that disappeared.
- `docs/lobby-registers.md` currently documents append-only storage.
- Therefore the present system must **not** claim it tracks revocations/deletions or publishes an always-current replica.

Design a separate, **bounded and auditably complete reconciliation workflow**:
1. Create complete, timestamped snapshot *inventory* of the currently public register using an appropriate official full export or **exhaustive cursor-paginated** enumeration (if the API guarantees complete enumeration). Verify pagination/completeness, counts, coverage, schema and source errors before treating any absent ID as missing. Respect API access limitations and rate limits.
2. Compare against the last **successfully verified complete** inventory. Recognize additions, updates, status changes, vanished entries, vanished fields, unpublished older versions and separately linked attachment changes. **Do not infer removal from a partial download, 404/403 alone, stale cache, quota/rate-limit or temporary network failure.**
3. Mark explicit states in a per-record / per-document availability timeline: `currently_public`, `not_currently_public_confirmed`, `publication_restricted` (only when supported), `source_unavailable_unknown`, `review_required`. Record observation time, exact source and confidence / method; do not assert legal rationale if unavailable.
4. On confirmed removed/restricted status, enforce immediate **non-disclosure / no new processing / no automatic export** of affected protected content while determining required retention or deletion. Propagate through FTS, chunks, all embedding profiles, caches, entity graph references, derived reports, Streamlit pages, local experiments and future GitHub artifacts where removal is feasible. Record affected outputs in a dependency-based revocation plan. Never allow a remaining vector or excerpt to bypass restrictions.
5. Decide disposition explicitly: erase, redact, quarantine restricted local originals, or retain under **a separately justified, documented lawful basis**. Protect permitted provenance/audit metadata while honoring data protection/deletion requirements. Do not silently erase historical gold records or misrepresent an old quote as a live source; mark `historical / no longer publicly verifiable` with the legally permissible metadata.
6. Where documents are licensed/retained for private archival research, **do not equate archival permission with public re-disclosure**. Backups, Git history/releases and exported artifacts need separate revocation rules and cannot guarantee physical erasure once distributed. Block public Git publication of such content by default.
7. Replacement-vs-append: the source's point-in-time **public mirror** should be updated by complete replacement/reconciliation to reflect current visibility; the research/audit history must be handled separately subject to rights. Avoid physically deleting all original provenance by default, or retaining it indefinitely without legal review.

### Reconciliation test cases
- Complete snapshot A has R1/R2; complete B has R2 only → R1 is `not_currently_public_confirmed`, blocked from search/publication (disposition pending).
- Snapshot B is truncated, last cursor missing, HTTP error, access denied, counts inconsistent or expired API key → **no deletion or false 'removed' claim**, source state `unknown`.
- Published entry remains, a statement URL disappears / its visibility is limited → suppress/review the statement and its derivatives, *not necessarily* unrelated structured fields.
- Old PDF marked restricted: local UI, snippets, exported rankings, embeddings and AI results cannot expose its text; authorized history stays attributable only to extent lawfully retainable.
- One register number with two dated entry versions: citations and historical claims retain the correct as-of version, neither silently updated to the new one nor asserted current.

## 6. No official appearance, no restricted logos

- Do **not** copy the Bundestag/Lobbyregister logos, coats of arms, official emblems or visual identity into derived datasets, report layouts or UI branding. Plain textual attribution and an ordinary hyperlink are appropriate.
- Do not imply publication, authorization, endorsement or approval by the Bundestag; include `Unabhängige Auswertung, keine amtliche Veröffentlichung`.
- Clearly label transformations, extractions, translations, entity linking, ranking and AI interpretations as *Open Intelligence derived*, not copied official fields.
- **For commercial use:** include a link to `https://www.lobbyregister.bundestag.de` and explain that underlying register data is available there free of charge. Do not imply Open Intelligence is charging for the public source itself.
- UI design in PR #52 and all generated reports must check these requirements; avoid logos loaded as favicons/provider icons too.

## 7. Integration with other work

### PR #53 — Mac, embeddings, GitHub exchange
- `experiment-exchange-v1` manifest needs `source_policy_version`, `licence_and_rights_review_status`, `retention_visibility_status`, `last_verified_source_snapshot` and **per-export approval**. Rights/visibility checks cannot be satisfied by corpus SHA-256 alone.
- Default export rejects original text, quoted bulk chunks, personal data, attachments, embedding vectors and items under removed/restricted/unknown status without explicit, item-level, lawful approval.
- All model profiles and chunk variants inherit source rights and invalidations; deleting a vector is not sufficient if the full-text cache/export persists.
- A **frozen public-source corpus** can be reproduced only where lawfully available. A historical corpus is not necessarily redistributable just because it was once downloaded.

### PR #51 — Gold standard
- Historical citations may point to previously public entries; mark reviewability and changes in availability. Do not silently rewrite gold or mark a removed original 'still publicly verifiable'.
- Human reviewer decisions must not be confused with legal permission or removal authority.

### PR #52 — Streamlit
- Show source attribution, date, register number, entry version, "self-reported", and whether current-public status was verified or unknown.
- Explicitly warn and deny previews/downloads of restricted originals/attached PDFs; don't use source icons/logos.
- Review screens and experiment exports enforce the **same central source-use policy**; do not copy a separate allow/deny implementation into UI.

### Architecture compatibility
- Follow ADR-040 withdrawal/revocation and ADR-058/061 storage/retention decisions.
- Prefer narrow provider-specific metadata/policy extensions over a vast generic licensing framework initially, but keep a reusable source policy abstraction for other connectors later.
- Before changing production restrictions, draft a migration/impact assessment for already stored Lobbyregister originals and dependent data. Fail closed for *new sharing/exports* until reviewed; existing local acquisition behavior should not break accidentally without a documented upgrade.

## 8. Claude implementation assignment (separate small PRs, review each)

**Phase 1 / now: documentation + source policy design + tests.**
- Read actual connector, collector, source restrictions, original store deletion, scope, reports, Streamlit PR #52 and export plan PR #53.
- Record the source declaration/disclaimer and the citation renderer with dates and version semantics; add test fixtures. The metadata should explicitly say "declared by interest representative".
- Introduce a rights classification matrix and review states as **design first**. No blanket licence or hidden auto-approval.

**Phase 2 / only after design review: full-snapshot reconciliation, deletion propagation, migration.**
- Implement reliable complete snapshot inventory and state transitions, dry-run/diff, "do not delete on error" behavior; scope-limited non-disclosure and cleanup of derived artifacts. Handle existing data migration and backup.
- Add failure-injection, disappearing-document, independent-workspace, delayed-publication-change, outdated snapshot and multi-run tests.
- Add a safe command such as `lobby de reconcile --dry-run` and require explicit owner confirmation for destructive data changes. Do not promise complete detection if the official API does not support it.

**Phase 3 / export and UI gates.**
- Reuse central policy from Phase 1 in report, Streamlit and GitHub exports.
- Add per-item source-access status and transformed/not-official declarations; commercial free-original-data notice and complete, formatted citations.
- Tests proving third-party PDFs, personal data, restricted/delisted entries, derived text and vectors cannot escape through JSON/CSV, report, logs or GitHub packet.

## 9. Acceptance checks and unresolved legal choices

- Citation outputs match the recommended wording, actual retrieval date, entry number and entry version/last-update date; additional PDF references handled precisely.
- All user-facing output notes that entries are **self-reported** and no official validation or endorsement of derived data is implied.
- No reuse of logo/official visual identity.
- No declaration that all Lobbyregister content is CC0, public domain or freely redistributable.
- Complete snapshot comparison never removes records on API errors or incomplete data; removal/restriction suppresses access across all caches/derived stores.
- Source owner/site removal is recorded with visibility status, separate from retention legality and evidence provenance.
- Any commercial report with Register-based input links to the **free** underlying source.
- No GitHub export/publication or external AI call can bypass unknown rights/private-data/source-withdrawal gates.
- **Owner/legal review required:** (i) GDPR purpose/legal basis and retention, (ii) third-party statement PDF reuse/citation limits, (iii) lawful history retention on later withdrawal, (iv) whether any approval is needed for commercial output. This communication does **not** decide those issues.

## 10. References

- Owner-provided communication from the registerführende Stelle (2026-10-28), captured here as a technical requirements summary; do not publish the whole email or correspondence metadata without approval.
- [Lobbyregister: Einführung / self-responsibility](https://www.lobbyregister.bundestag.de/informationen-und-hilfe/einfuehrung-863560)
- [Lobbyregistergesetz §3](https://www.gesetze-im-internet.de/lobbyrg/__3.html)
- [Lobbyregistergesetz §4](https://www.gesetze-im-internet.de/lobbyrg/__4.html)
- [Bundestag: registerführende Stelle](https://www.bundestag.de/parlament/lobbyregister/registerfuehrende-stelle-rfs--863578)

**Reminder:** This is an independent engineering interpretation of a user-provided official reply, not a replacement for legal review. Distinguish the office's requests/recommendations, explicit legal provisions, and conservative implementation choices.
