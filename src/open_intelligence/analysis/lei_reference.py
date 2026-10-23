"""Selected Level 1 extraction and qualified same-LEI comparison; no admission."""

from dataclasses import dataclass
from datetime import datetime
import json
import re
from collections import Counter

from lxml import etree

from open_intelligence.core import admission
from open_intelligence.core.foundation import (
    ClaimProposal, ExecutionContext, Operation, ProposedEvidence, SourceLocation,
    StructuredProduction, digest, local_component,
)
from open_intelligence.data import lei_cdf as xml
from open_intelligence.runtime.records import encode

PACK = local_component("lei-reference-data-local-pack", __file__)
PRODUCER = local_component("lei-cdf-level1-proposal-adapter", __file__)
CONSUMER = local_component("lei-compatible-fields-comparison", __file__)
REVISION = "lei-cdf-selected-level1/v1"
PRODUCER_CONFIGURATION = (("transformation", REVISION), ("fields", "selected-level1-with-qualifiers/v1"))
CONSUMER_CONFIGURATION = (("comparison", "same-lei-compatible-fields/v1"),)
SELECTED = ("529900P5TAD0ABFTMV10", "5493007BPZS3LU7J0U61", "549300HYGYJKXU2J8X74",
            "6354009BJOFO62XYIX17", "635400OCWIKPSEDOHY65", "7245008LXZZHBNNMOP06")
FIELDS = (
    ("legal_name", "Entity/LegalName"),
    ("other_names", "Entity/OtherEntityNames"),
    ("transliterated_names", "Entity/TransliteratedOtherEntityNames"),
    ("registration_authority", "Entity/RegistrationAuthority"),
    ("legal_address", "Entity/LegalAddress"),
    ("entity_status", "Entity/EntityStatus"),
    ("registration_status", "Registration/RegistrationStatus"),
    ("initial_registration_date", "Registration/InitialRegistrationDate"),
    ("last_update_date", "Registration/LastUpdateDate"),
    ("next_renewal_date", "Registration/NextRenewalDate"),
    ("entity_creation_date", "Entity/EntityCreationDate"),
    ("entity_expiration_date", "Entity/EntityExpirationDate"),
    ("entity_expiration_reason", "Entity/EntityExpirationReason"),
)
LIMITATIONS = xml.LIMITATIONS + (
    "LEI is the bounded primary identifier; no cross-source Entity Resolution",
    "different names, addresses or LEIs do not establish a contradiction or identity merge",
    "same-LEI value differences can reflect legitimate changes; no truth verdict",
    "only the explicitly selected fields are interpreted; other CDF fields remain unassessed",
)


@dataclass(frozen=True)
class RecordData:
    lei: str
    ordinal: int
    content_date: str
    location: SourceLocation
    fields: tuple[tuple[str, object], ...]

    def payload(self):
        return {"format": "LEI-CDF 3.1", "lei": self.lei, "ordinal": self.ordinal,
                "content_date": self.content_date, "original_sha256": self.location.version.sha256,
                "record_bytes": (self.location.start, self.location.end), "fields": dict(self.fields)}


@dataclass(frozen=True)
class RecordGap:
    ordinal: int | None
    lei: str
    reason: str


@dataclass(frozen=True)
class ProposalBatch:
    records: tuple[tuple[str, int, int, int], ...]
    proposals: tuple[ClaimProposal, ...]
    rejected: tuple[RecordGap, ...]
    excluded: tuple[RecordGap, ...]


def lei_checksum(value):
    if len(value) != 20 or not value.isascii() or not value.isalnum() or value != value.upper():
        return False
    number = "".join(c if c.isdigit() else str(ord(c) - 55) for c in value)
    remainder = 0
    for n in number:
        remainder = (remainder * 10 + int(n)) % 97
    return remainder == 1


