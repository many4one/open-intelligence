# INV-001 — Reporting-exception reference v0.4

Author: Codex; 24 October 2026 (Europe/Berlin), independent of application output.
**Ready for independent source review; the full investigation is incomplete.**
This attributable addendum preserves [v0.3](INV-001-reference-v0.3.md) and F1–F3
unchanged. It adds four verified official reporting-exception responses, not
four parent/ownership findings. No independent human review or business-fact
corroboration occurred. No INV-001-01 implementation or authorization.

## Exact sources and actual checks

Acquired in [Actions run 40097088260, attempt 1](https://github.com/many4one/open-intelligence/actions/runs/40097088260),
job `120881496855`; artifact `12560884364`. PR head:
`63c922271f31380bde8a8c1f20c42a166dc0c65e`; the runner checked out GitHub's PR merge
`a40b14ab0ce1f14fe15d6fa49e397fd1d9f7e570`. The captured script digest matches
that code. Capture ran **15:12:08.582265–15:12:17.151286 Europe/Berlin**.
All four fixed requested/final URLs match the exception links in the original
G1/G2 records. No other entity, parent, child or registry endpoint was requested.

The unchanged [acquisition manifest](../../../fixtures/inv-001/gleif-parent-exceptions/manifest.json)
retains timestamps, HTTP 200, curl exit 0, complete-body flags, response Date and
`application/vnd.api+json`. Charset, Content-Encoding and unobserved HTTP
metadata remain null/absent. It is 6,940 bytes, SHA-256
`62b0ba19ed943d1d320b2dc80e00dad7378e0908d5dfc8bafc540784d955accf`.

| Original response | Bytes | SHA-256 | Reported reason |
| --- | ---: | --- | --- |
| [G1-direct](../../../fixtures/inv-001/gleif-parent-exceptions/success/G1-direct.body) | 532 | `995cfc12084a0c8927e298e019829eba28cf457e6cde04ed689d716ecbeafb2d` | `NATURAL_PERSONS` |
| [G1-ultimate](../../../fixtures/inv-001/gleif-parent-exceptions/success/G1-ultimate.body) | 536 | `eeeec0f78e6564596ac9c09fcb0d83c52229a11e29b4a740e909ae66bf6456de` | `NATURAL_PERSONS` |
| [G2-direct](../../../fixtures/inv-001/gleif-parent-exceptions/success/G2-direct.body) | 533 | `d7552e1f8dedeeb6bf361c34b290759604fb5af1f8aaa0ef35d321096e867e93` | `NON_CONSOLIDATING` |
| [G2-ultimate](../../../fixtures/inv-001/gleif-parent-exceptions/success/G2-ultimate.body) | 537 | `56da589e83aed2401d450e8917ae70622a0c3f7a279d65c11a8c7e13af6ed7d0` | `NON_CONSOLIDATING` |

**4/4 lengths/digests and 4/4 structure/LEI/category/link checks PASS.** Strict JSON
rejects duplicate keys and non-JSON numbers. Each `data.type` is
`reporting-exceptions`; `attributes.lei` and the entity backlink match the requested
child LEI. Direct/ultimate `attributes.category` matches the endpoint. The opaque
`data.id` is retained exactly; it is not decoded into a registry identifier.
Both observed reason codes are recognized in GLEIF's published format.

Every response reports `/meta/goldenCopy/publishDate` as `2026-10-24T00:00:00Z`.
All four `attributes.validFrom`, `validTo` and `reference` values are **null**.
No validity interval, exception creation/update date or supporting reference is
invented. Publication time is not acquisition time or evidence of the February
2025 state. These are inspected fields, not a full API JSON Schema/XML XSD
validation or confirmation that the real-world exception is correct.

Exact original bytes were recovered through the bounded, numbered base64 handoff
in this repository's Actions logs and matched both handoff and capture digests.
The ordinary artifact's upload/listing succeeded; its GitHub-reported ZIP digest
was **not independently rehashed locally**. The
[transfer record](../../../fixtures/inv-001/gleif-parent-exceptions/transfer-verification.json)
separates those facts. Hash equality does not establish authenticity or factual
accuracy. The original acquisition manifest's pending semantic-review fields and
null upload/job/billing fields remain unchanged; this review is recorded separately.

## Confirmed source observations and meaning

G1 is `2549009GCAXB65G4OZ82`; G2 is `984500967FB0F9003A22`.
Each record reports its specific direct or ultimate accounting-parent exception
with the reason shown above. **Four source observations confirmed; zero named
parent relationship records or new ownership edges.** They identify no person
or parent entity and give no shareholding or beneficial-ownership percentage.

GLEIF's [Reporting Exceptions Format 2.1 guidance](https://www.gleif.org/en/lei-data/access-and-use-lei-data/level-2-data-reporting-exceptions-2-1-format)
was inspected on 24 October 2026 via a rendered web view (cache/origin-time limits;
no native guidance capture claimed). Under that accounting definition,
`NATURAL_PERSONS` concerns natural-person control without an intermediate
accounting-consolidating legal entity. `NON_CONSOLIDATING` concerns control by
legal entities outside the consolidation requirement. Neither reason identifies
the controllers. These code definitions and attributed reports do not establish
equity ownership, beneficial ownership or operational control.

## Identity candidates, rejected interpretations and unresolved questions

**Confirmed SEC-to-GLEIF matches: 0. Rejected identity candidates: 0.**
H ↔ G1 and I ↔ G2 remain **plausible, unresolved** on v0.3's name, locality and
event observations. The new responses return only the existing child LEIs,
opaque exception IDs and links back to those same LEIs. No new local registration
number, SEC CIK, named parent/person or dated continuity record bridges the sources.
Neither SEC CIK `0002025889`/`0002049832` nor local registration
`0623-200125-110-4`/`0623-200125-111-2` appears in these four exception bodies;
the LEIs/local registration numbers remain absent from the SEC original.

The following interpretations are **unsupported and excluded**, rather than
reasons to reject the two entity candidates: identifying Devasini from
`NATURAL_PERSONS`; treating `NON_CONSOLIDATING` as no legal parent/owner/controller;
asserting G1 owns or consolidates G2; or projecting null-dated 2026 exceptions back
to 7 February 2025. A future conflicting dated record would require a qualified
comparison, not silent source merging or rewriting v0.3.

The bounded four-response acquisition is complete. The wider parent/ownership
network, historical applicability, SEC schema checks, legal continuity and
independent corroboration remain incomplete. Acquisition of every available API
response would still not complete the investigation.

**Smallest justified next step:** for H first, seek one attributable dated official
filer/registry record explicitly linking SEC CIK `0002025889` with registration
authority `RA000180`, local identifier `0623-200125-110-4`, and legal continuity.
Its existence/accessibility is not assumed. If unavailable, retain the unresolved
match; do not broaden into indiscriminate endpoint collection or build an importer.
Independent review of this addendum and v0.3 remains pending.

The [v0.4 evidence manifest](INV-001-evidence-manifest-v0.4.json) binds every field
to source digest and JSON pointer. The [cycle report](../research/INV-001-parent-exceptions.md)
records tooling checks, actual acquisition and IDD observations. Freeze this version
with the Draft PR commit before any application comparison; later corrections use
a new version. The task's retention/use permission does not relicense originals.

For an offline integrity/field replay from the repository root with its existing
locked environment, run the following. The original record and semantic
qualifications above still require independent review.

```sh
PYTHONPATH=src python - <<'PY'
import importlib.util, json
from pathlib import Path
from open_intelligence.core.foundation import digest
spec = importlib.util.spec_from_file_location("probe", "scripts/inv001_acquisition.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
r = json.loads(Path("docs/investigations/INV-001-evidence-manifest-v0.4.json").read_bytes())
m = Path(r["capture_manifest"]["path"]).read_bytes()
assert (len(m), digest(m)) == (r["capture_manifest"]["byte_length"], r["capture_manifest"]["sha256"])
attempts = json.loads(m)["attempts"]
for source in r["sources"]:
    b = Path(source["path"]).read_bytes()
    a, = [x for x in attempts if x["source_id"] == source["source_id"]]
    assert (len(b), digest(b)) == (source["byte_length"], source["sha256"]) == (a["byte_length"], a["sha256"])
    data = json.loads(b, object_pairs_hook=p.unique_keys, parse_constant=p.reject_constant)
    for pointer, expected in source["fields_by_json_pointer"].items():
        value = data
        for key in pointer.strip("/").split("/"):
            value = value[key]
        assert value == expected
print("PASS: 4 original captures and recorded exception fields")
PY
```
