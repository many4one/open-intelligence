"""Genuine official examples and separately identified synthetic negative cases."""

from dataclasses import replace
import json
import signal
import socket
import subprocess
import sys
import time
from zipfile import ZipFile
from io import BytesIO
from copy import deepcopy

from lxml import etree
import pytest

from open_intelligence.analysis import lei_reference as analysis
from open_intelligence.core import admission
from open_intelligence.core.foundation import (
    AdmittedClaim, Operation, SourceVersion, digest,
)
from open_intelligence.data import lei_cdf as xml
from open_intelligence.data import local_sources
from open_intelligence.runtime.definition import Limits
from open_intelligence.runtime.lei_profile import (
    VERSION, LEIExecution, define_lei_run, local_lei_policy, renew_lei_run,
)
from open_intelligence.runtime.presentation import WITHHELD, render_json, render_text
from open_intelligence.runtime.records import Outcome, encode
from open_intelligence.runtime.runner import PreflightRefusal, RetryableError, run

ORIGINAL = (xml.ASSETS / "GoldenCopy_lei.xml").read_bytes()
NS = {"lei": xml.NS}


def definition(**kw):
    return define_lei_run(actor="lei-tests", authorization_basis="explicit trusted local test harness/v1", **kw)


def execute(d, provider=None, **kw):
    p = local_lei_policy(d)
    return run(d, policy_provider=provider or (lambda _: p), **kw)


def step(r, name):
    return next(s for s in r.steps if s.work == name)


def deny(p, component, operation):
    return replace(p, authorization=replace(p.authorization, grants=frozenset(
        g for g in p.authorization.grants if (g.component, g.operation) != (component, operation))))


def variant(tmp_path, data, **kwargs):
    """An actual linked definition labels every mutation synthetic, not GLEIF."""
    root = tmp_path / "negative-xml"
    root.mkdir(exist_ok=True)
    (root / "GoldenCopy_lei.xml").write_bytes(data)
    prior = definition()
    version = SourceVersion(VERSION.source, digest(data), len(data))
    return renew_lei_run(prior, root=root, expected_version=version,
                         reason="explicit synthetic negative input mutation", **kwargs)


def mutated(mutator):
    root = etree.fromstring(ORIGINAL)
    mutator(root)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def records(root):
    return root.find("lei:LEIRecords", NS)


@pytest.mark.parametrize("kind", [
    "empty", "multiple", "list", "mapping", "none", "string", "integer", "invalid-request",
])
def test_malformed_source_collections_are_refused_before_run_start(kind, monkeypatch):
    d = definition()
    policy = local_lei_policy(d)
    sources = {
        "empty": (), "multiple": d.sources * 2, "list": list(d.sources),
        "mapping": {0: d.sources[0]}, "none": None, "string": "not-a-source",
        "integer": 1, "invalid-request": (None,),
    }[kind]
    invalid = replace(d, sources=sources)
    def forbidden(*args, **kwargs):
        pytest.fail("malformed sources must be refused before asset IO or Run execution")
    monkeypatch.setattr(xml, "pinned_assets", forbidden)
    reason = "invalid_lei_source_or_resource_bindings"
    assert LEIExecution(invalid).preflight(policy) == (reason,)
    with pytest.raises(PreflightRefusal) as refused:
        run(invalid, policy_provider=lambda _: policy, cancelled=forbidden)
    assert refused.value.reasons == (reason,)
    assert refused.value.analytical_execution_started is False


