"""One source-derived Schedule 13D signature role, not general SEC extraction.

Reuses the bounded original-XML mapper, not the LEI schema/interpretation profile.
No research references, expected names, dates, offsets or document hashes are read.
"""
from dataclasses import dataclass
from datetime import datetime
import json
import re

from lxml import etree

from open_intelligence.core.foundation import (
    ClaimProposal, ProposedEvidence, ReportedRoleProduction, SourceLocation,
    Operation, digest, local_component,
)
from open_intelligence.data import lei_cdf as xml

COMPONENT = local_component("sec13d-signature-role-producer", __file__)
PACK = local_component("sec13d-first-reported-role-pack", __file__)
NS = "http://www.sec.gov/edgar/schedule13D"
LIMITS = xml.XMLLimits(input_bytes=16384, depth=16, elements=512,
                       expanded_bytes=16384, mapping_bytes=131072, seconds=5,
                       proposal_bytes=16384)


def configuration():
    # Reuse actual XML environment conventions, not LEI schema/format claims.
    return (("profile", "sec13d-first-signature-role/v1"),) + tuple(
        (k, v) for k, v in xml.configuration(LIMITS) if k in {'python', 'lxml', 'libxml', 'expat'})


CONFIGURATION = configuration()
LIMITATIONS = (
    "dated reported signature role; not independently established business truth or current role",
    "only the first corporate signature and matching occupation clause are interpreted",
    "no SEC XSD validation or full-document semantic assessment",
    "no ownership, beneficial ownership, operational control or cross-source identity conclusion",
    "human review and independent corroboration not performed; other signatures and transactions not interpreted",
    "signature/event date equality is a supported-profile restriction, not a general SEC validity rule; publication date unverified",
    "bounded affirmative occupation/business-context grammar only; unsupported qualifications refused, not general semantic verification",
)


