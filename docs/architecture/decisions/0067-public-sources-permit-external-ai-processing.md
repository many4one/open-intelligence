# ADR-067: Public Sources Permit External AI Processing; Internal Uploads Need an Opt-in

Status: Accepted

Decision context: Owner decision of 24 November 2026 (Europe/Berlin): every document from a public source may be processed by external AI models; only material an organisation uploads into its own internal, non-public store needs an explicit question first.

Historical relationship: Amends [ADR-066](0066-external-ai-processing-of-web-sources.md) (the per-website check is no longer required). Applies [ADR-039](0039-controlled-external-ai-processing.md) and [ADR-035](0035-host-controlled-access-and-pack-restrictions.md), which stay unchanged.

## Context

ADR-066 permitted external model processing for a web document only where a person had checked the website's imprint or terms and recorded the check. Websites that block automated requests (BMI, the economics ministry) could not be checked and stayed not permitted, and documents downloaded by hand from public pages (hearing records, EU "Have your say" attachments, association papers) were imported as private files without the permission. The owner does not want either restriction: a document someone published on a public website is public material.

## Decision

- A document read from a **public website** carries `EXTERNAL_PROCESS` in its source restrictions **unless the website explicitly forbids processing by AI**. No check of the website is required.
- A **known prohibition still wins**: checks recorded in the code under review (`TermsCheck` in `acquisition/common.py`, one per website, covering its subdomains) can quote a prohibition; a document from that website is then not permitted. What counts as an explicit prohibition is unchanged from ADR-066.
- A prohibition also applies to originals stored before it was recorded: before external processing, both the restrictions stored with the original and the current rule for its website are checked. A more generous current rule never lifts a stored prohibition.
- A document reached through a redirect (e.g. from bmj.de to bmjv.de) is decided by both websites: the one it was requested from and the one that served it. A prohibition of either applies, both when the document is collected and before external processing. Intermediate addresses of a redirect chain do not count; they served nothing.
- A file imported from a public URL keeps the full-text ban its source is known for (`sources.NO_FULL_TEXT`, e.g. bundestag.de hearing statements, ministry consultation statements): it is stored with `full_text_disclosure: false`.
- Every stored original records the basis: permitted or not, the website, the recorded check if there is one (or that none was made), and what was not checked (the documents' own text and, without a check, the website's terms).
- A file the operator **downloaded from a public URL** and imports by hand (`originals import FILE --public-url URL`) is treated the same way: the URL is stored as its source, and the decision for that URL's website applies.
- A file imported **without a public URL** is internal material. It is not permitted for external processing unless the operator explicitly opts in at import (`--allow-external-processing`).
- Unchanged from ADR-039: external processing still needs the operator's opt-in per run, and provider, model, configuration and content are recorded.
- Unchanged from ADR-066: permitting external processing never permits passing a document on to people; full-text bans (`sources.NO_FULL_TEXT`, `full_text_disclosure: false`) and quotation limits stay. Restrictions are stored with each original; originals stored earlier keep their narrower restrictions until they are explicitly changed.

## Consequences

Statements from every ministry and documents fetched by hand from public pages can be analysed with an external model when the operator chooses to. Recording a check stays useful only to document a prohibition (or that none was found). The operator's claim that a URL is public is trusted, not verified; the URL is stored so it can be checked later. Already stored originals keep their restrictions and need an explicit re-import or update to gain the permission.