def test_genuine_document_full_validation_six_selected_and_original_lineage(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("ordinary LEI execution must be offline")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    before = {p.name: p.read_bytes() for p in xml.ASSETS.iterdir() if p.is_file()}
    d = definition()
    r = execute(d)
    assert r.outcome == Outcome.SUCCESS and r.fulfilled
    assert tuple(s.work for s in r.steps) == ("preflight", "acquire", "validate", "extract", "admit", "compare", "present")
    validated = r.artifact("validate")
    assert validated.whole_document_xsd_valid and validated.records == 11
    assert validated.content_date == "2021-11-17T21:33:51Z"
    assert validated.schema_sha256 == xml.SCHEMA_HASH
    assert validated.dependency_sha256 == xml.DEPENDENCY_HASH
    batch = r.artifact("extract")
    assert len(batch.proposals) == 6 and not batch.rejected and len(batch.excluded) == 5
    claims = LEIExecution.claims(r.artifact)
    assert tuple(c.proposal.subject for c in claims) == analysis.SELECTED
    assert all(c.semantic_assessment.value == "not-performed" for c in claims)
    assert all(not d.eligible for d in r.artifact("compare")["strict"])
    assert r.artifact("compare")["interpretation"].comparisons == ()
    assert any("cross-snapshot comparison unavailable" in x for x in r.artifact("compare")["interpretation"].limitations)
    archive = before["official-samples.zip"]
    assert digest(archive) == xml.ARCHIVE_HASH
    with ZipFile(BytesIO(archive)) as z:
        assert z.read("XML/GoldenCopy_lei.xml") == ORIGINAL
    for c in claims:
        q = c.proposal
        loc = q.evidence.location
        assert ORIGINAL[loc.start:loc.end] == q.evidence.quotation
        assert q.evidence.quotation.startswith(b"<lei:LEIRecord ")
        assert q.processing_operation_id == step(r, "acquire").attempts[0].identity
        assert q.context.operation_id == step(r, "extract").attempts[0].identity
        assert c.admission.context.operation_id == step(r, "admit").attempts[0].identity
        payload = json.loads(q.value)
        assert digest(q.value.encode()) == q.production.field_mapping_sha256
        assert payload["original_sha256"] == xml.ORIGINAL_HASH
        def field_mapping(node):
            if node is None:
                return
            a, b = node["original_bytes"]
            assert loc.start <= a < b <= loc.end
            raw = ORIGINAL[a:b]
            assert raw.startswith(("<lei:" + node["element"]).encode())
            for child in node["children"]:
                field_mapping(child)
        for node in payload["fields"].values():
            field_mapping(node)
    assert r.usage.input_sources == 1 and r.usage.input_bytes == len(ORIGINAL)
    assert r.usage.extraction_requests == r.usage.comparison_requests == 1
    assert r.usage.adapter_invocations == 3
    assert r.usage.network_calls == r.usage.model_calls == r.usage.api_calls == 0
    assert r.usage.retained_bytes == len(r.journal_bytes()) <= 1024 * 1024
    assert max(len(encode(p)) for p in batch.proposals) <= 16384
    assert len(encode(batch)) <= d.xml_limits.proposal_bytes
    assert {p.name: p.read_bytes() for p in xml.ASSETS.iterdir() if p.is_file()} == before
    history = json.loads(render_json(r, policy=local_lei_policy(d)))
    assert history["definition"]["publication"] and history["policy_history"]
    assert all(s.attempts[0].context.operation_id == s.attempts[0].identity for s in r.steps)
    assert step(r, "extract").required_steps == (d.identity + "/validate",)
    assert step(r, "acquire").required_steps == (d.identity + "/preflight",)
    assert "admitted: 6" in render_text(r, policy=local_lei_policy(d))


def test_field_semantics_missing_optionals_qualifiers_and_distinct_dates():
    r = execute(definition())
    p = [json.loads(c.proposal.value) for c in LEIExecution.claims(r.artifact)]
    land = p[0]["fields"]
    assert [c["element"] for c in land["registration_authority"]["children"]] == ["RegistrationAuthorityID"]
    assert land["entity_expiration_date"] is None and land["other_names"] is None
    assert dict(land["legal_name"]["attributes"])["{" + xml.XML_NS + "}lang"] == "de"
    assert land["initial_registration_date"]["text"] != land["entity_creation_date"]["text"]
    un = p[2]["fields"]
    assert un["entity_status"]["text"] == "ACTIVE"
    assert un["registration_status"]["text"] == "LAPSED"
    other = p[1]["fields"]["other_names"]["children"][0]
    assert dict(other["attributes"])["type"] == "ALTERNATIVE_LANGUAGE_LEGAL_NAME"
    assert p[3]["fields"]["registration_authority"]["children"][1]["text"] == "C158455"
    assert p[4]["fields"]["registration_authority"]["children"][1]["text"] == "C163293"


@pytest.mark.parametrize("case,code", [
    ("malformed", "malformed_xml"), ("required-name", "invalid_xsd_structure"),
    ("required-status", "invalid_xsd_structure"), ("namespace", "unsupported_schema_version"),
    ("old-version-location", "unsupported_schema_version"), ("header-count", "header_record_count_mismatch"),
    ("encoding", "unsupported_encoding"), ("xml-version", "unsupported_xml_version"),
])
def test_global_input_failures_never_admit_records(tmp_path, case, code):
    if case == "malformed":
        data = ORIGINAL[:-50]
    elif case == "required-name":
        data = mutated(lambda r: records(r)[0].find("lei:Entity", NS).remove(records(r)[0].find("lei:Entity/lei:LegalName", NS)))
    elif case == "required-status":
        data = ORIGINAL.replace(b"<lei:EntityStatus>ACTIVE", b"<lei:EntityStatus>INVALID", 1)
    elif case == "namespace":
        data = ORIGINAL.replace(xml.NS.encode(), b"urn:unsupported:lei")
    elif case == "old-version-location":
        data = ORIGINAL.replace(b"<lei:LEIData ", (f'<lei:LEIData xsi:schemaLocation="{xml.NS} https://example.invalid/lei-cdf-2.1.xsd" ').encode(), 1)
    elif case == "header-count":
        data = ORIGINAL.replace(b"<lei:RecordCount>11", b"<lei:RecordCount>12")
    elif case == "encoding":
        data = ORIGINAL.replace(b'encoding="UTF-8"', b'encoding="ISO-8859-1"', 1)
    else:
        data = ORIGINAL.replace(b'version="1.0"', b'version="1.1"', 1)
    d = variant(tmp_path, data)
    r = execute(d)
    assert r.outcome == Outcome.FAILED and not r.fulfilled
    assert step(r, "validate").reason == code
    assert r.artifact("validate") == {"failure": code}
    assert not LEIExecution.claims(r.artifact)
    assert not step(r, "extract").attempts and r.artifact("extract") is None
    assert not step(r, "admit").attempts
    assert "controlled synthetic negative variant" in render_text(r, policy=local_lei_policy(d))


@pytest.mark.parametrize("payload", [
    b'<!DOCTYPE x [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>',
    b'<!DOCTYPE x SYSTEM "https://example.invalid/private.dtd">',
    b'<!DOCTYPE x [<!ENTITY a "expanded"><!ENTITY b "&a;&a;&a;">]>',
])
def test_dtd_and_external_entities_rejected_before_resolution(tmp_path, monkeypatch, payload):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("external XML access"))
    data = ORIGINAL.replace(b"?><lei:LEIData", b"?>" + payload + b"<lei:LEIData", 1)
    r = execute(variant(tmp_path, data))
    assert step(r, "validate").reason == "dtd_or_entity_forbidden"
    assert not LEIExecution.claims(r.artifact)
    assert "root:" not in r.journal_bytes().decode()


