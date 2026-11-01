# Official lobbying and foreign-agent registers

> **Compliance note (design pending, not yet implemented):** The register office has clarified
> recommended attribution, self-reported provenance, copyright/third-party rights,
> independent GDPR duties, publication withdrawal, logo/official-appearance restrictions
> and the need to reconcile removals against complete updated data. The current
> connector's append-only acquisition does **not** satisfy complete removal/restriction
> reconciliation. See [Lobbyregister source use and reconciliation requirements](compliance/lobbyregister-source-use-and-reconciliation.md)
> before publishing, exporting or externally processing these records.
>
Three connectors acquire original records from official registers through the
shared fetcher, collection loop and original store (`lobby` command). They only
acquire data: no extraction, identity resolution or graph import. A register entry
documents what was declared or filed; it is not a finding about a person or an
organisation.

| | Lobbyregister (DE) | LDA (US) | FARA (US) |
|---|---|---|---|
| Operator | Deutscher Bundestag | U.S. Senate Office of Public Records | U.S. Department of Justice |
| Interface | REST API V2 `https://api.lobbyregister.bundestag.de/rest/v2` | REST API v1 `https://lda.gov/api/v1/` | REST API v1 `https://efile.fara.gov/api/v1/` and bulk ZIPs `https://efile.fara.gov/bulk/zip/` |
| Specification checked | OpenAPI `R2.27-de.yaml` (linked from `/rest/v2/swagger-ui/`) | OpenAPI `/api/openapi/v1/?format=openapi-json` ("Lobbying Disclosure 1.0.0"), ToS `/api/tos/` | endpoint page `efile.fara.gov/ords/fara/f?p=API:ENDPOINTS`, bulk page `f?p=107:21` |
| Authentication | required: `Authorization: ApiKey <key>` from `LOBBYREGISTER_API_KEY` (lobbyregister@bundestag.de or the general key on the open-data page) | optional: `Authorization: Token <key>` from `LDA_API_KEY` | none |
| Rate limit | none published; 1 request/s | 15/min anonymous, 120/min with key; 429 with `Retry-After` | 5 requests per rolling 10 s; 429 beyond |
| Search | server-side free text `q`, `cursor` pagination | server-side name filters (`registrant_name`, `client_name`, `lobbyist_name`), filings by year, period, type; `page`/`next`, 25 per page | no name search in the API: local search over the stored official bulk CSV (labelled in the output) |
| Records stored | entry JSON, published versions (`/{registerNumber}/{version}`), entry PDF, referenced documents on register hosts | filing (LD-1/LD-2) or contribution report (LD-203) JSON, filed document (print view), registrant and client records | registrant lists, RegDocs, foreign principals, short-form registrants (JSON), filing PDFs, bulk ZIPs |
| Change marker | entry `version` + `lastUpdateDate`; published versions are immutable (`v<n>`) | `dt_posted` (filings), `dt_updated` (registrants); clients have none | none in the API; bulk compared by content |
| Encoding | UTF-8 JSON | UTF-8 JSON | declared ISO-8859-1; bulk CSV contains Windows-1252 bytes and is decoded as Windows-1252 (fallback ISO-8859-1), reported |
| Terms | © Deutscher Bundestag; no licence published | cite retrieval date and the OPR disclaimer | public U.S. government data |

## Storage rules

- Every original keeps provider, record kind, official id, source URL, retrieval
  time, content type, SHA-256, response headers (incl. `Last-Modified`/`ETag`),
  the source's dates, version or reporting period, and restrictions.
- A part with an unchanged version marker is not fetched again. A part without a
  marker is fetched on every run; identical bytes are stored once (a retrieval event
  is added), changed bytes become a new original. Nothing is overwritten.
- Lobbyregister responses contain `sourceDate` (query time), so a forced re-fetch
  of an unchanged entry stores new bytes; change detection uses version and
  `lastUpdateDate`.
- LDA amendments (`*A`, `*@`) and terminations are flagged from the official filing
  type and stored as separate filings.
- FARA bulk ZIPs are validated in memory (exactly one CSV with the expected name, no
  encryption, size and compression-ratio limits, expected header, equal field
  counts) and never extracted to disk. The served bytes are stored even when
  validation fails, and the failure is reported. A new bulk version is compared with
  the previous valid stored version (rows added/removed). Search re-uses a valid
  stored bulk copy younger than 24 hours.
- If a bulk download or its validation fails, the newest valid stored copy is used
  and marked: `source: "older stored copy"`, `stale: true`, `failure`, retrieval time
  and `age_hours`, plus a warning; `search`/`acquire` then exit 3 (partial), never 0.
  Invalid originals are kept but never read as data, and they force a new download on
  the next run. Without any valid copy the dataset is `unavailable`.
- Rows whose field count differs from the header (unescaped quotes in the official
  foreign-principals file) stay unchanged in the original but cannot be searched by
  column. Search output reports them under `coverage` and as a warning (count, CSV
  row numbers, rows in which the search term occurs as text): no hit is not proof
  that no such record exists.
- API keys are sent only to the API host. The shared fetcher drops `Authorization`,
  `Cookie` and API-key headers when a redirect leads to another host, even an
  allowed one, and does not restore them.

## Known limitations

- Lobbyregister: needs a key; no published rate limit or licence; document links
  outside the register's own hosts are recorded but not downloaded.
- LDA: anonymous throttling (15/min) makes larger acquisitions slow; client records
  carry no change marker.
- FARA: the API has no search and no change markers; the `Registrants/json/New`
  endpoint requires both dates; RegDocs ignores country/document-type query
  parameters in the observed responses; bulk files are re-downloaded completely;
  malformed bulk rows are not parsed (see above).
- In GitHub Actions the store lives on the ephemeral runner only.