def extract_records(captured, validated, *, selected=SELECTED, checkpoint=lambda: None):
    if not isinstance(validated, xml.Validation) or not validated.whole_document_xsd_valid:
        raise ValueError("complete input XSD validation required")
    tree = etree.fromstring(captured.original, xml._safe_parser())
    indexed = {loc.path: loc for loc in validated.locations}
    paths = {}
    def visit(node, path):
        paths[node] = path
        counts = Counter()
        for child in node:
            if isinstance(child.tag, str):
                counts[child.tag] += 1
                visit(child, path + ((child.tag, counts[child.tag]),))
    visit(tree, ((tree.tag, 1),))
    def field(node):
        path = paths[node]
        loc = indexed[path]
        return {"element": node.tag.removeprefix("{" + xml.NS + "}"),
                "text": node.text, "attributes": tuple(sorted(node.attrib.items())),
                "original_bytes": (loc.start, loc.end),
                "children": tuple(field(n) for n in node if isinstance(n.tag, str))}

    nodes = tree.findall("{" + xml.NS + "}LEIRecords/{" + xml.NS + "}LEIRecord")
    identifiers = [n.findtext("{" + xml.NS + "}LEI") for n in nodes]
    duplicate = {k for k, count in Counter(identifiers).items() if count > 1}
    records, rejected, excluded = [], [], []
    for ordinal, (node, identifier) in enumerate(zip(nodes, identifiers), 1):
        checkpoint()
        if identifier not in selected:
            excluded.append(RecordGap(ordinal, identifier, "fictional_example_excluded" if identifier.startswith("TEST")
                                      else "outside_selected_real_world_examples"))
            continue
        extension = node.find("{" + xml.NS + "}Extension")
        reason = ("duplicate_or_conflicting_lei" if identifier in duplicate else
                  "invalid_required_lei_checksum" if not lei_checksum(identifier) else
                  "unsupported_optional_extension" if extension is not None and len(extension) else "")
        if reason:
            rejected.append(RecordGap(ordinal, identifier, reason))
            continue
        fields = []
        for key, cdf_path in FIELDS:
            elem = node.find("/".join("{" + xml.NS + "}" + part for part in cdf_path.split("/")))
            # None records actual absence of a selected XML field, not a factual
            # assertion that an entity has no address, identifier, date or name.
            fields.append((key, None if elem is None else field(elem)))
        loc = indexed[paths[node]]
        records.append(RecordData(identifier, ordinal, validated.content_date,
            SourceLocation(validated.version, loc.start, loc.end), tuple(fields)))
    for identifier in selected:
        if identifier not in identifiers:
            rejected.append(RecordGap(None, identifier, "selected_record_unavailable"))
    return tuple(records), tuple(rejected), tuple(excluded)