def test_xinclude_is_not_executed(tmp_path):
    data = ORIGINAL.replace(b"<lei:Entity>", b'<lei:Entity><xi:include xmlns:xi="http://www.w3.org/2001/XInclude" href="file:///etc/passwd"/>', 1)
    r = execute(variant(tmp_path, data))
    assert step(r, "validate").reason == "xinclude_forbidden"
    assert not LEIExecution.claims(r.artifact)


@pytest.mark.parametrize("url", ["file:///etc/passwd", "https://example.invalid/schema.xsd"])
def test_source_schema_locations_cannot_load_files_or_network(tmp_path, monkeypatch, url):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("schema network resolution"))
    data = ORIGINAL.replace(b"<lei:LEIData ", (f'<lei:LEIData xsi:schemaLocation="{xml.NS} {url}" ').encode(), 1)
    r = execute(variant(tmp_path, data))
    assert step(r, "validate").reason == "unsupported_schema_version"
    with pytest.raises(xml.XMLFailure, match=".*"):
        xml._PinnedImport(b"not consulted").resolve(url, None, None)


def test_cancellation_inside_xml_validation_retains_no_successful_validation(monkeypatch):
    real = xml._locations
    cancelled = False
    def cancel_during_parse(data, limits, checkpoint):
        calls = 0
        def check():
            nonlocal calls, cancelled
            calls += 1
            if calls == 20: cancelled = True
            checkpoint()
        return real(data, limits, check)
    monkeypatch.setattr(xml, "_locations", cancel_during_parse)
    r = execute(definition(), cancelled=lambda: cancelled)
    assert r.outcome == Outcome.CANCELLED
    assert r.artifact("acquire").original == ORIGINAL
    assert r.artifact("validate") is None and not LEIExecution.claims(r.artifact)
    assert step(r, "validate").attempts[0].outcome == "CANCELLED"


