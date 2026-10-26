"""SEC Schedule 13D signature roles (``analysis.sec_role``), as used by the graph importer.

Ported from the removed runtime-profile tests: the extractor-level checks (exact
original byte evidence, source-derived values, fail-closed refusal of unsupported,
contradictory, malicious and oversized input) are kept; the demonstration Runtime,
Core admission and its test authorizations no longer exist.
"""

from html import escape
from pathlib import Path
from types import SimpleNamespace

import pytest

from open_intelligence.analysis import sec_role as analysis
from open_intelligence.core.foundation import SourceIdentity, SourceVersion, digest

REAL = Path(__file__).resolve().parents[1] / "fixtures/inv-001/verified-acquisition/SEC.body"
SHA = "8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f"


def document(entity="Example & Partners Ltd.", signer="Éva Example", role="Chair", date="03/04/2024"):
    entity, signer, role = map(escape, (entity, signer, role))
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<edgarSubmission xmlns="{analysis.NS}"><headerData><submissionType>SCHEDULE 13D</submissionType>
<filerInfo><filer><filerCredentials><cik>0001234567</cik></filerCredentials></filer><liveTestFlag>LIVE</liveTestFlag></filerInfo></headerData>
<formData><coverPageHeader><dateOfEvent>{date}</dateOfEvent></coverPageHeader><reportingPersons>
<reportingPersonInfo><reportingPersonCIK>0001234567</reportingPersonCIK><reportingPersonName>{entity}</reportingPersonName>
<typeOfReportingPerson>CO</typeOfReportingPerson></reportingPersonInfo></reportingPersons>
<items1To7><item2><principalJob>The principal occupation of {signer} is to serve as {role} of {entity}</principalJob></item2></items1To7>
<signatureInfo><signaturePerson><signatureReportingPerson>{entity}</signatureReportingPerson><signatureDetails>
<signature>/s/ {signer}</signature><title>Name: {signer}, Title: {role}</title><date>{date}</date>
</signatureDetails></signaturePerson></signatureInfo></formData></edgarSubmission>'''.encode()


def processing(body):
    version = SourceVersion(SourceIdentity("test-sec-original"), digest(body), len(body))
    return SimpleNamespace(complete=True, captured=SimpleNamespace(original=body, version=version))


def roles(body, scope="first"):
    return analysis.interpret_roles(processing(body), role_scope=scope)


def refused(body, scope="first"):
    with pytest.raises(analysis.xml.XMLFailure) as error:
        roles(body, scope)
    return error.value.code


def second(body, before, after):
    start = body.index(b"<signaturePerson>", body.index(b"</signaturePerson>"))
    end = body.index(b"</signaturePerson>", start) + len(b"</signaturePerson>")
    assert before in body[start:end]
    return body[:start] + body[start:end].replace(before, after) + body[end:]


# -- real original ---------------------------------------------------------------------

def test_real_original_two_roles_with_exact_source_bytes():
    body = REAL.read_bytes()
    assert len(body) == 14450 and digest(body) == SHA
    first, second_role = roles(body, "first-two")
    expected = [("Tether Holdings, S.A. de C.V.", "President", (13351, 13697)),
                ("Tether Investments, S.A. de C.V.", "Sole Administrator", (13704, 14062))]
    for role, (entity, designation, span) in zip((first, second_role), expected, strict=True):
        assert (role.signer, role.entity, role.role, role.as_of) == ("Giancarlo Devasini", entity, designation,
                                                                     "2025-02-07")
        assert (role.location.start, role.location.end) == span and role.location.version.sha256 == SHA
        assert body[slice(*span)].startswith(b"<signaturePerson>")
    assert (second_role.reporting_persons_location.start, second_role.reporting_persons_location.end) == (5331, 5720)
    assert second_role.occupation_location is None
    (only,) = roles(body, "first")  # the first-role scope never emits more
    assert only.role == "President"


def test_relocated_unicode_names_and_dates_are_source_derived():
    body = REAL.read_bytes().replace(b"Giancarlo Devasini", "Zoë Another".encode())
    body = body.replace(b"Tether Holdings, S.A. de C.V.", b"First Example Ltd.")
    body = body.replace(b"Tether Investments, S.A. de C.V.", b"Second Example Ltd.")
    body = body.replace(b"02/07/2025", b"11/12/2023").replace(b"Title: President", b"Title: Secretary")
    body = body.replace(b"serve as President", b"serve as Secretary")
    first, second_role = roles(body, "first-two")
    assert (first.signer, first.role, first.as_of) == ("Zoë Another", "Secretary", "2023-11-12")
    assert second_role.entity == "Second Example Ltd."
    for role in (first, second_role):
        assert body[role.location.start:role.location.end].startswith(b"<signaturePerson>")


def test_synthetic_document_escapes_and_relocated_bytes():
    body = document(entity="Other Company Ltd.", signer="Zoë Another", role="Secretary", date="11/12/2023")
    body = body.replace(b"<signatureInfo>", b"<!-- different leading bytes -->\n<signatureInfo>")
    (role,) = roles(body)
    assert (role.entity, role.signer, role.role, role.as_of) == ("Other Company Ltd.", "Zoë Another", "Secretary",
                                                                 "2023-11-12")
    assert body[role.location.start:role.location.start + 17] == b"<signaturePerson>"
    (escaped,) = roles(document())
    assert escaped.entity == "Example & Partners Ltd." and b"&amp;" in document()[escaped.location.start:escaped.location.end]


# -- fail closed -----------------------------------------------------------------------

@pytest.mark.parametrize("change,code", [
    (lambda b: b.replace(b"Title: Chair", b"Title: President"), "inconsistent_or_unsupported_occupation"),
    (lambda b: b.replace(b"/s/ ", b"/s/ Wrong "), "inconsistent_signer"),
    (lambda b: b.replace(b"<date>03/04/2024", b"<date>03/05/2024"), "unsupported_event_signature_date_difference"),
    (lambda b: b.replace(b"<date>03/04/2024", b"<date>99/99/2024"), "invalid_signature_date"),
    (lambda b: b.replace(b"<cik>0001234567", b"<cik>0000000001"), "inconsistent_filer_identity"),
    (lambda b: b.replace(b"<typeOfReportingPerson>CO", b"<typeOfReportingPerson>IN"), "first_reporter_not_corporate"),
    (lambda b: b.replace(b"</title>", b"</title><title>Conflicting second role</title>"), "unsupported_signature_context"),
    (lambda b: b.replace(b"<principalJob>", b"<principalJob>Contradiction. The principal occupation of Other is to serve as Other. "),
     "inconsistent_or_unsupported_occupation"),
    (lambda b: b.replace(b"<principalJob>", b"<principalJob>\xc3\x89va Example is not Chair. "),
     "inconsistent_or_unsupported_occupation"),
    (lambda b: b.replace(b"</edgarSubmission>", b""), "malformed_xml"),
    (lambda b: b.replace(b"SCHEDULE 13D", b"SCHEDULE 13D/A"), "unsupported_sec_submission_type"),
    (lambda b: b.replace(analysis.NS.encode(), b"https://unsupported.invalid"), "unsupported_sec_representation"),
    (lambda b: b.replace(b'encoding="UTF-8"', b'encoding="ISO-8859-1"'), "unsupported_encoding"),
    (lambda b: b.replace(b'version="1.0"', b'version="1.1"'), "unsupported_xml_version"),
])
def test_unsupported_or_contradictory_input_yields_no_role(change, code):
    assert refused(change(document())) == code


@pytest.mark.parametrize("before,after,code", [
    (b"/s/ Giancarlo Devasini", b"/s/ Wrong Signer", "inconsistent_signer"),
    (b"Name: Giancarlo Devasini", b"Name: Wrong Signer", "inconsistent_signer"),
    (b"Tether Investments, S.A. de C.V.", b"Other Corporation", "inconsistent_joint_reporting_identity"),
    (b"Tether Investments, S.A. de C.V.", b"Tether Holdings, S.A. de C.V.", "ambiguous_reporting_entity"),
    (b"Sole Administrator", b"President", "unsupported_second_role_designation"),
    (b"Sole Administrator", b"not Sole Administrator", "unsupported_second_role_designation"),
    (b"Sole Administrator", b"Former Sole Administrator", "unsupported_second_role_designation"),
    (b"Sole Administrator", b"Sole Administrator unless disputed", "unsupported_second_role_designation"),
    (b"<signaturePerson>", b"<signaturePerson>Signature withdrawn.", "unsupported_signature_context"),
    (b"<signaturePerson>", b'<signaturePerson status="void">', "unsupported_signature_context"),
    (b"<signatureDetails>", b"<signatureDetails><!-- signature void -->", "unsupported_signature_context"),
    (b"<signatureDetails>", b"<signatureDetails><commentText>Signature withdrawn</commentText>",
     "unsupported_signature_context"),
    (b"<title>", b'<title status="qualified">', "missing_or_ambiguous_sec_field"),
    (b"</signatureDetails>", b"</signatureDetails><signatureDetails/>", "unsupported_signature_context"),
    (b"</title>", b"</title><title>Conflicting role</title>", "unsupported_signature_context"),
    (b"<date>02/07/2025", b"<date>02/08/2025", "inconsistent_joint_signature_date"),
    (b"<date>02/07/2025", b"<date>99/99/2025", "inconsistent_joint_signature_date"),
])
def test_second_signature_corruption_yields_no_roles(before, after, code):
    assert refused(second(REAL.read_bytes(), before, after), "first-two") == code


@pytest.mark.parametrize("change,code", [
    (lambda b: b.replace(b"This statement is being filed by", b"This statement is not being filed by"),
     "inconsistent_or_unsupported_joint_context"),
    (lambda b: b.replace(b"</filingPersonName>", b" The second signature is void.</filingPersonName>"),
     "inconsistent_or_unsupported_joint_context"),
    (lambda b: b.replace(b"<filingPersonName>", b"<filingPersonName>It is false that "),
     "inconsistent_or_unsupported_joint_context"),
    (lambda b: b.replace(b"</filingPersonName>", b"</filingPersonName><filingPersonName>Other</filingPersonName>"),
     "missing_or_ambiguous_sec_field"),
    (lambda b: b.replace(b"<signatureInfo>", b"<signatureInfo>Signatures withdrawn."), "unsupported_signature_context"),
    (lambda b: b.replace(b"<signatureInfo>", b'<signatureInfo notice="void">'), "unsupported_signature_context"),
    (lambda b: b.replace(b"<title>Giancarlo Devasini, individually", b"<title>Wrong Signer, individually"),
     "inconsistent_signer"),
    (lambda b: b.replace(b"<title>Giancarlo Devasini, individually", b"<title>Giancarlo Devasini, not individually"),
     "inconsistent_signer"),
    (lambda b: b.replace(b"<reportingPersonCIK>0002049832", b"<reportingPersonCIK>0002025889"),
     "inconsistent_joint_reporting_identity"),
    (lambda b: b.replace(b"<reportingPersonCIK>0002049832", b"<reportingPersonCIK>bad"),
     "inconsistent_joint_reporting_identity"),
    (lambda b: b.replace(b"<typeOfReportingPerson>CO", b"<typeOfReportingPerson>IN"), "first_reporter_not_corporate"),
    (lambda b: b.replace(b"<typeOfReportingPerson>IN", b"<typeOfReportingPerson>CO"),
     "inconsistent_joint_reporting_identity"),
    (lambda b: b.replace(b"The principal occupation of", b"It is false that The principal occupation of"),
     "inconsistent_or_unsupported_occupation"),
    (lambda b: b.replace(b"<liveTestFlag>LIVE", b"<liveTestFlag>TEST"), "unsupported_sec_submission_status"),
])
def test_joint_reporting_context_fails_closed(change, code):
    assert refused(change(REAL.read_bytes()), "first-two") == code


@pytest.mark.parametrize("ordinal", [1, 2, 3])
def test_duplicate_signature_is_refused(ordinal):
    body = REAL.read_bytes()
    blocks = body.split(b"<signaturePerson>")
    block = b"<signaturePerson>" + blocks[ordinal].split(b"</signaturePerson>")[0] + b"</signaturePerson>"
    assert refused(body.replace(b"</signatureInfo>", block + b"</signatureInfo>"), "first-two") == \
        "ambiguous_reporting_entity"


def test_second_reporter_must_be_corporate_and_individual_signature_required():
    body = REAL.read_bytes()
    start = body.index(b"<reportingPersonInfo>", body.index(b"</reportingPersonInfo>"))
    changed = body[:start] + body[start:].replace(b"<typeOfReportingPerson>CO", b"<typeOfReportingPerson>IN", 1)
    assert refused(changed, "first-two") == "inconsistent_joint_reporting_identity"
    start = body.index(b"<signaturePerson>", body.index(b"</signaturePerson>", body.index(b"</signaturePerson>") + 1))
    end = body.index(b"</signaturePerson>", start) + len(b"</signaturePerson>")
    assert refused(body[:start] + body[end:], "first-two") == "unsupported_second_role_structure"


@pytest.mark.parametrize("prefix", [
    b'<!DOCTYPE edgarSubmission [<!ENTITY x "malicious">]>',
    b'<!DOCTYPE edgarSubmission SYSTEM "https://unit.invalid/external.dtd">',
    b'<!DOCTYPE edgarSubmission [<!ENTITY x SYSTEM "file:///forbidden/canary">]>',
])
def test_dtd_and_entity_refused_before_lxml(monkeypatch, prefix):
    monkeypatch.setattr(analysis.etree, "fromstring", lambda *a, **k: pytest.fail("libxml invoked on a declaration"))
    for body, scope in ((document(), "first"), (REAL.read_bytes(), "first-two")):
        changed = body.replace(b"<edgarSubmission", prefix + b"<edgarSubmission", 1)
        assert refused(changed, scope) == "dtd_or_entity_forbidden"


@pytest.mark.parametrize("insert,code", [
    (b'<?xml-stylesheet href="https://unit.invalid/style.xsl"?>', "unsupported_sec_representation"),
    (b'<xi:include xmlns:xi="http://www.w3.org/2001/XInclude" href="file:///canary"/>', "xinclude_forbidden"),
    (b"<x>" * 20 + b"</x>" * 20, "nesting_limit"),
    (b"<x/>" * 600, "element_limit|location_mapping_limit"),  # whichever resource bound trips first
])
def test_active_or_resource_heavy_xml_is_refused(insert, code):
    assert refused(document().replace(b"<formData>", b"<formData>" + insert)) in code.split("|")


def test_oversized_incomplete_or_unknown_scope_is_refused():
    assert refused(document() + b" " * analysis.LIMITS.input_bytes) == "input_byte_limit"
    with pytest.raises(analysis.xml.XMLFailure) as error:
        analysis.interpret_roles(SimpleNamespace(complete=False, captured=None))
    assert error.value.code == "complete_original_required"
    assert refused(document(), "all") == "unsupported_sec_role_scope"