@dataclass(frozen=True)
class Role:
    entity: str
    signer: str
    role: str
    as_of: str
    location: SourceLocation
    occupation_location: SourceLocation

    def assertion(self):
        months = 'January February March April May June July August September October November December'.split()
        date = f'{months[int(self.as_of[5:7])-1]} {int(self.as_of[8:10])}, {self.as_of[:4]}'
        text = f'In a signature dated {date}, {self.signer} was reported as {self.role} of {self.entity}'
        return text if text.endswith('.') else text + '.'

    def payload(self):
        return json.dumps({"reporting_entity": self.entity, "signer": self.signer,
            "reported_role": self.role, "as_of": self.as_of,
            "date_basis": "signature date; not SEC filing/publication date",
            "signature_bytes": [self.location.start, self.location.end],
            "occupation_bytes": [self.occupation_location.start, self.occupation_location.end],
            "identity_scope": "this source version only; no cross-source identity resolution"},
            sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def interpret(processing, *, checkpoint=lambda: None):
    if not processing.complete or processing.captured is None:
        raise xml.XMLFailure("complete_original_required")
    body = processing.captured.original
    if len(body) > LIMITS.input_bytes:
        raise xml.XMLFailure("input_byte_limit")
    # Existing Expat mapper refuses declarations/entities/XInclude and bounds
    # UTF-8 input, nesting, elements, expanded text, mapping memory and wall time.
    locations, _, _, _ = xml._locations(body, LIMITS, checkpoint)
    try:
        tree = etree.fromstring(body, xml._safe_parser())
    except etree.LxmlError:
        raise xml.XMLFailure("malformed_xml") from None
    if (tree.tag != "{" + NS + "}edgarSubmission"
            or tree.getroottree().xpath('//processing-instruction()')
            or tree.xpath('//@*[namespace-uri()="http://www.w3.org/2001/XMLSchema-instance"]')):
        raise xml.XMLFailure("unsupported_sec_representation")
    ns = {"s": NS}

    def nodes(path):
        return tree.xpath(path, namespaces=ns)

    def text(path, maximum=512):
        found = nodes(path)
        if len(found) != 1 or len(found[0]) or found[0].attrib or not found[0].text:
            raise xml.XMLFailure("missing_or_ambiguous_sec_field")
        value = found[0].text.strip()
        if not value or len(value) > maximum or any(ord(c) < 32 for c in value):
            raise xml.XMLFailure("unsupported_sec_field_text")
        return value

    base = '/s:edgarSubmission'
    if any(len(nodes(base + path)) != 1 for path in ('/s:headerData', '/s:formData')):
        raise xml.XMLFailure('unsupported_sec_structure')
    if text(base + '/s:headerData/s:submissionType') != 'SCHEDULE 13D':
        raise xml.XMLFailure("unsupported_sec_submission_type")
    if text(base + '/s:headerData/s:filerInfo/s:liveTestFlag') != 'LIVE':
        raise xml.XMLFailure('unsupported_sec_submission_status')
    signatures = nodes(base + '/s:formData/s:signatureInfo/s:signaturePerson')
    reporters = nodes(base + '/s:formData/s:reportingPersons/s:reportingPersonInfo')
    if not 1 <= len(signatures) <= 16 or not 1 <= len(reporters) <= 16:
        raise xml.XMLFailure("unsupported_sec_record_count")
    signature = base + '/s:formData/s:signatureInfo/s:signaturePerson[1]'

    def structure(path, names):
        found = nodes(path)
        if (len(found) != 1 or found[0].attrib or (found[0].text or '').strip()
                or [c.tag for c in found[0]] != ['{' + NS + '}' + n for n in names]
                or any((c.tail or '').strip() for c in found[0])):
            raise xml.XMLFailure('unsupported_signature_context')
    # Only the first signature is interpreted. Unknown fields, comments,
    # duplicate containers, attributes and mixed-text qualifications in its
    # envelope are unsupported, rather than silently dropped.
    structure(base + '/s:formData/s:signatureInfo', ['signaturePerson'] * len(signatures))
    structure(signature, ['signatureReportingPerson', 'signatureDetails'])
    structure(signature + '/s:signatureDetails', ['signature', 'title', 'date'])
    entity = text(signature + '/s:signatureReportingPerson')
    reporter_names = [text(base + f'/s:formData/s:reportingPersons/s:reportingPersonInfo[{i}]/s:reportingPersonName')
                      for i in range(1, len(reporters) + 1)]
    signature_names = [text(base + f'/s:formData/s:signatureInfo/s:signaturePerson[{i}]/s:signatureReportingPerson')
                       for i in range(1, len(signatures) + 1)]
    if (reporter_names[0] != entity or len(set(reporter_names)) != len(reporter_names)
            or len(set(signature_names)) != len(signature_names)):
        raise xml.XMLFailure("ambiguous_reporting_entity")
    first = base + '/s:formData/s:reportingPersons/s:reportingPersonInfo[1]'
    if text(first + '/s:typeOfReportingPerson') != 'CO':
        raise xml.XMLFailure("first_reporter_not_corporate")
    cik = text(first + '/s:reportingPersonCIK')
    if (not re.fullmatch(r'[0-9]{10}', cik) or cik != text(base + '/s:headerData/s:filerInfo/s:filer/s:filerCredentials/s:cik')):
        raise xml.XMLFailure("inconsistent_filer_identity")
    title = text(signature + '/s:signatureDetails/s:title')
    match = re.fullmatch(r'Name: ([^,\r\n]{1,256}), Title: ([^\r\n]{1,128})', title)
    if not match:
        raise xml.XMLFailure("unsupported_signature_role_format")
    signer, role = match.groups()
    if text(signature + '/s:signatureDetails/s:signature') != '/s/ ' + signer:
        raise xml.XMLFailure("inconsistent_signer")
    date = text(signature + '/s:signatureDetails/s:date')
    try:
        parsed = datetime.strptime(date, '%m/%d/%Y')
        if parsed.strftime('%m/%d/%Y') != date:
            raise ValueError()
    except ValueError:
        raise xml.XMLFailure("invalid_signature_date") from None
    if date != text(base + '/s:formData/s:coverPageHeader/s:dateOfEvent'):
        raise xml.XMLFailure("unsupported_event_signature_date_difference")
    occupation_path = base + '/s:formData/s:items1To7/s:item2/s:principalJob'
    occupation = text(occupation_path, 4096)
    clause = f'The principal occupation of {signer} is to serve as {role} of {entity}'
    if (occupation.count('The principal occupation of ') != 1 or not occupation.endswith(clause)
            or signer in occupation[:-len(clause)]):
        raise xml.XMLFailure("inconsistent_or_unsupported_occupation")
    # A complete affirmative clause, optionally preceded by at most eight
    # descriptive reporting-company sentences of these three supported forms.
    # This excludes arbitrary prose such as "It is false that ...". Company
    # names are source-derived and escaped; no business description is asserted.
    prefix = occupation[:-len(clause)]
    company = '(?:' + '|'.join(re.escape(name) for name in reporter_names if name != signer) + ')'
    business = (rf'(?:The principal business of {company} is [^.!?]+\.|'
                rf'{company} is also involved in [^.!?]+\.|'
                rf'{company} is the holding company for [^.!?]+\.) ')
    qualified = r'\b(?:not|no|never|false|untrue|void|invalid|revoked|withdrawn|obsolete|example|hypothetical|former|previously|unless|except|disputed|conditional)\b'
    context = prefix
    for name in sorted(reporter_names, key=len, reverse=True):
        context = context.replace(name, '')
    if (not re.fullmatch(rf'(?:{business}){{0,8}}', prefix)
            or re.search(qualified, context + ' ' + role, re.I)
            or re.search(r'\b(?:occupation|signature|role|statement|title)\b', context, re.I)):
        raise xml.XMLFailure('inconsistent_or_unsupported_occupation')
    # Namespace-aware paths and ordinals bind the parsed nodes to original bytes.
    def locate(path):
        parts = tuple(('{' + NS + '}' + name, int(index or 1))
                      for name, index in re.findall(r'/s:([A-Za-z0-9]+)(?:\[([0-9]+)\])?', path))
        loc, = (loc for loc in locations if loc.path == parts)
        return SourceLocation(processing.captured.version, loc.start, loc.end)
    return Role(entity, signer, role, parsed.date().isoformat(), locate(signature), locate(occupation_path))


def propose(processing, *, context, authorization, references, checkpoint=lambda: None):
    version = processing.request.expected_version
    if (context.component != COMPONENT or context.configuration != configuration()
            or authorization is None or not all(authorization.permits(context, op, version)
                for op in (Operation.PROPOSE, Operation.REFERENCE))):
        raise ValueError("current SEC producer authority/binding unavailable")
    role = interpret(processing, checkpoint=checkpoint)
    evidence = references.resolve(role.location, context=context, authorization=authorization)
    if evidence.reasons or evidence.content is None:
        raise ValueError("original signature reference unavailable")
    return ClaimProposal(context.operation_id + '/role',
        role.assertion(),
        version.source.identity + '#' + version.sha256 + '/signature/1/signer',
        'reported-role-as-of', role.payload(),
        ProposedEvidence(role.location, evidence.content, 'supports'), context,
        ReportedRoleProduction(COMPONENT, digest(role.payload().encode()), pack=PACK),
        processing.context.operation_id, authorization, LIMITATIONS)