def test_parser_library_exception_details_do_not_escape(monkeypatch):
    def faulty(*args, **kw):
        raise etree.XMLSchemaValidateError("protected-source-diagnostic")
    monkeypatch.setattr(xml, "validate", faulty)
    r = execute(definition())
    assert step(r, "validate").reason == "xml_processing_contract_failed"
    assert "protected-source-diagnostic" not in r.journal_bytes().decode()


@pytest.mark.parametrize("kind,code", [("oversized", "input_byte_limit"), ("depth", "nesting_limit"),
    ("records", "record_limit"), ("elements", "element_limit"), ("expanded", "expanded_content_limit")])
def test_xml_profile_resource_limits_are_enforced(tmp_path, kind, code):
    limits = xml.XMLLimits()
    data = ORIGINAL
    if kind == "oversized":
        data += b" " * 65536
    elif kind == "depth":
        data = ORIGINAL.replace(b"<lei:Entity>", b"<lei:Entity>" + b"<x>" * 40 + b"</x>" * 40, 1)
    elif kind == "records":
        limits = replace(limits, records=10)
    elif kind == "elements":
        limits = replace(limits, elements=10)
    else:
        limits = replace(limits, expanded_bytes=50)
    r = execute(variant(tmp_path, data, xml_limits=limits))
    assert r.outcome == Outcome.BUDGET_EXHAUSTED and not r.fulfilled
    assert code in r.violations and not LEIExecution.claims(r.artifact)
    assert r.usage.retained_bytes <= 1024 * 1024


@pytest.mark.parametrize("namespace", ["urn:tiny", "urn:" + "n" * 4096])
def test_large_location_mapping_stops_before_oversized_history_is_retained(tmp_path, namespace):
    def many_nodes(root):
        ext = records(root)[6].find("lei:Extension", NS)
        group = etree.SubElement(ext, "{" + namespace + "}group", nsmap={"p": namespace})
        for _ in range(3000):
            etree.SubElement(group, "{" + namespace + "}x")
    data = mutated(many_nodes)
    assert len(data) < 65536
    r = execute(variant(tmp_path, data))
    assert r.outcome == Outcome.BUDGET_EXHAUSTED and not r.fulfilled
    assert "location_mapping_limit" in r.violations
    assert r.usage.retained_bytes <= r.definition.limits.retained_bytes
    assert r.artifact("validate") is None and not LEIExecution.claims(r.artifact)


def test_actual_oversized_validation_output_is_not_retained(monkeypatch):
    validate = xml.validate
    def oversized(*args, **kwargs):
        return replace(validate(*args, **kwargs), limitations=("x" * 1024 * 1024,))
    monkeypatch.setattr(xml, "validate", oversized)
    r = execute(definition())
    assert r.outcome == Outcome.BUDGET_EXHAUSTED and not r.fulfilled
    assert "LEI output cannot fit retained-data budget" in r.violations
    assert r.usage.retained_bytes <= r.definition.limits.retained_bytes
    assert r.artifact("validate") is None and not LEIExecution.claims(r.artifact)


@pytest.mark.parametrize("name,value", [("input_bytes", 65537), ("records", 21), ("depth", 33),
    ("elements", 10001), ("expanded_bytes", 65537), ("mapping_bytes", 262145),
    ("seconds", 11), ("proposal_bytes", 65537)])
def test_xml_limits_cannot_be_widened(name, value):
    with pytest.raises(PreflightRefusal):
        execute(definition(xml_limits=replace(xml.XMLLimits(), **{name: value})))
    assert Limits().source_bytes == local_sources.MAX_SOURCE_BYTES == 16384


@pytest.mark.parametrize("error,code", [(FileNotFoundError, "missing_source"),
    (PermissionError, "inaccessible_source"), (OSError, "source_io_unavailable")])
def test_missing_and_inaccessible_inputs_keep_safe_actual_failure(error, code):
    def reader(path, limit):
        raise error("protected-content-and-unsafe-error-details")
    d = definition(reader=reader)
    r = execute(d, reader=reader)
    assert step(r, "acquire").reason == code and not LEIExecution.claims(r.artifact)
    assert "protected-content" not in r.journal_bytes().decode()


