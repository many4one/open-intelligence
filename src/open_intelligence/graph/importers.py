"""Importers from stored originals and analysis results into the entity store.

Structured sources are mapped field by field (registry/filing formats, labeled as
``structured-field``); the only document-specific logic reused here is the existing
deterministic SEC Schedule 13D signature-role extractor. LLM findings are imported from
``analyze-original`` results with their verified quotation, byte range and support verdict.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from hashlib import sha256
import json
from types import SimpleNamespace

from lxml import etree

from open_intelligence.ai.document import prepare
from open_intelligence.ai.evidence import Verifier
from open_intelligence.analysis import sec_role
from open_intelligence.core.foundation import SourceIdentity, SourceVersion
from open_intelligence.graph.store import Evidence, Identity, Source, Writer, normalize_name

SEC_NS = "{http://www.sec.gov/edgar/schedule13D}"
GLEIF_NAME_PROPS = {"TRADING_OR_OPERATING_NAME": "alias", "PREVIOUS_LEGAL_NAME": "previousName"}


class ImportError_(ValueError):
    """The original is not in a supported shape for this importer."""


def _field(source: Source, pointer: str, component: str) -> Evidence:
    return Evidence(source.sha256, {"json_pointer": pointer}, None, "registry_field",
                    {"kind": "structured-field", "component": component})


# -- GLEIF ------------------------------------------------------------------------

def import_gleif(writer: Writer, source: Source, body: bytes) -> None:
    try:
        data = json.loads(body)["data"]
    except (ValueError, KeyError, TypeError):
        raise ImportError_("not a GLEIF API response") from None
    kind = data.get("type")
    if kind == "lei-records":
        _gleif_record(writer, source, data)
    elif kind == "reporting-exceptions":
        _gleif_exception(writer, source, data)
    elif kind == "relationship-records":
        _gleif_relationship(writer, source, data)
    else:
        raise ImportError_(f"unsupported GLEIF record type {kind!r}")


def _gleif_record(writer, source, data):
    attributes = data["attributes"]
    entity, registration = attributes["entity"], attributes.get("registration") or {}
    lei = attributes["lei"]
    entity_id = writer.entity("LegalEntity", identity=Identity("lei", lei))
    names = {"name": [entity["legalName"]["name"]]}
    for other in entity.get("otherNames") or []:
        names.setdefault(GLEIF_NAME_PROPS.get(other.get("type"), "alias"), []).append(other["name"])
    address = entity.get("legalAddress") or {}
    address_text = ", ".join(p for p in [*(address.get("addressLines") or []), address.get("postalCode"),
                                         address.get("city"), address.get("country")] if p)
    properties = {**names, "leiCode": [lei], "jurisdiction": [entity.get("jurisdiction")],
                  "country": [address.get("country")], "address": [address_text],
                  "registrationNumber": [entity.get("registeredAs")],
                  "incorporationDate": [(entity.get("creationDate") or "")[:10]],
                  "status": [entity.get("status")],
                  "legalForm": [(entity.get("legalForm") or {}).get("other") or (entity.get("legalForm") or {}).get("id")]}
    extensions = {"gleif_registration_status": registration.get("status"),
                  "gleif_corroboration_level": registration.get("corroborationLevel"),
                  "gleif_registration_authority": (entity.get("registeredAt") or {}).get("id"),
                  "gleif_last_update": registration.get("lastUpdateDate")}
    writer.assert_entity(entity_id, _field(source, "/data/attributes", "gleif-lei-record"),
                         {k: [v for v in vs if v] for k, vs in properties.items()},
                         {k: v for k, v in extensions.items() if v})


def _gleif_exception(writer, source, data):
    attributes = data["attributes"]
    entity_id = writer.entity("LegalEntity", identity=Identity("lei", attributes["lei"]))
    level = "direct" if (attributes.get("category") or "").startswith("DIRECT") else "ultimate"
    writer.assert_entity(entity_id, _field(source, "/data/attributes", "gleif-reporting-exception"), {},
                         {"gleif_parent_reporting_exception": {
                             "level": level, "category": attributes.get("category"),
                             "reason": attributes.get("reason"), "reference": attributes.get("reference")}})


def _gleif_relationship(writer, source, data):
    relationship = (data.get("attributes") or {}).get("relationship") or {}
    child = (relationship.get("startNode") or {}).get("id")
    parent = (relationship.get("endNode") or {}).get("id")
    if not child or not parent:
        raise ImportError_("GLEIF relationship record without start and end node")
    child_id = writer.entity("LegalEntity", identity=Identity("lei", child))
    parent_id = writer.entity("LegalEntity", identity=Identity("lei", parent))
    periods = relationship.get("relationshipPeriods") or []
    writer.assert_relationship(
        "Ownership", parent_id, child_id, _field(source, "/data/attributes/relationship", "gleif-relationship"),
        {"ownershipType": [relationship.get("type")], "status": [relationship.get("status")],
         "startDate": [(p.get("startDate") or "")[:10] for p in periods]},
        role=relationship.get("type") or "",
        extensions={"basis": "accounting consolidation reported to GLEIF; not a shareholding percentage"})


# -- SEC Schedule 13D ----------------------------------------------------------------

def _sec_date(value: str) -> str:
    return datetime.strptime(value.strip(), "%m/%d/%Y").date().isoformat()


def import_sec_13d(writer: Writer, source: Source, body: bytes) -> None:
    try:
        locations, _, _, _ = sec_role.xml._locations(body, sec_role.LIMITS, lambda: None)
        tree = etree.fromstring(body, sec_role.xml._safe_parser())
    except (sec_role.xml.XMLFailure, etree.LxmlError):
        raise ImportError_("not a supported Schedule 13D XML document") from None
    if tree.tag != SEC_NS + "edgarSubmission":
        raise ImportError_("not a Schedule 13D XML document")
    spans = {"/".join(f"{n.split('}')[-1]}[{i}]" for n, i in loc.path): (loc.start, loc.end) for loc in locations}

    def field(path):
        """(text, evidence) for one element, quoting its exact original bytes."""
        span = spans.get("edgarSubmission[1]/" + path)
        if span is None:
            return None, None
        raw = body[span[0]:span[1]].decode("utf-8")
        text = raw.split(">", 1)[1].rsplit("<", 1)[0].strip()
        return text, Evidence(source.sha256, {"bytes": list(span)}, raw, "exact_in_original",
                              {"kind": "structured-field", "component": "sec-schedule-13d-xml"})

    def with_fields(evidence, **paths):
        """Add the byte ranges of the other elements an assertion's values come from."""
        located = {k: list(spans["edgarSubmission[1]/" + v]) for k, v in paths.items()
                   if "edgarSubmission[1]/" + v in spans}
        return replace(evidence, locator={**evidence.locator, "field_bytes": located})

    issuer_name, issuer_evidence = field("formData[1]/coverPageHeader[1]/issuerInfo[1]/issuerName[1]")
    issuer_cik, _ = field("formData[1]/coverPageHeader[1]/issuerInfo[1]/issuerCIK[1]")
    cusip, _ = field("formData[1]/coverPageHeader[1]/issuerInfo[1]/issuerCUSIP[1]")
    security, _ = field("formData[1]/coverPageHeader[1]/securitiesClassTitle[1]")
    issuer = writer.entity("Company", identity=Identity("sec-cik", issuer_cik))
    issuer_evidence = with_fields(issuer_evidence, cikCode="formData[1]/coverPageHeader[1]/issuerInfo[1]/issuerCIK[1]",
                                  sec_cusip="formData[1]/coverPageHeader[1]/issuerInfo[1]/issuerCUSIP[1]")
    writer.assert_entity(issuer, issuer_evidence, {"name": [issuer_name], "cikCode": [issuer_cik]},
                         {"sec_cusip": cusip})

    persons, by_name = [], {}
    for index in range(1, 17):
        base = f"formData[1]/reportingPersons[1]/reportingPersonInfo[{index}]/"
        name, name_evidence = field(base + "reportingPersonName[1]")
        if name is None:
            break
        cik, _ = field(base + "reportingPersonCIK[1]")
        kind, _ = field(base + "typeOfReportingPerson[1]")
        citizenship, _ = field(base + "citizenshipOrOrganization[1]")
        schema = "Person" if kind == "IN" else "Company"
        identity = Identity("sec-cik", cik) if cik else None
        entity_id = writer.entity(schema, identity=identity, name=name, scope_sha256=source.sha256)
        properties = {"name": [name]}
        extensions = {"sec_type_of_reporting_person": kind, "sec_citizenship_or_organization_code": citizenship}
        if schema == "Company" and cik:
            properties["cikCode"] = [cik]
        elif cik:
            extensions["sec_cik"] = cik  # FtM Person has no cikCode property
        name_evidence = with_fields(name_evidence, cik=base + "reportingPersonCIK[1]",
                                    sec_type_of_reporting_person=base + "typeOfReportingPerson[1]",
                                    sec_citizenship_or_organization_code=base + "citizenshipOrOrganization[1]")
        writer.assert_entity(entity_id, name_evidence, properties, {k: v for k, v in extensions.items() if v})
        persons.append((entity_id, base))
        by_name.setdefault(normalize_name(name), []).append(entity_id)

        amount, amount_evidence = field(base + "aggregateAmountOwned[1]")
        percent, _ = field(base + "percentOfClass[1]")
        if amount is not None:
            powers = {k: field(base + k + "[1]")[0] for k in ("soleVotingPower", "sharedVotingPower",
                                                               "soleDispositivePower", "sharedDispositivePower")}
            amount_evidence = with_fields(
                amount_evidence, percentage=base + "percentOfClass[1]",
                sharesType="formData[1]/coverPageHeader[1]/securitiesClassTitle[1]",
                **{k: base + k + "[1]" for k in powers})
            writer.assert_relationship(
                "Ownership", entity_id, issuer, amount_evidence,
                {"sharesCount": [amount], "percentage": [percent], "sharesType": [security],
                 "ownershipType": ["beneficial ownership reported in Schedule 13D"]},
                extensions={"sec_voting_and_dispositive_power": powers,
                            "basis": "beneficial ownership as reported by the filer; shared power means "
                                     "the same shares may be reported by several persons"})

    # Signature roles: the existing deterministic extractor (first two corporate signatures).
    version = SourceVersion(SourceIdentity(source.source_url), source.sha256, len(body))
    processing = SimpleNamespace(complete=True, captured=SimpleNamespace(original=body, version=version))
    for index, role in enumerate(sec_role.interpret_roles(processing, role_scope="first-two"), 1):
        organization = by_name.get(normalize_name(role.entity), [])
        director = by_name.get(normalize_name(role.signer), [])
        if len(organization) != 1 or len(director) != 1:
            continue  # no unique reporting person in this filing: do not guess
        title, title_evidence = field(f"formData[1]/signatureInfo[1]/signaturePerson[{index}]/signatureDetails[1]/title[1]")
        evidence = Evidence(source.sha256, title_evidence.locator, title_evidence.quote, "exact_in_original",
                            {"kind": "deterministic", "component": "sec13d-signature-role-producer",
                             "revision": "sec13d-first-two-signature-roles/v1"},
                            note="signer and organization resolved to reporting persons of the same filing "
                                 "by exact normalized name")
        writer.assert_relationship("Directorship", director[0], organization[0], evidence,
                                   {"role": [role.role], "date": [role.as_of]}, role=role.role,
                                   extensions={"date_basis": "signature date; not a start or end date",
                                               "signature_block_bytes": [role.location.start, role.location.end]})


