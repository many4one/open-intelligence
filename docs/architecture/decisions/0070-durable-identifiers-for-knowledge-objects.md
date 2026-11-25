# ADR-070: Durable Identifiers for Knowledge Objects

Status: Accepted

Decision context: C1.0b of [docs/c1-plan.md](../../c1-plan.md) (owner decisions of 25 November 2026 on #156: random UUIDs, every durably referenced object, migration transactional, repeatable and lossless, identifiers never change and are no permission). Supports the long-term operating goal in [docs/plan.md](../../plan.md) (steps D–F). Applies ADR-016 (provenance) and ADR-068; supersedes nothing.

## Context

Every object in a scope's knowledge database (`wissen.sqlite3`) was named only by an integer row id, unique within that one database. A7 in one workspace and A7 in another are different claims. A migration to a server, a merge, or a restore could renumber rows, and every reference made outside the database would then point to something else, or to nothing. Examples of such references are export manifests, later shares between workspaces, and search results across workspaces. Originals already have a durable name (SHA-256 and `retrieval_id`), workspaces have theirs (the workspace id in their manifest), but claims, evidence, text versions, reviews and articles did not.

## Decision

1. **Every stored row gets a `uid`:** a random UUID (version 4, RFC 9562), in all 25 tables of the knowledge database. Among them are:
   - claims, evidence, evidence states, assessments, verifications, invalidations;
   - text versions, history references, model runs;
   - entries, links and their removals;
   - blocks and text releases;
   - articles, versions, passages, passage reviews, status events;
   - comments and their resolutions, proposals and their decisions;
   - exports and publications.

   The integer id stays the local short name (`A7`, passage 3).
2. **Given, checked and kept by the database.** For each table:
   - An insert trigger gives a uid to any row written without one. A writer that brings its own uid keeps it (the path a later migration, step D, uses); the database checks it on insert and refuses anything but the canonical form. The canonical form is text, lowercase, version 4, RFC variant, 36 characters.
   - A unique index refuses duplicates.
   - An update trigger refuses any change of a uid once given, and any removal or invalid value.
   - An insert that meets an existing row on any of the table's unique keys (primary key, uid or another unique key such as an article's name) is refused. So `INSERT OR REPLACE` / `REPLACE INTO` can never delete a stored row and put another, with another uid, in its place. `INSERT OR IGNORE` is refused alike; writers check first.
   - Plain `DELETE` stays possible for deletions under the deletion rules (ADR-040/061). A test keeps the list of unique keys in step with the schema.

   So no write path can forget a uid, bring a malformed one, or swap one.
3. **Schema version 5 adds and fills the column.** It runs as one transaction when the database is first opened by the new code, so an interruption leaves version 4 as it was and the next open runs it again. The version read on opening is only a hint: the upgrade takes the write lock, reads the version again and runs only what is still missing, so two processes opening the database at the same moment cannot run it twice. Every existing row and value is kept; only `uid` is added. A second run changes nothing, because the version is already 5 and uids are never replaced.
4. **`knowledge migrate` shows it.** Per scope it records, before and after:
   - the row count;
   - a SHA-256 over every value except `uid`;
   - a SHA-256 over the uids.

   It reports any difference, any row without a valid uid (also one of the wrong type), and any uid that changed. It exits non-zero on a problem, and on a damaged file with a message, never a crash. A scope without a knowledge database is left without one.
5. **References that leave the database use uids.** The released export manifest (format `open-intelligence/article-export/v2`) names the following by uid next to the local numbers:
   - article, version and approval event;
   - each claim and its evidence state;
   - each piece of evidence;
   - each text version and history reference.

   Version 1 manifests of earlier exports stay valid and are checked as before.
6. **A uid is no permission.** Knowing a uid opens nothing. Every read still checks operator authority, scope, source rules and blocks. Search results, shares and the API (later steps) must resolve a uid through the same checks.

## Consequences

- Copies, backups and restores keep every uid. A migration to PostgreSQL or a server (step D) carries uids unchanged and may renumber integer ids freely; cross-database references must use uids.
- Durable evidence data (text versions with their page mapping and checksums, history snapshots) is identified by uid as well as by content hash; they are carried over unchanged (C1 plan, decision 5).
- Uids are random, not derived from content. Two identical claims made separately are two objects, and an identical object written again is a new one; content identity stays with the SHA-256 fields that already exist.
- No backup copy is made by the migration itself: a hidden copy of the database would keep deleted content outside the deletion rules (ADR-061). Users who want a backup make it with their usual backup before starting the new version.
- Not covered here: the case database (`cases.sqlite3`, cases keep the pair of workspace id and case name), the document index (rebuildable) and the entity store (`graph/`, its own format).