def test_source_hash_mismatch_and_path_traversal_fail_closed(tmp_path):
    (tmp_path / "GoldenCopy_lei.xml").write_bytes(ORIGINAL + b" ")
    r = execute(definition(root=tmp_path))
    assert step(r, "acquire").reason == "source_version_mismatch"
    (tmp_path / "GoldenCopy_lei.xml").unlink()
    (tmp_path / "GoldenCopy_lei.xml").symlink_to(xml.ASSETS / "GoldenCopy_lei.xml")
    r = execute(definition(root=tmp_path))
    assert step(r, "acquire").reason == "source_path_not_permitted"
    d = definition()
    with pytest.raises(PreflightRefusal):
        execute(replace(d, sources=(replace(d.sources[0], path=tmp_path / "../outside.xml"),)))


def test_wrong_format_and_changed_pinned_schema_refused(tmp_path, monkeypatch):
    d = definition()
    with pytest.raises(PreflightRefusal):
        execute(replace(d, format_version="LEI-CDF 2.1"))
    for name in ("lei-cdf-3.1.xsd", "xml.xsd", "official-samples.zip"):
        (tmp_path / name).write_bytes((xml.ASSETS / name).read_bytes())
    (tmp_path / "lei-cdf-3.1.xsd").write_bytes(b"changed schema")
    monkeypatch.setattr(xml, "ASSETS", tmp_path)
    # Keep the already bound definition: no manifest fallback or network repair.
    with pytest.raises(PreflightRefusal):
        execute(d)


@pytest.mark.parametrize("kind", ["same", "conflicting"])
def test_duplicate_or_conflicting_records_reject_all_duplicates_keep_independent_records(tmp_path, kind):
    def duplicate(root):
        copy = deepcopy(records(root)[0])
        if kind == "conflicting":
            copy.find("lei:Entity/lei:LegalName", NS).text = "Explicit synthetic conflicting name"
        records(root).append(copy)
        root.find("lei:LEIHeader/lei:RecordCount", NS).text = "12"
    r = execute(variant(tmp_path, mutated(duplicate)))
    assert r.outcome == Outcome.PARTIAL_SUCCESS and not r.fulfilled
    assert len(LEIExecution.claims(r.artifact)) == 5
    assert len(r.artifact("extract").rejected) == 2
    assert {g.reason for g in r.artifact("extract").rejected} == {"duplicate_or_conflicting_lei"}
    assert all(c.proposal.subject != analysis.SELECTED[0] for c in LEIExecution.claims(r.artifact))
    assert r.artifact("compare")["interpretation"]
    assert any("selected record input gaps" in l for l in r.artifact("compare")["interpretation"].limitations)


def test_unsupported_optional_extension_is_record_failure_after_complete_xsd(tmp_path):
    def add(root):
        etree.SubElement(records(root)[0].find("lei:Extension", NS), "{urn:unsupported:test}Unassessed").text = "uninterpreted"
    r = execute(variant(tmp_path, mutated(add)))
    assert r.artifact("validate").whole_document_xsd_valid
    assert r.outcome == Outcome.PARTIAL_SUCCESS and len(LEIExecution.claims(r.artifact)) == 5
    assert r.artifact("extract").rejected[0].reason == "unsupported_optional_extension"


def test_supported_registration_alternative_and_absent_optional_date(tmp_path):
    def change(root):
        entity = records(root)[0].find("lei:Entity", NS)
        authority = entity.find("lei:RegistrationAuthority", NS)
        etree.SubElement(authority, "{" + xml.NS + "}OtherRegistrationAuthorityID").text = "synthetic authority qualifier"
        entity.remove(entity.find("lei:EntityCreationDate", NS))
    r = execute(variant(tmp_path, mutated(change)))
    assert r.fulfilled
    fields = json.loads(LEIExecution.claims(r.artifact)[0].proposal.value)["fields"]
    assert fields["entity_creation_date"] is None
    assert fields["registration_authority"]["children"][1]["element"] == "OtherRegistrationAuthorityID"
    assert fields["registration_authority"]["children"][1]["text"] == "synthetic authority qualifier"