# -- analyze-original results ------------------------------------------------------------

FINDING_SCHEMAS = {"person": "Person", "organization": "Organization", "government_body": "Organization"}
SUPPORT_STATUSES = ("supported", "unsupported", "uncertain", "not_assessed")


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _well_formed(finding) -> bool:
    """The structural minimum an assertion needs: a known type and non-empty meaning.
    (Formerly checked by the removed Core admission for demonstration proposals.)"""
    if not isinstance(finding, dict) or not isinstance(finding.get("content"), dict):
        return False
    content = finding["content"]
    if finding.get("type") == "entity":
        return _text(content.get("name")) and _text(content.get("entity_type"))
    if finding.get("type") == "relationship":
        return all(_text(content.get(k)) for k in ("subject", "predicate", "object"))
    return finding.get("type") == "claim"


def _support(finding: dict, record: dict):
    """A semantic-support verdict from the analysis file is a model judgment that the file
    only reports. It is kept only if well-formed and attributed to a recorded support
    model; otherwise it is replaced by 'not assessed' (never upgraded, never invented)."""
    verdict = finding.get("semantic_support")
    if verdict is None:
        return None
    status = verdict.get("status") if isinstance(verdict, dict) else None
    if status == "not_assessed":
        return verdict
    if status in SUPPORT_STATUSES and _text(record.get("support_model")):
        return {**verdict, "assessed_by": record["support_model"]}
    return {"status": "not_assessed",
            "note": "support verdict in the analysis file was malformed or not attributed to a support model"}


