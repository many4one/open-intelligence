# INV-001 — Acquisition record v0.2

Author: Codex; 24 October 2026 (Europe/Berlin). This records actual acquisition
attempts for [reference v0.2](INV-001-reference-v0.2.md). **All three direct
acquisitions are BLOCKED; no SEC original or GLEIF response was captured.**
v0.1's access history remains in the unchanged
[earlier reference](INV-001-reference-v0.1.md#search-and-access-log).

## Authority, method and stopping boundary

The user authorized direct original acquisition and official-record validation,
subject to SEC usage rules and existing access restrictions. The cloud runtime
skill and `/etc/codex/network-policy.json` were inspected. Policy version 1
reports restricted HTTP destinations, no VPN, and no TCP destinations. Neither
`www.sec.gov` nor `api.gleif.org` is listed. Runtime status reported current
observations and connected/running, but network policy state **unknown**; this
does not establish readiness or permission to broaden access.

Three serial `curl` GET attempts used inherited proxy settings and CA trust,
TLS verification enabled, no redirects, no retries, a 10-second connection
timeout, 20-second total limit and 1 MiB download ceiling per attempt. SEC
request Accept was `application/xml`; GLEIF requests used
`application/vnd.api+json`. User-Agent:

```text
OpenIntelligenceReferenceValidation/0.2 (research; https://github.com/many4one/open-intelligence)
```

No contact identity was invented. The single SEC attempt never reached SEC;
there was no SEC-origin traffic or observed SEC rate-limit response. Before a
later authorized successful request, verify current
[SEC automated-access guidance](https://www.sec.gov/about/developer-resources)
and applicable identification/usage requirements. This citation was not freshly
retrieved in this cycle. No access-rule compliance of a successful capture is
claimed here.

After the explicit CONNECT denials, affected acquisition/record validation
stopped. No proxy changes, destination substitutions, IP access, alternate
download service, credential changes or restriction bypass were attempted.
The web checks below assess separately readable attribution, never original
acquisition or a replacement GLEIF record.

## Direct attempt ledger

Times are **Europe/Berlin, UTC+02:00**; precision is host-clock observation,
not a claim about clock accuracy. The manifest retains the corresponding UTC
timestamps. Durations are curl's measured `time_total` in seconds, not human
effort or agent active runtime.

| ID and requested URL | Attempt start → end, 24 October 2026 | Duration | Actual result |
| --- | --- | --- | --- |
| A-SEC — [native primary XML](https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/primary_doc.xml) | 12:14:36.946215 → 12:14:36.968263 | 0.008295 s | curl exit 56; CONNECT 403; origin HTTP response unavailable. |
| A-G1 — [official G1 endpoint](https://api.gleif.org/api/v1/lei-records/2549009GCAXB65G4OZ82) | 12:14:36.968634 → 12:14:36.986177 | 0.006117 s | Same failure; no official record returned. |
| A-G2 — [official G2 endpoint](https://api.gleif.org/api/v1/lei-records/984500967FB0F9003A22) | 12:14:36.986450 → 12:14:37.002872 | 0.006063 s | Same failure; no official record returned. |

Each stderr was exactly:

```text
curl: (56) CONNECT tunnel failed, response 403
```

Each recorded CONNECT response header block was:

```text
HTTP/1.1 403 Forbidden
content-length: 16
content-type: text/plain
date: Sat, 24 Oct 2026 10:14:36 GMT
server: envoy
connection: close
```

These are **proxy response details**, not SEC/GLEIF document headers. curl
reported `http_connect=403`, `http_code=0` (displayed as 000 by curl's HTTP-code
format), `size_download=0`, no content type and zero redirects. Zero downloaded
payload does not mean that the document is empty. The header's content-length
16 is not an original byte length. An origin final URL, media type and encoding
were not observed; curl's effective URL echoed the request and is not proof
that it was reached. No source body file was created.

Thus original acquisition time, captured byte length, SHA-256, encoding and
native byte locations are all **null/unverified**, never zero or fabricated.
No XML parser or original-byte evidence resolver could be exercised.

## Independently feasible checks

On 24 October 2026, web `open` returned an official-host index and rendered
view, at the URLs in [the reference](INV-001-reference-v0.2.md#source-and-reproducibility).
These checks are independent of Open Intelligence output, but may use cached
representations. The index reported the selected accession/date/issuer/filer
and 14,450-byte XML entry. The rendered view exposed Item 1, Item 2(a)/(c),
Item 3 and the separate H/I signature blocks. F1–F3 were checked there.
Tool-reported crawl labels were “today” and “3 weeks ago”, respectively;
neither supplies exact original acquisition time or bytes. No full rendered
document is redistributed and no browser line numbers become native locators.

No direct source acquisition succeeded. Successful repository operations are
separate: GitHub connector reads established merged PR #24/current main; an
initial sandboxed Git fetch could not connect to the proxy, then the
network-enabled execution option fetched `a122983…` through the existing proxy.
No proxy/network policy configuration changed. The task branch starts from
that verified main. GitHub transport success does not authorize denied hosts.

The [manifest](INV-001-evidence-manifest-v0.2.json) retains selected non-secret
response observations, avoiding raw transport metadata/credentials. Local
scratch headers and curl metrics were used to write this ledger; scratch paths
are not portable evidence references or committed originals.
