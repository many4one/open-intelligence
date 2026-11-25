# ADR-072: A Stated Public Address Never Permits External AI Processing of an Imported File

Status: Accepted

Decision context: Owner instruction of 25 November 2026 (Europe/Berlin), in the review of C1.0e (#164): merely stating a public URL must not be enough to release an arbitrary locally uploaded document for processing by external AI.

Historical relationship: Amends [ADR-067](0067-public-sources-permit-external-ai-processing.md) for files imported by hand (`originals import FILE --public-url URL`, and the Redaktion's upload in C1.1). ADR-067 stays unchanged for documents a connector reads from a public website itself. Applies [ADR-035](0035-host-controlled-access-and-pack-restrictions.md) and [ADR-039](0039-controlled-external-ai-processing.md).

## Context

Under ADR-067 a file imported with a public URL carried `EXTERNAL_PROCESS` unless the website was known to forbid it. The URL is what the operator states; nothing ties the file's bytes to it. An internal memo imported with any public address was therefore released for external models, with no further decision. A connector is different: it fetched the document from that address itself, so the address is verified.

## Decision

- For an **imported file**, the stated public address is **provenance only**. It is stored as the file's source and can only narrow, never grant.
- External model processing of an imported file needs the operator's **explicit opt-in at import** (`--allow-external-processing`, later the same choice in the Redaktion), with or without a stated address. The opt-in is recorded with the original (`external_ai.opt_in`).
- With a stated address, an opt-in is **refused** if that website forbids AI processing (recorded `TermsCheck`). A full-text ban of the website applies as before.
- The protection level `keine_externe_ki` refuses the opt-in, as before (ADR-071).
- The **current rule** for an imported file with a stated address permits `EXTERNAL_PROCESS` only if the opt-in is recorded. Files imported before this decision with an address alone lose the permission (fail closed) until they are imported again with the opt-in.
- Unchanged: the operator's opt-in per run (ADR-039), and that permitting external processing never permits passing the full text on.

## Consequences

The decision is made once, in the import core (`acquisition/imports.py`) and the source rules (`acquisition/sources.py`), so the command line, the Redaktion and any later entry point apply it alike. Hand-downloaded public documents need one extra explicit choice; connector documents are not affected.