@pytest.mark.parametrize("boundary,component,operation", [
    ("acquire", xml.COMPONENT, Operation.READ), ("validate", xml.COMPONENT, Operation.PROCESS),
    ("extract", analysis.PRODUCER, Operation.PROPOSE), ("admit", admission.COMPONENT, Operation.ADMIT),
    ("compare", analysis.CONSUMER, Operation.CONSUME), ("compare", analysis.CONSUMER, Operation.COMBINE),
    ("compare", analysis.PACK, Operation.REFERENCE),
])
def test_current_authority_is_rechecked_at_actual_boundary(boundary, component, operation):
    d = definition()
    p = local_lei_policy(d)
    denied = deny(p, component, operation)
    with pytest.raises(PreflightRefusal):
        execute(d, lambda _: denied)
    r = execute(definition(), lambda b: denied if b == boundary else p)
    assert not r.fulfilled and step(r, boundary).status in {"FAILED", "BLOCKED"}
    assert r.artifact("compare") is None or r.artifact("compare").get("interpretation") is None
    assert r.usage.network_calls == 0


@pytest.mark.parametrize("kind", ["consumer", "pack", "source", "purpose", "presentation", "retention", "authority"])
def test_current_text_json_disclosure_withholds_source_and_metadata(kind):
    d = definition()
    p = local_lei_policy(d)
    r = execute(d)
    if kind == "consumer": p = deny(p, analysis.CONSUMER, Operation.CONSUME)
    elif kind == "pack": p = deny(p, analysis.PACK, Operation.REFERENCE)
    elif kind == "source": p = replace(p, restrictions=(replace(p.restrictions[0], allowed_operations=frozenset()),))
    elif kind == "purpose": p = replace(p, authorization=replace(p.authorization, purpose="another purpose"))
    elif kind == "presentation": p = replace(p, present_locally=False)
    elif kind == "retention": p = replace(p, retain_provenance=False)
    else: p = replace(p, authorization=None)
    assert render_text(r, policy=p) == WITHHELD
    text = render_json(r, policy=p)
    assert "withheld" in text
    assert not any(s in text for s in (analysis.SELECTED[0], "Hessen", d.identity, d.actor, xml.ORIGINAL_HASH))


def test_core_admission_is_separate_and_independent_valid_records_continue(monkeypatch):
    real = admission.evaluate_admission
    seen = []
    def refuse(proposal, **kwargs):
        seen.append(proposal)
        result = real(proposal, **kwargs)
        assert not isinstance(proposal, AdmittedClaim)
        if proposal.subject == analysis.SELECTED[0]:
            return replace(result, claim=None, validation=replace(result.validation, reasons=("controlled Core refusal",)))
        return result
    monkeypatch.setattr(admission, "evaluate_admission", refuse)
    r = execute(definition())
    assert len(seen) == 6 and len(LEIExecution.claims(r.artifact)) == 5
    assert r.outcome == Outcome.PARTIAL_SUCCESS and not r.fulfilled
    assert r.artifact("compare")["interpretation"]
    assert "controlled Core refusal" in render_text(r, policy=local_lei_policy(r.definition))


@pytest.mark.parametrize("fault,reason", [
    ("exception", "core_record_execution_failure"),
    ("wrong-type", "invalid_core_record_output"),
    ("oversized", "core_record_output_limit"),
])
def test_core_record_faults_keep_safe_gaps_and_independent_outputs(monkeypatch, fault, reason):
    real = admission.evaluate_admission
    protected = "protected-core-fault-payload"
    def faulty(proposal, **kwargs):
        if proposal.subject != analysis.SELECTED[0]:
            return real(proposal, **kwargs)
        if fault == "exception":
            raise ValueError(protected)
        if fault == "wrong-type":
            return {"unexpected": protected}
        decision = real(proposal, **kwargs)
        return replace(decision, validation=replace(decision.validation,
                       limitations=(protected + "x" * 16384,)))
    monkeypatch.setattr(admission, "evaluate_admission", faulty)
    d = definition()
    r = execute(d)
    assert r.outcome == Outcome.PARTIAL_SUCCESS and not r.fulfilled
    assert tuple(c.proposal.subject for c in LEIExecution.claims(r.artifact)) == analysis.SELECTED[1:]
    gap = r.artifact("admit/" + analysis.SELECTED[0])
    assert gap == analysis.RecordGap(None, analysis.SELECTED[0], reason)
    index = r.artifact("admit")
    failure_ref = d.identity + "/admit/" + analysis.SELECTED[0]
    assert index["failure_refs"] == (failure_ref,) and len(index["decision_refs"]) == 5
    admit = step(r, "admit")
    assert admit.status == "SUCCESS" and admit.reason == "record_admission_failures_retained"
    assert len(admit.attempts) == 1
    attempt = admit.attempts[0]
    assert attempt.output_refs == (failure_ref,) + index["decision_refs"] + (d.identity + "/admit",)
    outputs = tuple(a for a in r.artifacts if a.identity in attempt.output_refs)
    assert len(outputs) == 7 and all(a.producing_attempt == attempt.identity for a in outputs)
    assert protected not in r.journal_bytes().decode()
    assert r.artifact("compare")["interpretation"]