def import_analysis(writer: Writer, source: Source, record: dict, original: bytes,
                    content_type: str | None = None) -> dict:
    """Import findings of one analysis whose quotation is verified again here.

    The ``verified`` flag, status and byte range in the analysis file are claims, not
    evidence: each quotation is re-checked deterministically against the original bytes
    at the stated byte range (``ai.evidence``). Findings that fail are not imported.
    """
    if record.get("source", {}).get("sha256") != source.sha256:
        raise ImportError_("analysis does not belong to this original")
    if sha256(original).hexdigest() != source.sha256:
        raise ImportError_("original bytes do not match the source SHA-256")
    verifier = Verifier(original, prepare(original, content_type), content_type)
    model = record.get("model") or {}
    skipped = {"malformed": 0, "unverified": 0, "failed_verification": 0, "unsupported_type": 0}

    def named(name, kind):
        schema = FINDING_SCHEMAS.get(kind, "LegalEntity")
        return writer.entity(schema, name=name, scope_sha256=source.sha256)

    findings = record.get("findings", [])
    for finding in findings if isinstance(findings, list) else []:
        if not _well_formed(finding):
            skipped["malformed"] += 1
            continue
        evidence_data = finding.get("evidence") or {}
        if not isinstance(evidence_data, dict):
            skipped["malformed"] += 1
            continue
        if not evidence_data.get("verified"):
            skipped["unverified"] += 1
            continue
        check = verifier.check_location(finding.get("quote"), evidence_data.get("byte_start"),
                                        evidence_data.get("byte_end"))
        if not check.verified:
            skipped["failed_verification"] += 1
            continue
        evidence = Evidence(source.sha256, {"bytes": [check.byte_start, check.byte_end]},
                            finding.get("quote"), check.status,
                            {"kind": "llm", "model": model.get("model"), "endpoint_host": model.get("endpoint_host"),
                             "prompt_version": model.get("prompt_version"),
                             "analysis_id": record.get("analysis_id"), "finding_id": finding.get("id")},
                            support=_support(finding, record))
        content = finding["content"]
        if finding["type"] == "entity" and content.get("entity_type") in FINDING_SCHEMAS:
            entity_id = named(content["name"], content["entity_type"])
            writer.assert_entity(entity_id, evidence, {"name": [content["name"]]},
                                 {"attributes": content.get("attributes") or {}})
        elif finding["type"] == "relationship":
            subject = named(content["subject"], "")
            target = named(content["object"], "")
            writer.assert_entity(subject, evidence, {"name": [content["subject"]]})
            writer.assert_entity(target, evidence, {"name": [content["object"]]})
            writer.assert_relationship("UnknownLink", subject, target, evidence, {"role": [content["predicate"]]},
                                       role=content["predicate"],
                                       extensions={"attributes": content.get("attributes") or {}})
        else:
            skipped["unsupported_type"] += 1  # claims and other entity types: no FtM target yet
    return skipped


def import_original(writer: Writer, source: Source, body: bytes) -> str:
    """Dispatch on provider and record kind. Returns the importer used."""
    if source.provider == "gleif":
        import_gleif(writer, source, body)
        return "gleif"
    if source.provider == "sec" and body.lstrip().startswith(b"<?xml") and b"schedule13D" in body[:2000]:
        import_sec_13d(writer, source, body)
        return "sec-schedule-13d"
    raise ImportError_(f"no structured importer for {source.provider} {source.record_kind}; "
                       "analyze it with analyze-original and import the analysis instead")