def propose(captured, validated, *, context, authorization, references, checkpoint=lambda: None):
    if context.component != PRODUCER or context.configuration != PRODUCER_CONFIGURATION:
        raise ValueError("unsupported producer binding")
    records, rejected, excluded = extract_records(captured, validated, checkpoint=checkpoint)
    proposals = []
    for record in records:
        checkpoint()
        ref = references.resolve(record.location, context=context, authorization=authorization)
        if ref.reasons or not authorization.permits(context, Operation.PROPOSE, record.location.version):
            rejected += (RecordGap(record.ordinal, record.lei, "proposal_current_use_denied"),)
            continue
        payload = json.dumps(record.payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        proposals.append(ClaimProposal(context.operation_id + "/" + record.lei,
            "The GLEIF example record supplies selected Level 1 fields for LEI " + record.lei,
            record.lei, "lei-cdf-selected-level1-record", payload,
            ProposedEvidence(record.location, ref.content, "context"), context,
            StructuredProduction(PRODUCER, REVISION, xml.SCHEMA_HASH, digest(payload.encode()), pack=PACK),
            captured.context.operation_id, authorization, LIMITATIONS))
    record_refs = tuple((r.lei, r.ordinal, r.location.start, r.location.end) for r in records)
    return ProposalBatch(record_refs, tuple(proposals), rejected, excluded)


def proposal_errors(batch, *, captured, validated, context, authorization, references, limits):
    if type(batch) is not ProposalBatch:
        return ("invalid_proposal_batch",)
    actual_records, actual_rejected, actual_excluded = extract_records(captured, validated)
    expected_refs = tuple((r.lei, r.ordinal, r.location.start, r.location.end) for r in actual_records)
    if batch.records != expected_refs or batch.excluded != actual_excluded:
        return ("invalid_original_field_mapping",)
    if batch.rejected != actual_rejected:
        return ("invalid_record_failure_context",)
    if len(batch.proposals) != len(actual_records):
        return ("incomplete_proposal_batch",)
    for proposal, record in zip(batch.proposals, actual_records):
        expected = json.dumps(record.payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        if (type(proposal) is not ClaimProposal or type(proposal.production) is not StructuredProduction
                or proposal.subject != record.lei or proposal.predicate != "lei-cdf-selected-level1-record"
                or proposal.value != expected or proposal.evidence.location != record.location
                or proposal.context != context or proposal.authorization != authorization
                or proposal.processing_operation_id != captured.context.operation_id
                or proposal.production != StructuredProduction(PRODUCER, REVISION, xml.SCHEMA_HASH,
                                                               digest(expected.encode()), pack=PACK)
                or not set(LIMITATIONS) <= set(proposal.limitations)):
            return ("invalid_proposal_execution_or_field_contract",)
        decision = admission.validate_proposal(proposal, references=references, context=context,
                                              authorization=authorization)
        if not decision.passed:
            return decision.reasons
        if len(encode(proposal)) > 16384:
            return ("individual_proposal_output_limit",)
    if len(encode(batch)) > limits.proposal_bytes:
        return ("batch_proposal_output_limit",)
    return ()


def _meaning(node):
    if node is None:
        return None
    return (node["element"], re.sub(r"[ \t\r\n]+", " ", node["text"] or "").strip(" \t\r\n"), tuple(map(tuple, node["attributes"])),
            tuple(_meaning(c) for c in node["children"]))


def compare_fields(left, right):
    """Pure bounded comparison; callers must validate current-use inputs first."""
    if left["lei"] != right["lei"]:
        return {"kind": "different-LEIs-not-compared", "fields": ()}
    first, second = (datetime.fromisoformat(p["content_date"].replace("Z", "+00:00")) for p in (left, right))
    result = []
    for name, _ in FIELDS:
        a, b = left["fields"][name], right["fields"][name]
        if a is None or b is None:
            state = "optional-data-unavailable"
        elif dict(a["attributes"]).get("{" + xml.XML_NS + "}lang") != dict(b["attributes"]).get("{" + xml.XML_NS + "}lang"):
            state = "different-language-qualifiers-not-compared"
        else:
            state = "matching-values" if _meaning(a) == _meaning(b) else (
                "different-values-at-same-content-date" if first == second else
                "different-values-across-content-dates-possible-legitimate-change")
        result.append((name, state))
    return {"kind": "same-LEI-compatible-field-comparison", "lei": left["lei"],
            "content_dates": (left["content_date"], right["content_date"]), "fields": tuple(result),
            "limitation": "no contradiction, correctness or independent corroboration verdict"}


@dataclass(frozen=True)
class Inspection:
    identity: str
    context: ExecutionContext
    pack: object
    adapter: object
    claim_ids: tuple[str, ...]
    records: tuple[object, ...]
    comparisons: tuple[object, ...]
    limitations: tuple[str, ...]


def inspect(decisions, *, context):
    if (context.component != CONSUMER or context.configuration != CONSUMER_CONFIGURATION
            or not decisions or any(not d.eligible or d.contract.consumer != context for d in decisions)):
        raise ValueError("current per-record eligibility required")
    claims = tuple(d.inputs[0] for d in decisions)
    if len({c.proposal.identity for c in claims}) != len(claims):
        raise ValueError("duplicate Claim input")
    payloads = tuple(json.loads(c.proposal.value) for c in claims)
    comparisons = tuple(compare_fields(a, b) for i, a in enumerate(payloads) for b in payloads[i+1:]
                        if a["lei"] == b["lei"])
    limits = LIMITATIONS + (() if comparisons else (
        "selected corpus has one record per LEI in one snapshot; meaningful same-entity cross-snapshot comparison unavailable",))
    if {p["lei"] for p in payloads} != set(SELECTED):
        limits += ("selected record input gaps remain; complete selected work is unfulfilled",)
    # Actual fields remain on the referenced admitted Claims; a second copy is
    # neither new Evidence nor required for this compact Interpretation.
    summaries = tuple({"lei": p["lei"], "content_date": p["content_date"],
                       "claim_id": c.proposal.identity} for p, c in zip(payloads, claims))
    return Inspection(context.operation_id + "/inspection", context, PACK, CONSUMER,
                      tuple(c.proposal.identity for c in claims), summaries, comparisons, limits)