@pytest.mark.parametrize("kind", ["value", "context", "producer", "location", "type"])
def test_malformed_producer_output_cannot_skip_runtime_or_core(kind, monkeypatch):
    real = analysis.propose
    def corrupt(*args, **kw):
        b = real(*args, **kw)
        if kind == "type": return {"success": True}
        q = b.proposals[0]
        if kind == "value": q = replace(q, value='{"invented":true}')
        elif kind == "context": q = replace(q, context=replace(q.context, operation_id="fabricated"))
        elif kind == "producer": q = replace(q, production=replace(q.production, mode="AI-verified"))
        else: q = replace(q, evidence=replace(q.evidence, location=replace(q.evidence.location, end=1)))
        return replace(b, proposals=(q,) + b.proposals[1:])
    monkeypatch.setattr(analysis, "propose", corrupt)
    r = execute(definition())
    assert step(r, "extract").status == "FAILED" and not step(r, "admit").attempts
    assert not LEIExecution.claims(r.artifact)


@pytest.mark.parametrize("kind", ["claims", "fields", "limits", "context", "size"])
def test_malformed_analytical_output_is_refused(kind, monkeypatch):
    real = analysis.inspect
    def corrupt(*args, **kw):
        result = real(*args, **kw)
        if kind == "claims": return replace(result, claim_ids=())
        if kind == "fields": return replace(result, records=())
        if kind == "limits": return replace(result, limitations=())
        if kind == "context": return replace(result, context=replace(result.context, operation_id="fabricated"))
        return replace(result, identity="x" * 17000)
    monkeypatch.setattr(analysis, "inspect", corrupt)
    r = execute(definition())
    assert step(r, "compare").status == "FAILED" and not r.fulfilled
    assert r.artifact("compare")["interpretation"] is None
    assert len(LEIExecution.claims(r.artifact)) == 6


@pytest.mark.parametrize("limit", [Limits(adapter_invocations=2), Limits(extraction_requests=0),
                                     Limits(comparison_requests=0), Limits(retained_bytes=128 * 1024)])
def test_existing_run_budgets_are_shared_and_never_multiplied(limit):
    r = execute(definition(limits=limit))
    assert r.outcome == Outcome.BUDGET_EXHAUSTED and not r.fulfilled
    assert r.usage.adapter_invocations <= limit.adapter_invocations
    assert r.usage.extraction_requests <= limit.extraction_requests
    assert r.usage.comparison_requests <= limit.comparison_requests
    assert r.usage.retained_bytes <= limit.retained_bytes


def test_real_wall_deadline_interrupts_processing_and_cancellation_keeps_prior_work():
    def slow(path, maximum):
        time.sleep(2)
        return ORIGINAL
    d = definition(reader=slow, xml_limits=xml.XMLLimits(seconds=0.1))
    start = time.monotonic()
    r = execute(d, reader=slow)
    assert time.monotonic() - start < 1
    assert r.outcome == Outcome.BUDGET_EXHAUSTED and not r.fulfilled
    assert not LEIExecution.claims(r.artifact)
    assert not any(signal.getitimer(signal.ITIMER_REAL))
    d = definition()
    p = local_lei_policy(d)
    cancel = False
    def policy(boundary):
        nonlocal cancel
        if boundary == "compare": cancel = True
        return p
    r = execute(d, policy, cancelled=lambda: cancel)
    assert r.outcome == Outcome.CANCELLED and not r.fulfilled
    assert len(LEIExecution.claims(r.artifact)) == 6
    assert r.artifact("compare") is None
    r = execute(definition(), cancelled=lambda: True)
    assert r.outcome == Outcome.CANCELLED and all(not s.attempts for s in r.steps)


def test_retry_preserves_attempts_current_authority_and_one_shared_budget(monkeypatch):
    real = analysis.inspect
    count = 0
    def once(*a, **kw):
        nonlocal count
        count += 1
        if count == 1: raise RetryableError("unsafe-retry-payload")
        return real(*a, **kw)
    monkeypatch.setattr(analysis, "inspect", once)
    r = execute(definition())
    assert r.fulfilled and len(step(r, "compare").attempts) == 2
    assert r.usage.adapter_invocations == 4 and r.usage.comparison_requests == 1
    assert step(r, "compare").attempts[0].task_fingerprint == step(r, "compare").attempts[1].task_fingerprint
    assert "unsafe-retry-payload" not in r.journal_bytes().decode()


def test_cancellation_mid_admission_preserves_completed_core_outputs(monkeypatch):
    real = admission.evaluate_admission
    completed = 0
    def cancel_after_two(*args, **kw):
        nonlocal completed
        decision = real(*args, **kw)
        completed += 1
        return decision
    monkeypatch.setattr(admission, "evaluate_admission", cancel_after_two)
    r = execute(definition(), cancelled=lambda: completed >= 2)
    assert r.outcome == Outcome.CANCELLED and not r.fulfilled
    assert len(LEIExecution.claims(r.artifact)) == 2
    assert r.artifact("admit") is None
    assert len(step(r, "admit").attempts[0].output_refs) == 2
    assert step(r, "admit").attempts[0].outcome == "CANCELLED"
    assert all(a.producing_attempt == step(r, "admit").attempts[0].identity
               for a in r.artifacts if "/admit/" in a.identity)
    assert not step(r, "compare").attempts


def test_new_linked_run_preserves_history_and_changes_processing_version():
    d = definition()
    r = execute(d)
    original = r.journal_bytes()
    new = renew_lei_run(d, reason="narrow the explicit XML profile", xml_limits=xml.XMLLimits(seconds=5))
    assert new.identity != d.identity and new.prior_run == d.identity
    assert new.fingerprint != d.fingerprint and execute(new).fulfilled
    assert r.journal_bytes() == original
    with pytest.raises(PreflightRefusal): execute(d)
    with pytest.raises(ValueError): renew_lei_run(d, reason=" ")


def test_same_lei_comparison_preserves_field_meanings_dates_and_qualifiers():
    r = execute(definition())
    left = json.loads(LEIExecution.claims(r.artifact)[0].proposal.value)
    right = deepcopy(left)
    right["content_date"] = "2022-01-01T00:00:00Z"
    right["fields"]["legal_name"]["text"] = "explicit synthetic later name"
    result = analysis.compare_fields(left, right)
    assert dict(result["fields"])["legal_name"] == "different-values-across-content-dates-possible-legitimate-change"
    assert dict(result["fields"])["entity_status"] == "matching-values"
    assert dict(result["fields"])["entity_expiration_date"] == "optional-data-unavailable"
    right["fields"]["legal_name"]["attributes"] = [["{" + xml.XML_NS + "}lang", "en"]]
    assert dict(analysis.compare_fields(left, right)["fields"])["legal_name"] == "different-language-qualifiers-not-compared"
    right["lei"] = analysis.SELECTED[1]
    assert analysis.compare_fields(left, right)["kind"] == "different-LEIs-not-compared"
    right = deepcopy(left)
    right["fields"]["legal_name"]["text"] = left["fields"]["legal_name"]["text"].replace(" ", "\u00a0")
    assert dict(analysis.compare_fields(left, right)["fields"])["legal_name"] == "different-values-at-same-content-date"


def test_installed_cli_genuine_text_json_and_explicit_actor(tmp_path):
    cmd = [sys.executable, "-m", "open_intelligence", "analyze-lei", "--actor", "installed-lei-test"]
    result = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0 and "records inspected: 11; selected: 6; admitted: 6" in result.stdout
    assert "Land Hessen" in result.stdout and "registration status: LAPSED" in result.stdout
    data = subprocess.run(cmd + ["--json"], cwd=tmp_path, capture_output=True, text=True)
    assert data.returncode == 0 and json.loads(data.stdout)["fulfilled"] is True
    absent = subprocess.run(cmd[:-2], cwd=tmp_path, capture_output=True, text=True)
    assert absent.returncode == 2 and "requires --actor" in absent.stderr
